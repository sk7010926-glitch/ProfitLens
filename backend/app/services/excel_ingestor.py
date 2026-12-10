"""Secure streaming Excel (.xlsx) inspection, bomb defense, and canonical CSV export (NF-02)."""

import csv
from datetime import date, datetime
import math
from pathlib import Path
from typing import Any
import zipfile

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException

from app.core.config import Settings
from app.core.exceptions import (
    BadRequestError,
    PayloadTooLargeError,
    ValidationAppError,
)
from app.services.validation_service import REQUIRED_COLUMNS

EXCEL_FORMULA_ERRORS = frozenset(
    {"#REF!", "#DIV/0!", "#VALUE!", "#NAME?", "#N/A", "#NUM!", "#NULL!"}
)
_FINANCIAL_NUMERIC_COLS = frozenset({"Sales", "Quantity", "Discount", "Profit"})
_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_MAX_ZIP_ENTRIES = 2_000
_MAX_UNCOMPRESSED_DEMO_BYTES = 50 * 1024 * 1024
_MAX_UNCOMPRESSED_DEFAULT_BYTES = 150 * 1024 * 1024
_MAX_ZIP_EXPANSION_RATIO = 100.0
_XML_PREFIX_SCAN_BYTES = 128 * 1024


def format_excel_cell(value: Any) -> str:
    """Format an Excel cell value faithfully as a canonical CSV string without fabricating data."""
    if value is None:
        return ""
    if isinstance(value, bool):
        return "TRUE" if value else "FALSE"
    if isinstance(value, (datetime, date)):
        return value.strftime("%Y-%m-%d")
    if isinstance(value, float):
        if math.isnan(value) or math.isinf(value):
            return ""
        if value.is_integer():
            return str(int(value))
        return str(value)
    if isinstance(value, int):
        return str(value)
    return str(value)


def normalize_excel_headers(raw_row: tuple[Any, ...]) -> list[str]:
    """Convert first worksheet row to deterministic unique non-empty header labels."""
    seen: dict[str, int] = {}
    headers: list[str] = []
    for idx, cell in enumerate(raw_row, start=1):
        base = format_excel_cell(cell).replace("\xa0", " ").strip() or f"Column_{idx}"
        count = seen.get(base, 0) + 1
        seen[base] = count
        headers.append(base if count == 1 else f"{base}_{count}")
    return headers


def validate_xlsx_security(file_path: Path, *, cfg: Settings) -> None:
    """Reject legacy .xls, encrypted workbooks, macros, external links, XXE, and ZIP/XML bombs."""
    compressed_size = file_path.stat().st_size
    if compressed_size <= 0:
        raise BadRequestError(
            code="INVALID_WORKBOOK",
            message="Uploaded workbook file is empty (0 bytes).",
        )

    with file_path.open("rb") as fh:
        head = fh.read(8)
    if head.startswith(_OLE2_MAGIC):
        raise BadRequestError(
            code="UNSUPPORTED_EXCEL_FORMAT",
            message=(
                "Encrypted or legacy binary .xls workbooks are unsupported for security reasons. "
                "Save the unencrypted workbook as .xlsx or .csv and retry."
            ),
        )

    max_uncompressed = (
        _MAX_UNCOMPRESSED_DEMO_BYTES
        if cfg.deployment_profile == "CLOUD_512MB_DEMO"
        else _MAX_UNCOMPRESSED_DEFAULT_BYTES
    )

    try:
        with zipfile.ZipFile(file_path, "r") as zf:
            infos = zf.infolist()
            if len(infos) > _MAX_ZIP_ENTRIES:
                raise PayloadTooLargeError(
                    code="EXCEL_DECOMPRESSION_LIMIT",
                    message="Workbook contains too many internal ZIP entries.",
                )

            names_lower = {info.filename.lower() for info in infos}
            if "xl/workbook.xml" not in names_lower:
                raise BadRequestError(
                    code="INVALID_WORKBOOK",
                    message="Uploaded file is not a valid .xlsx workbook (missing xl/workbook.xml).",
                )

            total_uncompressed = 0
            for info in infos:
                lname = info.filename.lower()
                if "vbaproject" in lname or lname.endswith(".bin"):
                    raise ValidationAppError(
                        code="MACRO_WORKBOOK_REJECTED",
                        message="Macro-enabled workbooks (VBA binaries) are rejected for security.",
                    )
                if "xl/externallinks/" in lname:
                    raise ValidationAppError(
                        code="EXTERNAL_LINKS_REJECTED",
                        message="Workbooks containing external workbook links are rejected for security.",
                    )

                total_uncompressed += max(0, int(info.file_size))
                if total_uncompressed > max_uncompressed:
                    raise PayloadTooLargeError(
                        code="EXCEL_DECOMPRESSION_LIMIT",
                        message=(
                            f"Workbook uncompressed XML size exceeds safe limit "
                            f"({max_uncompressed // (1024 * 1024)} MB)."
                        ),
                    )

            if (
                total_uncompressed > 10 * 1024 * 1024
                and (total_uncompressed / max(compressed_size, 1)) > _MAX_ZIP_EXPANSION_RATIO
            ):
                raise PayloadTooLargeError(
                    code="EXCEL_DECOMPRESSION_LIMIT",
                    message="Workbook failed ZIP decompression ratio bomb defense.",
                )

            # Pre-scan XML headers/rels for XXE DOCTYPE/ENTITY declarations & externalLinkPath rels
            for info in infos:
                lname = info.filename.lower()
                if not (lname.endswith(".xml") or lname.endswith(".rels")):
                    continue
                with zf.open(info, "r") as member:
                    prefix = member.read(_XML_PREFIX_SCAN_BYTES)
                upper_prefix = prefix.upper()
                if b"<!DOCTYPE" in upper_prefix or b"<!ENTITY" in upper_prefix:
                    raise ValidationAppError(
                        code="UNSAFE_XML_CONTENT",
                        message="Unsafe XML entity declarations (XXE) detected in workbook.",
                    )
                if lname.endswith(".rels") and b"externallinkpath" in prefix.lower():
                    raise ValidationAppError(
                        code="EXTERNAL_LINKS_REJECTED",
                        message="Workbooks with external relationship links are rejected for security.",
                    )
    except zipfile.BadZipFile as exc:
        raise BadRequestError(
            code="INVALID_WORKBOOK",
            message="Uploaded .xlsx file is corrupt or not a valid ZIP archive.",
        ) from exc


def inspect_xlsx_sheets_and_sample(
    source_path: Path,
    *,
    sheet_name: str | None = None,
    cfg: Settings,
    max_sample_rows: int = 50,
) -> tuple[list[str], str, list[str], list[list[str]], list[dict[str, Any]]]:
    """Return worksheet list, active sheet, headers, bounded sample rows, and formula errors."""
    validate_xlsx_security(source_path, cfg=cfg)
    wb = None
    try:
        with source_path.open("rb") as xlsx_fh:
            wb = openpyxl.load_workbook(
                xlsx_fh,
                read_only=True,
                data_only=True,
                keep_vba=False,
            )
            sheets = list(wb.sheetnames)
            if not sheets:
                raise ValidationAppError(
                    code="EMPTY_WORKBOOK",
                    message="Uploaded .xlsx workbook contains no worksheets.",
                )
            selected_sheet = sheet_name or sheets[0]
            if selected_sheet not in sheets:
                raise ValidationAppError(
                    code="INVALID_SHEET_NAME",
                    message=f"Worksheet '{selected_sheet}' was not found in workbook.",
                )

            ws = wb[selected_sheet]
            rows_iter = ws.iter_rows(values_only=True)
            headers: list[str] = []
            sample_rows: list[list[str]] = []
            formula_errors: list[dict[str, Any]] = []

            excel_row_num = 0
            for raw_row in rows_iter:
                excel_row_num += 1
                if raw_row is None or all(cell is None or str(cell).strip() == "" for cell in raw_row):
                    continue
                if not headers:
                    headers = normalize_excel_headers(raw_row)
                    continue

                row_strs = [format_excel_cell(cell) for cell in raw_row[: len(headers)]]
                while len(row_strs) < len(headers):
                    row_strs.append("")

                for col_idx, val in enumerate(row_strs):
                    if val.strip().upper() in EXCEL_FORMULA_ERRORS:
                        formula_errors.append(
                            {
                                "excel_row_number": excel_row_num,
                                "column": headers[col_idx],
                                "value": val.strip(),
                            }
                        )

                sample_rows.append(row_strs)
                if len(sample_rows) >= max_sample_rows:
                    break

            if not headers:
                raise ValidationAppError(
                    code="EMPTY_WORKSHEET",
                    message=f"Worksheet '{selected_sheet}' has no header row.",
                )

            return sheets, selected_sheet, headers, sample_rows, formula_errors
    except (InvalidFileException, KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, (BadRequestError, PayloadTooLargeError, ValidationAppError)):
            raise
        raise BadRequestError(
            code="INVALID_WORKBOOK",
            message="Unable to parse .xlsx workbook safely. Ensure the file is an unencrypted .xlsx.",
        ) from exc
    finally:
        if wb is not None:
            wb.close()


def stream_xlsx_to_canonical_csv(
    source_path: Path,
    *,
    output_csv_path: Path,
    sheet_name: str | None,
    column_mapping: dict[str, str | None],
    cfg: Settings,
) -> dict[str, Any]:
    """Stream selected worksheet with confirmed mapping into canonical 21-column UTF-8 CSV."""
    validate_xlsx_security(source_path, cfg=cfg)
    wb = None
    output_csv_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        with source_path.open("rb") as xlsx_fh:
            wb = openpyxl.load_workbook(
                xlsx_fh,
                read_only=True,
                data_only=True,
                keep_vba=False,
            )
            sheets = list(wb.sheetnames)
            if not sheets:
                raise ValidationAppError(
                    code="EMPTY_WORKBOOK",
                    message="Uploaded .xlsx workbook contains no worksheets.",
                )
            selected_sheet = sheet_name or sheets[0]
            if selected_sheet not in sheets:
                raise ValidationAppError(
                    code="INVALID_SHEET_NAME",
                    message=f"Worksheet '{selected_sheet}' was not found in workbook.",
                )

            ws = wb[selected_sheet]
            rows_iter = ws.iter_rows(values_only=True)
            headers: list[str] = []
            row_count = 0
            src_index: dict[str, int] = {}

            with output_csv_path.open("w", encoding="utf-8", newline="") as out_fh:
                writer = csv.writer(out_fh, lineterminator="\n")
                writer.writerow(REQUIRED_COLUMNS)

                excel_row_num = 0
                for raw_row in rows_iter:
                    excel_row_num += 1
                    if raw_row is None or all(
                        cell is None or str(cell).strip() == "" for cell in raw_row
                    ):
                        continue

                    if not headers:
                        headers = normalize_excel_headers(raw_row)
                        src_index = {name: i for i, name in enumerate(headers)}
                        for canon_col in REQUIRED_COLUMNS:
                            mapped_src = column_mapping.get(canon_col)
                            if canon_col == "Row ID" and (
                                mapped_src is None or mapped_src == "" or mapped_src == "__AUTO__"
                            ):
                                continue
                            if not mapped_src or mapped_src not in src_index:
                                raise ValidationAppError(
                                    code="MISSING_REQUIRED_MAPPING",
                                    message=f"Source column mapping for '{canon_col}' ('{mapped_src}') not found in worksheet '{selected_sheet}'.",
                                )
                        continue

                    row_count += 1
                    if row_count > cfg.max_rows:
                        raise ValidationAppError(
                            code="ROW_LIMIT_EXCEEDED",
                            message=f"Worksheet exceeds maximum supported {cfg.max_rows:,} rows.",
                        )

                    out_row: list[str] = []
                    for canon_col in REQUIRED_COLUMNS:
                        mapped_src = column_mapping.get(canon_col)
                        if canon_col == "Row ID" and (
                            mapped_src is None or mapped_src == "" or mapped_src == "__AUTO__"
                        ):
                            out_row.append(str(row_count))
                            continue
                        idx = src_index[mapped_src]  # type: ignore[index]
                        raw_val = raw_row[idx] if idx < len(raw_row) else None
                        cell_str = format_excel_cell(raw_val)
                        if (
                            canon_col in _FINANCIAL_NUMERIC_COLS
                            and cell_str.strip().upper() in EXCEL_FORMULA_ERRORS
                        ):
                            raise ValidationAppError(
                                code="EXCEL_FORMULA_ERROR",
                                message=(
                                    f"Excel formula error '{cell_str.strip()}' found at row {excel_row_num} "
                                    f"in column '{canon_col}'. Resolve formula errors before uploading."
                                ),
                            )
                        out_row.append(cell_str)
                    writer.writerow(out_row)

            if not headers or row_count == 0:
                raise ValidationAppError(
                    code="EMPTY_WORKSHEET",
                    message=f"Worksheet '{selected_sheet}' contains no data rows.",
                )

            return {
                "sheets": sheets,
                "selected_sheet": selected_sheet,
                "source_columns": headers,
                "rows_converted": row_count,
            }
    except (InvalidFileException, KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, (BadRequestError, PayloadTooLargeError, ValidationAppError)):
            raise
        raise BadRequestError(
            code="INVALID_WORKBOOK",
            message="Failed to parse .xlsx worksheet.",
        ) from exc
    finally:
        if wb is not None:
            wb.close()

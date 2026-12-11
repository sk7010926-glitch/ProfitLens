"""Secure Excel (.xlsx, .xlsm, .xls) inspection, bomb defense, and canonical CSV export (NF-02)."""

import csv
from datetime import date, datetime
import math
from pathlib import Path
import struct
from typing import Any, Iterator
import zipfile

import openpyxl
from openpyxl.utils.exceptions import InvalidFileException
import xlrd
from xlrd.biffh import XLRDError
from xlrd.compdoc import CompDocError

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
SUPPORTED_EXCEL_FORMATS = frozenset({"xlsx", "xlsm", "xls"})
_FINANCIAL_NUMERIC_COLS = frozenset({"Sales", "Quantity", "Discount", "Profit"})
_OLE2_MAGIC = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"
_MAX_ZIP_ENTRIES = 2_000
_MAX_UNCOMPRESSED_DEMO_BYTES = 50 * 1024 * 1024
_MAX_UNCOMPRESSED_DEFAULT_BYTES = 150 * 1024 * 1024
_MAX_ZIP_EXPANSION_RATIO = 100.0
_XML_PREFIX_SCAN_BYTES = 128 * 1024
_MAX_XLS_SHEETS = 256
_MAX_XLS_COLS = 512
_MAX_XLS_CELLS_DEMO = 3_000_000


def detect_excel_format(filename: str) -> str | None:
    """Return normalized Excel format ('xlsx' | 'xlsm' | 'xls') from filename, or None."""
    lower = (filename or "").strip().lower()
    if lower.endswith(".xlsx"):
        return "xlsx"
    if lower.endswith(".xlsm"):
        return "xlsm"
    if lower.endswith(".xls"):
        return "xls"
    return None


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


def format_xlrd_cell(cell: xlrd.sheet.Cell, datemode: int) -> str:
    """Format an xlrd BIFF cell without executing macros or fabricating values."""
    ctype = cell.ctype
    if ctype in (xlrd.XL_CELL_EMPTY, xlrd.XL_CELL_BLANK):
        return ""
    if ctype == xlrd.XL_CELL_TEXT:
        return str(cell.value)
    if ctype == xlrd.XL_CELL_NUMBER:
        return format_excel_cell(cell.value)
    if ctype == xlrd.XL_CELL_DATE:
        try:
            dt = xlrd.xldate_as_datetime(cell.value, datemode)
            return dt.strftime("%Y-%m-%d")
        except (ValueError, OverflowError, TypeError):
            return ""
    if ctype == xlrd.XL_CELL_BOOLEAN:
        return "TRUE" if cell.value else "FALSE"
    if ctype == xlrd.XL_CELL_ERROR:
        try:
            code = int(cell.value)
        except (TypeError, ValueError):
            return "#VALUE!"
        return xlrd.error_text_from_code.get(code, "#VALUE!")
    return str(cell.value) if cell.value is not None else ""


def normalize_excel_headers(raw_row: tuple[Any, ...] | list[Any]) -> list[str]:
    """Convert first worksheet row to deterministic unique non-empty header labels."""
    seen: dict[str, int] = {}
    headers: list[str] = []
    for idx, cell in enumerate(raw_row, start=1):
        base = format_excel_cell(cell).replace("\xa0", " ").strip() or f"Column_{idx}"
        count = seen.get(base, 0) + 1
        seen[base] = count
        headers.append(base if count == 1 else f"{base}_{count}")
    return headers


def validate_openxml_security(
    file_path: Path,
    *,
    file_format: str = "xlsx",
    cfg: Settings,
) -> None:
    """Validate OpenXML ZIP structure (.xlsx/.xlsm), blocking XXE, external links, bombs & unexpected binaries."""
    if file_format not in ("xlsx", "xlsm"):
        raise BadRequestError(
            code="UNSUPPORTED_EXCEL_FORMAT",
            message=f"Unsupported OpenXML workbook format '.{file_format}'.",
        )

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
            code="INVALID_WORKBOOK",
            message=(
                f"Uploaded .{file_format} file uses legacy/encrypted binary OLE2 format. "
                f"Upload unencrypted legacy workbooks with a .xls extension, or save as .{file_format}."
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
                    message=f"Uploaded file is not a valid .{file_format} workbook (missing xl/workbook.xml).",
                )

            total_uncompressed = 0
            for info in infos:
                lname = info.filename.lower()
                if file_format == "xlsx":
                    if "vbaproject" in lname or lname.endswith(".bin"):
                        raise ValidationAppError(
                            code="MACRO_WORKBOOK_REJECTED",
                            message="Macro-enabled binaries inside .xlsx workbooks are rejected for security. Upload macro workbooks as .xlsm.",
                        )
                else:
                    # .xlsm legitimately contains xl/vbaProject.bin (ignored via keep_vba=False);
                    # reject any unexpected extra .bin payloads.
                    if lname.endswith(".bin") and lname != "xl/vbaproject.bin":
                        raise ValidationAppError(
                            code="MACRO_WORKBOOK_REJECTED",
                            message="Unexpected binary stream inside .xlsm workbook rejected for security.",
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

            # Pre-scan XML headers/rels for XXE DOCTYPE/ENTITY declarations, externalLinkPath rels,
            # and verify actual decompressed stream size against fake ZIP central-directory headers.
            actual_xml_bytes = 0
            for info in infos:
                lname = info.filename.lower()
                if not (lname.endswith(".xml") or lname.endswith(".rels")):
                    continue
                with zf.open(info, "r") as member:
                    prefix = member.read(_XML_PREFIX_SCAN_BYTES)
                    actual_xml_bytes += len(prefix)
                    if actual_xml_bytes > max_uncompressed:
                        raise PayloadTooLargeError(
                            code="EXCEL_DECOMPRESSION_LIMIT",
                            message=(
                                f"Workbook decompressed XML stream exceeds safe limit "
                                f"({max_uncompressed // (1024 * 1024)} MB)."
                            ),
                        )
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
                    while True:
                        chunk = member.read(65536)
                        if not chunk:
                            break
                        actual_xml_bytes += len(chunk)
                        if actual_xml_bytes > max_uncompressed:
                            raise PayloadTooLargeError(
                                code="EXCEL_DECOMPRESSION_LIMIT",
                                message=(
                                    f"Workbook decompressed XML stream exceeds safe limit "
                                    f"({max_uncompressed // (1024 * 1024)} MB)."
                                ),
                            )
    except zipfile.BadZipFile as exc:
        raise BadRequestError(
            code="INVALID_WORKBOOK",
            message=f"Uploaded .{file_format} file is corrupt or not a valid ZIP archive.",
        ) from exc


def validate_xlsx_security(file_path: Path, *, cfg: Settings) -> None:
    """Backward-compatible wrapper validating strict .xlsx security."""
    validate_openxml_security(file_path, file_format="xlsx", cfg=cfg)


def validate_xls_security(file_path: Path, *, cfg: Settings) -> None:
    """Validate OLE2 BIFF .xls file header and bounded upload size before xlrd parsing."""
    size_bytes = file_path.stat().st_size
    if size_bytes <= 0:
        raise BadRequestError(
            code="INVALID_WORKBOOK",
            message="Uploaded .xls workbook file is empty (0 bytes).",
        )
    max_bytes = cfg.max_upload_size_mb * 1024 * 1024
    if size_bytes > max_bytes:
        raise PayloadTooLargeError(
            code="UPLOAD_TOO_LARGE",
            message=f"Workbook exceeds the {cfg.max_upload_size_mb} MB upload limit.",
        )
    with file_path.open("rb") as fh:
        head = fh.read(8)
    if not head.startswith(_OLE2_MAGIC):
        raise BadRequestError(
            code="INVALID_WORKBOOK",
            message="Uploaded .xls file is corrupt or missing valid OLE2 BIFF signature.",
        )


def _open_xls_workbook(source_path: Path, *, cfg: Settings) -> xlrd.Book:
    validate_xls_security(source_path, cfg=cfg)
    try:
        wb = xlrd.open_workbook(str(source_path), on_demand=True)
    except (XLRDError, CompDocError, struct.error, OSError, ValueError, IndexError) as exc:
        msg_lower = str(exc).lower()
        if "encrypt" in msg_lower or "password" in msg_lower or "filepass" in msg_lower:
            raise BadRequestError(
                code="ENCRYPTED_WORKBOOK_REJECTED",
                message="Encrypted or password-protected .xls workbooks are rejected for security.",
            ) from exc
        raise BadRequestError(
            code="INVALID_WORKBOOK",
            message="Unable to parse .xls workbook safely. Ensure the file is an unencrypted BIFF .xls.",
        ) from exc

    if wb.nsheets <= 0:
        wb.release_resources()
        raise ValidationAppError(
            code="EMPTY_WORKBOOK",
            message="Uploaded .xls workbook contains no worksheets.",
        )
    if wb.nsheets > _MAX_XLS_SHEETS:
        wb.release_resources()
        raise PayloadTooLargeError(
            code="EXCEL_MEMORY_LIMIT",
            message=f"Uploaded .xls workbook exceeds maximum {_MAX_XLS_SHEETS} worksheets.",
        )
    return wb


def _iter_xls_sheet_rows(
    ws: xlrd.sheet.Sheet,
    *,
    datemode: int,
    cfg: Settings,
) -> Iterator[tuple[str, ...]]:
    if ws.ncols > _MAX_XLS_COLS:
        raise PayloadTooLargeError(
            code="EXCEL_MEMORY_LIMIT",
            message=f"Worksheet exceeds maximum supported {_MAX_XLS_COLS} columns.",
        )
    if cfg.deployment_profile == "CLOUD_512MB_DEMO" and (ws.nrows * ws.ncols) > _MAX_XLS_CELLS_DEMO:
        raise PayloadTooLargeError(
            code="EXCEL_MEMORY_LIMIT",
            message="Worksheet cell count exceeds safe free-tier memory limits.",
        )
    for r_idx in range(ws.nrows):
        yield tuple(
            format_xlrd_cell(ws.cell(r_idx, c_idx), datemode)
            for c_idx in range(ws.ncols)
        )


def _extract_sample_from_rows(
    rows_iter: Iterator[tuple[Any, ...] | list[Any]],
    *,
    selected_sheet: str,
    max_sample_rows: int,
) -> tuple[list[str], list[list[str]], list[dict[str, Any]]]:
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
    return headers, sample_rows, formula_errors


def _write_canonical_csv_from_rows(
    rows_iter: Iterator[tuple[Any, ...] | list[Any]],
    *,
    output_csv_path: Path,
    selected_sheet: str,
    column_mapping: dict[str, str | None],
    max_rows: int,
) -> tuple[list[str], int]:
    headers: list[str] = []
    row_count = 0
    src_index: dict[str, int] = {}

    output_csv_path.parent.mkdir(parents=True, exist_ok=True)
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
                            message=(
                                f"Source column mapping for '{canon_col}' ('{mapped_src}') "
                                f"not found in worksheet '{selected_sheet}'."
                            ),
                        )
                continue

            row_count += 1
            if row_count > max_rows:
                raise ValidationAppError(
                    code="ROW_LIMIT_EXCEEDED",
                    message=f"Worksheet exceeds maximum supported {max_rows:,} rows.",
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
    return headers, row_count


def _inspect_openxml_sheets_and_sample(
    source_path: Path,
    *,
    file_format: str,
    sheet_name: str | None = None,
    cfg: Settings,
    max_sample_rows: int = 50,
) -> tuple[list[str], str, list[str], list[list[str]], list[dict[str, Any]]]:
    validate_openxml_security(source_path, file_format=file_format, cfg=cfg)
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
                    message=f"Uploaded .{file_format} workbook contains no worksheets.",
                )
            selected_sheet = sheet_name or sheets[0]
            if selected_sheet not in sheets:
                raise ValidationAppError(
                    code="INVALID_SHEET_NAME",
                    message=f"Worksheet '{selected_sheet}' was not found in workbook.",
                )
            ws = wb[selected_sheet]
            headers, sample_rows, formula_errors = _extract_sample_from_rows(
                ws.iter_rows(values_only=True),
                selected_sheet=selected_sheet,
                max_sample_rows=max_sample_rows,
            )
            return sheets, selected_sheet, headers, sample_rows, formula_errors
    except (InvalidFileException, KeyError, TypeError, ValueError) as exc:
        if isinstance(exc, (BadRequestError, PayloadTooLargeError, ValidationAppError)):
            raise
        raise BadRequestError(
            code="INVALID_WORKBOOK",
            message=f"Unable to parse .{file_format} workbook safely. Ensure the file is an unencrypted .{file_format}.",
        ) from exc
    finally:
        if wb is not None:
            wb.close()


def _inspect_xls_sheets_and_sample(
    source_path: Path,
    *,
    sheet_name: str | None = None,
    cfg: Settings,
    max_sample_rows: int = 50,
) -> tuple[list[str], str, list[str], list[list[str]], list[dict[str, Any]]]:
    wb = _open_xls_workbook(source_path, cfg=cfg)
    try:
        sheets = list(wb.sheet_names())
        selected_sheet = sheet_name or sheets[0]
        if selected_sheet not in sheets:
            raise ValidationAppError(
                code="INVALID_SHEET_NAME",
                message=f"Worksheet '{selected_sheet}' was not found in workbook.",
            )
        ws = wb.sheet_by_name(selected_sheet)
        headers, sample_rows, formula_errors = _extract_sample_from_rows(
            _iter_xls_sheet_rows(ws, datemode=wb.datemode, cfg=cfg),
            selected_sheet=selected_sheet,
            max_sample_rows=max_sample_rows,
        )
        return sheets, selected_sheet, headers, sample_rows, formula_errors
    finally:
        wb.release_resources()


def inspect_excel_sheets_and_sample(
    source_path: Path,
    *,
    file_format: str,
    sheet_name: str | None = None,
    cfg: Settings,
    max_sample_rows: int = 50,
) -> tuple[list[str], str, list[str], list[list[str]], list[dict[str, Any]]]:
    """Return worksheet list, active sheet, headers, bounded sample rows, and formula errors."""
    if file_format in ("xlsx", "xlsm"):
        return _inspect_openxml_sheets_and_sample(
            source_path,
            file_format=file_format,
            sheet_name=sheet_name,
            cfg=cfg,
            max_sample_rows=max_sample_rows,
        )
    if file_format == "xls":
        return _inspect_xls_sheets_and_sample(
            source_path,
            sheet_name=sheet_name,
            cfg=cfg,
            max_sample_rows=max_sample_rows,
        )
    raise BadRequestError(
        code="UNSUPPORTED_EXCEL_FORMAT",
        message=f"Unsupported Excel file format '.{file_format}'.",
    )


def inspect_xlsx_sheets_and_sample(
    source_path: Path,
    *,
    sheet_name: str | None = None,
    cfg: Settings,
    max_sample_rows: int = 50,
) -> tuple[list[str], str, list[str], list[list[str]], list[dict[str, Any]]]:
    """Backward-compatible helper for strict .xlsx probing."""
    return _inspect_openxml_sheets_and_sample(
        source_path,
        file_format="xlsx",
        sheet_name=sheet_name,
        cfg=cfg,
        max_sample_rows=max_sample_rows,
    )


def _stream_openxml_to_canonical_csv(
    source_path: Path,
    *,
    file_format: str,
    output_csv_path: Path,
    sheet_name: str | None,
    column_mapping: dict[str, str | None],
    cfg: Settings,
) -> dict[str, Any]:
    validate_openxml_security(source_path, file_format=file_format, cfg=cfg)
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
                    message=f"Uploaded .{file_format} workbook contains no worksheets.",
                )
            selected_sheet = sheet_name or sheets[0]
            if selected_sheet not in sheets:
                raise ValidationAppError(
                    code="INVALID_SHEET_NAME",
                    message=f"Worksheet '{selected_sheet}' was not found in workbook.",
                )
            ws = wb[selected_sheet]
            headers, row_count = _write_canonical_csv_from_rows(
                ws.iter_rows(values_only=True),
                output_csv_path=output_csv_path,
                selected_sheet=selected_sheet,
                column_mapping=column_mapping,
                max_rows=cfg.max_rows,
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
            message=f"Failed to parse .{file_format} worksheet.",
        ) from exc
    finally:
        if wb is not None:
            wb.close()


def _stream_xls_to_canonical_csv(
    source_path: Path,
    *,
    output_csv_path: Path,
    sheet_name: str | None,
    column_mapping: dict[str, str | None],
    cfg: Settings,
) -> dict[str, Any]:
    wb = _open_xls_workbook(source_path, cfg=cfg)
    try:
        sheets = list(wb.sheet_names())
        selected_sheet = sheet_name or sheets[0]
        if selected_sheet not in sheets:
            raise ValidationAppError(
                code="INVALID_SHEET_NAME",
                message=f"Worksheet '{selected_sheet}' was not found in workbook.",
            )
        ws = wb.sheet_by_name(selected_sheet)
        headers, row_count = _write_canonical_csv_from_rows(
            _iter_xls_sheet_rows(ws, datemode=wb.datemode, cfg=cfg),
            output_csv_path=output_csv_path,
            selected_sheet=selected_sheet,
            column_mapping=column_mapping,
            max_rows=cfg.max_rows,
        )
        return {
            "sheets": sheets,
            "selected_sheet": selected_sheet,
            "source_columns": headers,
            "rows_converted": row_count,
        }
    finally:
        wb.release_resources()


def stream_excel_to_canonical_csv(
    source_path: Path,
    *,
    file_format: str,
    output_csv_path: Path,
    sheet_name: str | None,
    column_mapping: dict[str, str | None],
    cfg: Settings,
) -> dict[str, Any]:
    """Stream selected worksheet (.xlsx/.xlsm/.xls) into canonical 21-column UTF-8 CSV."""
    if file_format in ("xlsx", "xlsm"):
        return _stream_openxml_to_canonical_csv(
            source_path,
            file_format=file_format,
            output_csv_path=output_csv_path,
            sheet_name=sheet_name,
            column_mapping=column_mapping,
            cfg=cfg,
        )
    if file_format == "xls":
        return _stream_xls_to_canonical_csv(
            source_path,
            output_csv_path=output_csv_path,
            sheet_name=sheet_name,
            column_mapping=column_mapping,
            cfg=cfg,
        )
    raise BadRequestError(
        code="UNSUPPORTED_EXCEL_FORMAT",
        message=f"Unsupported Excel file format '.{file_format}'.",
    )


def stream_xlsx_to_canonical_csv(
    source_path: Path,
    *,
    output_csv_path: Path,
    sheet_name: str | None,
    column_mapping: dict[str, str | None],
    cfg: Settings,
) -> dict[str, Any]:
    """Backward-compatible wrapper for strict .xlsx conversion."""
    return _stream_openxml_to_canonical_csv(
        source_path,
        file_format="xlsx",
        output_csv_path=output_csv_path,
        sheet_name=sheet_name,
        column_mapping=column_mapping,
        cfg=cfg,
    )

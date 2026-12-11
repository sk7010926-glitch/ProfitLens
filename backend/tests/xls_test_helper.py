"""Pure-Python BIFF8 .xls (OLE2) builder for isolated backend & E2E verification tests."""
from __future__ import annotations

import struct


def _biff_record(rec_id: int, payload: bytes) -> bytes:
    return struct.pack("<HH", rec_id, len(payload)) + payload


def _biff8_unicode_str16(text: str) -> bytes:
    utf16 = text.encode("utf-16-le")
    char_count = len(utf16) // 2
    return struct.pack("<HB", char_count, 0x01) + utf16


def _biff8_unicode_str8(text: str) -> bytes:
    utf16 = text.encode("utf-16-le")
    char_count = len(utf16) // 2
    return struct.pack("<BB", char_count, 0x01) + utf16


def _pack_ole2_workbook(workbook_stream: bytes) -> bytes:
    """Wrap a BIFF8 Workbook stream into a valid OLE2 Compound File."""
    sector_size = 512
    stream_len = len(workbook_stream)
    padded_stream_len = max(4096, ((stream_len + sector_size - 1) // sector_size) * sector_size)
    padded_stream = workbook_stream + b"\x00" * (padded_stream_len - stream_len)
    wb_sectors = padded_stream_len // sector_size

    dir_sector = wb_sectors
    num_fat = 1
    while (wb_sectors + 1 + num_fat) > num_fat * 128:
        num_fat += 1
    first_fat_sector = dir_sector + 1
    if num_fat > 109:
        raise ValueError("Test .xls workbook exceeds single-DIFAT 109 FAT sectors limit.")

    fat_entries: list[int] = []
    for i in range(wb_sectors):
        fat_entries.append(i + 1 if i + 1 < wb_sectors else 0xFFFFFFFE)
    fat_entries.append(0xFFFFFFFE)
    for _ in range(num_fat):
        fat_entries.append(0xFFFFFFFD)
    while len(fat_entries) < num_fat * 128:
        fat_entries.append(0xFFFFFFFF)
    fat_bytes = struct.pack(f"<{len(fat_entries)}I", *fat_entries)

    def dir_entry(name: str, obj_type: int, child_id: int, start_sect: int, size: int) -> bytes:
        raw_name = (name + "\x00").encode("utf-16-le") if name else b""
        padded_name = raw_name.ljust(64, b"\x00")
        return struct.pack(
            "<64sHBBIII16sIQQIQ",
            padded_name,
            len(raw_name),
            obj_type,
            1,
            0xFFFFFFFF,
            0xFFFFFFFF,
            child_id,
            b"\x00" * 16,
            0,
            0,
            0,
            start_sect,
            size,
        )

    dir_bytes = (
        dir_entry("Root Entry", 5, 1, 0xFFFFFFFE, 0)
        + dir_entry("Workbook", 2, 0xFFFFFFFF, 0, padded_stream_len)
        + (b"\x00" * 128) * 2
    )

    difat = [first_fat_sector + i for i in range(num_fat)] + [0xFFFFFFFF] * (109 - num_fat)
    header = struct.pack(
        "<8s16sHHHHHHIIIIIIIIII109I",
        b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",
        b"\x00" * 16,
        0x003E,
        0x0003,
        0xFFFE,
        9,
        6,
        0,
        0,
        0,
        num_fat,
        dir_sector,
        0,
        4096,
        0xFFFFFFFE,
        0,
        0xFFFFFFFE,
        0,
        *difat,
    )
    return header + padded_stream + dir_bytes + fat_bytes


def build_biff8_xls(
    sheets: dict[str, list[list[object]]],
    *,
    inject_filepass: bool = False,
) -> bytes:
    """Create a valid BIFF8 .xls workbook bytes payload with sheets & typed cells."""
    bof_globals = _biff_record(0x0809, struct.pack("<HHHHII", 0x0600, 0x0005, 0x0DBB, 1996, 0, 0))
    codepage = _biff_record(0x0042, struct.pack("<H", 1200))
    datemode = _biff_record(0x0022, struct.pack("<H", 0))
    filepass = (
        _biff_record(0x002F, struct.pack("<HH", 0x0001, 0x0001) + b"\x00" * 48)
        if inject_filepass
        else b""
    )
    eof = _biff_record(0x000A, b"")

    sheet_blobs: list[bytes] = []
    sheet_names = list(sheets.keys())
    for name in sheet_names:
        rows = sheets[name]
        recs = [_biff_record(0x0809, struct.pack("<HHHHII", 0x0600, 0x0010, 0x0DBB, 1996, 0, 0))]
        for r_idx, row in enumerate(rows):
            for c_idx, val in enumerate(row):
                if val is None or val == "":
                    continue
                if isinstance(val, bool):
                    recs.append(
                        _biff_record(
                            0x0205, struct.pack("<HHHBB", r_idx, c_idx, 0, 1 if val else 0, 0)
                        )
                    )
                elif isinstance(val, dict) and "error_code" in val:
                    recs.append(
                        _biff_record(
                            0x0205,
                            struct.pack("<HHHBB", r_idx, c_idx, 0, int(val["error_code"]), 1),
                        )
                    )
                elif isinstance(val, (int, float)):
                    recs.append(
                        _biff_record(0x0203, struct.pack("<HHHd", r_idx, c_idx, 0, float(val)))
                    )
                else:
                    recs.append(
                        _biff_record(
                            0x0204,
                            struct.pack("<HHH", r_idx, c_idx, 0) + _biff8_unicode_str16(str(val)),
                        )
                    )
        recs.append(eof)
        sheet_blobs.append(b"".join(recs))

    def make_boundsheets(offsets: list[int]) -> bytes:
        return b"".join(
            _biff_record(0x0085, struct.pack("<IH", offsets[idx], 0) + _biff8_unicode_str8(sname))
            for idx, sname in enumerate(sheet_names)
        )

    dummy_bs = make_boundsheets([0] * len(sheet_names))
    globals_len = (
        len(bof_globals) + len(codepage) + len(filepass) + len(datemode) + len(dummy_bs) + len(eof)
    )
    offsets: list[int] = []
    cur = globals_len
    for sb in sheet_blobs:
        offsets.append(cur)
        cur += len(sb)

    globals_stream = bof_globals + codepage + filepass + datemode + make_boundsheets(offsets) + eof
    return _pack_ole2_workbook(globals_stream + b"".join(sheet_blobs))

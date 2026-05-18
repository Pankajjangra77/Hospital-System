import io

import pytest
from fastapi import UploadFile

from app.services.csv_parser import CSVParseError, parse_csv


def _upload(content: str, filename: str = "hospitals.csv") -> UploadFile:
    return UploadFile(filename=filename, file=io.BytesIO(content.encode("utf-8")))


def _upload_bytes(content: bytes) -> UploadFile:
    return UploadFile(filename="hospitals.csv", file=io.BytesIO(content))


# ─── structural / file-level errors ──────────────────────────────────────────


@pytest.mark.asyncio
async def test_empty_file_rejected() -> None:
    with pytest.raises(CSVParseError, match="empty"):
        await parse_csv(_upload(""))


@pytest.mark.asyncio
async def test_header_only_rejected() -> None:
    with pytest.raises(CSVParseError, match="no data rows"):
        await parse_csv(_upload("name,address,phone\n"))


@pytest.mark.asyncio
async def test_missing_required_column_rejected() -> None:
    with pytest.raises(CSVParseError, match="missing.*address"):
        await parse_csv(_upload("name,phone\nHospital A,555-1234\n"))


@pytest.mark.asyncio
async def test_exceeds_max_rows_rejected() -> None:
    lines = "name,address\n" + "".join(f"H{i},A{i}\n" for i in range(21))
    with pytest.raises(CSVParseError, match="exceeds maximum"):
        await parse_csv(_upload(lines))


@pytest.mark.asyncio
async def test_wrong_file_extension_rejected() -> None:
    with pytest.raises(CSVParseError, match="must be a CSV"):
        await parse_csv(UploadFile(filename="data.xlsx", file=io.BytesIO(b"name,address\nA,B\n")))


@pytest.mark.asyncio
async def test_non_utf8_encoding_rejected() -> None:
    with pytest.raises(CSVParseError, match="encoding"):
        await parse_csv(_upload_bytes(b"name,address\n\xff\xfe,B\n"))


# ─── row-level validation errors ─────────────────────────────────────────────


@pytest.mark.asyncio
async def test_blank_required_name_rejected() -> None:
    with pytest.raises(CSVParseError, match="row 1.*name"):
        await parse_csv(_upload("name,address\n,123 Main\n"))


@pytest.mark.asyncio
async def test_invalid_phone_format_rejected() -> None:
    with pytest.raises(CSVParseError, match="row 1.*phone"):
        await parse_csv(_upload("name,address,phone\nH,A,notphone\n"))


# ─── happy path ───────────────────────────────────────────────────────────────


@pytest.mark.asyncio
async def test_exactly_20_rows_accepted() -> None:
    """Boundary: max is 20, so 20 must succeed."""
    lines = "name,address\n" + "".join(f"H{i},Addr{i}\n" for i in range(20))
    rows = await parse_csv(_upload(lines))
    assert len(rows) == 20


@pytest.mark.asyncio
async def test_extra_columns_ignored_and_phone_optional() -> None:
    rows = await parse_csv(_upload("name,address,notes\nA,B,extra\n"))
    assert rows[0].phone is None

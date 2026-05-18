from __future__ import annotations

import csv
import io
from typing import Optional

from fastapi import UploadFile

from app.core.config import settings
from app.models.schemas import HospitalRow
from app.utils.validators import is_valid_phone, normalize_phone

REQUIRED_COLUMNS = {"name", "address"}
ALLOWED_EXTENSIONS = {".csv"}


class CSVParseError(ValueError):
    """Raised when the uploaded CSV file fails validation."""


async def parse_csv(upload: UploadFile) -> list[HospitalRow]:
    """
    Validate and parse a CSV UploadFile into a list of HospitalRow objects.

    Raises:
        CSVParseError: if any structural or row-level validation fails.
    """
    _validate_filename(upload.filename)
    raw_bytes = await upload.read()
    text = _decode(raw_bytes)
    return _parse_text(text)


def _validate_filename(filename: Optional[str]) -> None:
    if not filename:
        return
    ext = ("." + filename.rsplit(".", 1)[-1].lower()) if "." in filename else ""
    if ext not in ALLOWED_EXTENSIONS:
        raise CSVParseError(f"File must be a CSV (.csv), got '{filename}'.")


def _decode(raw: bytes) -> str:
    if not raw.strip():
        raise CSVParseError("File is empty.")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError as exc:
        raise CSVParseError(
            "File encoding error: file must be UTF-8 encoded."
        ) from exc


def _parse_text(text: str) -> list[HospitalRow]:
    reader = csv.DictReader(io.StringIO(text))

    if reader.fieldnames is None:
        raise CSVParseError("File is empty.")

    headers = {h.strip().lower() for h in reader.fieldnames}
    missing = REQUIRED_COLUMNS - headers
    if missing:
        raise CSVParseError(
            f"CSV missing required column(s): {', '.join(sorted(missing))}."
        )

    rows: list[HospitalRow] = []
    for i, raw_row in enumerate(reader, start=1):
        # Normalise keys and values; handle None values
        row = {
            k.strip().lower(): (v or "").strip()
            for k, v in raw_row.items()
            if k is not None
        }

        name = row.get("name", "")
        address = row.get("address", "")
        phone_raw: Optional[str] = row.get("phone") or None

        if not name:
            raise CSVParseError(
                f"Validation error on row {i}: 'name' is required."
            )
        if not address:
            raise CSVParseError(
                f"Validation error on row {i}: 'address' is required."
            )
        if phone_raw and not is_valid_phone(phone_raw):
            raise CSVParseError(
                f"Validation error on row {i}: 'phone' format is invalid"
                f" ('{phone_raw}')."
            )

        rows.append(
            HospitalRow(
                row=i,
                name=name,
                address=address,
                phone=normalize_phone(phone_raw),
            )
        )

    if not rows:
        raise CSVParseError("CSV has no data rows (header only).")
    if len(rows) > settings.max_csv_rows:
        raise CSVParseError(
            f"CSV exceeds maximum of {settings.max_csv_rows} hospitals"
            f" (got {len(rows)})."
        )
    return rows

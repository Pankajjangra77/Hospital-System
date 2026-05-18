import pytest
from unittest.mock import AsyncMock

from app.models.schemas import HospitalRow
from app.services.external_api import ExternalAPIError
from app.services.hospital_service import process_bulk
from app.storage.memory_store import BatchStore


def make_rows(n: int) -> list[HospitalRow]:
    return [HospitalRow(row=i + 1, name=f"H{i}", address=f"Addr{i}") for i in range(n)]


def _ok(row: HospitalRow, i: int, batch_id: str) -> dict:
    return {"id": i, "name": row.name, "address": row.address,
            "creation_batch_id": batch_id, "active": False, "created_at": "2025-01-01T00:00:00Z"}


@pytest.mark.asyncio
async def test_all_success_activates_and_marks_hospitals() -> None:
    store = BatchStore()
    rows = make_rows(3)
    api = AsyncMock()
    api.create_hospital.side_effect = [_ok(r, i, "b") for i, r in enumerate(rows, 1)]
    api.activate_batch.return_value = True

    await process_bulk("b", rows, store, api, max_concurrent=3)

    record = await store.get("b")
    assert record["batch_activated"] is True
    assert record["failed_hospitals"] == 0
    for h in record["hospitals"]:
        assert h.status == "created_and_activated"


@pytest.mark.asyncio
async def test_partial_failure_skips_activation() -> None:
    """If even one hospital fails, activation must NOT be called."""
    store = BatchStore()
    rows = make_rows(2)

    async def create(row: HospitalRow, batch_id: str, **_) -> dict:
        if row.row == 2:
            raise ExternalAPIError("err", status_code=500)
        return _ok(row, 1, batch_id)

    api = AsyncMock()
    api.create_hospital.side_effect = create

    await process_bulk("b", rows, store, api, max_concurrent=2)

    record = await store.get("b")
    assert record["batch_activated"] is False
    assert record["failed_hospitals"] == 1
    api.activate_batch.assert_not_called()


@pytest.mark.asyncio
async def test_activation_failure_surfaces_as_not_activated() -> None:
    """All hospitals created but activation call fails — must not raise, just surface False."""
    store = BatchStore()
    rows = make_rows(2)
    api = AsyncMock()
    api.create_hospital.side_effect = [_ok(r, i, "b") for i, r in enumerate(rows, 1)]
    api.activate_batch.side_effect = ExternalAPIError("timeout", 503)

    await process_bulk("b", rows, store, api, max_concurrent=2)

    record = await store.get("b")
    assert record["batch_activated"] is False
    assert record["processed_hospitals"] == 2

import asyncio

import pytest

from app.models.schemas import BatchStatus, HospitalCreateStatus, HospitalResult
from app.storage.memory_store import BatchStore


@pytest.fixture
def store() -> BatchStore:
    return BatchStore()


@pytest.mark.asyncio
async def test_unknown_batch_returns_none(store: BatchStore) -> None:
    assert await store.get("no-such-id") is None


@pytest.mark.asyncio
async def test_finalize_derives_status_from_counters(store: BatchStore) -> None:
    """COMPLETED / PARTIAL_FAILURE / FAILED must be set based on success/failure mix."""
    # All succeed → COMPLETED
    await store.create("all-ok", total=1)
    await store.finalize("all-ok", activated=True, elapsed=1.0)
    assert (await store.get("all-ok"))["status"] == BatchStatus.COMPLETED

    # Mix → PARTIAL_FAILURE
    await store.create("mixed", total=2)
    await store.append_result("mixed", HospitalResult(row=1, hospital_id=1, name="H", status=HospitalCreateStatus.CREATED))
    await store.append_result("mixed", HospitalResult(row=2, name="H2", status=HospitalCreateStatus.FAILED, error="err"))
    await store.finalize("mixed", activated=False, elapsed=2.0)
    assert (await store.get("mixed"))["status"] == BatchStatus.PARTIAL_FAILURE

    # All fail → FAILED
    await store.create("all-fail", total=1)
    await store.append_result("all-fail", HospitalResult(row=1, name="H", status=HospitalCreateStatus.FAILED, error="err"))
    await store.finalize("all-fail", activated=False, elapsed=1.0)
    assert (await store.get("all-fail"))["status"] == BatchStatus.FAILED


@pytest.mark.asyncio
async def test_concurrent_writes_are_safe(store: BatchStore) -> None:
    """10 concurrent appends must all land without data loss."""
    await store.create("concurrent", total=10)
    results = [
        HospitalResult(row=i, hospital_id=i, name=f"H{i}", status=HospitalCreateStatus.CREATED_AND_ACTIVATED)
        for i in range(10)
    ]
    await asyncio.gather(*[store.append_result("concurrent", r) for r in results])
    record = await store.get("concurrent")
    assert len(record["hospitals"]) == 10
    assert record["processed_hospitals"] == 10


@pytest.mark.asyncio
async def test_mark_activated_promotes_created_status(store: BatchStore) -> None:
    await store.create("activate", total=1)
    await store.append_result("activate", HospitalResult(row=1, hospital_id=5, name="H", status=HospitalCreateStatus.CREATED))
    await store.mark_activated("activate")
    record = await store.get("activate")
    assert record["hospitals"][0].status == HospitalCreateStatus.CREATED_AND_ACTIVATED

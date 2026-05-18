from __future__ import annotations

import asyncio
import logging
import time

from app.models.schemas import HospitalCreateStatus, HospitalResult, HospitalRow
from app.services.external_api import ExternalAPIError, HospitalAPIClient
from app.storage.memory_store import BatchStore

logger = logging.getLogger(__name__)


async def _create_one(
    row: HospitalRow,
    batch_id: str,
    api: HospitalAPIClient,
    store: BatchStore,
    sem: asyncio.Semaphore,
) -> None:
    """Create a single hospital and record the result in the store."""
    async with sem:
        try:
            data = await api.create_hospital(row, batch_id=batch_id)
            result = HospitalResult(
                row=row.row,
                hospital_id=data["id"],
                name=row.name,
                status=HospitalCreateStatus.CREATED,
            )
        except ExternalAPIError as exc:
            logger.error("Row %d failed: %s", row.row, exc)
            result = HospitalResult(
                row=row.row,
                name=row.name,
                status=HospitalCreateStatus.FAILED,
                error="Processing failed. Please retry.",
            )
        await store.append_result(batch_id, result)


async def process_bulk(
    batch_id: str,
    rows: list[HospitalRow],
    store: BatchStore,
    api: HospitalAPIClient,
    max_concurrent: int = 5,
) -> None:
    """
    Orchestrate bulk hospital creation for a batch.

    Steps:
    1. Initialise batch record in the store.
    2. Concurrently create all hospitals (semaphore-gated).
    3. If all succeeded, activate the batch.
    4. Finalise the batch record with outcome and elapsed time.

    Activation is only attempted when every hospital was created successfully.
    A failed activation is surfaced as batch_activated=False in the final record.
    """
    start = time.monotonic()
    await store.create(batch_id, total=len(rows))

    sem = asyncio.Semaphore(max_concurrent)
    await asyncio.gather(
        *[_create_one(r, batch_id, api, store, sem) for r in rows]
    )

    record = await store.get(batch_id)
    activated = False

    if record and record["failed_hospitals"] == 0:
        try:
            activated = await api.activate_batch(batch_id)
            await store.mark_activated(batch_id)
        except ExternalAPIError as exc:
            logger.error(
                "Batch activation failed for %s: %s", batch_id, exc
            )

    elapsed = time.monotonic() - start
    await store.finalize(batch_id, activated=activated, elapsed=elapsed)

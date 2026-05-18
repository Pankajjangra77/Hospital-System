from __future__ import annotations

import asyncio
import time
from typing import Any, Optional

from app.models.schemas import BatchStatus, HospitalCreateStatus, HospitalResult


class BatchStore:
    """
    Thread-safe (asyncio.Lock) in-memory store for batch processing state.

    Each batch record is a plain dict with the same keys as BulkCreateResponse
    plus an internal 'started_at' monotonic timestamp.
    """

    def __init__(self) -> None:
        self._store: dict[str, dict[str, Any]] = {}
        self._lock = asyncio.Lock()

    async def create(self, batch_id: str, total: int) -> None:
        """Initialise a new batch record in PROCESSING state."""
        async with self._lock:
            self._store[batch_id] = {
                "batch_id": batch_id,
                "status": BatchStatus.PROCESSING,
                "total_hospitals": total,
                "processed_hospitals": 0,
                "failed_hospitals": 0,
                "processing_time_seconds": None,
                "batch_activated": False,
                "hospitals": [],
                "started_at": time.monotonic(),
            }

    async def get(self, batch_id: str) -> Optional[dict[str, Any]]:
        """Return a shallow copy of the batch record, or None if not found."""
        async with self._lock:
            record = self._store.get(batch_id)
            return dict(record) if record else None

    async def append_result(self, batch_id: str, result: HospitalResult) -> None:
        """Append a per-hospital result and update success/failure counters."""
        async with self._lock:
            record = self._store[batch_id]
            record["hospitals"].append(result)
            if result.status in (
                "created",
                "created_and_activated",
            ):
                record["processed_hospitals"] += 1
            else:
                record["failed_hospitals"] += 1

    async def finalize(
        self,
        batch_id: str,
        activated: bool,
        elapsed: float,
    ) -> None:
        """
        Set final status based on failure counts.
        - All succeeded → COMPLETED
        - None succeeded → FAILED
        - Mixed → PARTIAL_FAILURE
        """
        async with self._lock:
            record = self._store[batch_id]
            record["batch_activated"] = activated
            record["processing_time_seconds"] = round(elapsed, 2)
            if record["failed_hospitals"] == 0:
                record["status"] = BatchStatus.COMPLETED
            elif record["processed_hospitals"] == 0:
                record["status"] = BatchStatus.FAILED
            else:
                record["status"] = BatchStatus.PARTIAL_FAILURE

    async def mark_activated(self, batch_id: str) -> None:
        """Promote all CREATED results to CREATED_AND_ACTIVATED after activation."""
        async with self._lock:
            record = self._store[batch_id]
            for h in record["hospitals"]:
                if h.status == HospitalCreateStatus.CREATED:
                    h.status = HospitalCreateStatus.CREATED_AND_ACTIVATED

    async def all_batch_ids(self) -> list[str]:
        async with self._lock:
            return list(self._store.keys())

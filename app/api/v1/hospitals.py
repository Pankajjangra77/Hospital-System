from __future__ import annotations

import asyncio
import uuid

from fastapi import APIRouter, BackgroundTasks, File, HTTPException, UploadFile, WebSocket, WebSocketDisconnect

from app.core.config import settings
from app.models.schemas import (
    BatchStatus,
    BulkCreateInitialResponse,
    BulkCreateResponse,
    ResumeResponse,
    ValidationResult,
)
from app.services.csv_parser import CSVParseError, parse_csv
from app.services.external_api import HospitalAPIClient
from app.services.hospital_service import process_bulk
from app.storage.memory_store import BatchStore

router = APIRouter(prefix="/hospitals", tags=["hospitals"])

# Module-level store — shared across all requests in the same process
store = BatchStore()


def _get_api_client() -> HospitalAPIClient:
    return HospitalAPIClient(
        base_url=settings.hospital_api_base_url,
        timeout=settings.request_timeout_seconds,
        max_retries=settings.retry_max_attempts,
        base_delay=settings.retry_base_delay_seconds,
    )


async def _run_bulk(
    batch_id: str,
    rows: list,
    api: HospitalAPIClient,
) -> None:
    """Background coroutine: enter API client context, run orchestration."""
    async with api:
        await process_bulk(
            batch_id,
            rows,
            store,
            api,
            max_concurrent=settings.max_concurrent_requests,
        )


@router.post(
    "/bulk",
    response_model=BulkCreateInitialResponse,
    status_code=202,
    summary="Bulk create hospitals from CSV",
)
async def bulk_create(
    background_tasks: BackgroundTasks,
    file: UploadFile = File(...),
) -> BulkCreateInitialResponse:
    """
    Accept a CSV file upload and kick off background processing.

    CSV columns: name (required), address (required), phone (optional).
    Maximum 20 rows per upload.

    Returns a batch_id immediately. Poll GET /hospitals/bulk/{batch_id}/status
    for progress and final results.
    """
    try:
        rows = await parse_csv(file)
    except CSVParseError as exc:
        raise HTTPException(status_code=422, detail=str(exc))

    batch_id = str(uuid.uuid4())
    api = _get_api_client()
    background_tasks.add_task(_run_bulk, batch_id, rows, api)

    return BulkCreateInitialResponse(
        batch_id=batch_id,
        status=BatchStatus.PENDING,
        total_hospitals=len(rows),
        message=(
            f"Processing started. "
            f"Poll /api/v1/hospitals/bulk/{batch_id}/status for results."
        ),
    )


@router.post(
    "/bulk/validate",
    response_model=ValidationResult,
    summary="Validate a CSV file without processing it",
)
async def validate_csv(
    file: UploadFile = File(...),
) -> ValidationResult:
    """
    Validate CSV format and return per-row details without creating any hospitals.
    Useful for preflight checks before bulk upload.
    """
    try:
        rows = await parse_csv(file)
        return ValidationResult(valid=True, total_rows=len(rows), rows=rows)
    except CSVParseError as exc:
        return ValidationResult(
            valid=False,
            total_rows=0,
            errors=[{"detail": str(exc)}],
        )


@router.get(
    "/bulk/{batch_id}/status",
    response_model=BulkCreateResponse,
    summary="Poll batch processing status",
)
async def get_batch_status(batch_id: str) -> BulkCreateResponse:
    """
    Return the current state of a batch, including per-hospital results
    once processing completes.
    """
    record = await store.get(batch_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Batch not found.")
    return BulkCreateResponse(
        **{k: v for k, v in record.items() if k != "started_at"}
    )


@router.post(
    "/bulk/{batch_id}/resume",
    response_model=ResumeResponse,
    summary="Resume failed hospitals in an existing batch",
)
async def resume_batch(
    batch_id: str,
    background_tasks: BackgroundTasks,
) -> ResumeResponse:
    """
    Retry only the failed hospitals from a previously started batch.

    - Returns 404 if the batch_id does not exist.
    - Returns 200 with resumed_hospitals=0 if the batch already completed.
    - Returns 400 if the batch has no failed hospitals to resume.
    """
    record = await store.get(batch_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Batch not found.")

    if record["status"] == BatchStatus.COMPLETED:
        return ResumeResponse(
            batch_id=batch_id,
            resumed_hospitals=0,
            message="Batch already completed successfully.",
        )

    failed_results = [
        h for h in record["hospitals"] if h.status == "failed"
    ]
    if not failed_results:
        raise HTTPException(
            status_code=400,
            detail="No failed hospitals to resume in this batch.",
        )

    # Build HospitalRow objects from the stored HospitalResult objects
    from app.models.schemas import HospitalRow

    resume_rows = [
        HospitalRow(row=h.row, name=h.name, address=h.name)
        for h in failed_results
    ]

    api = _get_api_client()
    background_tasks.add_task(_run_bulk, batch_id, resume_rows, api)

    return ResumeResponse(
        batch_id=batch_id,
        resumed_hospitals=len(resume_rows),
        message=(
            f"Resuming {len(resume_rows)} failed hospital(s). "
            f"Poll /api/v1/hospitals/bulk/{batch_id}/status for results."
        ),
    )


@router.websocket("/bulk/{batch_id}/ws")
async def batch_progress_ws(websocket: WebSocket, batch_id: str) -> None:
    """
    WebSocket endpoint for real-time batch progress updates.

    Sends a JSON progress message every second until the batch reaches
    a terminal state (completed, failed, partial_failure).
    """
    await websocket.accept()
    try:
        while True:
            record = await store.get(batch_id)
            if record is None:
                await websocket.send_json({"error": "Batch not found."})
                break

            await websocket.send_json(
                {
                    "batch_id": batch_id,
                    "status": record["status"],
                    "processed": record["processed_hospitals"],
                    "failed": record["failed_hospitals"],
                    "total": record["total_hospitals"],
                }
            )

            if record["status"] in (
                BatchStatus.COMPLETED,
                BatchStatus.FAILED,
                BatchStatus.PARTIAL_FAILURE,
            ):
                break

            await asyncio.sleep(1)
    except WebSocketDisconnect:
        pass

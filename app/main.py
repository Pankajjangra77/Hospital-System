from __future__ import annotations

from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

from app.api.v1.hospitals import router as hospitals_router

app = FastAPI(
    title="Hospital Bulk Processing API",
    version="1.0.0",
    description=(
        "Bulk CSV ingestion for the Hospital Directory. "
        "Accepts multipart CSV uploads, creates hospital records in parallel "
        "via the upstream Hospital Directory API, and activates the batch on "
        "success."
    ),
)

app.include_router(hospitals_router, prefix="/api/v1")


@app.exception_handler(Exception)
async def generic_exception_handler(
    request: Request, exc: Exception
) -> JSONResponse:
    return JSONResponse(
        status_code=500,
        content={"detail": "An unexpected error occurred."},
    )


@app.get("/health", tags=["health"])
async def health() -> dict:
    return {"status": "ok"}

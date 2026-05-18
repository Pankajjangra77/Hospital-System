from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class BatchStatus(str, Enum):
    PENDING = "pending"
    PROCESSING = "processing"
    COMPLETED = "completed"
    PARTIAL_FAILURE = "partial_failure"
    FAILED = "failed"


class HospitalCreateStatus(str, Enum):
    CREATED_AND_ACTIVATED = "created_and_activated"
    CREATED = "created"
    FAILED = "failed"
    VALIDATION_ERROR = "validation_error"
    SKIPPED = "skipped"


class HospitalRow(BaseModel):
    row: int
    name: str
    address: str
    phone: Optional[str] = None


class HospitalResult(BaseModel):
    row: int
    hospital_id: Optional[int] = None
    name: str
    status: HospitalCreateStatus
    error: Optional[str] = None


class BulkCreateResponse(BaseModel):
    batch_id: str
    status: BatchStatus
    total_hospitals: int
    processed_hospitals: int
    failed_hospitals: int
    processing_time_seconds: Optional[float] = None
    batch_activated: bool
    hospitals: list[HospitalResult] = Field(default_factory=list)


class BulkCreateInitialResponse(BaseModel):
    batch_id: str
    status: BatchStatus
    total_hospitals: int
    message: str


class ValidationResult(BaseModel):
    valid: bool
    total_rows: int
    errors: list[dict] = Field(default_factory=list)
    rows: list[HospitalRow] = Field(default_factory=list)


class ResumeResponse(BaseModel):
    batch_id: str
    resumed_hospitals: int
    message: str

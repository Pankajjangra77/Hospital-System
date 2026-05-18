from app.models.schemas import BatchStatus, BulkCreateResponse, HospitalCreateStatus


def test_batch_status_serialises_as_string() -> None:
    """Enum values must serialise as plain strings for JSON responses."""
    assert BatchStatus.COMPLETED == "completed"
    assert BatchStatus.PARTIAL_FAILURE == "partial_failure"


def test_hospital_create_status_serialises_as_string() -> None:
    assert HospitalCreateStatus.CREATED_AND_ACTIVATED == "created_and_activated"
    assert HospitalCreateStatus.FAILED == "failed"


def test_bulk_response_hospitals_default_to_empty_list() -> None:
    r = BulkCreateResponse(
        batch_id="abc",
        status=BatchStatus.PROCESSING,
        total_hospitals=5,
        processed_hospitals=0,
        failed_hospitals=0,
        batch_activated=False,
    )
    assert r.hospitals == []
    assert r.processing_time_seconds is None

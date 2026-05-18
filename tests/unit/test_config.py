from app.core.config import Settings


def test_defaults_match_spec() -> None:
    """All limits specified in the assignment must match defaults."""
    s = Settings()
    assert s.max_csv_rows == 20
    assert s.max_concurrent_requests == 5
    assert s.retry_max_attempts == 3

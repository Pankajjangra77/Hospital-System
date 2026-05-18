import pytest
import respx
import httpx

from app.services.external_api import ExternalAPIError, HospitalAPIClient
from app.models.schemas import HospitalRow


@pytest.fixture
def client() -> HospitalAPIClient:
    return HospitalAPIClient(
        base_url="https://test-api.example.com",
        timeout=5.0,
        max_retries=3,
        base_delay=0.01,
    )


def _hospital_json(hospital_id: int = 42, batch_id: str = "batch-1") -> dict:
    return {
        "id": hospital_id, "name": "H", "address": "A",
        "creation_batch_id": batch_id, "active": False,
        "created_at": "2025-01-01T00:00:00Z",
    }


@pytest.mark.asyncio
async def test_retries_on_503_then_succeeds(client: HospitalAPIClient) -> None:
    """First call 503, second call 201 — must succeed on retry."""
    row = HospitalRow(row=1, name="H", address="A")
    call_count = 0

    with respx.mock:
        def flaky(request: httpx.Request) -> httpx.Response:
            nonlocal call_count
            call_count += 1
            return httpx.Response(503) if call_count < 2 else httpx.Response(201, json=_hospital_json())

        respx.post("https://test-api.example.com/hospitals/").mock(side_effect=flaky)
        result = await client.create_hospital(row, batch_id="b", retry_delay=0.001)

    assert result["id"] == 42
    assert call_count == 2


@pytest.mark.asyncio
async def test_non_retryable_4xx_raises_immediately(client: HospitalAPIClient) -> None:
    """422 must not be retried — raise ExternalAPIError immediately."""
    row = HospitalRow(row=1, name="H", address="A")
    with respx.mock:
        respx.post("https://test-api.example.com/hospitals/").mock(
            return_value=httpx.Response(422, json={"detail": "bad data"})
        )
        with pytest.raises(ExternalAPIError, match="422"):
            await client.create_hospital(row, batch_id="b")


@pytest.mark.asyncio
async def test_exhausted_retries_raises(client: HospitalAPIClient) -> None:
    """Persistent 503 must eventually raise after max_retries."""
    row = HospitalRow(row=1, name="H", address="A")
    with respx.mock:
        respx.post("https://test-api.example.com/hospitals/").mock(
            return_value=httpx.Response(503)
        )
        with pytest.raises(ExternalAPIError):
            await client.create_hospital(row, batch_id="b", retry_delay=0.001)


@pytest.mark.asyncio
async def test_activate_batch_raises_on_error(client: HospitalAPIClient) -> None:
    with respx.mock:
        respx.patch("https://test-api.example.com/hospitals/batch/b/activate").mock(
            return_value=httpx.Response(500)
        )
        with pytest.raises(ExternalAPIError, match="500"):
            await client.activate_batch("b")

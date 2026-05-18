import asyncio
import io

import httpx
import pytest
import respx
from httpx import AsyncClient

BASE = "https://hospital-directory.onrender.com"


@pytest.mark.asyncio
async def test_health_check(ac: AsyncClient) -> None:
    assert (await ac.get("/health")).json()["status"] == "ok"


@pytest.mark.asyncio
async def test_unknown_batch_id_returns_404(ac: AsyncClient) -> None:
    response = await ac.get(
        "/api/v1/hospitals/bulk/00000000-0000-0000-0000-000000000000/status"
    )
    assert response.status_code == 404


@pytest.mark.asyncio
async def test_status_reflects_completed_batch(ac: AsyncClient) -> None:
    """Full round-trip: create batch, wait for background task, assert status."""
    content = b"name,address\nCity General,1 Park Ave\n"

    with respx.mock(base_url=BASE, assert_all_called=False) as mock:
        mock.post("/hospitals/").mock(return_value=httpx.Response(201, json={
            "id": 77, "name": "City General", "address": "1 Park Ave",
            "creation_batch_id": "ignored", "active": False,
            "created_at": "2025-01-01T00:00:00Z",
        }))
        mock.patch(url__regex=r".*/hospitals/batch/.+/activate").mock(
            return_value=httpx.Response(200, json={})
        )

        resp = await ac.post(
            "/api/v1/hospitals/bulk",
            files={"file": ("hospitals.csv", io.BytesIO(content), "text/csv")},
        )
        assert resp.status_code == 202
        batch_id = resp.json()["batch_id"]

        await asyncio.sleep(0.5)  # let background task finish

        status = await ac.get(f"/api/v1/hospitals/bulk/{batch_id}/status")

    assert status.status_code == 200
    data = status.json()
    assert data["batch_id"] == batch_id
    assert data["total_hospitals"] == 1
    assert data["status"] == "completed"
    assert data["batch_activated"] is True


@pytest.mark.asyncio
async def test_resume_unknown_batch_returns_404(ac: AsyncClient) -> None:
    response = await ac.post("/api/v1/hospitals/bulk/no-such-batch/resume")
    assert response.status_code == 404

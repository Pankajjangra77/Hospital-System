import io

import httpx
import pytest
import respx
from httpx import AsyncClient

BASE = "https://hospital-directory.onrender.com"


def _mock_hospital(hospital_id: int, name: str) -> httpx.Response:
    return httpx.Response(201, json={
        "id": hospital_id, "name": name, "address": "A",
        "creation_batch_id": "any", "active": False,
        "created_at": "2025-01-01T00:00:00Z",
    })


@pytest.mark.asyncio
async def test_valid_csv_returns_202_with_batch_id(ac: AsyncClient) -> None:
    content = b"name,address\nGeneral Hospital,123 Main St\n"
    with respx.mock(base_url=BASE, assert_all_called=False) as mock:
        mock.post("/hospitals/").mock(return_value=_mock_hospital(1, "General Hospital"))
        mock.patch(url__regex=r".*/hospitals/batch/.+/activate").mock(
            return_value=httpx.Response(200, json={})
        )
        response = await ac.post(
            "/api/v1/hospitals/bulk",
            files={"file": ("hospitals.csv", io.BytesIO(content), "text/csv")},
        )

    assert response.status_code == 202
    data = response.json()
    assert "batch_id" in data
    assert data["total_hospitals"] == 1
    assert data["status"] == "pending"


@pytest.mark.parametrize("content,label", [
    (b"", "empty file"),
    (b"name,address\n" + b"".join(f"H{i},A{i}\n".encode() for i in range(21)), "21 rows"),
    (b"name,phone\nH,555-1234\n", "missing address column"),
])
@pytest.mark.asyncio
async def test_invalid_csv_returns_422(ac: AsyncClient, content: bytes, label: str) -> None:
    response = await ac.post(
        "/api/v1/hospitals/bulk",
        files={"file": ("hospitals.csv", io.BytesIO(content), "text/csv")},
    )
    assert response.status_code == 422, f"Expected 422 for: {label}"

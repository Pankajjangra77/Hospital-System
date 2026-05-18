import io

import pytest
from httpx import AsyncClient


@pytest.mark.asyncio
async def test_valid_csv_returns_true_with_rows(ac: AsyncClient) -> None:
    content = b"name,address,phone\nGeneral,123 Main,555-1234\n"
    response = await ac.post(
        "/api/v1/hospitals/bulk/validate",
        files={"file": ("hospitals.csv", io.BytesIO(content), "text/csv")},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is True
    assert data["total_rows"] == 1


@pytest.mark.parametrize("content,expected_fragment", [
    (b"name,phone\nH,555-1234\n", "address"),         # missing required column
    (b"", "empty"),                                    # empty file
    (b"name,address\n" + b"".join(f"H{i},A{i}\n".encode() for i in range(21)), "exceeds"),  # too many rows
])
@pytest.mark.asyncio
async def test_invalid_csv_returns_false_with_error(
    ac: AsyncClient, content: bytes, expected_fragment: str
) -> None:
    response = await ac.post(
        "/api/v1/hospitals/bulk/validate",
        files={"file": ("hospitals.csv", io.BytesIO(content), "text/csv")},
    )
    assert response.status_code == 200
    data = response.json()
    assert data["valid"] is False
    assert expected_fragment in data["errors"][0]["detail"].lower()

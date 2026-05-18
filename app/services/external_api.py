from __future__ import annotations

import asyncio
import logging
from typing import Any, Optional

import httpx

from app.models.schemas import HospitalRow

logger = logging.getLogger(__name__)

RETRYABLE_STATUS_CODES = {429, 500, 502, 503, 504}


class ExternalAPIError(RuntimeError):
    """Raised when the upstream Hospital Directory API returns an error."""

    def __init__(self, message: str, status_code: Optional[int] = None) -> None:
        super().__init__(message)
        self.status_code = status_code


class HospitalAPIClient:
    """
    Async HTTP client for the Hospital Directory API.

    Usage:
        async with HospitalAPIClient(base_url=...) as client:
            data = await client.create_hospital(row, batch_id="uuid")
            await client.activate_batch("uuid")
    """

    def __init__(
        self,
        base_url: str,
        timeout: float = 30.0,
        max_retries: int = 3,
        base_delay: float = 1.0,
    ) -> None:
        self._base_url = base_url.rstrip("/")
        self._timeout = timeout
        self._max_retries = max_retries
        self._base_delay = base_delay
        self._client: Optional[httpx.AsyncClient] = None

    async def __aenter__(self) -> "HospitalAPIClient":
        self._client = httpx.AsyncClient(
            base_url=self._base_url,
            timeout=self._timeout,
        )
        return self

    async def __aexit__(self, *_: Any) -> None:
        if self._client:
            await self._client.aclose()

    def _get_client(self) -> httpx.AsyncClient:
        """Return the shared httpx client, creating it lazily if needed."""
        if self._client is None:
            self._client = httpx.AsyncClient(
                base_url=self._base_url,
                timeout=self._timeout,
            )
        return self._client

    async def create_hospital(
        self,
        row: HospitalRow,
        batch_id: str,
        retry_delay: Optional[float] = None,
    ) -> dict[str, Any]:
        """
        POST /hospitals/ with retry + exponential backoff.

        Args:
            row:         Validated hospital data.
            batch_id:    UUID for the batch this hospital belongs to.
            retry_delay: Base delay override (used in tests to speed up retries).

        Returns:
            The JSON body of the successful response.

        Raises:
            ExternalAPIError: on unrecoverable failure after all retries.
        """
        delay = retry_delay if retry_delay is not None else self._base_delay
        payload: dict[str, Any] = {
            "name": row.name,
            "address": row.address,
            "creation_batch_id": batch_id,
        }
        if row.phone:
            payload["phone"] = row.phone

        for attempt in range(self._max_retries + 1):
            try:
                response = await self._get_client().post("/hospitals/", json=payload)
            except httpx.RequestError as exc:
                if attempt == self._max_retries:
                    raise ExternalAPIError(
                        f"Network error after {attempt + 1} attempt(s)."
                    ) from exc
                await asyncio.sleep(delay * (2**attempt))
                continue

            if response.status_code in (200, 201):
                return response.json()

            if (
                response.status_code in RETRYABLE_STATUS_CODES
                and attempt < self._max_retries
            ):
                wait = delay * (2**attempt)
                logger.warning(
                    "Retryable %s on attempt %d/%d, retrying in %.1fs.",
                    response.status_code,
                    attempt + 1,
                    self._max_retries + 1,
                    wait,
                )
                await asyncio.sleep(wait)
                continue

            raise ExternalAPIError(
                f"External API returned {response.status_code}.",
                status_code=response.status_code,
            )

        raise ExternalAPIError("Max retries exhausted.")

    async def activate_batch(self, batch_id: str) -> bool:
        """
        PATCH /hospitals/batch/{batch_id}/activate.

        Returns:
            True on success.

        Raises:
            ExternalAPIError: on non-2xx response.
        """
        response = await self._get_client().patch(
            f"/hospitals/batch/{batch_id}/activate"
        )
        if response.status_code in (200, 204):
            return True
        raise ExternalAPIError(
            f"Activation failed with {response.status_code}.",
            status_code=response.status_code,
        )

    async def delete_batch(self, batch_id: str) -> None:
        """
        DELETE /hospitals/batch/{batch_id}.

        Raises:
            ExternalAPIError: on non-2xx/204 response.
        """
        response = await self._get_client().delete(
            f"/hospitals/batch/{batch_id}"
        )
        if response.status_code not in (200, 204):
            raise ExternalAPIError(
                f"Delete batch failed with {response.status_code}.",
                status_code=response.status_code,
            )

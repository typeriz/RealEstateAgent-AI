from __future__ import annotations

from typing import Any

import httpx

from app.core.config import settings


ALLOWED_QUERY_PARAMS = {
    "q",
    "limit",
    "offset",
    "minprice",
    "maxprice",
    "minbeds",
    "minbaths",
    "cities",
    "type",
    "status",
}


class SimplyRetsError(Exception):
    def __init__(self, *, status_code: int, message: str):
        self.status_code = status_code
        self.message = message
        super().__init__(message)


def fetch_listings(query_params: dict[str, str | int | float | None]) -> tuple[list[dict[str, Any]], int | None]:
    params = {key: value for key, value in query_params.items() if key in ALLOWED_QUERY_PARAMS and value not in {None, ""}}
    response = _request("GET", "/properties", params=params)
    total_count = response.headers.get("X-Total-Count") or response.headers.get("x-total-count")
    return response.json(), int(total_count) if total_count and total_count.isdigit() else None


def fetch_listing_detail(mls_id: str) -> dict[str, Any]:
    response = _request("GET", f"/properties/{mls_id}")
    return response.json()


def _request(method: str, path: str, *, params: dict[str, Any] | None = None) -> httpx.Response:
    url = f"{settings.simplyrets_base_url.rstrip('/')}{path}"
    with httpx.Client(timeout=20.0, auth=(settings.simplyrets_user, settings.simplyrets_password)) as client:
        response = client.request(method, url, params=params)
    if response.status_code >= 400:
        message = _extract_error(response)
        raise SimplyRetsError(status_code=response.status_code, message=message)
    return response


def _extract_error(response: httpx.Response) -> str:
    try:
        payload = response.json()
        if isinstance(payload, dict):
            return str(payload.get("message") or payload.get("error") or payload)
        return str(payload)
    except Exception:
        return response.text or "SimplyRETS request failed"

from __future__ import annotations

import json
from dataclasses import dataclass
from typing import Any, Iterator

import requests


def _normalize_base_url(base_url: str) -> str:
    candidate = base_url.rstrip("/")
    if candidate.endswith("/api"):
        return candidate
    return f"{candidate}/api"


def _extract_error_message(payload: Any) -> str | None:
    if payload is None:
        return None
    if isinstance(payload, str):
        text = payload.strip()
        return text or None
    if isinstance(payload, list):
        items = [_extract_error_message(item) for item in payload]
        messages = [item for item in items if item]
        return ", ".join(messages) if messages else None
    if isinstance(payload, dict):
        for key in ("detail", "message", "error"):
            message = _extract_error_message(payload.get(key))
            if message:
                return message
    return None


class APIError(RuntimeError):
    def __init__(self, status_code: int, message: str, payload: Any = None):
        super().__init__(message)
        self.status_code = status_code
        self.payload = payload


@dataclass
class StreamEvent:
    event: str
    payload: Any


class APIClient:
    def __init__(self, base_url: str, token: str | None = None, timeout: float = 30.0):
        self.base_url = _normalize_base_url(base_url)
        self.timeout = timeout
        self.token = token
        self._session = requests.Session()

    def set_token(self, token: str | None) -> None:
        self.token = token

    def _url(self, path: str) -> str:
        if path.startswith("http://") or path.startswith("https://"):
            return path
        if path.startswith("/api/"):
            return f"{self.base_url[:-4]}{path}"
        if path.startswith("/"):
            return f"{self.base_url}{path}"
        return f"{self.base_url}/{path}"

    def _headers(self, *, json_body: bool = True, extra: dict[str, str] | None = None) -> dict[str, str]:
        headers: dict[str, str] = {}
        if json_body:
            headers["Content-Type"] = "application/json"
        if self.token:
            headers["Authorization"] = f"Bearer {self.token}"
        if extra:
            headers.update(extra)
        return headers

    def _raise_for_response(self, response: requests.Response) -> None:
        try:
            payload = response.json()
        except ValueError:
            payload = response.text.strip() or None
        message = _extract_error_message(payload) or response.reason or f"Request failed with {response.status_code}"
        raise APIError(response.status_code, message, payload)

    def request(
        self,
        method: str,
        path: str,
        *,
        params: dict[str, Any] | None = None,
        json_body: Any = None,
        headers: dict[str, str] | None = None,
        stream: bool = False,
    ) -> Any:
        response = self._session.request(
            method=method.upper(),
            url=self._url(path),
            params=params,
            json=json_body,
            headers=self._headers(json_body=json_body is not None, extra=headers),
            timeout=self.timeout,
            stream=stream,
        )
        if not response.ok:
            self._raise_for_response(response)
        if stream:
            return response
        content_type = response.headers.get("content-type", "")
        if "application/json" in content_type:
            return response.json()
        return response.text

    def get(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        return self.request("GET", path, params=params)

    def post(self, path: str, *, json_body: Any = None, params: dict[str, Any] | None = None) -> Any:
        return self.request("POST", path, params=params, json_body=json_body)

    def put(self, path: str, *, json_body: Any = None, params: dict[str, Any] | None = None) -> Any:
        return self.request("PUT", path, params=params, json_body=json_body)

    def delete(self, path: str, *, params: dict[str, Any] | None = None) -> Any:
        return self.request("DELETE", path, params=params)

    def download(self, path: str, *, output_path: str, params: dict[str, Any] | None = None) -> dict[str, Any]:
        response = self.request("GET", path, params=params, stream=True)
        try:
            with open(output_path, "wb") as handle:
                for chunk in response.iter_content(chunk_size=8192):
                    if chunk:
                        handle.write(chunk)
        finally:
            response.close()
        return {"path": output_path, "status_code": response.status_code}

    def stream_events(
        self,
        path: str,
        *,
        json_body: Any = None,
        params: dict[str, Any] | None = None,
    ) -> Iterator[StreamEvent]:
        response = self.request("POST", path, params=params, json_body=json_body, stream=True)
        current_event = ""
        data_lines: list[str] = []
        try:
            for line in response.iter_lines(decode_unicode=True):
                if line is None:
                    continue
                if not line:
                    if data_lines:
                        payload = json.loads("\n".join(data_lines))
                        yield StreamEvent(event=current_event or "message", payload=payload)
                    current_event = ""
                    data_lines = []
                    continue
                if line.startswith("event:"):
                    current_event = line[6:].strip()
                elif line.startswith("data:"):
                    data_lines.append(line[5:].strip())
            if data_lines:
                payload = json.loads("\n".join(data_lines))
                yield StreamEvent(event=current_event or "message", payload=payload)
        finally:
            response.close()

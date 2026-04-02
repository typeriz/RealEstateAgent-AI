from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


def _locked_save_json(path: Path, data: dict[str, Any], **dump_kwargs: Any) -> None:
    try:
        handle = open(path, "r+", encoding="utf-8")
    except FileNotFoundError:
        path.parent.mkdir(parents=True, exist_ok=True)
        handle = open(path, "w", encoding="utf-8")
    with handle:
        locked = False
        try:
            import fcntl  # type: ignore

            fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
            locked = True
        except (ImportError, OSError):
            locked = False
        try:
            handle.seek(0)
            handle.truncate()
            json.dump(data, handle, **dump_kwargs)
            handle.flush()
        finally:
            if locked:
                fcntl.flock(handle.fileno(), fcntl.LOCK_UN)  # type: ignore


@dataclass
class SessionState:
    access_token: str | None = None
    user: dict[str, Any] | None = None
    current_assistant_session_id: str | None = None
    last_agent_run_id: str | None = None
    base_url: str | None = None

    @classmethod
    def from_dict(cls, payload: dict[str, Any] | None) -> "SessionState":
        payload = payload or {}
        return cls(
            access_token=payload.get("access_token"),
            user=payload.get("user"),
            current_assistant_session_id=payload.get("current_assistant_session_id"),
            last_agent_run_id=payload.get("last_agent_run_id"),
            base_url=payload.get("base_url"),
        )

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    def clear_auth(self) -> None:
        self.access_token = None
        self.user = None

    def clear_assistant_session(self) -> None:
        self.current_assistant_session_id = None
        self.last_agent_run_id = None


def default_session_path() -> Path:
    root = Path(os.environ.get("REA_CLI_STATE_DIR", Path.home() / ".cli-anything-realestateagent-ai"))
    return root / "session.json"


def load_session_state(path: str | os.PathLike[str] | None = None) -> SessionState:
    session_path = Path(path) if path else default_session_path()
    if not session_path.exists():
        return SessionState()
    try:
        payload = json.loads(session_path.read_text(encoding="utf-8"))
    except (ValueError, OSError):
        return SessionState()
    return SessionState.from_dict(payload)


def save_session_state(state: SessionState, path: str | os.PathLike[str] | None = None) -> Path:
    session_path = Path(path) if path else default_session_path()
    _locked_save_json(session_path, state.to_dict(), indent=2, sort_keys=True)
    return session_path

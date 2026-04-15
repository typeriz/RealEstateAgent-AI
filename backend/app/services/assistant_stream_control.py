from __future__ import annotations

from dataclasses import dataclass
from threading import Lock
from uuid import uuid4


@dataclass
class AssistantStreamHandle:
    id: str
    cancelled: bool = False


class AssistantStreamRegistry:
    def __init__(self) -> None:
        self._lock = Lock()
        self._handles: dict[str, AssistantStreamHandle] = {}

    def begin(self, session_id: str) -> AssistantStreamHandle:
        handle = AssistantStreamHandle(id=uuid4().hex)
        with self._lock:
            self._handles[session_id] = handle
        return handle

    def cancel(self, session_id: str) -> bool:
        with self._lock:
            handle = self._handles.get(session_id)
            if handle is None:
                return False
            handle.cancelled = True
            return True

    def finish(self, session_id: str, handle_id: str) -> None:
        with self._lock:
            active = self._handles.get(session_id)
            if active is not None and active.id == handle_id:
                self._handles.pop(session_id, None)


stream_registry = AssistantStreamRegistry()

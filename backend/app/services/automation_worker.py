from __future__ import annotations

import threading
from datetime import datetime, timezone

from app.core.config import settings
from app.core.database import SessionLocal
from app.db import get_all_leads, get_all_tasks
from app.db.automation_log import append_automation_event
from app.db.automation_runtime import load_runtime_state, save_runtime_state
from app.services.lead_automation import run_sequence_automation
from app.services.mls_matching import refresh_all_mls_watches
from app.services.task_automation import ensure_lead_sla_tasks


WORKER_INTERVAL_SECONDS = settings.automation_worker_interval_seconds
_stop_event = threading.Event()
_worker_thread: threading.Thread | None = None
_worker_state = load_runtime_state() | {"interval_seconds": WORKER_INTERVAL_SECONDS}


def start_automation_worker() -> None:
    global _worker_thread
    if not _worker_state.get("enabled", True):
        return
    if _worker_thread and _worker_thread.is_alive():
        return
    _stop_event.clear()
    _worker_thread = threading.Thread(target=_worker_loop, name="automation-worker", daemon=True)
    _worker_thread.start()


def stop_automation_worker() -> None:
    global _worker_thread
    _stop_event.set()
    if _worker_thread and _worker_thread.is_alive():
        _worker_thread.join(timeout=2)
    _worker_thread = None


def get_worker_status() -> dict:
    return dict(_worker_state)


def update_worker_status(*, enabled: bool | None = None, interval_seconds: int | None = None) -> dict:
    if interval_seconds is not None:
        if interval_seconds < 60 or interval_seconds > 86400:
            raise ValueError("Automation interval must be between 60 and 86400 seconds.")
        _worker_state["interval_seconds"] = interval_seconds
    if enabled is not None:
        _worker_state["enabled"] = enabled
    save_runtime_state(_worker_state)
    stop_automation_worker()
    if _worker_state.get("enabled", True):
        start_automation_worker()
    return get_worker_status()


def run_automation_cycle() -> None:
    _worker_state["last_started_at"] = datetime.now(timezone.utc).isoformat()
    save_runtime_state(_worker_state)
    append_automation_event(
        event_type="worker-cycle",
        title="Automation cycle started",
        summary="Background automation is refreshing watches, evaluating SLA workflow, and executing lead sequences.",
        dedupe_key=f"worker-cycle-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M')}",
        dedupe_minutes=1,
    )
    try:
        with SessionLocal() as db:
            leads = get_all_leads(db)
            tasks = get_all_tasks(db)
            ensure_lead_sla_tasks(db=db, leads=leads, tasks=tasks)
            refresh_all_mls_watches(db=db, leads=leads, tasks=get_all_tasks(db))
            sequence_summary = run_sequence_automation(db=db, limit=200)
            append_automation_event(
                event_type="lead-sequence-cycle",
                title="Lead sequence automation ran",
                summary=(
                    f"Processed {sequence_summary['processed_leads']} leads, prepared {sequence_summary['drafts_prepared']} drafts, "
                    f"sent {sequence_summary['messages_sent']} messages, and paused {sequence_summary['paused_sequences']} sequences."
                ),
                metadata=sequence_summary,
                dedupe_key=f"lead-sequence-cycle-{datetime.now(timezone.utc).strftime('%Y%m%d%H%M')}",
                dedupe_minutes=1,
            )
            _worker_state["last_sequence_summary"] = sequence_summary
        _worker_state["last_completed_at"] = datetime.now(timezone.utc).isoformat()
        _worker_state["last_error"] = None
        save_runtime_state(_worker_state)
    except Exception as exc:
        _worker_state["last_error"] = str(exc)
        save_runtime_state(_worker_state)
        append_automation_event(
            event_type="worker-error",
            title="Automation cycle failed",
            summary=str(exc),
            severity="warning",
            dedupe_key=f"worker-error-{type(exc).__name__}",
            dedupe_minutes=30,
        )


def _worker_loop() -> None:
    while not _stop_event.is_set():
        run_automation_cycle()
        _stop_event.wait(int(_worker_state.get("interval_seconds", WORKER_INTERVAL_SECONDS)))

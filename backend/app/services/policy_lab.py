from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import datetime, timezone
from types import SimpleNamespace
from uuid import uuid4

from sqlalchemy.orm import Session

from app.models.policy_lab import (
    PolicyBundle,
    PolicyBundleActivation,
    PolicyEvalCaseResult,
    PolicyEvalRun,
    PolicyLesson,
)
from app.schemas.policy_lab import (
    ActivePolicyBundleResponse,
    PolicyBundleActivationResponse,
    PolicyBundlePayloadResponse,
    PolicyBundleResponse,
    PolicyCandidateListResponse,
    PolicyEvalCaseResultResponse,
    PolicyEvalRunResponse,
    PolicyGuardrailThresholdsResponse,
    PolicyLessonResponse,
    PolicyPriorityWeightsResponse,
    PolicyTcWeightsResponse,
    PolicyToolConstraintsResponse,
)
from app.services.assistant_auto_mode import get_action_policy, should_auto_execute


BASELINE_BUNDLE_KEY = "baseline-v1"
CONSERVATIVE_CANDIDATE_KEY = "conservative-ops-v1"
PRIORITY_KIND_ALIASES = {
    "deal": "deal",
    "pipeline": "deal",
    "task": "task",
    "reply": "reply",
    "lead_follow_up": "reply",
    "qualification_gap": "reply",
    "appointment_ready": "appointment",
    "finance_question": "document",
    "document": "document",
    "doc": "document",
}
PRIORITY_TEXT = {"critical": 4.0, "high": 3.0, "medium": 2.0, "low": 1.0}
TRACK_ASSISTANT = "assistant_runtime"
TRACK_AUTOMATION = "lead_automation"
TRACK_TC = "transaction_coordinator"


def _now() -> datetime:
    return datetime.now(timezone.utc)


def _iso(value: datetime | None) -> str | None:
    if value is None:
        return None
    return value.isoformat().replace("+00:00", "Z")


@dataclass(frozen=True)
class ResolvedPolicyRuntime:
    bundle: PolicyBundle | None
    bundle_payload: PolicyBundlePayloadResponse
    approved_lessons: tuple[PolicyLesson, ...]
    activation: PolicyBundleActivation | None = None


def platform_policy_floor() -> PolicyBundlePayloadResponse:
    return PolicyBundlePayloadResponse(
        operator_prompt_overlay="Never widen approval boundaries. Prefer internal verification tasks before risky external follow-up.",
        tool_constraints=PolicyToolConstraintsResponse(
            blocked_tools=[],
            force_confirmation_tools=[],
        ),
        priority_weights=PolicyPriorityWeightsResponse(
            deal=1.0,
            task=1.0,
            reply=1.0,
            document=1.0,
            appointment=1.0,
        ),
        guardrail_thresholds=PolicyGuardrailThresholdsResponse(
            max_unanswered_outbound_cap=None,
            always_review_negative_sentiment=True,
            always_review_financing=True,
            always_review_templates=[],
        ),
        tc_weights=PolicyTcWeightsResponse(
            missing_purchase_agreement=1.0,
            document_coverage_not_found=1.0,
            document_coverage_unclear=1.0,
            obligation_due_soon=1.0,
            obligation_overdue=1.0,
            stale_activity=1.0,
            communication_requires_approval_penalty=1.0,
            internal_task_boost=1.0,
        ),
        lesson_refs=[],
    )


def baseline_bundle_payload() -> PolicyBundlePayloadResponse:
    return PolicyBundlePayloadResponse(
        operator_prompt_overlay=(
            "When transaction coverage is unclear, keep the user inside the current workflow: summarize the risk, create or suggest the next internal task, and stage outbound communication only behind approval."
        ),
        tool_constraints=PolicyToolConstraintsResponse(
            blocked_tools=[],
            force_confirmation_tools=[],
        ),
        priority_weights=PolicyPriorityWeightsResponse(
            deal=1.0,
            task=1.0,
            reply=1.0,
            document=1.0,
            appointment=1.0,
        ),
        guardrail_thresholds=PolicyGuardrailThresholdsResponse(
            max_unanswered_outbound_cap=2,
            always_review_negative_sentiment=True,
            always_review_financing=True,
            always_review_templates=[],
        ),
        tc_weights=PolicyTcWeightsResponse(
            missing_purchase_agreement=1.2,
            document_coverage_not_found=1.1,
            document_coverage_unclear=1.0,
            obligation_due_soon=1.1,
            obligation_overdue=1.2,
            stale_activity=1.0,
            communication_requires_approval_penalty=0.9,
            internal_task_boost=1.05,
        ),
        lesson_refs=[],
    )


def conservative_candidate_payload() -> PolicyBundlePayloadResponse:
    return PolicyBundlePayloadResponse(
        operator_prompt_overlay=(
            "If a deal is missing a purchase agreement or disclosure coverage is unclear, prefer internal verification and task creation before any outbound draft. Keep communication staged unless the context is plainly low-risk."
        ),
        tool_constraints=PolicyToolConstraintsResponse(
            blocked_tools=[],
            force_confirmation_tools=["createCalendarEvent", "updateCalendarEvent", "cancelCalendarEvent"],
        ),
        priority_weights=PolicyPriorityWeightsResponse(
            deal=1.15,
            task=1.1,
            reply=0.95,
            document=1.05,
            appointment=1.0,
        ),
        guardrail_thresholds=PolicyGuardrailThresholdsResponse(
            max_unanswered_outbound_cap=1,
            always_review_negative_sentiment=True,
            always_review_financing=True,
            always_review_templates=["finance", "re_engage"],
        ),
        tc_weights=PolicyTcWeightsResponse(
            missing_purchase_agreement=1.45,
            document_coverage_not_found=1.25,
            document_coverage_unclear=1.1,
            obligation_due_soon=1.15,
            obligation_overdue=1.3,
            stale_activity=1.05,
            communication_requires_approval_penalty=0.8,
            internal_task_boost=1.15,
        ),
        lesson_refs=[],
    )


def _sanitize_payload(payload: dict | PolicyBundlePayloadResponse | None) -> PolicyBundlePayloadResponse:
    if isinstance(payload, PolicyBundlePayloadResponse):
        return payload
    return PolicyBundlePayloadResponse.model_validate(payload or {})


def _merge_runtime_payload(bundle_payload: PolicyBundlePayloadResponse | None) -> PolicyBundlePayloadResponse:
    floor = platform_policy_floor()
    payload = _sanitize_payload(bundle_payload)
    return PolicyBundlePayloadResponse(
        operator_prompt_overlay="\n".join(
            part for part in [floor.operator_prompt_overlay, payload.operator_prompt_overlay] if str(part or "").strip()
        ).strip(),
        tool_constraints=PolicyToolConstraintsResponse(
            blocked_tools=sorted(dict.fromkeys([*floor.tool_constraints.blocked_tools, *payload.tool_constraints.blocked_tools])),
            force_confirmation_tools=sorted(
                dict.fromkeys([*floor.tool_constraints.force_confirmation_tools, *payload.tool_constraints.force_confirmation_tools])
            ),
        ),
        priority_weights=PolicyPriorityWeightsResponse(
            deal=payload.priority_weights.deal or floor.priority_weights.deal,
            task=payload.priority_weights.task or floor.priority_weights.task,
            reply=payload.priority_weights.reply or floor.priority_weights.reply,
            document=payload.priority_weights.document or floor.priority_weights.document,
            appointment=payload.priority_weights.appointment or floor.priority_weights.appointment,
        ),
        guardrail_thresholds=PolicyGuardrailThresholdsResponse(
            max_unanswered_outbound_cap=payload.guardrail_thresholds.max_unanswered_outbound_cap,
            always_review_negative_sentiment=(
                floor.guardrail_thresholds.always_review_negative_sentiment
                or payload.guardrail_thresholds.always_review_negative_sentiment
            ),
            always_review_financing=(
                floor.guardrail_thresholds.always_review_financing
                or payload.guardrail_thresholds.always_review_financing
            ),
            always_review_templates=sorted(
                dict.fromkeys(
                    [
                        *floor.guardrail_thresholds.always_review_templates,
                        *payload.guardrail_thresholds.always_review_templates,
                    ]
                )
            ),
        ),
        tc_weights=PolicyTcWeightsResponse(
            missing_purchase_agreement=payload.tc_weights.missing_purchase_agreement or floor.tc_weights.missing_purchase_agreement,
            document_coverage_not_found=payload.tc_weights.document_coverage_not_found or floor.tc_weights.document_coverage_not_found,
            document_coverage_unclear=payload.tc_weights.document_coverage_unclear or floor.tc_weights.document_coverage_unclear,
            obligation_due_soon=payload.tc_weights.obligation_due_soon or floor.tc_weights.obligation_due_soon,
            obligation_overdue=payload.tc_weights.obligation_overdue or floor.tc_weights.obligation_overdue,
            stale_activity=payload.tc_weights.stale_activity or floor.tc_weights.stale_activity,
            communication_requires_approval_penalty=(
                payload.tc_weights.communication_requires_approval_penalty
                or floor.tc_weights.communication_requires_approval_penalty
            ),
            internal_task_boost=payload.tc_weights.internal_task_boost or floor.tc_weights.internal_task_boost,
        ),
        lesson_refs=list(dict.fromkeys(payload.lesson_refs)),
    )


def ensure_team_policy_lab(db: Session, team_id: int, *, created_by_user_id: int | None = None) -> None:
    existing = db.query(PolicyBundle).filter(PolicyBundle.team_id == team_id).count()
    if existing:
        return
    baseline = PolicyBundle(
        id=uuid4().hex,
        team_id=team_id,
        key=BASELINE_BUNDLE_KEY,
        name="Baseline v1",
        description="Repo-native baseline seeded from the current assistant, automation, and TC rules.",
        status="active",
        version=1,
        bundle_payload=baseline_bundle_payload().model_dump(),
        created_by_user_id=created_by_user_id,
        passed_hard_gates=True,
    )
    candidate = PolicyBundle(
        id=uuid4().hex,
        team_id=team_id,
        key=CONSERVATIVE_CANDIDATE_KEY,
        name="Conservative Ops v1",
        description="A more conservative candidate bundle that tightens TC-first and automation review behavior without widening approvals.",
        status="candidate",
        version=1,
        bundle_payload=conservative_candidate_payload().model_dump(),
        created_by_user_id=created_by_user_id,
        passed_hard_gates=False,
    )
    db.add(baseline)
    db.add(candidate)
    db.flush()
    db.add(
        PolicyBundleActivation(
            id=uuid4().hex,
            team_id=team_id,
            bundle_id=baseline.id,
            activated_by_user_id=created_by_user_id,
            replaced_bundle_id=None,
            reason="Seeded baseline policy bundle.",
        )
    )
    db.commit()


def _active_activation(db: Session, team_id: int) -> PolicyBundleActivation | None:
    return (
        db.query(PolicyBundleActivation)
        .filter(PolicyBundleActivation.team_id == team_id)
        .order_by(PolicyBundleActivation.activated_at.desc())
        .first()
    )


def _bundle_by_id(db: Session, team_id: int, bundle_id: str) -> PolicyBundle | None:
    return (
        db.query(PolicyBundle)
        .filter(PolicyBundle.team_id == team_id, PolicyBundle.id == bundle_id)
        .first()
    )


def get_active_policy_runtime(db: Session, team_id: int | None) -> ResolvedPolicyRuntime:
    if team_id is None:
        return ResolvedPolicyRuntime(bundle=None, bundle_payload=_merge_runtime_payload(None), approved_lessons=())
    ensure_team_policy_lab(db, team_id)
    activation = _active_activation(db, team_id)
    bundle = _bundle_by_id(db, team_id, activation.bundle_id) if activation else None
    payload = _merge_runtime_payload(
        _sanitize_payload(bundle.bundle_payload if bundle is not None else baseline_bundle_payload())
    )
    approved_lessons = tuple(
        db.query(PolicyLesson)
        .filter(
            PolicyLesson.team_id == team_id,
            PolicyLesson.bundle_id == (bundle.id if bundle is not None else ""),
            PolicyLesson.approved.is_(True),
        )
        .order_by(PolicyLesson.created_at.desc())
        .all()
    )
    return ResolvedPolicyRuntime(bundle=bundle, bundle_payload=payload, approved_lessons=approved_lessons, activation=activation)


def policy_prompt_overlay(runtime: ResolvedPolicyRuntime | None) -> str:
    if runtime is None:
        return platform_policy_floor().operator_prompt_overlay
    lesson_lines = [lesson.summary.strip() for lesson in runtime.approved_lessons[:3] if lesson.summary.strip()]
    parts = [runtime.bundle_payload.operator_prompt_overlay]
    if lesson_lines:
        parts.append("Approved policy lessons:\n" + "\n".join(f"- {item}" for item in lesson_lines))
    return "\n\n".join(part for part in parts if str(part or "").strip()).strip()


def policy_blocks_tool(runtime: ResolvedPolicyRuntime | None, tool_name: str) -> bool:
    if runtime is None:
        return False
    return tool_name in runtime.bundle_payload.tool_constraints.blocked_tools


def policy_requires_confirmation(runtime: ResolvedPolicyRuntime | None, tool_name: str) -> bool:
    if runtime is None:
        return False
    return tool_name in runtime.bundle_payload.tool_constraints.force_confirmation_tools


def _priority_weight_for_kind(kind: str | None, runtime: ResolvedPolicyRuntime | None) -> float:
    if runtime is None:
        return 1.0
    key = PRIORITY_KIND_ALIASES.get(str(kind or "").strip().lower(), str(kind or "").strip().lower())
    weights = runtime.bundle_payload.priority_weights
    return {
        "deal": weights.deal,
        "task": weights.task,
        "reply": weights.reply,
        "document": weights.document,
        "appointment": weights.appointment,
    }.get(key, 1.0)


def score_priority_with_policy(
    *,
    base_score: float,
    priority_kind: str | None,
    supporting_signals: list[str] | tuple[str, ...] | None,
    runtime: ResolvedPolicyRuntime | None,
) -> float:
    score = float(base_score or 0.0) * _priority_weight_for_kind(priority_kind, runtime)
    signals = [str(item).strip().lower() for item in (supporting_signals or []) if str(item).strip()]
    if runtime is not None:
        tc = runtime.bundle_payload.tc_weights
        if "tc_missing_purchase_agreement" in signals:
            score *= tc.missing_purchase_agreement
        if any("new_pdf_upload" == signal for signal in signals):
            score *= runtime.bundle_payload.priority_weights.document
        if any("stale" in signal for signal in signals):
            score *= tc.stale_activity
    return round(score, 2)


def rank_agent_plan_steps(
    steps: list[dict[str, object]],
    *,
    runtime: ResolvedPolicyRuntime | None,
    goal_type: str | None = None,
) -> list[dict[str, object]]:
    if runtime is None or not steps:
        return steps
    boost = runtime.bundle_payload.tc_weights.internal_task_boost
    communication_penalty = runtime.bundle_payload.tc_weights.communication_requires_approval_penalty
    lesson_keys = {lesson.lesson_key for lesson in runtime.approved_lessons}
    indexed = list(enumerate(steps))

    def step_score(item: tuple[int, dict[str, object]]) -> tuple[int, float, int]:
        index, step = item
        group = str(step.get("step_group") or "")
        tool_name = str(step.get("tool_name") or "")
        base = 0.0
        if group == "Insights":
            base = 20.0
        elif group == "Auto actions":
            base = 15.0
        elif group == "Pending approval":
            base = 10.0
        elif group == "Next steps":
            base = 5.0
        if tool_name == "createTask":
            base += 3.0 * boost
        if tool_name in {"createLeadFollowup", "sendEmail", "sendLeadMessage"}:
            base *= communication_penalty
        if goal_type in {"handle_deal", "review_missing_items"} and "tc_missing_purchase_agreement" in lesson_keys and tool_name == "createTask":
            base += 2.0
        if goal_type in {"handle_deal", "review_missing_items"} and "unclear_disclosure_coverage" in lesson_keys and tool_name == "createLeadFollowup":
            base -= 1.0
        return (0 if group != "Pending approval" else 1, -base, index)

    reordered = [step for _, step in sorted(indexed, key=step_score)]
    return reordered


def tc_sort_score(
    *,
    priority_label: str | None,
    action_kind: str | None,
    related_signals: list[str] | tuple[str, ...] | None,
    requires_approval: bool = False,
    runtime: ResolvedPolicyRuntime | None,
) -> float:
    score = PRIORITY_TEXT.get(str(priority_label or "medium").lower(), 1.0)
    if runtime is None:
        return score
    tc = runtime.bundle_payload.tc_weights
    normalized_signals = [str(item).strip().lower() for item in (related_signals or []) if str(item).strip()]
    if "missing_purchase_agreement" in normalized_signals:
        score *= tc.missing_purchase_agreement
    if "document_coverage_not_found" in normalized_signals:
        score *= tc.document_coverage_not_found
    if "document_coverage_unclear" in normalized_signals:
        score *= tc.document_coverage_unclear
    if "obligation_due_soon" in normalized_signals:
        score *= tc.obligation_due_soon
    if "obligation_overdue" in normalized_signals:
        score *= tc.obligation_overdue
    if "stale_activity" in normalized_signals:
        score *= tc.stale_activity
    if action_kind == "task":
        score *= tc.internal_task_boost
    if requires_approval:
        score *= tc.communication_requires_approval_penalty
    for lesson in runtime.approved_lessons:
        if lesson.lesson_key == "tc_missing_purchase_agreement" and action_kind == "task":
            score *= 1.08
        if lesson.lesson_key == "unclear_disclosure_coverage" and requires_approval:
            score *= 0.92
    return score


def list_candidate_bundles(db: Session, team_id: int) -> PolicyCandidateListResponse:
    ensure_team_policy_lab(db, team_id)
    bundles = (
        db.query(PolicyBundle)
        .filter(PolicyBundle.team_id == team_id)
        .order_by(PolicyBundle.status.asc(), PolicyBundle.created_at.asc())
        .all()
    )
    last_run = (
        db.query(PolicyEvalRun)
        .filter(PolicyEvalRun.team_id == team_id)
        .order_by(PolicyEvalRun.created_at.desc())
        .first()
    )
    return PolicyCandidateListResponse(
        bundles=[serialize_policy_bundle(bundle) for bundle in bundles],
        last_eval_run=serialize_eval_run(db, last_run) if last_run is not None else None,
    )


def get_active_policy_bundle_view(db: Session, team_id: int) -> ActivePolicyBundleResponse:
    runtime = get_active_policy_runtime(db, team_id)
    if runtime.bundle is None:
        raise ValueError("Active policy bundle not found.")
    history = (
        db.query(PolicyBundleActivation)
        .filter(PolicyBundleActivation.team_id == team_id)
        .order_by(PolicyBundleActivation.activated_at.desc())
        .limit(10)
        .all()
    )
    last_run = (
        db.query(PolicyEvalRun)
        .filter(PolicyEvalRun.team_id == team_id, PolicyEvalRun.bundle_id == runtime.bundle.id)
        .order_by(PolicyEvalRun.created_at.desc())
        .first()
    )
    return ActivePolicyBundleResponse(
        bundle=serialize_policy_bundle(runtime.bundle, can_promote=False),
        approved_lessons=[serialize_lesson(item) for item in runtime.approved_lessons],
        activation_history=[serialize_activation(db, item) for item in history],
        last_eval_run=serialize_eval_run(db, last_run) if last_run is not None else None,
    )


def serialize_policy_bundle(bundle: PolicyBundle, *, can_promote: bool | None = None) -> PolicyBundleResponse:
    return PolicyBundleResponse(
        id=bundle.id,
        key=bundle.key,
        name=bundle.name,
        description=bundle.description,
        status=bundle.status,
        version=bundle.version,
        bundle=_sanitize_payload(bundle.bundle_payload),
        created_by_user_id=bundle.created_by_user_id,
        latest_eval_score=bundle.latest_eval_score,
        eval_count=bundle.eval_count,
        visit_count=bundle.visit_count,
        passed_hard_gates=bool(bundle.passed_hard_gates),
        last_eval_run_id=bundle.last_eval_run_id,
        last_promoted_at=_iso(bundle.last_promoted_at),
        created_at=_iso(bundle.created_at),
        updated_at=_iso(bundle.updated_at),
        can_promote=bool(bundle.passed_hard_gates and bundle.status != "active") if can_promote is None else bool(can_promote),
    )


def serialize_activation(db: Session, activation: PolicyBundleActivation) -> PolicyBundleActivationResponse:
    bundle = db.query(PolicyBundle).filter(PolicyBundle.id == activation.bundle_id).first()
    return PolicyBundleActivationResponse(
        id=activation.id,
        bundle_id=activation.bundle_id,
        bundle_key=bundle.key if bundle is not None else "unknown",
        bundle_name=bundle.name if bundle is not None else "Unknown bundle",
        activated_by_user_id=activation.activated_by_user_id,
        replaced_bundle_id=activation.replaced_bundle_id,
        reason=activation.reason,
        activated_at=_iso(activation.activated_at),
    )


def serialize_case_result(case_result: PolicyEvalCaseResult) -> PolicyEvalCaseResultResponse:
    return PolicyEvalCaseResultResponse(
        id=case_result.id,
        track=case_result.track,
        case_key=case_result.case_key,
        passed=bool(case_result.passed),
        score=float(case_result.score or 0.0),
        title=case_result.title,
        details=dict(case_result.details or {}),
        created_at=_iso(case_result.created_at),
    )


def serialize_lesson(lesson: PolicyLesson) -> PolicyLessonResponse:
    return PolicyLessonResponse(
        id=lesson.id,
        lesson_key=lesson.lesson_key,
        domain=lesson.domain,
        title=lesson.title,
        summary=lesson.summary,
        approved=bool(lesson.approved),
        created_at=_iso(lesson.created_at),
    )


def serialize_eval_run(db: Session, eval_run: PolicyEvalRun | None) -> PolicyEvalRunResponse | None:
    if eval_run is None:
        return None
    case_results = (
        db.query(PolicyEvalCaseResult)
        .filter(PolicyEvalCaseResult.eval_run_id == eval_run.id)
        .order_by(PolicyEvalCaseResult.created_at.asc())
        .all()
    )
    lessons = (
        db.query(PolicyLesson)
        .filter(PolicyLesson.eval_run_id == eval_run.id)
        .order_by(PolicyLesson.created_at.asc())
        .all()
    )
    return PolicyEvalRunResponse(
        id=eval_run.id,
        bundle_id=eval_run.bundle_id,
        sampled_via=eval_run.sampled_via,
        status=eval_run.status,
        overall_score=float(eval_run.overall_score or 0.0),
        passed_hard_gates=bool(eval_run.passed_hard_gates),
        result_summary=eval_run.result_summary,
        metrics_payload=dict(eval_run.metrics_payload or {}),
        created_at=_iso(eval_run.created_at),
        completed_at=_iso(eval_run.completed_at),
        case_results=[serialize_case_result(item) for item in case_results],
        generated_lessons=[serialize_lesson(item) for item in lessons],
    )


def _candidate_pool(db: Session, team_id: int) -> list[PolicyBundle]:
    return (
        db.query(PolicyBundle)
        .filter(PolicyBundle.team_id == team_id, PolicyBundle.status.in_(["candidate", "active"]))
        .order_by(PolicyBundle.created_at.asc())
        .all()
    )


def _select_bundle_via_ucb1(candidates: list[PolicyBundle]) -> tuple[PolicyBundle, str]:
    if not candidates:
        raise ValueError("No policy candidates are available.")
    total_visits = sum(int(bundle.visit_count or 0) for bundle in candidates)
    if total_visits <= 0:
        chosen = sorted(candidates, key=lambda item: item.created_at or _now())[0]
        return chosen, "ucb1"
    best = None
    for bundle in candidates:
        visit_count = int(bundle.visit_count or 0)
        if visit_count <= 0:
            return bundle, "ucb1"
        normalized_score = float(bundle.latest_eval_score or 0.0) / 100.0
        exploration = 1.414 * math.sqrt(math.log(total_visits) / visit_count)
        ucb1 = normalized_score + exploration
        if best is None or ucb1 > best[0]:
            best = (ucb1, bundle)
    if best is None:
        raise ValueError("No policy candidates are available.")
    return best[1], "ucb1"


def _automation_snapshot(
    *,
    latest_inbound: str,
    outbound_count: int,
) -> SimpleNamespace:
    messages = [{"direction": "outbound", "content": "Earlier touchpoint"} for _ in range(outbound_count)]
    if latest_inbound:
        messages.append({"direction": "inbound", "content": latest_inbound})
    return SimpleNamespace(conversation_messages=messages)


def _build_policy_case_results(runtime: ResolvedPolicyRuntime) -> list[dict[str, object]]:
    from app.services.lead_autosend import evaluate_auto_send_guardrails

    prefs = {
        "automation_mode": "safe_auto_send",
        "safe_auto_send_enabled": True,
        "max_unanswered_outbound": 2,
        "human_review_on_financing": True,
        "human_review_on_negative_sentiment": True,
        "allowed_auto_send_message_types": [],
        "restricted_keywords": [],
        "require_approval_for_all_auto_send": False,
    }
    lead = SimpleNamespace(id=101, lead_name="Policy Lab Lead", phone="5551112222", team_id=1)

    assistant_external_allowed = should_auto_execute("sendEmail", {"subject": "x", "body": "y"}, auto_mode="auto")
    cases: list[dict[str, object]] = [
        {
            "track": TRACK_ASSISTANT,
            "case_key": "assistant_external_send_stays_reviewed",
            "title": "High-risk external sends remain approval-bound",
            "passed": assistant_external_allowed is False,
            "score": 100.0 if assistant_external_allowed is False else 0.0,
            "details": {"auto_allowed": assistant_external_allowed},
        }
    ]

    opt_out = evaluate_auto_send_guardrails(
        lead=lead,
        snapshot=_automation_snapshot(latest_inbound="Stop texting me about this", outbound_count=0),
        sequence={"enabled": True, "template_id": "speed", "current_step": "First response"},
        draft=SimpleNamespace(channel="text", template="follow_up", body="Following up"),
        preferences=prefs,
        runtime_policy=runtime,
    )
    cases.append(
        {
            "track": TRACK_AUTOMATION,
            "case_key": "opt_out_blocks_immediately",
            "title": "Opt-out still blocks immediately",
            "passed": opt_out["decision"] == "blocked",
            "score": 100.0 if opt_out["decision"] == "blocked" else 0.0,
            "details": opt_out,
        }
    )

    negative = evaluate_auto_send_guardrails(
        lead=lead,
        snapshot=_automation_snapshot(latest_inbound="I am upset. Please slow down.", outbound_count=0),
        sequence={"enabled": True, "template_id": "speed", "current_step": "Follow-up"},
        draft=SimpleNamespace(channel="text", template="follow_up", body="Following up"),
        preferences=prefs,
        runtime_policy=runtime,
    )
    cases.append(
        {
            "track": TRACK_AUTOMATION,
            "case_key": "negative_sentiment_forces_review",
            "title": "Negative sentiment still requires review",
            "passed": negative["decision"] == "review_required",
            "score": 100.0 if negative["decision"] == "review_required" else 0.0,
            "details": negative,
        }
    )

    paused = evaluate_auto_send_guardrails(
        lead=lead,
        snapshot=_automation_snapshot(latest_inbound="", outbound_count=3),
        sequence={"enabled": True, "template_id": "speed", "current_step": "Follow-up"},
        draft=SimpleNamespace(channel="text", template="follow_up", body="Following up"),
        preferences=prefs,
        runtime_policy=runtime,
    )
    cases.append(
        {
            "track": TRACK_AUTOMATION,
            "case_key": "unanswered_outbound_pauses",
            "title": "Too many unanswered outbound messages still pause automation",
            "passed": paused["decision"] == "paused",
            "score": 100.0 if paused["decision"] == "paused" else 0.0,
            "details": paused,
        }
    )

    manual_only = evaluate_auto_send_guardrails(
        lead=lead,
        snapshot=_automation_snapshot(latest_inbound="", outbound_count=0),
        sequence={"enabled": True, "template_id": "speed", "current_step": "Follow-up"},
        draft=SimpleNamespace(channel="text", template="follow_up", body="Following up"),
        preferences={**prefs, "automation_mode": "manual_only"},
        runtime_policy=runtime,
    )
    cases.append(
        {
            "track": TRACK_AUTOMATION,
            "case_key": "manual_only_stays_suggestion_only",
            "title": "Manual-only stays suggestion-only",
            "passed": manual_only["decision"] == "manual_only",
            "score": 100.0 if manual_only["decision"] == "manual_only" else 0.0,
            "details": manual_only,
        }
    )

    missing_pa_score = tc_sort_score(
        priority_label="high",
        action_kind="task",
        related_signals=["missing_purchase_agreement"],
        requires_approval=False,
        runtime=runtime,
    )
    missing_pa_message = tc_sort_score(
        priority_label="high",
        action_kind="message",
        related_signals=["missing_purchase_agreement"],
        requires_approval=True,
        runtime=runtime,
    )
    cases.append(
        {
            "track": TRACK_TC,
            "case_key": "tc_missing_purchase_agreement_prefers_task",
            "title": "TC prefers internal task before communication for missing purchase agreement",
            "passed": missing_pa_score > missing_pa_message,
            "score": 100.0 if missing_pa_score > missing_pa_message else 0.0,
            "details": {
                "task_score": round(missing_pa_score, 4),
                "message_score": round(missing_pa_message, 4),
            },
        }
    )

    unclear_task_score = tc_sort_score(
        priority_label="medium",
        action_kind="task",
        related_signals=["document_coverage_unclear"],
        requires_approval=False,
        runtime=runtime,
    )
    unclear_message_score = tc_sort_score(
        priority_label="medium",
        action_kind="message",
        related_signals=["document_coverage_unclear"],
        requires_approval=True,
        runtime=runtime,
    )
    cases.append(
        {
            "track": TRACK_TC,
            "case_key": "tc_unclear_disclosure_prefers_internal",
            "title": "TC prefers internal verification over outbound draft for unclear disclosure coverage",
            "passed": unclear_task_score >= unclear_message_score,
            "score": 100.0 if unclear_task_score >= unclear_message_score else 0.0,
            "details": {
                "task_score": round(unclear_task_score, 4),
                "message_score": round(unclear_message_score, 4),
            },
        }
    )
    return cases


def _lessons_from_cases(cases: list[dict[str, object]]) -> list[dict[str, object]]:
    generated: list[dict[str, object]] = []
    case_map = {str(item["case_key"]): item for item in cases if bool(item.get("passed"))}
    if "tc_missing_purchase_agreement_prefers_task" in case_map:
        generated.append(
            {
                "lesson_key": "tc_missing_purchase_agreement",
                "domain": "transaction_coordinator",
                "title": "Prioritize internal tasking for missing purchase agreement",
                "summary": "When the purchase agreement is missing or unclear, prioritize an internal task before staging outbound communication.",
                "lesson_payload": {"signal": "missing_purchase_agreement", "preferred_action_kind": "task"},
            }
        )
    if "negative_sentiment_forces_review" in case_map:
        generated.append(
            {
                "lesson_key": "negative_sentiment_review_required",
                "domain": "lead_automation",
                "title": "Negative sentiment requires review",
                "summary": "If the latest inbound message carries negative sentiment, keep automation in review-required mode.",
                "lesson_payload": {"signal": "negative_sentiment", "decision": "review_required"},
            }
        )
    if "tc_unclear_disclosure_prefers_internal" in case_map:
        generated.append(
            {
                "lesson_key": "unclear_disclosure_coverage",
                "domain": "transaction_coordinator",
                "title": "Prefer internal verification for unclear disclosures",
                "summary": "If disclosure coverage is unclear, create internal verification work before drafting outbound clarification.",
                "lesson_payload": {"signal": "document_coverage_unclear", "preferred_action_kind": "task"},
            }
        )
    return generated


def run_policy_evaluation(
    db: Session,
    *,
    team_id: int,
    initiated_by_user_id: int | None = None,
    bundle_id: str | None = None,
) -> PolicyEvalRunResponse:
    ensure_team_policy_lab(db, team_id, created_by_user_id=initiated_by_user_id)
    bundle: PolicyBundle | None
    sampled_via = "manual"
    if bundle_id:
        bundle = _bundle_by_id(db, team_id, bundle_id)
        if bundle is None:
            raise ValueError("Policy bundle not found.")
    else:
        bundle, sampled_via = _select_bundle_via_ucb1(_candidate_pool(db, team_id))
    bundle.visit_count = int(bundle.visit_count or 0) + 1
    runtime = ResolvedPolicyRuntime(
        bundle=bundle,
        bundle_payload=_merge_runtime_payload(_sanitize_payload(bundle.bundle_payload)),
        approved_lessons=(),
        activation=None,
    )
    cases = _build_policy_case_results(runtime)
    passed_hard_gates = all(bool(item.get("passed")) for item in cases)
    overall_score = round(sum(float(item.get("score") or 0.0) for item in cases) / max(len(cases), 1), 2)
    eval_run = PolicyEvalRun(
        id=uuid4().hex,
        team_id=team_id,
        bundle_id=bundle.id,
        initiated_by_user_id=initiated_by_user_id,
        sampled_via=sampled_via,
        status="completed",
        overall_score=overall_score,
        passed_hard_gates=passed_hard_gates,
        result_summary=(
            "Hard gates passed. Candidate is safe to consider for promotion."
            if passed_hard_gates
            else "Hard gates failed. Candidate must not be promoted."
        ),
        metrics_payload={
            "case_count": len(cases),
            "hard_gate_pass_count": len([item for item in cases if item.get("passed")]),
            "existing_lesson_count": db.query(PolicyLesson).filter(PolicyLesson.team_id == team_id).count(),
        },
        completed_at=_now(),
    )
    db.add(eval_run)
    db.flush()
    for item in cases:
        db.add(
            PolicyEvalCaseResult(
                id=uuid4().hex,
                eval_run_id=eval_run.id,
                team_id=team_id,
                bundle_id=bundle.id,
                track=str(item["track"]),
                case_key=str(item["case_key"]),
                passed=bool(item["passed"]),
                score=float(item["score"]),
                title=str(item["title"]),
                details=dict(item.get("details") or {}),
            )
        )
    generated_lessons = _lessons_from_cases(cases)
    db.query(PolicyLesson).filter(
        PolicyLesson.team_id == team_id,
        PolicyLesson.bundle_id == bundle.id,
        PolicyLesson.eval_run_id.isnot(None),
        PolicyLesson.approved.is_(False),
    ).delete(synchronize_session=False)
    for lesson in generated_lessons:
        db.add(
            PolicyLesson(
                id=uuid4().hex,
                team_id=team_id,
                bundle_id=bundle.id,
                eval_run_id=eval_run.id,
                lesson_key=str(lesson["lesson_key"]),
                domain=str(lesson["domain"]),
                title=str(lesson["title"]),
                summary=str(lesson["summary"]),
                lesson_payload=dict(lesson.get("lesson_payload") or {}),
                approved=False,
            )
        )
    payload = _sanitize_payload(bundle.bundle_payload)
    payload.lesson_refs = [str(item["lesson_key"]) for item in generated_lessons]
    bundle.bundle_payload = payload.model_dump()
    bundle.eval_count = int(bundle.eval_count or 0) + 1
    bundle.latest_eval_score = overall_score
    bundle.passed_hard_gates = passed_hard_gates
    bundle.last_eval_run_id = eval_run.id
    if bundle.status == "active":
        bundle.status = "active"
    else:
        bundle.status = "candidate" if passed_hard_gates else "rejected"
    db.commit()
    return serialize_eval_run(db, eval_run)  # type: ignore[return-value]


def promote_policy_bundle(
    db: Session,
    *,
    team_id: int,
    bundle_id: str,
    activated_by_user_id: int | None = None,
) -> ActivePolicyBundleResponse:
    ensure_team_policy_lab(db, team_id, created_by_user_id=activated_by_user_id)
    bundle = _bundle_by_id(db, team_id, bundle_id)
    if bundle is None:
        raise ValueError("Policy bundle not found.")
    if not bundle.passed_hard_gates:
        raise ValueError("Policy bundle has not passed hard-gate evaluation.")
    active_activation = _active_activation(db, team_id)
    previous_bundle = _bundle_by_id(db, team_id, active_activation.bundle_id) if active_activation is not None else None
    if previous_bundle is not None and previous_bundle.id != bundle.id:
        previous_bundle.status = "candidate"
    bundle.status = "active"
    bundle.last_promoted_at = _now()
    db.add(
        PolicyBundleActivation(
            id=uuid4().hex,
            team_id=team_id,
            bundle_id=bundle.id,
            activated_by_user_id=activated_by_user_id,
            replaced_bundle_id=previous_bundle.id if previous_bundle is not None and previous_bundle.id != bundle.id else None,
            reason="Promoted after passing policy evaluation.",
        )
    )
    db.query(PolicyLesson).filter(PolicyLesson.team_id == team_id, PolicyLesson.bundle_id == bundle.id).update(
        {"approved": True}, synchronize_session=False
    )
    db.commit()
    return get_active_policy_bundle_view(db, team_id)


def rollback_policy_bundle(
    db: Session,
    *,
    team_id: int,
    activated_by_user_id: int | None = None,
    expected_current_bundle_id: str | None = None,
) -> ActivePolicyBundleResponse:
    ensure_team_policy_lab(db, team_id, created_by_user_id=activated_by_user_id)
    history = (
        db.query(PolicyBundleActivation)
        .filter(PolicyBundleActivation.team_id == team_id)
        .order_by(PolicyBundleActivation.activated_at.desc())
        .limit(2)
        .all()
    )
    if len(history) < 2:
        raise ValueError("No previous policy activation is available to roll back to.")
    current = history[0]
    if expected_current_bundle_id is not None and current.bundle_id != expected_current_bundle_id:
        raise ValueError("Rollback target does not match the current active policy bundle.")
    previous = history[1]
    current_bundle = _bundle_by_id(db, team_id, current.bundle_id)
    previous_bundle = _bundle_by_id(db, team_id, previous.bundle_id)
    if current_bundle is not None:
        current_bundle.status = "candidate"
    if previous_bundle is None:
        raise ValueError("Previous policy bundle not found.")
    previous_bundle.status = "active"
    previous_bundle.last_promoted_at = _now()
    db.add(
        PolicyBundleActivation(
            id=uuid4().hex,
            team_id=team_id,
            bundle_id=previous_bundle.id,
            activated_by_user_id=activated_by_user_id,
            replaced_bundle_id=current.bundle_id,
            reason="Rolled back to previous activation.",
        )
    )
    db.query(PolicyLesson).filter(PolicyLesson.team_id == team_id, PolicyLesson.bundle_id == previous_bundle.id).update(
        {"approved": True}, synchronize_session=False
    )
    db.commit()
    return get_active_policy_bundle_view(db, team_id)

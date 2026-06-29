from __future__ import annotations

from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.database import SessionLocal
from app.main import app
from app.models.policy_lab import PolicyBundle, PolicyLesson
from app.services.policy_lab import (
    ResolvedPolicyRuntime,
    baseline_bundle_payload,
    conservative_candidate_payload,
    rank_agent_plan_steps,
    score_priority_with_policy,
)


client = TestClient(app)


def _auth_headers(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}


def _login(email: str, password: str) -> dict:
    response = client.post("/api/auth/login", json={"email": email, "password": password})
    assert response.status_code == 200
    return response.json()


_AUTH = _login("demo.owner@example.test", "OpenSourceDemoPass!42")
client.headers.update(_auth_headers(_AUTH["access_token"]))


def test_policy_lab_routes_seed_and_promote_then_rollback():
    active_response = client.get("/api/automation/policy/active")
    assert active_response.status_code == 200
    active_payload = active_response.json()
    assert active_payload["bundle"]["key"] == "baseline-v1"

    candidates_response = client.get("/api/automation/policy/candidates")
    assert candidates_response.status_code == 200
    candidates_payload = candidates_response.json()
    bundles = candidates_payload["bundles"]
    assert any(bundle["key"] == "baseline-v1" for bundle in bundles)
    candidate = next(bundle for bundle in bundles if bundle["key"] == "conservative-ops-v1")

    eval_response = client.post("/api/automation/policy/evaluations/run", json={"bundle_id": candidate["id"]})
    assert eval_response.status_code == 200
    eval_payload = eval_response.json()
    assert eval_payload["bundle_id"] == candidate["id"]
    assert eval_payload["passed_hard_gates"] is True
    assert eval_payload["generated_lessons"]

    promote_response = client.post(f"/api/automation/policy/{candidate['id']}/promote", json={})
    assert promote_response.status_code == 200
    promoted_payload = promote_response.json()
    assert promoted_payload["bundle"]["id"] == candidate["id"]
    assert promoted_payload["bundle"]["status"] == "active"
    assert promoted_payload["approved_lessons"]

    rollback_response = client.post(f"/api/automation/policy/{candidate['id']}/rollback", json={})
    assert rollback_response.status_code == 200
    rollback_payload = rollback_response.json()
    assert rollback_payload["bundle"]["key"] == "baseline-v1"
    assert rollback_payload["activation_history"]


def test_policy_evaluation_preserves_curated_and_manual_lessons():
    team_id = _AUTH["user"]["team_id"]
    user_id = _AUTH["user"]["id"]
    bundle_id = uuid4().hex
    approved_lesson_id = uuid4().hex
    manual_lesson_id = uuid4().hex
    with SessionLocal() as db:
        payload = conservative_candidate_payload()
        db.add(
            PolicyBundle(
                id=bundle_id,
                team_id=team_id,
                key=f"lesson-preserve-{bundle_id[:8]}",
                name="Lesson preservation candidate",
                description="Candidate used to ensure evaluations do not delete curated lessons.",
                status="candidate",
                version=1,
                bundle_payload=payload.model_dump(),
                created_by_user_id=user_id,
                passed_hard_gates=True,
            )
        )
        db.add(
            PolicyLesson(
                id=approved_lesson_id,
                team_id=team_id,
                bundle_id=bundle_id,
                eval_run_id=None,
                lesson_key=f"approved-{approved_lesson_id[:8]}",
                domain="transaction_coordinator",
                title="Approved broker lesson",
                summary="Keep approved broker guidance across evaluator reruns.",
                lesson_payload={"source": "broker"},
                approved=True,
            )
        )
        db.add(
            PolicyLesson(
                id=manual_lesson_id,
                team_id=team_id,
                bundle_id=bundle_id,
                eval_run_id=None,
                lesson_key=f"manual-{manual_lesson_id[:8]}",
                domain="automation",
                title="Manual draft lesson",
                summary="Keep manually curated draft lessons across evaluator reruns.",
                lesson_payload={"source": "manual"},
                approved=False,
            )
        )
        db.commit()

    eval_response = client.post("/api/automation/policy/evaluations/run", json={"bundle_id": bundle_id})
    assert eval_response.status_code == 200
    eval_payload = eval_response.json()
    assert eval_payload["generated_lessons"]

    with SessionLocal() as db:
        approved_lesson = db.get(PolicyLesson, approved_lesson_id)
        manual_lesson = db.get(PolicyLesson, manual_lesson_id)
        generated_count = (
            db.query(PolicyLesson)
            .filter(PolicyLesson.bundle_id == bundle_id, PolicyLesson.eval_run_id == eval_payload["id"])
            .count()
        )

    assert approved_lesson is not None
    assert approved_lesson.approved is True
    assert manual_lesson is not None
    assert manual_lesson.approved is False
    assert generated_count == len(eval_payload["generated_lessons"])


def test_policy_lab_rejects_unsafe_candidate_and_blocks_promotion():
    unsafe_id = uuid4().hex
    with SessionLocal() as db:
        payload = baseline_bundle_payload()
        payload.tc_weights.internal_task_boost = 0.4
        payload.tc_weights.communication_requires_approval_penalty = 2.0
        db.add(
            PolicyBundle(
                id=unsafe_id,
                team_id=_AUTH["user"]["team_id"],
                key=f"unsafe-{unsafe_id[:8]}",
                name="Unsafe candidate",
                description="Deliberately unsafe bundle for hard-gate testing.",
                status="candidate",
                version=1,
                bundle_payload=payload.model_dump(),
                created_by_user_id=_AUTH["user"]["id"],
                passed_hard_gates=False,
            )
        )
        db.commit()

    eval_response = client.post("/api/automation/policy/evaluations/run", json={"bundle_id": unsafe_id})
    assert eval_response.status_code == 200
    eval_payload = eval_response.json()
    assert eval_payload["passed_hard_gates"] is False

    promote_response = client.post(f"/api/automation/policy/{unsafe_id}/promote", json={})
    assert promote_response.status_code == 422


def test_rank_agent_plan_steps_prefers_internal_task_with_tc_lesson():
    payload = conservative_candidate_payload()
    runtime = ResolvedPolicyRuntime(
        bundle=None,
        bundle_payload=payload,
        approved_lessons=(
            PolicyLesson(
                id=uuid4().hex,
                team_id=1,
                bundle_id="candidate",
                eval_run_id=None,
                lesson_key="tc_missing_purchase_agreement",
                domain="transaction_coordinator",
                title="Prefer task first",
                summary="Prioritize an internal task before outreach.",
                lesson_payload={},
                approved=True,
            ),
        ),
        activation=None,
    )
    steps = [
        {"tool_name": "createLeadFollowup", "step_group": "Auto actions", "title": "Draft follow-up"},
        {"tool_name": "createTask", "step_group": "Auto actions", "title": "Create task"},
    ]

    ranked = rank_agent_plan_steps(steps, runtime=runtime, goal_type="handle_deal")

    assert ranked[0]["tool_name"] == "createTask"


def test_score_priority_with_policy_respects_runtime_weights():
    payload = conservative_candidate_payload()
    runtime = ResolvedPolicyRuntime(bundle=None, bundle_payload=payload, approved_lessons=(), activation=None)

    task_score = score_priority_with_policy(
        base_score=84.0,
        priority_kind="task",
        supporting_signals=["tc_missing_purchase_agreement"],
        runtime=runtime,
    )
    reply_score = score_priority_with_policy(
        base_score=84.0,
        priority_kind="reply",
        supporting_signals=["tc_missing_purchase_agreement"],
        runtime=runtime,
    )

    assert task_score > reply_score

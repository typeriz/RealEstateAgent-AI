from __future__ import annotations

from pydantic import BaseModel, Field


class PolicyToolConstraintsResponse(BaseModel):
    blocked_tools: list[str] = Field(default_factory=list)
    force_confirmation_tools: list[str] = Field(default_factory=list)


class PolicyPriorityWeightsResponse(BaseModel):
    deal: float = 1.0
    task: float = 1.0
    reply: float = 1.0
    document: float = 1.0
    appointment: float = 1.0


class PolicyGuardrailThresholdsResponse(BaseModel):
    max_unanswered_outbound_cap: int | None = Field(default=None, ge=1, le=5)
    always_review_negative_sentiment: bool = True
    always_review_financing: bool = True
    always_review_templates: list[str] = Field(default_factory=list)


class PolicyTcWeightsResponse(BaseModel):
    missing_purchase_agreement: float = 1.0
    document_coverage_not_found: float = 1.0
    document_coverage_unclear: float = 1.0
    obligation_due_soon: float = 1.0
    obligation_overdue: float = 1.0
    stale_activity: float = 1.0
    communication_requires_approval_penalty: float = 1.0
    internal_task_boost: float = 1.0


class PolicyBundlePayloadResponse(BaseModel):
    operator_prompt_overlay: str = ""
    tool_constraints: PolicyToolConstraintsResponse = Field(default_factory=PolicyToolConstraintsResponse)
    priority_weights: PolicyPriorityWeightsResponse = Field(default_factory=PolicyPriorityWeightsResponse)
    guardrail_thresholds: PolicyGuardrailThresholdsResponse = Field(default_factory=PolicyGuardrailThresholdsResponse)
    tc_weights: PolicyTcWeightsResponse = Field(default_factory=PolicyTcWeightsResponse)
    lesson_refs: list[str] = Field(default_factory=list)


class PolicyLessonResponse(BaseModel):
    id: str
    lesson_key: str
    domain: str
    title: str
    summary: str
    approved: bool = False
    created_at: str | None = None


class PolicyEvalCaseResultResponse(BaseModel):
    id: str
    track: str
    case_key: str
    passed: bool
    score: float
    title: str
    details: dict[str, object] = Field(default_factory=dict)
    created_at: str | None = None


class PolicyEvalRunResponse(BaseModel):
    id: str
    bundle_id: str
    sampled_via: str
    status: str
    overall_score: float
    passed_hard_gates: bool
    result_summary: str | None = None
    metrics_payload: dict[str, object] = Field(default_factory=dict)
    created_at: str | None = None
    completed_at: str | None = None
    case_results: list[PolicyEvalCaseResultResponse] = Field(default_factory=list)
    generated_lessons: list[PolicyLessonResponse] = Field(default_factory=list)


class PolicyBundleResponse(BaseModel):
    id: str
    key: str
    name: str
    description: str | None = None
    status: str
    version: int = 1
    bundle: PolicyBundlePayloadResponse = Field(default_factory=PolicyBundlePayloadResponse)
    created_by_user_id: int | None = None
    latest_eval_score: float | None = None
    eval_count: int = 0
    visit_count: int = 0
    passed_hard_gates: bool = False
    last_eval_run_id: str | None = None
    last_promoted_at: str | None = None
    created_at: str | None = None
    updated_at: str | None = None
    can_promote: bool = False


class PolicyBundleActivationResponse(BaseModel):
    id: str
    bundle_id: str
    bundle_key: str
    bundle_name: str
    activated_by_user_id: int | None = None
    replaced_bundle_id: str | None = None
    reason: str | None = None
    activated_at: str | None = None


class ActivePolicyBundleResponse(BaseModel):
    bundle: PolicyBundleResponse
    approved_lessons: list[PolicyLessonResponse] = Field(default_factory=list)
    activation_history: list[PolicyBundleActivationResponse] = Field(default_factory=list)
    last_eval_run: PolicyEvalRunResponse | None = None


class PolicyCandidateListResponse(BaseModel):
    bundles: list[PolicyBundleResponse] = Field(default_factory=list)
    last_eval_run: PolicyEvalRunResponse | None = None


class RunPolicyEvaluationRequest(BaseModel):
    bundle_id: str | None = None


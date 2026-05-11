from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Literal


AssistantAutoMode = Literal["manual", "assist", "auto"]
ActionRisk = Literal["low", "medium", "high"]


@dataclass(frozen=True)
class ActionPolicy:
    risk: ActionRisk
    is_mutation: bool
    is_external: bool
    is_destructive: bool = False


READ_ONLY_TOOLS = {
    "navigateToRoute",
    "listTasks",
    "listCalendarEvents",
    "draftEmail",
    "replyToEmail",
    "summarizeLead",
    "listRecentLeads",
    "searchContacts",
    "searchCRMIntelligence",
    "searchInboxMessages",
    "searchCalendarEvents",
    "searchCaliforniaRealEstateKnowledgeBase",
    "searchLeadNotes",
    "searchProperties",
    "calculateMortgageScenario",
    "calculateAffordability",
    "calculateLtv",
    "estimateClosingCosts",
    "createProposalSpreadsheet",
    "getDailyIntelligenceBrief",
    "getDocumentContent",
    "listDownloads",
    "searchDownloads",
    "getDownloadMetadata",
    "getLatestDownload",
    "getDownloadsForEntity",
    "reviewManagedDownload",
    "reviewCurrentPage",
    "listWalkthroughs",
    "getWalkthroughStatus",
    "getWalkthroughAssets",
    "getWalkthroughProcessorHealth",
    "getDealTimeline",
    "getTransactionCoordinatorSnapshot",
    "analyzeDocumentIntelligence",
    "compareDocumentToKnowledgeBase",
    "confirmPendingAction",
    "cancelPendingAction",
    "updatePendingAction",
}

LOW_RISK_MUTATIONS = {
    "createTask",
    "createReminder",
    "appendLeadNote",
    "addLeadTags",
    "completeLeadTask",
    "attachNoteToContact",
    "attachDownloadToEmail",
    "createWalkthroughProcessingJob",
    "attachWalkthroughToListing",
    "generateWalkthroughMarketingCopy",
    "createWalkthroughShareLink",
    "createLeadFollowup",
}

MEDIUM_RISK_MUTATIONS = {
    "updateTask",
    "createLead",
}

HIGH_RISK_MUTATIONS = {
    "sendEmail",
    "sendSms",
    "sendLeadMessage",
    "sendProposalEmail",
    "assignLeadOwner",
    "updateLeadStage",
    "deleteTask",
    "createCalendarEvent",
    "updateCalendarEvent",
    "cancelCalendarEvent",
}


def normalize_auto_mode(value: str | None) -> AssistantAutoMode:
    normalized = str(value or "").strip().lower()
    if normalized in {"manual", "assist", "auto"}:
        return normalized  # type: ignore[return-value]
    return "assist"


def classify_action_risk(action_type: str, payload: dict[str, Any] | None = None) -> ActionRisk:
    return get_action_policy(action_type, payload).risk


def get_action_policy(action_type: str, payload: dict[str, Any] | None = None) -> ActionPolicy:
    payload = payload or {}
    if action_type in READ_ONLY_TOOLS:
        return ActionPolicy(risk="low", is_mutation=False, is_external=False)
    if action_type in LOW_RISK_MUTATIONS:
        return ActionPolicy(risk="low", is_mutation=True, is_external=False)
    if action_type in MEDIUM_RISK_MUTATIONS:
        return ActionPolicy(risk="medium", is_mutation=True, is_external=False)
    if action_type == "updateLead":
        changed_fields = {str(key).lower() for key in payload.keys()}
        if changed_fields & {"stage", "status", "assigned_agent_id", "assigned_agent_email", "owner_name"}:
            return ActionPolicy(risk="high", is_mutation=True, is_external=False)
        return ActionPolicy(risk="medium", is_mutation=True, is_external=False)
    if action_type in HIGH_RISK_MUTATIONS:
        return ActionPolicy(
            risk="high",
            is_mutation=True,
            is_external=action_type in {"sendEmail", "sendSms", "sendLeadMessage", "sendProposalEmail", "createCalendarEvent", "updateCalendarEvent", "cancelCalendarEvent"},
            is_destructive=action_type in {"deleteTask"},
        )
    return ActionPolicy(risk="medium", is_mutation=True, is_external=False)


def should_auto_execute(action_type: str, payload: dict[str, Any] | None, *, auto_mode: str | None) -> bool:
    policy = get_action_policy(action_type, payload)
    mode = normalize_auto_mode(auto_mode)
    if not policy.is_mutation:
        return True
    if mode == "manual":
        return False
    if policy.is_external or policy.is_destructive or policy.risk == "high":
        return False
    if mode == "assist":
        return policy.risk == "low"
    return policy.risk in {"low", "medium"}


def execution_label(*, auto_mode: str | None, auto_executed: bool, risk: ActionRisk) -> str:
    mode = normalize_auto_mode(auto_mode)
    if auto_executed:
        return f"Auto-executed in {mode.title()} Mode ({risk} risk)"
    if mode == "manual":
        return f"Manual Mode review ({risk} risk)"
    return f"Awaiting approval ({risk} risk)"

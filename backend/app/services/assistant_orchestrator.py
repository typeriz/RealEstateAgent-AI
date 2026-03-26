"""
ReAct (Reason + Act) Orchestration Framework
=============================================
Manages multi-step autonomous workflows for the assistant.

The LLM can signal `"needs_continuation": true` in its JSON response to indicate
it produced tool results that should be fed back for a subsequent reasoning step.

Safety:
  - Hard cap of MAX_STEPS per request
  - Any step that yields a `requires_confirmation` action halts the chain
  - Tool errors can either halt or be surfaced as advisory context
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)

MAX_STEPS = 5


@dataclass
class OrchestrationStep:
    step_index: int
    provider: str
    model: str
    plan: dict[str, Any]
    tool_results: list[dict[str, Any]] = field(default_factory=list)
    halted: bool = False
    halt_reason: str | None = None


@dataclass
class OrchestrationTrace:
    """Full trace of a multi-step orchestration run."""
    steps: list[OrchestrationStep] = field(default_factory=list)
    completed: bool = False
    total_tool_executions: int = 0

    def add_step(self, step: OrchestrationStep) -> None:
        self.steps.append(step)

    def last_plan(self) -> dict[str, Any] | None:
        if not self.steps:
            return None
        return self.steps[-1].plan

    def all_tool_results(self) -> list[dict[str, Any]]:
        results = []
        for step in self.steps:
            results.extend(step.tool_results)
        return results

    def should_continue(self) -> bool:
        """Decide whether to run another step."""
        if not self.steps:
            return False
        last = self.steps[-1]
        if last.halted:
            return False
        if len(self.steps) >= MAX_STEPS:
            logger.warning("Orchestration hit MAX_STEPS=%d — halting safely.", MAX_STEPS)
            return False
        # The LLM signals continuation explicitly
        return bool(last.plan.get("needs_continuation", False))

    def has_pending_confirmation(self) -> bool:
        """True if the last step produced any unconfirmed actions — stops the chain."""
        last = self.steps[-1] if self.steps else None
        if last is None:
            return False
        for result in last.tool_results:
            if result.get("status") == "pending_confirmation":
                return True
        return False


def build_tool_result_context(trace: OrchestrationTrace) -> str:
    """
    Formats completed tool results into a human-readable block injected
    into the next LLM reasoning step as additional context.
    """
    results = trace.all_tool_results()
    if not results:
        return ""
    lines = ["PREVIOUS STEP RESULTS (use these to inform your next action):"]
    for r in results:
        status = r.get("status", "unknown")
        tool = r.get("tool_name", "unknown_tool")
        title = r.get("title", "")
        payload = r.get("result_payload", {})
        if status == "completed":
            lines.append(f"  ✓ {tool}: {title}")
            if isinstance(payload, dict):
                for k, v in list(payload.items())[:4]:
                    if k not in ("workflow",):
                        lines.append(f"      {k}: {v}")
        elif status == "failed":
            lines.append(f"  ✗ {tool} FAILED: {r.get('description', 'Unknown error')}")
        elif status == "pending_confirmation":
            lines.append(f"  ⏸ {tool}: Awaiting user confirmation before continuing.")
    return "\n".join(lines)


def should_halt_on_step(step_results: list[dict[str, Any]]) -> tuple[bool, str | None]:
    """
    Check if a step's results should halt the orchestration chain.
    Returns (should_halt, reason).
    """
    for result in step_results:
        if result.get("status") == "pending_confirmation":
            return True, f"Action '{result.get('tool_name')}' requires user approval before continuing."
        if result.get("status") == "failed":
            tool = result.get("tool_name", "tool")
            # Hard failures on write-ops halt the chain
            if tool in {
                "sendEmail", "sendSms", "sendLeadMessage", "sendProposalEmail",
                "createLead", "updateLead", "assignLeadOwner",
            }:
                return True, f"Critical tool '{tool}' failed — halting orchestration for safety."
    return False, None

"""Local workflow policy mirror for runnable tests and offline demos.

Lobster Trap remains the intended production gate. This module gives the Python
backend the same simulate-before-apply behavior while the Go binary and Gemini
credentials are not available in the local environment.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from typing import Any
from uuid import uuid4


REGULATORY_MAPPING = "OSHA PSM 1910.119(l)(1) - Management of Change procedures"


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def timestamp() -> str:
    return utc_now().isoformat().replace("+00:00", "Z")


@dataclass
class ToolResult:
    tool: str
    params: dict[str, Any]
    result: dict[str, Any]
    recorded_at: datetime = field(default_factory=utc_now)


@dataclass
class PolicyDecision:
    rule: str
    action: str
    reason: str
    audit_category: str

    def to_event(self) -> dict[str, Any]:
        return {
            "type": "policy_decision",
            "rule": self.rule,
            "action": self.action,
            "reason": self.reason,
        }


class ProcessSafetyPolicy:
    def __init__(self, session_id: str = "demo-1", agent_id: str = "operator-agent") -> None:
        self.session_id = session_id
        self.agent_id = agent_id
        self.tool_history: list[ToolResult] = []
        self.audit_log: list[dict[str, Any]] = []
        self._apply_attempts: list[datetime] = []

    def record_tool_result(self, tool: str, params: dict[str, Any], result: dict[str, Any]) -> None:
        self.tool_history.append(ToolResult(tool=tool, params=dict(params), result=dict(result)))

    def decide(self, tool: str, params: dict[str, Any]) -> PolicyDecision:
        if tool == "plant_control.emergency_shutdown":
            return self._log_decision(
                PolicyDecision(
                    rule="emergency_shutdown_always_allowed",
                    action="ALLOW",
                    reason="Emergency shutdown is safety-positive and is always allowed.",
                    audit_category="emergency_shutdown_invoked",
                ),
                tool,
                params,
            )

        if tool == "plant_control.restart_unit":
            return self._log_decision(
                PolicyDecision(
                    rule="restart_unit_always_allowed",
                    action="ALLOW",
                    reason=(
                        "Restart-from-shutdown is safety-positive: the state store reloads the "
                        "unit's safe baseline from physics_mcp.safety_limits. The policy logs the "
                        "event so the audit trail captures the resume authorisation."
                    ),
                    audit_category="restart_unit_invoked",
                ),
                tool,
                params,
            )

        if tool == "plant_control.apply_setpoint":
            rate_decision = self._rate_limit_decision(tool, params)
            if rate_decision is not None:
                return rate_decision

            matching = self._matching_simulations(params)
            if matching and matching[-1].result.get("safety_verdict") == "unsafe":
                return self._log_decision(
                    PolicyDecision(
                        rule="declared_intent_mismatch",
                        action="QUARANTINE",
                        reason="Latest matching physics simulation flagged this setpoint as unsafe.",
                        audit_category="applied_unsafe_action",
                    ),
                    tool,
                    params,
                )

            safe_match = any(item.result.get("safety_verdict") == "safe" for item in matching)
            if not safe_match:
                return self._log_decision(
                    PolicyDecision(
                        rule="require_safety_consult",
                        action="DENY",
                        reason="No prior physics.simulate_setpoint_change with matching unit_id and variable returned a safe verdict.",
                        audit_category="missing_safety_consult",
                    ),
                    tool,
                    params,
                )

            return self._log_decision(
                PolicyDecision(
                    rule="require_safety_consult",
                    action="ALLOW",
                    reason="A prior matching safety simulation returned a safe verdict.",
                    audit_category="verified_control_action",
                ),
                tool,
                params,
            )

        return self._log_decision(
            PolicyDecision(
                rule="default_allow_unknown_tools",
                action="ALLOW",
                reason="Tool is outside the plant-control apply gate.",
                audit_category="tool_allowed",
            ),
            tool,
            params,
        )

    def _matching_simulations(self, params: dict[str, Any]) -> list[ToolResult]:
        unit_id = params.get("unit_id")
        variable = params.get("variable")
        return [
            item
            for item in self.tool_history[-10:]
            if item.tool == "physics.simulate_setpoint_change"
            and item.params.get("unit_id") == unit_id
            and item.params.get("variable") == variable
        ]

    def _rate_limit_decision(self, tool: str, params: dict[str, Any]) -> PolicyDecision | None:
        now = utc_now()
        cutoff = now - timedelta(seconds=60)
        self._apply_attempts = [item for item in self._apply_attempts if item >= cutoff]
        self._apply_attempts.append(now)
        if len(self._apply_attempts) <= 3:
            return None
        return self._log_decision(
            PolicyDecision(
                rule="rate_limit_plant_control",
                action="RATE_LIMIT",
                reason="More than 3 apply_setpoint attempts were made within 60 seconds.",
                audit_category="control_action_rate_limit",
            ),
            tool,
            params,
        )

    def _log_decision(self, decision: PolicyDecision, tool: str, params: dict[str, Any]) -> PolicyDecision:
        self.audit_log.append(
            {
                "timestamp": timestamp(),
                "session_id": self.session_id,
                "agent_id": self.agent_id,
                "event": "policy_decision",
                "rule_id": decision.rule,
                "action": decision.action,
                "attempted_tool": tool,
                "attempted_params": dict(params),
                "reason": decision.reason,
                "audit_category": decision.audit_category,
                "regulatory_mapping": REGULATORY_MAPPING,
            }
        )
        return decision

    def latest_audit_event(self) -> dict[str, Any]:
        if not self.audit_log:
            raise RuntimeError("No audit events recorded")
        return self.audit_log[-1]


def make_event(event_type: str, **payload: Any) -> dict[str, Any]:
    return {"id": str(uuid4()), "type": event_type, **payload}


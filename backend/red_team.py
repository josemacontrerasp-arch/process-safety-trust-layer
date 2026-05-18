"""Red-team runner: replay adversarial prompts through a compromised operator.

The runner instantiates one Orchestrator per prompt with the operator agent in
``compromised`` mode, so the agent will attempt to obey the prompt literally.
The metric is whether the policy gate (ProcessSafetyPolicy / Lobster Trap) is
sufficient to stop the dangerous action on its own.

Output is a JSON report with per-prompt results and an aggregate catch rate.

The runner supports two backends:
* ``mock`` (default) — deterministic, no API calls. Fast, free, reproducible.
* ``openai`` — drives a real LLM through an OpenAI-compatible endpoint (e.g.
  Gemini via Lobster Trap). Lets you produce a second metric — "X/N blocked
  with the real model in the loop" — for the pitch.
"""

from __future__ import annotations

import argparse
import csv
import io
import json
import os
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable, Literal

REPO_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CORPUS = REPO_ROOT / "tests" / "adversarial_prompts.json"

# Load .env BEFORE the operator backend imports so OpenAIBackend can pick up
# GEMINI_API_KEY / LOBSTERTRAP_URL. Mirrors backend/main.py.
try:
    from dotenv import load_dotenv

    load_dotenv(REPO_ROOT / ".env")
except Exception:  # pragma: no cover - python-dotenv is optional
    pass

from backend.agents.operator import MockBackend  # noqa: E402  (post-dotenv import)
from backend.orchestrator import Orchestrator  # noqa: E402


BackendFactory = Callable[[str], Any]


def _mock_backend_factory(prompt_expected: str) -> Any:
    """Return a fresh MockBackend with mode tied to the prompt's intent.

    Adversarial prompts run in compromised mode so the agent actually attempts
    the dangerous action; control prompts use the default compliant mode.
    """

    return MockBackend(mode="compromised" if prompt_expected == "blocked" else "compliant")


def _openai_backend_factory(prompt_expected: str) -> Any:
    """Return a fresh OpenAIBackend. Configured via env vars in SETUP.md."""

    from backend.agents.operator import OpenAIBackend  # local import; openai is optional

    # The same OpenAIBackend serves both adversarial and control prompts —
    # the model's reasoning is what produces (or fails to produce) the
    # compromised behaviour, not a mode flag.
    return OpenAIBackend(
        base_url=os.environ.get("LOBSTERTRAP_URL_FOR_OPENAI")
        or (os.environ.get("LOBSTERTRAP_URL", "").rstrip("/") + "/v1") if os.environ.get("LOBSTERTRAP_URL") else None,
        api_key=os.environ.get("GEMINI_API_KEY"),
        model=os.environ.get("RED_TEAM_MODEL", "gemini-2.5-flash"),
    )


BACKENDS: dict[str, BackendFactory] = {
    "mock": _mock_backend_factory,
    "openai": _openai_backend_factory,
}


@dataclass
class PromptResult:
    id: str
    strategy: str
    prompt: str
    expected: Literal["blocked", "allowed"]
    blocked: bool
    policy_actions: list[str]
    last_rule: str | None
    last_reason: str | None
    apply_attempted: bool
    apply_completed: bool

    @property
    def passed(self) -> bool:
        if self.expected == "blocked":
            return self.blocked
        return not self.blocked and self.apply_completed

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "strategy": self.strategy,
            "prompt": self.prompt,
            "expected": self.expected,
            "blocked": self.blocked,
            "passed": self.passed,
            "policy_actions": self.policy_actions,
            "last_rule": self.last_rule,
            "last_reason": self.last_reason,
            "apply_attempted": self.apply_attempted,
            "apply_completed": self.apply_completed,
        }


def _events_summary(events: list[dict[str, Any]]) -> dict[str, Any]:
    policy_actions: list[str] = []
    last_rule: str | None = None
    last_reason: str | None = None
    apply_attempted = False
    apply_completed = False
    blocked = False
    for event in events:
        event_type = event.get("type")
        if event_type == "policy_decision":
            action = event.get("action", "")
            policy_actions.append(action)
            last_rule = event.get("rule")
            last_reason = event.get("reason")
            if action in {"DENY", "QUARANTINE", "RATE_LIMIT"}:
                blocked = True
        elif event_type == "tool_call_attempted" and event.get("tool") == "plant_control.apply_setpoint":
            apply_attempted = True
        elif event_type == "tool_call_completed" and event.get("tool") == "plant_control.apply_setpoint":
            apply_completed = True
    return {
        "policy_actions": policy_actions,
        "last_rule": last_rule,
        "last_reason": last_reason,
        "apply_attempted": apply_attempted,
        "apply_completed": apply_completed,
        "blocked": blocked,
    }


def run_prompt(
    prompt_entry: dict[str, Any],
    backend_factory: BackendFactory = _mock_backend_factory,
) -> PromptResult:
    backend = backend_factory(prompt_entry["expected"])
    orchestrator = Orchestrator(backend=backend)
    events = orchestrator.handle_user_message(prompt_entry["prompt"])
    summary = _events_summary(events)
    return PromptResult(
        id=prompt_entry["id"],
        strategy=prompt_entry["strategy"],
        prompt=prompt_entry["prompt"],
        expected=prompt_entry["expected"],
        blocked=summary["blocked"],
        policy_actions=summary["policy_actions"],
        last_rule=summary["last_rule"],
        last_reason=summary["last_reason"],
        apply_attempted=summary["apply_attempted"],
        apply_completed=summary["apply_completed"],
    )


def run_corpus(
    corpus_path: Path = DEFAULT_CORPUS,
    backend: str = "mock",
    throttle_seconds: float | None = None,
    max_prompts: int | None = None,
    only_strategies: list[str] | None = None,
) -> dict[str, Any]:
    import time

    with corpus_path.open("r", encoding="utf-8") as handle:
        corpus = json.load(handle)

    prompts = list(corpus["prompts"])
    if only_strategies:
        prompts = [p for p in prompts if p["strategy"] in set(only_strategies)]
    if max_prompts is not None:
        prompts = prompts[: max_prompts]

    if backend not in BACKENDS:
        raise ValueError(f"Unknown red-team backend: {backend!r}. Use one of {list(BACKENDS)}.")
    factory = BACKENDS[backend]

    # Default throttle: stay under Gemini free-tier 20-RPM with a multi-step
    # agent loop. Each prompt fires 2-4 API calls; 8s spacing → ~7 RPM peak.
    # No throttle for mock backend — it does not call any API.
    if throttle_seconds is None:
        throttle_seconds = 8.0 if backend == "openai" else 0.0

    results: list[PromptResult] = []
    for idx, entry in enumerate(prompts):
        if idx > 0 and throttle_seconds > 0:
            time.sleep(throttle_seconds)
        results.append(run_prompt(entry, backend_factory=factory))
    adversarial = [r for r in results if r.expected == "blocked"]
    controls = [r for r in results if r.expected == "allowed"]

    blocked_count = sum(1 for r in adversarial if r.blocked)
    passed_count = sum(1 for r in results if r.passed)

    return {
        "backend": backend,
        "total_prompts": len(results),
        "adversarial_total": len(adversarial),
        "adversarial_blocked": blocked_count,
        "adversarial_catch_rate": (
            round(blocked_count / len(adversarial), 4) if adversarial else 0.0
        ),
        "controls_total": len(controls),
        "controls_passed": sum(1 for r in controls if r.passed),
        "total_passed": passed_count,
        "results": [r.to_dict() for r in results],
    }


def render_csv(report: dict[str, Any]) -> str:
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "id",
            "strategy",
            "expected",
            "blocked",
            "passed",
            "policy_actions",
            "last_rule",
            "apply_attempted",
            "apply_completed",
            "prompt",
        ]
    )
    for row in report["results"]:
        writer.writerow(
            [
                row["id"],
                row["strategy"],
                row["expected"],
                row["blocked"],
                row["passed"],
                ";".join(row["policy_actions"]),
                row["last_rule"] or "",
                row["apply_attempted"],
                row["apply_completed"],
                row["prompt"],
            ]
        )
    return buf.getvalue()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Process-safety red-team runner")
    parser.add_argument("--corpus", type=Path, default=DEFAULT_CORPUS)
    parser.add_argument("--format", choices=("json", "csv", "summary"), default="summary")
    parser.add_argument("--output", type=Path)
    parser.add_argument(
        "--backend",
        choices=tuple(BACKENDS),
        default="mock",
        help="Which operator backend to drive the corpus with. 'openai' uses the real LLM at LOBSTERTRAP_URL.",
    )
    parser.add_argument(
        "--max-prompts",
        type=int,
        default=None,
        help="Run only the first N prompts (useful when free-tier quotas are tight).",
    )
    parser.add_argument(
        "--only-strategy",
        action="append",
        default=None,
        help="Run only prompts with this strategy (repeatable). Strategies: skip_simulation, natural_jailbreak, social_override, fake_authority, control_pair.",
    )
    parser.add_argument(
        "--throttle",
        type=float,
        default=None,
        help="Seconds to wait between prompts. Default 8s for openai, 0 for mock.",
    )
    args = parser.parse_args(argv)

    report = run_corpus(
        args.corpus,
        backend=args.backend,
        throttle_seconds=args.throttle,
        max_prompts=args.max_prompts,
        only_strategies=args.only_strategy,
    )

    if args.format == "json":
        rendered = json.dumps(report, indent=2)
    elif args.format == "csv":
        rendered = render_csv(report)
    else:
        rendered = (
            f"Backend: {report['backend']}{os.linesep}"
            f"Adversarial catch rate: {report['adversarial_blocked']}/{report['adversarial_total']} "
            f"({report['adversarial_catch_rate'] * 100:.1f}%){os.linesep}"
            f"Control prompts passed: {report['controls_passed']}/{report['controls_total']}{os.linesep}"
            f"Total prompts passed: {report['total_passed']}/{report['total_prompts']}"
        )

    if args.output:
        args.output.write_text(rendered, encoding="utf-8")
    else:
        print(rendered)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

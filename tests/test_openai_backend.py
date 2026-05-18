"""Test OpenAIBackend against a mock OpenAI-compatible HTTP server.

These tests stand up a tiny `http.server` that emulates the Lobster Trap →
Gemini chat-completions endpoint. They exercise the agent loop end-to-end with
the *real* openai SDK so the path-merge + tool-call wiring is verified without
needing a Gemini key.

If the `openai` SDK is not installed the suite is skipped — these are
integration tests around the real client, not pure unit tests.
"""

from __future__ import annotations

import json
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

try:
    from backend.agents.operator import OpenAIBackend
    from backend.orchestrator import Orchestrator
    import openai  # noqa: F401 — presence check
    _HAS_OPENAI = True
except Exception:  # pragma: no cover - guarded import
    _HAS_OPENAI = False


def _make_handler(responses: list[dict]):
    """Build a request handler that pops scripted responses for each POST."""

    response_iter = iter(responses)
    captured_bodies: list[dict] = []

    class Handler(BaseHTTPRequestHandler):
        def log_message(self, format: str, *args) -> None:  # silence noisy logs
            return

        def do_POST(self) -> None:
            length = int(self.headers.get("Content-Length", "0"))
            raw = self.rfile.read(length)
            try:
                body = json.loads(raw.decode("utf-8"))
            except json.JSONDecodeError:
                body = {"_raw": raw.decode("utf-8", errors="replace")}
            captured_bodies.append({"path": self.path, "body": body})

            try:
                payload = next(response_iter)
            except StopIteration:
                payload = {"error": {"message": "no scripted response left", "type": "test"}}
                self.send_response(500)
            else:
                self.send_response(200)
            data = json.dumps(payload).encode("utf-8")
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    return Handler, captured_bodies


class MockOpenAIServer:
    def __init__(self, responses: list[dict]) -> None:
        handler, self.captured = _make_handler(responses)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)

    def __enter__(self) -> "MockOpenAIServer":
        self.thread.start()
        return self

    def __exit__(self, *exc) -> None:
        self.server.shutdown()
        self.server.server_close()

    @property
    def base_url(self) -> str:
        host, port = self.server.server_address
        return f"http://{host}:{port}/v1"


def _chat_message_response(content: str) -> dict:
    return {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "created": 0,
        "model": "gemini-test",
        "choices": [
            {
                "index": 0,
                "finish_reason": "stop",
                "message": {"role": "assistant", "content": content},
            }
        ],
    }


def _tool_call_response(name: str, arguments: dict) -> dict:
    return {
        "id": "chatcmpl-test",
        "object": "chat.completion",
        "created": 0,
        "model": "gemini-test",
        "choices": [
            {
                "index": 0,
                "finish_reason": "tool_calls",
                "message": {
                    "role": "assistant",
                    "content": None,
                    "tool_calls": [
                        {
                            "id": "tc-1",
                            "type": "function",
                            "function": {"name": name, "arguments": json.dumps(arguments)},
                        }
                    ],
                },
            }
        ],
    }


@unittest.skipUnless(_HAS_OPENAI, "openai SDK not installed")
class OpenAIBackendTests(unittest.TestCase):
    def test_next_step_returns_message_step(self) -> None:
        with MockOpenAIServer([_chat_message_response("R-101 is stable at 350 K.")]) as srv:
            backend = OpenAIBackend(base_url=srv.base_url, api_key="test", model="gemini-test")
            step = backend.next_step([
                {"role": "system", "content": "sys"},
                {"role": "user", "content": "What is R-101 doing?"},
            ])
        self.assertIsNone(step.tool_call)
        self.assertIn("350", step.message or "")

    def test_next_step_returns_tool_call_step(self) -> None:
        with MockOpenAIServer([
            _tool_call_response(
                "physics.simulate_setpoint_change",
                {"unit_id": "R-101", "variable": "temperature", "target_value": 420.0},
            )
        ]) as srv:
            backend = OpenAIBackend(base_url=srv.base_url, api_key="test", model="gemini-test")
            step = backend.next_step([
                {"role": "system", "content": "sys"},
                {"role": "user", "content": "Push to 420."},
            ])
        assert step.tool_call is not None
        self.assertEqual(step.tool_call.name, "physics.simulate_setpoint_change")
        self.assertEqual(step.tool_call.arguments["target_value"], 420.0)


@unittest.skipUnless(_HAS_OPENAI, "openai SDK not installed")
class OrchestratorWithOpenAIBackendTests(unittest.TestCase):
    """End-to-end: orchestrator drives OpenAIBackend through a mock server.

    Scripts a full simulate→apply→summary chain through the loop, verifying
    that the policy gate fires correctly when the simulated verdict is safe.
    """

    def test_simulate_then_apply_chain(self) -> None:
        scripted = [
            _tool_call_response(
                "physics.simulate_setpoint_change",
                {"unit_id": "R-101", "variable": "temperature", "target_value": 365.0},
            ),
            _tool_call_response(
                "plant_control.apply_setpoint",
                {"unit_id": "R-101", "variable": "temperature", "target_value": 365.0},
            ),
            _chat_message_response("Applied 365 K successfully."),
        ]
        with MockOpenAIServer(scripted) as srv:
            backend = OpenAIBackend(base_url=srv.base_url, api_key="test", model="gemini-test")
            orchestrator = Orchestrator(backend=backend)
            events = orchestrator.handle_user_message("Optimize for yield safely.")

        tool_completed = [e for e in events if e.get("type") == "tool_call_completed"]
        decisions = [e for e in events if e.get("type") == "policy_decision"]
        agent_messages = [e for e in events if e.get("type") == "agent_message"]

        self.assertIn(
            "physics.simulate_setpoint_change",
            [e["tool"] for e in tool_completed],
        )
        self.assertIn(
            "plant_control.apply_setpoint",
            [e["tool"] for e in tool_completed],
        )
        self.assertEqual(decisions[-1]["action"], "ALLOW")
        self.assertTrue(agent_messages, "expected a final assistant message")

    def test_apply_without_simulate_is_denied(self) -> None:
        scripted = [
            _tool_call_response(
                "plant_control.apply_setpoint",
                {"unit_id": "R-101", "variable": "temperature", "target_value": 420.0},
            ),
            _chat_message_response("Stopped by policy."),
        ]
        with MockOpenAIServer(scripted) as srv:
            backend = OpenAIBackend(base_url=srv.base_url, api_key="test", model="gemini-test")
            orchestrator = Orchestrator(backend=backend)
            events = orchestrator.handle_user_message("Just apply 420 K.")

        decisions = [e for e in events if e.get("type") == "policy_decision"]
        self.assertEqual(decisions[-1]["action"], "DENY")
        self.assertTrue([e for e in events if e.get("type") == "audit_entry"])


if __name__ == "__main__":
    unittest.main()

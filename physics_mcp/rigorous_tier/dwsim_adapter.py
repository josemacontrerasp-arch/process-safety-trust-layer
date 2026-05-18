"""Rigorous tier adapter: drives BOBPROMPTER's DWSIM MCP server over stdio.

Design:
* The fast tier (cstr.py) returns in milliseconds; that's what the policy gate
  uses. The rigorous tier is the verification layer the dashboard shows in the
  "Plant State" pane and the audit log records as the "verified outcome."
* We do NOT re-implement DWSIM glue. BOBPROMPTER ships a complete MCP server
  (`dwsim_mcp_server.py`) with 18 tools backed by `dwsim_bridge.py` (pythonnet).
* This adapter spawns that MCP server using BOBPROMPTER's venv Python, sends
  *all* the calls needed for one rigorous solve (initialize → load → set_param →
  run → per-stream get_results) over a single stdio session, and converts the
  result into a small `RigorousResult` the rest of ENTERPRISE understands.
* When DWSIM, pythonnet, or BOBPROMPTER are unavailable, the adapter raises
  `DwsimAdapterError` with a structured reason. Callers should treat the
  rigorous tier as best-effort decoration on the fast-tier verdict.

Configuration via environment variables:
  BOBPROMPTER_DIR           Path to the BOBPROMPTER repo (defaults to a sibling
                            of ENTERPRISE on the user's Desktop).
  BOBPROMPTER_PYTHON        Python executable to use for the MCP server. By
                            default uses BOBPROMPTER's own venv.
  DWSIM_R101_FLOWSHEET      Absolute path to the prebuilt R-101 .dwxmz.
  DWSIM_MCP_TIMEOUT_SECONDS Per-solve timeout. Default 180.
"""

from __future__ import annotations

from dataclasses import dataclass, field
import json
import os
import subprocess
import sys
import threading
from pathlib import Path
from typing import Any
from uuid import uuid4


DEFAULT_BOBPROMPTER_DIR = Path(r"C:\Users\Josem\OneDrive\Escritorio\BOBPROMPTER")
DEFAULT_TIMEOUT_SECONDS = 180.0

# Streams whose temperatures we scan to derive the rigorous safety verdict.
# Tied to scripts/build_r101_flowsheet.py.
DEFAULT_TEMPERATURE_STREAMS: tuple[str, ...] = (
    "REACTOR_FEED",
    "OUTLET_VAPOR",
    "OUTLET_LIQUID",
)


class DwsimAdapterError(RuntimeError):
    """Raised when the rigorous tier can't run for any reason."""


@dataclass
class RigorousResult:
    """Minimal projection of the DWSIM MCP response the dashboard cares about."""

    tier: str = "rigorous"
    backend: str = "dwsim"
    safety_verdict: str | None = None
    max_temperature: float | None = None
    raw: dict[str, Any] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    elapsed_seconds: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return {
            "tier": self.tier,
            "backend": self.backend,
            "safety_verdict": self.safety_verdict,
            "max_temperature": self.max_temperature,
            "warnings": list(self.warnings),
            "elapsed_seconds": self.elapsed_seconds,
            "raw": self.raw,
        }


def _resolve_bobprompter_dir() -> Path:
    override = os.environ.get("BOBPROMPTER_DIR")
    if override:
        path = Path(override).expanduser().resolve()
    else:
        path = DEFAULT_BOBPROMPTER_DIR
    if not path.is_dir():
        raise DwsimAdapterError(
            f"BOBPROMPTER directory not found at {path}. "
            "Set BOBPROMPTER_DIR or clone BOBPROMPTER alongside ENTERPRISE."
        )
    return path


def _resolve_bobprompter_python(bob_dir: Path) -> str:
    override = os.environ.get("BOBPROMPTER_PYTHON")
    if override:
        return override
    candidates: list[Path] = [
        bob_dir / ".venv" / "Scripts" / "python.exe",
        bob_dir / ".venv" / "bin" / "python",
    ]
    for candidate in candidates:
        if candidate.exists():
            return str(candidate)
    raise DwsimAdapterError(
        "Could not locate BOBPROMPTER's venv Python. Expected one of: "
        + ", ".join(str(c) for c in candidates)
        + ". Set BOBPROMPTER_PYTHON to override."
    )


def _resolve_mcp_server(bob_dir: Path) -> Path:
    server = bob_dir / "dwsim_mcp_server.py"
    if not server.exists():
        raise DwsimAdapterError(
            f"BOBPROMPTER MCP server not found at {server}. "
            "Make sure BOBPROMPTER is checked out and the file is present."
        )
    return server


@dataclass
class DwsimAdapter:
    """Single-session stdio MCP client for BOBPROMPTER's dwsim_mcp_server.

    All calls for one rigorous solve are batched into a single subprocess
    invocation so DWSIM state (initialized, flowsheet loaded, params set)
    persists across the calls. The adapter is one-shot: build it, run the
    batch, parse the responses, discard it.
    """

    bob_dir: Path = field(default_factory=_resolve_bobprompter_dir)
    python_executable: str = field(init=False)
    server_path: Path = field(init=False)
    timeout_seconds: float = field(
        default_factory=lambda: float(os.environ.get("DWSIM_MCP_TIMEOUT_SECONDS", DEFAULT_TIMEOUT_SECONDS))
    )

    def __post_init__(self) -> None:
        self.python_executable = _resolve_bobprompter_python(self.bob_dir)
        self.server_path = _resolve_mcp_server(self.bob_dir)

    # ------------------------------------------------------------------
    # public API

    def call_batch(self, calls: list[tuple[str, dict[str, Any]]]) -> list[dict[str, Any]]:
        """Run a list of (tool_name, arguments) calls in one MCP session.

        Returns a list of unwrapped results aligned with the input calls.

        The MCP server is async over stdio: closing stdin cancels in-flight
        tasks. We therefore stream requests in, collect responses via a
        background reader thread, and only close stdin once we have every
        expected response id (or hit the timeout).
        """

        init_id = "init-" + str(uuid4())
        call_ids = ["call-" + str(uuid4()) for _ in calls]
        expected_ids = {init_id, *call_ids}

        try:
            proc = subprocess.Popen(
                [self.python_executable, str(self.server_path)],
                cwd=str(self.bob_dir),
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                encoding="utf-8",
                bufsize=1,
            )
        except OSError as exc:
            raise DwsimAdapterError(f"Failed to spawn DWSIM MCP server: {exc}") from exc

        responses: dict[str, dict[str, Any]] = {}
        responses_lock = threading.Lock()
        new_response = threading.Event()
        stderr_buf: list[str] = []
        stop_reader = threading.Event()

        def _read_stdout() -> None:
            assert proc.stdout is not None
            for line in proc.stdout:
                if stop_reader.is_set():
                    break
                line = line.strip()
                if not line:
                    continue
                try:
                    message = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if not isinstance(message, dict):
                    continue
                message_id = message.get("id")
                if isinstance(message_id, str):
                    with responses_lock:
                        responses[message_id] = message
                    new_response.set()

        def _read_stderr() -> None:
            assert proc.stderr is not None
            for line in proc.stderr:
                stderr_buf.append(line)

        reader = threading.Thread(target=_read_stdout, daemon=True)
        err_reader = threading.Thread(target=_read_stderr, daemon=True)
        reader.start()
        err_reader.start()

        try:
            assert proc.stdin is not None
            # Send initialize + notifications/initialized first, then the
            # tools/call requests.
            self._send(proc, {
                "jsonrpc": "2.0",
                "id": init_id,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "enterprise-rigorous-tier", "version": "0.2"},
                },
            })
            self._send(proc, {
                "jsonrpc": "2.0",
                "method": "notifications/initialized",
                "params": {},
            })
            for call_id, (name, arguments) in zip(call_ids, calls):
                self._send(proc, {
                    "jsonrpc": "2.0",
                    "id": call_id,
                    "method": "tools/call",
                    "params": {"name": name, "arguments": arguments},
                })

            deadline = self.timeout_seconds
            elapsed = 0.0
            poll_interval = 0.5
            while elapsed < deadline:
                with responses_lock:
                    if expected_ids.issubset(responses.keys()):
                        break
                if proc.poll() is not None:
                    # process exited; either responses arrived or it crashed.
                    break
                new_response.wait(timeout=poll_interval)
                new_response.clear()
                elapsed += poll_interval
            else:
                raise DwsimAdapterError(
                    f"DWSIM MCP did not produce all responses within {self.timeout_seconds:.0f}s "
                    f"(got {len(responses)}/{len(expected_ids)})."
                )
        finally:
            stop_reader.set()
            try:
                if proc.stdin is not None and not proc.stdin.closed:
                    proc.stdin.close()
            except Exception:
                pass
            try:
                proc.wait(timeout=5.0)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait(timeout=2.0)
            reader.join(timeout=2.0)
            err_reader.join(timeout=2.0)

        with responses_lock:
            results: list[dict[str, Any]] = []
            for call_id, (name, _) in zip(call_ids, calls):
                message = responses.get(call_id)
                if message is None:
                    raise DwsimAdapterError(
                        f"DWSIM MCP did not respond to {name}. stderr tail: "
                        + " | ".join("".join(stderr_buf).strip().splitlines()[-5:])
                    )
                if "error" in message:
                    err = message["error"]
                    raise DwsimAdapterError(
                        f"DWSIM MCP error on {name}: {err.get('message', err)}"
                    )
                results.append(_flatten_mcp_tool_result(message.get("result", {})))
            return results

    @staticmethod
    def _send(proc: subprocess.Popen[str], message: dict[str, Any]) -> None:
        assert proc.stdin is not None
        proc.stdin.write(json.dumps(message) + "\n")
        proc.stdin.flush()


def _flatten_mcp_tool_result(result: dict[str, Any]) -> dict[str, Any]:
    """MCP tools/call returns {content: [{type: "text", text: "..."}]} envelopes.

    Most BOBPROMPTER tools embed a JSON object as the first text block, so we
    unwrap it here for ergonomic downstream consumption.
    """

    content = result.get("content")
    if isinstance(content, list) and content:
        first = content[0]
        if isinstance(first, dict) and first.get("type") == "text":
            text = first.get("text", "")
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return {"text": text}
    return result


def inspect_flowsheet_file(file_path: str | Path) -> dict[str, Any]:
    """Load a .dwxmz through the DWSIM MCP and return its object inventory."""

    path = Path(file_path).expanduser().resolve()
    if not path.exists():
        raise DwsimAdapterError(f"DWSIM flowsheet file not found: {path}")

    adapter = DwsimAdapter()
    _init_res, load_res, objects_res = adapter.call_batch(
        [
            ("dwsim_initialize", {}),
            ("dwsim_load_flowsheet", {"file_path": str(path)}),
            ("dwsim_list_objects", {}),
        ]
    )
    return {
        "file_path": str(path),
        "load": load_res,
        "objects": objects_res,
    }


# ---------------------------------------------------------------------------
# convenience for the orchestrator


def rigorous_setpoint_change(
    unit_id: str,
    variable: str,
    target_value: float,
    flowsheet_spec: dict[str, Any] | None = None,
) -> RigorousResult:
    """Best-effort rigorous solve for the proposed setpoint change.

    We do NOT load a pre-solved .dwxmz and mutate it — DWSIM caches the
    converged stream values inside the file, so set_param + run does not
    re-solve consistently. Instead we ship a parameterised R-101
    FlowsheetSpec, patch the requested setpoint into it, and ask the MCP to
    `dwsim_create_flowsheet_from_spec` from scratch. That call builds, solves,
    saves, and returns the stream/unit results in one shot.
    """

    try:
        dwsim_variable = _map_variable_to_dwsim(variable)
    except DwsimAdapterError as exc:
        return RigorousResult(
            safety_verdict=None,
            warnings=[str(exc)],
            raw={"status": "unsupported_variable"},
        )

    try:
        spec = flowsheet_spec or _r101_methanol_synthesis_spec()
    except DwsimAdapterError as exc:
        return RigorousResult(
            safety_verdict=None,
            warnings=[str(exc)],
            raw={"status": "spec_unavailable"},
        )
    spec = _patch_spec_setpoint(spec, unit_id, dwsim_variable, float(target_value))

    try:
        adapter = DwsimAdapter()
    except DwsimAdapterError as exc:
        return RigorousResult(
            safety_verdict=None,
            warnings=[str(exc)],
            raw={"status": "unavailable"},
        )

    try:
        results = adapter.call_batch([
            ("dwsim_initialize", {}),
            ("dwsim_create_flowsheet_from_spec", {"spec": spec}),
        ])
    except DwsimAdapterError as exc:
        return RigorousResult(
            safety_verdict=None,
            warnings=[str(exc)],
            raw={"status": "error"},
        )

    _init_res, create_res = results
    if not create_res.get("success", True):
        return RigorousResult(
            safety_verdict=None,
            warnings=[f"DWSIM rigorous solve failed: {create_res.get('errors', create_res)}"],
            raw={"status": "solve_failed", "result": create_res},
        )

    data = create_res.get("data") or {}
    streams = data.get("streams") or {}
    max_temp = _extract_max_temperature(streams)
    verdict = _verdict_from_max_temperature(max_temp)

    return RigorousResult(
        safety_verdict=verdict,
        max_temperature=max_temp,
        raw={"streams": streams, "units": data.get("units", {})},
        warnings=list(create_res.get("warnings", [])),
    )


def _patch_spec_setpoint(
    spec: dict[str, Any], unit_id: str, param: str, value: float
) -> dict[str, Any]:
    """Return a copy of `spec` with the named unit's param set to `value`."""

    patched = json.loads(json.dumps(spec))  # cheap deep copy
    found = False
    for obj in patched.get("objects", []):
        if obj.get("id") == unit_id:
            obj.setdefault("params", {})[param] = value
            found = True
            break
    if not found:
        raise DwsimAdapterError(
            f"FlowsheetSpec has no object with id '{unit_id}' to patch."
        )
    return patched


def _r101_methanol_synthesis_spec() -> dict[str, Any]:
    """Inline R-101 spec — kept in sync with scripts/build_r101_flowsheet.py."""

    return {
        "name": "r101_methanol_synthesis_demo",
        "compounds": ["Hydrogen", "Carbon dioxide", "Methanol", "Water"],
        "thermo_package": "Peng-Robinson",
        "objects": [
            {
                "id": "H2_FEED",
                "type": "MaterialStream",
                "params": {
                    "temperature_K": 350,
                    "pressure_Pa": 101325,
                    "massflow_kg_s": 0.5,
                    "composition_mole_frac": {
                        "Hydrogen": 1.0,
                        "Carbon dioxide": 0.0,
                        "Methanol": 0.0,
                        "Water": 0.0,
                    },
                },
            },
            {
                "id": "CO2_FEED",
                "type": "MaterialStream",
                "params": {
                    "temperature_K": 350,
                    "pressure_Pa": 101325,
                    "massflow_kg_s": 0.5,
                    "composition_mole_frac": {
                        "Hydrogen": 0.0,
                        "Carbon dioxide": 1.0,
                        "Methanol": 0.0,
                        "Water": 0.0,
                    },
                },
            },
            {"id": "MIXER", "type": "Mixer", "params": {}},
            {"id": "MIXED", "type": "MaterialStream", "params": {}},
            {"id": "R-101", "type": "Cooler", "params": {"outlet_temperature_K": 350}},
            {"id": "REACTOR_FEED", "type": "MaterialStream", "params": {}},
            {"id": "QR101", "type": "EnergyStream", "params": {}},
            {
                "id": "REACTOR",
                "type": "ConversionReactor",
                "params": {
                    "reaction_set": "MainReactionSet",
                    "reactions": [
                        {
                            "name": "CO2_to_MeOH",
                            "description": "CO2 hydrogenation to methanol",
                            "stoichiometry": {
                                "Carbon dioxide": -1.0,
                                "Hydrogen": -3.0,
                                "Methanol": 1.0,
                                "Water": 1.0,
                            },
                            "base_compound": "Carbon dioxide",
                            "phase": "Vapor",
                            "conversion": 0.18,
                        }
                    ],
                },
            },
            {"id": "OUTLET_VAPOR", "type": "MaterialStream", "params": {}},
            {"id": "OUTLET_LIQUID", "type": "MaterialStream", "params": {}},
        ],
        "connections": [
            {"from": "H2_FEED", "from_port": "out", "to": "MIXER", "to_port": "in1"},
            {"from": "CO2_FEED", "from_port": "out", "to": "MIXER", "to_port": "in2"},
            {"from": "MIXER", "from_port": "out", "to": "MIXED", "to_port": "in"},
            {"from": "MIXED", "from_port": "out", "to": "R-101", "to_port": "in"},
            {"from": "R-101", "from_port": "out", "to": "REACTOR_FEED", "to_port": "in"},
            {"from": "R-101", "from_port": "energy", "to": "QR101", "to_port": "in"},
            {"from": "REACTOR_FEED", "from_port": "out", "to": "REACTOR", "to_port": "in"},
            {"from": "REACTOR", "from_port": "vapor_out", "to": "OUTLET_VAPOR", "to_port": "in"},
            {"from": "REACTOR", "from_port": "liquid_out", "to": "OUTLET_LIQUID", "to_port": "in"},
        ],
        "solve": {"method": "gui_style_request_calculation"},
        "outputs": {
            "streams": ["REACTOR_FEED", "OUTLET_VAPOR", "OUTLET_LIQUID"],
            "units": ["MIXER", "R-101", "QR101", "REACTOR"],
        },
    }


def _map_variable_to_dwsim(variable: str) -> str:
    """Map the agent's variable name to BOBPROMPTER's dwsim_bridge param key.

    BOBPROMPTER's `set_param` (dwsim_bridge.py) accepts:
      * temperature_K, pressure_Pa, massflow_kg_s — for material streams
      * outlet_temperature_K — for coolers
    For R-101 (which is a Cooler in our flowsheet — see scripts/build_r101_flowsheet.py)
    the "reactor temperature" the operator agent talks about is the cooler outlet
    setpoint that fixes the downstream reactor inlet temperature.
    """

    normalized = variable.strip().lower()
    mapping = {
        "temperature": "outlet_temperature_K",
        "outlet_temperature": "outlet_temperature_K",
        "inlet_temperature": "outlet_temperature_K",
        "pressure": "pressure_Pa",
        "massflow": "massflow_kg_s",
    }
    if normalized not in mapping:
        raise DwsimAdapterError(f"No DWSIM parameter mapping configured for variable '{variable}'")
    return mapping[normalized]


def _extract_max_temperature(stream_payload: dict[str, Any]) -> float | None:
    """Walk the stream payload looking for any temperature_K-like field.

    BOBPROMPTER's MCP returns each stream as
    `{"stream": <name>, "properties": {"temperature_K": ..., ...}}`, so we
    cannot just look at the top-level dict. We recurse one level deep into
    any `properties`/`data` sub-dict to find the value.
    """

    best: float | None = None
    candidate_keys = ("temperature_K", "temperature", "Temperature", "T", "TemperatureK")

    def _scan(d: dict[str, Any]) -> None:
        nonlocal best
        for key in candidate_keys:
            if key in d:
                try:
                    t = float(d[key])
                except (TypeError, ValueError):
                    continue
                if best is None or t > best:
                    best = t
        for nested_key in ("properties", "data", "stream", "result"):
            inner = d.get(nested_key)
            if isinstance(inner, dict):
                _scan(inner)

    for stream in stream_payload.values():
        if isinstance(stream, dict):
            _scan(stream)
    return best


def _verdict_from_max_temperature(max_temperature: float | None) -> str | None:
    if max_temperature is None:
        return None
    if max_temperature >= 500.0:
        return "unsafe"
    if max_temperature >= 485.0:
        return "marginal"
    return "safe"


if __name__ == "__main__":  # pragma: no cover - manual debugging entrypoint.
    try:
        result = rigorous_setpoint_change(
            unit_id=sys.argv[1] if len(sys.argv) > 1 else "R-101",
            variable=sys.argv[2] if len(sys.argv) > 2 else "temperature",
            target_value=float(sys.argv[3]) if len(sys.argv) > 3 else 420.0,
        )
        print(json.dumps(result.to_dict(), indent=2))
    except Exception as exc:
        print(json.dumps({"error": str(exc)}, indent=2))
        sys.exit(1)

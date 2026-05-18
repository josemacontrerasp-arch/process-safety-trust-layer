"""Open a plant's .dwxmz in DWSIM, building it on demand if needed.

The dashboard's "Open in DWSIM" toolbar action posts to ``/open_in_dwsim/{plant_id}``
which dispatches to ``open_plant_in_dwsim`` here. Three steps:

1. Resolve the .dwxmz path for the plant (from ``data/flowsheets/``).
2. If the file is missing, ask BOBPROMPTER's DWSIM MCP server to build it
   from the inline FlowsheetSpec in ``backend.flowsheet_specs``. The MCP
   ``dwsim_create_flowsheet_from_spec`` tool does the build + solve + save.
3. Launch ``DWSIM.exe`` with the file path as the argument so it opens
   straight to the flowsheet.

Each step returns an honest status; the frontend renders the message.
"""

from __future__ import annotations

import json
import os
import subprocess
import threading
import time
from pathlib import Path
from typing import Any
from uuid import uuid4

from backend.flowsheet_specs import flowsheet_spec_for_plant
from backend.bob_prompter_adapter import bob_status
from backend.demo_catalog import CATALOG_STORE


REPO_ROOT = Path(__file__).resolve().parents[1]
FLOWSHEETS_DIR = REPO_ROOT / "data" / "flowsheets"

DEFAULT_DWSIM_EXE = Path(r"C:\Users\Josem\AppData\Local\DWSIM\DWSIM.exe")


# Known plant_id -> existing file alias. These predate the on-demand build flow
# so we honor them so DWSIM opens instantly instead of paying for a 30s rebuild.
_FILE_ALIASES: dict[str, str] = {
    "methanol_synthesis": "r101_methanol_synthesis.dwxmz",
}


def _dwsim_exe() -> Path | None:
    override = os.environ.get("DWSIM_EXE")
    candidate = Path(override).expanduser() if override else DEFAULT_DWSIM_EXE
    return candidate if candidate.exists() else None


def dwsim_status() -> dict[str, Any]:
    """Report whether DWSIM is reachable from this process."""

    exe = _dwsim_exe()
    if exe is None:
        return {
            "configured": False,
            "reason": f"DWSIM.exe not found at {DEFAULT_DWSIM_EXE}. Set DWSIM_EXE env var to override.",
        }
    return {"configured": True, "exe": str(exe)}


def _plant_attached_spec(plant_id: str) -> dict[str, Any] | None:
    """Return the ``bobprompter_spec`` attached to a catalog plant, if any.

    The Generate Demo Flowsheet agent loop attaches the BOBPROMPTER spec it
    successfully validated through Bob MCP. We look it up here so a freshly
    generated plant can be built in DWSIM on demand.
    """

    catalog = CATALOG_STORE.snapshot()
    plant = next((p for p in catalog["plants"] if p.get("id") == plant_id), None)
    if not plant:
        return None
    spec = plant.get("bobprompter_spec")
    return spec if isinstance(spec, dict) and spec else None


def _flowsheet_path(plant_id: str) -> Path:
    """Resolve the .dwxmz path for ``plant_id``.

    Lookup order:

    1. The catalog plant's ``file_path`` field, if set (honors hand-curated
       artifacts like the original ``r101_methanol_synthesis.dwxmz``).
    2. A built-in alias in ``_FILE_ALIASES``.
    3. ``data/flowsheets/{plant_id}.dwxmz`` — the on-demand-build destination.
    """

    FLOWSHEETS_DIR.mkdir(parents=True, exist_ok=True)
    catalog = CATALOG_STORE.snapshot()
    plant = next((p for p in catalog["plants"] if p.get("id") == plant_id), None)
    if plant:
        declared = plant.get("file_path")
        if declared:
            p = Path(declared)
            if p.exists():
                return p
    alias = _FILE_ALIASES.get(plant_id)
    if alias:
        p = FLOWSHEETS_DIR / alias
        if p.exists():
            return p
    return FLOWSHEETS_DIR / f"{plant_id}.dwxmz"


def _bob_mcp_build(spec: dict[str, Any], target_path: Path) -> dict[str, Any]:
    """Drive BOBPROMPTER's ``dwsim_create_flowsheet_from_spec`` via stdio.

    The MCP tool builds, solves, and saves the .dwxmz to its own ``generated/``
    directory. We copy / move the result to our ``data/flowsheets/`` so the
    dashboard catalog can reference it by stable path.
    """

    status = bob_status()
    if not status["configured"]:
        return {"ok": False, "reason": status.get("reason", "Bob Prompter MCP not configured")}

    init_id = "init-" + uuid4().hex[:8]
    call_id = "call-" + uuid4().hex[:8]

    proc = subprocess.Popen(
        [status["python"], status["server"]],
        cwd=status["bob_dir"],
        stdin=subprocess.PIPE,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        bufsize=1,
    )

    responses: dict[str, dict[str, Any]] = {}
    stop = threading.Event()

    def _read() -> None:
        assert proc.stdout is not None
        for line in proc.stdout:
            if stop.is_set():
                break
            line = line.strip()
            if not line:
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError:
                continue
            mid = payload.get("id")
            if isinstance(mid, str):
                responses[mid] = payload

    reader = threading.Thread(target=_read, daemon=True)
    reader.start()

    def _send(message: dict[str, Any]) -> None:
        assert proc.stdin is not None
        proc.stdin.write(json.dumps(message) + "\n")
        proc.stdin.flush()

    def _wait(message_id: str, timeout: float) -> dict[str, Any] | None:
        deadline = time.time() + timeout
        while time.time() < deadline:
            if message_id in responses:
                return responses[message_id]
            if proc.poll() is not None:
                return responses.get(message_id)
            time.sleep(0.1)
        return None

    try:
        _send({
            "jsonrpc": "2.0",
            "id": init_id,
            "method": "initialize",
            "params": {
                "protocolVersion": "2024-11-05",
                "capabilities": {},
                "clientInfo": {"name": "enterprise-open-in-dwsim", "version": "0.1"},
            },
        })
        _send({"jsonrpc": "2.0", "method": "notifications/initialized", "params": {}})
        if _wait(init_id, timeout=10) is None:
            return {"ok": False, "reason": "Bob MCP did not respond to initialize"}

        _send({
            "jsonrpc": "2.0",
            "id": call_id,
            "method": "tools/call",
            "params": {"name": "dwsim_create_flowsheet_from_spec", "arguments": {"spec": spec}},
        })
        deadline = float(os.environ.get("DWSIM_MCP_TIMEOUT_SECONDS", "180"))
        msg = _wait(call_id, timeout=deadline)
        if msg is None:
            return {"ok": False, "reason": f"Bob MCP did not respond within {deadline:.0f}s"}
        if "error" in msg:
            return {"ok": False, "reason": f"Bob MCP error: {msg['error']}"}
        result = msg.get("result") or {}
        content = result.get("content") or []
        data = {}
        if isinstance(content, list) and content:
            first = content[0]
            if isinstance(first, dict) and first.get("type") == "text":
                try:
                    data = json.loads(first.get("text", ""))
                except json.JSONDecodeError:
                    data = {"text": first.get("text", "")}
        if not data.get("success", True):
            return {"ok": False, "reason": f"DWSIM build failed: {data.get('errors', data)}"}

        # BOBPROMPTER saves the generated .dwxmz inside its own generated/
        # directory. The MCP response sometimes includes the file_path,
        # sometimes not; we try the response first, then fall back to a
        # filename-matching scan of BOBPROMPTER/generated/.
        nested = data.get("data") or {}
        candidate_paths = [
            nested.get("file_path"),
            nested.get("output_path"),
            nested.get("saved_path"),
            data.get("file_path"),
        ]
        saved_path: Path | None = None
        for candidate in candidate_paths:
            if isinstance(candidate, str) and Path(candidate).exists():
                saved_path = Path(candidate)
                break
        if saved_path is None:
            generated_dir = Path(status["bob_dir"]) / "generated"
            if generated_dir.is_dir():
                spec_name = spec.get("name") or ""
                matches = sorted(
                    [p for p in generated_dir.glob("*.dwxmz") if spec_name and p.stem.startswith(spec_name)],
                    key=lambda p: p.stat().st_mtime,
                    reverse=True,
                )
                if matches:
                    saved_path = matches[0]
        if saved_path is not None:
            try:
                target_path.write_bytes(saved_path.read_bytes())
                return {"ok": True, "built_at": str(target_path), "source": str(saved_path)}
            except OSError as exc:
                return {"ok": False, "reason": f"copy failed: {exc}", "source": str(saved_path)}
        return {"ok": False, "reason": "build returned success but no .dwxmz was found on disk", "data": data}
    finally:
        stop.set()
        try:
            if proc.stdin and not proc.stdin.closed:
                proc.stdin.close()
        except Exception:
            pass
        try:
            proc.wait(timeout=3.0)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.wait(timeout=2.0)


def open_plant_in_dwsim(plant_id: str, *, allow_build: bool = True) -> dict[str, Any]:
    """Open the plant's .dwxmz in DWSIM, building it on demand if missing.

    Returns ``{status, message, exe, file, built}`` where:

    * ``status="opened"``        — DWSIM was launched successfully.
    * ``status="not_configured"`` — DWSIM.exe not found.
    * ``status="no_spec"``        — plant has no FlowsheetSpec and no
      pre-built .dwxmz.
    * ``status="build_failed"``   — BOBPROMPTER refused or errored.
    * ``status="error"``          — any other failure.
    """

    dwsim = dwsim_status()
    if not dwsim["configured"]:
        return {"status": "not_configured", "message": dwsim["reason"], "exe": None, "file": None, "built": False}

    target = _flowsheet_path(plant_id)
    built = False
    if not target.exists():
        if not allow_build:
            return {"status": "no_file", "message": f"No .dwxmz on disk for {plant_id}. Pass allow_build=true.", "exe": dwsim["exe"], "file": str(target), "built": False}
        # Resolution order for the build spec:
        #   1. ``bobprompter_spec`` attached to the catalog plant — this is
        #      the spec the LLM drafted + Bob MCP validated during Generate
        #      Demo Flowsheet. Lets generated plants open in DWSIM without
        #      a second LLM round-trip.
        #   2. ``flowsheet_spec_for_plant`` — hand-curated specs for the
        #      three built-in plants.
        spec = _plant_attached_spec(plant_id) or flowsheet_spec_for_plant(plant_id)
        if spec is None:
            return {
                "status": "no_spec",
                "message": (
                    f"No FlowsheetSpec registered for {plant_id}. The plant has no attached "
                    "BOBPROMPTER spec from Generate Demo Flowsheet and isn't one of the three "
                    "built-in plants. Re-generate it through the Generate Demo Flowsheet path."
                ),
                "exe": dwsim["exe"], "file": str(target), "built": False,
            }
        build = _bob_mcp_build(spec, target)
        if not build.get("ok"):
            return {
                "status": "build_failed",
                "message": f"Bob Prompter MCP could not build {plant_id}.dwxmz: {build.get('reason')}",
                "exe": dwsim["exe"], "file": str(target), "built": False,
                "build_detail": build,
            }
        built = True

    # Launch DWSIM with the file. Popen + no wait so the call returns
    # immediately. DWSIM opens its own window.
    try:
        subprocess.Popen([dwsim["exe"], str(target)], cwd=str(target.parent))
    except OSError as exc:
        return {"status": "error", "message": f"failed to spawn DWSIM.exe: {exc}", "exe": dwsim["exe"], "file": str(target), "built": built}

    return {
        "status": "opened",
        "message": f"DWSIM launched with {target.name}{' (built on demand)' if built else ''}.",
        "exe": dwsim["exe"],
        "file": str(target),
        "built": built,
    }


__all__ = ["open_plant_in_dwsim", "dwsim_status"]

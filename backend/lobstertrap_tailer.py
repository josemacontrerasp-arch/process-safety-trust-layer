"""Tail the Lobster Trap Go binary's audit feed into the dashboard.

The proxy exposes ``GET /_lobstertrap/api/events`` (JSON array of decisions:
ingress + egress + their DPI metadata). We poll the endpoint every ~1.5s,
emit any new event ids onto the broadcast channel as
``lobstertrap_event`` payloads, and forget the rest. That's what the
"Lobster Trap (wire)" Logs tab on the dashboard renders.

If the proxy isn't running (LOBSTERTRAP_URL unset or the binary is down)
the tailer is a no-op — it just retries quietly. No exceptions surface to
the WebSocket handler.

This is "wire view" — the matching ``policy_decision`` events from the
Python mirror (``backend/policy.py``) keep flowing on the existing Policy
Decisions tab. Side-by-side, judges see both layers.
"""

from __future__ import annotations

import asyncio
import json
import os
from typing import Any
from urllib.parse import urlsplit
from urllib.request import Request, urlopen

from backend.event_broadcast import BROADCAST


_POLL_INTERVAL_S = 1.5
_MAX_BACKFILL = 30


_state: dict[str, Any] = {
    "task": None,
    "running": False,
    "last_poll_ok": False,
    "last_error": None,
    "seen_ids": set(),
    "total_published": 0,
    "url": None,
}


def _events_url() -> str | None:
    raw = os.environ.get("LOBSTERTRAP_URL")
    if not raw:
        return None
    # Tolerate either http://host:port or http://host:port/v1 — strip any
    # path and tack on /_lobstertrap/api/events.
    parts = urlsplit(raw)
    if not parts.scheme or not parts.netloc:
        return None
    return f"{parts.scheme}://{parts.netloc}/_lobstertrap/api/events"


def _fetch(url: str) -> list[dict[str, Any]] | None:
    try:
        req = Request(url, headers={"Accept": "application/json"})
        with urlopen(req, timeout=2.0) as resp:
            if resp.status != 200:
                return None
            data = json.load(resp)
            if isinstance(data, list):
                return data
            return None
    except Exception:
        return None


async def _poll_loop() -> None:
    seen: set[str] = _state["seen_ids"]
    first_pass = True
    while _state["running"]:
        url = _events_url()
        if url is None:
            _state["last_poll_ok"] = False
            _state["last_error"] = "LOBSTERTRAP_URL not set"
            await asyncio.sleep(_POLL_INTERVAL_S * 2)
            continue
        _state["url"] = url
        items = await asyncio.to_thread(_fetch, url)
        if items is None:
            _state["last_poll_ok"] = False
            _state["last_error"] = "fetch failed (proxy not reachable?)"
            await asyncio.sleep(_POLL_INTERVAL_S)
            continue
        _state["last_poll_ok"] = True
        _state["last_error"] = None

        # On first poll we may see a backlog of historical events. Only
        # broadcast the most recent _MAX_BACKFILL to avoid flooding the
        # dashboard at connect time. Subsequent polls publish every truly
        # new event.
        candidate = items[-_MAX_BACKFILL:] if first_pass else items
        first_pass = False
        for item in candidate:
            eid = str(item.get("id") or item.get("request_id") or item.get("timestamp") or "")
            if not eid or eid in seen:
                continue
            seen.add(eid)
            BROADCAST.publish({"type": "lobstertrap_event", "entry": item})
            _state["total_published"] += 1

        # Cap the dedup set so it doesn't grow forever.
        if len(seen) > 4000:
            # keep most-recent half
            keep = list(seen)[-2000:]
            seen.clear()
            seen.update(keep)

        await asyncio.sleep(_POLL_INTERVAL_S)


async def start_lobstertrap_tailer() -> None:
    """Idempotent. Starts the poll loop once per uvicorn run."""

    if _state["running"]:
        return
    _state["running"] = True
    _state["seen_ids"] = set()
    _state["task"] = asyncio.create_task(_poll_loop())


def lobstertrap_tailer_status() -> dict[str, Any]:
    """Honest report of where the tailer stands. Used by /integrations_status."""

    return {
        "running": bool(_state["running"]),
        "last_poll_ok": bool(_state["last_poll_ok"]),
        "last_error": _state["last_error"],
        "url": _state["url"],
        "total_published": _state["total_published"],
        "seen_ids": len(_state["seen_ids"]) if isinstance(_state["seen_ids"], set) else 0,
    }


def fetch_recent_events(limit: int = 50) -> dict[str, Any]:
    """One-shot fetch of recent Lobster Trap audit events for HTTP backfill.

    Used by ``GET /lobstertrap/recent`` when a dashboard tab opens — the
    tailer's broadcast only reaches *currently subscribed* WebSockets, so a
    dashboard that opens after Lobster Trap has already inspected traffic
    needs this to render its history. Returns ``{ok, events, reason?, url?}``.
    """

    url = _events_url()
    if url is None:
        return {"ok": False, "events": [], "reason": "LOBSTERTRAP_URL not set", "url": None}
    items = _fetch(url)
    if items is None:
        return {"ok": False, "events": [], "reason": "fetch failed (proxy not reachable?)", "url": url}
    return {"ok": True, "events": items[-max(1, int(limit)):], "url": url}


__all__ = ["start_lobstertrap_tailer", "lobstertrap_tailer_status"]

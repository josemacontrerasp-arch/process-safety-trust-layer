"""Fan-out channel that lets backend tasks push events to every open WebSocket.

Three independent producers need this fan-out:

* ``backend.sensor_bridge.BRIDGE.ingest`` — emits ``plant_state_update`` (so the
  Trends chart auto-updates as readings land) and ``sensor_anomaly`` (so the
  AI banner fires when a reading crosses a warning / danger band).
* ``backend.scenarios`` — emits ``scenario_step`` events as a canned demo
  sequence runs.
* The Lobster Trap audit tailer — emits ``lobstertrap_event`` so the dashboard
  shows the Go proxy's ingress + egress decisions side-by-side with the
  Python policy mirror's decisions.

Each WebSocket connection subscribes for the duration of its session. Events
are put into per-connection asyncio queues, drained by a writer task. We
favour bounded queues + drop-on-full over backpressure: missing one tick of
sensor data is better than wedging the WebSocket.
"""

from __future__ import annotations

import asyncio
from typing import Any


class BroadcastChannel:
    """Process-singleton broadcast hub."""

    def __init__(self) -> None:
        self._queues: set[asyncio.Queue[dict[str, Any]]] = set()
        # The asyncio loop that owns the queues. Captured on first subscribe
        # so producers that live in non-async code paths (e.g. the sensor
        # bridge's synchronous ``ingest`` method, called from FastAPI threads)
        # can hand off to the right loop with run_coroutine_threadsafe.
        self._loop: asyncio.AbstractEventLoop | None = None

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        if self._loop is None:
            try:
                self._loop = asyncio.get_running_loop()
            except RuntimeError:
                self._loop = None
        self._queues.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._queues.discard(queue)

    def publish(self, event: dict[str, Any]) -> None:
        """Best-effort fan-out. Safe to call from any context.

        If we're on the owning loop, put_nowait directly. If we're on a
        different thread (the sensor bridge writes from background tasks)
        use the loop's thread-safe ``call_soon_threadsafe`` to schedule the
        put. Full queues drop the event.
        """

        if not self._queues:
            return
        loop = self._loop
        if loop is None:
            return
        targets = list(self._queues)

        def _dispatch() -> None:
            for q in targets:
                try:
                    q.put_nowait(event)
                except asyncio.QueueFull:
                    pass

        try:
            running = asyncio.get_running_loop()
        except RuntimeError:
            running = None
        if running is loop:
            _dispatch()
        else:
            try:
                loop.call_soon_threadsafe(_dispatch)
            except RuntimeError:
                # Loop closed.
                pass

    @property
    def subscriber_count(self) -> int:
        return len(self._queues)


BROADCAST = BroadcastChannel()


__all__ = ["BROADCAST", "BroadcastChannel"]

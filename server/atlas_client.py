"""One AtlasCloud submit/poll protocol for image, 3D, audio, and voice.

Every generation endpoint returns an envelope whose ``data`` carries a
``status`` and a prediction id; callers poll ``/model/prediction/{id}`` until a
terminal state. The loop, envelope unwrapping, deadline, and terminal-state
handling live here once; each caller supplies its fetch, terminal states, and
error raiser.
"""

from __future__ import annotations

import time


class AtlasPollError(RuntimeError):
    pass


def unwrap(envelope) -> dict:
    data = envelope.get("data") if isinstance(envelope, dict) else None
    return data if isinstance(data, dict) else (envelope if isinstance(envelope, dict) else {})


def poll(fetch, data: dict, request_id: str, *, label: str,
         success: set[str], failure: set[str], interval: float,
         timeout: float, floor: float = 0.0, fail=None) -> dict:
    """Poll until a terminal state; ``fail(msg)`` must raise."""
    if fail is None:
        def fail(msg):
            raise AtlasPollError(msg)
    deadline = time.monotonic() + max(floor, float(timeout))
    while True:
        state = str(data.get("status") or "").lower()
        if state in success:
            return data
        if state in failure:
            fail(f"{label} failed: {data.get('error') or 'unknown'}")
        if time.monotonic() >= deadline:
            fail(f"{label} timed out after {timeout:.0f}s")
        if not request_id:
            fail(f"{label} provider did not return a request id")
        time.sleep(interval)
        data = unwrap(fetch(request_id))
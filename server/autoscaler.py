"""Shared autoscaler infrastructure for local and remote reconcile paths.

Both the local ``QueueController`` (SQLite queue, in-process thread) and the
remote ``FleetScaler`` (Redis queue, Docker workers on NAS/WSL hosts) track
pending workers, observe cooldowns, and reconcile queue depth against active
capacity.  This module owns the shared pieces so both paths use the same
accounting and one controller contract.
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


@dataclass
class ReconcileResult:
    """Common result of one reconcile tick.

    Fields shared by both the local and remote reconcile paths.  Controller
    specific data (SLO status, fairness ratio, provider names, ...) lives in
    ``extra``.
    """

    queued: int = 0
    active: int = 0
    pending: int = 0
    desired: int = 0
    spawned: int = 0
    stopped: int = 0
    recovered: int = 0
    error: str = ""
    extra: dict = field(default_factory=dict)


class PendingTracker:
    """Tracks workers spawned but not yet active, with TTL-based expiry.

    Used by both reconcile paths so a worker spawned by the local controller
    and a worker spawned by the remote fleet controller are accounted for in
    the same way.
    """

    def __init__(self, ttl_seconds: float):
        self.ttl_seconds = max(0.0, float(ttl_seconds))
        # worker_id -> (metadata, spawned_at_monotonic)
        self._pending: dict[str, tuple[object, float]] = {}

    def add(self, worker_id: str, metadata=None,
            spawned_at: float | None = None) -> None:
        self._pending[worker_id] = (
            metadata,
            spawned_at if spawned_at is not None else time.monotonic(),
        )

    def remove(self, worker_id: str) -> None:
        self._pending.pop(worker_id, None)

    def clear(self) -> None:
        self._pending.clear()

    def count(self) -> int:
        return len(self._pending)

    def ids(self) -> list[str]:
        return list(self._pending)

    def metadata(self, worker_id: str):
        entry = self._pending.get(worker_id)
        return entry[0] if entry else None

    def entry(self, worker_id: str):
        """Return ``(metadata, spawned_at)`` or ``None``."""
        return self._pending.get(worker_id)

    def cleanup(
        self,
        now: float | None = None,
        active_ids: set[str] | None = None,
        is_stopped=None,
    ) -> list[str]:
        """Remove expired or no-longer-pending workers. Returns removed ids."""
        now = now if now is not None else time.monotonic()
        removed: list[str] = []
        for worker_id in list(self._pending):
            _metadata, spawned = self._pending[worker_id]
            expired = now - spawned >= self.ttl_seconds
            gone = active_ids is not None and worker_id not in active_ids
            stopped = is_stopped is not None and is_stopped(worker_id)
            if expired or gone or stopped:
                self._pending.pop(worker_id, None)
                removed.append(worker_id)
        return removed


class CooldownTracker:
    """Tracks a cooldown window after a spawn/scale event."""

    def __init__(self, cooldown_seconds: float = 0.0):
        self.cooldown_seconds = max(0.0, float(cooldown_seconds))
        self._until = 0.0

    def remaining(self, now: float | None = None) -> float:
        now = now if now is not None else time.monotonic()
        return max(0.0, self._until - now)

    def elapsed(self) -> bool:
        return self.remaining() <= 0.0

    def set(self, now: float | None = None) -> None:
        now = now if now is not None else time.monotonic()
        self._until = now + self.cooldown_seconds

    def reset(self) -> None:
        self._until = 0.0


@runtime_checkable
class AutoscalerProtocol(Protocol):
    """One controller contract for both local and remote reconcile paths."""

    def reconcile_once(self) -> ReconcileResult:
        """Run one reconcile tick and return the common result shape."""

    def status(self) -> dict:
        """Return controller status (may include controller-specific fields)."""

    def start(self) -> dict:
        """Start the controller and return initial status."""

    def stop(self, timeout: float = 10.0) -> dict:
        """Stop the controller and return final status."""

    def is_running(self) -> bool:
        """Return True if the controller is actively reconciling."""

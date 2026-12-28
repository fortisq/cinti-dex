"""Shared constants and helpers for the local cinematic queue.

The queue facade (:mod:`cinematic_queue`) is assembled from a storage mixin and
an execution mixin; both import their shared vocabulary from here.
"""

from __future__ import annotations

import os
from datetime import datetime, timezone
from typing import Any

SCHEMA = "cinti-dex.cinematic-queue/1"
ACTIVE_STATUSES = ("queued", "running")
TERMINAL_STATUSES = ("completed", "failed", "cancelled")
SOCIAL_TYPES = ("pr_short", "pr-short")

DEFAULT_TTS_USD = 0.0
DEFAULT_MUSIC_USD = 0.0


class CinematicQueueError(RuntimeError):
    pass


def _utcnow() -> str:
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _iso(value: Any) -> str:
    """Normalize a schedule value to UTC ISO text.

    Naive datetimes are treated as UTC. Strings with an offset are converted.
    """
    if value is None or value == "":
        return _utcnow()
    if isinstance(value, datetime):
        moment = value
    else:
        text = str(value).strip()
        if text.endswith("Z"):
            text = text[:-1] + "+00:00"
        try:
            moment = datetime.fromisoformat(text)
        except ValueError as exc:
            raise CinematicQueueError(f"invalid scheduled_at: {value}") from exc
    if moment.tzinfo is None:
        moment = moment.replace(tzinfo=timezone.utc)
    return moment.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%fZ")


def _row(row) -> dict | None:
    return dict(row) if row is not None else None


def _project_store():
    from game_api import get_store

    return get_store()


def _env_float(name: str, default: float = 0.0) -> float:
    value = os.environ.get(name)
    if value is None or str(value).strip() == "":
        return default
    try:
        return float(value)
    except (TypeError, ValueError):
        return default

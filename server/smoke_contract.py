"""Shared smoke-report predicate.

Adapters, clean-build verifiers, release verification, and the release gate
all judge the same smoke JSON. ``core_ok`` is the one definition of "the
player rendered textured geometry"; engine-specific animation clauses stay in
the modules that own that evidence.
"""

from __future__ import annotations


def core_ok(report: dict | None) -> bool:
    """True when the report has textured surfaces and none are untextured."""
    report = report or {}
    return (int(report.get("textured_surfaces") or 0) > 0
            and int(report.get("missing_texture_surfaces") or 0) == 0)
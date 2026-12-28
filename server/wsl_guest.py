"""One parser for the WSL/Docker clean-machine guest marker protocol.

Every guest script emits GUEST_BEGIN/END, LOG_BEGIN/END, LDD_BEGIN/END,
SMOKE_BEGIN/END (Godot/Bevy), and RUN_EXIT/LDD_EXIT lines. This module parses
that protocol once; ``engine`` selects the initialized/layout/animator reading.
"""

from __future__ import annotations

import json


def parse_guest(output: str, engine: str = "unity") -> dict:
    info: dict = {}
    log = ""
    ldd = ""
    smoke = None
    if "GUEST_BEGIN" in output and "GUEST_END" in output:
        block = output.split("GUEST_BEGIN", 1)[1].split("GUEST_END", 1)[0]
        for line in block.splitlines():
            if ":" in line:
                key, value = line.split(":", 1)
                info[key.strip().lower()] = value.strip()
    if "LOG_BEGIN" in output and "LOG_END" in output:
        log = output.split("LOG_BEGIN", 1)[1].split("LOG_END", 1)[0]
    if "LDD_BEGIN" in output and "LDD_END" in output:
        ldd = output.split("LDD_BEGIN", 1)[1].split("LDD_END", 1)[0].strip()
    if "SMOKE_BEGIN" in output and "SMOKE_END" in output:
        raw = output.split("SMOKE_BEGIN", 1)[1].split("SMOKE_END", 1)[0].strip()
        try:
            smoke = json.loads(raw) if raw else None
        except json.JSONDecodeError:
            smoke = None
    run_exit = ldd_exit = None
    for line in output.splitlines():
        if line.startswith("RUN_EXIT:"):
            try:
                run_exit = int(line.split(":", 1)[1])
            except ValueError:
                run_exit = None
        if line.startswith("LDD_EXIT:"):
            try:
                ldd_exit = int(line.split(":", 1)[1])
            except ValueError:
                ldd_exit = None
    if engine == "unity":
        initialized = ("Initialize engine version" in log or "GfxDevice" in log)
        layout = "AUTHORED_LAYOUT" in log
        animator = "ANIMATOR_RUNTIME" in log
    elif engine == "godot":
        initialized = ("Godot Engine" in log or bool(smoke))
        layout = (smoke or {}).get("layout")
        animator = None
    else:
        initialized = bool(smoke)
        layout = (smoke or {}).get("layout")
        animator = None
    return {
        "guest": info,
        "log": log,
        "ldd": ldd,
        "smoke": smoke,
        "run_exit": run_exit,
        "ldd_exit": ldd_exit,
        "artifact_ok": "ARTIFACT_OK" in output,
        "elf": "ELF" in output,
        "initialized": initialized,
        "layout": layout,
        "animator": animator,
        "automount": info.get("automount"),
    }
"""One catalogue for engine ids, versions, labels, targets, and defaults.

The wizard, Guided Create, Plan Room, assembly, and the prompt builder all
choose from the same engines. This module is the only place those values are
defined; consumers import or derive from it.
"""

from __future__ import annotations

ENGINES = ("unity", "godot", "unreal", "bevy")

VERSIONS = {
    "unity": "6000.0.32f1",
    "godot": "4.7.2",
    "unreal": "5.8",
    "bevy": "0.20.0",
}

LABELS = {
    "unity": "Unity 6",
    "godot": "Godot 4.7.2",
    "unreal": "Unreal 5.8",
    "bevy": "Bevy 0.20",
}

TARGETS = {
    "unity": {"windows", "linux", "webgl", "macos"},
    "unreal": {"windows"},
    "godot": {"windows", "linux", "web"},
    "bevy": {"windows", "linux"},
}

DEFAULTS = {
    "unity": {
        "render_pipeline": "URP", "language": "C#", "server_stack": "none",
        "adapter_version": "0.1.0",
        "toolchain": {"unity": None, "dotnet": "8.0.404", "blender": "4.3.2",
                      "python": "3.12.7"},
    },
    "godot": {
        "render_pipeline": "GL Compatibility", "language": "GDScript",
        "server_stack": "none", "adapter_version": "0.1.0",
        "toolchain": {"godot": None, "blender": "4.5.15", "python": "3.12.7"},
    },
    "unreal": {
        "render_pipeline": "Deferred", "language": "C++", "server_stack": "none",
        "adapter_version": "0.1.0",
        "toolchain": {"unreal": None, "dotnet": "8.0.404", "python": "3.12.7"},
    },
    "bevy": {
        "render_pipeline": "PBR", "language": "Rust", "server_stack": "none",
        "adapter_version": "0.1.0",
        "toolchain": {"rust": "1.100.0", "bevy": None, "python": "3.12.7"},
    },
}

RENDER_PIPELINES = {engine: DEFAULTS[engine]["render_pipeline"] for engine in ENGINES}
LANGUAGES = {engine: DEFAULTS[engine]["language"] for engine in ENGINES}
"""Vendor shelf modules chosen in Guided Create into a generated Bevy project.

The guided blueprint carries the user's shelf choice as ``x-shelf``. For each
chosen module this copies the registry source into ``Bevy/vendor/`` and decides
how the project may use it, from the module's own ``Cargo.toml`` (never from a
guess):

- **dependency**: a library crate whose Bevy requirement matches the project's
  Bevy minor version. It is added to ``Cargo.toml`` as a ``path`` dependency,
  so ``cargo build`` compiles and links it. Its plugin is not added to
  ``main.rs``; that is the project's code to write.
- **reference**: templates, binaries, tooling, tutorials, and crates built for
  another Bevy version. Copied under ``vendor/reference/`` for porting; not
  compiled.

Reference-only licences (no licence, all rights reserved, NC) are never copied.
Every vendored module keeps its upstream licence files, and ``vendor/
manifest.json`` + ``VENDOR.md`` record licence, source, integration and
attribution.
"""

from __future__ import annotations

import json
import re
import shutil
import tomllib
from pathlib import Path

import config
import shelf
from dex_util import utcnow as _utcnow

SCHEMA = "cinti-dex.bevy-vendor/1"
SKIP_DIRS = {".git", "target", ".github", "node_modules", ".idea", ".vscode"}
MAX_MODULE_BYTES = 200 * 1024 * 1024
_SKIP_MEMBER = re.compile(r"derive|macros?$|test|bench|example|xtask|mobile|lint|cli",
                          re.IGNORECASE)
_BEVY_KEYS = ("bevy", "bevy_app", "bevy_ecs", "bevy_internal")


class VendorError(ValueError):
    """Raised when a shelf module cannot be vendored safely."""


# How a linked crate's plugin is added to the app. Each entry was read from the
# crate's own source and README; ``evidence`` patterns are checked against the
# vendored copy before any line is emitted, so an upstream rename leaves the
# crate linked but unwired instead of breaking the build.
PLUGIN_WIRING: dict[str, dict] = {
    "bevy_hanabi": {
        "code": ["app.add_plugins(bevy_hanabi::HanabiPlugin);"],
        "evidence": [("src/lib.rs", r"pub use plugin::\{[^}]*\bHanabiPlugin\b"),
                     ("src/plugin.rs", r"pub struct HanabiPlugin;")],
        "what": "GPU particle effects",
    },
    # Seedling's CPAL start_stream returns an error with no output device, and
    # Bevy's default handler panics on it (seen on the DEX build host). Only
    # add it when the default host has an output device; cpal is reached
    # through Seedling's own firewheel re-export.
    "bevy_seedling": {
        "code": [
            "{",
            "    use bevy_seedling::firewheel::cpal::cpal::traits::HostTrait;",
            "    let host = bevy_seedling::firewheel::cpal::cpal::default_host();",
            "    if host.default_output_device().is_some() {",
            "        app.add_plugins(bevy_seedling::SeedlingPlugins);",
            "    } else {",
            '        warn!("No audio output device: bevy_seedling not started.");',
            "    }",
            "}",
        ],
        "evidence": [("src/lib.rs", r"(?m)^plugin_group! \{"),
                     ("src/lib.rs", r"pub struct SeedlingPlugins\b"),
                     ("src/lib.rs", r"(?m)^pub use firewheel;"),
                     ("Cargo.toml", r'(?m)^default = \[[^\]]*"cpal"')],
        "what": "audio graph (Firewheel); skipped when no output device",
    },
    "bevy_skein": {
        "code": ["app.add_plugins(bevy_skein::SkeinPlugin::default());"],
        "evidence": [("src/lib.rs", r"impl Default for SkeinPlugin")],
        "what": "Blender component round-trip (BRP in debug builds only)",
    },
    "bevy-inspector-egui": {
        "debug_only": True,
        "code": [
            "if !app.is_plugin_added::<bevy_inspector_egui::bevy_egui::EguiPlugin>() {",
            "    app.add_plugins(bevy_inspector_egui::bevy_egui::EguiPlugin::default());",
            "}",
            "app.add_plugins(bevy_inspector_egui::quick::WorldInspectorPlugin::new());",
        ],
        "evidence": [("src/lib.rs", r"pub mod quick;"),
                     ("src/lib.rs", r"pub use bevy_egui;"),
                     ("src/quick.rs", r"impl WorldInspectorPlugin \{\s*pub fn new\(\)")],
        "what": "world inspector window (debug builds only)",
    },
    "bevy_asset_loader": {
        "usage": "no plugin: declare a LoadingState with asset collections in game code",
    },
    "noiz": {
        "usage": "no plugin: call its noise functions from game systems",
    },
}


def plugin_wiring(crate: str, crate_dir: Path) -> dict:
    """Wiring status for one linked crate, checked against its vendored source."""
    spec = PLUGIN_WIRING.get(crate)
    if not spec:
        return {"status": "linked", "detail": "no known plugin; use the crate in game code"}
    if "code" not in spec:
        return {"status": "linked", "detail": spec["usage"]}
    for relative, pattern in spec["evidence"]:
        try:
            text = (Path(crate_dir) / relative).read_text(encoding="utf-8")
        except OSError:
            text = ""
        if not re.search(pattern, text):
            return {"status": "linked",
                    "detail": f"plugin API not found in {relative}; wire it by hand"}
    return {"status": "wired-debug" if spec.get("debug_only") else "wired",
            "detail": spec["what"], "code": list(spec["code"]),
            "debug_only": bool(spec.get("debug_only"))}


def shelf_module_source(report: dict | None) -> str:
    """Rust source for ``src/shelf.rs``: one plugin that adds every wired crate.

    Always generated (empty when nothing is wired) so ``main.rs`` stays fixed.
    """
    indent = " " * 8
    body: list[str] = []
    for entry in (report or {}).get("modules") or []:
        wiring = entry.get("wiring") or {}
        if not wiring.get("code"):
            continue
        body.append(f"{indent}// {entry.get('name')}: {wiring.get('detail')}")
        if wiring.get("debug_only"):
            body.append(f"{indent}#[cfg(debug_assertions)]")
            body.append(f"{indent}{{")
            body += [f"{indent}    {line}" for line in wiring["code"]]
            body.append(f"{indent}}}")
        else:
            body += [f"{indent}{line}" for line in wiring["code"]]
    if not body:
        body = [f"{indent}let _ = app;"]
    lines = [
        "//! Shelf plugins wired by Cinti DEX from vendor/manifest.json.",
        "//! Regenerated on every generate; put game code elsewhere.",
        "use bevy::prelude::*;",
        "",
        "pub struct ShelfPlugin;",
        "",
        "impl Plugin for ShelfPlugin {",
        "    fn build(&self, app: &mut App) {",
        *body,
        "    }",
        "}",
    ]
    return chr(10).join(lines) + chr(10)


def _collapse_inline_tables(text: str) -> str:
    """Rewrite TOML 1.1 multi-line inline tables (accepted by Cargo) as TOML
    1.0 single-line tables so ``tomllib`` can read them."""
    out: list[str] = []
    depth = 0
    in_string = False
    quote = ""
    index = 0
    newline, tab, cr, backslash = chr(10), chr(9), chr(13), chr(92)
    while index < len(text):
        char = text[index]
        if in_string:
            out.append(char)
            if char == backslash and quote == '"':
                out.append(text[index + 1:index + 2])
                index += 2
                continue
            if char == quote:
                in_string = False
        elif char in ('"', "'"):
            in_string, quote = True, char
            out.append(char)
        elif char == "#" and depth:
            while index < len(text) and text[index] != newline:
                index += 1
            continue
        elif char == "{":
            depth += 1
            out.append(char)
        elif char == "}":
            depth = max(0, depth - 1)
            while out and out[-1] in (" ", tab, cr, newline):
                out.pop()
            if out and out[-1] == ",":
                out.pop()
            out.append(" }")
        elif char in (cr, newline) and depth:
            out.append(" ")
        else:
            out.append(char)
        index += 1
    return "".join(out)


def _read_toml(path: Path) -> dict:
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return {}
    for candidate in (text, _collapse_inline_tables(text)):
        try:
            return tomllib.loads(candidate)
        except tomllib.TOMLDecodeError:
            continue
    return {}


def _minor(requirement: str) -> str | None:
    match = re.search(r"(\d+)\.(\d+)", str(requirement or ""))
    return f"{match.group(1)}.{match.group(2)}" if match else None


def _dep_version(spec, workspace_deps: dict) -> str | None:
    if isinstance(spec, str):
        return spec
    if isinstance(spec, dict):
        if spec.get("workspace") is True:
            return _dep_version(workspace_deps.get(spec.get("__name__", "")), {})
        return spec.get("version")
    return None


def _bevy_requirement(manifest: dict, workspace_deps: dict) -> str | None:
    deps = manifest.get("dependencies") or {}
    own = _package_name(manifest)
    keys = list(_BEVY_KEYS) + sorted(key for key in deps
                                     if key.startswith("bevy_") and key != own)
    for key in keys:
        if key in deps:
            spec = deps[key]
            if isinstance(spec, dict) and spec.get("workspace") is True:
                version = _dep_version(workspace_deps.get(key), {})
            else:
                version = _dep_version(spec, workspace_deps)
            if version:
                return str(version)
    return None


def _is_library(directory: Path, manifest: dict) -> bool:
    if "package" not in manifest:
        return False
    lib = manifest.get("lib") or {}
    if lib.get("proc-macro"):
        return False
    return bool(lib) or (directory / "src" / "lib.rs").is_file()


def _package_name(manifest: dict) -> str:
    return str((manifest.get("package") or {}).get("name") or "")


def inspect_module(root: Path) -> dict:
    """Find the library crate a module offers and its Bevy requirement."""
    root = Path(root)
    top = _read_toml(root / "Cargo.toml")
    workspace = top.get("workspace") or {}
    workspace_deps = workspace.get("dependencies") or {}
    candidates: list[tuple[Path, dict]] = []
    if _is_library(root, top):
        candidates.append((root, top))
    for pattern in workspace.get("members") or []:
        pattern = str(pattern).strip().strip("/")
        if pattern in ("", ".") or ".." in pattern:
            continue
        for member in sorted(root.glob(pattern)):
            if member.resolve() == root.resolve() or not member.is_dir():
                continue
            manifest = _read_toml(member / "Cargo.toml")
            if _is_library(member, manifest) and not _SKIP_MEMBER.search(member.name):
                candidates.append((member, manifest))
    info = {
        "has_cargo": bool(top),
        "binary": bool(top.get("package")) and not _is_library(root, top),
        "crate": None,
        "crate_path": None,
        "crate_version": None,
        "bevy_requirement": _bevy_requirement(top, workspace_deps) if top else None,
    }
    if candidates:
        directory, manifest = candidates[0]
        package = manifest.get("package") or {}
        version = package.get("version")
        if isinstance(version, dict) and version.get("workspace"):
            version = (workspace.get("package") or {}).get("version")
        info.update({
            "crate": _package_name(manifest),
            "crate_path": directory.relative_to(root).as_posix() or ".",
            "crate_version": version,
            "bevy_requirement": _bevy_requirement(manifest, workspace_deps)
            or info["bevy_requirement"],
        })
    return info


def _safe_root(value: str) -> Path:
    root = Path(value).resolve()
    allowed = Path(config.OPENSOURCE_ROOT).resolve()
    if root != allowed and allowed not in root.parents:
        raise VendorError(f"module root is outside the shelf: {value}")
    if not (root / "CAPABILITY.txt").is_file():
        raise VendorError(f"module root has no CAPABILITY.txt: {value}")
    return root


def _tree_bytes(root: Path) -> tuple[int, int]:
    total = files = 0
    for path in root.rglob("*"):
        if any(part in SKIP_DIRS for part in path.relative_to(root).parts):
            continue
        if path.is_file():
            total += path.stat().st_size
            files += 1
    return total, files


def _copy(source: Path, destination: Path) -> tuple[int, int]:
    if destination.exists():
        shutil.rmtree(destination)
    shutil.copytree(source, destination,
                    ignore=shutil.ignore_patterns(*SKIP_DIRS))
    return _tree_bytes(destination)


def _module_record(item: dict, registry_items: dict) -> dict:
    """Re-read the module from the live registry; the blueprint only names it."""
    module_id = str(item.get("id") or "")
    live = registry_items.get(module_id)
    if not live:
        raise VendorError(f"shelf module is not in the registry: {module_id}")
    return {**live, **shelf.classify(live)}


def plan_vendor(choice: dict | None, bevy_version: str,
                registry=None) -> list[dict]:
    """Decide integration for each chosen module, without copying."""
    if not isinstance(choice, dict) or str(choice.get("engine") or "").lower() != "bevy":
        return []
    import kits
    registry = registry or kits.KitRegistry()
    registry_items = {item.get("id"): item for item in
                      registry.list(kind="module").get("items", [])}
    target_minor = _minor(bevy_version)
    planned: list[dict] = []
    for item in choice.get("modules") or []:
        item = item if isinstance(item, dict) else {"id": item}
        try:
            record = _module_record(item, registry_items)
        except VendorError as exc:  # one that is gone must not cost the others
            planned.append({"id": item.get("id"), "name": item.get("name") or item.get("id"),
                            "integration": "refused", "reason": str(exc)})
            continue
        entry = {
            "id": record.get("id"),
            "name": record.get("name"),
            "category": record.get("category"),
            "licence": record.get("licence"),
            "usage": record.get("usage"),
            "usage_note": record.get("usage_note"),
            "source_url": record.get("source_url") or "",
            "root": record.get("root"),
        }
        if record.get("usage") == "reference-only":
            entry.update({"integration": "refused",
                          "reason": "reference-only licence; not copied"})
            planned.append(entry)
            continue
        if not str(record.get("engine") or "").lower().startswith("bevy"):
            entry.update({"integration": "refused", "reason": "not a Bevy module"})
            planned.append(entry)
            continue
        try:
            root = _safe_root(str(record.get("root") or ""))
        except VendorError as exc:
            entry.update({"integration": "refused", "reason": str(exc)})
            planned.append(entry)
            continue
        info = inspect_module(root)
        entry.update(info)
        # The port note must come from Cargo.toml, not the description.
        shelf._bevy_cargo_notes([entry])
        required_minor = _minor(info.get("bevy_requirement"))
        entry["bevy_minor"] = required_minor
        # Templates and example projects are whole games: port from them, never
        # link them, even when they expose a lib target.
        linkable = record.get("category") not in ("template", "reference")
        if info.get("crate") and required_minor == target_minor and linkable:
            entry["integration"] = "dependency"
            entry["reason"] = (f"library crate {info['crate']} requires Bevy "
                               f"{info['bevy_requirement']}; project pins {bevy_version}")
        else:
            entry["integration"] = "reference"
            if not linkable:
                entry["reason"] = (f"{record.get('category')} project"
                                   + (f" on Bevy {info['bevy_requirement']}"
                                      if info.get("bevy_requirement") else "")
                                   + ": source to port from, not a dependency")
            elif info.get("crate") and required_minor:
                entry["reason"] = (f"crate {info['crate']} requires Bevy "
                                   f"{info['bevy_requirement']}, project pins "
                                   f"{bevy_version}: port before linking")
            elif info.get("binary"):
                entry["reason"] = ("application/template crate"
                                   + (f" on Bevy {info['bevy_requirement']}"
                                      if info.get("bevy_requirement") else "")
                                   + ": source to port from, not a dependency")
            else:
                entry["reason"] = "no library crate to link; kept as reference source"
        planned.append(entry)
    return planned


def _dependency_line(entry: dict) -> str:
    path = f"vendor/{entry['dir']}"
    if entry.get("crate_path") and entry["crate_path"] != ".":
        path += "/" + entry["crate_path"]
    return f'{entry["crate"]} = {{ path = "{path}" }}'


def vendor(bevy_dir: Path, choice: dict | None, bevy_version: str,
           *, registry=None) -> dict:
    """Copy chosen modules into ``bevy_dir/vendor`` and return the report.

    The caller adds ``report["cargo_dependencies"]`` to Cargo.toml.
    """
    bevy_dir = Path(bevy_dir)
    vendor_dir = bevy_dir / "vendor"
    planned = plan_vendor(choice, bevy_version, registry=registry)
    if not planned:
        if vendor_dir.exists():
            shutil.rmtree(vendor_dir)
        return {"schema": SCHEMA, "modules": [], "cargo_dependencies": [],
                "playbooks": [], "generated_at": _utcnow()}
    if vendor_dir.exists():
        shutil.rmtree(vendor_dir)
    vendor_dir.mkdir(parents=True)
    dependencies: list[str] = []
    crates_seen: set[str] = set()
    for entry in planned:
        if entry["integration"] == "refused":
            continue
        source = Path(entry["root"])
        size, _ = _tree_bytes(source)
        if size > MAX_MODULE_BYTES:
            entry["integration"] = "refused"
            entry["reason"] = f"source is {size // (1024 * 1024)} MB; over the vendor cap"
            continue
        if entry["integration"] == "dependency" and entry["crate"] in crates_seen:
            entry["integration"] = "reference"
            entry["reason"] = f"crate {entry['crate']} is already vendored"
        folder = source.name if entry["integration"] == "dependency" \
            else "reference/" + source.name
        entry["dir"] = folder
        entry["bytes"], entry["files"] = _copy(source, vendor_dir / folder)
        entry["licence_files"] = sorted(
            path.name for path in (vendor_dir / folder).iterdir()
            if path.is_file() and re.match(r"(?i)^(licen[cs]e|copying|notice)", path.name))
        if entry["integration"] == "dependency":
            crates_seen.add(entry["crate"])
            dependencies.append(_dependency_line(entry))
            crate_dir = vendor_dir / folder
            if entry.get("crate_path") and entry["crate_path"] != ".":
                crate_dir = crate_dir / entry["crate_path"]
            entry["wiring"] = plugin_wiring(entry["crate"], crate_dir)
    report = {
        "schema": SCHEMA,
        "bevy_version": bevy_version,
        "modules": [{key: value for key, value in entry.items() if key != "root"}
                    | {"source_root": entry.get("root")} for entry in planned],
        "cargo_dependencies": dependencies,
        "playbooks": list((choice or {}).get("playbooks") or []),
        "planned_builds": list((choice or {}).get("planned_builds") or []),
        "generated_at": _utcnow(),
    }
    (vendor_dir / "manifest.json").write_text(
        json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (vendor_dir / "VENDOR.md").write_text(_vendor_markdown(report), encoding="utf-8")
    return report


def _vendor_markdown(report: dict) -> str:
    lines = [
        "# Vendored shelf modules",
        "",
        "Chosen on the DEX shelf in Guided Create. Licences stay with each module;",
        "ship the attribution notes below with any build that uses the code.",
        "",
        "| Module | Integration | Licence | Why |",
        "| --- | --- | --- | --- |",
    ]
    for entry in report["modules"]:
        lines.append(
            f"| {entry.get('name')} | {entry.get('integration')} | "
            f"{entry.get('licence')} | {entry.get('reason', '')} |")
    notes = [entry for entry in report["modules"] if entry.get("usage_note")]
    if notes:
        lines += ["", "## Licence and port notes", ""]
        lines += [f"- **{entry['name']}**: {entry['usage_note']}" for entry in notes]
    if report["cargo_dependencies"]:
        lines += ["", "## Linked crates", "",
                  "These are path dependencies in `Cargo.toml`. `src/shelf.rs` adds",
                  "the plugins marked wired; `main.rs` adds `shelf::ShelfPlugin`",
                  "after `DefaultPlugins`.", "",
                  "| Crate | Wiring | Detail |", "| --- | --- | --- |"]
        for entry in report["modules"]:
            wiring = entry.get("wiring")
            if wiring:
                lines.append(f"| `{entry.get('crate')}` | {wiring.get('status')} | "
                             f"{wiring.get('detail')} |")
        lines += [""] + [f"- `{line}`" for line in report["cargo_dependencies"]]
    if report["playbooks"]:
        lines += ["", "## Playbooks", "",
                  "Build the planned systems "
                  f"({', '.join(report.get('planned_builds') or []) or 'none'}) from: "
                  + ", ".join(report["playbooks"]) + "."]
    return "\n".join(lines) + "\n"

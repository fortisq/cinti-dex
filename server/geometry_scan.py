"""
Cinti DEX - release-gate geometry and placeholder scanner.

Scans generated Unity source/scenes for primitive stand-ins and prototype
markers, checks blueprint placeholder flags, and verifies imported asset
evidence. Blocking findings keep the release gate red.
"""

from __future__ import annotations

import json
import re
from pathlib import Path

import composition as authored_composition

PRIMITIVE_CREATE = re.compile(r"GameObject\s*\.\s*CreatePrimitive")
PRIMITIVE_TYPE = re.compile(r"PrimitiveType\s*\.")
UNREAL_PRIMITIVE = re.compile(r"/Engine/BasicShapes/|/Engine/EngineMeshes/|BasicShapes/")
PROTOTYPE_MARK = re.compile(r"\bPROTOTYPE\b")
PLACEHOLDER_MARK = re.compile(r"\bPLACEHOLDER\b")
SOURCE_SUFFIXES = {".cs", ".unity"}


def _findings_for_file(path: Path) -> list[dict]:
    findings = []
    try:
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return [{"id": "scan-read", "severity": "blocking", "path": str(path),
                 "line": 0, "message": "could not read engine source"}]
    for number, line in enumerate(lines, start=1):
        if PRIMITIVE_CREATE.search(line) or PRIMITIVE_TYPE.search(line):
            findings.append({
                "id": "primitive-standin", "severity": "blocking",
                "path": str(path), "line": number,
                "message": "raw primitive construction in engine source",
            })
        if UNREAL_PRIMITIVE.search(line):
            findings.append({
                "id": "primitive-standin", "severity": "blocking",
                "path": str(path), "line": number,
                "message": "engine basic-shape primitive referenced in engine source",
            })
        if PROTOTYPE_MARK.search(line):
            findings.append({
                "id": "prototype-marker", "severity": "blocking",
                "path": str(path), "line": number,
                "message": "prototype marker remains in engine source",
            })
        if PLACEHOLDER_MARK.search(line):
            findings.append({
                "id": "placeholder-marker", "severity": "blocking",
                "path": str(path), "line": number,
                "message": "placeholder marker remains in engine source",
            })
    return findings


def _scan_composition(composition_path: Path) -> tuple[list[dict], dict | None]:
    findings: list[dict] = []
    try:
        document = json.loads(composition_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return [{
            "id": "composition-invalid", "severity": "blocking",
            "path": str(composition_path), "line": 0,
            "message": "authored composition file could not be parsed",
        }], None
    anchors = document.get("anchors") if isinstance(document, dict) else None
    problems = authored_composition.validate(document)
    roles = set()
    positions = set()
    if isinstance(anchors, list):
        for anchor in anchors:
            if not isinstance(anchor, dict):
                continue
            if anchor.get("role"):
                roles.add(anchor["role"])
            values = anchor.get("position")
            if isinstance(values, list) and len(values) >= 3:
                try:
                    positions.add((round(float(values[0]), 3), round(float(values[2]), 3)))
                except (TypeError, ValueError):
                    pass
    if problems:
        findings.append({
            "id": "composition-invalid", "severity": "blocking",
            "path": str(composition_path), "line": 0,
            "message": "; ".join(problems),
        })
    summary = {
        "status": "pass" if not problems else "fail",
        "layout": document.get("layout"),
        "anchors": len(anchors or []),
        "roles": sorted(roles),
        "lighting": isinstance(document.get("lighting"), dict),
        "path": str(composition_path),
    }
    return findings, summary


def _scan_import(manifest_path: Path, composition_path: Path) -> tuple[list[dict], dict | None]:
    findings: list[dict] = []
    if not manifest_path.exists():
        return findings, None
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except json.JSONDecodeError:
        manifest = {}
    models = [asset for asset in (manifest.get("assets") or [])
              if isinstance(asset, dict) and asset.get("type") == "model"]
    textures = [asset for asset in (manifest.get("assets") or [])
                if isinstance(asset, dict) and asset.get("type") == "texture"]
    if models and not textures:
        findings.append({
            "id": "untextured-import", "severity": "blocking",
            "path": str(manifest_path), "line": 0,
            "message": "models were imported without any texture/material evidence",
        })
    for model in models:
        normalisation = model.get("normalisation") or {}
        status = normalisation.get("status")
        if status != "pass":
            findings.append({
                "id": "normalisation-missing" if status in (None, "not_required") else "normalisation-failed",
                "severity": "blocking",
                "path": str(manifest_path), "line": 0,
                "message": f"model {model.get('asset_id')} has no passing Blender normalisation evidence",
            })
    composition_summary = None
    if models:
        if not composition_path.exists():
            findings.append({
                "id": "composition-missing", "severity": "blocking",
                "path": str(composition_path), "line": 0,
                "message": "imported models have no authored composition document",
            })
        else:
            composition_findings, composition_summary = _scan_composition(composition_path)
            findings.extend(composition_findings)
    return findings, composition_summary


def scan_project(project_dir: str | Path, document: dict) -> dict:
    project_dir = Path(project_dir)
    findings: list[dict] = []
    engine = ((document.get("engine") or {}).get("name") or "").lower()

    source_files = []
    assets_dir = project_dir / "Assets"
    if assets_dir.exists():
        source_files = [p for p in assets_dir.rglob("*")
                        if p.is_file() and p.suffix.lower() in SOURCE_SUFFIXES]
    for path in source_files:
        findings.extend(_findings_for_file(path))

    selected = (document.get("assets") or {}).get("selected") or []
    for asset in selected:
        if isinstance(asset, dict) and asset.get("placeholder"):
            findings.append({
                "id": "placeholder-asset", "severity": "blocking",
                "path": "blueprint.json", "line": 0,
                "message": f"selected asset {asset.get('id')} is a placeholder",
            })
    generated = document.get("generated_assets") or []
    for asset in generated:
        if not isinstance(asset, dict):
            continue
        if asset.get("placeholder"):
            findings.append({
                "id": "placeholder-generated", "severity": "blocking",
                "path": "blueprint.json", "line": 0,
                "message": f"generated asset {asset.get('id')} is a placeholder",
            })
        if asset.get("status") != "approved":
            findings.append({
                "id": "unapproved-generated", "severity": "blocking",
                "path": "blueprint.json", "line": 0,
                "message": f"generated asset {asset.get('id')} is {asset.get('status')}",
            })

    import_manifest = project_dir / "Assets" / "Resources" / "Outpost" / "import-manifest.json"
    composition_path = project_dir / "Assets" / "Resources" / "Outpost" / "composition.json"
    import_findings, composition_summary = _scan_import(import_manifest, composition_path)
    findings.extend(import_findings)

    if engine == "godot":
        godot_root = project_dir / "Godot"
        if godot_root.exists():
            godot_sources = [path for path in godot_root.rglob("*")
                             if path.is_file() and path.suffix.lower() in {".gd", ".tscn"}]
            for path in godot_sources:
                findings.extend(_findings_for_file(path))
            source_files.extend(godot_sources)
            godot_manifest = godot_root / "assets" / "outpost" / "import-manifest.json"
            godot_composition = godot_root / "assets" / "outpost" / "composition.json"
            godot_findings, godot_summary = _scan_import(godot_manifest, godot_composition)
            findings.extend(godot_findings)
            if godot_summary is not None:
                composition_summary = godot_summary

    if engine == "unreal":
        unreal_root = project_dir / "Unreal"
        if unreal_root.exists():
            unreal_sources = [path for path in unreal_root.rglob("*")
                              if path.is_file() and path.suffix.lower() in {".cpp", ".h", ".cs", ".py"}]
            for path in unreal_sources:
                findings.extend(_findings_for_file(path))
            source_files.extend(unreal_sources)
            unreal_manifest = unreal_root / "RawAssets" / "import-manifest.json"
            unreal_composition = unreal_root / "RawAssets" / "composition.json"
            unreal_findings, unreal_summary = _scan_import(unreal_manifest, unreal_composition)
            findings.extend(unreal_findings)
            if unreal_summary is not None:
                composition_summary = unreal_summary

    if engine == "unreal":
        adapter = project_dir / "unreal-adapter.json"
        if not adapter.exists() and not any((project_dir / "Unreal").glob("*.uproject")):
            findings.append({
                "id": "missing-engine-source", "severity": "warning",
                "path": "unreal-adapter.json", "line": 0,
                "message": "no Unreal source/build evidence to scan",
            })
    else:
        adapter = project_dir / "godot-adapter.json" if engine == "godot" else project_dir / "unity-adapter.json"
        if engine == "godot" and not adapter.exists() and not (project_dir / "Godot" / "project.godot").exists():
            findings.append({
                "id": "missing-engine-source", "severity": "warning",
                "path": "godot-adapter.json", "line": 0,
                "message": "no Godot source/build evidence to scan",
            })
        elif engine == "unity" and not adapter.exists() and not source_files:
            findings.append({
                "id": "missing-engine-source", "severity": "warning",
                "path": "unity-adapter.json", "line": 0,
                "message": "no Unity source/build evidence to scan",
            })

    blocking = [f for f in findings if f["severity"] == "blocking"]
    return {
        "status": "pass" if not blocking else "fail",
        "findings": findings,
        "blocking": len(blocking),
        "warnings": len([f for f in findings if f["severity"] == "warning"]),
        "checked_files": len(source_files),
        "composition": composition_summary,
    }
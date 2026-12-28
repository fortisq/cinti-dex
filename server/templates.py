"""
Cinti DEX - template promotion and lifecycle.

A promoted project becomes a versioned template:

    candidate -> approved -> published -> deprecated

- Only an approved project with a green/amber audit and a verified milestone
  can be promoted.
- Each version lives under templates/<template-id>/<version>/ with an immutable
  manifest once published, a kit zip, previews, changelog, licence, and checksums.
- Publishing requires an approved version, an image and video preview, and no
  expired accepted gap on the source audit.
- Published manifests are never rewritten. Deprecation changes database state,
  not the published file.
"""

from __future__ import annotations

import base64
import copy
import hashlib
import io
import json
import os
import re
import shutil
import zipfile
from datetime import datetime, timezone
from pathlib import Path, PurePosixPath
from typing import Any

import blueprint
from config import ASSETS_ROOT, TEMPLATES_ROOT, USB_ROOT
import database

SEMVER_RE = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
TEMPLATE_ID_RE = re.compile(r"^TPL-[A-Za-z0-9._-]+$")
ROLES = ("planner", "designer", "vision_critic", "coder", "image_generator", "model_3d", "audio")


class TemplateError(ValueError):
    pass


from dex_util import utcnow as _utcnow
import dex_util

def _slug(text: str, limit: int = 48) -> str:
    value = re.sub(r"[^A-Za-z0-9._-]+", "-", (text or "").strip()).strip("-._")
    return (value[:limit] or "template").lower()


def _hash_bytes(data: bytes) -> str:
    return dex_util.hash_bytes(data)


def _resolve_source(project_dir: Path, value: str) -> Path:
    candidate = Path(value)
    if not candidate.is_absolute():
        candidate = project_dir / candidate
    resolved = candidate.resolve()
    roots = [project_dir.resolve(),
             Path(__file__).resolve().parent.parent.resolve(),
             Path(ASSETS_ROOT).resolve()]
    if not any(root == resolved or root in resolved.parents for root in roots):
        raise TemplateError("preview path must live under the project or DEX workspace")
    if not resolved.exists() or not resolved.is_file():
        raise TemplateError(f"preview file not found: {value}")
    return resolved


def _asset_payload(document: dict, project_dir: Path,
                   source_project_id: str) -> dict:
    """Resolve the selected asset files a template project needs on disk.

    The template kit stays blueprint/docs-only. This manifest block records the
    source project and the exact files to copy when a project is created, so a
    kit does not have to duplicate vendor binaries.
    """
    selected = ((document.get("assets") or {}).get("selected") or [])
    files: list[dict] = []
    missing: list[str] = []
    seen: set[str] = set()
    project_root = Path(project_dir).resolve()
    for asset in selected:
        if not isinstance(asset, dict):
            continue
        value = str(asset.get("path") or "").strip()
        if not value:
            continue
        relative = value.replace("\\", "/").lstrip("/")
        pure = PurePosixPath(relative)
        if pure.is_absolute() or any(part in ("..", "") for part in pure.parts):
            missing.append(relative)
            continue
        key = relative.lower()
        if key in seen:
            continue
        seen.add(key)
        candidates = [project_root / relative, Path(USB_ROOT) / relative,
                      Path(ASSETS_ROOT) / relative]
        if relative.lower().startswith("assets/"):
            candidates.append(project_root / "Assets" / relative[7:])
        source = next((candidate for candidate in candidates
                       if candidate.is_file()), None)
        if source is None:
            missing.append(relative)
            continue
        try:
            data = source.read_bytes()
        except OSError:
            missing.append(relative)
            continue
        files.append({"path": relative, "bytes": len(data),
                      "sha256": _hash_bytes(data)})

    # Godot imports DEX zips into a generated asset tree. Record those
    # generated files too so a created project has a real on-disk payload even
    # when the source project or the original DEX pack is unavailable.
    engine = str((document.get("engine") or {}).get("name") or "").lower()
    if engine == "godot":
        generated_root = Path(project_dir) / "Godot" / "assets" / "outpost"
        if generated_root.is_dir():
            for source in sorted(generated_root.rglob("*")):
                if not source.is_file():
                    continue
                relative = source.relative_to(Path(project_dir)).as_posix()
                key = relative.lower()
                if key in seen:
                    continue
                seen.add(key)
                try:
                    data = source.read_bytes()
                except OSError:
                    missing.append(relative)
                    continue
                files.append({"path": relative, "bytes": len(data),
                              "sha256": _hash_bytes(data)})

    files.sort(key=lambda item: item["path"])
    return {
        "mode": "source-project",
        "source_project_id": source_project_id,
        "files": files,
        "missing": sorted(set(missing)),
        "complete": not missing,
        "file_count": len(files),
        "bytes": sum(item["bytes"] for item in files),
    }


def _cover_png(name: str, engine: str) -> bytes:
    try:
        from PIL import Image, ImageDraw
        image = Image.new("RGB", (960, 540), (11, 14, 20))
        draw = ImageDraw.Draw(image)
        draw.rectangle([0, 0, 960, 540], outline=(56, 189, 248), width=3)
        draw.text((48, 54), "CINTI DEX TEMPLATE", fill=(148, 163, 184))
        draw.text((48, 92), name[:52], fill=(241, 245, 249))
        draw.text((48, 132), engine.upper(), fill=(56, 189, 248))
        draw.text((48, 486), "Preview generated at promotion. Replace with approved media.", fill=(148, 163, 184))
        buffer = io.BytesIO()
        image.save(buffer, format="PNG")
        return buffer.getvalue()
    except Exception:
        # 1x1 transparent PNG fallback.
        return base64.b64decode(
            "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="
        )


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _doc(title: str, body: str) -> bytes:
    return f"# {title}\n\n{body.strip()}\n".encode("utf-8")


def _feature_lines(features: list) -> str:
    return "\n".join(
        f"- **{f.get('id')} {f.get('name')}** ({f.get('status')}, {f.get('priority')}) - {f.get('description')}"
        for f in features if isinstance(f, dict)
    ) or "No features."


def _milestone_lines(milestones: list) -> str:
    return "\n".join(
        f"- **{m.get('id')} {m.get('name')}** - {m.get('status')}: {m.get('objective')}"
        for m in milestones if isinstance(m, dict)
    ) or "No milestones."


def _risk_lines(risks: list) -> str:
    return "\n".join(
        f"- **{r.get('id')} {r.get('title')}** - {r.get('likelihood')}/{r.get('impact')}: {r.get('mitigation')}"
        for r in risks if isinstance(r, dict)
    ) or "No risks recorded."


def _decision_lines(decisions: list) -> str:
    return "\n".join(
        f"- **{d.get('id')} {d.get('title')}** - {d.get('status')}: {d.get('decision')}"
        for d in decisions if isinstance(d, dict)
    ) or "No decisions recorded."


def _tool_stub(name: str) -> bytes:
    return (
        "#!/usr/bin/env pwsh\n"
        f'Write-Output "{name}: scaffold generated by Cinti DEX. Replace with the adapter implementation."\n'
    ).encode("utf-8")


def _kit_files(document: dict, previews: dict[str, bytes], license_text: str,
               changelog: str) -> tuple[dict[str, bytes], list[str]]:
    identity = document.get("identity") or {}
    engine = document.get("engine") or {}
    game = document.get("game") or {}
    art = document.get("art") or {}
    assets = document.get("assets") or {}
    production = document.get("production") or {}
    features = game.get("features") or []
    milestones = production.get("milestones") or []
    tests = production.get("tests") or []
    references = art.get("references") or []
    licences = assets.get("licences") or []
    tools = (document.get("custom") or {}).get("tools") or []
    name = identity.get("name") or "Untitled"
    engine_name = engine.get("name") or "engine"
    engine_dir = {"unity": "Assets", "unreal": "Assets", "godot": "src", "bevy": "crates"}.get(engine_name, "src")
    files: dict[str, bytes] = {}

    files["AGENTS.md"] = _doc(
        "Agent Operating Rules",
        f"""
Generated from **{name}**. One owner per shared resource. Do not mark work verified without evidence.
No raw AI geometry or untextured procedural primitives may enter a release build. Reviewers do not grade their own work.
Project: {identity.get('logline', '')}
""",
    )
    files["opencode.jsonc"] = _json_bytes({
        "$schema": "https://opencode.ai/config.json",
        "model": "nvidia/meta/llama-3.3-70b-instruct",
        "instructions": ["AGENTS.md", "docs/TASK.md", "docs/PLAN.md"],
    })
    files["blueprint.json"] = _json_bytes(document)
    files["CHANGELOG.md"] = _doc("Changelog", changelog)
    files["LICENSE"] = (license_text.strip() + "\n").encode("utf-8")
    files[".env.example"] = (
        "# No secrets are stored in the template kit.\n"
        "DEX_API_URL=http://127.0.0.1:8765\n"
        "# Provider keys are configured in DEX Studio Settings.\n"
    ).encode("utf-8")
    files["LICENSES.md"] = _doc(
        "Licences",
        "\n".join(
            f"- **{l.get('id')} {l.get('name')}** - redistribution: {l.get('redistribution')}, "
            f"commercial: {l.get('commercial_use')}, attribution: {l.get('attribution_required')}"
            for l in licences if isinstance(l, dict)
        ) or "No licences recorded.",
    )
    budget = production.get("budget") or {}
    files["COSTS.md"] = _doc(
        "Costs and Budget",
        f"""
Currency: {budget.get('currency', 'USD')}
Paid jobs enabled: {budget.get('paid_jobs_enabled', False)}
Project soft/hard cap: {(budget.get('project') or {}).get('soft_cap', 0)} / {(budget.get('project') or {}).get('hard_cap', 0)}
Ledger: {budget.get('ledger_path', 'COSTS.md')}

Provider keys are configured server-side in DEX. This file records policy, not secrets.
""",
    )

    files["docs/TASK.md"] = _doc(
        "Task",
        f"""
{identity.get('pitch') or identity.get('logline') or ''}

## Features
{_feature_lines(features)}

## Acceptance tests
{chr(10).join(f"- **{t.get('id')} {t.get('name')}** ({t.get('type')}): {t.get('expected')}" for t in tests if isinstance(t, dict)) or "No tests."}
""",
    )
    files["docs/KICKOFF.md"] = _doc(
        "Kickoff / Resume",
        """
## Kickoff
1. Read AGENTS.md, docs/TASK.md, docs/PLAN.md, and docs/STYLE_BIBLE.md.
2. Run tools/doctor and confirm pinned versions.
3. Start the first milestone; capture target-versus-current evidence.

## Resume
Check docs/DEVLOG.md, docs/TODO.md, and the latest milestone report before editing.

## Wrap-up
Update DEVLOG.md, STATS.json, TODO.md, and the milestone report. Run the release gate before claiming final art.
""",
    )
    files["docs/PLAN.md"] = _doc("Production Plan", _milestone_lines(milestones))
    files["docs/TODO.md"] = _doc("TODO", _feature_lines(features))
    files["docs/DEVLOG.md"] = _doc("Development Log", f"- {_utcnow()} Template kit generated from blueprint revision {document.get('revision')}.")
    files["docs/STATS.json"] = _json_bytes({
        "features": len(features),
        "milestones": len(milestones),
        "tests": len(tests),
        "assets_selected": len(assets.get("selected") or []),
        "assets_generated": len(assets.get("generated") or []),
        "generated_at": _utcnow(),
    })
    files["docs/DECISIONS.md"] = _doc("Decisions", _decision_lines(production.get("decisions") or []))
    files["docs/DESIGN.md"] = _doc(
        "Design",
        f"""
Setting: {((game.get('world') or {}).get('setting') or '')}
Tone: {((game.get('world') or {}).get('tone') or '')}

## Loops
{chr(10).join(f"- **{l.get('id')} {l.get('name')}** - {l.get('description')}" for l in (game.get('loops') or []) if isinstance(l, dict)) or 'No loops.'}

## Features
{_feature_lines(features)}
""",
    )
    files["docs/STYLE_BIBLE.md"] = _doc(
        "Style Bible",
        f"""
{art.get('style') or 'No style recorded.'}

## Palette
{chr(10).join(f"- {p.get('name')}: {p.get('hex')}" for p in (art.get('palette') or []) if isinstance(p, dict)) or 'No palette.'}

## References
{chr(10).join(f"- **{r.get('id')} {r.get('title')}** - {r.get('usage')}; {r.get('rights_note')}" for r in references if isinstance(r, dict)) or 'No references.'}
""",
    )
    files["docs/risks.md"] = _doc("Risks", _risk_lines(production.get("risks") or []))
    files["docs/references/manifest.json"] = _json_bytes(references)
    files["docs/concepts/README.md"] = _doc(
        "Concept Board",
        "Approved concept renders belong here. Reference images are style-only and never textures or geometry.",
    )
    files["docs/assets/manifest.json"] = _json_bytes({
        "selected": assets.get("selected") or [],
        "generated": assets.get("generated") or [],
        "gaps": assets.get("gaps") or [],
        "licences": licences,
    })
    files["docs/assets/pipeline.md"] = _doc(
        "Asset Pipeline",
        """
1. Generate or source the asset.
2. Quarantine raw output.
3. Normalise in Blender: scale, topology, UVs, materials, collision, LODs.
4. Validate: manifold/normals, budgets, textures, scale/pivot, import test.
5. Approve with a named reviewer.
6. Cast into a blueprint revision.
7. Release gate checks placeholders, raw geometry, and untextured primitives.
""",
    )
    files["docs/assets/LICENSES.md"] = files["LICENSES.md"]
    files["docs/milestones/README.md"] = _doc("Milestones", _milestone_lines(milestones))
    for milestone in milestones:
        if not isinstance(milestone, dict):
            continue
        mid = milestone.get("id") or "milestone"
        files[f"docs/milestones/{mid}.md"] = _doc(
            f"{mid} {milestone.get('name', '')}",
            f"""
Status: {milestone.get('status')}
Target render: {milestone.get('target_render')}

## Definition of done
{chr(10).join(f"- {item}" for item in (milestone.get('definition_of_done') or [])) or "- No criteria."}
""",
        )

    files["reports/milestones/README.md"] = _doc("Milestone Reports", "Target-versus-current reports are generated here.")
    files["reports/final/README.md"] = _doc("Final Reports", "Final project reports and exports are generated here.")
    files["generated/README.md"] = _doc("Generated Assets", "Generated output is staged here, reviewed, then approved into the catalog.")
    files["releases/README.md"] = _doc("Releases", "Release packages, checksums, and gate results live here.")
    files[f"{engine_dir}/README.md"] = _doc(
        f"{engine_dir}",
        f"Engine source scaffold for {engine_name} {engine.get('version', '')}. Engine adapter implementation arrives in a later slice.",
    )
    if (engine.get("server_stack") or "none") != "none":
        files["server/README.md"] = _doc("Server", f"Server scaffold for {engine.get('server_stack')}.")

    for tool in ("doctor", "build", "test", "capture", "report", "release-gate"):
        files[f"tools/{tool}"] = _tool_stub(f"tools/{tool}")
    for script in ("installer", "asset-normalize", "engine-import"):
        files[f"scripts/{script}"] = _tool_stub(f"scripts/{script}")

    for path, data in previews.items():
        files[path] = data
    return files, [engine_dir + "/", "docs/concepts/", "docs/milestones/", "generated/",
                   "releases/", "reports/milestones/", "reports/final/"]


def _artefact_kind(path: str) -> str:
    if path.endswith("/"):
        return "directory"
    lower = path.lower()
    if lower.startswith(("tools/", "scripts/")):
        return "script"
    if lower.endswith((".json", ".jsonc", ".example")):
        return "config"
    if lower.endswith((".md", ".txt")):
        return "doc"
    if lower.startswith("previews/"):
        return "asset"
    return "source"


def _artefacts(files: dict[str, bytes], directories: list[str]) -> list[dict]:
    out = []
    for path in sorted(files):
        out.append({
            "path": path,
            "kind": _artefact_kind(path),
            "required": True,
            "sha256": _hash_bytes(files[path]),
            "bytes": len(files[path]),
            "description": f"Generated kit file: {path}",
        })
    for path in sorted(directories):
        out.append({
            "path": path,
            "kind": "directory",
            "required": True,
            "description": f"Generated kit directory: {path}",
        })
    out.append({
        "path": "template.json",
        "kind": "config",
        "required": True,
        "description": "Template manifest (this file).",
    })
    return out


class TemplateStore:
    def __init__(self, db_path: str | Path | None = None,
                 templates_root: str | Path | None = None):
        self.db_path = db_path
        self.root = Path(templates_root) if templates_root else Path(TEMPLATES_ROOT)
        self.root.mkdir(parents=True, exist_ok=True)
        database.init_game_tables(db_path)

    def _conn(self):
        return database.get_conn(self.db_path)

    # -- validation --------------------------------------------------------
    def _check_document(self, document: dict, audit: dict, *, for_publish: bool) -> None:
        if not audit:
            raise TemplateError("template promotion requires a completeness audit")
        if audit.get("status") not in ("green", "amber"):
            raise TemplateError("template promotion requires a green or amber audit")
        gate = audit.get("gate") or {}
        if not gate.get("can_generate"):
            raise TemplateError("audit gate does not allow generation")
        if for_publish and not gate.get("can_publish_template"):
            raise TemplateError("audit has expired or blocked gaps; template publication is blocked")
        milestones = (document.get("production") or {}).get("milestones") or []
        if not any(isinstance(m, dict) and m.get("status") == "verified" for m in milestones):
            raise TemplateError("template promotion requires at least one verified milestone")
        selected = (document.get("assets") or {}).get("selected") or []
        if any(isinstance(a, dict) and a.get("placeholder") for a in selected):
            raise TemplateError("template promotion cannot include placeholder assets")

    def _check_project(self, project: dict, *, for_publish: bool) -> dict:
        if project.get("revision_status") != "approved":
            raise TemplateError("the project revision must be approved before promotion")
        audit = project.get("audit") or {}
        document = project.get("blueprint") or {}
        if not document:
            raise TemplateError("project has no blueprint")
        self._check_document(document, audit, for_publish=for_publish)
        return audit

    def _check_stored_revision(self, blueprint_store, project_id: str,
                               revision: int, *, for_publish: bool) -> dict:
        revisions = {r["revision"]: r for r in blueprint_store.list_revisions(project_id)}
        row = revisions.get(revision)
        if not row or row.get("status") != "approved":
            raise TemplateError("the template revision is no longer approved")
        document = blueprint_store.get_revision(project_id, revision)
        audit_row = blueprint_store.latest_audit_row(project_id, revision)
        if not audit_row:
            raise TemplateError("template revision has no audit")
        audit = blueprint_store.get_audit(project_id, audit_row["audit_id"])
        self._check_document(document, audit, for_publish=for_publish)
        return audit

    # -- promotion ---------------------------------------------------------
    def create_candidate(self, blueprint_store, project_id: str, payload: dict) -> dict:
        project = blueprint_store.get_project(project_id)
        self._check_project(project, for_publish=False)
        document = project["blueprint"]
        engine = document.get("engine") or {}
        identity = document.get("identity") or {}

        template_id = (payload.get("template_id") or "TPL-" + _slug(project["name"] or project_id)).strip()
        if not TEMPLATE_ID_RE.match(template_id):
            raise TemplateError("template_id must match TPL-[A-Za-z0-9._-]+")
        version = (payload.get("version") or "0.1.0").strip()
        if not SEMVER_RE.match(version):
            raise TemplateError("version must be semver, e.g. 0.1.0")

        conn = self._conn()
        try:
            existing = conn.execute("SELECT * FROM templates WHERE id = ?", (template_id,)).fetchone()
            version_row = conn.execute(
                "SELECT 1 FROM template_versions WHERE template_id = ? AND version = ?",
                (template_id, version),
            ).fetchone()
            if existing is not None and existing["project_id"] != project_id:
                old_source = conn.execute(
                    "SELECT directory FROM game_projects WHERE id = ?",
                    (existing["project_id"],),
                ).fetchone()
                old_dir = Path(old_source["directory"]) if old_source else None
                if old_dir is not None and old_dir.is_dir():
                    raise TemplateError("template id is already used by another project")
                # The original source project is gone; bind the next version to
                # the new project so the template lineage can continue.
        finally:
            conn.close()
        if version_row:
            raise TemplateError(f"template version {version} already exists")
        version_dir = self.root / template_id / version
        if version_dir.exists() and any(version_dir.iterdir()):
            raise TemplateError(f"template version directory already exists: {version_dir}")
        version_dir.mkdir(parents=True, exist_ok=True)

        previews = self._build_previews(project, payload, version_dir)
        changelog = payload.get("changelog") or f"## {version}\n\n- Initial promoted template from {project['name']} revision {project['revision']}."
        license_text = payload.get("license") or (
            "Proprietary template generated by Cinti DEX.\n"
            "Assets retain their recorded licences; see LICENSES.md."
        )
        files, directories = _kit_files(document, previews, license_text, changelog)
        asset_payload = _asset_payload(
            document, Path(project["directory"]), project["id"])
        kit_bytes = self._build_kit(files, directories)
        (version_dir / "kit.zip").write_bytes(kit_bytes)
        (version_dir / "CHANGELOG.md").write_text(changelog.strip() + "\n", encoding="utf-8")
        (version_dir / "LICENSE").write_text(license_text.strip() + "\n", encoding="utf-8")

        manifest = self._manifest(
            template_id=template_id,
            version=version,
            status="candidate",
            project=project,
            document=document,
            files=files,
            directories=directories,
            kit_bytes=kit_bytes,
            previews=previews,
            payload=payload,
            created_at=_utcnow(),
            published_at=None,
            asset_payload=asset_payload,
        )
        report = blueprint.validate_template(manifest)
        if not report.ok:
            raise TemplateError("generated manifest is invalid: " + "; ".join(
                f"{i.path} {i.message}" for i in report.errors[:5]
            ))
        manifest_path = version_dir / "template.json"
        manifest_path.write_bytes(_json_bytes(manifest))
        self._write_checksums(version_dir)

        now = _utcnow()
        conn = self._conn()
        try:
            if existing is None:
                conn.execute(
                    """INSERT INTO templates
                       (id, name, engine, genre, style, summary, status, owner,
                        project_id, current_version, created_at, updated_at)
                       VALUES (?, ?, ?, ?, ?, ?, 'candidate', ?, ?, ?, ?, ?)""",
                    (
                        template_id,
                        payload.get("name") or manifest["name"],
                        engine.get("name", ""),
                        payload.get("genre") or ((document.get("game") or {}).get("genres") or [""])[0],
                        payload.get("style") or ((document.get("art") or {}).get("style") or ""),
                        payload.get("summary") or identity.get("logline") or "",
                        payload.get("owner") or identity.get("studio") or "Studio Owner",
                        project_id,
                        version,
                        now,
                        now,
                    ),
                )
            else:
                conn.execute(
                    """UPDATE templates
                       SET status = 'candidate', current_version = ?, name = ?,
                           engine = ?, genre = ?, style = ?, summary = ?,
                           project_id = ?, updated_at = ?
                       WHERE id = ?""",
                    (
                        version,
                        payload.get("name") or existing["name"] or manifest["name"],
                        engine.get("name", ""),
                        payload.get("genre") or ((document.get("game") or {}).get("genres") or [""])[0],
                        payload.get("style") or ((document.get("art") or {}).get("style") or ""),
                        payload.get("summary") or identity.get("logline") or "",
                        project_id,
                        now,
                        template_id,
                    ),
                )
            preview_rel = manifest["previews"][0]["path"] if manifest["previews"] else None
            preview_path = str(version_dir / preview_rel) if preview_rel else None
            conn.execute(
                """INSERT INTO template_versions
                   (template_id, version, status, project_id, blueprint_revision,
                    manifest_path, kit_path, kit_sha256, kit_bytes, preview_path,
                    changelog_path, created_at)
                   VALUES (?, ?, 'candidate', ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    template_id, version, project_id, project["revision"],
                    str(manifest_path), str(version_dir / "kit.zip"),
                    _hash_bytes(kit_bytes), len(kit_bytes),
                    preview_path,
                    str(version_dir / "CHANGELOG.md"), now,
                ),
            )
            conn.commit()
        finally:
            conn.close()
        return self.get_template(template_id)

    def _build_previews(self, project: dict, payload: dict, version_dir: Path) -> dict[str, bytes]:
        preview_dir = version_dir / "previews"
        preview_dir.mkdir(parents=True, exist_ok=True)
        project_dir = Path(project["directory"])
        out: dict[str, bytes] = {}
        for item in payload.get("previews") or []:
            if not isinstance(item, dict):
                continue
            path = item.get("path")
            kind = item.get("kind") or "image"
            if kind not in ("image", "video", "gif"):
                raise TemplateError("preview kind must be image, video, or gif")
            source = _resolve_source(project_dir, path)
            name = _slug(source.stem) + source.suffix.lower()
            destination = preview_dir / name
            shutil.copy2(source, destination)
            out[f"previews/{name}"] = destination.read_bytes()
        if not any(path.endswith((".png", ".jpg", ".jpeg", ".webp")) for path in out):
            cover = _cover_png(project["name"], (project.get("blueprint", {}).get("engine") or {}).get("name", "engine"))
            (preview_dir / "cover.png").write_bytes(cover)
            out["previews/cover.png"] = cover
        return out

    def _build_kit(self, files: dict[str, bytes], directories: list[str]) -> bytes:
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            for directory in sorted(set(directories)):
                zf.writestr(directory, b"")
            for path in sorted(files):
                zf.writestr(path, files[path])
        return buffer.getvalue()

    def _write_checksums(self, version_dir: Path) -> None:
        lines = []
        for path in sorted(version_dir.rglob("*")):
            if not path.is_file() or path.name == "SHA256SUMS":
                continue
            digest = _hash_bytes(path.read_bytes())
            lines.append(f"{digest}  {path.relative_to(version_dir).as_posix()}")
        (version_dir / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")

    def _manifest(self, *, template_id: str, version: str, status: str, project: dict,
                  document: dict, files: dict[str, bytes], directories: list[str],
                  kit_bytes: bytes, previews: dict[str, bytes], payload: dict,
                  created_at: str, published_at: str | None,
                  asset_payload: dict | None = None) -> dict:
        engine = document.get("engine") or {}
        identity = document.get("identity") or {}
        production = document.get("production") or {}
        custom = document.get("custom") or {}
        roles = (production.get("providers") or {}).get("roles") or {}
        licences = [l.get("name") for l in ((document.get("assets") or {}).get("licences") or []) if isinstance(l, dict)]
        preview_list = [
            {"kind": ("video" if path.endswith((".mp4", ".webm", ".mov")) else "gif" if path.endswith(".gif") else "image"),
             "path": path, "caption": payload.get("preview_captions", {}).get(path, "")}
            for path in sorted(previews)
        ]
        blueprint_bytes = _json_bytes(document)
        manifest = {
            "schema": "cinti-dex.template-manifest/1",
            "template_id": template_id,
            "name": payload.get("name") or identity.get("name") or "Untitled template",
            "version": version,
            "status": status,
            "owner": payload.get("owner") or identity.get("studio") or "Studio Owner",
            "created_at": created_at,
            "updated_at": _utcnow(),
            "published_at": published_at,
            "engine": {
                "name": engine.get("name") or "unity",
                "version": engine.get("version") or "0.0.1",
                "render_pipeline": engine.get("render_pipeline") or "default",
                "language": engine.get("language") or "C#",
                "adapter_version": engine.get("adapter_version") or "0.1.0",
                "toolchain": engine.get("toolchain") or {},
            },
            "blueprint": {
                "path": "blueprint.json",
                "schema": "cinti-dex.game-blueprint/1",
                "revision": document.get("revision"),
                "sha256": _hash_bytes(blueprint_bytes),
            },
            "compatibility": {
                "dex_min_version": "0.1.0",
                "os": payload.get("os") or ["windows"],
                "engine_versions": [{"version": engine.get("version") or "0.0.1", "status": "tested"}],
                "migrations": [],
            },
            "requirements": {
                "providers": [
                    {
                        "role": role,
                        "provider": roles[role].get("provider"),
                        "model": roles[role].get("model"),
                        "mode": roles[role].get("mode", "free_preview"),
                    }
                    for role in ROLES if isinstance(roles.get(role), dict)
                ],
                "local_tools": [
                    {
                        "name": tool.get("name"),
                        "version": tool.get("version") or "",
                        "required": bool(tool.get("required")),
                        **({"install_url": tool["install_url"]} if tool.get("install_url") else {}),
                    }
                    for tool in (custom.get("tools") or []) if isinstance(tool, dict)
                ],
                "disk_mb": int(payload.get("disk_mb") or 12000),
                "licences": licences or ["Proprietary"],
            },
            "artefacts": _artefacts(files, directories),
            "kit": {
                "path": "kit.zip",
                "sha256": _hash_bytes(kit_bytes),
                "bytes": len(kit_bytes),
                "format": "zip",
            },
            "previews": preview_list,
            "changelog_path": "CHANGELOG.md",
            "license_path": "LICENSE",
            "known_limitations": payload.get("known_limitations") or [
                "Engine source, tools, and scripts are scaffolds in this version.",
                "The kit is a production plan and harness scaffold, not a finished game build.",
            ],
            "release_gate": {
                "ruleset_version": "2026-11-21.1",
                "scanner_version": "0.1.0",
                "must_be_green": True,
            },
            "provenance": {
                "project_id": project["id"],
                "blueprint_revision": document.get("revision"),
                "generated_at": created_at,
                "generator_version": "0.1.0",
            },
            **({"x-asset-payload": asset_payload} if asset_payload else {}),
            "checksums": {"algorithm": "sha256", "path": "SHA256SUMS"},
        }
        return manifest

    # -- create project from template -------------------------------------
    def _validate_kit_entries(self, zf: zipfile.ZipFile, project_dir: Path) -> list[zipfile.ZipInfo]:
        entries = []
        total = 0
        if len(zf.infolist()) > 5000:
            raise TemplateError("template kit contains too many entries")
        root = project_dir.resolve()
        for info in zf.infolist():
            name = info.filename
            if not name:
                continue
            clean = name.rstrip("/")
            if not clean:
                continue
            if "\\" in clean:
                raise TemplateError(f"unsafe zip path: {name}")
            pure = PurePosixPath(clean)
            if pure.is_absolute() or any(part in ("..", "") for part in pure.parts):
                raise TemplateError(f"unsafe zip path: {name}")
            mode = (info.external_attr >> 16) & 0o170000
            if mode == 0o120000:
                raise TemplateError(f"zip symlinks are not allowed: {name}")
            if len(name) > 400:
                raise TemplateError("zip path is too long")
            total += max(0, info.file_size)
            if total > 500 * 1024 * 1024:
                raise TemplateError("template kit exceeds the extraction size limit")
            destination = (root / clean).resolve()
            if destination != root and root not in destination.parents:
                raise TemplateError(f"unsafe zip path: {name}")
            entries.append(info)
        return entries

    def _extract_kit(self, zf: zipfile.ZipFile, project_dir: Path) -> int:
        entries = self._validate_kit_entries(zf, project_dir)
        reserved = ("blueprint.json", "template.json", "revisions/", "audits/")
        count = 0
        for info in entries:
            name = info.filename
            if not name:
                continue
            clean = name.rstrip("/")
            if any(clean == item.rstrip("/") or clean.startswith(item) for item in reserved):
                continue
            destination = (project_dir / name).resolve()
            if name.endswith("/"):
                destination.mkdir(parents=True, exist_ok=True)
                continue
            destination.parent.mkdir(parents=True, exist_ok=True)
            with zf.open(info) as source, destination.open("wb") as target:
                shutil.copyfileobj(source, target)
            count += 1
        return count

    def _materialise_asset_payload(self, blueprint_store, project_dir: Path,
                                   manifest: dict) -> dict:
        payload = manifest.get("x-asset-payload") or {}
        files = payload.get("files") or []
        if not files:
            return {"copied": 0, "bytes": 0, "missing": [],
                    "complete": payload.get("complete", True)}
        source_project_id = (payload.get("source_project_id")
                             or (manifest.get("provenance") or {}).get("project_id"))
        source_root = None
        if source_project_id:
            try:
                source_root = Path(blueprint_store.get_project(
                    source_project_id)["directory"]).resolve()
            except Exception:  # noqa: BLE001
                source_root = None
        project_root = Path(project_dir).resolve()
        copied = 0
        total = 0
        missing: list[str] = []
        for item in files:
            if not isinstance(item, dict):
                continue
            relative = str(item.get("path") or "").replace("\\", "/").lstrip("/")
            pure = PurePosixPath(relative)
            if not relative or pure.is_absolute() or any(
                    part in ("..", "") for part in pure.parts):
                raise TemplateError(f"unsafe template asset path: {relative!r}")
            candidates = []
            if source_root is not None:
                candidates.append(source_root / relative)
            candidates.extend([Path(USB_ROOT) / relative,
                               Path(ASSETS_ROOT) / relative])
            source = next((candidate for candidate in candidates
                           if candidate.is_file()), None)
            if source is None:
                missing.append(relative)
                continue
            data = source.read_bytes()
            expected = str(item.get("sha256") or "")
            if expected and _hash_bytes(data) != expected:
                raise TemplateError(
                    f"template asset payload hash mismatch: {relative}")
            destination = (project_root / relative).resolve()
            if destination != project_root and project_root not in destination.parents:
                raise TemplateError(f"unsafe template asset path: {relative!r}")
            destination.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(source, destination)
            copied += 1
            total += len(data)
        if missing:
            raise TemplateError(
                "template asset payload is missing: " + ", ".join(missing[:5]))
        return {"copied": copied, "bytes": total, "missing": [],
                "complete": True}

    def create_project(self, blueprint_store, template_id: str, version: str,
                       payload: dict, post_create=None) -> dict:
        name = (payload.get("name") or "").strip()
        if not name:
            raise TemplateError("project name is required")
        row = self._version_row(template_id, version)
        if row["status"] not in ("approved", "published"):
            raise TemplateError("only approved or published templates can create a project")
        manifest = self._load_manifest(row)
        report = blueprint.validate_template(manifest)
        if not report.ok:
            raise TemplateError("template manifest is invalid: " + "; ".join(
                i.message for i in report.errors[:3]
            ))
        kit = self.kit_path(template_id, version)
        if _hash_bytes(kit.read_bytes()) != manifest.get("kit", {}).get("sha256"):
            raise TemplateError("template kit checksum does not match the manifest")

        with zipfile.ZipFile(kit) as zf:
            try:
                blueprint_bytes = zf.read("blueprint.json")
            except KeyError as exc:
                raise TemplateError("template kit has no blueprint.json") from exc
            try:
                document = json.loads(blueprint_bytes.decode("utf-8"))
            except json.JSONDecodeError as exc:
                raise TemplateError("template blueprint is not valid JSON") from exc
            self._validate_kit_entries(zf, Path("."))

        document = copy.deepcopy(document)
        generated_ids = {
            g.get("id") for g in (document.get("generated_assets") or []) if isinstance(g, dict)
        }
        document["generated_assets"] = []
        document.setdefault("assets", {})
        document["assets"]["generated"] = []
        for feature in ((document.get("game") or {}).get("features") or []):
            if isinstance(feature, dict) and feature.get("asset_ids"):
                feature["asset_ids"] = [a for a in feature["asset_ids"] if a not in generated_ids]
        for level in (((document.get("game") or {}).get("world") or {}).get("levels") or []):
            if isinstance(level, dict) and level.get("asset_ids"):
                level["asset_ids"] = [a for a in level["asset_ids"] if a not in generated_ids]
        for asset in (document["assets"].get("selected") or []):
            if isinstance(asset, dict):
                provenance = asset.get("provenance")
                if isinstance(provenance, dict) and provenance.get("generated_asset_id") in generated_ids:
                    asset.pop("provenance", None)

        document["revision"] = 1
        document["parent_revision"] = None
        document["status"] = "draft"
        document["created_at"] = _utcnow()
        document["updated_at"] = _utcnow()
        document["approved_at"] = None
        document["approved_by"] = None
        document.setdefault("identity", {})["name"] = name
        document["releases"] = []
        document["reports"] = []
        document.pop("template", None)
        document["x-template-source"] = {
            "template_id": template_id,
            "version": version,
            "status": row["status"],
            "source_project_id": (manifest.get("provenance") or {}).get("project_id"),
        }
        document.setdefault("production", {})["completeness"] = {
            "audit_id": None, "status": "not_run", "accepted_gap_ids": []
        }
        for feature in ((document.get("game") or {}).get("features") or []):
            if isinstance(feature, dict):
                feature["status"] = "planned"
        for milestone in ((document.get("production") or {}).get("milestones") or []):
            if isinstance(milestone, dict):
                milestone["status"] = "planned"
        for test in ((document.get("production") or {}).get("tests") or []):
            if isinstance(test, dict):
                test["status"] = "planned"

        engine_manifest = manifest.get("engine") or {}
        engine_doc = document.setdefault("engine", {})
        for key in ("name", "version", "render_pipeline", "language", "adapter_version", "toolchain"):
            if engine_manifest.get(key):
                engine_doc[key] = engine_manifest[key]

        validation = blueprint.validate_blueprint(document)
        if not validation.ok:
            raise TemplateError("template blueprint cannot start a project: " + "; ".join(
                f"{i.rule} {i.path} {i.message}" for i in validation.errors[:5]
            ))

        project = blueprint_store.create_project(
            name, document,
            directory=payload.get("directory") or None,
            template_id=template_id,
            template_version=version,
        )
        project_dir = Path(project["directory"])
        with zipfile.ZipFile(kit) as zf:
            extracted = self._extract_kit(zf, project_dir)
        asset_payload = self._materialise_asset_payload(
            blueprint_store, project_dir, manifest)
        post_create_result = None
        if post_create is not None:
            try:
                post_create_result = post_create(project)
            except Exception as exc:  # noqa: BLE001
                post_create_result = {"ok": False, "error": str(exc)}
        return {
            "project": project,
            "template_id": template_id,
            "template_version": version,
            "extracted_files": extracted,
            "asset_payload": asset_payload,
            "post_create": post_create_result,
        }

    # -- lifecycle ---------------------------------------------------------
    def _version_row(self, template_id: str, version: str) -> dict:
        conn = self._conn()
        try:
            row = conn.execute(
                "SELECT * FROM template_versions WHERE template_id = ? AND version = ?",
                (template_id, version),
            ).fetchone()
        finally:
            conn.close()
        if not row:
            raise KeyError(f"{template_id}/{version}")
        return dict(row)

    def _load_manifest(self, row: dict) -> dict:
        path = Path(row["manifest_path"])
        if not path.exists():
            raise FileNotFoundError(str(path))
        with path.open("r", encoding="utf-8") as fh:
            return json.load(fh)

    def _write_manifest(self, row: dict, manifest: dict) -> None:
        path = Path(row["manifest_path"])
        path.write_bytes(_json_bytes(manifest))
        self._write_checksums(path.parent)

    def approve(self, blueprint_store, template_id: str, version: str, approved_by: str) -> dict:
        if not approved_by:
            raise TemplateError("approved_by is required")
        row = self._version_row(template_id, version)
        if row["status"] != "candidate":
            raise TemplateError(f"template version is {row['status']}; only candidates can be approved")
        self._check_stored_revision(blueprint_store, row["project_id"], row["blueprint_revision"],
                                    for_publish=False)
        manifest = self._load_manifest(row)
        manifest["status"] = "approved"
        manifest["updated_at"] = _utcnow()
        report = blueprint.validate_template(manifest)
        if not report.ok:
            raise TemplateError("manifest is invalid: " + "; ".join(i.message for i in report.errors[:3]))
        self._write_manifest(row, manifest)
        now = _utcnow()
        conn = self._conn()
        try:
            conn.execute(
                """UPDATE template_versions
                   SET status = 'approved', approved_at = ?, approved_by = ?
                   WHERE template_id = ? AND version = ?""",
                (now, approved_by, template_id, version),
            )
            conn.execute(
                """UPDATE templates SET status = 'approved', updated_at = ? WHERE id = ?""",
                (now, template_id),
            )
            conn.commit()
        finally:
            conn.close()
        return self.get_template(template_id)

    def publish(self, blueprint_store, template_id: str, version: str, published_by: str) -> dict:
        if not published_by:
            raise TemplateError("published_by is required")
        row = self._version_row(template_id, version)
        if row["status"] != "approved":
            raise TemplateError(f"template version is {row['status']}; only approved versions can be published")
        self._check_stored_revision(blueprint_store, row["project_id"], row["blueprint_revision"],
                                    for_publish=True)
        manifest = self._load_manifest(row)
        kinds = {p.get("kind") for p in manifest.get("previews") or [] if isinstance(p, dict)}
        if "image" not in kinds or "video" not in kinds:
            raise TemplateError("published template needs image and video previews")
        manifest["status"] = "published"
        manifest["published_at"] = _utcnow()
        manifest["updated_at"] = manifest["published_at"]
        report = blueprint.validate_template(manifest)
        if not report.ok:
            raise TemplateError("manifest is invalid: " + "; ".join(i.message for i in report.errors[:3]))
        self._write_manifest(row, manifest)
        now = _utcnow()
        conn = self._conn()
        try:
            conn.execute(
                """UPDATE template_versions
                   SET status = 'published', published_at = ?, published_by = ?
                   WHERE template_id = ? AND version = ?""",
                (now, published_by, template_id, version),
            )
            conn.execute(
                """UPDATE templates
                   SET status = 'published', current_version = ?, updated_at = ?
                   WHERE id = ?""",
                (version, now, template_id),
            )
            conn.commit()
        finally:
            conn.close()
        return self.get_template(template_id)

    def deprecate(self, template_id: str, version: str) -> dict:
        row = self._version_row(template_id, version)
        now = _utcnow()
        if row["status"] != "published":
            manifest = self._load_manifest(row)
            manifest["status"] = "deprecated"
            manifest["updated_at"] = now
            self._write_manifest(row, manifest)
        conn = self._conn()
        try:
            current = conn.execute(
                "SELECT current_version, status FROM templates WHERE id = ?",
                (template_id,),
            ).fetchone()
            conn.execute(
                "UPDATE template_versions SET status = 'deprecated' WHERE template_id = ? AND version = ?",
                (template_id, version),
            )
            if current is not None and current["current_version"] == version:
                replacement = conn.execute(
                    """SELECT version, status FROM template_versions
                       WHERE template_id = ? AND version <> ?
                         AND status IN ('published', 'approved')
                       ORDER BY CASE status WHEN 'published' THEN 0 ELSE 1 END,
                                created_at DESC
                       LIMIT 1""",
                    (template_id, version),
                ).fetchone()
                if replacement is not None:
                    current_version = replacement["version"]
                    status = replacement["status"]
                else:
                    current_version = version
                    status = "deprecated"
            else:
                current_version = (current["current_version"]
                                   if current is not None else version)
                status = current["status"] if current is not None else "deprecated"
            conn.execute(
                "UPDATE templates SET status = ?, current_version = ?, updated_at = ? WHERE id = ?",
                (status, current_version, now, template_id),
            )
            conn.commit()
        finally:
            conn.close()
        return self.get_template(template_id)

    # -- reads -------------------------------------------------------------
    def list_templates(self) -> list[dict]:
        conn = self._conn()
        try:
            rows = conn.execute("SELECT * FROM templates ORDER BY updated_at DESC").fetchall()
        finally:
            conn.close()
        out = []
        for row in rows:
            item = dict(row)
            version = item.get("current_version")
            if version:
                try:
                    vrow = self._version_row(item["id"], version)
                    item["kit_path"] = vrow["kit_path"]
                    item["manifest_path"] = vrow["manifest_path"]
                    item["preview_path"] = vrow["preview_path"]
                except KeyError:
                    pass
            out.append(item)
        return out

    def get_template(self, template_id: str) -> dict:
        conn = self._conn()
        try:
            row = conn.execute("SELECT * FROM templates WHERE id = ?", (template_id,)).fetchone()
            versions = conn.execute(
                "SELECT * FROM template_versions WHERE template_id = ? ORDER BY created_at DESC",
                (template_id,),
            ).fetchall()
        finally:
            conn.close()
        if not row:
            raise KeyError(template_id)
        item = dict(row)
        item["versions"] = [dict(v) for v in versions]
        current = item.get("current_version")
        if current:
            try:
                item["manifest"] = self.get_version(template_id, current)
            except KeyError:
                item["manifest"] = None
        return item

    def get_version(self, template_id: str, version: str) -> dict:
        row = self._version_row(template_id, version)
        return self._load_manifest(row)

    def kit_path(self, template_id: str, version: str) -> Path:
        row = self._version_row(template_id, version)
        path = Path(row["kit_path"])
        if not path.exists():
            raise FileNotFoundError(str(path))
        return path

    def preview_path(self, template_id: str, version: str) -> Path:
        row = self._version_row(template_id, version)
        if not row["preview_path"]:
            raise KeyError("no preview")
        path = Path(row["preview_path"])
        if not path.exists():
            raise FileNotFoundError(str(path))
        return path
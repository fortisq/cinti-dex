"""
Cinti DEX - release packaging, release gate, and final reports.

Storage:

    projects/<project>/releases/<version>/
        release.json
        README.md
        SHA256SUMS
        release_gate.json
        <platform>/<artifact>

    projects/<project>/reports/<version>/
        REPORT.html
        REPORT.pdf
        stats.json
        media/

A release can be published only when the generated release gate is green.
"""

from __future__ import annotations

import hashlib
import html
import json
import os
import re
import shutil
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from config import ASSETS_ROOT
import database
import assembly
import geometry_scan
import visual_regression
import clean_build
import godot_clean
import unreal_clean
import bevy_clean
import artifact_smoke
import wsl_clean
import wsl_unity_build
import docker_clean
import design
import skill_prefs
import smoke_contract

SEMVER_RE = re.compile(r"^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)(?:-[0-9A-Za-z.-]+)?(?:\+[0-9A-Za-z.-]+)?$")
PLATFORMS = {"windows", "linux", "macos", "webgl", "android", "ios"}
STATUSES = {"draft", "qa", "approved", "published", "archived"}


class ReleaseError(ValueError):
    pass


from dex_util import utcnow as _utcnow
import dex_util

def _hash_file(path: Path) -> str:
    return dex_util.hash_file(path)


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, indent=2, ensure_ascii=False) + "\n").encode("utf-8")


def _resolve(path: str, project_dir: Path) -> Path:
    candidate = Path(path)
    if not candidate.is_absolute():
        candidate = project_dir / candidate
    resolved = candidate.resolve()
    roots = [project_dir.resolve(),
             Path(__file__).resolve().parent.parent.resolve(),
             Path(ASSETS_ROOT).resolve()]
    if not any(root == resolved or root in resolved.parents for root in roots):
        raise ReleaseError("path must live under the project or DEX workspace")
    if not resolved.exists() or not resolved.is_file():
        raise ReleaseError(f"file not found: {path}")
    return resolved


def _copy_into(source: Path, destination: Path) -> None:
    destination.parent.mkdir(parents=True, exist_ok=True)
    if source.resolve() == destination.resolve():
        return
    temp = destination.with_suffix(destination.suffix + ".tmp")
    shutil.copy2(source, temp)
    os.replace(temp, destination)


def _live_test_record(project_dir: Path) -> dict | None:
    """Latest successful live playtest, if the project has one."""
    path = project_dir / "live-tests" / "latest.json"
    if not path.is_file():
        return None
    try:
        record = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None
    if not isinstance(record, dict) or record.get("error"):
        return None
    if not record.get("run_id"):
        return None
    record["_path"] = str(path)
    return record


def _attach_live_test_media(media: list[dict], record: dict) -> None:
    """Attach the recording, OBS frame, and run JSON once, without duplicates."""
    kinds = {item.get("kind") for item in media if isinstance(item, dict)}
    run_id = record.get("run_id")
    policy = record.get("policy") or "scripted"
    video = record.get("video") or {}
    video_path = Path(video.get("path") or "")
    if video_path.is_file() and "recording" not in kinds:
        media.append({
            "kind": "recording",
            "path": str(video_path),
            "caption": (f"Live playtest {run_id} ({policy}): "
                        f"{video.get('duration_seconds') or record.get('duration_seconds')}s, "
                        f"{len(record.get('actions') or [])} actions, "
                        f"{video.get('video_tracks', 0)} video + {video.get('audio_tracks', 0)} audio track(s)"),
        })
    capture = (record.get("obs") or {}).get("capture") or {}
    capture_path = Path(capture.get("path") or "")
    if capture_path.is_file() and "playtest_still" not in kinds:
        media.append({
            "kind": "playtest_still",
            "path": str(capture_path),
            "caption": (f"OBS capture check {run_id}: mean {capture.get('mean')} "
                        f"std {capture.get('stddev')} "
                        f"({'BLACK' if capture.get('black') else 'FLAT' if capture.get('flat') else 'not black'})"),
        })
    record_path = Path(record.get("_path") or "")
    if record_path.name == "latest.json" and run_id:
        candidate = record_path.parent / str(run_id) / "live-test.json"
        if candidate.is_file():
            record_path = candidate
    if record_path.is_file() and "evidence" not in kinds:
        media.append({
            "kind": "evidence",
            "path": str(record_path),
            "caption": f"Live playtest run record {run_id} (actions, stills, OBS)",
        })


def _pdf_escape(text: str) -> str:
    text = text.encode("ascii", "replace").decode("ascii")
    return text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def _wrap(text: str, width: int = 96) -> list[str]:
    words = text.split()
    lines: list[str] = []
    current = ""
    for word in words:
        if not current:
            current = word
        elif len(current) + 1 + len(word) <= width:
            current += " " + word
        else:
            lines.append(current)
            current = word
    if current:
        lines.append(current)
    return lines or [""]


def _make_pdf(title: str, lines: list[str]) -> bytes:
    """Small dependency-free PDF with Helvetica text and multi-page flow."""
    wrapped: list[str] = [title, ""]
    for line in lines:
        wrapped.extend(_wrap(str(line)))
    per_page = 56
    chunks = [wrapped[i:i + per_page] for i in range(0, len(wrapped), per_page)] or [[""]]

    objects: list[bytes] = []

    def add(body: bytes) -> int:
        objects.append(body)
        return len(objects)

    # Reserve catalog/pages/font objects first.
    catalog_id = add(b"")       # 1
    pages_id = add(b"")         # 2
    font_id = add(b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>")  # 3
    page_ids = []
    for chunk in chunks:
        page_id = len(objects) + 1
        content_id = page_id + 1
        page_ids.append(page_id)
        stream_lines = ["BT", "/F1 10 Tf", "50 760 Td", "13 TL"]
        for line in chunk:
            stream_lines.append(f"({_pdf_escape(line)}) Tj")
            stream_lines.append("T*")
        stream_lines.append("ET")
        stream = "\n".join(stream_lines).encode("ascii", "replace")
        objects.append(
            f"<< /Type /Page /Parent {pages_id} 0 R /MediaBox [0 0 612 792] "
            f"/Resources << /Font << /F1 {font_id} 0 R >> >> /Contents {content_id} 0 R >>".encode()
        )
        objects.append(
            b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream"
        )
    kids = " ".join(f"{pid} 0 R" for pid in page_ids)
    objects[catalog_id - 1] = f"<< /Type /Catalog /Pages {pages_id} 0 R >>".encode()
    objects[pages_id - 1] = f"<< /Type /Pages /Kids [{kids}] /Count {len(page_ids)} >>".encode()

    out = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, body in enumerate(objects, start=1):
        offsets.append(len(out))
        out.extend(f"{index} 0 obj\n".encode())
        out.extend(body)
        out.extend(b"\nendobj\n")
    xref = len(out)
    count = len(objects) + 1
    out.extend(f"xref\n0 {count}\n".encode())
    out.extend(b"0000000000 65535 f \n")
    for offset in offsets[1:]:
        out.extend(f"{offset:010d} 00000 n \n".encode())
    out.extend(f"trailer\n<< /Size {count} /Root {catalog_id} 0 R >>\n".encode())
    out.extend(f"startxref\n{xref}\n%%EOF\n".encode())
    return bytes(out)


def _e(value: Any) -> str:
    return html.escape("" if value is None else str(value))


class ReleaseStore:
    def __init__(self, db_path: str | Path | None = None):
        self.db_path = db_path
        database.init_game_tables(db_path)

    def _conn(self):
        return database.get_conn(self.db_path)

    def _project(self, blueprint_store, project_id: str) -> dict:
        project = blueprint_store.get_project(project_id)
        if not project.get("blueprint"):
            raise ReleaseError("project has no blueprint")
        return project

    def _release_row(self, project_id: str, version: str):
        conn = self._conn()
        try:
            return conn.execute(
                "SELECT * FROM releases WHERE project_id = ? AND version = ?",
                (project_id, version),
            ).fetchone()
        finally:
            conn.close()

    def _release_dir(self, project: dict, version: str) -> Path:
        return Path(project["directory"]) / "releases" / version

    def _report_dir(self, project: dict, version: str) -> Path:
        return Path(project["directory"]) / "reports" / version

    # -- creation ----------------------------------------------------------
    def create_release(self, blueprint_store, project_id: str, payload: dict) -> dict:
        project = self._project(blueprint_store, project_id)
        assembly.assert_ready(project.get("blueprint"))
        version = (payload.get("version") or "").strip()
        if not SEMVER_RE.match(version):
            raise ReleaseError("version must be semver, e.g. 0.1.0")
        if self._release_row(project_id, version):
            raise ReleaseError(f"release {version} already exists")
        platforms = payload.get("platforms") or []
        if not platforms or any(p not in PLATFORMS for p in platforms):
            raise ReleaseError("platforms must be a non-empty subset of " + ", ".join(sorted(PLATFORMS)))
        artifacts_in = payload.get("artifacts") or []
        if not artifacts_in:
            raise ReleaseError("at least one artifact is required")

        project_dir = Path(project["directory"])
        release_dir = self._release_dir(project, version)
        artifacts = []
        for item in artifacts_in:
            if not isinstance(item, dict):
                raise ReleaseError("artifact entries must be objects")
            platform = item.get("platform")
            if platform not in platforms:
                raise ReleaseError(f"artifact platform '{platform}' is not listed in platforms")
            source = _resolve(item.get("path") or "", project_dir)
            destination = release_dir / platform / source.name
            _copy_into(source, destination)
            artifacts.append({
                "platform": platform,
                "path": str(destination),
                "filename": source.name,
                "bytes": destination.stat().st_size,
                "sha256": _hash_file(destination),
            })

        known_issues = payload.get("known_issues") or []
        requirements = payload.get("system_requirements") or ""
        notes = payload.get("release_notes") or ""
        media = list(payload.get("media") or [])
        if not any(isinstance(item, dict) and item.get("kind") == "screenshot" for item in media):
            screenshot_dir = project_dir / "screenshots"
            if "webgl" in platforms:
                shots = sorted(screenshot_dir.glob("webgl-*.png"),
                               key=lambda path: path.stat().st_mtime)
            else:
                shots = sorted(
                    (path for path in screenshot_dir.glob("*.png")
                     if not path.name.startswith("webgl-")),
                    key=lambda path: path.stat().st_mtime,
                )
            if not shots:
                shots = sorted(screenshot_dir.glob("*.png"),
                               key=lambda path: path.stat().st_mtime)
            if shots:
                media.append({
                    "kind": "screenshot",
                    "path": str(shots[-1]),
                    "caption": "Headless capture (auto-attached from the latest Unity screenshot)",
                })
        live_record = _live_test_record(project_dir)
        if live_record:
            _attach_live_test_media(media, live_record)
        release = {
            "id": f"REL-{project_id}-{version}",
            "project_id": project_id,
            "version": version,
            "status": "draft",
            "platforms": platforms,
            "artifacts": artifacts,
            "media": media,
            "known_issues": known_issues,
            "system_requirements": requirements,
            "release_notes": notes,
            "created_at": _utcnow(),
            "updated_at": _utcnow(),
        }
        release_dir.mkdir(parents=True, exist_ok=True)
        (release_dir / "release.json").write_bytes(_json_bytes(release))
        (release_dir / "README.md").write_text(
            f"# {project['name']} {version}\n\n"
            f"{notes}\n\n## Platforms\n" + "\n".join(f"- {p}" for p in platforms) +
            "\n\n## Known issues\n" + ("\n".join(f"- {i}" for i in known_issues) if known_issues else "None") +
            "\n\n## System requirements\n" + (requirements or "Not recorded.") + "\n",
            encoding="utf-8",
        )
        self._write_checksums(release_dir, artifacts)
        conn = self._conn()
        try:
            conn.execute(
                """INSERT INTO releases
                   (project_id, version, release_id, status, platforms_json,
                    artifacts_json, media_json, known_issues_json,
                    system_requirements, release_notes, release_notes_path,
                    checksums_path, created_at, updated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
                (
                    project_id, version, release["id"], "draft",
                    json.dumps(platforms), json.dumps(artifacts),
                    json.dumps(release["media"]), json.dumps(known_issues),
                    requirements, notes, str(release_dir / "README.md"),
                    str(release_dir / "SHA256SUMS"),
                    release["created_at"], release["updated_at"],
                ),
            )
            conn.commit()
        finally:
            conn.close()
        return self.get_release(project_id, version)

    def _write_checksums(self, release_dir: Path, artifacts: list[dict]) -> None:
        lines = [f"{a['sha256']}  {Path(a['path']).relative_to(release_dir).as_posix()}" for a in artifacts]
        (release_dir / "SHA256SUMS").write_text("\n".join(lines) + "\n", encoding="utf-8")

    # -- gate --------------------------------------------------------------
    def run_gate(self, blueprint_store, project_id: str, version: str) -> dict:
        project = self._project(blueprint_store, project_id)
        row = self._release_row(project_id, version)
        if not row:
            raise KeyError(f"{project_id}/{version}")
        document = project["blueprint"]
        release_dir = self._release_dir(project, version)
        artifacts = json.loads(row["artifacts_json"] or "[]")
        checks = []

        def check(cid, title, ok, message, severity="blocking", details=None):
            checks.append({"id": cid, "title": title,
                           "status": "pass" if ok else "fail",
                           "severity": severity, "message": "ok" if ok else message,
                           "details": list(details or [])})

        check("RG-001", "Current revision approved",
              project.get("revision_status") == "approved",
              f"revision status is {project.get('revision_status')}")
        audit = project.get("audit") or {}
        gate = audit.get("gate") or {}
        check("RG-002", "Completeness audit allows publication",
              audit.get("status") in ("green", "amber") and gate.get("can_publish_template") is True,
              f"audit {audit.get('status')} / can_publish {gate.get('can_publish_template')}")
        assembly_plan = document.get("assembly") if isinstance(document.get("assembly"), dict) else None
        if assembly_plan:
            assembly_blockers = [item for item in (assembly_plan.get("blockers") or [])
                                 if isinstance(item, dict)]
            check("RG-021", "Gameplay assembly modules are available",
                  assembly_plan.get("status") == "ready" and not assembly_blockers,
                  "; ".join(f"{item.get('capability_id')}: {item.get('reason')}"
                            for item in assembly_blockers[:4])
                  or "assembly status is blocked")
        tests = (document.get("production") or {}).get("tests") or []
        gate_tests = [t for t in tests if isinstance(t, dict) and t.get("type") == "release_gate"]
        check("RG-003", "Release gate test passing",
              bool(gate_tests) and all(t.get("status") == "passing" for t in gate_tests),
              "no passing release_gate test")
        check("RG-004", "All tests passing",
              bool(tests) and all(t.get("status") == "passing" for t in tests),
              "one or more tests are not passing")
        build_tests = [t for t in tests if isinstance(t, dict) and t.get("type") == "build"]
        check("RG-005", "Build evidence passing",
              bool(build_tests) and all(t.get("status") == "passing" for t in build_tests),
              "no passing build test", severity="warning")
        selected = (document.get("assets") or {}).get("selected") or []
        generated = document.get("generated_assets") or []
        check("RG-006", "No placeholder assets",
              not any(isinstance(a, dict) and a.get("placeholder") for a in selected) and
              not any(isinstance(g, dict) and g.get("placeholder") for g in generated),
              "placeholder asset remains")
        check("RG-007", "Generated assets approved",
              all(isinstance(g, dict) and g.get("status") == "approved" for g in generated),
              "unapproved generated asset present")

        artifact_ok = bool(artifacts)
        artifact_message = "no artifacts"
        for artifact in artifacts:
            path = Path(artifact.get("path") or "")
            if not path.exists():
                artifact_ok = False
                artifact_message = f"missing artifact: {path}"
                break
            if _hash_file(path) != artifact.get("sha256"):
                artifact_ok = False
                artifact_message = f"checksum mismatch: {path.name}"
                break
        check("RG-008", "Artifacts exist and checksums match", artifact_ok, artifact_message)

        checksums_path = Path(row["checksums_path"] or "")
        check("RG-009", "Checksums file present",
              checksums_path.exists() and checksums_path.stat().st_size > 0,
              "SHA256SUMS missing")

        report_row = self._report_row(project_id, version)
        if not report_row:
            self.generate_report(blueprint_store, project_id, version)
            report_row = self._report_row(project_id, version)
        report_ok = bool(report_row) and Path(report_row["html_path"]).exists() and Path(report_row["pdf_path"]).exists()
        check("RG-010", "Final report generated", report_ok,
              "REPORT.html and REPORT.pdf must exist before publishing")

        scan = geometry_scan.scan_project(Path(project["directory"]), document)
        check("RG-011", "No primitive stand-ins or prototype markers in engine source",
              scan["status"] == "pass",
              f"{scan['blocking']} blocking finding(s) in engine source")

        media = json.loads(row["media_json"] or "[]")
        adapter_marker = Path(project["directory"]) / "unity-adapter.json"
        godot_marker = Path(project["directory"]) / "godot-adapter.json"
        unreal_marker = Path(project["directory"]) / "unreal-adapter.json"
        bevy_marker = Path(project["directory"]) / "bevy-adapter.json"
        engine_markers = (
            ("unity", adapter_marker, "Unity"),
            ("godot", godot_marker, "Godot"),
            ("unreal", unreal_marker, "Unreal"),
            ("bevy", bevy_marker, "Bevy"),
        )
        engine_name = ""
        engine_label = ""
        first_marker = None
        for name, marker_path, label in engine_markers:
            if marker_path.exists():
                engine_name, engine_label, first_marker = name, label, marker_path
                break

        screenshots = [
            item for item in media
            if isinstance(item, dict) and item.get("kind") == "screenshot"
        ]
        screenshots_ok = bool(screenshots)
        for item in screenshots:
            try:
                resolved = _resolve(item.get("path") or "", Path(project["directory"]))
            except Exception:  # noqa: BLE001
                screenshots_ok = False
                break
            if not resolved.exists() or resolved.stat().st_size == 0:
                screenshots_ok = False
                break
        if engine_name and engine_name != "unity":
            try:
                status_doc = json.loads(first_marker.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                status_doc = {}
            last_shot = status_doc.get("last_screenshot") or {}
            shot_path = Path(last_shot.get("screenshot_path") or "")
            if not (last_shot.get("ok") and shot_path.exists()
                    and shot_path.stat().st_size > 0):
                screenshots_ok = False
        check("RG-012", "Headless screenshot evidence captured",
              screenshots_ok if engine_name else True,
              f"{engine_label} project has no rendered screenshot evidence"
              if engine_name else "no engine adapter in this project")

        if engine_name:
            context = visual_regression.reference_context(project["directory"])
            reference = context["reference"]
            shot = visual_regression.latest_screenshot(
                project["directory"], include_webgl=context["include_webgl"],
                prefix=context["screenshot_prefix"] or None)
            visual_ok = False
            visual_message = f"no approved reference or latest {engine_label} screenshot"
            if reference.exists() and shot is not None:
                try:
                    comparison = visual_regression.compare_with_settings(
                        project["directory"], reference, shot,
                        diff_path=Path(project["directory"]) / "references" / "diff.png",
                    )
                    visual_ok = comparison["status"] == "pass"
                    visual_message = (
                        f"mean diff {comparison['mean_abs_diff']} / "
                        f"changed {comparison['changed_pixels_pct']}%"
                    )
                except visual_regression.VisualRegressionError as exc:
                    visual_message = str(exc)
            check("RG-013", "Visual regression against approved reference",
                  visual_ok, visual_message)
        else:
            check("RG-013", "Visual regression against approved reference",
                  True, "no engine adapter in this project")

        project_dir = Path(project["directory"])
        webgl_index = project_dir / "Builds" / "WebGL" / "index.html"
        webgl_archive = any((project_dir / "Builds").glob("*-webgl.zip"))
        if webgl_index.exists() or webgl_archive:
            smoke_path = project_dir / "webgl" / "smoke.json"
            smoke_ok = False
            smoke_message = "no WebGL browser smoke result"
            if smoke_path.exists():
                try:
                    smoke = json.loads(smoke_path.read_text(encoding="utf-8"))
                    shot = Path(smoke.get("screenshot_path") or "")
                    input_ok = bool((smoke.get("input") or {}).get("ok"))
                    passed = int(smoke.get("browsers_passed") or 0)
                    required = int(smoke.get("browsers_required") or 0)
                    matrix_ok = passed >= 2 and passed == required
                    smoke_ok = (bool(smoke.get("ok")) and shot.exists()
                                and shot.stat().st_size > 0 and input_ok and matrix_ok)
                    input_data = smoke.get("input") or {}
                    smoke_message = (
                        f"browsers={passed}/{required} input={input_ok} "
                        f"moved={input_data.get('moved_distance')} "
                        f"enemy {input_data.get('enemy_health_before')}->"
                        f"{input_data.get('enemy_health_after')} "
                        f"title={smoke.get('title')}"
                    )
                except (OSError, json.JSONDecodeError) as exc:
                    smoke_message = f"smoke result unreadable: {exc}"
            check("RG-014", "WebGL browser smoke test passing", smoke_ok, smoke_message)
        else:
            check("RG-014", "WebGL browser smoke test passing", True,
                  "no WebGL build in this project")

        if adapter_marker.exists():
            platform_list = json.loads(row["platforms_json"] or "[]")
            required_targets = sorted(set(platform_list) & clean_build.TARGETS)
            failures = []
            details = []
            if not required_targets:
                failures.append("no build target in release platforms")
            for target in required_targets:
                record = clean_build.latest_record(project_dir, target)
                if not record:
                    failures.append(f"{target}: no clean-build record")
                    continue
                artifact = Path((record.get("artifact") or {}).get("path") or "")
                pre_existing = record.get("pre_existing") or {}
                ok = (
                    bool(record.get("ok"))
                    and bool(record.get("clean_start"))
                    and pre_existing.get("library") is False
                    and artifact.exists()
                    and artifact.stat().st_size > 0
                )
                details.append(
                    f"{target}:{'pass' if ok else 'fail'} "
                    f"run={record.get('run_id')} clean={record.get('clean_start')} "
                    f"{record.get('duration_seconds')}s"
                )
                if not ok:
                    failures.append(f"{target}: clean record not passing")
            clean_ok = not failures
            clean_message = "; ".join(failures) if failures else "; ".join(details)
            check("RG-015", "Clean-machine build verification passing for every shipped platform",
                  clean_ok, clean_message, details=details)
        elif godot_marker.exists():
            platform_list = json.loads(row["platforms_json"] or "[]")
            required_targets = sorted(set(platform_list) & godot_clean.TARGETS)
            failures = []
            details = []
            if not required_targets:
                failures.append("no Godot build target in release platforms")
            for target in required_targets:
                record = godot_clean.latest_record(project_dir, target)
                if not record:
                    failures.append(f"{target}: no Godot clean-build record")
                    continue
                artifact = Path((record.get("artifact") or {}).get("path") or "")
                smoke = record.get("smoke") or {}
                report = smoke.get("report") or {}
                build = record.get("build") or {}
                passed = bool(
                    record.get("ok")
                    and record.get("clean_start")
                    and artifact.exists()
                    and artifact.stat().st_size > 0
                    and smoke.get("ok")
                    and smoke_contract.core_ok(report)
                    and int(build.get("imported_models") or 0) > 0
                    and int(report.get("animation_clips") or 0) > 0
                    and int(report.get("animated_rigs") or 0) > 0
                )
                details.append(
                    f"{target}:{'pass' if passed else 'fail'} "
                    f"run={record.get('run_id')} clean={record.get('clean_start')} "
                    f"models={build.get('imported_models')} "
                    f"textured={report.get('textured_surfaces')}/"
                    f"{report.get('surfaces')} clips={report.get('animation_clips')} "
                    f"{record.get('duration_seconds')}s"
                )
                if not passed:
                    failures.append(f"{target}: Godot clean-build record not passing")
            clean_ok = not failures
            clean_message = "; ".join(failures) if failures else "; ".join(details)
            check("RG-015", "Clean-machine build verification passing for every shipped platform",
                  clean_ok, clean_message, details=details)
        elif unreal_marker.exists():
            platform_list = json.loads(row["platforms_json"] or "[]")
            required_targets = sorted(set(platform_list) & unreal_clean.TARGETS)
            failures = []
            details = []
            if not required_targets:
                failures.append("no Unreal build target in release platforms")
            for target in required_targets:
                record = unreal_clean.latest_record(project_dir, target)
                if not record:
                    failures.append(f"{target}: no Unreal clean-build record")
                    continue
                artifact = Path((record.get("artifact") or {}).get("path") or "")
                smoke = record.get("smoke") or {}
                report = smoke.get("report") or {}
                build = record.get("build") or {}
                passed = bool(
                    record.get("ok")
                    and record.get("clean_start")
                    and artifact.exists()
                    and artifact.stat().st_size > 0
                    and smoke.get("ok")
                    and smoke_contract.core_ok(report)
                    and int(build.get("imported_models") or 0) > 0
                    and int(report.get("animation_clips") or 0) > 0
                )
                details.append(
                    f"{target}:{'pass' if passed else 'fail'} "
                    f"run={record.get('run_id')} clean={record.get('clean_start')} "
                    f"models={build.get('imported_models')} "
                    f"textured={report.get('textured_surfaces')}/"
                    f"{report.get('surfaces')} clips={report.get('animation_clips')} "
                    f"{record.get('duration_seconds')}s"
                )
                if not passed:
                    failures.append(f"{target}: Unreal clean-build record not passing")
            clean_ok = not failures
            clean_message = "; ".join(failures) if failures else "; ".join(details)
            check("RG-015", "Clean-machine build verification passing for every shipped platform",
                  clean_ok, clean_message, details=details)
        elif bevy_marker.exists():
            platform_list = json.loads(row["platforms_json"] or "[]")
            required_targets = sorted(set(platform_list) & bevy_clean.TARGETS)
            failures = []
            details = []
            if not required_targets:
                failures.append("no Bevy build target in release platforms")
            for target in required_targets:
                record = bevy_clean.latest_record(project_dir, target)
                if not record:
                    failures.append(f"{target}: no Bevy clean-build record")
                    continue
                artifact = Path((record.get("artifact") or {}).get("path") or "")
                smoke = record.get("smoke") or {}
                report = smoke.get("report") or {}
                imported = record.get("import") or {}
                counts = imported.get("counts") or {}
                passed = bool(
                    record.get("ok")
                    and record.get("clean_start")
                    and artifact.exists()
                    and artifact.stat().st_size > 0
                    and smoke.get("ok")
                    and int(counts.get("models") or 0) > 0
                    and int(counts.get("textures") or 0) > 0
                    and smoke_contract.core_ok(report)
                    and int(report.get("animation_clips") or 0) > 0
                    and int(report.get("animated_rigs") or 0) > 0
                )
                details.append(
                    f"{target}:{'pass' if passed else 'fail'} "
                    f"run={record.get('run_id')} clean={record.get('clean_start')} "
                    f"models={counts.get('models')} textures={counts.get('textures')} "
                    f"textured={report.get('textured_surfaces')}/"
                    f"{report.get('surfaces')} clips={report.get('animation_clips')} "
                    f"{record.get('duration_seconds')}s"
                )
                if not passed:
                    failures.append(f"{target}: Bevy clean-build record not passing")
            clean_ok = not failures
            clean_message = "; ".join(failures) if failures else "; ".join(details)
            check("RG-015", "Clean-machine build verification passing for every shipped platform",
                  clean_ok, clean_message, details=details)
        else:
            check("RG-015", "Clean-machine build verification passing for every shipped platform",
                  True, "not an imported Unity project")

        if adapter_marker.exists():
            platform_list = json.loads(row["platforms_json"] or "[]")
            required = sorted(set(platform_list) & {"windows", "linux", "macos"})
            failures = []
            details = []
            for platform in required:
                record = artifact_smoke.latest_record(project_dir, platform)
                if not record:
                    failures.append(f"{platform}: no executable smoke evidence")
                    continue
                result = record.get("result") or {}
                execution = result.get("execution")
                clean_record = clean_build.latest_record(project_dir, platform) or {}
                clean_sha = (clean_record.get("artifact") or {}).get("sha256")
                artifact_matches = bool(clean_sha) and record.get("artifact_sha256") == clean_sha
                if platform == "macos":
                    passed = (bool(record.get("ok")) and execution in ("runtime", "notarized")
                              and artifact_matches)
                else:
                    passed = (bool(record.get("ok")) and execution == "runtime"
                              and bool(result.get("initialized")) and artifact_matches)
                details.append(
                    f"{platform}:{'pass' if passed else 'fail'} run={record.get('run_id')} "
                    f"execution={execution} exit={result.get('exit_code')} "
                    f"matches_clean={artifact_matches}"
                )
                if not passed:
                    if clean_sha and not artifact_matches:
                        failures.append(
                            f"{platform}: smoke artifact does not match latest clean build"
                        )
                    else:
                        failures.append(f"{platform}: executable smoke did not pass")
            smoke_ok = not failures
            smoke_message = "; ".join(failures) if failures else "; ".join(details)
            check("RG-016", "Release executables smoke-tested on each shipped platform",
                  smoke_ok, smoke_message, details=details)
        elif godot_marker.exists():
            platform_list = json.loads(row["platforms_json"] or "[]")
            try:
                godot_status = json.loads(godot_marker.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                godot_status = {}
            required_targets = sorted(set(platform_list) & {"windows", "linux"})
            builds = godot_status.get("builds") or {}
            smokes = godot_status.get("smokes") or {}
            failures = []
            details = []
            if not required_targets:
                failures.append("no Godot executable target in release platforms")
            for target in required_targets:
                build = builds.get(target) or {}
                smoke = smokes.get(target) or (
                    godot_status.get("last_smoke") if target == "windows" else {}
                ) or {}
                report = smoke.get("report") or {}
                executable = Path(smoke.get("executable_path")
                                  or build.get("executable_path") or "")
                passed = bool(
                    build.get("ok")
                    and smoke.get("ok")
                    and executable.exists()
                    and report.get("engine") == "godot"
                    and smoke_contract.core_ok(report)
                )
                details.append(
                    f"{target}:{'pass' if passed else 'fail'} "
                    f"exit={smoke.get('exit_code')} "
                    f"models={report.get('models')} "
                    f"textured={report.get('textured_surfaces')}/"
                    f"{report.get('surfaces')} "
                    f"missing={report.get('missing_texture_surfaces')}"
                )
                if not passed:
                    failures.append(
                        f"{target}: Godot executable smoke evidence missing or incomplete"
                    )
            check("RG-016", "Release executables smoke-tested on each shipped platform",
                  not failures,
                  "; ".join(failures) if failures else "; ".join(details))
        elif unreal_marker.exists():
            platform_list = json.loads(row["platforms_json"] or "[]")
            try:
                unreal_status = json.loads(unreal_marker.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                unreal_status = {}
            build = (unreal_status.get("builds") or {}).get("windows") or {}
            smoke = unreal_status.get("last_smoke") or {}
            report = smoke.get("report") or {}
            executable = Path(smoke.get("executable_path") or "")
            passed = bool(
                "windows" in platform_list
                and build.get("ok")
                and smoke.get("ok")
                and executable.exists()
                and report.get("engine") == "unreal"
                and smoke_contract.core_ok(report)
                and (int(report.get("skeletal_mesh_components") or 0) == 0
                     or (int(report.get("animated_rigs") or 0)
                         >= int(report.get("skeletal_mesh_components") or 0)
                         and int(report.get("retargeted_animations") or 0) > 0))
            )
            message = (
                f"windows:{'pass' if passed else 'fail'} "
                f"exit={smoke.get('exit_code')} "
                f"models={report.get('models')} "
                f"textured={report.get('textured_surfaces')}/"
                f"{report.get('surfaces')} "
                f"missing={report.get('missing_texture_surfaces')}"
            )
            if not passed:
                message = "Unreal executable smoke evidence missing or incomplete; " + message
            check("RG-016", "Release executables smoke-tested on each shipped platform",
                  passed, message)
        elif bevy_marker.exists():
            platform_list = json.loads(row["platforms_json"] or "[]")
            try:
                bevy_status = json.loads(bevy_marker.read_text(encoding="utf-8"))
            except Exception:  # noqa: BLE001
                bevy_status = {}
            required_targets = sorted(set(platform_list) & bevy_clean.TARGETS)
            builds = bevy_status.get("builds") or {}
            smokes = bevy_status.get("smokes") or {}
            failures = []
            details = []
            if not required_targets:
                failures.append("no Bevy build target in release platforms")
            for target in required_targets:
                build = builds.get(target) or {}
                smoke = smokes.get(target) or (
                    bevy_status.get("last_smoke") if target == "windows" else {}
                ) or {}
                report = smoke.get("report") or {}
                executable = Path((build.get("executable_path") or ""))
                passed = bool(
                    build.get("ok")
                    and smoke.get("ok")
                    and executable.exists()
                    and report.get("engine") == "bevy"
                    and smoke_contract.core_ok(report)
                    and int(report.get("animation_clips") or 0) > 0
                    and int(report.get("animated_rigs") or 0) > 0
                )
                details.append(
                    f"{target}:{'pass' if passed else 'fail'} "
                    f"exit={smoke.get('exit_code')} "
                    f"models={report.get('models')} "
                    f"textured={report.get('textured_surfaces')}/"
                    f"{report.get('surfaces')} "
                    f"clips={report.get('animation_clips')} "
                    f"rigs={report.get('animated_rigs')}"
                )
                if not passed:
                    failures.append(
                        f"{target}: Bevy executable smoke evidence missing or incomplete"
                    )
            check("RG-016", "Release executables smoke-tested on each shipped platform",
                  not failures,
                  "; ".join(failures) if failures else "; ".join(details))
        else:
            check("RG-016", "Release executables smoke-tested on each shipped platform",
                  True, "not an imported Unity project")

        if adapter_marker.exists():
            platform_list = json.loads(row["platforms_json"] or "[]")
            if "linux" in platform_list:
                record = wsl_clean.latest_record(project_dir, "linux")
                clean_record = clean_build.latest_record(project_dir, "linux") or {}
                clean_sha = (clean_record.get("artifact") or {}).get("sha256")
                verification = (record or {}).get("verification") or {}
                matches = bool(clean_sha) and (record or {}).get("artifact_sha256") == clean_sha
                passed = bool(
                    record
                    and record.get("ok")
                    and verification.get("initialized")
                    and verification.get("automount_disabled")
                    and verification.get("ldd_ok")
                    and matches
                )
                message = (
                    f"run={(record or {}).get('run_id')} "
                    f"backend={(record or {}).get('backend')} "
                    f"initialized={verification.get('initialized')} "
                    f"ldd_ok={verification.get('ldd_ok')} "
                    f"automount_disabled={verification.get('automount_disabled')} "
                    f"matches_clean={matches}"
                )
                if not passed:
                    message = (
                        "Linux WSL clean-machine verification missing or not passing; "
                        + message
                    )
                check("RG-017", "Linux WSL clean-machine runtime verification", passed,
                      message)
            else:
                check("RG-017", "Linux WSL clean-machine runtime verification", True,
                      "no Linux build in this release")
        elif godot_marker.exists():
            platform_list = json.loads(row["platforms_json"] or "[]")
            if "linux" in platform_list:
                record = wsl_clean.latest_record(project_dir, "linux")
                clean_record = godot_clean.latest_record(project_dir, "linux") or {}
                clean_sha = (clean_record.get("artifact") or {}).get("sha256")
                verification = (record or {}).get("verification") or {}
                matches = bool(clean_sha) and (record or {}).get("artifact_sha256") == clean_sha
                passed = bool(
                    record
                    and record.get("ok")
                    and record.get("engine") == "godot"
                    and verification.get("initialized")
                    and verification.get("automount_disabled")
                    and verification.get("ldd_ok")
                    and matches
                    and smoke_contract.core_ok(verification)
                )
                message = (
                    f"run={(record or {}).get('run_id')} "
                    f"backend={(record or {}).get('backend')} "
                    f"initialized={verification.get('initialized')} "
                    f"ldd_ok={verification.get('ldd_ok')} "
                    f"automount_disabled={verification.get('automount_disabled')} "
                    f"textured={verification.get('textured_surfaces')} "
                    f"matches_clean={matches}"
                )
                if not passed:
                    message = ("Godot Linux WSL clean-machine verification missing or "
                               "not passing; " + message)
                check("RG-017", "Linux WSL clean-machine runtime verification", passed,
                      message)
            else:
                check("RG-017", "Linux WSL clean-machine runtime verification", True,
                      "no Linux build in this release")
        elif unreal_marker.exists():
            platform_list = json.loads(row["platforms_json"] or "[]")
            if "linux" in platform_list:
                check("RG-017", "Linux WSL clean-machine runtime verification", False,
                      "Unreal Linux runtime verification is not implemented yet")
            else:
                check("RG-017", "Linux WSL clean-machine runtime verification", True,
                      "no Linux build in this release")
        elif bevy_marker.exists():
            platform_list = json.loads(row["platforms_json"] or "[]")
            if "linux" in platform_list:
                record = wsl_clean.latest_record(project_dir, "linux")
                clean_record = bevy_clean.latest_record(project_dir, "linux") or {}
                clean_sha = (clean_record.get("artifact") or {}).get("sha256")
                verification = (record or {}).get("verification") or {}
                matches = bool(clean_sha) and (record or {}).get("artifact_sha256") == clean_sha
                passed = bool(
                    record
                    and record.get("ok")
                    and record.get("engine") == "bevy"
                    and verification.get("initialized")
                    and verification.get("automount_disabled")
                    and verification.get("ldd_ok")
                    and matches
                    and smoke_contract.core_ok(verification)
                    and int(verification.get("animation_clips") or 0) > 0
                    and int(verification.get("animated_rigs") or 0) > 0
                )
                message = (
                    f"run={(record or {}).get('run_id')} "
                    f"initialized={verification.get('initialized')} "
                    f"ldd_ok={verification.get('ldd_ok')} "
                    f"automount_disabled={verification.get('automount_disabled')} "
                    f"textured={verification.get('textured_surfaces')} "
                    f"clips={verification.get('animation_clips')} "
                    f"rigs={verification.get('animated_rigs')} "
                    f"matches_clean={matches}"
                )
                if not passed:
                    message = ("Bevy Linux WSL clean-machine verification missing or "
                               "not passing; " + message)
                check("RG-017", "Linux WSL clean-machine runtime verification", passed,
                      message)
            else:
                check("RG-017", "Linux WSL clean-machine runtime verification", True,
                      "no Linux build in this release")
        else:
            check("RG-017", "Linux WSL clean-machine runtime verification", True,
                  "not an imported Unity project")

        if adapter_marker.exists():
            platform_list = json.loads(row["platforms_json"] or "[]")
            if "linux" in platform_list:
                record = docker_clean.latest_record(project_dir, "linux")
                clean_record = clean_build.latest_record(project_dir, "linux") or {}
                clean_sha = (clean_record.get("artifact") or {}).get("sha256")
                verification = (record or {}).get("verification") or {}
                matches = bool(clean_sha) and (record or {}).get("artifact_sha256") == clean_sha
                passed = bool(
                    record
                    and record.get("ok")
                    and verification.get("initialized")
                    and verification.get("no_host_mount")
                    and verification.get("ldd_ok")
                    and str(verification.get("network_interfaces")) == "0"
                    and matches
                )
                message = (
                    f"run={(record or {}).get('run_id')} "
                    f"image={(record or {}).get('image_id')} "
                    f"initialized={verification.get('initialized')} "
                    f"ldd_ok={verification.get('ldd_ok')} "
                    f"no_host_mount={verification.get('no_host_mount')} "
                    f"network_interfaces={verification.get('network_interfaces')} "
                    f"matches_clean={matches}"
                )
                if not passed:
                    message = "Linux Docker clean-machine verification missing or not passing; " + message
                check("RG-018", "Linux Docker clean-machine runtime verification", passed,
                      message)
            else:
                check("RG-018", "Linux Docker clean-machine runtime verification", True,
                      "no Linux build in this release")
        elif godot_marker.exists():
            platform_list = json.loads(row["platforms_json"] or "[]")
            if "linux" in platform_list:
                record = docker_clean.latest_record(project_dir, "linux")
                clean_record = godot_clean.latest_record(project_dir, "linux") or {}
                clean_sha = (clean_record.get("artifact") or {}).get("sha256")
                verification = (record or {}).get("verification") or {}
                matches = bool(clean_sha) and (record or {}).get("artifact_sha256") == clean_sha
                passed = bool(
                    record
                    and record.get("ok")
                    and record.get("engine") == "godot"
                    and verification.get("initialized")
                    and verification.get("no_host_mount")
                    and verification.get("ldd_ok")
                    and str(verification.get("network_interfaces")) == "0"
                    and matches
                    and smoke_contract.core_ok(verification)
                )
                message = (
                    f"run={(record or {}).get('run_id')} "
                    f"image={(record or {}).get('image_id')} "
                    f"initialized={verification.get('initialized')} "
                    f"ldd_ok={verification.get('ldd_ok')} "
                    f"no_host_mount={verification.get('no_host_mount')} "
                    f"network={verification.get('network_interfaces')} "
                    f"textured={verification.get('textured_surfaces')} "
                    f"matches_clean={matches}"
                )
                if not passed:
                    message = ("Godot Docker runtime verification missing or not passing; "
                               + message)
                check("RG-018", "Linux Docker clean-machine runtime verification", passed,
                      message)
            else:
                check("RG-018", "Linux Docker clean-machine runtime verification", True,
                      "no Linux build in this release")
        elif unreal_marker.exists():
            platform_list = json.loads(row["platforms_json"] or "[]")
            if "linux" in platform_list:
                check("RG-018", "Linux Docker clean-machine runtime verification", False,
                      "Unreal Docker runtime verification is not implemented yet")
            else:
                check("RG-018", "Linux Docker clean-machine runtime verification", True,
                      "no Linux build in this release")
        elif bevy_marker.exists():
            platform_list = json.loads(row["platforms_json"] or "[]")
            if "linux" in platform_list:
                record = docker_clean.latest_record(project_dir, "linux")
                clean_record = bevy_clean.latest_record(project_dir, "linux") or {}
                clean_sha = (clean_record.get("artifact") or {}).get("sha256")
                verification = (record or {}).get("verification") or {}
                matches = bool(clean_sha) and (record or {}).get("artifact_sha256") == clean_sha
                passed = bool(
                    record
                    and record.get("ok")
                    and record.get("engine") == "bevy"
                    and verification.get("initialized")
                    and verification.get("no_host_mount")
                    and verification.get("ldd_ok")
                    and str(verification.get("network_interfaces")) == "0"
                    and matches
                    and smoke_contract.core_ok(verification)
                    and int(verification.get("animation_clips") or 0) > 0
                    and int(verification.get("animated_rigs") or 0) > 0
                )
                message = (
                    f"run={(record or {}).get('run_id')} "
                    f"initialized={verification.get('initialized')} "
                    f"ldd_ok={verification.get('ldd_ok')} "
                    f"no_host_mount={verification.get('no_host_mount')} "
                    f"network={verification.get('network_interfaces')} "
                    f"textured={verification.get('textured_surfaces')} "
                    f"clips={verification.get('animation_clips')} "
                    f"rigs={verification.get('animated_rigs')} "
                    f"matches_clean={matches}"
                )
                if not passed:
                    message = ("Bevy Linux Docker clean-machine verification missing or "
                               "not passing; " + message)
                check("RG-018", "Linux Docker clean-machine runtime verification", passed,
                      message)
            else:
                check("RG-018", "Linux Docker clean-machine runtime verification", True,
                      "no Linux build in this release")
        else:
            check("RG-018", "Linux Docker clean-machine runtime verification", True,
                  "not an imported Unity project")

        # RG-019: every implemented/verified feature must have a saved design brief.
        try:
            diff = design.brief_diff(blueprint_store, project_id)
            missing = [item["feature_id"] for item in diff["features"]
                       if item.get("brief_status") == "missing"]
            passed = diff["summary"].get("missing_brief", 0) == 0
            message = (
                f"current={diff.get('current_revision')} "
                f"base={diff.get('base_revision')} "
                f"changed={diff['summary'].get('changed', 0)} "
                f"missing={diff['summary'].get('missing_brief', 0)}"
            )
            if missing:
                message = "missing design briefs: " + ", ".join(missing) + "; " + message
            check("RG-019", "Design briefs complete for approved features", passed,
                  message, details=[f"missing: {fid}" for fid in missing])
        except Exception as exc:  # noqa: BLE001
            check("RG-019", "Design briefs complete for approved features", False,
                  f"design brief diff unavailable: {exc}")

        # RG-020: a Unity Linux release must ship the guest-compiled artifact.
        if adapter_marker.exists():
            platform_list = json.loads(row["platforms_json"] or "[]")
            if "linux" in platform_list:
                record = wsl_unity_build.latest_record(project_dir, "linux") or {}
                verification = record.get("verification") or {}
                guest = record.get("guest") or {}
                artifact = record.get("artifact") or {}
                artifact_path = Path(artifact.get("path") or "")
                artifact_ok = bool(
                    artifact.get("sha256")
                    and artifact_path.is_file()
                    and artifact.get("bytes") == artifact_path.stat().st_size
                )
                linux_artifacts = [
                    item for item in artifacts
                    if isinstance(item, dict) and item.get("platform") == "linux"
                ]
                shipped_sha = (linux_artifacts[0].get("sha256")
                               if linux_artifacts else None)
                matches = bool(shipped_sha and artifact.get("sha256") == shipped_sha)
                passed = bool(
                    record.get("ok")
                    and record.get("build_in_guest")
                    and verification.get("build_ok")
                    and verification.get("unity_exit") == 0
                    and guest.get("automount_disabled")
                    and artifact_ok
                    and matches
                )
                message = (
                    f"run={record.get('run_id')} "
                    f"build_in_guest={record.get('build_in_guest')} "
                    f"unity_exit={verification.get('unity_exit')} "
                    f"build_ok={verification.get('build_ok')} "
                    f"automount_disabled={guest.get('automount_disabled')} "
                    f"matches_shipped={matches}"
                )
                if not passed:
                    message = (
                        "Unity Linux guest-compiled artifact missing or not the "
                        "shipped artifact; " + message
                    )
                check("RG-020", "Unity Linux artifact guest-compiled", passed,
                      message)
            else:
                check("RG-020", "Unity Linux artifact guest-compiled", True,
                      "no Linux build in this release")
        else:
            check("RG-020", "Unity Linux artifact guest-compiled", True,
                  "not an imported Unity project")

        warnings = [c["message"] for c in checks if c["severity"] == "warning" and c["status"] == "fail"]
        blocking = [c for c in checks if c["severity"] == "blocking" and c["status"] == "fail"]
        gate = {
            "release_version": version,
            "status": "green" if not blocking else "red",
            "checks": checks,
            "warnings": warnings,
            "scanner": scan,
            "generated_at": _utcnow(),
        }
        release_dir.mkdir(parents=True, exist_ok=True)
        gate_path = release_dir / "release_gate.json"
        gate_path.write_bytes(_json_bytes(gate))
        conn = self._conn()
        try:
            conn.execute(
                "UPDATE releases SET gate_status = ?, gate_path = ?, updated_at = ? WHERE project_id = ? AND version = ?",
                (gate["status"], str(gate_path), _utcnow(), project_id, version),
            )
            conn.commit()
        finally:
            conn.close()
        return gate

    # -- reports -----------------------------------------------------------
    def _report_row(self, project_id: str, version: str):
        conn = self._conn()
        try:
            return conn.execute(
                "SELECT * FROM release_reports WHERE project_id = ? AND release_version = ?",
                (project_id, version),
            ).fetchone()
        finally:
            conn.close()

    def generate_report(self, blueprint_store, project_id: str, version: str) -> dict:
        project = self._project(blueprint_store, project_id)
        row = self._release_row(project_id, version)
        if not row:
            raise KeyError(f"{project_id}/{version}")
        document = project["blueprint"]
        report_dir = self._report_dir(project, version)
        media_dir = report_dir / "media"
        if media_dir.exists():
            shutil.rmtree(media_dir)
        media_dir.mkdir(parents=True, exist_ok=True)

        artifacts = json.loads(row["artifacts_json"] or "[]")
        media = json.loads(row["media_json"] or "[]")
        copied_media = []
        for item in media:
            if not isinstance(item, dict):
                continue
            source = _resolve(item.get("path") or "", Path(project["directory"]))
            destination = media_dir / source.name
            if destination.exists():
                destination = media_dir / f"{source.parent.name}-{source.name}"
            _copy_into(source, destination)
            copied_media.append({"kind": item.get("kind") or "image", "path": str(destination),
                                 "name": destination.name, "caption": item.get("caption") or ""})

        live = _live_test_record(Path(project["directory"]))
        live_stats = None
        live_html = ""
        if live:
            video = live.get("video") or {}
            capture = (live.get("obs") or {}).get("capture") or {}
            bridge = live.get("bridge") or {}
            jev = live.get("jev") or {}
            metrics = live.get("still_metrics") or {}
            live_stats = {
                "run_id": live.get("run_id"),
                "policy": live.get("policy"),
                "duration_seconds": live.get("duration_seconds"),
                "actions": len(live.get("actions") or []),
                "video": {"path": video.get("path"), "seconds": video.get("duration_seconds"),
                          "bytes": video.get("bytes"),
                          "tracks": [video.get("video_tracks"), video.get("audio_tracks")]},
                "obs": {"black": capture.get("black"), "mean": capture.get("mean"),
                          "stddev": capture.get("stddev"), "flat": capture.get("flat")},
                "stills": {"count": metrics.get("count"), "moving": metrics.get("moving")},
                "bridge": bridge or None,
                "jev": jev or None,
            }
            detail_rows = [
                f"<li>Run <span class=mono>{_e(live.get('run_id'))}</span> · policy {_e(live.get('policy'))} · "
                f"{_e(live.get('duration_seconds'))}s · {len(live.get('actions') or [])} actions</li>"
            ]
            if video:
                detail_rows.append(
                    f"<li>Recording {_e(video.get('duration_seconds'))}s · {_e(video.get('bytes'))} bytes · "
                    f"{_e(video.get('video_tracks', 0))} video + {_e(video.get('audio_tracks', 0))} audio track(s)</li>")
            if capture:
                detail_rows.append(
                    f"<li>OBS capture mean {_e(capture.get('mean'))} · std {_e(capture.get('stddev'))} · "
                    f"{'BLACK' if capture.get('black') else 'FLAT' if capture.get('flat') else 'not black, textured'}</li>")
            if metrics:
                detail_rows.append(
                    f"<li>Stills {_e(metrics.get('count'))} · "
                    f"{'moving' if metrics.get('moving') else 'static' if metrics.get('moving') is False else 'unverified'}</li>")
            if bridge:
                detail_rows.append(
                    f"<li>Bridge autoplay {_e(bridge.get('calls'))} calls · "
                    f"choices {_e(json.dumps(bridge.get('choices') or {}))} · "
                    f"final {_e(json.dumps(bridge.get('final') or {}))}</li>")
            if jev:
                detail_rows.append(
                    f"<li>Jev {_e(jev.get('calls'))} calls · ${_e(jev.get('cost_usd'))} input-token spend</li>")
            live_html = ("<h2>Live playtest</h2><ul>" + "".join(detail_rows) + "</ul>")

        brief_diff = None
        brief_stats = None
        brief_html = ""
        try:
            brief_diff = design.brief_diff(blueprint_store, project_id)
        except Exception:  # noqa: BLE001
            brief_diff = None
        if brief_diff:
            summary = brief_diff.get("summary") or {}
            brief_stats = {
                "current_revision": brief_diff.get("current_revision"),
                "base_revision": brief_diff.get("base_revision"),
                "base_kind": brief_diff.get("base_kind"),
                "base_approved_by": brief_diff.get("base_approved_by"),
                "summary": summary,
            }
            rows = []
            for item in brief_diff.get("features") or []:
                if item.get("change") == "unchanged" and item.get("brief_status") != "missing":
                    continue
                fields = ", ".join(item.get("changed_fields") or [])
                skills = ", ".join((item.get("current") or {}).get("skills") or [])
                rows.append(
                    f"<tr><td>{_e(item.get('feature_id'))}</td>"
                    f"<td>{_e(item.get('name'))}</td>"
                    f"<td>{_e(item.get('change'))}"
                    f"{' / missing brief' if item.get('brief_status') == 'missing' else ''}</td>"
                    f"<td>{_e(fields)}</td><td>{_e(skills)}</td></tr>")
            brief_html = (
                "<h2>Design briefs</h2>"
                f"<p class=\"muted\">Current revision {_e(brief_diff.get('current_revision'))} "
                f"vs approved {_e(brief_diff.get('base_revision'))}"
                f"{(' by ' + str(brief_diff.get('base_approved_by'))) if brief_diff.get('base_approved_by') else ''}"
                f" · {_e(summary.get('changed', 0))} changed"
                f" · {_e(summary.get('missing_brief', 0))} missing brief</p>"
                "<table><thead><tr><th>Feature</th><th>Name</th><th>Change</th>"
                "<th>Fields</th><th>Skills</th></tr></thead><tbody>"
                + ("".join(rows) or "<tr><td colspan=\"5\">No brief changes.</td></tr>")
                + "</tbody></table>")
        else:
            brief_html = ("<h2>Design briefs</h2>"
                          "<p class=\"muted\">Brief diff unavailable.</p>")

        skill_stats = None
        skill_html = ""
        try:
            preferences = skill_prefs.get(project_id, self.db_path)
            feature_skills = []
            for feature in ((document.get("game") or {}).get("features") or []):
                if not isinstance(feature, dict):
                    continue
                ids = [str(item) for item in (feature.get("design_skills") or [])]
                if ids:
                    feature_skills.append({
                        "feature_id": feature.get("id"),
                        "name": feature.get("name"),
                        "skills": ids,
                    })
            used = sorted({item for entry in feature_skills
                           for item in entry["skills"]})
            skill_stats = {
                "pinned": preferences["pinned"],
                "ignored": preferences["ignored"],
                "updated_at": preferences["updated_at"],
                "updated_by": preferences["updated_by"],
                "feature_skills": feature_skills,
                "used": used,
            }
            rows = "".join(
                f"<tr><td>{_e(entry['feature_id'])}</td>"
                f"<td>{_e(entry['name'])}</td>"
                f"<td>{_e(', '.join(entry['skills']))}</td></tr>"
                for entry in feature_skills)
            skill_html = (
                "<h2>Skill provenance</h2>"
                f"<p class=\"muted\">Pinned: {_e(', '.join(preferences['pinned']) or 'none')}"
                f" · Ignored: {_e(', '.join(preferences['ignored']) or 'none')}"
                f" · Used: {_e(len(used))} skill(s)</p>"
                "<table><thead><tr><th>Feature</th><th>Name</th><th>Skills</th>"
                "</tr></thead><tbody>"
                + (rows or "<tr><td colspan=\"3\">No feature skills.</td></tr>")
                + "</tbody></table>")
        except Exception:  # noqa: BLE001
            skill_html = ("<h2>Skill provenance</h2>"
                          "<p class=\"muted\">Skill preferences unavailable.</p>")

        verification_stats = []
        verify_dir = Path(project["directory"]) / "releases" / version / "verification"
        if verify_dir.exists():
            for verify_path in sorted(verify_dir.glob("*.json")):
                if (verify_path.name.startswith("latest-")
                        or "transcript" in verify_path.name):
                    continue
                try:
                    verify_record = json.loads(
                        verify_path.read_text(encoding="utf-8"))
                except Exception:  # noqa: BLE001
                    continue
                if not verify_record.get("platform"):
                    continue
                verify_report = verify_record.get("report") or {}
                verification_stats.append({
                    "platform": verify_record.get("platform"),
                    "engine": verify_record.get("engine"),
                    "ok": verify_record.get("ok"),
                    "run_id": verify_record.get("run_id"),
                    "duration_seconds": verify_record.get("duration_seconds"),
                    "artifact_sha256": (verify_record.get("artifact") or {}).get("sha256"),
                    "textured_surfaces": verify_report.get("textured_surfaces"),
                    "surfaces": verify_report.get("surfaces"),
                    "missing_texture_surfaces": verify_report.get("missing_texture_surfaces"),
                    "animation_clips": verify_report.get("animation_clips"),
                    "animated_rigs": verify_report.get("animated_rigs"),
                    "retargeted_animations": verify_report.get("retargeted_animations"),
                    "mode": verify_record.get("mode"),
                    "calls": verify_record.get("calls"),
                    "final": verify_record.get("final"),
                })
        verification_html = ""
        if verification_stats:
            verify_row_parts = []
            for verify in verification_stats:
                if verify.get("mode") == "live":
                    live_final = verify.get("final") or {}
                    evidence = (
                        f"live: {verify.get('calls')} calls, "
                        f"quest {live_final.get('quest')}, "
                        f"enemy dead {bool((live_final.get('enemy') or {}).get('dead'))}")
                else:
                    evidence = (
                        f"{verify.get('textured_surfaces')}/{verify.get('surfaces')} textured, "
                        f"{verify.get('animation_clips')} clips / "
                        f"{verify.get('animated_rigs')} rigs")
                verify_row_parts.append(
                    f"<tr><td>{_e(verify['platform'])}</td>"
                    f"<td>{_e(verify['engine'])}</td>"
                    f"<td>{_e(verify.get('mode') or 'smoke')}</td>"
                    f"<td>{_e('pass' if verify['ok'] else 'fail')}</td>"
                    f"<td>{_e(verify.get('duration_seconds'))}s</td>"
                    f"<td>{_e(evidence)}</td>"
                    f"<td class=mono>{_e((verify['artifact_sha256'] or '')[:16])}...</td></tr>")
            verification_html = (
                "<h2>Shipped artifact verification</h2>"
                "<p class=muted>Published ZIPs were unpacked; smoke tests and Linux live playthroughs ran directly.</p>"
                "<table><thead><tr><th>Platform</th><th>Engine</th><th>Mode</th>"
                "<th>Result</th><th>Duration</th><th>Evidence</th>"
                "<th>Artifact SHA-256</th></tr></thead><tbody>"
                + "".join(verify_row_parts) + "</tbody></table>")
        identity = document.get("identity") or {}
        production = document.get("production") or {}
        audit = project.get("audit") or {}
        counts = {
            "features": len(((document.get("game") or {}).get("features") or [])),
            "milestones": len(production.get("milestones") or []),
            "tests": len(production.get("tests") or []),
            "selected_assets": len(((document.get("assets") or {}).get("selected") or [])),
            "generated_assets": len(document.get("generated_assets") or []),
            "artifacts": len(artifacts),
        }
        stats = {
            "project": project["name"],
            "version": version,
            "generated_at": _utcnow(),
            "counts": counts,
            "audit": {"status": audit.get("status"), "summary": audit.get("summary")},
            "artifacts": artifacts,
            "platforms": json.loads(row["platforms_json"] or "[]"),
            "live_playtest": live_stats,
            "design_briefs": brief_stats,
            "skills": skill_stats,
            "shipped_verification": verification_stats,
        }
        (report_dir / "stats.json").write_bytes(_json_bytes(stats))

        feature_rows = "".join(
            f"<tr><td>{_e(f.get('id'))}</td><td>{_e(f.get('name'))}</td><td>{_e(f.get('status'))}</td>"
            f"<td>{_e(f.get('priority'))}</td></tr>"
            for f in ((document.get("game") or {}).get("features") or []) if isinstance(f, dict)
        )
        milestone_rows = "".join(
            f"<tr><td>{_e(m.get('id'))}</td><td>{_e(m.get('name'))}</td><td>{_e(m.get('status'))}</td></tr>"
            for m in (production.get("milestones") or []) if isinstance(m, dict)
        )
        test_rows = "".join(
            f"<tr><td>{_e(t.get('id'))}</td><td>{_e(t.get('name'))}</td><td>{_e(t.get('type'))}</td><td>{_e(t.get('status'))}</td></tr>"
            for t in (production.get("tests") or []) if isinstance(t, dict)
        )
        artifact_rows = "".join(
            f"<tr><td>{_e(a.get('platform'))}</td><td>{_e(a.get('filename'))}</td>"
            f"<td>{_e(a.get('bytes'))}</td><td class=mono>{_e(a.get('sha256'))}</td></tr>"
            for a in artifacts if isinstance(a, dict)
        )
        media_html = "".join(
            f"<figure><img src=\"media/{_e(m['name'])}\" alt=\"{_e(m['caption'])}\"><figcaption>{_e(m['caption'])}</figcaption></figure>"
            if m["kind"] in ("image", "screenshot", "playtest_still") else
            f"<figure><video controls preload=\"metadata\" src=\"media/{_e(m['name'])}\"></video><figcaption>{_e(m['caption'])}</figcaption></figure>"
            if m["kind"] == "recording" else
            f"<p><a href=\"media/{_e(m['name'])}\">{_e(m['name'])}</a> {_e(m['caption'])}</p>"
            for m in copied_media
        )
        issues = json.loads(row["known_issues_json"] or "[]")
        report_html = f"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><title>{_e(project['name'])} {_e(version)} Report</title>
<style>
body{{font-family:Segoe UI,Arial,sans-serif;background:#0b0e14;color:#e2e8f0;margin:0;padding:2rem;line-height:1.5}}
main{{max-width:1100px;margin:0 auto}} h1,h2{{color:#38bdf8}} table{{width:100%;border-collapse:collapse;margin:0.6rem 0 1.2rem}}
th,td{{border-bottom:1px solid #334155;text-align:left;padding:0.4rem 0.5rem;font-size:0.88rem}}
th{{color:#94a3b8;text-transform:uppercase;font-size:0.72rem}} .mono{{font-family:Consolas,monospace;font-size:0.72rem;overflow-wrap:anywhere}}
.badge{{display:inline-block;padding:0.2rem 0.6rem;border:1px solid #38bdf8;border-radius:999px;color:#7dd3fc}}
figure{{margin:1rem 0}} img,video{{max-width:100%;border:1px solid #334155;border-radius:8px}} .muted{{color:#94a3b8}}
</style></head><body><main>
<p><span class="badge">Cinti DEX final report</span></p>
<h1>{_e(project['name'])} - {_e(version)}</h1>
<p class="muted">{_e(identity.get('logline') or '')}</p>
<p class="muted">Release {_e(row['release_id'])} · status {_e(row['status'])} · audit {_e(audit.get('status'))}{_e((' · published ' + str(row['published_at']) + ' by ' + str(row['published_by'])) if row['published_by'] else '')}</p>
<h2>Brief</h2><p>{_e(identity.get('pitch') or identity.get('logline') or '')}</p>
<h2>Stats</h2><pre class="mono">{_e(json.dumps(counts, indent=2))}</pre>
<h2>Platforms and artifacts</h2>
<table><thead><tr><th>Platform</th><th>File</th><th>Bytes</th><th>SHA-256</th></tr></thead><tbody>{artifact_rows}</tbody></table>
<h2>Features</h2><table><thead><tr><th>ID</th><th>Name</th><th>Status</th><th>Priority</th></tr></thead><tbody>{feature_rows}</tbody></table>
<h2>Milestones</h2><table><thead><tr><th>ID</th><th>Name</th><th>Status</th></tr></thead><tbody>{milestone_rows}</tbody></table>
<h2>Acceptance tests</h2><table><thead><tr><th>ID</th><th>Name</th><th>Type</th><th>Status</th></tr></thead><tbody>{test_rows}</tbody></table>
<h2>Known issues</h2><ul>{''.join(f'<li>{_e(i)}</li>' for i in issues) or '<li>None</li>'}</ul>
{live_html}
{verification_html}
{brief_html}
{skill_html}
<h2>Media</h2>{media_html or '<p class="muted">No media attached.</p>'}
<h2>System requirements</h2><p>{_e(row['system_requirements'] or 'Not recorded.')}</p>
<p class="muted">Generated {_e(stats['generated_at'])}. PDF: <a href="REPORT.pdf">REPORT.pdf</a>.</p>
</main></body></html>"""
        html_path = report_dir / "REPORT.html"
        html_path.write_text(report_html, encoding="utf-8")

        pdf_lines = [
            f"Project: {project['name']}",
            f"Version: {version}",
            f"Release: {row['release_id']}",
            f"Generated: {stats['generated_at']}",
            f"Audit: {audit.get('status')}",
            "",
            "Platforms: " + ", ".join(stats["platforms"]),
            "",
            "Artifacts:",
        ]
        pdf_lines += [f"  {a.get('platform')} / {a.get('filename')} / {a.get('bytes')} bytes / {a.get('sha256')}" for a in artifacts]
        pdf_lines += ["", "Features:"] + [
            f"  {f.get('id')} {f.get('name')} - {f.get('status')}"
            for f in ((document.get("game") or {}).get("features") or []) if isinstance(f, dict)
        ]
        pdf_lines += ["", "Milestones:"] + [
            f"  {m.get('id')} {m.get('name')} - {m.get('status')}"
            for m in (production.get("milestones") or []) if isinstance(m, dict)
        ]
        pdf_lines += ["", "Tests:"] + [
            f"  {t.get('id')} {t.get('name')} - {t.get('status')}"
            for t in (production.get("tests") or []) if isinstance(t, dict)
        ]
        if row["published_by"]:
            pdf_lines += ["", f"Published: {row['published_at']} by {row['published_by']}"]
        if live_stats:
            pdf_lines += [
                "",
                "Live playtest:",
                f"  run={live_stats.get('run_id')} policy={live_stats.get('policy')} "
                f"duration={live_stats.get('duration_seconds')}s actions={live_stats.get('actions')}",
                f"  video={live_stats['video'].get('seconds')}s {live_stats['video'].get('bytes')} bytes "
                f"tracks={live_stats['video'].get('tracks')}",
                f"  obs_black={live_stats['obs'].get('black')} mean={live_stats['obs'].get('mean')} "
                f"stills={live_stats['stills'].get('count')} moving={live_stats['stills'].get('moving')}",
            ]
        if brief_stats:
            pdf_lines += [
                "",
                "Design briefs:",
                f"  current_revision={brief_stats.get('current_revision')} "
                f"base_revision={brief_stats.get('base_revision')} "
                f"base_kind={brief_stats.get('base_kind')} "
                f"base_approved_by={brief_stats.get('base_approved_by')}",
                f"  changed={brief_stats['summary'].get('changed')} "
                f"missing_brief={brief_stats['summary'].get('missing_brief')} "
                f"added={brief_stats['summary'].get('added')} "
                f"removed={brief_stats['summary'].get('removed')}",
            ]
        if verification_stats:
            pdf_lines += ["", "Shipped artifact verification:"]
            pdf_lines += [
                f"  {v.get('platform')} {v.get('engine')} "
                f"mode={v.get('mode') or 'smoke'} ok={v.get('ok')} "
                f"{v.get('duration_seconds')}s calls={v.get('calls') or '-'} "
                f"textured={v.get('textured_surfaces')}/{v.get('surfaces')} "
                f"sha={v.get('artifact_sha256')}"
                for v in verification_stats
            ]
        if skill_stats:
            pdf_lines += [
                "",
                "Skill provenance:",
                f"  pinned={', '.join(skill_stats.get('pinned') or []) or 'none'}",
                f"  ignored={', '.join(skill_stats.get('ignored') or []) or 'none'}",
                f"  used={', '.join(skill_stats.get('used') or []) or 'none'}",
            ]
            for entry in skill_stats.get("feature_skills") or []:
                pdf_lines.append(
                    f"  {entry['feature_id']}: {', '.join(entry['skills'])}")
        pdf_path = report_dir / "REPORT.pdf"
        pdf_path.write_bytes(_make_pdf(f"{project['name']} {version} Final Report", pdf_lines))

        now = _utcnow()
        report_id = f"RPT-{project_id}-{version}"
        conn = self._conn()
        try:
            conn.execute(
                """INSERT INTO release_reports
                   (id, project_id, release_version, html_path, pdf_path, stats_path,
                    media_path, generated_at)
                   VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                   ON CONFLICT(project_id, release_version) DO UPDATE SET
                     id=excluded.id,
                     html_path=excluded.html_path, pdf_path=excluded.pdf_path,
                     stats_path=excluded.stats_path, media_path=excluded.media_path,
                     generated_at=excluded.generated_at""",
                (report_id, project_id, version, str(html_path), str(pdf_path),
                 str(report_dir / "stats.json"), str(media_dir), now),
            )
            conn.execute(
                """UPDATE releases SET report_id = ?, report_html = ?, report_pdf = ?,
                   updated_at = ? WHERE project_id = ? AND version = ?""",
                (report_id, str(html_path), str(pdf_path), now, project_id, version),
            )
            conn.commit()
        finally:
            conn.close()
        return self.get_release(project_id, version)

    # -- lifecycle ---------------------------------------------------------
    def publish(self, blueprint_store, project_id: str, version: str, published_by: str) -> dict:
        if not published_by:
            raise ReleaseError("published_by is required")
        row = self._release_row(project_id, version)
        if not row:
            raise KeyError(f"{project_id}/{version}")
        project = self._project(blueprint_store, project_id)
        if row["status"] == "published":
            return self.get_release(project_id, version)
        if row["status"] == "archived":
            raise ReleaseError("archived releases cannot be published")
        if not self._report_row(project_id, version):
            self.generate_report(blueprint_store, project_id, version)
        gate = self.run_gate(blueprint_store, project_id, version)
        if gate["status"] != "green":
            raise ReleaseError("release gate is red: " + "; ".join(
                c["message"] for c in gate["checks"] if c["status"] == "fail"
            ))
        now = _utcnow()
        conn = self._conn()
        try:
            conn.execute(
                """UPDATE releases SET status = 'published', published_at = ?,
                   published_by = ?, updated_at = ?
                   WHERE project_id = ? AND version = ?""",
                (now, published_by, now, project_id, version),
            )
            conn.commit()
        finally:
            conn.close()
        release_path = self._release_dir(project, version) / "release.json"
        if release_path.is_file():
            try:
                data = json.loads(release_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                data = None
            if isinstance(data, dict):
                data.update({"status": "published", "published_at": now,
                             "published_by": published_by})
                release_path.write_bytes(_json_bytes(data))
        readme_path = self._release_dir(project, version) / "README.md"
        if readme_path.is_file():
            with readme_path.open("a", encoding="utf-8") as handle:
                handle.write(f"\n## Publication\n\n"
                             f"- Status: published\n"
                             f"- Published at: {now}\n"
                             f"- Published by: {published_by}\n")
        self.generate_report(blueprint_store, project_id, version)
        return self.get_release(project_id, version)

    def archive(self, project_id: str, version: str) -> dict:
        now = _utcnow()
        conn = self._conn()
        try:
            conn.execute(
                "UPDATE releases SET status = 'archived', updated_at = ? WHERE project_id = ? AND version = ?",
                (now, project_id, version),
            )
            project_row = conn.execute(
                "SELECT directory FROM game_projects WHERE id = ?", (project_id,)
            ).fetchone()
            conn.commit()
        finally:
            conn.close()
        if project_row:
            release_path = (Path(project_row["directory"]) / "releases"
                            / version / "release.json")
            if release_path.is_file():
                try:
                    data = json.loads(release_path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError):
                    data = None
                if isinstance(data, dict):
                    data.update({"status": "archived", "archived_at": now})
                    release_path.write_bytes(_json_bytes(data))
        return self.get_release(project_id, version)

    # -- reads -------------------------------------------------------------
    def list_releases(self, project_id: str | None = None) -> list[dict]:
        conn = self._conn()
        try:
            if project_id:
                rows = conn.execute(
                    """SELECT r.*, p.name AS project_name FROM releases r
                       LEFT JOIN game_projects p ON p.id = r.project_id
                       WHERE r.project_id = ? ORDER BY r.created_at DESC""",
                    (project_id,),
                ).fetchall()
            else:
                rows = conn.execute(
                    """SELECT r.*, p.name AS project_name FROM releases r
                       LEFT JOIN game_projects p ON p.id = r.project_id
                       ORDER BY r.created_at DESC"""
                ).fetchall()
        finally:
            conn.close()
        return [self._release_dict(r) for r in rows]

    def _release_dict(self, row) -> dict:
        item = dict(row)
        for key in ("platforms", "artifacts", "media", "known_issues"):
            try:
                item[key] = json.loads(item.get(key + "_json") or "[]")
            except json.JSONDecodeError:
                item[key] = []
        for key in ("platforms_json", "artifacts_json", "media_json", "known_issues_json"):
            item.pop(key, None)
        return item

    def get_release(self, project_id: str, version: str) -> dict:
        conn = self._conn()
        try:
            row = conn.execute(
                """SELECT r.*, p.name AS project_name FROM releases r
                   LEFT JOIN game_projects p ON p.id = r.project_id
                   WHERE r.project_id = ? AND r.version = ?""",
                (project_id, version),
            ).fetchone()
            report = conn.execute(
                "SELECT * FROM release_reports WHERE project_id = ? AND release_version = ?",
                (project_id, version),
            ).fetchone()
        finally:
            conn.close()
        if not row:
            raise KeyError(f"{project_id}/{version}")
        item = self._release_dict(row)
        item["report"] = dict(report) if report else None
        gate_path = Path(item["gate_path"]) if item.get("gate_path") else None
        if gate_path and gate_path.exists():
            item["gate"] = json.loads(gate_path.read_text(encoding="utf-8"))
        else:
            item["gate"] = None
        return item

    def artifact_path(self, project_id: str, version: str, index: int) -> Path:
        release = self.get_release(project_id, version)
        artifacts = release.get("artifacts") or []
        if index < 0 or index >= len(artifacts):
            raise KeyError(index)
        path = Path(artifacts[index]["path"])
        if not path.exists():
            raise FileNotFoundError(str(path))
        return path

    def report_path(self, project_id: str, version: str, kind: str) -> Path:
        row = self._report_row(project_id, version)
        if not row:
            raise KeyError("report not generated")
        key = {"html": "html_path", "pdf": "pdf_path", "stats": "stats_path"}.get(kind)
        if not key:
            raise KeyError(kind)
        path = Path(row[key])
        if not path.exists():
            raise FileNotFoundError(str(path))
        return path

    def checksums_path(self, project_id: str, version: str) -> Path:
        release = self.get_release(project_id, version)
        path = Path(release["checksums_path"])
        if not path.exists():
            raise FileNotFoundError(str(path))
        return path
"""Cinti DEX - Unreal Engine 5 adapter.

Generates a UE5 project from a blueprint, imports the same Blender-normalised
DEX assets used by the Unity and Godot adapters, builds a headless Windows
package through ``RunUAT BuildCookRun``, and records packaged-executable smoke
evidence for the release gate.

Owned files:

    Unreal/<Module>.uproject
    Unreal/Config/DefaultEngine.ini
    Unreal/Config/DefaultGame.ini
    Unreal/Source/<Module>/...
    Unreal/Scripts/dex_import.py
    Unreal/Scripts/dex_import.json
    Unreal/RawAssets/import-manifest.json
    Unreal/RawAssets/composition.json
    Unreal/Builds/<target>/...
    unreal-adapter.json

Final builds are refused when no DEX models were imported, so a prototype made
of untextured primitives cannot be released through this adapter.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import time
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import assembly
import asset_import
import composition as authored_composition
import engine_capture
import game_credits
import packaging
from blender_normalizer import BlenderNormalizer, NormalisationError
import smoke_contract

UNREAL_PROJECT = Path("Unreal")
TEMPLATES_DIR = Path(__file__).resolve().parent / "unreal_templates"
SUPPORTED_TARGETS = {"windows", "linux"}
MODEL_ROLES = ("player", "enemy", "crate", "tree", "banner", "rock", "ground")
DEFAULT_ENGINE_ROOTS = (
    Path("C:/Program Files/Epic Games"),
    Path("G:/Engines"),
)


class UnrealError(RuntimeError):
    pass


def _utcnow() -> str:
    return engine_capture.utcnow()


def _slug(text: str, limit: int = 40) -> str:
    return engine_capture.slug(text, limit)


def _module_name(text: str) -> str:
    parts = re.findall(r"[A-Za-z0-9]+", text or "")
    name = "".join(part[:1].upper() + part[1:] for part in parts) or "DexGame"
    if name[0].isdigit():
        name = "Dex" + name
    return name[:48]


def _hash_file(path: Path) -> str:
    return engine_capture.hash_file(path)


def _png_size(data: bytes) -> tuple[int | None, int | None]:
    return engine_capture.png_size(data)


def _object_path(record: dict | None) -> str:
    if not record:
        return ""
    content = record.get("content_path") or ""
    name = record.get("dest_name") or ""
    return f"{content}.{name}" if content and name else content


def _idle_animation_paths(role_records: dict) -> dict:
    return {
        "player": _object_path(role_records.get("player_idle")),
        "enemy": _object_path(role_records.get("enemy_idle")),
    }


def _idle_animation_ids(role_records: dict) -> dict:
    return {
        "player": (role_records.get("player_idle") or {}).get("asset_id"),
        "enemy": (role_records.get("enemy_idle") or {}).get("asset_id"),
    }


ANIMATION_ROLES = (
    "player_idle", "player_walk", "player_run", "player_attack",
    "enemy_idle", "enemy_walk", "enemy_attack",
)


def _animation_paths(role_records: dict) -> dict:
    return {role: _object_path(role_records.get(role)) for role in ANIMATION_ROLES}


def _animation_ids(role_records: dict) -> dict:
    return {role: (role_records.get(role) or {}).get("asset_id")
            for role in ANIMATION_ROLES}


def _animation_evidence_ok(report: dict | None) -> bool:
    """Skeletal characters in an imported level must be animating."""
    if not report:
        return True
    skeletal = int(report.get("skeletal_mesh_components") or 0)
    if skeletal <= 0:
        return True
    animated = int(report.get("animated_rigs") or 0)
    retargeted = int(report.get("retargeted_animations") or 0)
    return animated >= skeletal and retargeted > 0


def _zip_folder(folder: Path, output: Path, *,
                executable_names: set[str] | None = None,
                exclude_suffixes: set[str] | None = None) -> None:
    packaging.zip_folder(folder, output, executable_names=executable_names,
                         executable_suffixes={".exe", ".sh"},
                         exclude_suffixes=exclude_suffixes)


def _version_key(path: Path) -> tuple:
    parts = re.findall(r"\d+", path.as_posix())
    return tuple(int(part) for part in parts[-4:])


def _read_engine_version(root: Path) -> tuple[str | None, str | None]:
    build = root / "Engine" / "Build" / "Build.version"
    if not build.exists():
        return None, None
    try:
        data = json.loads(build.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None, None
    major = data.get("MajorVersion")
    minor = data.get("MinorVersion")
    patch = data.get("PatchVersion")
    if major is None or minor is None:
        return None, None
    short = f"{major}.{minor}"
    full = f"{major}.{minor}.{patch}" if patch is not None else short
    return short, full


class UnrealAdapter:
    def __init__(self, engine_path: str | Path | None = None,
                 runner: Callable[[list[str], Path, Path, int], tuple[int, str]] | None = None,
                 editor_runner: Callable[[list[str], Path, Path, int], tuple[int, str]] | None = None,
                 smoke_runner: Callable[[list[str], Path, int, dict], tuple[int, str]] | None = None,
                 timeout: int = 5400,
                 normaliser: BlenderNormalizer | None = None,
                 compile_editor: bool = True):
        self.engine_path = Path(engine_path) if engine_path else None
        self.runner = runner or self._run_uat
        self.editor_runner = editor_runner or self._run_editor
        self.smoke_runner = smoke_runner or self._run_smoke
        self.timeout = timeout
        self.normaliser = normaliser or BlenderNormalizer()
        self.compile_editor = compile_editor

    # -- engine detection --------------------------------------------------
    def detect_engine(self) -> tuple[Path | None, str | None]:
        candidates: list[Path] = []
        if self.engine_path and self.engine_path.exists():
            candidates.append(self.engine_path)
        for env_name in ("UNREAL_ENGINE", "UE_ROOT", "UE5_ROOT", "UE_5_8"):
            value = os.environ.get(env_name)
            if value and Path(value).exists():
                candidates.append(Path(value))
        for root in DEFAULT_ENGINE_ROOTS:
            if not root.exists():
                continue
            candidates.extend(path for path in root.glob("UE_*") if path.is_dir())
        candidates = [path for path in candidates if (path / "Engine").exists()]
        if not candidates:
            return None, None
        candidates.sort(key=_version_key, reverse=True)
        root = candidates[0]
        short, _ = _read_engine_version(root)
        return root, short

    def _editor_command(self, root: Path) -> Path | None:
        names = (
            root / "Engine" / "Binaries" / "Win64" / "UnrealEditor-Cmd.exe",
            root / "Engine" / "Binaries" / "Win64" / "UnrealEditor.exe",
            root / "Engine" / "Binaries" / "Linux" / "UnrealEditor-Cmd",
            root / "Engine" / "Binaries" / "Mac" / "UnrealEditor-Cmd",
        )
        for path in names:
            if path.exists():
                return path
        return None

    def _uat_command(self, root: Path) -> Path | None:
        names = (
            root / "Engine" / "Build" / "BatchFiles" / "RunUAT.bat",
            root / "Engine" / "Build" / "BatchFiles" / "RunUAT.sh",
        )
        for path in names:
            if path.exists():
                return path
        return None

    # -- process runners ---------------------------------------------------
    def _run_uat(self, command: list[str], cwd: Path, log_path: Path,
                 timeout: int) -> tuple[int, str]:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        run_command = list(command)
        if os.name == "nt" and run_command and run_command[0].lower().endswith(".bat"):
            run_command = ["cmd", "/c"] + run_command
        try:
            process = subprocess.run(
                run_command, cwd=str(cwd), capture_output=True, text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            log_path.write_text("TIMEOUT\n", encoding="utf-8")
            return 124, "TIMEOUT"
        output = (process.stdout or "") + (process.stderr or "")
        log_path.write_text(output, encoding="utf-8")
        return process.returncode, output

    def _run_editor(self, command: list[str], cwd: Path, log_path: Path,
                    timeout: int) -> tuple[int, str]:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            process = subprocess.run(
                command, cwd=str(cwd), capture_output=True, text=True,
                timeout=timeout,
            )
        except subprocess.TimeoutExpired:
            log_path.write_text("TIMEOUT\n", encoding="utf-8")
            return 124, "TIMEOUT"
        output = (process.stdout or "") + (process.stderr or "")
        log_path.write_text(output, encoding="utf-8")
        return process.returncode, output

    def _run_smoke(self, command: list[str], cwd: Path, timeout: int,
                   env: dict) -> tuple[int, str]:
        try:
            process = subprocess.run(
                command, cwd=str(cwd), capture_output=True, text=True,
                timeout=timeout, env=env,
            )
            return process.returncode, (process.stdout or "") + (process.stderr or "")
        except subprocess.TimeoutExpired:
            return 124, "TIMEOUT"

    # -- asset import ------------------------------------------------------
    def _asset_bytes(self, project_dir: Path, asset: dict) -> tuple[bytes, str, str]:
        return asset_import.resolve_asset_bytes(project_dir, asset, error=UnrealError)

    @staticmethod
    def _infer_role(asset: dict, asset_type: str) -> str:
        return asset_import.infer_role(asset, asset_type, ground_models=True)

    @staticmethod
    def _mesh_kind(role: str) -> str:
        return "skeletal" if role in ("player", "enemy") else "static"

    @staticmethod
    def _target_height(role: str) -> float:
        # Characters and props are normalised in metres and scaled to Unreal
        # centimetres at spawn time via ``unit_scale``.
        return asset_import.target_height(role, extra={"ground": 0.02})

    @staticmethod
    def _content_folder(record_type: str) -> str:
        return {
            "model": "Models", "texture": "Textures", "animation": "Animations",
            "audio": "Audio", "ui": "Textures", "other": "Other",
        }.get(record_type, "Other")

    def _import_assets(self, project_dir: Path, document: dict) -> dict:
        unreal_dir = project_dir / UNREAL_PROJECT
        raw_root = unreal_dir / "RawAssets"
        selected = (document.get("assets") or {}).get("selected") or []
        generated = document.get("generated_assets") or []
        folder_for = {
            "model": "models", "animation": "animations", "texture": "textures",
            "material": "textures", "audio": "audio", "music": "audio",
            "ui": "ui", "vfx": "vfx", "font": "ui", "other": "other",
        }
        records: list[dict] = []
        errors: list[str] = []
        roles: dict[str, str] = {}
        role_records: dict[str, dict] = {}
        models: list[dict] = []
        textures: list[dict] = []
        animations: list[dict] = []
        audio: list[dict] = []
        used_stems: set[str] = set()

        def type_for(asset_type: str) -> str:
            if asset_type == "model":
                return "model"
            if asset_type == "animation":
                return "animation"
            if asset_type in ("texture", "material"):
                return "texture"
            if asset_type in ("audio", "music"):
                return "audio"
            if asset_type == "ui":
                return "ui"
            return asset_type or "other"

        def unique_stem(base: str) -> str:
            candidate = base
            suffix = 2
            while candidate.lower() in used_stems:
                candidate = f"{base}-{suffix}"
                suffix += 1
            used_stems.add(candidate.lower())
            return candidate

        def process(asset: dict, source_override: str | None = None,
                    generated_id: str | None = None) -> None:
            asset_type = asset.get("type") or "other"
            try:
                if source_override:
                    source_path = Path(source_override)
                    if not source_path.is_absolute():
                        source_path = project_dir / source_override
                    if not source_path.exists():
                        raise UnrealError(f"generated asset source not found: {source_override}")
                    data = source_path.read_bytes()
                    source = str(source_path)
                    ext = source_path.suffix.lower()
                else:
                    data, source, ext = self._asset_bytes(project_dir, asset)
            except UnrealError as exc:
                errors.append(str(exc))
                return
            stem = _slug(Path(asset.get("dex", {}).get("member_path")
                              or asset.get("path") or asset.get("name") or "asset").stem)
            role = self._infer_role(asset, asset_type)
            record_type = type_for(asset_type)
            folder = folder_for.get(asset_type, "other")
            final_stem = unique_stem(stem)
            content_folder = self._content_folder(record_type)
            if record_type == "model":
                raw_dir = unreal_dir / "ImportSources" / "Models"
                raw_dir.mkdir(parents=True, exist_ok=True)
                raw_path = raw_dir / (final_stem + ext)
                raw_path.write_bytes(data)
                output = raw_root / "models" / (final_stem + ".fbx")
                report_path = raw_root / "normalisation" / (final_stem + ".json")
                try:
                    normalisation = self.normaliser.normalize(
                        raw_path, output,
                        role=role,
                        target_height=self._target_height(role),
                        report_path=report_path,
                    )
                except NormalisationError as exc:
                    errors.append(f"normalisation failed for {asset.get('id')}: {exc}")
                    return
                record = {
                    "asset_id": asset.get("id"),
                    "generated_asset_id": generated_id,
                    "name": asset.get("name"),
                    "type": "model",
                    "role": role,
                    "mesh_kind": self._mesh_kind(role),
                    "source": source,
                    "path": str(output),
                    "raw_path": str(raw_path),
                    "dest_name": final_stem,
                    "content_path": f"/Game/DEX/{content_folder}/{final_stem}",
                    "bytes": output.stat().st_size,
                    "sha256": _hash_file(output),
                    "licence_id": asset.get("licence_id"),
                    "normalisation": normalisation,
                }
                if record["mesh_kind"] == "skeletal":
                    static_output = raw_root / "models" / (final_stem + "-static.fbx")
                    static_report = raw_root / "normalisation" / (final_stem + "-static.json")
                    try:
                        static_normalisation = self.normaliser.normalize(
                            raw_path, static_output,
                            role=role,
                            target_height=self._target_height(role),
                            report_path=static_report,
                            static_mesh=True,
                        )
                        record["static_path"] = str(static_output)
                        record["static_bytes"] = static_output.stat().st_size
                        record["static_sha256"] = _hash_file(static_output)
                        record["static_normalisation"] = static_normalisation
                    except NormalisationError as exc:
                        errors.append(
                            f"static bind-pose normalisation failed for "
                            f"{asset.get('id')}: {exc}"
                        )
                records.append(record)
                models.append(record)
                if role == "ground":
                    roles["ground_mesh"] = record["content_path"]
            else:
                destination = raw_root / folder / (final_stem + ext)
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(data)
                record = {
                    "asset_id": asset.get("id"),
                    "generated_asset_id": generated_id,
                    "name": asset.get("name"),
                    "type": record_type,
                    "role": role,
                    "source": source,
                    "path": str(destination),
                    "dest_name": final_stem,
                    "content_path": f"/Game/DEX/{content_folder}/{final_stem}",
                    "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "licence_id": asset.get("licence_id"),
                    "normalisation": {"status": "not_required", "reason": record_type},
                }
                if record_type == "animation":
                    record["target_role"] = "enemy" if role.startswith("enemy") else "player"
                records.append(record)
                if record_type == "texture":
                    textures.append(record)
                elif record_type == "animation":
                    animations.append(record)
                elif record_type == "audio":
                    audio.append(record)
            if role not in role_records:
                role_records[role] = record
                roles[role] = record["content_path"]

        for asset in selected:
            if isinstance(asset, dict):
                process(asset)

        for asset in generated:
            if not isinstance(asset, dict) or asset.get("status") != "approved":
                continue
            source = asset.get("final_path") or asset.get("source_path")
            if not source:
                continue
            source_path = Path(source)
            if not source_path.is_absolute():
                source_path = project_dir / source
            if not source_path.exists():
                continue
            category = asset.get("category") or "other"
            asset_type = ("texture" if category in ("texture", "material") else
                          "audio" if category in ("audio", "music", "sfx") else
                          "animation" if category == "animation" else
                          "model" if category == "model" else category)
            process({
                "id": asset.get("id"),
                "name": asset.get("name"),
                "type": asset_type,
                "path": source,
                "licence_id": asset.get("licence_id"),
                "x-role": asset.get("x-role") or "",
            }, source_override=source, generated_id=asset.get("id"))

        if "player" not in roles and models:
            roles["player"] = models[0]["content_path"]
            role_records["player"] = models[0]
        if "enemy" not in roles and len(models) > 1:
            roles["enemy"] = models[1]["content_path"]
            role_records["enemy"] = models[1]
        if "atlas" not in roles and textures:
            non_ground = [entry for entry in textures if entry["role"] != "ground"]
            chosen = non_ground[0] if non_ground else textures[0]
            roles["atlas"] = chosen["content_path"]
            role_records["atlas"] = chosen
        if "ground" not in roles and textures:
            ground = [entry for entry in textures if entry["role"] == "ground"]
            chosen = ground[0] if ground else textures[0]
            roles["ground"] = chosen["content_path"]
            role_records["ground"] = chosen
        for role in ("crate", "tree", "banner", "rock", "ground"):
            if role not in roles:
                prop = next((entry for entry in models if entry["role"] == "prop"), None)
                if prop:
                    roles[role] = prop["content_path"]
                    role_records[role] = prop

        manifest = {
            "schema": "cinti-dex.unreal-import/1",
            "project": document.get("identity", {}).get("name"),
            "imported_at": _utcnow(),
            "assets": records,
            "roles": roles,
            "texture_map": [
                {"key": Path(record["path"]).stem.lower(), "content_path": record["content_path"]}
                for record in textures if record["role"] != "ground"
            ],
            "normalisation": {
                "tool": "blender",
                "required": True,
                "models": len(models),
                "passed": sum(1 for model in models
                              if (model.get("normalisation") or {}).get("status") == "pass"),
                "failed": sum(1 for model in models
                              if (model.get("normalisation") or {}).get("status") != "pass"),
            },
            "errors": errors,
        }
        composition_summary = None
        composition_doc = None
        if models:
            try:
                composition_doc, composition_source, override_path = authored_composition.resolve(project_dir)
            except authored_composition.CompositionError as exc:
                errors.append(str(exc))
                composition_doc = None
                composition_source = None
                override_path = None
            if composition_doc is not None:
                composition_path = raw_root / "composition.json"
                composition_path.parent.mkdir(parents=True, exist_ok=True)
                composition_path.write_text(json.dumps(composition_doc, indent=2) + "\n",
                                            encoding="utf-8")
                composition_summary = {
                    "authored": composition_doc["authored"],
                    "layout": composition_doc["layout"],
                    "schema": composition_doc["schema"],
                    "source": composition_source,
                    "override_path": override_path,
                    "anchors": len(composition_doc["anchors"]),
                    "roles": sorted({anchor["role"] for anchor in composition_doc["anchors"]}),
                    "path": str(composition_path),
                }
                manifest["composition"] = composition_summary
        if records:
            manifest_path = raw_root / "import-manifest.json"
            manifest_path.parent.mkdir(parents=True, exist_ok=True)
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        return {"assets": records, "roles": roles, "role_records": role_records,
                "errors": errors, "models": models, "textures": textures,
                "animations": animations, "audio": audio,
                "normalisation": manifest["normalisation"],
                "composition": composition_summary,
                "composition_doc": composition_doc}

    # -- generation --------------------------------------------------------
    def project(self, blueprint_store, project_id: str) -> dict:
        project = blueprint_store.get_project(project_id)
        if not project.get("blueprint"):
            raise UnrealError("project has no blueprint")
        if ((project["blueprint"].get("engine") or {}).get("name") or "").lower() != "unreal":
            raise UnrealError("the project is not configured for Unreal")
        return project

    def _write_text(self, path: Path, text: str) -> Path:
        """Write generated text only when it changed, so UBT sees stable inputs."""
        path.parent.mkdir(parents=True, exist_ok=True)
        if path.exists():
            try:
                if path.read_text(encoding="utf-8") == text:
                    return path
            except (OSError, UnicodeDecodeError):
                pass
        path.write_text(text, encoding="utf-8")
        return path

    def _render(self, template: str, values: dict[str, str]) -> str:
        text = (TEMPLATES_DIR / template).read_text(encoding="utf-8")
        # Longest placeholder first so ``__MODULE_API__`` is not partially
        # consumed by ``__MODULE__``.
        for key in sorted(values, key=len, reverse=True):
            text = text.replace(key, values[key])
        return text

    def generate(self, blueprint_store, project_id: str) -> dict:
        project = self.project(blueprint_store, project_id)
        document = project["blueprint"]
        identity = document.get("identity") or {}
        engine = document.get("engine") or {}
        product = identity.get("name") or project["name"]
        company = identity.get("studio") or "Cinti Labs"
        version = str((document.get("releases") or [{}])[0].get("version") or "0.1.0")
        module = _module_name(product)
        api_macro = module.upper() + "_API"
        exe_name = module + ".exe"
        level_name = module

        engine_root, installed_version = self.detect_engine()
        pinned_version = str(engine.get("version") or "")
        warnings: list[str] = []
        if engine_root is None:
            warnings.append("Unreal Engine not found; source generated but build unavailable")
        elif pinned_version and installed_version and installed_version != pinned_version:
            warnings.append(
                f"pinned engine {pinned_version} is not installed; using {installed_version}"
            )
        _, full_version = _read_engine_version(engine_root) if engine_root else (None, None)
        engine_association = pinned_version or installed_version or "5.8"

        project_dir = Path(project["directory"])
        unreal_dir = project_dir / UNREAL_PROJECT
        for folder in ("Config", "Scripts", "Source", "Content", "RawAssets", "Builds"):
            (unreal_dir / folder).mkdir(parents=True, exist_ok=True)

        values = {
            "__MODULE__": module,
            "__MODULE_API__": api_macro,
            "__PRODUCT__": product,
            "__COMPANY__": company,
            "__DESCRIPTION__": identity.get("logline") or "",
            "__VERSION__": version,
            "__LEVEL__": level_name,
            "__ENGINE_ASSOCIATION__": engine_association,
        }

        (self._write_text(unreal_dir / f"{module}.uproject",
                          self._render("project.uproject.tmpl", values)))
        self._write_text(unreal_dir / "Source" / f"{module}.Target.cs",
                         self._render("module.Target.cs.tmpl", values))
        self._write_text(unreal_dir / "Source" / f"{module}Editor.Target.cs",
                         self._render("module.Editor.Target.cs.tmpl", values))
        module_dir = unreal_dir / "Source" / module
        module_dir.mkdir(parents=True, exist_ok=True)
        self._write_text(module_dir / f"{module}.Build.cs",
                         self._render("module.Build.cs.tmpl", values))
        self._write_text(module_dir / f"{module}.h",
                         self._render("module.h.tmpl", values))
        self._write_text(module_dir / f"{module}.cpp",
                         self._render("module.cpp.tmpl", values))
        self._write_text(module_dir / "DexGameMode.h",
                         self._render("DexGameMode.h.tmpl", values))
        self._write_text(module_dir / "DexGameMode.cpp",
                         self._render("DexGameMode.cpp.tmpl", values))
        self._write_text(unreal_dir / "Config" / "DefaultEngine.ini",
                         self._render("DefaultEngine.ini.tmpl", values))
        self._write_text(unreal_dir / "Config" / "DefaultGame.ini",
                         self._render("DefaultGame.ini.tmpl", values))
        self._write_text(unreal_dir / "Config" / "DefaultInput.ini",
                         self._render("DefaultInput.ini.tmpl", values))
        self._write_text(unreal_dir / "Scripts" / "dex_import.py",
                         self._render("dex_import.py.tmpl", values))

        imported = self._import_assets(project_dir, document)
        request = {
            "schema": "cinti-dex.unreal-import-request/1",
            "project": product,
            "module": module,
            "content_root": "/Game/DEX",
            "level_path": f"/Game/DEX/{level_name}",
            "result_path": str(unreal_dir / "Scripts" / "dex_import_result.json"),
            "assets": imported["assets"],
            "roles": imported["roles"],
            "composition": imported.get("composition_doc"),
            "ground_scale": 1.0,
            "ground_span_meters": 55.0,
            "unit_scale": 100.0,
            "sun_intensity": 8.0,
            "sky_intensity": 2.0,
        }
        self._write_text(unreal_dir / "Scripts" / "dex_import.json",
                         json.dumps(request, indent=2) + "\n")
        self._write_evidence_header(unreal_dir, module, {
            "imported_models": len(imported.get("models") or []),
            "imported_textures": len(imported.get("textures") or []),
            "imported_animations": len(imported.get("animations") or []),
            "imported_audio": len(imported.get("audio") or []),
            "imported_materials": len(imported.get("textures") or []),
            "anchors": (imported.get("composition") or {}).get("anchors", 0),
        }, {
            "product": product,
            "layout": (imported.get("composition") or {}).get("layout") or "unreal-default",
            "level": f"/Game/DEX/{level_name}",
            **_animation_paths(imported.get("role_records") or {}),
        })

        roles = imported.get("roles") or {}
        if imported.get("models"):
            if not roles.get("atlas"):
                warnings.append("no atlas texture was imported; models may be untextured")
            if not roles.get("ground"):
                warnings.append("no ground texture was imported")
        else:
            warnings.append("no DEX models were imported; refusing to build an untextured prototype")
            warnings.extend((imported.get("errors") or [])[:5])

        files = [
            unreal_dir / f"{module}.uproject",
            unreal_dir / "Config" / "DefaultEngine.ini",
            unreal_dir / "Config" / "DefaultGame.ini",
            module_dir / f"{module}.Build.cs",
            module_dir / "DexGameMode.cpp",
            unreal_dir / "Scripts" / "dex_import.py",
            unreal_dir / "Scripts" / "dex_import.json",
        ]
        manifest_path = unreal_dir / "RawAssets" / "import-manifest.json"
        if manifest_path.exists():
            files.append(manifest_path)
        composition_path = unreal_dir / "RawAssets" / "composition.json"
        if composition_path.exists():
            files.append(composition_path)

        report = {
            "engine": "unreal",
            "project_id": project_id,
            "product": product,
            "company": company,
            "version": version,
            "module": module,
            "exe_name": exe_name,
            "project_dir": str(unreal_dir),
            "uproject_path": str(unreal_dir / f"{module}.uproject"),
            "pinned_version": pinned_version,
            "installed_version": installed_version,
            "installed_full_version": full_version,
            "engine_path": str(engine_root) if engine_root else None,
            "version_match": bool(engine_root and (not pinned_version or installed_version == pinned_version)),
            "build_available": engine_root is not None,
            "generated_at": _utcnow(),
            "files": [str(path) for path in files],
            "template_kind": "imported" if imported.get("models") else "prototype",
            "imported_assets": len(imported.get("assets") or []),
            "imported_models": len(imported.get("models") or []),
            "imported_textures": len(imported.get("textures") or []),
            "imported_animations": len(imported.get("animations") or []),
            "retargeted_animations": 0,
            "ik_rigs": 0,
            "ik_retargeters": 0,
            "imported_audio": len(imported.get("audio") or []),
            "normalisation": imported.get("normalisation"),
            "composition": imported.get("composition"),
            "import_roles": roles,
            "idle_animations": _idle_animation_paths(imported.get("role_records") or {}),
            "animation_assets": _animation_paths(imported.get("role_records") or {}),
            "animation_asset_ids": _animation_ids(imported.get("role_records") or {}),
            "idle_animation_ids": _idle_animation_ids(imported.get("role_records") or {}),
            "import_errors": imported.get("errors") or [],
            "warnings": warnings,
        }
        status_path = project_dir / "unreal-adapter.json"
        if status_path.exists():
            try:
                previous = json.loads(status_path.read_text(encoding="utf-8"))
            except Exception:
                previous = {}
            for key in ("builds", "last_build", "last_import", "last_smoke", "last_screenshot"):
                if key in previous:
                    report[key] = previous[key]
        status_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return report

    # -- evidence header ---------------------------------------------------
    def _write_evidence_header(self, unreal_dir: Path, module: str,
                               counts: dict, meta: dict) -> Path:
        def integer(value) -> int:
            try:
                return int(value or 0)
            except (TypeError, ValueError):
                return 0
        text = (
            "#pragma once\n\n"
            f"#define DEX_PRODUCT \"{meta.get('product', '')}\"\n"
            f"#define DEX_LAYOUT \"{meta.get('layout', '')}\"\n"
            f"#define DEX_LEVEL \"{meta.get('level', '')}\"\n"
            f"#define DEX_IMPORTED_MODELS {integer(counts.get('imported_models'))}\n"
            f"#define DEX_IMPORTED_TEXTURES {integer(counts.get('imported_textures'))}\n"
            f"#define DEX_IMPORTED_ANIMATIONS {integer(counts.get('imported_animations'))}\n"
            f"#define DEX_RETARGETED_ANIMATIONS {integer(counts.get('retargeted_animations'))}\n"
            f"#define DEX_IK_RIGS {integer(counts.get('ik_rigs'))}\n"
            f"#define DEX_IK_RETARGETERS {integer(counts.get('ik_retargeters'))}\n"
            f"#define DEX_IMPORTED_AUDIO {integer(counts.get('imported_audio'))}\n"
            f"#define DEX_IMPORTED_MATERIALS {integer(counts.get('imported_materials'))}\n"
            f"#define DEX_ANCHORS {integer(counts.get('anchors'))}\n"
            f"#define DEX_PLAYER_IDLE \"{meta.get('player_idle', meta.get('player', ''))}\"\n"
            f"#define DEX_PLAYER_WALK \"{meta.get('player_walk', '')}\"\n"
            f"#define DEX_PLAYER_RUN \"{meta.get('player_run', '')}\"\n"
            f"#define DEX_PLAYER_ATTACK \"{meta.get('player_attack', '')}\"\n"
            f"#define DEX_ENEMY_IDLE \"{meta.get('enemy_idle', meta.get('enemy', ''))}\"\n"
            f"#define DEX_ENEMY_WALK \"{meta.get('enemy_walk', '')}\"\n"
            f"#define DEX_ENEMY_ATTACK \"{meta.get('enemy_attack', '')}\"\n"
        )
        path = unreal_dir / "Source" / module / "DexEvidence.h"
        path.write_text(text, encoding="utf-8")
        return path

    # -- Unreal import -----------------------------------------------------
    def _editor_binary(self, unreal_dir: Path, module: str) -> Path:
        return unreal_dir / "Binaries" / "Win64" / f"UnrealEditor-{module}.dll"

    def _needs_compile(self, unreal_dir: Path, module: str) -> bool:
        binary = self._editor_binary(unreal_dir, module)
        if not binary.exists():
            return True
        stamp = binary.stat().st_mtime
        for path in (unreal_dir / "Source").rglob("*"):
            if not path.is_file() or path.suffix.lower() not in {".h", ".cpp", ".cs"}:
                continue
            if path.name == "DexEvidence.h":
                # Generated counts header; the packaged game build recompiles it.
                continue
            if path.stat().st_mtime > stamp:
                return True
        return False

    def _compile_editor(self, project_dir: Path, report: dict,
                        timeout: int | None = None) -> dict:
        engine_root = Path(report["engine_path"]) if report.get("engine_path") else None
        if not engine_root or not engine_root.exists():
            raise UnrealError("Unreal Engine is not installed or located")
        build = engine_root / "Engine" / "Build" / "BatchFiles" / "Build.bat"
        if not build.exists():
            raise UnrealError("Unreal Build.bat was not found in the engine install")
        unreal_dir = Path(report["project_dir"])
        log_path = unreal_dir / "Builds" / "unreal-editor-compile.log"
        command = [
            str(build), f"{report['module']}Editor", "Win64", "Development",
            f"-Project={report['uproject_path']}", "-WaitMutex", "-NoHotReload",
        ]
        started = time.time()
        code, output = self.runner(command, unreal_dir, log_path, timeout or self.timeout)
        duration = time.time() - started
        text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else output
        if code != 0:
            raise UnrealError(
                f"Unreal editor module compilation failed (exit {code}). "
                + (text[-2500:] or output[-2500:])
            )
        binary = self._editor_binary(unreal_dir, report["module"])
        result = {
            "ok": True,
            "exit_code": code,
            "duration_seconds": round(duration, 2),
            "log_path": str(log_path),
            "binary_path": str(binary),
            "binary_exists": binary.exists(),
            "finished_at": _utcnow(),
        }
        status_path = project_dir / "unreal-adapter.json"
        try:
            status = json.loads(status_path.read_text(encoding="utf-8"))
        except Exception:
            status = report
        status["last_compile"] = result
        status_path.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
        return result

    def _import(self, project_dir: Path, report: dict,
                timeout: int | None = None) -> dict:
        engine_root = Path(report["engine_path"]) if report.get("engine_path") else None
        if not engine_root or not engine_root.exists():
            raise UnrealError("Unreal Engine is not installed or located")
        editor = self._editor_command(engine_root)
        if not editor:
            raise UnrealError("UnrealEditor-Cmd was not found in the engine install")
        unreal_dir = Path(report["project_dir"])
        compile_result = None
        if self.compile_editor and self._needs_compile(unreal_dir, report["module"]):
            compile_result = self._compile_editor(project_dir, report, timeout=timeout)
        script = unreal_dir / "Scripts" / "dex_import.py"
        uproject = Path(report["uproject_path"])
        result_path = unreal_dir / "Scripts" / "dex_import_result.json"
        if result_path.exists():
            result_path.unlink()
        log_path = unreal_dir / "Builds" / "unreal-import.log"
        command = [
            str(editor), str(uproject),
            "-run=pythonscript", f"-script={script}",
            "-unattended", "-nop4", "-nosplash", "-nullrhi", "-nosound", "-log",
        ]
        started = time.time()
        code, output = self.editor_runner(command, unreal_dir, log_path, timeout or 1800)
        duration = time.time() - started
        text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else output
        if code != 0:
            raise UnrealError(
                f"Unreal import failed (exit {code}). " + (text[-2000:] or output[-2000:])
            )
        if not result_path.exists():
            raise UnrealError(
                "Unreal import produced no result JSON. " + (text[-2000:] or output[-2000:])
            )
        payload = json.loads(result_path.read_text(encoding="utf-8"))
        counts = payload.get("counts") or {}
        composition = report.get("composition") or {}
        assets = payload.get("assets") or {}
        animation_ids = report.get("animation_asset_ids") or {}
        original_animations = report.get("animation_assets") or {}
        animations = {}
        for role in ANIMATION_ROLES:
            baked = assets.get(animation_ids.get(role))
            if baked:
                animations[role] = baked
            elif role in ("player_idle", "enemy_idle"):
                animations[role] = original_animations.get(role, "")
            else:
                animations[role] = ""
        idle = {
            "player": animations.get("player_idle") or (report.get("idle_animations") or {}).get("player"),
            "enemy": animations.get("enemy_idle") or (report.get("idle_animations") or {}).get("enemy"),
        }
        self._write_evidence_header(Path(report["project_dir"]), report["module"], {
            "imported_models": counts.get("models"),
            "imported_textures": counts.get("textures"),
            "imported_animations": counts.get("usable_animations",
                                             counts.get("animations")),
            "retargeted_animations": counts.get("retargeted_animations"),
            "ik_rigs": counts.get("ik_rigs"),
            "ik_retargeters": counts.get("ik_retargeters"),
            "imported_audio": counts.get("audio"),
            "imported_materials": counts.get("materials"),
            "anchors": composition.get("anchors", counts.get("anchors")),
        }, {
            "product": report.get("product"),
            "layout": composition.get("layout") or "unreal-default",
            "level": f"/Game/DEX/{report['module']}",
            **animations,
        })
        result = {
            "engine": "unreal",
            "ok": bool(payload.get("ok")),
            "exit_code": code,
            "duration_seconds": round(duration, 2),
            "log_path": str(log_path),
            "result_path": str(result_path),
            "counts": counts,
            "errors": payload.get("errors") or [],
            "warnings": payload.get("warnings") or [],
            "compile": compile_result,
            "finished_at": _utcnow(),
        }
        status_path = project_dir / "unreal-adapter.json"
        try:
            status = json.loads(status_path.read_text(encoding="utf-8"))
        except Exception:
            status = report
        status["last_import"] = result
        status["idle_animations"] = idle
        status["animation_assets"] = animations
        for field, key in (("retargeted_animations", "retargeted_animations"),
                           ("ik_rigs", "ik_rigs"),
                           ("ik_retargeters", "ik_retargeters")):
            if key in counts:
                status[field] = counts.get(key)
        status_path.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
        if not result["ok"]:
            raise UnrealError(
                "Unreal asset import reported failure: "
                + "; ".join(result["errors"][:5] or ["unknown import error"])
            )
        return result

    def import_assets(self, blueprint_store, project_id: str,
                      timeout: int | None = None) -> dict:
        project = self.project(blueprint_store, project_id)
        report = self.generate(blueprint_store, project_id)
        return self._import(Path(project["directory"]), report, timeout=timeout)

    # -- build -------------------------------------------------------------
    @staticmethod
    def _locate_executable(archive_dir: Path, module: str, exe_name: str,
                           target: str = "windows") -> tuple[Path | None, Path]:
        """Return (game executable, zip root) for UE's archived layouts."""
        stem = Path(exe_name).stem
        if target == "linux":
            names = [
                stem,
                f"{module}-Linux-Shipping",
                f"{module}-Linux-Development",
                f"{module}-Linux-DebugGame",
            ]
            staged_dir = "Linux"
            legacy_dir = "Linux"
            root_name = stem
        else:
            names = [
                exe_name,
                f"{module}-Win64-Shipping.exe",
                f"{module}-Win64-Development.exe",
                f"{module}-Win64-DebugGame.exe",
            ]
            staged_dir = "Win64"
            legacy_dir = "Windows"
            root_name = exe_name
        for name in names:
            staged = archive_dir / module / "Binaries" / staged_dir / name
            if staged.exists():
                return staged, archive_dir
        legacy_root = archive_dir / legacy_dir
        for name in names:
            legacy = legacy_root / name
            if legacy.exists():
                return legacy, legacy_root
        root = archive_dir / root_name
        if root.exists():
            return root, archive_dir
        for name in names:
            for path in sorted(archive_dir.rglob(name),
                               key=lambda item: item.stat().st_size, reverse=True):
                if path.is_file():
                    return path, archive_dir
        return None, archive_dir

    @staticmethod
    def _linux_toolchain_root(engine_root: Path) -> Path | None:
        configured = (os.environ.get("LINUX_MULTIARCH_ROOT") or "").strip()
        candidates = [Path(configured)] if configured else []
        candidates.append(Path(r"C:\UnrealToolchains\v26"))
        candidates.append(engine_root / "Engine" / "Extras" / "Linux")
        for root in candidates:
            if ((root / "x86_64-unknown-linux-gnu" / "bin" / "clang.exe").is_file()
                    or (root / "x86_64-unknown-linux-gnu" / "bin" / "clang").is_file()):
                return root
        return None

    def build(self, blueprint_store, project_id: str, target: str = "windows",
              timeout: int | None = None) -> dict:
        target = (target or "windows").lower()
        if target not in SUPPORTED_TARGETS:
            raise UnrealError(f"unsupported Unreal build target: {target}")
        project = self.project(blueprint_store, project_id)
        assembly.assert_ready(project.get("blueprint"))
        project_dir = Path(project["directory"])
        report = self.generate(blueprint_store, project_id)
        if not report.get("imported_models"):
            raise UnrealError(
                "refusing to build: no DEX models were imported, so the build would "
                "contain untextured stand-ins"
            )
        engine_root = Path(report["engine_path"]) if report.get("engine_path") else None
        if not engine_root or not engine_root.exists():
            raise UnrealError("Unreal Engine is not installed or located")
        uat = self._uat_command(engine_root)
        if not uat:
            raise UnrealError("RunUAT was not found in the engine install")
        toolchain = None
        if target == "linux":
            toolchain = self._linux_toolchain_root(engine_root)
            if toolchain is None:
                raise UnrealError(
                    "Linux cross-toolchain not found; install Epic v26 and set "
                    "LINUX_MULTIARCH_ROOT")
            os.environ["LINUX_MULTIARCH_ROOT"] = str(toolchain)
        import_result = self._import(project_dir, report, timeout=timeout)
        unreal_dir = Path(report["project_dir"])
        linux = target == "linux"
        folder = "Linux" if linux else "Windows"
        platform = "Linux" if linux else "Win64"
        archive_dir = unreal_dir / "Builds" / folder / "Archive"
        if archive_dir.exists():
            shutil.rmtree(archive_dir, ignore_errors=True)
        archive_dir.mkdir(parents=True, exist_ok=True)
        log_path = unreal_dir / "Builds" / f"unreal-build-{target}.log"
        command = [
            str(uat), "BuildCookRun",
            f"-project={report['uproject_path']}",
            "-noP4", f"-platform={platform}", "-clientconfig=Shipping",
            "-build", "-cook", "-stage", "-pak", "-archive", "-nodebuginfo",
            f"-archivedirectory={archive_dir}",
            "-utf8output", "-unattended", "-nosplash", "-NoSound",
        ]
        started = time.time()
        code, output = self.runner(command, unreal_dir, log_path, timeout or self.timeout)
        duration = time.time() - started
        text = log_path.read_text(encoding="utf-8", errors="replace") if log_path.exists() else output
        if code != 0:
            raise UnrealError(
                f"Unreal {target} build failed (exit {code}). " + (text[-2500:] or output[-2500:])
            )
        executable, layout_root = self._locate_executable(
            archive_dir, report["module"], Path(report["exe_name"]).name, target)
        if executable is None or not executable.exists():
            raise UnrealError(
                "Unreal BuildCookRun completed but no packaged executable was archived. "
                + (text[-1500:] or "")
            )
        package = unreal_dir / "Builds" / (
            Path(report["exe_name"]).stem + ("-linux.zip" if linux else "-windows.zip"))
        credits = game_credits.write(project, "unreal", layout_root, target)
        _zip_folder(layout_root, package,
                    executable_names={executable.relative_to(layout_root).as_posix()},
                    exclude_suffixes={".pdb", ".debug", ".dsym"})
        result = {
            "engine": "unreal",
            "target": target,
            "platform": platform,
            "linux_toolchain": str(toolchain) if toolchain else None,
            "ok": True,
            "engine_path": str(engine_root),
            "installed_version": report.get("installed_version"),
            "installed_full_version": report.get("installed_full_version"),
            "pinned_version": report.get("pinned_version"),
            "version_match": report.get("version_match"),
            "artifact_path": str(package),
            "artifact_bytes": package.stat().st_size,
            "artifact_sha256": _hash_file(package),
            "executable_path": str(executable),
            "archive_dir": str(archive_dir),
            "log_path": str(log_path),
            "import": import_result,
            "duration_seconds": round(duration, 2),
            "finished_at": _utcnow(),
            "template_kind": report.get("template_kind"),
            "imported_models": report.get("imported_models", 0),
            "warnings": report.get("warnings") or [],
            **game_credits.noted(credits),
        }
        status_path = project_dir / "unreal-adapter.json"
        try:
            status = json.loads(status_path.read_text(encoding="utf-8"))
        except Exception:
            status = report
        status["last_build"] = result
        builds = status.setdefault("builds", {})
        builds[target] = result
        status_path.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
        return result

    # -- smoke -------------------------------------------------------------
    def _windows_build(self, project_dir: Path) -> dict:
        status_path = project_dir / "unreal-adapter.json"
        if not status_path.exists():
            raise UnrealError("Unreal source has not been generated")
        status = json.loads(status_path.read_text(encoding="utf-8"))
        build = (status.get("builds") or {}).get("windows")
        if not build or not build.get("executable_path"):
            raise UnrealError("no Windows Unreal build is available")
        executable = Path(build["executable_path"])
        if not executable.exists():
            raise UnrealError(f"Unreal executable is missing: {executable}")
        return status, build, executable

    def smoke(self, blueprint_store, project_id: str, target: str = "windows",
              timeout: int = 300) -> dict:
        target = (target or "windows").lower()
        if target != "windows":
            raise UnrealError(f"Unreal smoke test supports windows only: {target}")
        project = self.project(blueprint_store, project_id)
        project_dir = Path(project["directory"])
        status, build, executable = self._windows_build(project_dir)
        smoke_dir = project_dir / "evidence" / "unreal"
        smoke_dir.mkdir(parents=True, exist_ok=True)
        report_path = smoke_dir / "unreal-smoke.json"
        if report_path.exists():
            report_path.unlink()
        env = os.environ.copy()
        command = [
            str(executable), "-unattended", "-nullrhi", "-nosound", "-log",
            f"-abslog={smoke_dir / 'unreal-smoke-ue.log'}",
            f"-DexSmokeOut={report_path}", "-DexExitAfter=1",
        ]
        started = time.time()
        code, output = self.smoke_runner(command, executable.parent, timeout, env)
        duration = time.time() - started
        (smoke_dir / "unreal-smoke.log").write_text(output or "", encoding="utf-8")
        payload = None
        if report_path.exists():
            try:
                payload = json.loads(report_path.read_text(encoding="utf-8"))
            except Exception:
                payload = None
        result = {
            "engine": "unreal",
            "target": target,
            "ok": bool(
                code == 0
                and payload
                and payload.get("engine") == "unreal"
                and smoke_contract.core_ok(payload)
                and _animation_evidence_ok(payload)
            ),
            "exit_code": code,
            "executable_path": str(executable),
            "smoke_path": str(report_path),
            "report": payload,
            "duration_seconds": round(duration, 2),
            "output_tail": (output or "")[-2000:],
            "finished_at": _utcnow(),
        }
        status["last_smoke"] = result
        (project_dir / "unreal-adapter.json").write_text(
            json.dumps(status, indent=2) + "\n", encoding="utf-8")
        if not result["ok"]:
            raise UnrealError(
                f"Unreal smoke test failed (exit {code}, {duration:.1f}s): "
                + ((output or "")[-1200:] or "no boot report")
            )
        return result

    def screenshot(self, blueprint_store, project_id: str,
                   timeout: int = 300) -> dict:
        project = self.project(blueprint_store, project_id)
        project_dir = Path(project["directory"])
        status, build, executable = self._windows_build(project_dir)
        screenshots = project_dir / "screenshots"
        screenshots.mkdir(parents=True, exist_ok=True)
        evidence_dir = project_dir / "evidence" / "unreal"
        evidence_dir.mkdir(parents=True, exist_ok=True)
        report_path = evidence_dir / "unreal-screenshot.json"
        if report_path.exists():
            report_path.unlink()
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        path = screenshots / f"unreal-{stamp}.png"
        if path.exists():
            path.unlink()
        env = os.environ.copy()
        command = [
            str(executable), "-windowed", "-ResX=1280", "-ResY=720",
            "-nosound", "-log",
            f"-abslog={evidence_dir / 'unreal-screenshot-ue.log'}",
            f"-DexScreenshotOut={path}",
            f"-DexSmokeOut={report_path}", "-DexExitAfter=1",
        ]
        started = time.time()
        code, output = self.smoke_runner(command, executable.parent, timeout, env)
        duration = time.time() - started
        (evidence_dir / "unreal-screenshot.log").write_text(output or "",
                                                            encoding="utf-8")
        if not path.exists():
            saved = executable.parent / "Saved" / "Screenshots"
            candidates = sorted(saved.rglob("*.png"), key=lambda p: p.stat().st_mtime)
            if candidates:
                shutil.copyfile(candidates[-1], path)
        payload = None
        if report_path.exists():
            try:
                payload = json.loads(report_path.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                payload = None
        data = path.read_bytes() if path.exists() else b""
        width, height = _png_size(data)
        camera_ok = True if payload is None else bool(payload.get("camera_found"))
        animation_ok = _animation_evidence_ok(payload)
        result = {
            "engine": "unreal",
            "ok": bool(code == 0 and data and width and height and camera_ok
                       and animation_ok),
            "exit_code": code,
            "screenshot_path": str(path),
            "report": payload,
            "camera_found": camera_ok,
            "animation_ok": animation_ok,
            "duration_seconds": round(duration, 2),
            "bytes": len(data),
            "width": width,
            "height": height,
            "executable_path": str(executable),
            "output_tail": (output or "")[-2000:],
            "finished_at": _utcnow(),
        }
        status["last_screenshot"] = result
        (project_dir / "unreal-adapter.json").write_text(
            json.dumps(status, indent=2) + "\n", encoding="utf-8")
        if not result["ok"]:
            raise UnrealError(
                f"Unreal screenshot failed (exit {code}, camera={camera_ok}): "
                + ((output or "")[-1200:] or "no PNG was written")
            )
        return result

    def status(self, blueprint_store, project_id: str) -> dict:
        project = self.project(blueprint_store, project_id)
        project_dir = Path(project["directory"])
        path = project_dir / "unreal-adapter.json"
        if not path.exists():
            return {"project_id": project_id, "generated": False, "build": None}
        data = json.loads(path.read_text(encoding="utf-8"))
        data["generated"] = True
        return data

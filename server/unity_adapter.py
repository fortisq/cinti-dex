"""
Cinti DEX - Unity adapter.

Generates a self-contained Unity project from a blueprint and builds it
headlessly with the installed editor. The pilot source is deliberately a
labelled prototype built from primitives, not final art.

The adapter owns:
    ProjectSettings/ProjectVersion.txt
    Packages/manifest.json
    Assets/Scripts/GameBootstrap.cs
    Assets/Editor/ProjectBuilder.cs
    unity-adapter.json
    Builds/Windows/<exe>
    Builds/unity-build.log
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

import blueprint
import assembly
import asset_import
import composition as authored_composition
import engine_capture
import game_credits
import packaging
import visual_regression
import webgl_smoke
from blender_normalizer import BlenderNormalizer, NormalisationError
from config import USB_ROOT

TEMPLATES_DIR = Path(__file__).resolve().parent / "unity_templates"
WINDOWS_BUILD = Path("Builds") / "Windows"


class UnityError(RuntimeError):
    pass


def _utcnow() -> str:
    return engine_capture.utcnow()


def _slug(text: str, limit: int = 40) -> str:
    return engine_capture.slug(text, limit)


def _hash_file(path: Path) -> str:
    return engine_capture.hash_file(path)


def _png_size(data: bytes) -> tuple[int | None, int | None]:
    return engine_capture.png_size(data)


def _zip_folder(folder: Path, output: Path, *,
                executable_names: set[str] | None = None,
                executable_prefixes: tuple[str, ...] = ()) -> None:
    packaging.zip_folder(folder, output, executable_names=executable_names,
                         executable_prefixes=executable_prefixes)


def _csharp(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def _version_key(path: Path) -> tuple:
    match = re.search(r"(\d+)\.(\d+)\.(\d+)([a-z]\d+)?", path.parent.parent.name)
    if not match:
        return (0, 0, 0, 0)
    return (int(match.group(1)), int(match.group(2)), int(match.group(3)), 0)


class UnityAdapter:
    def __init__(self, editor_path: str | Path | None = None,
                 runner: Callable[[list[str], Path, Path, int], tuple[int, str]] | None = None,
                 timeout: int = 900,
                 normaliser: BlenderNormalizer | None = None,
                 screenshot_runner: Callable[[list[str], Path, int], tuple[int, str]] | None = None,
                 smoke_runner: Callable[..., dict] | None = None):
        self.editor_path = Path(editor_path) if editor_path else None
        self.runner = runner or self._run_unity
        self.timeout = timeout
        self.normaliser = normaliser or BlenderNormalizer()
        self.screenshot_runner = screenshot_runner or self._run_player
        self.smoke_runner = smoke_runner or webgl_smoke.smoke_matrix

    # -- editor detection --------------------------------------------------
    def detect_editor(self) -> tuple[Path | None, str | None]:
        if self.editor_path and self.editor_path.exists():
            version = self.editor_path.parent.parent.name
            return self.editor_path, version
        env = os.environ.get("UNITY_EDITOR")
        if env and Path(env).exists():
            path = Path(env)
            return path, path.parent.parent.name
        candidates: list[Path] = []
        roots = [
            Path("G:/Engines/Unity/Hub/Editor"),
            Path("C:/Program Files/Unity/Hub/Editor"),
            Path(os.environ.get("LOCALAPPDATA", "")) / "Unity" / "Hub" / "Editor",
        ]
        for root in roots:
            if root.exists():
                candidates.extend(root.glob("*/Editor/Unity.exe"))
        found = shutil.which("Unity")
        if found:
            candidates.append(Path(found))
        if not candidates:
            return None, None
        candidates.sort(key=_version_key, reverse=True)
        path = candidates[0]
        version = path.parent.parent.name if path.parent.parent.name else None
        return path, version

    # -- asset import ------------------------------------------------------
    def _asset_bytes(self, project_dir: Path, asset: dict) -> tuple[bytes, str, str]:
        return asset_import.resolve_asset_bytes(project_dir, asset, error=UnityError)

    @staticmethod
    def _infer_role(asset: dict, asset_type: str) -> str:
        return asset_import.infer_role(asset, asset_type)

    def _target_height(self, role: str) -> float:
        return asset_import.target_height(role)

    def _import_assets(self, project_dir: Path, document: dict) -> dict:
        selected = (document.get("assets") or {}).get("selected") or []
        generated = document.get("generated_assets") or []
        folder_for = {
            "model": "Models", "animation": "Animations", "texture": "Textures",
            "material": "Textures", "audio": "Audio", "music": "Audio",
            "ui": "UI", "vfx": "VFX", "font": "UI", "other": "Other",
        }
        records = []
        errors = []
        roles: dict[str, str] = {}
        models = []
        textures = []
        animations = []
        audio = []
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
                        raise UnityError(f"generated asset source not found: {source_override}")
                    data = source_path.read_bytes()
                    source = str(source_path)
                    ext = source_path.suffix.lower()
                else:
                    data, source, ext = self._asset_bytes(project_dir, asset)
            except UnityError as exc:
                errors.append(str(exc))
                return
            stem = _slug(Path(asset.get("dex", {}).get("member_path") or asset.get("path") or asset.get("name") or "asset").stem)
            role = self._infer_role(asset, asset_type)
            record_type = type_for(asset_type)
            if record_type == "model":
                # Keep raw sources outside Assets/ so Unity does not import the
                # un-normalised copy alongside the normalised build asset.
                raw_dir = project_dir / "ImportSources" / "Models"
                raw_dir.mkdir(parents=True, exist_ok=True)
                raw_path = raw_dir / (stem + ext)
                raw_path.write_bytes(data)
                final_stem = unique_stem(stem)
                output = project_dir / "Assets" / "Resources" / "Outpost" / "Models" / (final_stem + ".fbx")
                report_path = project_dir / "Assets" / "Resources" / "Outpost" / "normalisation" / (final_stem + ".json")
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
                resource = f"Outpost/Models/{final_stem}"
                record = {
                    "asset_id": asset.get("id"),
                    "generated_asset_id": generated_id,
                    "name": asset.get("name"),
                    "type": "model",
                    "role": role,
                    "resource": resource,
                    "path": str(output),
                    "raw_path": str(raw_path),
                    "source": source,
                    "bytes": output.stat().st_size,
                    "sha256": hashlib.sha256(output.read_bytes()).hexdigest(),
                    "licence_id": asset.get("licence_id"),
                    "normalisation": normalisation,
                }
                records.append(record)
                models.append(record)
            else:
                folder = folder_for.get(asset_type, "Other")
                final_stem = unique_stem(stem)
                filename = final_stem + ext
                resource = f"Outpost/{folder}/{final_stem}"
                destination = project_dir / "Assets" / "Resources" / "Outpost" / folder / filename
                destination.parent.mkdir(parents=True, exist_ok=True)
                destination.write_bytes(data)
                record = {
                    "asset_id": asset.get("id"),
                    "generated_asset_id": generated_id,
                    "name": asset.get("name"),
                    "type": record_type,
                    "role": role,
                    "resource": resource,
                    "path": str(destination),
                    "source": source,
                    "bytes": len(data),
                    "sha256": hashlib.sha256(data).hexdigest(),
                    "licence_id": asset.get("licence_id"),
                    "normalisation": {"status": "not_required", "reason": record_type},
                }
                records.append(record)
                if record_type == "texture":
                    textures.append(record)
                elif record_type == "animation":
                    animations.append(record)
                elif record_type == "audio":
                    audio.append(record)
            if role not in roles:
                roles[role] = resource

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
                # Template fixtures may reference source-project paths that are
                # not part of this project. Skip them rather than failing the
                # whole import.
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
            roles["player"] = models[0]["resource"]
        if "enemy" not in roles and len(models) > 1:
            roles["enemy"] = models[1]["resource"]
        if "atlas" not in roles and textures:
            non_ground = [t for t in textures if t["role"] != "ground"]
            roles["atlas"] = (non_ground[0] if non_ground else textures[0])["resource"]
        if "ground" not in roles and textures:
            ground = [t for t in textures if t["role"] == "ground"]
            roles["ground"] = (ground[0] if ground else textures[0])["resource"]
        for role in ("crate", "tree", "banner", "rock"):
            if role not in roles:
                prop = next((m for m in models if m["role"] == "prop"), None)
                if prop:
                    roles[role] = prop["resource"]
        manifest = {
            "project": document.get("identity", {}).get("name"),
            "imported_at": _utcnow(),
            "assets": records,
            "roles": roles,
            "texture_map": [
                {"key": Path(record["path"]).stem.lower(), "resource": record["resource"]}
                for record in textures if record["role"] != "ground"
            ],
            "normalisation": {
                "tool": "blender",
                "required": True,
                "models": len(models),
                "passed": sum(1 for m in models if (m.get("normalisation") or {}).get("status") == "pass"),
                "failed": sum(1 for m in models if (m.get("normalisation") or {}).get("status") != "pass"),
            },
            "errors": errors,
        }
        composition_summary = None
        if models:
            try:
                composition_doc, composition_source, override_path = authored_composition.resolve(project_dir)
            except authored_composition.CompositionError as exc:
                errors.append(str(exc))
                composition_doc = None
                composition_source = None
                override_path = None
            if composition_doc is not None:
                composition_path = project_dir / "Assets" / "Resources" / "Outpost" / "composition.json"
                composition_path.parent.mkdir(parents=True, exist_ok=True)
                composition_path.write_text(json.dumps(composition_doc, indent=2) + "\n", encoding="utf-8")
                composition_summary = {
                    "authored": composition_doc["authored"],
                    "layout": composition_doc["layout"],
                    "schema": composition_doc["schema"],
                    "source": composition_source,
                    "override_path": override_path,
                    "anchors": len(composition_doc["anchors"]),
                    "roles": sorted({a["role"] for a in composition_doc["anchors"]}),
                    "path": str(composition_path),
                }
                manifest["composition"] = composition_summary
        clip_entries = []
        for record in animations:
            role = record.get("role")
            if not role:
                continue
            try:
                relative = Path(record["path"]).relative_to(project_dir).as_posix()
            except ValueError:
                continue
            clip_entries.append({"role": role, "path": relative})
        if clip_entries:
            animator_dir = project_dir / "Assets" / "Resources" / "Outpost" / "Animator"
            animator_dir.mkdir(parents=True, exist_ok=True)
            clip_map_path = animator_dir / "clip-map.json"
            clip_map_path.write_text(
                json.dumps({"schema": "cinti-dex.animator-clips/1",
                            "clips": clip_entries}, indent=2) + "\n",
                encoding="utf-8",
            )
            manifest["animator_clips"] = {
                "path": str(clip_map_path),
                "roles": sorted({entry["role"] for entry in clip_entries}),
            }
        if records:
            manifest_path = project_dir / "Assets" / "Resources" / "Outpost" / "import-manifest.json"
            manifest_path.parent.mkdir(parents=True, exist_ok=True)
            manifest_path.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
        return {"assets": records, "roles": roles, "errors": errors,
                "models": models, "textures": textures,
                "animations": animations, "audio": audio,
                "normalisation": manifest["normalisation"],
                "composition": composition_summary}

    # -- generation --------------------------------------------------------
    def project(self, blueprint_store, project_id: str) -> dict:
        project = blueprint_store.get_project(project_id)
        if not project.get("blueprint"):
            raise UnityError("project has no blueprint")
        if ((project["blueprint"].get("engine") or {}).get("name") or "").lower() != "unity":
            raise UnityError("the project is not configured for Unity")
        return project

    def generate(self, blueprint_store, project_id: str) -> dict:
        project = self.project(blueprint_store, project_id)
        document = project["blueprint"]
        identity = document.get("identity") or {}
        engine = document.get("engine") or {}
        product = identity.get("name") or project["name"]
        company = identity.get("studio") or "Cinti Labs"
        version = str((document.get("releases") or [{}])[0].get("version") or "0.1.0")
        exe_name = _slug(product) + ".exe"

        editor, installed_version = self.detect_editor()
        pinned_version = engine.get("version") or ""
        warnings = []
        if editor is None:
            warnings.append("Unity editor not found; source generated but build unavailable")
        elif installed_version != pinned_version:
            warnings.append(
                f"pinned editor {pinned_version} is not installed; using {installed_version}"
            )
        project_version = installed_version or pinned_version

        project_dir = Path(project["directory"])
        files = [
            Path("ProjectSettings") / "ProjectVersion.txt",
            Path("Packages") / "manifest.json",
            Path("Assets") / "Scripts" / "GameBootstrap.cs",
            Path("Assets") / "Editor" / "ProjectBuilder.cs",
            Path("Assets") / "Editor" / "OutpostAnimatorSetup.cs",
            Path("Assets") / "Scripts" / "OutpostAnimatorConfig.cs",
            Path("Assets") / "WebGLTemplates" / "Outpost" / "index.html",
            Path("Assets") / "Plugins" / "WebGL" / "DexBridge.jslib",
            Path("Assets") / "Scripts" / "DexPilotBridge.cs",
            Path("Assets") / "Scripts" / "RtsSelectionProbe.cs",
            Path("Assets") / "RTS" / "RTSSelection.cs",
            Path("Assets") / "RTS" / "ISelectable.cs",
            Path("Assets") / "RTS" / "RTSUnit.cs",
            Path("Assets") / "RTS" / "LICENSE",
            Path("Assets") / "RTS" / "README.md",
            Path("Assets") / "SaveLoad" / "DataPersistenceManager.cs",
            Path("Assets") / "SaveLoad" / "FileDataHandler.cs",
            Path("Assets") / "SaveLoad" / "IDataPersistence.cs",
            Path("Assets") / "SaveLoad" / "GameData.cs",
            Path("Assets") / "SaveLoad" / "AttributesData.cs",
            Path("Assets") / "SaveLoad" / "SerializableDictionary.cs",
            Path("Assets") / "SaveLoad" / "LICENSE.md",
            Path("Assets") / "SaveLoad" / "README.md",
        ]
        (project_dir / "ProjectSettings").mkdir(parents=True, exist_ok=True)
        (project_dir / "Packages").mkdir(parents=True, exist_ok=True)
        (project_dir / "Assets" / "Scripts").mkdir(parents=True, exist_ok=True)
        (project_dir / "Assets" / "Editor").mkdir(parents=True, exist_ok=True)
        (project_dir / "Assets" / "Scenes").mkdir(parents=True, exist_ok=True)
        (project_dir / "Assets" / "WebGLTemplates" / "Outpost").mkdir(parents=True, exist_ok=True)
        (project_dir / "Assets" / "Plugins" / "WebGL").mkdir(parents=True, exist_ok=True)
        (project_dir / "Assets" / "RTS").mkdir(parents=True, exist_ok=True)
        (project_dir / "Assets" / "SaveLoad").mkdir(parents=True, exist_ok=True)

        (project_dir / files[0]).write_text(
            f"m_EditorVersion: {project_version}\n", encoding="utf-8"
        )
        manifest = {
            "dependencies": {
                "com.unity.modules.animation": "1.0.0",
                "com.unity.modules.audio": "1.0.0",
                "com.unity.modules.imageconversion": "1.0.0",
                "com.unity.modules.imgui": "1.0.0",
                "com.unity.modules.jsonserialize": "1.0.0",
                "com.unity.modules.physics": "1.0.0",
                "com.unity.modules.ui": "1.0.0",
                "com.unity.modules.uielements": "1.0.0",
            }
        }
        (project_dir / files[1]).write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

        imported = self._import_assets(project_dir, document)
        roles = imported.get("roles") or {}
        assembly_plan = document.get("assembly") if isinstance(document.get("assembly"), dict) else {}
        assembly_caps = [item for item in (assembly_plan.get("capabilities") or [])
                         if isinstance(item, dict)]
        rts_capability = next(
            (item for item in assembly_caps if item.get("id") == "rts-selection"),
            None)
        rts_enabled = bool(
            rts_capability
            and rts_capability.get("status") == "ready"
            and rts_capability.get("module_id") == "MOD-lexonegit-unity-rts-selection")
        if rts_capability and not rts_enabled:
            warnings.append(
                "rts-selection is selected but no Unity adapter probe is wired for "
                f"module {rts_capability.get('module_id')!r}")
        save_capability = next(
            (item for item in assembly_caps if item.get("id") == "save-load"),
            None)
        save_enabled = bool(
            save_capability
            and save_capability.get("status") == "ready"
            and save_capability.get("module_id") == "MOD-shapedbyrainstudios-save-load-system")
        if save_capability and not save_enabled:
            warnings.append(
                "save-load is selected but no Unity adapter integration is wired for "
                f"module {save_capability.get('module_id')!r}")
        if imported.get("models"):
            texture_entries = [
                f'            new string[] {{"{_csharp(Path(t["path"]).stem.lower())}", "{_csharp(t["resource"])}"}}'
                for t in (imported.get("textures") or []) if t.get("role") != "ground"
            ]
            texture_map_code = ",\n".join(texture_entries) or '            new string[] {"__none__", ""}'
            bootstrap = (TEMPLATES_DIR / "GameBootstrapImported.cs").read_text(encoding="utf-8")
            bootstrap = (bootstrap
                         .replace("__PRODUCT_UPPER__", _csharp(product.upper()))
                         .replace("__PRODUCT__", _csharp(product))
                         .replace("__PLAYER_RES__", _csharp(roles.get("player") or ""))
                         .replace("__ENEMY_RES__", _csharp(roles.get("enemy") or ""))
                         .replace("__CRATE_RES__", _csharp(roles.get("crate") or ""))
                         .replace("__TREE_RES__", _csharp(roles.get("tree") or ""))
                         .replace("__BANNER_RES__", _csharp(roles.get("banner") or ""))
                         .replace("__ROCK_RES__", _csharp(roles.get("rock") or ""))
                         .replace("__ATLAS_RES__", _csharp(roles.get("atlas") or ""))
                         .replace("__GROUND_RES__", _csharp(roles.get("ground") or ""))
                         .replace("__TEXTURE_MAP__", texture_map_code)
                         .replace("__SWING_RES__", _csharp(roles.get("swing") or ""))
                         .replace("__HIT_RES__", _csharp(roles.get("hit") or ""))
                         .replace("__CLICK_RES__", _csharp(roles.get("click") or ""))
                         .replace("__WIND_RES__", _csharp(roles.get("wind") or ""))
                         .replace("__RTS_SELECTION__",
                                  "true" if rts_enabled else "false"))
            template_kind = "imported"
            if not roles.get("atlas"):
                warnings.append("no atlas texture was imported; models may be untextured")
            if not roles.get("ground"):
                warnings.append("no ground texture was imported")
        else:
            bootstrap = (TEMPLATES_DIR / "GameBootstrap.cs").read_text(encoding="utf-8")
            bootstrap = (bootstrap
                         .replace("__PRODUCT_UPPER__", _csharp(product.upper()))
                         .replace("__PRODUCT__", _csharp(product)))
            template_kind = "prototype"
            if imported.get("errors"):
                warnings.extend(imported["errors"][:5])
            warnings.append("no DEX models were imported; generated source uses the prototype scaffold")
        (project_dir / files[2]).write_text(bootstrap, encoding="utf-8")

        builder = (TEMPLATES_DIR / "ProjectBuilder.cs").read_text(encoding="utf-8")
        player_model_asset = ""
        enemy_model_asset = ""
        for model in imported.get("models") or []:
            try:
                relative = Path(model["path"]).relative_to(project_dir).as_posix()
            except ValueError:
                continue
            if model.get("role") == "player" and not player_model_asset:
                player_model_asset = relative
            elif model.get("role") == "enemy" and not enemy_model_asset:
                enemy_model_asset = relative
        models = imported.get("models") or []
        if not player_model_asset and models:
            player_model_asset = Path(models[0]["path"]).relative_to(project_dir).as_posix()
        if not enemy_model_asset and len(models) > 1:
            enemy_model_asset = Path(models[1]["path"]).relative_to(project_dir).as_posix()
        builder = (builder
                   .replace("__PRODUCT__", _csharp(product))
                   .replace("__COMPANY__", _csharp(company))
                   .replace("__VERSION__", _csharp(version))
                   .replace("__EXE__", _csharp(exe_name))
                   .replace("__EXE_STEM__", _csharp(Path(exe_name).stem))
                   .replace("__PLAYER_MODEL_ASSET__", _csharp(player_model_asset))
                   .replace("__ENEMY_MODEL_ASSET__", _csharp(enemy_model_asset))
                   .replace("__SAVE_LOAD_ENABLED__",
                            "true" if save_enabled else "false"))
        (project_dir / files[3]).write_text(builder, encoding="utf-8")
        animator_setup = (TEMPLATES_DIR / "OutpostAnimatorSetup.cs").read_text(encoding="utf-8")
        (project_dir / files[4]).write_text(animator_setup, encoding="utf-8")
        animator_config = (TEMPLATES_DIR / "OutpostAnimatorConfig.cs").read_text(encoding="utf-8")
        (project_dir / files[5]).write_text(animator_config, encoding="utf-8")
        webgl_template = (TEMPLATES_DIR / "webgl_index.html").read_text(encoding="utf-8")
        (project_dir / files[6]).write_text(webgl_template, encoding="utf-8")
        dex_bridge = (TEMPLATES_DIR / "DexBridge.jslib").read_text(encoding="utf-8")
        (project_dir / files[7]).write_text(dex_bridge, encoding="utf-8")
        dex_pilot = (TEMPLATES_DIR / "DexPilotBridge.cs").read_text(encoding="utf-8")
        (project_dir / files[8]).write_text(dex_pilot, encoding="utf-8")
        shutil.copy2(TEMPLATES_DIR / "RtsSelectionProbe.cs", project_dir / files[9])
        rts_template = TEMPLATES_DIR / "rts_selection"
        shutil.copy2(rts_template / "RTSSelection.cs", project_dir / files[10])
        shutil.copy2(rts_template / "ISelectable.cs", project_dir / files[11])
        shutil.copy2(rts_template / "RTSUnit.cs", project_dir / files[12])
        shutil.copy2(rts_template / "LICENSE", project_dir / files[13])
        shutil.copy2(rts_template / "README.md", project_dir / files[14])
        save_template = TEMPLATES_DIR / "save_load"
        shutil.copy2(save_template / "DataPersistenceManager.cs", project_dir / files[15])
        shutil.copy2(save_template / "FileDataHandler.cs", project_dir / files[16])
        shutil.copy2(save_template / "IDataPersistence.cs", project_dir / files[17])
        shutil.copy2(save_template / "GameData.cs", project_dir / files[18])
        shutil.copy2(save_template / "AttributesData.cs", project_dir / files[19])
        shutil.copy2(save_template / "SerializableDictionary.cs", project_dir / files[20])
        shutil.copy2(save_template / "LICENSE.md", project_dir / files[21])
        shutil.copy2(save_template / "README.md", project_dir / files[22])
        obsolete_settings = project_dir / "Assets" / "Editor" / "AnimationImportSettings.cs"
        if obsolete_settings.exists():
            obsolete_settings.unlink()

        report = {
            "engine": "unity",
            "project_id": project_id,
            "product": product,
            "company": company,
            "exe_name": exe_name,
            "pinned_editor": pinned_version,
            "installed_editor": installed_version,
            "editor_path": str(editor) if editor else None,
            "version_match": bool(editor and installed_version == pinned_version),
            "build_available": editor is not None,
            "generated_at": _utcnow(),
            "files": [str(project_dir / path) for path in files],
            "template_kind": template_kind,
            "imported_assets": len(imported.get("assets") or []),
            "imported_animations": len(imported.get("animations") or []),
            "imported_audio": len(imported.get("audio") or []),
            "normalisation": imported.get("normalisation"),
            "composition": imported.get("composition"),
            "import_roles": roles,
            "import_errors": imported.get("errors") or [],
            "capability_modules": [item.get("module_id") for item in assembly_caps
                                   if item.get("module_id")],
            "rts_selection_enabled": rts_enabled,
            "rts_selection_module": ("MOD-lexonegit-unity-rts-selection"
                                     if rts_enabled else None),
            "save_load_enabled": save_enabled,
            "save_load_module": ("MOD-shapedbyrainstudios-save-load-system"
                                 if save_enabled else None),
            "warnings": warnings,
        }
        status_path = project_dir / "unity-adapter.json"
        if status_path.exists():
            try:
                previous = json.loads(status_path.read_text(encoding="utf-8"))
            except Exception:
                previous = {}
            for key in ("builds", "last_build", "last_screenshot", "last_webgl_smoke"):
                if key in previous:
                    report[key] = previous[key]
        status_path.write_bytes(
            (json.dumps(report, indent=2) + "\n").encode("utf-8")
        )
        return report

    # -- build -------------------------------------------------------------
    def _run_unity(self, command: list[str], cwd: Path, log_path: Path, timeout: int) -> tuple[int, str]:
        started = time.time()
        try:
            process = subprocess.run(
                command, cwd=str(cwd), capture_output=True, text=True, timeout=timeout
            )
            output = (process.stdout or "") + (process.stderr or "")
            return process.returncode, output
        except subprocess.TimeoutExpired as exc:
            output = ((exc.stdout or "") if isinstance(exc.stdout, str) else "") + "\nTIMEOUT"
            return 124, output
        finally:
            _ = started

    def _run_player(self, command: list[str], cwd: Path, timeout: int) -> tuple[int, str]:
        try:
            process = subprocess.run(
                command, cwd=str(cwd), capture_output=True, text=True, timeout=timeout
            )
            return process.returncode, (process.stdout or "") + (process.stderr or "")
        except subprocess.TimeoutExpired:
            return 124, "TIMEOUT"

    def build(self, blueprint_store, project_id: str, target: str = "windows") -> dict:
        target = (target or "windows").lower()
        if target not in {"windows", "webgl", "linux", "macos"}:
            raise UnityError(f"unsupported Unity build target: {target}")
        project = self.project(blueprint_store, project_id)
        assembly.assert_ready(project.get("blueprint"))
        project_dir = Path(project["directory"])
        report = self.generate(blueprint_store, project_id)
        editor = Path(report["editor_path"]) if report.get("editor_path") else None
        if not editor or not editor.exists():
            raise UnityError("Unity editor is not installed or located")
        exe_name = report["exe_name"]
        stem = Path(exe_name).stem
        executable_names: set[str] = set()
        executable_prefixes: tuple[str, ...] = ()

        if target == "windows":
            build_dir = project_dir / WINDOWS_BUILD
            artifact = build_dir / exe_name
            if artifact.exists():
                artifact.unlink()
            log_path = project_dir / "Builds" / "unity-build.log"
            package_path = project_dir / "Builds" / (stem + "-windows.zip")
            execute_method = "ProjectBuilder.BuildWindows"
        elif target == "webgl":
            build_dir = project_dir / "Builds" / "WebGL"
            if build_dir.exists():
                shutil.rmtree(build_dir, ignore_errors=True)
            artifact = build_dir / "index.html"
            log_path = project_dir / "Builds" / "unity-build-webgl.log"
            package_path = project_dir / "Builds" / (stem + "-webgl.zip")
            execute_method = "ProjectBuilder.BuildWebGL"
        elif target == "linux":
            build_dir = project_dir / "Builds" / "Linux"
            if build_dir.exists():
                shutil.rmtree(build_dir, ignore_errors=True)
            artifact = build_dir / stem
            log_path = project_dir / "Builds" / "unity-build-linux.log"
            package_path = project_dir / "Builds" / (stem + "-linux.zip")
            execute_method = "ProjectBuilder.BuildLinux"
            executable_names = {stem}
        else:
            build_dir = project_dir / "Builds" / "macOS"
            if build_dir.exists():
                shutil.rmtree(build_dir, ignore_errors=True)
            artifact = build_dir / (stem + ".app")
            log_path = project_dir / "Builds" / "unity-build-macos.log"
            package_path = project_dir / "Builds" / (stem + "-macos.zip")
            execute_method = "ProjectBuilder.BuildMacOS"
            executable_prefixes = (f"{stem}.app/Contents/MacOS/",)

        log_path.parent.mkdir(parents=True, exist_ok=True)
        command = [
            str(editor),
            "-batchmode",
            "-nographics",
            "-quit",
            "-projectPath", str(project_dir),
            "-executeMethod", execute_method,
            "-logFile", str(log_path),
        ]
        started = time.time()
        code, output = self.runner(command, project_dir, log_path, self.timeout)
        duration = time.time() - started
        log_tail = ""
        if log_path.exists():
            log_tail = log_path.read_text(encoding="utf-8", errors="replace")[-4000:]
        if code != 0 or not artifact.exists():
            raise UnityError(
                f"Unity {target} build failed (exit {code}). "
                + (log_tail[-1500:] or output[-1500:])
            )
        credits = game_credits.write(project, "unity", build_dir, target)
        _zip_folder(build_dir, package_path,
                    executable_names=executable_names,
                    executable_prefixes=executable_prefixes)
        result = {
            "engine": "unity",
            "target": target,
            "ok": True,
            "editor": str(editor),
            "installed_editor": report.get("installed_editor"),
            "pinned_editor": report.get("pinned_editor"),
            "version_match": report.get("version_match"),
            "artifact_path": str(package_path),
            "artifact_bytes": package_path.stat().st_size,
            "artifact_sha256": _hash_file(package_path),
            "build_dir": str(build_dir),
            "log_path": str(log_path),
            "duration_seconds": round(duration, 2),
            "finished_at": _utcnow(),
            "warnings": report.get("warnings") or [],
            **game_credits.noted(credits),
        }
        if target == "windows":
            result["executable_path"] = str(artifact)
        elif target == "webgl":
            result["web_index"] = str(artifact)
        elif target == "linux":
            result["executable_path"] = str(artifact)
        else:
            result["app_bundle"] = str(artifact)
        status_path = project_dir / "unity-adapter.json"
        try:
            status = json.loads(status_path.read_text(encoding="utf-8"))
        except Exception:
            status = report
        status["last_build"] = result
        builds = status.setdefault("builds", {})
        builds[target] = result
        status_path.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
        return result

    # -- screenshot --------------------------------------------------------
    def screenshot(self, blueprint_store, project_id: str, timeout: int = 180,
                   mode: str = "final") -> dict:
        mode = str(mode or "final").lower()
        if mode not in ("final", "render"):
            raise UnityError("screenshot mode must be final or render")
        project = self.project(blueprint_store, project_id)
        project_dir = Path(project["directory"])
        status_path = project_dir / "unity-adapter.json"
        try:
            data = json.loads(status_path.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        last_build = data.get("last_build") or {}
        windows_build = (data.get("builds") or {}).get("windows") or {}
        candidate = windows_build.get("executable_path")
        executable = Path(candidate) if candidate else None
        if (executable is None or not executable.is_file()) and last_build.get("target") in (None, "windows"):
            candidate = last_build.get("executable_path")
            executable = Path(candidate) if candidate else None
        if executable is None or not executable.is_file():
            exe_name = data.get("exe_name") or "outpost-7.exe"
            executable = project_dir / WINDOWS_BUILD / exe_name
        if not executable.is_file():
            raise UnityError("no Windows player executable; run unity.build first")
        shots_dir = project_dir / "screenshots"
        shots_dir.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        png_path = shots_dir / f"{executable.stem}-{stamp}.png"
        log_path = shots_dir / f"{executable.stem}-{stamp}-player.log"
        command = [
            str(executable),
            "-dex-screenshot", str(png_path),
            "-dex-screenshot-mode", mode,
            "-screen-width", "1280",
            "-screen-height", "720",
            "-screen-fullscreen", "0",
            "-logFile", str(log_path),
        ]
        code, output = self.screenshot_runner(command, project_dir, timeout)
        if not png_path.exists() or png_path.stat().st_size < 24:
            log_tail = ""
            if log_path.exists():
                log_tail = log_path.read_text(encoding="utf-8", errors="replace")[-1500:]
            raise UnityError(
                f"headless screenshot failed (exit {code}). " + (log_tail or output[-1500:])
            )
        payload = png_path.read_bytes()
        width, height = _png_size(payload)
        result = {
            "engine": "unity",
            "ok": True,
            "screenshot_path": str(png_path),
            "bytes": png_path.stat().st_size,
            "sha256": _hash_file(png_path),
            "width": width,
            "height": height,
            "captured_at": _utcnow(),
            "capture_mode": mode,
            "includes_ui": mode == "final",
            "player_log": str(log_path),
        }
        context = visual_regression.reference_context(project_dir)
        reference = context["reference"]
        if reference.exists():
            try:
                result["visual_regression"] = visual_regression.compare_with_settings(
                    project_dir, reference, png_path,
                    diff_path=project_dir / "references" / "diff.png",
                )
            except visual_regression.VisualRegressionError as exc:
                result["visual_regression"] = {"status": "error", "error": str(exc)}
        else:
            result["visual_regression"] = {"status": "no_reference"}
        data["last_screenshot"] = result
        data.setdefault("project_id", project_id)
        status_path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        return result

    def sequence(self, blueprint_store, project_id: str, *,
                 count: int = 6, fps: float = 4.0,
                 timeout: int = 240, mode: str = "render") -> dict:
        mode = str(mode or "render").lower()
        if mode not in ("render", "final"):
            raise UnityError("sequence mode must be render or final")
        count, fps = engine_capture.clamp_sequence(count, fps)
        project = self.project(blueprint_store, project_id)
        project_dir = Path(project["directory"])
        status_path = project_dir / "unity-adapter.json"
        try:
            data = json.loads(status_path.read_text(encoding="utf-8"))
        except Exception:
            data = {}
        last_build = data.get("last_build") or {}
        windows_build = (data.get("builds") or {}).get("windows") or {}
        candidate = windows_build.get("executable_path")
        executable = Path(candidate) if candidate else None
        if (executable is None or not executable.is_file()) and last_build.get("target") in (None, "windows"):
            candidate = last_build.get("executable_path")
            executable = Path(candidate) if candidate else None
        if executable is None or not executable.is_file():
            exe_name = data.get("exe_name") or "outpost-7.exe"
            executable = project_dir / WINDOWS_BUILD / exe_name
        if not executable.is_file():
            raise UnityError("no Windows player executable; run unity.build first")
        output_dir = engine_capture.sequence_output_dir(project_dir)
        log_path = output_dir / "player.log"
        command = [
            str(executable),
            "-dex-sequence-dir", str(output_dir),
            "-dex-sequence-count", str(count),
            "-dex-sequence-fps", str(fps),
            "-dex-sequence-mode", mode,
            "-screen-width", "1280",
            "-screen-height", "720",
            "-screen-fullscreen", "0",
            "-logFile", str(log_path),
        ]
        code, output = self.screenshot_runner(command, project_dir, timeout)
        frames = engine_capture.collect_frames(output_dir, fps)
        first_width = frames[0]["width"] if frames else None
        first_height = frames[0]["height"] if frames else None
        result = {
            "schema": engine_capture.SEQUENCE_SCHEMA,
            "engine": "unity",
            "target": "windows",
            "ok": bool(code == 0 and len(frames) >= 2),
            "capture_mode": mode,
            "includes_ui": mode == "final",
            "deterministic": True,
            "frame_count": len(frames),
            "fps": fps,
            "width": first_width,
            "height": first_height,
            "sequence_path": str(output_dir / "sequence.json"),
            "output_dir": str(output_dir),
            "frames": frames,
            "exit_code": code,
            "output_tail": (output or "")[-2000:],
            "warnings": ([] if code == 0 else [
                f"Unity sequence player exited {code}"
            ]),
            "finished_at": _utcnow(),
        }
        engine_capture.write_sequence(output_dir, result)
        data["last_sequence"] = result
        data["sequences"] = {**(data.get("sequences") or {}), "windows": result}
        data.setdefault("project_id", project_id)
        status_path.write_text(json.dumps(data, indent=2) + "\n",
                               encoding="utf-8")
        if not result["ok"]:
            raise UnityError(
                f"Unity sequence capture failed (exit {code}): "
                + ((output or "")[-1000:] or "no frames were written"))
        return result

    # -- webgl smoke -------------------------------------------------------
    def webgl_smoke(self, blueprint_store, project_id: str, timeout: int = 180) -> dict:
        project = self.project(blueprint_store, project_id)
        project_dir = Path(project["directory"])
        build_dir = project_dir / "Builds" / "WebGL"
        if not (build_dir / "index.html").exists():
            raise UnityError("no WebGL build; run unity.build.webgl first")
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        screenshot = project_dir / "screenshots" / f"webgl-{stamp}.png"
        result = dict(self.smoke_runner(build_dir, screenshot, timeout=timeout))
        result.setdefault("screenshot_path", str(screenshot))
        result["build_dir"] = str(build_dir)
        result.setdefault("ok", False)
        smoke_dir = project_dir / "webgl"
        smoke_dir.mkdir(parents=True, exist_ok=True)
        (smoke_dir / "smoke.json").write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
        status_path = project_dir / "unity-adapter.json"
        try:
            status = json.loads(status_path.read_text(encoding="utf-8"))
        except Exception:
            status = {}
        status["last_webgl_smoke"] = result
        status_path.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
        if not result.get("ok"):
            raise UnityError("WebGL smoke test failed: " +
                             ", ".join(result.get("console_errors") or ["frame did not render"]))
        return result

    def status(self, blueprint_store, project_id: str) -> dict:
        project = self.project(blueprint_store, project_id)
        project_dir = Path(project["directory"])
        path = project_dir / "unity-adapter.json"
        if not path.exists():
            return {"project_id": project_id, "generated": False, "build": None}
        data = json.loads(path.read_text(encoding="utf-8"))
        data["generated"] = True
        screenshots = sorted((project_dir / "screenshots").glob("*.png"),
                             key=lambda p: p.stat().st_mtime)
        if screenshots:
            data["last_screenshot_path"] = str(screenshots[-1])
        return data
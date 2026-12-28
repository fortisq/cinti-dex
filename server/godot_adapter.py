"""Cinti DEX - Godot 4 adapter.

Generates a Godot project from a blueprint, imports DEX assets through the same
Blender normalisation used by the Unity adapter, and exports a headless release
build with the installed Godot editor and export templates.

Owned files:

    Godot/project.godot
    Godot/main.tscn
    Godot/main.gd
    Godot/export_presets.cfg
    Godot/assets/outpost/import-manifest.json
    Godot/assets/outpost/composition.json
    Godot/Builds/<target>/...
    godot-adapter.json

Final builds are refused when no DEX models were imported, so a prototype made
of untextured primitives cannot be released through this adapter.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shlex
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
import wsl_util
import macos_verify
from blender_normalizer import BlenderNormalizer, NormalisationError

GODOT_PROJECT = Path("Godot")
TEMPLATES_DIR = Path(__file__).resolve().parent / "godot_templates"
SUPPORTED_TARGETS = {"windows", "linux", "macos", "web"}
PRESET_NAMES = {
    "windows": "Windows Desktop",
    "linux": "Linux/X11",
    "macos": "macOS",
    "web": "Web",
}
MODEL_ROLES = ("player", "enemy", "crate", "tree", "banner", "rock")
DIALOGUE_MODULE = "MOD-rakugoteam-rakugo-dialogue-system"


class GodotError(RuntimeError):
    pass


def _utcnow() -> str:
    return engine_capture.utcnow()


def _slug(text: str, limit: int = 40) -> str:
    return engine_capture.slug(text, limit)


def _hash_file(path: Path) -> str:
    return engine_capture.hash_file(path)


def _png_size(data: bytes) -> tuple[int | None, int | None]:
    return engine_capture.png_size(data)


def _gd(text: str) -> str:
    return (text or "").replace("\\", "\\\\").replace('"', '\\"')


def _cfg(text: str) -> str:
    return _gd(text)


def _zip_folder(folder: Path, output: Path, *,
                executable_names: set[str] | None = None) -> None:
    packaging.zip_folder(folder, output, executable_names=executable_names,
                         executable_suffixes={".x86_64", ".sh"})


def _version_key(path: Path) -> tuple:
    parts = re.findall(r"\d+", path.as_posix())
    return tuple(int(part) for part in parts[-4:])


def _feature_for(version: str) -> str:
    match = re.match(r"(\d+)\.(\d+)", version or "")
    return f"{match.group(1)}.{match.group(2)}" if match else "4.7"


class GodotAdapter:
    def __init__(self, editor_path: str | Path | None = None,
                 runner: Callable[[list[str], Path, Path, int], tuple[int, str]] | None = None,
                 smoke_runner: Callable[[list[str], Path, int, dict], tuple[int, str]] | None = None,
                 timeout: int = 900,
                 normaliser: BlenderNormalizer | None = None,
                 wsl_runner: Callable[[list[str], Path, Path, int], tuple[int, str]] | None = None,
                 wsl_distro: str | None = None):
        self.editor_path = Path(editor_path) if editor_path else None
        self.runner = runner or self._run_godot
        self.smoke_runner = smoke_runner or self._run_smoke
        self.wsl_runner = wsl_runner or self._run_wsl_command
        self.wsl_distro = wsl_distro or os.environ.get("DEX_WSL_DISTRO") or "dexlinux"
        self.timeout = timeout
        self.normaliser = normaliser or BlenderNormalizer()

    @staticmethod
    def _wsl_path(path: Path | str) -> str:
        return wsl_util.wsl_path(path)

    def _run_wsl(self, script: str, cwd: Path, log_path: Path,
                 timeout: int) -> tuple[int, str]:
        command = [
            "wsl.exe", "-d", self.wsl_distro, "--", "bash", "-lc",
            "export HOME=/root; export PATH=/usr/local/sbin:/usr/local/bin:"
            "/usr/sbin:/usr/bin:/sbin:/bin; " + script,
        ]
        return self.wsl_runner(command, cwd, log_path, timeout)

    def _run_wsl_command(self, command: list[str], cwd: Path, log_path: Path,
                         timeout: int) -> tuple[int, str]:
        log_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            process = subprocess.run(command, cwd=str(cwd), capture_output=True,
                                     text=True, timeout=timeout)
        except subprocess.TimeoutExpired:
            log_path.write_text("TIMEOUT\n", encoding="utf-8")
            return 124, "TIMEOUT"
        output = (process.stdout or "") + (process.stderr or "")
        log_path.write_text(output, encoding="utf-8")
        return process.returncode, output

    # -- editor detection --------------------------------------------------
    def detect_editor(self) -> tuple[Path | None, str | None]:
        if self.editor_path and self.editor_path.exists():
            return self.editor_path, self._version_from_path(self.editor_path)
        for env_name in ("GODOT_EDITOR", "GODOT"):
            value = os.environ.get(env_name)
            if value and Path(value).exists():
                path = Path(value)
                return path, self._version_from_path(path)
        candidates: list[Path] = []
        roots = [
            Path("G:/Engines"),
            Path("C:/Program Files/Godot"),
            Path(os.environ.get("LOCALAPPDATA", "")) / "Godot",
            Path(os.environ.get("USERPROFILE", "")) / "Godot",
        ]
        for root in roots:
            if not root.exists():
                continue
            for pattern in ("godot-*/bin/godot.*.console.exe",
                            "godot-*/bin/godot.*.exe",
                            "Godot*/godot*.exe",
                            "*/godot*.exe"):
                candidates.extend(root.glob(pattern))
        found = shutil.which("godot") or shutil.which("godot4")
        if found:
            candidates.append(Path(found))
        candidates = [path for path in candidates if path.exists()]
        if not candidates:
            return None, None
        def sort_key(path: Path) -> tuple:
            console = 1 if path.name.endswith(".console.exe") else 0
            return (console,) + _version_key(path)
        candidates.sort(key=sort_key, reverse=True)
        path = candidates[0]
        return path, self._version_from_path(path)

    @staticmethod
    def _version_from_path(path: Path) -> str | None:
        match = re.search(r"godot[-_ ]?(\d+\.\d+(?:\.\d+)?)", path.as_posix(), re.I)
        if match:
            return match.group(1)
        match = re.search(r"(\d+\.\d+(?:\.\d+)?)", path.as_posix())
        return match.group(1) if match else None

    def _run_godot(self, command: list[str], cwd: Path, log_path: Path,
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
        return asset_import.resolve_asset_bytes(project_dir, asset, error=GodotError)

    @staticmethod
    def _infer_role(asset: dict, asset_type: str) -> str:
        return asset_import.infer_role(asset, asset_type)

    @staticmethod
    def _target_height(role: str) -> float:
        return asset_import.target_height(role)

    def _import_assets(self, project_dir: Path, document: dict) -> dict:
        godot_dir = project_dir / GODOT_PROJECT
        asset_root = godot_dir / "assets" / "outpost"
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
            return asset_type or "other"

        def unique_stem(base: str) -> str:
            candidate = base
            suffix = 2
            while candidate.lower() in used_stems:
                candidate = f"{base}-{suffix}"
                suffix += 1
            used_stems.add(candidate.lower())
            return candidate

        # Clips go into the model file, posed for that character's own skeleton.
        clip_sources: dict[str, dict[str, Path]] = {}
        for asset in selected:
            if not isinstance(asset, dict) or asset.get("type") != "animation":
                continue
            clip_role = self._infer_role(asset, "animation")
            owner = clip_role.split("_", 1)[0]
            if "_" not in clip_role or clip_role in clip_sources.get(owner, {}):
                continue
            try:
                data, _source, ext = self._asset_bytes(project_dir, asset)
            except GodotError:
                continue  # process() reports it
            clip_path = project_dir / "ImportSources" / "Animations" / (clip_role + ext)
            clip_path.parent.mkdir(parents=True, exist_ok=True)
            clip_path.write_bytes(data)
            clip_sources.setdefault(owner, {})[clip_role] = clip_path

        def process(asset: dict, source_override: str | None = None,
                    generated_id: str | None = None) -> None:
            asset_type = asset.get("type") or "other"
            try:
                if source_override:
                    source_path = Path(source_override)
                    if not source_path.is_absolute():
                        source_path = project_dir / source_override
                    if not source_path.exists():
                        raise GodotError(f"generated asset source not found: {source_override}")
                    data = source_path.read_bytes()
                    source = str(source_path)
                    ext = source_path.suffix.lower()
                else:
                    data, source, ext = self._asset_bytes(project_dir, asset)
            except GodotError as exc:
                errors.append(str(exc))
                return
            stem = _slug(Path(asset.get("dex", {}).get("member_path")
                              or asset.get("path") or asset.get("name") or "asset").stem)
            role = self._infer_role(asset, asset_type)
            record_type = type_for(asset_type)
            if record_type == "model":
                raw_dir = project_dir / "ImportSources" / "Models"
                raw_dir.mkdir(parents=True, exist_ok=True)
                raw_path = raw_dir / (stem + ext)
                raw_path.write_bytes(data)
                final_stem = unique_stem(stem)
                clips = clip_sources.get(role) or {}
                suffix = ".glb" if clips else ".fbx"
                output = asset_root / "models" / (final_stem + suffix)
                stale = output.with_suffix(".fbx" if clips else ".glb")
                for old in (stale, Path(str(stale) + ".import")):
                    old.unlink(missing_ok=True)
                extra = {"animations": list(clips.values())} if clips else {}
                report_path = asset_root / "normalisation" / (final_stem + ".json")
                try:
                    normalisation = self.normaliser.normalize(
                        raw_path, output,
                        role=role,
                        target_height=self._target_height(role),
                        report_path=report_path,
                        **extra,
                    )
                except NormalisationError as exc:
                    errors.append(f"normalisation failed for {asset.get('id')}: {exc}")
                    return
                resource = f"res://assets/outpost/models/{final_stem}{suffix}"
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
                    "sha256": _hash_file(output),
                    "licence_id": asset.get("licence_id"),
                    "normalisation": normalisation,
                    "clips": {name: path.stem for name, path in clips.items()},
                }
                records.append(record)
                models.append(record)
            else:
                folder = folder_for.get(asset_type, "other")
                final_stem = unique_stem(stem)
                filename = final_stem + ext
                resource = f"res://assets/outpost/{folder}/{filename}"
                destination = asset_root / folder / filename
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
            non_ground = [entry for entry in textures if entry["role"] != "ground"]
            roles["atlas"] = (non_ground[0] if non_ground else textures[0])["resource"]
        if "ground" not in roles and textures:
            ground = [entry for entry in textures if entry["role"] == "ground"]
            roles["ground"] = (ground[0] if ground else textures[0])["resource"]
        for role in ("crate", "tree", "banner", "rock"):
            if role not in roles:
                prop = next((entry for entry in models if entry["role"] == "prop"), None)
                if prop:
                    roles[role] = prop["resource"]

        manifest = {
            "schema": "cinti-dex.godot-import/1",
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
                "passed": sum(1 for model in models
                              if (model.get("normalisation") or {}).get("status") == "pass"),
                "failed": sum(1 for model in models
                              if (model.get("normalisation") or {}).get("status") != "pass"),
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
                composition_path = asset_root / "composition.json"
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
            manifest_path = asset_root / "import-manifest.json"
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
            raise GodotError("project has no blueprint")
        if ((project["blueprint"].get("engine") or {}).get("name") or "").lower() != "godot":
            raise GodotError("the project is not configured for Godot")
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
        stem = Path(exe_name).stem

        editor, installed_version = self.detect_editor()
        pinned_version = str(engine.get("version") or "")
        warnings: list[str] = []
        if editor is None:
            warnings.append("Godot editor not found; source generated but build unavailable")
        elif pinned_version and installed_version != pinned_version:
            warnings.append(
                f"pinned editor {pinned_version} is not installed; using {installed_version}"
            )
        project_version = installed_version or pinned_version or "4.7.2"

        project_dir = Path(project["directory"])
        godot_dir = project_dir / GODOT_PROJECT
        (godot_dir / "assets" / "outpost").mkdir(parents=True, exist_ok=True)

        assembly_plan = (document.get("assembly")
                         if isinstance(document.get("assembly"), dict) else {})
        assembly_caps = [item for item in (assembly_plan.get("capabilities") or [])
                         if isinstance(item, dict)]
        dialogue_capability = next(
            (item for item in assembly_caps if item.get("id") == "dialogue"), None)
        dialogue_enabled = bool(
            dialogue_capability
            and dialogue_capability.get("status") == "ready"
            and dialogue_capability.get("module_id") == DIALOGUE_MODULE)
        if dialogue_capability and not dialogue_enabled:
            warnings.append(
                "dialogue is selected but no Godot adapter integration is wired for "
                f"module {dialogue_capability.get('module_id')!r}")

        project_template = (TEMPLATES_DIR / "project.godot.tmpl").read_text(encoding="utf-8")
        dialogue_settings = ""
        dialogue_autoload = ""
        if dialogue_enabled:
            dialogue_settings = (
                f'addons/rakugo/game_version="{version}"\n'
                'addons/rakugo/narrator_name="narrator"\n'
                "addons/rakugo/debug=false\n"
                'addons/rakugo/save_folder="user://saves"'
            )
            dialogue_autoload = (
                "[autoload]\n\n"
                'Rakugo="*res://addons/Rakugo/Rakugo.gd"\n'
            )
        project_text = (project_template
                        .replace("__PRODUCT__", _gd(product))
                        .replace("__DESCRIPTION__", _gd(identity.get("logline") or ""))
                        .replace("__VERSION__", _gd(version))
                        .replace("__FEATURE__", _feature_for(project_version))
                        .replace("__DIALOGUE_SETTINGS__", dialogue_settings)
                        .replace("__DIALOGUE_AUTOLOAD__", dialogue_autoload))
        (godot_dir / "project.godot").write_text(project_text, encoding="utf-8")

        scene_template = (TEMPLATES_DIR / "main.tscn").read_text(encoding="utf-8")
        (godot_dir / "main.tscn").write_text(scene_template, encoding="utf-8")

        script_template = (TEMPLATES_DIR / "main.gd.tmpl").read_text(encoding="utf-8")
        script_text = (script_template
                       .replace("__PRODUCT__", _gd(product))
                       .replace("__VERSION__", _gd(version))
                       .replace("__DIALOGUE_ENABLED__",
                                "true" if dialogue_enabled else "false"))
        (godot_dir / "main.gd").write_text(script_text, encoding="utf-8")

        game_script = godot_dir / "game" / "game.gd"
        if not game_script.exists():
            # Owned by the coder step (or the user): created once, never replaced.
            game_script.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(TEMPLATES_DIR / "game" / "game.gd", game_script)

        if dialogue_enabled:
            dialogue_template = TEMPLATES_DIR / "dialogue"
            addon_target = godot_dir / "addons" / "Rakugo"
            if addon_target.exists():
                shutil.rmtree(addon_target)
            shutil.copytree(dialogue_template / "Rakugo", addon_target)
            shutil.copy2(dialogue_template / "LICENSE", addon_target / "LICENSE")
            shutil.copy2(dialogue_template / "README.md", addon_target / "README.md")
            script_target = godot_dir / "dialogue"
            script_target.mkdir(parents=True, exist_ok=True)
            shutil.copy2(dialogue_template / "outpost_dialogue.rk",
                         script_target / "outpost_dialogue.rk")
            (script_target / "MODULE.json").write_text(json.dumps({
                "module_id": DIALOGUE_MODULE,
                "name": "rakugoteam/Rakugo-Dialogue-System",
                "capability": "dialogue",
                "licence": "MIT",
                "source_url": "https://github.com/rakugoteam/Rakugo-Dialogue-System",
                "version": "2.3",
                "runtime": "res://addons/Rakugo/Rakugo.gd",
                "script": "res://dialogue/outpost_dialogue.rk",
                "integration": "DEX Godot adapter",
            }, indent=2) + "\n", encoding="utf-8")

        imported = self._import_assets(project_dir, document)
        presets_template = (TEMPLATES_DIR / "export_presets.cfg.tmpl").read_text(encoding="utf-8")
        presets_text = (presets_template
                        .replace("__INCLUDE_FILTER__", "*.rk" if dialogue_enabled else "")
                        .replace("__EXE__", _cfg(exe_name))
                        .replace("__STEM__", _cfg(stem))
                        .replace("__PRODUCT__", _cfg(product))
                        .replace("__COMPANY__", _cfg(company))
                        .replace("__DESCRIPTION__", _cfg(identity.get("logline") or ""))
                        .replace("__VERSION__", _cfg(version)))
        (godot_dir / "export_presets.cfg").write_text(presets_text, encoding="utf-8")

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
            godot_dir / "project.godot",
            godot_dir / "main.tscn",
            godot_dir / "main.gd",
            game_script,
            godot_dir / "export_presets.cfg",
        ]
        manifest_path = godot_dir / "assets" / "outpost" / "import-manifest.json"
        if manifest_path.exists():
            files.append(manifest_path)
        composition_path = godot_dir / "assets" / "outpost" / "composition.json"
        if composition_path.exists():
            files.append(composition_path)
        if dialogue_enabled:
            files.extend([
                godot_dir / "addons" / "Rakugo" / "Rakugo.gd",
                godot_dir / "addons" / "Rakugo" / "LICENSE",
                godot_dir / "dialogue" / "outpost_dialogue.rk",
                godot_dir / "dialogue" / "MODULE.json",
            ])

        report = {
            "engine": "godot",
            "project_id": project_id,
            "product": product,
            "company": company,
            "version": version,
            "exe_name": exe_name,
            "project_dir": str(godot_dir),
            "pinned_version": pinned_version,
            "installed_version": installed_version,
            "editor_path": str(editor) if editor else None,
            "version_match": bool(editor and (not pinned_version or installed_version == pinned_version)),
            "build_available": editor is not None,
            "generated_at": _utcnow(),
            "files": [str(path) for path in files],
            "template_kind": "imported" if imported.get("models") else "prototype",
            "imported_assets": len(imported.get("assets") or []),
            "imported_models": len(imported.get("models") or []),
            "imported_textures": len(imported.get("textures") or []),
            "imported_animations": len(imported.get("animations") or []),
            "imported_audio": len(imported.get("audio") or []),
            "normalisation": imported.get("normalisation"),
            "composition": imported.get("composition"),
            "import_roles": roles,
            "import_errors": imported.get("errors") or [],
            "dialogue_enabled": dialogue_enabled,
            "dialogue_module": DIALOGUE_MODULE if dialogue_enabled else None,
            "capability_modules": [item.get("module_id") for item in assembly_caps
                                   if item.get("module_id")],
            "warnings": warnings,
        }
        status_path = project_dir / "godot-adapter.json"
        if status_path.exists():
            try:
                previous = json.loads(status_path.read_text(encoding="utf-8"))
            except Exception:
                previous = {}
            for key in ("builds", "last_build", "last_import", "last_smoke",
                        "smokes", "last_screenshot", "screenshots"):
                if key in previous:
                    report[key] = previous[key]
        status_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        return report

    # -- import ------------------------------------------------------------
    def _import(self, project_dir: Path, report: dict,
                timeout: int | None = None) -> dict:
        editor = Path(report["editor_path"]) if report.get("editor_path") else None
        if not editor or not editor.exists():
            raise GodotError("Godot editor is not installed or located")
        godot_dir = Path(report["project_dir"])
        log_path = godot_dir / "Builds" / "godot-import.log"
        log_path.parent.mkdir(parents=True, exist_ok=True)
        command = [str(editor), "--headless", "--path", str(godot_dir), "--import"]
        started = time.time()
        code, output = self.runner(command, godot_dir, log_path, timeout or self.timeout)
        duration = time.time() - started
        text = ""
        if log_path.exists():
            text = log_path.read_text(encoding="utf-8", errors="replace")
        if not text:
            text = output or ""
        error_lines = [line.strip() for line in text.splitlines()
                       if "ERROR:" in line or "SCRIPT ERROR:" in line]
        if code != 0:
            raise GodotError(
                f"Godot import failed (exit {code}). " + (text[-1500:] or output[-1500:])
            )
        result = {
            "engine": "godot",
            "ok": True,
            "exit_code": code,
            "duration_seconds": round(duration, 2),
            "log_path": str(log_path),
            "models": report.get("imported_models", 0),
            "textures": report.get("imported_textures", 0),
            "animations": report.get("imported_animations", 0),
            "audio": report.get("imported_audio", 0),
            "errors": error_lines[:20],
            "finished_at": _utcnow(),
        }
        status_path = project_dir / "godot-adapter.json"
        try:
            status = json.loads(status_path.read_text(encoding="utf-8"))
        except Exception:
            status = report
        status["last_import"] = result
        status_path.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
        return result

    def import_assets(self, blueprint_store, project_id: str,
                      timeout: int | None = None) -> dict:
        project = self.project(blueprint_store, project_id)
        report = self.generate(blueprint_store, project_id)
        return self._import(Path(project["directory"]), report, timeout=timeout)

    # -- build -------------------------------------------------------------
    def _target_paths(self, godot_dir: Path, report: dict, target: str) -> dict:
        stem = Path(report["exe_name"]).stem
        if target == "windows":
            build_dir = godot_dir / "Builds" / "Windows"
            artifact = build_dir / report["exe_name"]
            package = godot_dir / "Builds" / (stem + "-windows.zip")
            executable_names = {report["exe_name"]}
        elif target == "linux":
            build_dir = godot_dir / "Builds" / "Linux"
            artifact = build_dir / (stem + ".x86_64")
            package = godot_dir / "Builds" / (stem + "-linux.zip")
            executable_names = {stem + ".x86_64"}
        elif target == "macos":
            build_dir = godot_dir / "Builds" / "macOS"
            artifact = build_dir / (stem + ".zip")
            package = godot_dir / "Builds" / (stem + "-macos.zip")
            executable_names = set()
        else:
            build_dir = godot_dir / "Builds" / "Web"
            artifact = build_dir / "index.html"
            package = godot_dir / "Builds" / (stem + "-web.zip")
            executable_names = set()
        return {"build_dir": build_dir, "artifact": artifact,
                "package": package, "executable_names": executable_names}

    def build(self, blueprint_store, project_id: str, target: str = "windows",
              timeout: int | None = None) -> dict:
        target = (target or "windows").lower()
        if target not in SUPPORTED_TARGETS:
            raise GodotError(f"unsupported Godot build target: {target}")
        project = self.project(blueprint_store, project_id)
        assembly.assert_ready(project.get("blueprint"))
        project_dir = Path(project["directory"])
        report = self.generate(blueprint_store, project_id)
        if not report.get("imported_models"):
            raise GodotError(
                "refusing to build: no DEX models were imported, so the build would "
                "contain untextured stand-ins"
            )
        editor = Path(report["editor_path"]) if report.get("editor_path") else None
        if not editor or not editor.exists():
            raise GodotError("Godot editor is not installed or located")
        import_result = self._import(project_dir, report, timeout=timeout)
        godot_dir = Path(report["project_dir"])
        paths = self._target_paths(godot_dir, report, target)
        build_dir = paths["build_dir"]
        artifact = paths["artifact"]
        if build_dir.exists():
            shutil.rmtree(build_dir, ignore_errors=True)
        build_dir.mkdir(parents=True, exist_ok=True)
        log_path = godot_dir / "Builds" / f"godot-build-{target}.log"
        command = [
            str(editor),
            "--headless",
            "--path", str(godot_dir),
            "--export-release", PRESET_NAMES[target],
            str(artifact),
        ]
        started = time.time()
        code, output = self.runner(command, godot_dir, log_path, timeout or self.timeout)
        duration = time.time() - started
        log_tail = ""
        if log_path.exists():
            log_tail = log_path.read_text(encoding="utf-8", errors="replace")[-4000:]
        if code != 0 or not artifact.exists():
            raise GodotError(
                f"Godot {target} build failed (exit {code}). "
                + (log_tail[-1500:] or output[-1500:])
            )
        package = paths["package"]
        credits = game_credits.write(project, "godot", build_dir, target)
        if target == "macos":
            package.parent.mkdir(parents=True, exist_ok=True)
            if package.exists():
                package.unlink()
            shutil.copyfile(artifact, package)
            with zipfile.ZipFile(package, "a", zipfile.ZIP_DEFLATED) as archive:
                archive.write(credits["file"], game_credits.FILE)
        else:
            _zip_folder(build_dir, package,
                        executable_names=paths["executable_names"])
        result = {
            "engine": "godot",
            "target": target,
            "ok": True,
            "editor": str(editor),
            "installed_version": report.get("installed_version"),
            "pinned_version": report.get("pinned_version"),
            "version_match": report.get("version_match"),
            "artifact_path": str(package),
            "artifact_bytes": package.stat().st_size,
            "artifact_sha256": _hash_file(package),
            "build_dir": str(build_dir),
            "log_path": str(log_path),
            "import": import_result,
            "duration_seconds": round(duration, 2),
            "finished_at": _utcnow(),
            "template_kind": report.get("template_kind"),
            "imported_models": report.get("imported_models", 0),
            "warnings": report.get("warnings") or [],
            **game_credits.noted(credits),
        }
        if target == "windows":
            result["executable_path"] = str(artifact)
        elif target == "linux":
            result["executable_path"] = str(artifact)
        elif target == "macos":
            result["app_bundle"] = str(artifact)
        else:
            result["web_index"] = str(artifact)
        status_path = project_dir / "godot-adapter.json"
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
    def smoke(self, blueprint_store, project_id: str, target: str = "windows",
              timeout: int = 180) -> dict:
        target = (target or "windows").lower()
        if target not in SUPPORTED_TARGETS:
            raise GodotError(f"unsupported Godot smoke target: {target}")
        project = self.project(blueprint_store, project_id)
        project_dir = Path(project["directory"])
        status_path = project_dir / "godot-adapter.json"
        if not status_path.exists():
            raise GodotError("Godot source has not been generated")
        status = json.loads(status_path.read_text(encoding="utf-8"))
        build = (status.get("builds") or {}).get(target)
        if not build or not build.get("executable_path"):
            raise GodotError(f"no {target} Godot build is available")
        executable = Path(build["executable_path"])
        if not executable.exists():
            raise GodotError(f"Godot executable is missing: {executable}")
        smoke_dir = project_dir / "godot"
        smoke_dir.mkdir(parents=True, exist_ok=True)
        report_name = ("godot-smoke.json" if target == "windows"
                       else f"godot-smoke-{target}.json")
        report_path = smoke_dir / report_name
        if target == "windows":
            env = os.environ.copy()
            env["DEX_SMOKE_OUT"] = str(report_path)
            command = [str(executable), "--headless", "--quit"]
            code, output = self.smoke_runner(command, executable.parent, timeout, env)
        else:
            build_dir = Path(build.get("build_dir") or executable.parent)
            log_path = smoke_dir / f"godot-smoke-{target}.log"
            script = (
                f"cd {shlex.quote(self._wsl_path(build_dir))} && "
                f"chmod +x {shlex.quote(executable.name)} && "
                f"DEX_SMOKE_OUT={shlex.quote(self._wsl_path(report_path))} "
                f"./{shlex.quote(executable.name)} --headless --quit"
            )
            code, output = self._run_wsl(script, project_dir, log_path, timeout)
        payload = None
        if report_path.exists():
            try:
                payload = json.loads(report_path.read_text(encoding="utf-8"))
            except Exception:
                payload = None
        result = {
            "engine": "godot",
            "target": target,
            "ok": bool(code == 0 and payload and payload.get("engine") == "godot"),
            "exit_code": code,
            "executable_path": str(executable),
            "smoke_path": str(report_path),
            "report": payload,
            "output_tail": (output or "")[-2000:],
            "finished_at": _utcnow(),
        }
        status["last_smoke"] = result
        status["smokes"] = {**(status.get("smokes") or {}), target: result}
        status_path.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
        if not result["ok"]:
            raise GodotError(
                f"Godot smoke test failed (exit {code}): "
                + ((output or "")[-1000:] or "no boot report")
            )
        return result

    def screenshot(self, blueprint_store, project_id: str,
                   timeout: int = 180, target: str = "windows") -> dict:
        target = (target or "windows").lower()
        if target not in SUPPORTED_TARGETS:
            raise GodotError(f"unsupported Godot screenshot target: {target}")
        project = self.project(blueprint_store, project_id)
        project_dir = Path(project["directory"])
        status_path = project_dir / "godot-adapter.json"
        if not status_path.exists():
            raise GodotError("Godot source has not been generated")
        status = json.loads(status_path.read_text(encoding="utf-8"))
        build = (status.get("builds") or {}).get(target)
        if not build or not build.get("executable_path"):
            raise GodotError(f"no {target} Godot build is available")
        executable = Path(build["executable_path"])
        if not executable.exists():
            raise GodotError(f"Godot executable is missing: {executable}")
        screenshots = project_dir / "screenshots"
        screenshots.mkdir(parents=True, exist_ok=True)
        stamp = datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
        prefix = "godot" if target == "windows" else f"godot-{target}"
        path = screenshots / f"{prefix}-{stamp}.png"
        if path.exists():
            path.unlink()
        if target == "windows":
            env = os.environ.copy()
            env["DEX_SCREENSHOT_OUT"] = str(path)
            command = [str(executable), "--resolution", "1280x720",
                       "--position", "0,0"]
            code, output = self.smoke_runner(command, executable.parent, timeout, env)
        else:
            build_dir = Path(build.get("build_dir") or executable.parent)
            log_path = project_dir / "godot" / f"godot-screenshot-{target}.log"
            script = (
                f"cd {shlex.quote(self._wsl_path(build_dir))} && "
                f"chmod +x {shlex.quote(executable.name)} && "
                f"DEX_SCREENSHOT_OUT={shlex.quote(self._wsl_path(path))} "
                f"./{shlex.quote(executable.name)} --resolution 1280x720 "
                "--position 0,0"
            )
            code, output = self._run_wsl(script, project_dir, log_path, timeout)
        data = path.read_bytes() if path.exists() else b""
        width, height = _png_size(data)
        result = {
            "engine": "godot",
            "target": target,
            "ok": bool(data and width and height),
            "capture_mode": "final",
            "includes_ui": True,
            "exit_code": code,
            "screenshot_path": str(path),
            "bytes": len(data),
            "width": width,
            "height": height,
            "executable_path": str(executable),
            "output_tail": (output or "")[-2000:],
            "warnings": ([] if code == 0 else [
                f"Godot did not exit cleanly after the screenshot (exit {code})"
            ]),
            "finished_at": _utcnow(),
        }
        status["last_screenshot"] = result
        status["screenshots"] = {**(status.get("screenshots") or {}), target: result}
        status_path.write_text(json.dumps(status, indent=2) + "\n", encoding="utf-8")
        if not result["ok"]:
            raise GodotError(
                f"Godot screenshot failed (exit {code}): "
                + ((output or "")[-1000:] or "no PNG was written")
            )
        return result

    def sequence(self, blueprint_store, project_id: str, *,
                 count: int = 6, fps: float = 6.0,
                 timeout: int = 240, target: str = "windows") -> dict:
        target = (target or "windows").lower()
        if target not in SUPPORTED_TARGETS:
            raise GodotError(f"unsupported Godot sequence target: {target}")
        count, fps = engine_capture.clamp_sequence(count, fps)
        project = self.project(blueprint_store, project_id)
        project_dir = Path(project["directory"])
        status_path = project_dir / "godot-adapter.json"
        if not status_path.exists():
            raise GodotError("Godot source has not been generated")
        status = json.loads(status_path.read_text(encoding="utf-8"))
        build = (status.get("builds") or {}).get(target)
        if not build or not build.get("executable_path"):
            raise GodotError(f"no {target} Godot build is available")
        executable = Path(build["executable_path"])
        if not executable.exists():
            raise GodotError(f"Godot executable is missing: {executable}")
        output_dir = engine_capture.sequence_output_dir(project_dir)
        if target == "windows":
            env = os.environ.copy()
            env.update({
                "DEX_SEQUENCE_OUT_DIR": str(output_dir),
                "DEX_SEQUENCE_COUNT": str(count),
                "DEX_SEQUENCE_FPS": str(fps),
            })
            command = [str(executable), "--resolution", "1280x720",
                       "--position", "0,0"]
            code, output = self.smoke_runner(
                command, executable.parent, timeout, env)
        else:
            build_dir = Path(build.get("build_dir") or executable.parent)
            log_path = project_dir / "godot" / f"godot-sequence-{target}.log"
            script = (
                f"cd {shlex.quote(self._wsl_path(build_dir))} && "
                f"chmod +x {shlex.quote(executable.name)} && "
                f"DEX_SEQUENCE_OUT_DIR={shlex.quote(self._wsl_path(output_dir))} "
                f"DEX_SEQUENCE_COUNT={count} DEX_SEQUENCE_FPS={fps} "
                f"./{shlex.quote(executable.name)} --resolution 1280x720 "
                "--position 0,0"
            )
            code, output = self._run_wsl(script, project_dir, log_path, timeout)
        metadata_path = output_dir / "sequence.json"
        frames = engine_capture.collect_frames(output_dir, fps)
        first_width = frames[0]["width"] if frames else None
        first_height = frames[0]["height"] if frames else None
        result = {
            "schema": engine_capture.SEQUENCE_SCHEMA,
            "engine": "godot",
            "target": target,
            "ok": bool(code == 0 and len(frames) >= 2),
            "capture_mode": "final",
            "includes_ui": True,
            "deterministic": True,
            "frame_count": len(frames),
            "fps": fps,
            "width": first_width,
            "height": first_height,
            "sequence_path": str(metadata_path),
            "output_dir": str(output_dir),
            "frames": frames,
            "exit_code": code,
            "output_tail": (output or "")[-2000:],
            "warnings": ([] if code == 0 else [
                f"Godot sequence player exited {code}"
            ]),
            "finished_at": _utcnow(),
        }
        engine_capture.write_sequence(output_dir, result)
        status["last_sequence"] = result
        status["sequences"] = {
            **(status.get("sequences") or {}), target: result}
        status_path.write_text(json.dumps(status, indent=2) + "\n",
                               encoding="utf-8")
        if not result["ok"]:
            raise GodotError(
                f"Godot sequence capture failed (exit {code}): "
                + ((output or "")[-1000:] or "no frames were written"))
        return result

    def status(self, blueprint_store, project_id: str) -> dict:
        project = self.project(blueprint_store, project_id)
        project_dir = Path(project["directory"])
        path = project_dir / "godot-adapter.json"
        if not path.exists():
            return {"project_id": project_id, "generated": False, "build": None}
        data = json.loads(path.read_text(encoding="utf-8"))
        data["generated"] = True
        try:
            record = macos_verify.latest_record(project_dir)
            if record:
                data["macos_verification"] = record
        except Exception:  # noqa: BLE001
            pass
        return data
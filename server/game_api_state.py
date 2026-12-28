"""Shared injectable state for the game-template API routers.

One owner for the stores, adapters, runners, and queue controller that the
`game_api` router modules wire together.  Tests and alternate workspaces point
these at temporary stores through the ``configure_*`` helpers; every router
module imports the helpers from here, so one injection reaches all of them.
"""

from __future__ import annotations

from pathlib import Path

import api_errors

import artifact_smoke as artifact_smoke_module
import bevy_adapter as bevy_adapter_module
import bevy_clean as bevy_clean_module
import blueprint
import clean_build as clean_build_module
import docker_clean as docker_clean_module
import generated
import godot_adapter as godot_adapter_module
import godot_clean as godot_clean_module
import harness as harness_runner
import providers
import releases as release_store
import templates as template_store
import unreal_adapter as unreal_adapter_module
import unreal_clean as unreal_clean_module
import unity_adapter as unity_adapter_module
import wsl_clean as wsl_clean_module
import wsl_unity_build as wsl_unity_build_module


_store: blueprint.BlueprintStore | None = None
_provider_store: providers.ProviderStore | None = None
_generated_store: generated.GeneratedStore | None = None
_template_store: template_store.TemplateStore | None = None
_release_store: release_store.ReleaseStore | None = None
_release_verify_runner = None
_release_play_runner = None
_unity_adapter: unity_adapter_module.UnityAdapter | None = None
_godot_adapter: godot_adapter_module.GodotAdapter | None = None
_bevy_adapter: bevy_adapter_module.BevyAdapter | None = None
_unreal_adapter: unreal_adapter_module.UnrealAdapter | None = None
_harness: harness_runner.HarnessRunner | None = None
_clean_builder = None
_artifact_smoke_builder = None
_queue_controller = None
_wsl_clean_runner = None
_wsl_unity_builder = None
_docker_clean_runner = None
_godot_clean_runner = None
_unreal_clean_runner = None
_bevy_clean_runner = None


def get_store() -> blueprint.BlueprintStore:
    global _store
    if _store is None:
        _store = blueprint.BlueprintStore()
    return _store


def get_provider_store() -> providers.ProviderStore:
    global _provider_store
    if _provider_store is None:
        _provider_store = providers.ProviderStore()
    return _provider_store


def get_generated_store() -> generated.GeneratedStore:
    global _generated_store
    if _generated_store is None:
        _generated_store = generated.GeneratedStore()
    return _generated_store


def get_template_store() -> template_store.TemplateStore:
    global _template_store
    if _template_store is None:
        _template_store = template_store.TemplateStore()
    return _template_store


def get_release_store() -> release_store.ReleaseStore:
    global _release_store
    if _release_store is None:
        _release_store = release_store.ReleaseStore()
    return _release_store


def get_release_verify_runner():
    return _release_verify_runner


def configure_release_verify(runner=None):
    global _release_verify_runner
    _release_verify_runner = runner


def get_release_play_runner():
    return _release_play_runner


def configure_release_play(runner=None):
    global _release_play_runner
    _release_play_runner = runner


def get_unity_adapter() -> unity_adapter_module.UnityAdapter:
    global _unity_adapter
    if _unity_adapter is None:
        _unity_adapter = unity_adapter_module.UnityAdapter()
    return _unity_adapter


def get_godot_adapter() -> godot_adapter_module.GodotAdapter:
    global _godot_adapter
    if _godot_adapter is None:
        _godot_adapter = godot_adapter_module.GodotAdapter()
    return _godot_adapter


def get_unreal_adapter() -> unreal_adapter_module.UnrealAdapter:
    global _unreal_adapter
    if _unreal_adapter is None:
        _unreal_adapter = unreal_adapter_module.UnrealAdapter()
    return _unreal_adapter


def get_bevy_adapter() -> bevy_adapter_module.BevyAdapter:
    global _bevy_adapter
    if _bevy_adapter is None:
        _bevy_adapter = bevy_adapter_module.BevyAdapter()
    return _bevy_adapter


def get_harness() -> harness_runner.HarnessRunner:
    global _harness
    if _harness is None:
        _harness = harness_runner.HarnessRunner(
            get_unity_adapter(), godot_adapter=get_godot_adapter(),
            unreal_adapter=get_unreal_adapter(),
            bevy_adapter=get_bevy_adapter(),
        )
    return _harness


def get_clean_builder():
    return _clean_builder or clean_build_module.verify


def configure_clean_build(builder=None) -> None:
    global _clean_builder
    _clean_builder = builder


def get_artifact_smoke_runner():
    return _artifact_smoke_builder or artifact_smoke_module.run


def configure_artifact_smoke(runner=None) -> None:
    global _artifact_smoke_builder
    _artifact_smoke_builder = runner


def get_queue_controller():
    return _queue_controller


def configure_queue_controller(controller=None) -> None:
    global _queue_controller
    _queue_controller = controller


def get_wsl_clean_runner():
    return _wsl_clean_runner or wsl_clean_module.run


def configure_wsl_clean(runner=None) -> None:
    global _wsl_clean_runner
    _wsl_clean_runner = runner


def get_wsl_unity_builder():
    return _wsl_unity_builder or wsl_unity_build_module.run


def configure_wsl_unity_build(builder=None) -> None:
    global _wsl_unity_builder
    _wsl_unity_builder = builder


def get_docker_clean_runner():
    return _docker_clean_runner or docker_clean_module.run


def configure_docker_clean(runner=None) -> None:
    global _docker_clean_runner
    _docker_clean_runner = runner


def get_godot_clean_runner():
    return _godot_clean_runner or godot_clean_module.verify


def configure_godot_clean(runner=None) -> None:
    global _godot_clean_runner
    _godot_clean_runner = runner


def get_unreal_clean_runner():
    return _unreal_clean_runner or unreal_clean_module.verify


def configure_unreal_clean(runner=None) -> None:
    global _unreal_clean_runner
    _unreal_clean_runner = runner


def get_bevy_clean_runner():
    return _bevy_clean_runner or bevy_clean_module.verify


def configure_bevy_clean(runner=None) -> None:
    global _bevy_clean_runner
    _bevy_clean_runner = runner


def configure_unity(adapter: unity_adapter_module.UnityAdapter | None = None,
                    harness: harness_runner.HarnessRunner | None = None) -> None:
    global _unity_adapter, _harness
    _unity_adapter = adapter
    _harness = harness


def configure_godot(adapter: godot_adapter_module.GodotAdapter | None = None,
                    harness: harness_runner.HarnessRunner | None = None) -> None:
    global _godot_adapter, _harness
    _godot_adapter = adapter
    _harness = harness


def configure_unreal(adapter: unreal_adapter_module.UnrealAdapter | None = None,
                     harness: harness_runner.HarnessRunner | None = None) -> None:
    global _unreal_adapter, _harness
    _unreal_adapter = adapter
    _harness = harness


def configure_bevy(adapter: bevy_adapter_module.BevyAdapter | None = None,
                   harness: harness_runner.HarnessRunner | None = None) -> None:
    global _bevy_adapter, _harness
    _bevy_adapter = adapter
    _harness = harness


def configure_store(root: str | Path | None = None,
                    db_path: str | Path | None = None,
                    catalog_root: str | Path | None = None,
                    templates_root: str | Path | None = None) -> None:
    """Point the API at another store (tests, alternate workspaces)."""
    global _store, _provider_store, _generated_store, _template_store, _release_store
    _store = blueprint.BlueprintStore(root=root, db_path=db_path)
    _provider_store = providers.ProviderStore(db_path=db_path)
    _generated_store = generated.GeneratedStore(
        projects_root=root, catalog_root=catalog_root, db_path=db_path
    )
    _template_store = template_store.TemplateStore(db_path=db_path, templates_root=templates_root)
    _release_store = release_store.ReleaseStore(db_path=db_path)


def _fail(exc: Exception) -> None:
    api_errors.fail(exc)


def configure_provider_store(store=None) -> None:
    """Swap only the provider store (tests inject fakes through this)."""
    global _provider_store
    _provider_store = store

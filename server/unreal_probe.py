"""Probe the installed Unreal Editor Python API and write a JSON capability report."""

import json
import os

import unreal

OUT = os.environ.get("DEX_UNREAL_PROBE_OUT") or r"C:\DEX\unreal-python-probe.json"


def methods(obj):
    try:
        return sorted(name for name in dir(obj) if not name.startswith("_"))
    except Exception:
        return []


def props(obj):
    result = []
    try:
        for name in dir(obj):
            if name.startswith("_"):
                continue
            try:
                value = getattr(obj, name)
            except Exception:
                continue
            if not callable(value):
                result.append(name)
    except Exception:
        pass
    return sorted(result)


report = {
    "unreal_version": getattr(unreal, "SystemLibrary", None) and str(unreal.SystemLibrary.get_engine_version()),
    "modules": {},
    "missing": [],
}
names = [
    "AssetImportTask", "AssetToolsHelpers", "StaticMeshFactory", "SkeletalMeshFactory",
    "TextureFactory", "MaterialFactoryNew", "MaterialEditingLibrary", "EditorLevelLibrary",
    "EditorAssetLibrary", "LevelEditorSubsystem", "EditorActorSubsystem", "FbxImportUI",
    "FbxFactory", "FBXImportType", "StaticMeshActor", "SkeletalMeshActor",
    "DirectionalLight", "DirectionalLightComponent", "SkyLight", "SkyLightComponent",
    "SkyAtmosphere", "ExponentialHeightFog", "MaterialProperty", "MaterialExpressionTextureSample",
    "StaticMesh", "SkeletalMesh", "SkeletalMeshComponent", "StaticMeshComponent",
    "AnimationMode", "AnimSequence", "EditorStaticMeshLibrary", "MeshEditingLibrary",
    "LevelLibrary", "AssetRegistryHelpers", "EditorFilterLibrary", "EditorLevelUtils",
    "EditorSubsystemBlueprintLibrary", "DataTable", "JsonObject", "SceneComponent",
    "PostProcessVolume", "PlayerStart", "GameplayStatics", "KismetSystemLibrary",
]
for name in names:
    if not hasattr(unreal, name):
        report["missing"].append(name)
        continue
    obj = getattr(unreal, name)
    report["modules"][name] = {
        "methods": methods(obj),
        "properties": props(obj),
    }

# Nested enums and specific helpers used by the import script.
for owner, child in [
    ("EditorLevelLibrary", "EditorLevelLibrary"),
    ("LevelEditorSubsystem", "LevelEditorSubsystem"),
    ("EditorAssetLibrary", "EditorAssetLibrary"),
    ("MaterialEditingLibrary", "MaterialEditingLibrary"),
    ("EditorStaticMeshLibrary", "EditorStaticMeshLibrary"),
]:
    if hasattr(unreal, owner):
        report["modules"][owner]["static_methods"] = [
            name for name in methods(getattr(unreal, owner))
            if callable(getattr(getattr(unreal, owner), name, None))
        ]

for enum_name in ["MaterialProperty", "FBXImportType", "AnimationMode", "TextureCompressionSettings",
                  "TextureGroup", "CollisionTraceFlag", "ComponentMobility"]:
    if hasattr(unreal, enum_name):
        enum = getattr(unreal, enum_name)
        report.setdefault("enums", {})[enum_name] = [name for name in dir(enum) if not name.startswith("_")]

with open(OUT, "w", encoding="utf-8") as handle:
    json.dump(report, handle, indent=2)
unreal.log("DEX_UNREAL_PROBE_OK " + OUT)

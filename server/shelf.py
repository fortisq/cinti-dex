"""The DEX shelf: what an engine has on disk for a guided pitch.

The capability catalogue only knows the 13 canonical gameplay capabilities.
The kit registry knows much more: engine templates, audio, VFX, tooling,
procedural noise, tutorials and jam entries. This module classifies every
registry module into a shelf category, decides whether it may be adopted or is
reference-only (licence), and builds a *pull* for a guided draft:

- **systems**: the gameplay capabilities the pitch implies, each resolved to a
  registry module, an engine template that covers it, a skills playbook the
  agent can build from, or a gap.
- **extras**: non-capability engine modules (templates, audio, VFX, tooling),
  ranked by relevance to the pitch.
- **playbooks**: skills-router playbooks for the engine and pitch.
- **assets**: DEX catalogue models that match nouns in the pitch.

Nothing here writes a project or spends; it only reads the registry, the skills
catalogue and the asset index.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any, Callable

import capabilities as capability_catalogue
import engine_catalog
import kits
from dex_util import utcnow as _utcnow

SCHEMA = "cinti-dex.shelf-pull/1"

# Raw CAPABILITY.txt ids -> shelf category. Canonical gameplay ids are handled
# by the capability catalogue and land in "gameplay".
CATEGORY_RULES: tuple[tuple[str, str], ...] = (
    (r"^template", "template"),
    (r"template$", "template"),
    (r"^audio|sound|music", "audio"),
    (r"^vfx|particle", "vfx"),
    (r"asset-loading|asset_loading", "assets"),
    (r"bevy-cli|dev-tools|blender-bridge|^ci$|tooling", "tooling"),
    (r"noise|procedural|procgen", "procgen"),
    (r"^tutorial|jam-entry|sample", "reference"),
)

CATEGORY_LABELS = {
    "gameplay": "Gameplay module",
    "template": "Project template",
    "audio": "Audio",
    "vfx": "VFX",
    "assets": "Asset loading",
    "tooling": "Tooling",
    "procgen": "Procedural",
    "reference": "Reference",
    "other": "Other",
}

# Words in a template's description that say it already covers a capability.
# Inferred from the CAPABILITY.txt text, never from running the template.
PROVIDES_SIGNALS: tuple[tuple[str, str], ...] = (
    (r"\binventor(y|ies)\b", "inventory"),
    (r"\bdialog(ue)?s?\b", "dialogue"),
    (r"\bquests?\b", "quests"),
    (r"\bsave[- /]?(load|game|system)?s?\b", "save-load"),
    (r"\bcraft(ing)?\b", "crafting"),
    (r"\btower[- ]defen[cs]e\b", "tower-defense"),
    (r"\bpathfind(ing)?\b|\bflow[- ]field\b", "pathfinding"),
)

# Capability -> engine-neutral skills playbooks an agent can build it from when
# no module exists. Ids are validated against the live skills catalogue.
CAPABILITY_PLAYBOOKS = {
    "inventory": ("rpg", "survival-crafting"),
    "crafting": ("survival-crafting",),
    "quests": ("rpg",),
    "dialogue": ("dialogue-systems",),
    "save-load": ("save-systems",),
    "tower-defense": ("tower-defense",),
    "pathfinding": ("game-ai",),
    "rts-camera": ("camera-systems",),
    "rts-selection": ("input-systems",),
}

# Licence text that forbids adoption. Anything here is reference-only.
_REFERENCE_ONLY = re.compile(
    r"no licen[cs]e|all rights reserved|source[- ]visible|-nc\b|non[- ]?commercial",
    re.IGNORECASE)
_ATTRIBUTION = re.compile(r"cc-by(?!-?nc)|cc by(?! ?nc)", re.IGNORECASE)

MODEL_EXTS = (".fbx", ".glb", ".gltf", ".obj")
# Engine -> how a DEX model reaches the project. Bevy, Godot and Unity run
# every model through the Blender normaliser or their own importer.
ENGINE_MODEL_ROUTE = {
    "bevy": "Blender normaliser -> GLB",
    "godot": "Godot importer (glTF preferred)",
    "unity": "Unity model importer",
    "unreal": "Unreal FBX import",
}

STOPWORDS = {
    "about", "after", "again", "along", "also", "among", "around", "based",
    "become", "before", "being", "between", "build", "called", "each", "every",
    "feature", "features", "first", "from", "game", "games", "have", "into",
    "just", "like", "loop", "make", "more", "most", "must", "named", "only",
    "other", "over", "player", "players", "playable", "should", "some", "than",
    "that", "their", "them", "then", "there", "these", "they", "this",
    "through", "under", "very", "where", "which", "while", "with", "within",
    "world", "would", "your", "core", "system", "systems", "style", "action",
    "third", "person", "first-person", "third-person", "single", "multiplayer",
    "survival", "crafting", "inventory", "quest", "quests", "dialogue",
    "combat", "progression", "choices", "character", "characters", "setting",
    "original", "frontier", "real-time", "strategy", "rpg", "role-playing",
    "hunts", "hunt", "hunting", "against", "using", "frozen", "dark", "light",
    "pack", "packs", "kit", "kits", "asset", "assets", "behaviour", "behavior",
    "great", "small", "large", "fight", "fights", "explore", "exploring",
}


def classify(module: dict) -> dict:
    """Shelf category, adoption verdict and inferred coverage for a module."""
    raw = str(module.get("capability") or "").strip().lower()
    canonical = capability_catalogue.canonical(raw)
    if canonical:
        category = "gameplay"
    else:
        category = next((name for pattern, name in CATEGORY_RULES
                         if re.search(pattern, raw)), "other")
    licence = str(module.get("licence") or "")
    if not licence.strip() or licence.strip().lower() == "unknown":
        usage, note = "check-licence", "No licence recorded; read the upstream LICENSE first."
    elif _REFERENCE_ONLY.search(licence) or "see upstream" in licence.lower():
        usage = "reference-only" if _REFERENCE_ONLY.search(licence) else "check-licence"
        note = ("Source-visible only: learn from it, do not copy code or assets."
                if usage == "reference-only" else
                "Licence says 'see upstream'; confirm before adopting.")
    elif _ATTRIBUTION.search(licence):
        usage, note = "adopt", "Attribution required: ship the credit."
    else:
        usage, note = "adopt", ""
    if category == "reference" and usage == "adopt":
        note = (note + " " if note else "") + "Example project; adopt patterns, not the whole game."
    version = re.search(r"\bbevy\s+(0\.\d+)", str(module.get("description") or ""),
                        re.IGNORECASE)
    target = engine_catalog.VERSIONS.get("bevy", "")
    if version and str(module.get("engine") or "").lower().startswith("bevy") and \
            not target.startswith(version.group(1) + "."):
        note = (note + " " if note else "") + (
            f"Written for Bevy {version.group(1)}; DEX pins {target}, so expect a port.")
    provides: list[str] = []
    if category in ("template", "reference"):
        text = " ".join([str(module.get("description") or ""),
                         str(module.get("use_as") or "")]).lower()
        for pattern, capability_id in PROVIDES_SIGNALS:
            if re.search(pattern, text) and capability_id not in provides:
                provides.append(capability_id)
    return {
        "category": category,
        "category_label": CATEGORY_LABELS.get(category, category),
        "canonical_capability": canonical or None,
        "usage": usage,
        "usage_note": note.strip(),
        "provides": provides,
    }


def _engine_matches(module: dict, engine: str) -> bool:
    raw = str(module.get("engine") or "").strip().lower()
    return bool(raw) and (raw == engine or raw.startswith(engine + " ")
                          or raw.startswith(engine + "-"))


def engine_shelf(engine: str, registry: kits.KitRegistry | None = None) -> list[dict]:
    """Every registry module for one engine, classified."""
    engine = (engine or "").strip().lower()
    registry = registry or kits.KitRegistry()
    items = []
    for module in registry.list(kind="module").get("items", []):
        # SYS-: what builds wrote themselves (systems_shelf.py). It has no crate that could be linked from here.
        if not _engine_matches(module, engine) or str(module.get("id")).startswith("SYS-"):
            continue
        items.append({
            "id": module.get("id"),
            "name": module.get("name"),
            "capability": module.get("capability"),
            "engine": module.get("engine"),
            "licence": module.get("licence"),
            "description": module.get("description") or "",
            "use_as": module.get("use_as") or "",
            "source_url": module.get("source_url") or "",
            "root": module.get("root") or "",
            "stars": module.get("stars") or 0,
            **classify(module),
        })
    if engine == "bevy":
        _bevy_cargo_notes(items)
    return items


def _bevy_cargo_notes(items: list[dict]) -> None:
    """Replace description-guessed Bevy versions with the module's Cargo.toml."""
    import shelf_vendor  # local import: shelf_vendor imports this module
    target = engine_catalog.VERSIONS.get("bevy", "")
    target_minor = ".".join(target.split(".")[:2])
    for item in items:
        try:
            requirement = shelf_vendor.inspect_module(Path(item["root"])).get("bevy_requirement")
        except Exception:  # noqa: BLE001 - a broken manifest keeps the old note
            continue
        item["bevy_requirement"] = requirement
        note = re.sub(r"\s*Written for Bevy [^;]+; DEX pins [^,]+, so expect a port\.", "",
                      item.get("usage_note") or "").strip()
        minor = re.search(r"(\d+)\.(\d+)", str(requirement or ""))
        if minor and f"{minor.group(1)}.{minor.group(2)}" != target_minor:
            note = (note + " " if note else "") + (
                f"Cargo.toml targets Bevy {requirement}; DEX pins {target}, so expect a port.")
        item["usage_note"] = note


def _words(text: str) -> set[str]:
    return {word for word in re.findall(r"[a-z][a-z0-9-]{2,}", (text or "").lower())}


def _draft_text(draft: dict) -> str:
    features = " ".join(str(item.get("name") or "") for item in draft.get("features") or []
                        if isinstance(item, dict))
    return " ".join(str(draft.get(key) or "") for key in
                    ("pitch", "logline", "genres", "setting", "style", "tone",
                     "perspective")) + " " + features


def query_terms(draft: dict, limit: int = 6) -> list[str]:
    """Concrete nouns from the pitch and features, in order of appearance."""
    text = _draft_text(draft).lower()
    seen: list[str] = []
    for word in re.findall(r"[a-z][a-z-]{3,}", text):
        word = word.strip("-")
        if word.endswith("ves") and len(word) > 5:
            word = word[:-3] + "f"          # wolves -> wolf
        elif word.endswith("s") and not word.endswith("ss") and len(word) > 4:
            word = word[:-1]
        if word in STOPWORDS or len(word) < 4 or word in seen:
            continue
        seen.append(word)
        if len(seen) >= limit:
            break
    return seen


def _summary(draft: dict) -> dict:
    genres = draft.get("genres")
    if isinstance(genres, str):
        genres = [item.strip() for item in genres.split(",") if item.strip()]
    return {
        "engine": str(draft.get("engine") or "").lower(),
        "pitch": draft.get("pitch") or "",
        "logline": draft.get("logline") or "",
        "genres": genres or [],
        "features": [item for item in draft.get("features") or [] if isinstance(item, dict)],
    }


def _relevance(item: dict, words: set[str], draft: dict) -> int:
    score = 0
    text = " ".join([str(item.get("description") or ""), str(item.get("use_as") or ""),
                     str(item.get("capability") or "")]).lower()
    score += sum(2 for word in words if len(word) > 3 and re.search(rf"\b{re.escape(word)}\b", text))
    capability = str(item.get("capability") or "").lower()
    perspective = (str(draft.get("perspective") or "") + " " +
                   str(draft.get("genres") or "")).lower()
    if item["category"] == "template":
        score += 3
        if "3d" in capability and ("third" in perspective or "3d" in perspective
                                   or "first" in perspective):
            score += 4
        if "2d" in capability and "2d" in perspective:
            score += 4
        if "rpg" in capability and "rpg" in perspective:
            score += 3
        score += 2 * len(item.get("provides") or [])
    if item["category"] in ("audio", "assets"):
        score += 5
    if item["category"] == "vfx" and words & {"magic", "weather", "snow", "fire",
                                               "explosion", "spell", "storm", "particle"}:
        score += 3
    if item["usage"] != "adopt":
        score -= 6
    return score


def _playbook_ids(capability_id: str, valid: set[str]) -> list[str]:
    return [item for item in CAPABILITY_PLAYBOOKS.get(capability_id, ()) if item in valid]


def _default_skill_lookup() -> tuple[set[str], Callable[..., dict]]:
    import skills
    library = skills.get_library()
    return set(library.by_id), library.route


_SKIP_PART = re.compile(r"lod[1-9]|_attach_|collider|collision|(^|_)icon_|_mask|_broken")


def _default_asset_search(terms: list[str], engine: str, limit: int = 12) -> list[dict]:
    """Model members in indexed DEX archives whose path matches a pitch noun.

    One indexed-extension scan for all terms (the token LIKE is the slow part),
    then rank per term: whole models before parts, exact word before substring,
    characters before props.
    """
    import database
    terms = [term for term in terms if term][:8]
    if not terms:
        return []
    conn = database.get_conn()
    try:
        placeholders = ",".join("?" * len(MODEL_EXTS))
        likes = " OR ".join(["tokens LIKE ?"] * len(terms))
        rows = conn.execute(
            f"SELECT id, archive_rel, member_name, member_ext, member_size, pack_name "
            f"FROM archive_members WHERE member_ext IN ({placeholders}) AND ({likes}) "
            f"LIMIT 4000",
            list(MODEL_EXTS) + ["%" + term.replace("%", "") + "%" for term in terms],
        ).fetchall()
    finally:
        conn.close()
    records = [dict(row) for row in rows]
    found: list[dict] = []
    seen_names: set[tuple[str, str]] = set()
    for term in terms:
        word = re.compile(rf"(?<![a-z]){re.escape(term)}(?![a-z])")
        ranked = []
        for record in records:
            lower = record["member_name"].lower()
            base = lower.rsplit("/", 1)[-1]
            if term not in lower or _SKIP_PART.search(base):
                continue
            exact = word.search(base) is not None
            character = bool(re.search(r"(^|[_/])(sk_|sm_)?chr_|character", lower))
            ranked.append(((0 if exact else 1, 0 if character else 1, len(base)),
                           record, exact, character))
        ranked.sort(key=lambda item: item[0])
        taken = 0
        for _, record, exact, character in ranked:
            if taken >= 3:
                break
            key = (_friendly(record["member_name"]).lower(), record.get("pack_name") or "")
            if key in seen_names:
                continue
            seen_names.add(key)
            taken += 1
            found.append({
                "id": f"MEM-{record['id']}",
                "member_id": record["id"],
                "term": term,
                "name": _friendly(record["member_name"]),
                "pack_name": record.get("pack_name") or "",
                "pack_id": record["archive_rel"],
                "member_path": record["member_name"],
                "ext": record["member_ext"],
                "bytes": record.get("member_size") or 0,
                "character": character,
                "exact": exact,
                "route": ENGINE_MODEL_ROUTE.get(engine, "engine importer"),
            })
    return found[:limit]


def _friendly(member_path: str) -> str:
    base = member_path.rsplit("/", 1)[-1].rsplit(".", 1)[0]
    base = re.sub(r"^(SK|SM|S|PF|P)_", "", base)
    base = re.sub(r"^Chr_", "", base)
    base = re.sub(r"_0*(\d+)$", r" \1", base)
    return re.sub(r"[_]+", " ", base).strip() or member_path


def pull(draft: dict, *, registry: kits.KitRegistry | None = None,
         skill_lookup: tuple[set[str], Callable[..., dict]] | None = None,
         asset_search: Callable[[list[str], str], list[dict]] | None = None) -> dict:
    """Build the shelf pull for a guided draft. Read-only."""
    import assembly

    engine = str(draft.get("engine") or "").strip().lower()
    if engine not in assembly.ENGINES:
        raise ValueError(f"unsupported engine for the shelf: {engine or 'none'}")
    registry = registry or kits.KitRegistry()
    valid_skills, route = skill_lookup or _default_skill_lookup()
    summary = _summary(draft)
    text = _draft_text(draft)
    words = _words(text)

    shelf_items = engine_shelf(engine, registry)
    templates = [item for item in shelf_items
                 if item["category"] == "template" and item["usage"] == "adopt"]

    catalogue = capability_catalogue.build(registry)
    groups = {item["id"]: item for item in catalogue["capabilities"]}
    candidates = assembly._candidates(summary, text)
    queue = list(candidates)
    seen_caps: set[str] = set()
    systems: list[dict] = []
    while queue:
        capability_id, reason = queue.pop(0)
        if capability_id in seen_caps or capability_id not in groups:
            continue
        seen_caps.add(capability_id)
        for dep in assembly.DEPENDENCIES.get(capability_id, ()):
            queue.append((dep, f"required by {capability_id}"))
        group = groups[capability_id]
        modules = [module for module in group["modules"]
                   if assembly._module_fits(module, engine, capability_id)]
        covering = [item for item in templates if capability_id in item["provides"]]
        playbooks = _playbook_ids(capability_id, valid_skills)
        if modules:
            status, source = "module", modules[0]
        elif covering:
            status, source = "template", covering[0]
        elif playbooks:
            status, source = "playbook", None
        else:
            status, source = "gap", None
        systems.append({
            "id": capability_id,
            "name": group.get("name") or capability_id,
            "description": group.get("description") or "",
            "reason": reason,
            "status": status,
            "module_id": source.get("id") if source else None,
            "module_name": source.get("name") if source else None,
            "licence": source.get("licence") if source else None,
            "playbooks": playbooks,
            "blocking": status == "gap",
            "selected": status != "gap",
        })

    extras = [item for item in shelf_items if item["category"] != "gameplay"]
    for item in extras:
        item["score"] = _relevance(item, words, draft)
    extras.sort(key=lambda item: (-item["score"], str(item["name"]).lower()))
    best_template = next((item for item in extras if item["category"] == "template"
                          and item["usage"] == "adopt"), None)
    for item in extras:
        recommended = item["usage"] == "adopt" and item["score"] >= 5 and (
            item["category"] != "template" or item is best_template)
        item["recommended"] = recommended
        item["selected"] = recommended

    try:
        routed = route(text.strip() or engine, engine=engine, limit=6)
        playbooks = [{
            "id": item["id"],
            "category": item.get("category_label") or item.get("category"),
            "engine": item.get("engine"),
            "description": item.get("description") or "",
            "reasons": item.get("reasons") or [],
            "selected": True,
        } for item in routed.get("skills") or []]
    except Exception as exc:  # noqa: BLE001 - the shelf still works without playbooks
        playbooks = []
        routed = {"error": str(exc)[:200]}

    terms = query_terms(draft)
    try:
        assets = (asset_search or _default_asset_search)(terms, engine)
    except Exception:  # noqa: BLE001 - asset index may be offline
        assets = []
    for asset in assets:
        asset.setdefault("selected", False)

    counts = {
        "systems": len(systems),
        "module": len([item for item in systems if item["status"] == "module"]),
        "template": len([item for item in systems if item["status"] == "template"]),
        "playbook": len([item for item in systems if item["status"] == "playbook"]),
        "gap": len([item for item in systems if item["status"] == "gap"]),
        "extras": len(extras),
        "engine_modules": len(shelf_items),
        "playbooks": len(playbooks),
        "assets": len(assets),
    }
    return {
        "schema": SCHEMA,
        "engine": engine,
        "generated_at": _utcnow(),
        "registry_generated_at": registry.load().get("generated_at"),
        "query_terms": terms,
        "systems": systems,
        "extras": extras,
        "playbooks": playbooks,
        "assets": assets,
        "counts": counts,
    }


def default_selection(pulled: dict) -> dict:
    """What 'Use the shelf' picks when the user accepts the defaults."""
    return {
        "capabilities": [item["id"] for item in pulled.get("systems") or []
                         if item.get("selected")],
        "modules": [item["id"] for item in pulled.get("extras") or []
                    if item.get("selected")],
        "playbooks": [item["id"] for item in pulled.get("playbooks") or []
                      if item.get("selected")],
        "assets": [item["id"] for item in pulled.get("assets") or []
                   if item.get("selected")],
    }


def apply_selection(pulled: dict, selection: dict) -> dict:
    """Validate a selection against the pull; unknown ids are rejected."""
    def ids(lane: str) -> set[str]:
        return {str(item.get("id")) for item in pulled.get(lane) or []}

    lanes = {"capabilities": "systems", "modules": "extras",
             "playbooks": "playbooks", "assets": "assets"}
    clean: dict[str, list[str]] = {}
    for key, lane in lanes.items():
        values = [str(item) for item in (selection.get(key) or []) if str(item).strip()]
        unknown = [item for item in values if item not in ids(lane)]
        if unknown:
            raise ValueError(f"unknown {key} on the shelf: {', '.join(unknown[:5])}")
        clean[key] = list(dict.fromkeys(values))
    systems = {item["id"]: item for item in pulled.get("systems") or []}
    extras = {item["id"]: item for item in pulled.get("extras") or []}
    blocked = [item for item in clean["modules"]
               if extras[item]["usage"] == "reference-only"]
    if blocked:
        raise ValueError("reference-only modules cannot be adopted: " + ", ".join(blocked))
    clean["playbook_capabilities"] = [
        item for item in clean["capabilities"]
        if systems[item]["status"] in ("playbook", "template")]
    clean["engine"] = pulled.get("engine")
    clean["pull_generated_at"] = pulled.get("generated_at")
    return clean


def describe(pulled: dict) -> str:
    counts = pulled.get("counts") or {}
    return (f"{counts.get('engine_modules', 0)} {pulled.get('engine')} module(s) on the shelf; "
            f"{counts.get('systems', 0)} system(s): {counts.get('module', 0)} module, "
            f"{counts.get('template', 0)} template, {counts.get('playbook', 0)} playbook, "
            f"{counts.get('gap', 0)} gap; {counts.get('playbooks', 0)} playbook(s); "
            f"{counts.get('assets', 0)} asset match(es).")

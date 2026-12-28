"""Game-development skill library and deterministic router for DEX.

The catalog is a pinned, vendored snapshot of
``gamedev-skills/awesome-gamedev-agent-skills`` (Apache-2.0). The router reads
the upstream routing table's trigger phrases and combines them with the
project's engine fingerprint, so DEX and MCP clients can load only the 2-4
skills that fit a request instead of every playbook.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

DEX_DIR = Path(__file__).resolve().parent.parent
VENDOR_DIR = DEX_DIR / "vendor" / "awesome-gamedev-agent-skills"
SKILLS_DIR = VENDOR_DIR / "skills"
ROUTER_DIR = VENDOR_DIR / "router"
PIN_PATH = VENDOR_DIR / "PIN.json"

SCHEMA = "cinti-dex.skills/1"
DEFAULT_LIMIT = 4
MAX_LIMIT = 8
DEFAULT_CONTEXT_CHARS = 24000

CATEGORY_LABELS = {
    "godot": "Godot",
    "unity": "Unity",
    "unreal": "Unreal",
    "ebitengine": "Ebitengine",
    "web-engines": "Web engines",
    "other-engines": "Other engines",
    "disciplines": "Disciplines",
    "genres": "Genres",
    "workflows": "Workflows",
}

ENGINE_CATEGORIES = {"godot", "unity", "unreal", "ebitengine", "web-engines", "other-engines"}
CROSS_CATEGORIES = {"disciplines", "genres", "workflows"}

STOPWORDS = {
    "the", "a", "an", "and", "or", "for", "with", "to", "of", "in", "on", "at", "by",
    "is", "are", "be", "this", "that", "it", "my", "our", "your", "i", "we", "you",
    "add", "make", "build", "create", "use", "using", "want", "need", "please", "can",
    "how", "what", "when", "where", "why", "which", "should", "would", "could", "do",
    "does", "not", "no", "yes", "from", "into", "about", "as", "if", "then", "than",
    "so", "up", "out", "get", "set", "game", "games", "project", "code", "work",
    "design",
}

ENGINE_ALIASES = {
    "godot": "godot",
    "unity": "unity",
    "unreal": "unreal",
    "ue5": "unreal",
    "ue4": "unreal",
    "ebitengine": "ebitengine",
    "ebiten": "ebitengine",
    "bevy": "bevy",
    "phaser": "web",
    "pixijs": "web",
    "pixi": "web",
    "threejs": "web",
    "three.js": "web",
    "defold": "other",
    "love2d": "other",
    "love": "other",
    "pygame": "other",
    "roblox": "other",
}

ENGINE_TOKENS = set(ENGINE_ALIASES) | {"engine", "engines", "game", "games"}

EXTRA_TRIGGERS = {
    "platformer": ["double jump", "jump", "wall jump", "coyote time", "jump buffer",
                   "variable jump height", "platformer"],
    "godot-2d-movement": ["movement", "controller", "player movement", "double jump",
                          "characterbody2d", "run and jump"],
    "unity-scriptableobjects": ["inventory", "items", "equipment", "stats", "rpg data",
                                "item database", "config asset"],
    "godot-resources": ["inventory", "items", "equipment", "stats", "item data"],
    "unity-csharp-scripting": ["script", "monobehaviour", "player controller", "component"],
    "unreal-cpp-gameplay": ["gameplay", "c++", "actor", "controller", "uclass"],
    "unreal-blueprints": ["blueprint", "event graph", "blueprint class"],
    "create-game-assets": ["art direction", "style guide", "sprite", "tileset", "texture",
                           "character art", "asset set", "pixel art"],
    "level-design": ["level design", "blockout", "greybox", "pacing", "gating", "layout"],
    "game-ui-ux": ["hud", "menu", "inventory screen", "ui", "ux", "health bar"],
    "camera-systems": ["camera follow", "third person", "third-person", "orbit",
                       "deadzone", "look ahead"],
    "game-feel": ["game feel", "juice", "screen shake", "hit stop", "squash", "knockback"],
    "game-ai": ["enemy ai", "patrol", "chase", "fsm", "pathfinding", "steering"],
    "procedural-gen": ["procedural", "dungeon", "wave function collapse", "noise terrain",
                       "loot table"],
    "save-systems": ["save", "load", "autosave", "save slots"],
    "performance-optimization": ["fps", "stutter", "performance", "draw calls", "gc"],
    "game-docs": ["gdd", "design doc", "design document"],
    "itch-publish": ["itch", "itch.io", "butler", "butler push"],
    "steam-publish": ["steam", "steampipe", "steamcmd", "depot"],
    "game-jam": ["game jam", "jam", "ludum dare", "gmtk"],
    "prototype-fast": ["prototype", "greybox"],
    "unity-animation": ["animation", "animator", "blend tree", "root motion", "avatar mask"],
    "unity-physics": ["physics", "rigidbody", "collision", "raycast", "joint"],
    "unity-input-system": ["input system", "inputactions", "rebind", "gamepad", "action map"],
    "unity-tilemap-2d": ["tilemap", "tile palette", "rule tile", "set tile"],
    "unity-navmesh": ["navmesh", "navmeshagent", "pathfinding", "enemy ai", "ai navigation"],
    "unity-build-pipeline": ["build unity", "il2cpp", "addressables", "player settings"],
    "unity-build-size": ["build size", "reduce size", "too big", "size limit"],
    "godot-shaders": ["shader", "gdshader", "shader material"],
    "godot-animation": ["animation", "animationplayer", "animationtree", "tween"],
    "godot-audio": ["audio", "sound", "music", "bus"],
    "godot-multiplayer": ["multiplayer", "enet", "rpc", "network"],
    "godot-export": ["export", "export preset", "web build"],
    "godot-gdscript-headless-testing": ["headless test", "ci", "test"],
    "unreal-niagara": ["niagara", "particle", "vfx", "muzzle flash", "emitter"],
    "unreal-enhanced-input": ["enhanced input", "input mapping", "input action", "rebind"],
    "unreal-behavior-trees": ["behavior tree", "blackboard", "eqs", "statetree", "bttask"],
    "unreal-packaging": ["package", "shipping", "cook", "pak", "buildcookrun", "uat"],
    "unreal-blueprints": ["blueprint", "event graph", "blueprint class"],
    "unreal-cpp-gameplay": ["c++", "uclass", "uproperty", "gameplay framework", "build.cs"],
}

DEFAULT_ENGINE_SKILL = {
    "unity": "unity-csharp-scripting",
    "godot": "godot-gdscript",
    "unreal": "unreal-cpp-gameplay",
    "ebitengine": "ebitengine-game",
    "bevy": "bevy-ecs",
    "web": "phaser-core",
    "other": "defold-core",
}


class SkillError(ValueError):
    pass


def _strip_front_matter(text: str) -> tuple[dict[str, str], str]:
    if not text.startswith("---"):
        return {}, text
    end = text.find("\n---", 3)
    if end < 0:
        return {}, text
    block = text[3:end].strip("\r\n")
    body = text[end + 4:].lstrip("\r\n")
    data: dict[str, str] = {}
    lines = block.splitlines()
    index = 0
    while index < len(lines):
        line = lines[index]
        if not line.strip() or line.lstrip().startswith("#"):
            index += 1
            continue
        if ":" not in line:
            index += 1
            continue
        key, value = line.split(":", 1)
        key = key.strip()
        value = value.strip()
        if value in (">", "|", ">-", "|-"):
            parts: list[str] = []
            index += 1
            while index < len(lines) and (lines[index].startswith(" ") or lines[index].startswith("\t")):
                parts.append(lines[index].strip())
                index += 1
            joined = "\n".join(parts) if value.startswith("|") else " ".join(p for p in parts if p)
            data[key] = joined.strip()
            continue
        if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
            value = value[1:-1]
        data[key] = value
        index += 1
    return data, body


def _tokens(text: str) -> set[str]:
    return {
        token for token in re.split(r"[^a-z0-9+#.]+", _norm(text))
        if len(token) >= 3 and token not in STOPWORDS and token not in ENGINE_TOKENS
    }


def _norm(text: str) -> str:
    return re.sub(r"[\s_-]+", " ", (text or "").lower()).strip()


def _phrase_in(phrase: str, query_norm: str) -> bool:
    normalized = _norm(phrase)
    if len(normalized) < 3:
        return False
    if len(normalized) <= 5:
        return re.search(rf"\b{re.escape(normalized)}\b", query_norm) is not None
    return normalized in query_norm


def _pin() -> dict[str, Any]:
    try:
        return json.loads(PIN_PATH.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {}


class SkillLibrary:
    def __init__(self, vendor_dir: Path = VENDOR_DIR):
        self.vendor_dir = Path(vendor_dir)
        self.skills_dir = self.vendor_dir / "skills"
        self.router_dir = self.vendor_dir / "router"
        self.skills: list[dict[str, Any]] = []
        self.by_id: dict[str, dict[str, Any]] = {}
        self.triggers: dict[str, list[str]] = {}
        self._load()

    # -- loading ---------------------------------------------------------
    def _load(self) -> None:
        self.triggers = self._load_triggers()
        if not self.skills_dir.is_dir():
            return
        for path in sorted(self.skills_dir.rglob("SKILL.md")):
            relative = path.relative_to(self.skills_dir)
            parts = relative.parts
            if len(parts) < 3:
                continue
            category = parts[0]
            folder = parts[1]
            text = path.read_text(encoding="utf-8", errors="replace")
            meta, body = _strip_front_matter(text)
            skill_id = (meta.get("name") or folder).strip()
            description = (meta.get("description") or "").strip()
            triggers = self.triggers.get(skill_id) or self.triggers.get(folder) or []
            for extra in EXTRA_TRIGGERS.get(skill_id, []):
                if extra not in triggers:
                    triggers.append(extra)
            trigger_tokens = set()
            for phrase in triggers:
                trigger_tokens |= _tokens(phrase)
            trigger_tokens |= _tokens(description)
            trigger_tokens |= _tokens(skill_id.replace("-", " "))
            skill = {
                "id": skill_id,
                "folder": folder,
                "name": skill_id,
                "category": category,
                "category_label": CATEGORY_LABELS.get(category, category),
                "engine": self._engine_for(category, skill_id),
                "description": description,
                "path": str(path),
                "relative_path": relative.as_posix(),
                "body": body,
                "triggers": triggers,
                "trigger_tokens": trigger_tokens,
            }
            self.skills.append(skill)
            if skill_id not in self.by_id:
                self.by_id[skill_id] = skill
        self.skills.sort(key=lambda item: (item["category"], item["id"]))

    def _load_triggers(self) -> dict[str, list[str]]:
        path = self.router_dir / "references" / "routing-table.md"
        if not path.is_file():
            return {}
        triggers: dict[str, list[str]] = {}
        for line in path.read_text(encoding="utf-8", errors="replace").splitlines():
            stripped = line.strip()
            if not stripped.startswith("|"):
                continue
            cells = [cell.strip() for cell in stripped.strip("|").split("|")]
            if len(cells) < 2:
                continue
            ids = re.findall(r"`([a-z0-9][a-z0-9-]+)`", cells[0])
            if not ids:
                continue
            trigger_text = re.sub(r"`|\*\*|\[[^\]]*\]\([^)]*\)", "", cells[1])
            phrases: list[str] = []
            for part in re.split(r"[,;]", trigger_text):
                phrase = part.strip(" .:-")
                if 2 <= len(phrase) <= 140:
                    phrases.append(phrase.lower())
            for skill_id in ids:
                bucket = triggers.setdefault(skill_id, [])
                for phrase in phrases:
                    if phrase not in bucket:
                        bucket.append(phrase)
        return triggers

    @staticmethod
    def _engine_for(category: str, skill_id: str) -> str | None:
        if category == "godot":
            return "godot"
        if category == "unity":
            return "unity"
        if category == "unreal":
            return "unreal"
        if category == "ebitengine":
            return "ebitengine"
        if category == "web-engines":
            return "web"
        if category == "other-engines":
            if skill_id.startswith("bevy"):
                return "bevy"
            return "other"
        return None

    # -- catalog ---------------------------------------------------------
    def catalog(self, *, include_skills: bool = True) -> dict[str, Any]:
        categories: dict[str, int] = {}
        engines: dict[str, int] = {}
        for skill in self.skills:
            categories[skill["category"]] = categories.get(skill["category"], 0) + 1
            if skill["engine"]:
                engines[skill["engine"]] = engines.get(skill["engine"], 0) + 1
        pin = _pin()
        result: dict[str, Any] = {
            "schema": SCHEMA,
            "source": {
                "name": "awesome-gamedev-agent-skills",
                "url": pin.get("source"),
                "commit": pin.get("commit"),
                "commit_date": pin.get("commit_date"),
                "license": pin.get("license"),
                "copyright": pin.get("copyright"),
            },
            "counts": {
                "total": len(self.skills),
                "categories": categories,
                "engines": engines,
            },
        }
        if include_skills:
            result["skills"] = [
                {
                    "id": skill["id"],
                    "name": skill["name"],
                    "category": skill["category"],
                    "category_label": skill["category_label"],
                    "engine": skill["engine"],
                    "description": skill["description"],
                    "relative_path": skill["relative_path"],
                }
                for skill in self.skills
            ]
        return result

    def get(self, skill_id: str) -> dict[str, Any]:
        key = (skill_id or "").strip()
        skill = self.by_id.get(key)
        if skill is None:
            for candidate in self.skills:
                if candidate["folder"] == key:
                    skill = candidate
                    break
        if skill is None:
            raise SkillError(f"unknown skill: {skill_id}")
        references = []
        skill_dir = Path(skill["path"]).parent
        if skill_dir.is_dir():
            for path in sorted(skill_dir.rglob("*")):
                if path.is_file() and path.name != "SKILL.md":
                    references.append({
                        "name": path.relative_to(skill_dir).as_posix(),
                        "bytes": path.stat().st_size,
                    })
        return {**{k: v for k, v in skill.items() if k != "body"},
                "body": skill["body"], "references": references}

    def get_reference(self, skill_id: str, name: str) -> dict[str, Any]:
        skill = self.get(skill_id)
        root = Path(skill["path"]).parent.resolve()
        target = (root / name).resolve()
        if root != target and root not in target.parents:
            raise SkillError("reference path escapes the skill folder")
        if not target.is_file():
            raise SkillError(f"reference not found: {name}")
        return {"skill": skill["id"], "name": target.relative_to(root).as_posix(),
                "text": target.read_text(encoding="utf-8", errors="replace")}

    # -- engine detection ------------------------------------------------
    @staticmethod
    def detect_engine(project_dir: str | Path | None = None,
                      *, engine_hint: str | None = None) -> tuple[str | None, str]:
        hint = (engine_hint or "").strip().lower()
        if hint:
            for alias, engine in ENGINE_ALIASES.items():
                if alias in hint:
                    return engine, "hint"
        if project_dir:
            root = Path(project_dir)
            candidates = [
                root / "Unreal",
                root / "Godot",
                root,
            ]
            for base in candidates:
                if base.is_dir() and any(base.glob("*.uproject")):
                    return "unreal", "project"
            for base in candidates:
                if (base / "project.godot").is_file():
                    return "godot", "project"
            if ((root / "Assets").is_dir()
                    and (root / "ProjectSettings" / "ProjectVersion.txt").is_file()):
                return "unity", "project"
            if (root / "Cargo.toml").is_file():
                try:
                    cargo = (root / "Cargo.toml").read_text(encoding="utf-8", errors="replace")
                    if re.search(r"^\s*bevy\s*=", cargo, re.MULTILINE):
                        return "bevy", "project"
                except OSError:
                    pass
        return None, "unknown"

    @staticmethod
    def detect_engine_from_query(query: str) -> str | None:
        text = (query or "").lower()
        for alias, engine in ENGINE_ALIASES.items():
            if re.search(rf"\b{re.escape(alias)}\b", text):
                return engine
        return None

    # -- routing ---------------------------------------------------------
    def route(self, query: str, *, project_dir: str | Path | None = None,
              engine: str | None = None, limit: int = DEFAULT_LIMIT,
              include_context: bool = False,
              max_context_chars: int = DEFAULT_CONTEXT_CHARS,
              pinned: list[str] | None = None,
              ignored: list[str] | None = None) -> dict[str, Any]:
        query = (query or "").strip()
        if not query:
            raise SkillError("query is required")
        limit = max(1, min(MAX_LIMIT, int(limit or DEFAULT_LIMIT)))
        pinned_ids = list(dict.fromkeys(
            str(item).strip() for item in (pinned or []) if str(item).strip()))
        ignored_ids = list(dict.fromkeys(
            str(item).strip() for item in (ignored or []) if str(item).strip()))
        unknown = [item for item in pinned_ids + ignored_ids if item not in self.by_id]
        if unknown:
            raise SkillError("unknown skill id(s): " + ", ".join(unknown))
        overlap = [item for item in pinned_ids if item in set(ignored_ids)]
        if overlap:
            raise SkillError("skill id(s) cannot be both pinned and ignored: "
                             + ", ".join(overlap))
        ignored_set = set(ignored_ids)
        detected, source = self.detect_engine(project_dir, engine_hint=engine)
        if not detected:
            detected = self.detect_engine_from_query(query)
            source = "query" if detected else "unknown"

        query_lower = _norm(query)
        query_tokens = _tokens(query)
        scored: list[dict[str, Any]] = []
        for skill in self.skills:
            if skill["id"] in ignored_set:
                continue
            score = 0.0
            phrase_hits = 0
            reasons: list[str] = []
            if skill["engine"] and detected and skill["engine"] == detected:
                score += 3.0
            elif skill["category"] in CROSS_CATEGORIES:
                score += 0.8
            for phrase in skill["triggers"]:
                if _phrase_in(phrase, query_lower):
                    normalized = _norm(phrase)
                    score += 6.0 + min(3.0, len(normalized.split()) * 0.5)
                    phrase_hits += 1
                    reasons.append(f"trigger: {phrase}")
            overlap = query_tokens & skill["trigger_tokens"]
            if overlap:
                score += 1.4 * len(overlap)
                reasons.append("terms: " + ", ".join(sorted(overlap)[:5]))
            name_tokens = _tokens(skill["id"].replace("-", " "))
            name_overlap = query_tokens & name_tokens
            if name_overlap:
                score += 2.0 * len(name_overlap)
            if score > 0:
                scored.append({**{k: v for k, v in skill.items()
                                  if k not in ("body", "triggers", "trigger_tokens")},
                               "score": round(score, 2), "phrase_hits": phrase_hits,
                               "reasons": reasons})

        engine_skills = [item for item in scored if item["engine"] == detected] if detected else []
        cross_skills = [item for item in scored if item["category"] in CROSS_CATEGORIES]
        engine_skills.sort(key=lambda item: item["score"], reverse=True)
        cross_skills.sort(key=lambda item: item["score"], reverse=True)

        chosen: list[dict[str, Any]] = []
        if detected:
            default_id = DEFAULT_ENGINE_SKILL.get(detected)
            chosen_engine: list[dict[str, Any]] = []
            if engine_skills:
                best = engine_skills[0]
                # A weak token overlap is not enough to displace the general
                # engine skill: require a real trigger phrase or many signals.
                if (best["phrase_hits"] > 0 and best["score"] >= 4.0) or best["score"] >= 10.0:
                    chosen_engine.append(best)
            if not chosen_engine and default_id and default_id in self.by_id \
                    and default_id not in ignored_set:
                default = self.by_id[default_id]
                chosen_engine.append({**{k: v for k, v in default.items()
                                         if k not in ("body", "triggers", "trigger_tokens")},
                                      "score": 3.0, "phrase_hits": 0,
                                      "reasons": ["default engine skill"]})
            chosen.extend(chosen_engine)

        # Disciplines can match by terms; genres and workflows need a real trigger
        # phrase so generic words like "camera" or "person" do not select a genre.
        process = [item for item in cross_skills
                   if item["category"] == "workflows" and item["phrase_hits"] > 0]
        genres = [item for item in cross_skills
                  if item["category"] == "genres" and item["phrase_hits"] > 0]
        conceptual = [item for item in cross_skills
                      if item["category"] == "disciplines" and item["score"] >= 3.0]

        # Rank by relevance, but keep one genre and one workflow at most. This
        # lets a strong genre (e.g. platformer for a double jump) lead a weak
        # discipline instead of being pushed out by fixed category order.
        candidates = sorted(conceptual + genres[:1] + process[:1],
                            key=lambda item: item["score"], reverse=True)
        seen_genre = 0
        seen_workflow = 0
        for item in candidates:
            if len(chosen) >= limit:
                break
            if item["category"] == "genres":
                if seen_genre:
                    continue
                seen_genre += 1
            if item["category"] == "workflows":
                if seen_workflow:
                    continue
                seen_workflow += 1
            chosen.append(item)

        # Deduplicate while preserving engine -> discipline -> genre -> workflow order.
        seen: set[str] = set()
        ordered: list[dict[str, Any]] = []
        for item in chosen:
            if item["id"] in seen:
                continue
            seen.add(item["id"])
            ordered.append(item)
        ordered = ordered[:limit]

        if pinned_ids:
            pinned_entries = [
                {**{k: v for k, v in self.by_id[skill_id].items()
                    if k not in ("body", "triggers", "trigger_tokens")},
                 "score": 0.0, "phrase_hits": 0, "reasons": ["project pin"]}
                for skill_id in pinned_ids
            ]
            auto = [item for item in ordered if item["id"] not in set(pinned_ids)]
            effective_limit = max(limit, len(pinned_entries))
            ordered = (pinned_entries + auto)[:effective_limit]

        context = self.compose_context([item["id"] for item in ordered],
                                       query=query, engine=detected,
                                       max_chars=max_context_chars) if include_context else None
        pin = _pin()
        return {
            "schema": SCHEMA,
            "query": query,
            "engine": detected,
            "engine_source": source,
            "needs_engine": detected is None,
            "preferences": {
                "pinned": pinned_ids,
                "ignored": ignored_ids,
                "applied": bool(pinned_ids or ignored_ids),
            },
            "source": {
                "name": "awesome-gamedev-agent-skills",
                "url": pin.get("source"),
                "commit": pin.get("commit"),
                "license": pin.get("license"),
            },
            "skills": ordered,
            "selected": [item["id"] for item in ordered],
            "context": context,
        }

    # -- prompt context --------------------------------------------------
    def compose_context(self, skill_ids: list[str], *, query: str = "",
                        engine: str | None = None,
                        max_chars: int = DEFAULT_CONTEXT_CHARS) -> str:
        pin = _pin()
        lines = [
            "# DEX game-development skill context",
            f"Source: awesome-gamedev-agent-skills @ {pin.get('commit', 'unknown')} "
            f"({pin.get('license', 'Apache-2.0')})",
            f"Engine: {engine or 'unknown'}",
            f"Task: {query or '(not specified)'}",
            "",
            "Read the selected playbooks below before changing the project. "
            "Prefer the project's pinned engine version over the catalog baseline.",
            "",
        ]
        used = sum(len(line) + 1 for line in lines)
        for skill_id in skill_ids:
            skill = self.get(skill_id)
            header = (f"## {skill['name']} ({skill['category_label']})\n"
                      f"{skill['description']}\n\n")
            body = skill["body"].strip()
            block = header + body + "\n\n---\n\n"
            if used + len(block) > max_chars:
                remaining = max(0, max_chars - used - len(header) - 200)
                if remaining <= 0:
                    break
                block = header + body[:remaining].rstrip() + "\n\n[truncated]\n\n---\n\n"
            lines.append(block)
            used += len(block)
            if used >= max_chars:
                break
        return "\n".join(lines).strip() + "\n"


_LIBRARY: SkillLibrary | None = None


def get_library(vendor_dir: Path | None = None) -> SkillLibrary:
    global _LIBRARY
    if vendor_dir is not None:
        return SkillLibrary(vendor_dir)
    if _LIBRARY is None:
        _LIBRARY = SkillLibrary()
    return _LIBRARY


def catalog(**kwargs) -> dict[str, Any]:
    return get_library().catalog(**kwargs)


def route(query: str, **kwargs) -> dict[str, Any]:
    return get_library().route(query, **kwargs)


def get_skill(skill_id: str) -> dict[str, Any]:
    return get_library().get(skill_id)


def get_reference(skill_id: str, name: str) -> dict[str, Any]:
    return get_library().get_reference(skill_id, name)
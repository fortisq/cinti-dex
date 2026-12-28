"""Guided Create G1: persisted chat sessions and a deterministic interviewer.

The draft is the same shape as the classic Studio wizard. The client builds the
final blueprint with the existing `studioBuildBlueprint()` so Classic and Guided
produce the same blueprint; this module only owns the conversation and draft.
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

import config
import engine_catalog
import guided_orchestrator
import guided_plan
import safe_write
import shelf

SCHEMA = "cinti-dex.guided-session/1"
ENGINE_VERSIONS = engine_catalog.VERSIONS
ENGINE_LABELS = engine_catalog.LABELS

SPACE_PACK = ("Synty/POLYGON - Sci-Fi Space Pack/"
              "POLYGON_Scifi_Space_SourceFiles_v2.zip")
FANTASY_PACK = ("Synty/POLYGON - Fantasy Kingdom Pack/"
                "POLYGON_Fantasy_Kingdom_SourceFiles_v6.zip")
STARTERS = {
    "space": [
        {"label": "Space Soldier", "name": "Space Soldier",
         "pack_id": SPACE_PACK,
         "member_path": "SourceFiles/Characters/SK_Chr_BR_SpaceSoldier_Male_01.fbx"},
        {"label": "Crew Captain", "name": "Crew Captain",
         "pack_id": SPACE_PACK,
         "member_path": "SourceFiles/Characters/SK_Chr_CrewCaptain_Female_01.fbx"},
        {"label": "War Robot", "name": "War Robot",
         "pack_id": SPACE_PACK,
         "member_path": "SourceFiles/Characters/SK_Chr_BR_War_Robot_01.fbx"},
    ],
    "fantasy": [
        {"label": "Soldier", "name": "Soldier",
         "pack_id": FANTASY_PACK,
         "member_path": "FBX/Characters/SK_Chr_Soldier_Male_01.fbx"},
        {"label": "Mage", "name": "Mage",
         "pack_id": FANTASY_PACK,
         "member_path": "FBX/Characters/SK_Chr_Mage_01.fbx"},
        {"label": "Headsman", "name": "Headsman",
         "pack_id": FANTASY_PACK,
         "member_path": "FBX/Characters/SK_Chr_Headsman_01.fbx"},
    ],
}

DEFAULT_DRAFT = {
    "name": "",
    "studio": "Cinti Labs",
    "logline": "",
    "pitch": "",
    "engine": "unity",
    "engineVersion": "6000.0.32f1",
    "perspective": "third_person",
    "playersMode": "single",
    "genres": "action_rpg, third_person",
    "setting": "",
    "tone": "",
    "style": "",
    "targetRender": "docs/concepts/ART-001-target.png",
    "refTitle": "Style board",
    "refPath": "docs/references/REF-001-style.png",
    "refApproved": False,
    "palette": [
        {"name": "Primary", "hex": "#1f2a24"},
        {"name": "Accent", "hex": "#f2a33a"},
        {"name": "Sky", "hex": "#b9c4c9"},
    ],
    "features": [{
        "id": "F-001",
        "name": "",
        "description": "",
        "design_note": "",
        "owner": "Gameplay",
        "priority": "must",
        "asset_ids": [],
        "reference_ids": ["REF-001"],
        "level_ids": ["LVL-main"],
    }],
    "milestones": [{
        "id": "M-01",
        "name": "First playable",
        "objective": "Ship a playable vertical slice.",
        "order": 1,
        "target_render": "docs/concepts/ART-001-target.png",
    }],
    "tests": [
        {"id": "T-001", "name": "Core acceptance", "type": "play",
         "expected": "Core loop works", "status": "planned"},
        {"id": "T-002", "name": "Release gate", "type": "release_gate",
         "expected": "No raw AI geometry, untextured primitives, or placeholders",
         "status": "planned"},
    ],
    "selected": [],
    "gaps": [],
    "customAssets": [],
    "budgetSoft": 0,
    "budgetHard": 0,
    "paidJobs": False,
    "approvedBy": "Studio Owner",
}


def utcnow() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def new_message(role: str, text: str, *, kind: str = "text",
             options: list[str] | None = None,
             decision_id: str | None = None,
             payload: dict | None = None) -> dict:
    item = {"role": role, "kind": kind, "text": text, "at": utcnow()}
    if options:
        item["options"] = options
    if decision_id:
        item["decision_id"] = decision_id
    if payload:
        item["payload"] = payload
    return item


class GuidedStore:
    def __init__(self, root: str | Path | None = None):
        self.root = Path(root or (config.DB_DIR / "guided"))
        self.root.mkdir(parents=True, exist_ok=True)

    def _path(self, session_id: str) -> Path:
        if not re.match(r"^GDL-[A-Za-z0-9._-]+$", session_id or ""):
            raise KeyError(session_id)
        return self.root / f"{session_id}.json"

    def save(self, session: dict) -> dict:
        session["updated_at"] = utcnow()
        path = self._path(session["id"])
        temp = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex[:6])
        try:
            safe_write.text(temp, json.dumps(session, indent=2) + "\n")
            temp.replace(path)
        finally:
            if temp.exists():
                try:
                    temp.unlink()
                except OSError:
                    pass
        return session

    def get(self, session_id: str) -> dict:
        path = self._path(session_id)
        if not path.is_file():
            raise KeyError(session_id)
        return json.loads(path.read_text(encoding="utf-8"))

    def list(self, limit: int = 30) -> list[dict]:
        items = []
        for path in self.root.glob("GDL-*.json"):
            try:
                items.append(json.loads(path.read_text(encoding="utf-8")))
            except json.JSONDecodeError:
                continue
        items.sort(key=lambda item: item.get("updated_at") or "", reverse=True)
        return items[:limit]


def draft_sha256(draft: dict) -> str:
    payload = json.dumps(draft or {}, sort_keys=True, separators=(",", ":"))
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _new_session_id() -> str:
    return ("GDL-" + datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") +
            "-" + uuid.uuid4().hex[:6])


def record_checkpoint(session: dict, label: str) -> dict:
    checkpoints = session.setdefault("checkpoints", [])
    seq = int(session.get("checkpoint_seq") or len(checkpoints)) + 1
    session["checkpoint_seq"] = seq
    state = copy.deepcopy(session.get("state") or {})
    item = {
        "id": f"CKP-{seq:04d}-{uuid.uuid4().hex[:6]}",
        "seq": seq,
        "at": utcnow(),
        "label": (label or "checkpoint")[:120],
        "status": session.get("status"),
        "mode": session.get("mode"),
        "step": state.get("step"),
        "project_id": session.get("project_id"),
        "plan_id": (session.get("plan") or {}).get("id"),
        "message_count": len(session.get("messages") or []),
        "draft_sha256": draft_sha256(session.get("draft") or {}),
        "draft": copy.deepcopy(session.get("draft") or {}),
        "state": state,
    }
    checkpoints.append(item)
    if len(checkpoints) > 80:
        del checkpoints[:-80]
    return item


def checkpoint_summary(item: dict) -> dict:
    return {key: item.get(key) for key in (
        "id", "seq", "at", "label", "status", "mode", "step",
        "project_id", "plan_id", "message_count", "draft_sha256")}


def list_checkpoints(session: dict) -> list[dict]:
    return [checkpoint_summary(item) for item in session.get("checkpoints") or []]


def _find_checkpoint(session: dict, checkpoint_id: str) -> dict:
    for item in session.get("checkpoints") or []:
        if item.get("id") == checkpoint_id:
            if item.get("draft_sha256") != draft_sha256(item.get("draft") or {}):
                raise ValueError("checkpoint draft hash mismatch")
            return item
    raise ValueError(f"unknown checkpoint: {checkpoint_id}")


def create_checkpoint(store: GuidedStore, session_id: str,
                      label: str = "manual checkpoint") -> dict:
    session = store.get(session_id)
    item = record_checkpoint(session, label or "manual checkpoint")
    session["messages"].append(new_message(
        "assistant", f"Checkpoint {item['id']} saved.", kind="notice",
        payload={"checkpoint_id": item["id"], "label": item["label"]}))
    return store.save(session)


def rewind_to_checkpoint(store: GuidedStore, session_id: str,
                         checkpoint_id: str) -> dict:
    session = store.get(session_id)
    if session.get("project_id") or session.get("status") == "created":
        raise ValueError(
            "cannot rewind a session after project creation; fork the session instead")
    checkpoint = _find_checkpoint(session, checkpoint_id)
    session["draft"] = copy.deepcopy(checkpoint.get("draft") or {})
    session["state"] = copy.deepcopy(checkpoint.get("state") or {})
    for key in ("plan", "plan_summary", "build_prepared", "build_actions"):
        session.pop(key, None)
    session["plan_approved"] = False
    session["status"] = "ready" if summary(session)["ready"] else "interview"
    session["messages"].append(new_message(
        "assistant",
        f"Rewound to checkpoint {checkpoint_id} ({checkpoint.get('label') or 'checkpoint'}). "
        "The draft and state were restored; the conversation history is intact.",
        kind="notice",
        payload={"checkpoint_id": checkpoint_id, "rewound": True}))
    record_checkpoint(session, f"rewind:{checkpoint.get('seq')}")
    return store.save(session)


def fork_session(store: GuidedStore, session_id: str,
                 checkpoint_id: str | None = None,
                 label: str | None = None) -> dict:
    source = store.get(session_id)
    checkpoint = _find_checkpoint(source, checkpoint_id) if checkpoint_id else None
    if checkpoint:
        draft = copy.deepcopy(checkpoint.get("draft") or {})
        state = copy.deepcopy(checkpoint.get("state") or {})
        messages = copy.deepcopy(
            (source.get("messages") or [])[:int(checkpoint.get("message_count") or 0)])
    else:
        draft = copy.deepcopy(source.get("draft") or {})
        state = copy.deepcopy(source.get("state") or {})
        messages = copy.deepcopy(source.get("messages") or [])
    new_session = {
        "schema": SCHEMA,
        "id": _new_session_id(),
        "status": "interview",
        "mode": "plan",
        "provider": source.get("provider") or "deterministic",
        "model": source.get("model") or "guided-g1",
        "draft": draft,
        "messages": messages,
        "state": state,
        "project_id": None,
        "forked_from": source.get("id"),
        "forked_from_checkpoint": checkpoint_id,
        "created_at": utcnow(),
        "updated_at": utcnow(),
    }
    if label:
        new_session["label"] = str(label)[:120]
    new_session["messages"].append(new_message(
        "assistant",
        f"Forked from {source.get('id')}"
        + (f" at checkpoint {checkpoint_id}" if checkpoint_id else "")
        + ". This session has its own draft and no project.",
        kind="notice"))
    new_session["status"] = "ready" if summary(new_session)["ready"] else "interview"
    record_checkpoint(new_session, "fork created")
    return store.save(new_session)


def resume_session(store: GuidedStore, session_id: str) -> dict:
    session = store.get(session_id)
    session["resumed_at"] = utcnow()
    session["messages"].append(new_message(
        "assistant",
        f"Session {session_id} resumed from disk.",
        kind="notice",
        payload={"resumed_at": session["resumed_at"]}))
    record_checkpoint(session, "resumed")
    return store.save(session)


def build_feature(name: str, index: int) -> dict:
    return {
        "id": f"F-{index:03d}",
        "name": name,
        "description": name,
        "design_note": name,
        "owner": "Gameplay",
        "priority": "must",
        "asset_ids": [],
        "reference_ids": ["REF-001"],
        "level_ids": ["LVL-main"],
    }


def _infer(text: str) -> dict:
    lower = text.lower()
    genres: list[str] = []
    setting = ""
    players = "single"
    features: list[str] = []
    if "rts" in lower or "real-time strategy" in lower:
        genres.append("rts")
        features += ["Fleet command", "Base building"]
    if "rpg" in lower or "role-playing" in lower:
        genres.append("rpg")
        features += ["Character progression", "Dialogue choices"]
    if "mmo" in lower or "massively multiplayer" in lower:
        genres.append("mmo")
        players = "mmo"
        features += ["Shared galaxy", "Faction warfare"]
    if "space" in lower or "sci-fi" in lower or "starship" in lower:
        setting = "a deep-space frontier"
        features.append("Ship travel")
    elif "fantasy" in lower:
        setting = "a fantasy frontier"
    elif "cyberpunk" in lower:
        setting = "a neon cyberpunk city"
    features = list(dict.fromkeys(features))[:4]
    name = ""
    match = re.search(
        r"(?:called|named|title\s*[:=]?\s*)\s*([A-Za-z0-9][A-Za-z0-9 _'\-]{0,40}?)"
        r"(?=\s+(?:where|that|which|who|and|but|set|in|a|an|the)\b|[,.;:]|$)",
        text,
    )
    if match:
        name = match.group(1).strip().rstrip(".")
    return {
        "name": name,
        "genres": ", ".join(genres) or "action_rpg, third_person",
        "playersMode": players,
        "setting": setting,
        "features": features,
    }


def _engine_from(text: str) -> str | None:
    lower = text.lower()
    for engine in ("unity", "godot", "unreal", "bevy"):
        if engine in lower:
            return engine
    return None


def _apply_intro(session: dict, text: str) -> None:
    draft = session["draft"]
    inferred = _infer(text)
    draft["pitch"] = text.strip()
    draft["logline"] = text.strip().rstrip(".")
    if inferred["name"]:
        draft["name"] = inferred["name"]
    draft["genres"] = inferred["genres"]
    draft["playersMode"] = inferred["playersMode"]
    draft["setting"] = inferred["setting"] or "an original world"
    draft["features"] = [build_feature(name, index + 1)
                         for index, name in enumerate(inferred["features"])]
    session["state"]["step"] = "engine" if draft["name"] else "name"


def _ask_engine(session: dict) -> None:
    session["state"]["engine_confirmed"] = False
    session["state"]["pending_decisions"] = ["engine"]
    session["messages"].append(new_message(
        "assistant",
        "Which engine should this target? The classic wizard pins the exact "
        "version; I will use the DEX default for the engine you pick.",
        kind="decision",
        options=[ENGINE_LABELS["unity"], ENGINE_LABELS["godot"],
                 ENGINE_LABELS["unreal"], ENGINE_LABELS["bevy"]],
        decision_id="engine",
    ))
    session["state"]["step"] = "engine"


def _ask_scope(session: dict) -> None:
    session["state"]["scope_confirmed"] = False
    session["state"]["pending_decisions"] = ["scope"]
    names = [feature["name"] for feature in session["draft"]["features"]
             if feature.get("name")]
    if not names:
        session["messages"].append(new_message(
            "assistant",
            "What are the 3-5 core features of the first playable? "
            "Separate them with commas.",
            kind="question",
        ))
        session["state"]["step"] = "scope_edit"
        session["state"]["pending_decisions"] = []
        return
    session["messages"].append(new_message(
        "assistant",
        "I suggest these core features: " + ", ".join(names) +
        ". Use them, or edit the list before we move on.",
        kind="decision",
        options=["Use these features", "Edit features"],
        decision_id="scope",
    ))
    session["state"]["step"] = "scope"


def _ask_style(session: dict) -> None:
    session["state"]["pending_decisions"] = []
    session["messages"].append(new_message(
        "assistant",
        "What should it look like? One or two lines on setting, tone, and art "
        "direction is enough.",
        kind="question",
    ))
    session["state"]["step"] = "style"


def _starter_options(draft: dict) -> list[dict]:
    text = (str(draft.get("setting") or "") + " " +
            str(draft.get("genres") or "")).lower()
    key = "space" if any(word in text for word in
                         ("space", "sci-fi", "starship", "alien")) else "fantasy"
    return STARTERS[key]


def _ask_cast(session: dict) -> None:
    options = _cast_options(session)
    session["state"]["cast_options"] = options
    session["state"]["pending_decisions"] = ["cast"]
    session["messages"].append(new_message(
        "assistant",
        "Pick a starter DEX character for the first playable. These are real "
        "catalogue models (shelf matches for your pitch first); you can replace "
        "it in the classic Casting step later.",
        kind="decision",
        options=[option["label"] for option in options],
        decision_id="cast",
    ))
    session["state"]["step"] = "cast"


def asset_choice(option: dict, engine: str = "unity") -> dict:
    return {
        "key": "dex-" + option["name"].lower().replace(" ", "-"),
        "id": "AST-guided-" + option["name"].lower().replace(" ", "-"),
        "name": option["name"],
        "type": "model",
        "source": "dex",
        "dex": {
            "pack_id": option["pack_id"],
            "member_path": option["member_path"],
            "asset_id": option["name"],
        },
        "licence_id": "LIC-dex",
        "licence_name": "DEX asset licence",
        "path": option["member_path"],
        "engine_import": {
            "scale": 1, "units": "m", "forward": "+z", "up": "+y",
            "pivot": "base", "collision": "none", "lods": 0,
            "materials": 1, "texture_max": 2048, "compression": "none",
            "import_preset": f"{engine or 'unity'}-default",
        },
    }


# Shelf pull is injectable so tests do not read the live registry or catalogue.
_shelf_pull = None


def configure_shelf(pull=None) -> None:
    global _shelf_pull
    _shelf_pull = pull


def _pull_shelf(draft: dict) -> dict:
    return (_shelf_pull or shelf.pull)(draft)


def _cast_options(session: dict) -> list[dict]:
    """Starter cast: shelf characters that match the pitch, then defaults."""
    draft = session.get("draft") or {}
    pulled = session.get("shelf") or {}
    options: list[dict] = []
    if pulled.get("engine") == draft.get("engine"):
        for asset in pulled.get("assets") or []:
            if not asset.get("character"):
                continue
            label = str(asset.get("name") or "").strip()
            if not label or any(item["label"].lower() == label.lower() for item in options):
                continue
            options.append({"label": label, "name": label,
                            "pack_id": asset["pack_id"],
                            "member_path": asset["member_path"],
                            "shelf_asset_id": asset.get("id")})
            if len(options) >= 3:
                break
    for option in _starter_options(draft):
        if len(options) >= 4:
            break
        if not any(item["label"].lower() == option["label"].lower() for item in options):
            options.append(option)
    return options


def _offer_shelf(session: dict, then_scope: bool = True, blocking: bool = True) -> None:
    """After the engine is chosen, reach on the shelf for this pitch."""
    draft = session["draft"]
    state = session["state"]
    state["shelf_engine"] = draft.get("engine")
    try:
        pulled = _pull_shelf(draft)
    except Exception as exc:  # noqa: BLE001 - the interview continues without it
        session["messages"].append(new_message(
            "assistant",
            f"(shelf unavailable: {str(exc)[:160]}; continuing without it)",
            kind="notice"))
        state["shelf_done"] = True
        if then_scope:
            _ask_scope(session)
        return
    session["shelf"] = pulled
    state["shelf_done"] = False
    state["cast_options"] = _cast_options(session)
    if blocking:
        # Deterministic interview: the shelf is the next step. On the provider
        # path and on refresh the card is advisory and does not gate review.
        state["pending_decisions"] = ["shelf"] + [
            item for item in state.get("pending_decisions") or [] if item != "shelf"]
        state["step"] = "shelf"
    session["messages"].append(new_message(
        "assistant",
        f"I checked the {ENGINE_LABELS.get(draft['engine'], draft['engine'])} shelf "
        f"against what you described. " + shelf.describe(pulled) +
        " Tick what to use; playbook systems are built in the project from the "
        "named playbook, gaps need a module.",
        kind="shelf",
        options=["Use selected", "Skip the shelf"],
        decision_id="shelf",
        payload={"engine": pulled.get("engine"), "counts": pulled.get("counts"),
                 "generated_at": pulled.get("generated_at")},
    ))


def choose_shelf(session: dict, selection: dict | None, *, skip: bool = False) -> None:
    """Record the shelf choice on the draft (in place)."""
    draft = session["draft"]
    state = session["state"]
    pulled = session.get("shelf") or {}
    if skip or not pulled:
        draft.pop("shelf", None)
        label = "Skip the shelf."
    else:
        if pulled.get("engine") != draft.get("engine"):
            raise ValueError("the shelf was pulled for another engine; refresh it")
        chosen = shelf.apply_selection(
            pulled, selection if selection is not None else shelf.default_selection(pulled))
        draft["shelf"] = chosen
        by_id = {item["id"]: item for item in pulled.get("assets") or []}
        cast_id = state.get("cast_asset_id")
        kept = [item for item in draft.get("selected") or []
                if item.get("id") == cast_id]
        for asset_id in chosen["assets"]:
            asset = by_id[asset_id]
            choice = asset_choice({"name": asset["name"], "pack_id": asset["pack_id"],
                                   "member_path": asset["member_path"]},
                                  draft.get("engine"))
            if not any(item.get("id") == choice["id"] for item in kept):
                kept.append(choice)
        chosen["asset_choice_ids"] = [item["id"] for item in kept if item.get("id") != cast_id]
        draft["selected"] = kept
        label = (f"Use the shelf: {len(chosen['capabilities'])} system(s), "
                 f"{len(chosen['modules'])} module(s), {len(chosen['playbooks'])} "
                 f"playbook(s), {len(chosen['assets'])} asset(s).")
    state["shelf_done"] = True
    state["pending_decisions"] = [item for item in state.get("pending_decisions") or []
                                  if item != "shelf"]
    session["messages"].append(new_message("user", label, kind="decision"))


def _review(session: dict) -> None:
    draft = session["draft"]
    summary = (
        f"{draft['name']} · {ENGINE_LABELS.get(draft['engine'], draft['engine'])} "
        f"· {draft['genres']} · {draft['playersMode']}\n"
        f"Pitch: {draft['logline'] or draft['pitch']}\n"
        f"Setting: {draft['setting'] or 'not set'}\n"
        f"Look: {draft['style'] or draft['tone'] or 'not set'}\n"
        f"Features: {', '.join(feature['name'] for feature in draft['features'])}\n"
        f"Starter asset: {', '.join(asset['name'] for asset in draft.get('selected') or []) or 'none'}"
    )
    shelf_choice = draft.get("shelf") or {}
    if shelf_choice:
        summary += (f"\nShelf: {len(shelf_choice.get('capabilities') or [])} system(s), "
                    f"{len(shelf_choice.get('modules') or [])} module(s), "
                    f"{len(shelf_choice.get('playbooks') or [])} playbook(s)")
    missing = globals()["summary"](session)["missing"]
    session["state"]["step"] = "review"
    session["state"]["pending_decisions"] = []
    if missing:
        session["messages"].append(new_message(
            "assistant",
            "Here is the draft so far:\n\n" + summary +
            "\n\nStill needed before the project can be created: " +
            ", ".join(missing) + ".",
            kind="text",
        ))
        session["status"] = "interview"
        return
    session["messages"].append(new_message(
        "assistant",
        "Here is the draft I would send to the classic wizard:\n\n" + summary +
        "\n\nCreating the project will run the same audit as the classic path. "
        "You can keep editing in chat.",
        kind="decision",
        options=["Create project", "Keep editing"],
        decision_id="create",
    ))
    session["status"] = "ready"


def create_session(store: GuidedStore, *, message: str | None = None,
                   provider: str = "deterministic",
                   model: str = "guided-g1",
                   orchestrator=None) -> dict:
    session = {
        "schema": SCHEMA,
        "id": _new_session_id(),
        "status": "interview",
        "mode": "plan",
        "provider": provider,
        "model": model,
        "draft": copy.deepcopy(DEFAULT_DRAFT),
        "messages": [new_message(
            "assistant",
            "What game do you want to build? A sentence or a genre mix is enough. "
            "I will turn it into the same blueprint the classic wizard builds.",
            kind="question",
        )],
        "state": {
            "step": "intro",
            "engine_confirmed": False,
            "scope_confirmed": False,
            "pending_decisions": [],
        },
        "project_id": None,
        "created_at": utcnow(),
        "updated_at": utcnow(),
    }
    record_checkpoint(session, "session created")
    if message:
        _complete_turn(store, session, message, orchestrator)
    return store.save(session)


def _invalidate_plan(session: dict) -> None:
    """A draft change invalidates any plan built from the previous draft."""
    session.pop("plan", None)
    session.pop("plan_summary", None)
    session["plan_approved"] = False


def _complete_turn(store: GuidedStore, session: dict, text: str,
                   orchestrator=None) -> dict:
    text = (text or "").strip()
    if not text:
        raise ValueError("message is empty")
    _invalidate_plan(session)
    session["messages"].append(new_message("user", text))
    return _continue_turn(store, session, text, orchestrator)


def _continue_turn(store: GuidedStore, session: dict, text: str,
                   orchestrator=None) -> dict:
    provider = str(session.get("provider") or "deterministic")
    if provider != "deterministic" and orchestrator is not None and \
            str(session.get("mode") or "plan") == "plan":
        try:
            result = orchestrator.turn(session)
            start = len(session["messages"])
            _apply_envelope(session, result.get("envelope") or {}, text)
            _record_usage(session, result, start)
            record_checkpoint(session, "provider turn")
            return store.save(session)
        except Exception as exc:  # noqa: BLE001 - model failures fall back safely
            session["fallback_count"] = int(session.get("fallback_count") or 0) + 1
            session["messages"].append(new_message(
                "assistant",
                f"(orchestrator error, falling back to the deterministic interviewer: "
                f"{str(exc)[:120]})",
                kind="notice",
                payload={"error": str(exc)[:600], "fallback": True},
            ))
    _deterministic_turn(session, text)
    record_checkpoint(session, "turn")
    return store.save(session)


def _step_intro(session: dict, text: str) -> None:
    _apply_intro(session, text)
    if session["state"]["step"] == "name":
        session["messages"].append(new_message(
            "assistant",
            "Good. What should we call it?",
            kind="question",
        ))
    else:
        _ask_engine(session)


def _step_name(session: dict, text: str) -> None:
    draft = session["draft"]
    cleaned = text.strip().strip('"').strip("'")
    if cleaned.lower() not in ("keep", "skip", "untitled", "no"):
        draft["name"] = cleaned[:60]
    if not draft["name"]:
        draft["name"] = "Untitled Project"
    _ask_engine(session)


def _step_engine(session: dict, text: str) -> None:
    draft = session["draft"]
    engine = _engine_from(text)
    if not engine:
        session["messages"].append(new_message(
            "assistant",
            "I need one of Unity, Godot, Unreal, or Bevy for the pinned "
            "toolchain. Which one?",
            kind="question",
        ))
        return
    draft["engine"] = engine
    draft["engineVersion"] = ENGINE_VERSIONS[engine]
    session["state"]["engine_confirmed"] = True
    session["state"]["pending_decisions"] = [
        item for item in (session["state"].get("pending_decisions") or [])
        if item != "engine"
    ]
    _offer_shelf(session)


def _step_shelf(session: dict, text: str) -> None:
    lowered = text.lower()
    choose_shelf(session, None, skip=any(word in lowered for word in ("skip", "no", "none")))
    _after_shelf(session)


def _after_shelf(session: dict) -> None:
    if not session["state"].get("scope_confirmed", True):
        _ask_scope(session)
    else:
        _prompt_next(session)


def _ensure_features(draft: dict) -> None:
    """Confirming an empty scope keeps one named feature, as scope_edit does."""
    if not any(feature.get("name") for feature in draft.get("features") or []):
        draft["features"] = [build_feature("Core gameplay loop", 1)]


def _step_scope(session: dict, text: str) -> None:
    lowered = text.lower()
    if any(word in lowered for word in ("edit", "change", "different")):
        session["state"]["scope_confirmed"] = False
        session["messages"].append(new_message(
            "assistant",
            "List the features you want, separated by commas.",
            kind="question",
        ))
        session["state"]["step"] = "scope_edit"
        return
    _ensure_features(session["draft"])
    session["state"]["scope_confirmed"] = True
    session["state"]["pending_decisions"] = [
        item for item in (session["state"].get("pending_decisions") or [])
        if item != "scope"
    ]
    _ask_style(session)


def _step_scope_edit(session: dict, text: str) -> None:
    draft = session["draft"]
    names = [name.strip() for name in re.split(r"[,;\n]", text) if name.strip()]
    if not names:
        names = ["Core gameplay loop"]
    draft["features"] = [build_feature(name, index + 1)
                         for index, name in enumerate(names[:8])]
    session["state"]["scope_confirmed"] = True
    session["state"]["pending_decisions"] = [
        item for item in (session["state"].get("pending_decisions") or [])
        if item != "scope"
    ]
    _ask_style(session)


def _step_style(session: dict, text: str) -> None:
    draft = session["draft"]
    draft["style"] = text
    draft["tone"] = text.split(".")[0][:120]
    _ask_cast(session)


def _step_cast(session: dict, text: str) -> None:
    draft = session["draft"]
    options = (session.get("state") or {}).get("cast_options") or _cast_options(session)
    chosen = next((option for option in options
                   if option["label"].lower() in text.lower()), None)
    if not chosen:
        session["messages"].append(new_message(
            "assistant",
            "Pick one of the starter characters: " +
            ", ".join(option["label"] for option in options),
            kind="question",
        ))
        return
    _set_cast(draft, session.setdefault("state", {}), chosen)
    session["messages"].append(new_message(
        "user", "Cast " + chosen["label"] + ".", kind="decision"))
    _review(session)


def _set_cast(draft: dict, state: dict, chosen: dict) -> None:
    """Cast the starter character first; keep assets picked from the shelf."""
    choice = asset_choice(chosen, draft.get("engine"))
    previous = state.get("cast_asset_id")
    shelf_ids = set(((draft.get("shelf") or {}).get("asset_choice_ids")) or [])
    kept = [item for item in draft.get("selected") or []
            if item.get("id") in shelf_ids and item.get("id") not in (previous, choice["id"])]
    draft["selected"] = [choice] + kept
    draft["refApproved"] = True
    state["cast_asset_id"] = choice["id"]


def _step_review(session: dict, text: str) -> None:
    lowered = text.lower()
    if any(word in lowered for word in ("create", "yes", "go", "build")):
        session["status"] = "ready"
        session["messages"].append(new_message(
            "assistant",
            "Ready. The Create project button will build the blueprint, "
            "create the project, and run the completeness audit.",
            kind="text",
        ))
        return
    _review(session)


# Public interview flow: the transition table is the one place that says what
# each step may become. ``None`` means the step parks until the Create button.
INTERVIEW_STEPS = ("intro", "name", "engine", "shelf", "scope", "scope_edit",
                   "style", "cast", "review")
INTERVIEW_TRANSITIONS: dict[str, str | tuple[str, ...] | None] = {
    "intro": ("name", "engine"),
    "name": "engine",
    "engine": "shelf",
    "shelf": "scope",
    "scope": ("style", "scope_edit"),
    "scope_edit": "style",
    "style": "cast",
    "cast": "review",
    "review": None,
}

INTERVIEW_HANDLERS = {
    "intro": _step_intro,
    "name": _step_name,
    "engine": _step_engine,
    "shelf": _step_shelf,
    "scope": _step_scope,
    "scope_edit": _step_scope_edit,
    "style": _step_style,
    "cast": _step_cast,
    "review": _step_review,
}

# Steps whose prompt is asked by an ``_ask_*`` helper (shared with _prompt_next).
ASK_HANDLERS = {
    "engine": _ask_engine,
    "shelf": _offer_shelf,
    "scope": _ask_scope,
    "style": _ask_style,
    "cast": _ask_cast,
}


def interview_flow() -> dict:
    """Public description of the guided interview for UI, tests, and docs."""
    transitions = {}
    for step, target in INTERVIEW_TRANSITIONS.items():
        if target is None:
            transitions[step] = []
        elif isinstance(target, str):
            transitions[step] = [target]
        else:
            transitions[step] = list(target)
    return {"steps": list(INTERVIEW_STEPS), "transitions": transitions}


def _deterministic_turn(session: dict, text: str) -> None:
    step = (session.get("state") or {}).get("step") or "intro"
    handler = INTERVIEW_HANDLERS.get(step)
    if handler is None:
        session["messages"].append(new_message(
            "assistant",
            "I have the draft. Use the Create project button or the classic "
            "wizard to continue.",
            kind="text",
        ))
        return None
    handler(session, text)
    return None


def post_message(store: GuidedStore, session_id: str, text: str,
                 orchestrator=None) -> dict:
    session = store.get(session_id)
    return _complete_turn(store, session, text, orchestrator)


def apply_decision(store: GuidedStore, session_id: str, decision_id: str,
                   value: str) -> dict:
    session = store.get(session_id)
    decision_id = (decision_id or "").strip().lower()
    if decision_id != "create":
        _invalidate_plan(session)
    draft = session["draft"]
    state = session.setdefault("state", {})
    # Decisions arrive from buttons that may be stale. Refuse one whose
    # prerequisite is not met instead of silently jumping the interview.
    if decision_id == "scope" and not state.get("engine_confirmed", True):
        raise ValueError("choose the engine before confirming the scope")
    if decision_id == "cast" and not state.get("scope_confirmed", True):
        raise ValueError("confirm the feature scope before casting")
    if decision_id == "shelf" and not session.get("shelf"):
        raise ValueError("no shelf has been pulled for this session")
    if decision_id == "create" and re.search(r"create|yes", value or "", re.I) \
            and not summary(session)["ready"]:
        raise ValueError("the draft is not ready: " + ", ".join(summary(session)["missing"]))
    if decision_id == "engine":
        engine = _engine_from(value)
        if not engine:
            raise ValueError("engine must be Unity, Godot, Unreal, or Bevy")
        draft["engine"] = engine
        draft["engineVersion"] = ENGINE_VERSIONS[engine]
        session["state"]["engine_confirmed"] = True
        session["state"]["pending_decisions"] = [
            item for item in (session["state"].get("pending_decisions") or [])
            if item != "engine"
        ]
        session["messages"].append(new_message(
            "user", f"Use {ENGINE_LABELS[engine]}.", kind="decision"))
        _offer_shelf(session)
    elif decision_id == "shelf":
        was_step = state.get("step") == "shelf"
        choose_shelf(session, None, skip=bool(re.search(r"skip|no\b|none", value or "", re.I)))
        if was_step:
            _after_shelf(session)
    elif decision_id == "scope":
        if "shelf" in (state.get("pending_decisions") or []):
            state["shelf_done"] = True
            state["pending_decisions"] = [item for item in state["pending_decisions"]
                                          if item != "shelf"]
        session["messages"].append(new_message("user", value, kind="decision"))
        if "edit" in value.lower():
            session["state"]["scope_confirmed"] = False
            session["messages"].append(new_message(
                "assistant",
                "List the features you want, separated by commas.",
                kind="question",
            ))
            session["state"]["step"] = "scope_edit"
        else:
            _ensure_features(draft)
            session["state"]["scope_confirmed"] = True
            session["state"]["pending_decisions"] = [
                item for item in (session["state"].get("pending_decisions") or [])
                if item != "scope"
            ]
            _ask_style(session)
    elif decision_id == "cast":
        session["messages"].append(new_message("user", value, kind="decision"))
        options = state.get("cast_options") or _cast_options(session)
        chosen = next((option for option in options
                       if option["label"].lower() in value.lower()), None)
        if not chosen:
            raise ValueError("unknown starter asset")
        _set_cast(draft, state, chosen)
        session["state"]["pending_decisions"] = [
            item for item in (session["state"].get("pending_decisions") or [])
            if item != "cast"
        ]
        _review(session)
    elif decision_id == "create":
        session["messages"].append(new_message("user", value, kind="decision"))
        if "create" in value.lower() or "yes" in value.lower():
            session["status"] = "ready"
            session["messages"].append(new_message(
                "assistant",
                "Ready. The Create project button will build the blueprint, "
                "create the project, and run the completeness audit.",
                kind="text",
            ))
        else:
            session["messages"].append(new_message(
                "assistant",
                "Keep editing in chat. I will leave the draft open.",
                kind="text",
            ))
    else:
        raise ValueError(f"unknown decision: {decision_id}")
    record_checkpoint(session, f"decision:{decision_id}")
    return store.save(session)


def answer_decision(store: GuidedStore, session_id: str, decision_id: str,
                    value: str, orchestrator=None) -> dict:
    session = store.get(session_id)
    _invalidate_plan(session)
    decision_id = (decision_id or "").strip().lower()
    if decision_id in ("create", "shelf") or \
            str(session.get("provider") or "deterministic") == "deterministic":
        return apply_decision(store, session_id, decision_id, value)
    if orchestrator is None:
        return apply_decision(store, session_id, decision_id, value)
    state = session.setdefault("state", {})
    state["pending_decisions"] = [
        item for item in (state.get("pending_decisions") or [])
        if item != decision_id
    ]
    session["messages"].append(new_message("user", value, kind="decision"))
    return _continue_turn(store, session, value, orchestrator)


def blueprint_shelf(session: dict) -> dict | None:
    """The shelf choice as the blueprint's ``x-shelf`` extension, or None.

    Modules are named by registry id; the engine adapter re-reads them from
    the live registry before copying anything.
    """
    draft = session.get("draft") or {}
    choice = draft.get("shelf") or {}
    pulled = session.get("shelf") or {}
    if not choice or choice.get("engine") != draft.get("engine"):
        return None
    extras = {str(item.get("id")): item for item in pulled.get("extras") or []}
    systems = {str(item.get("id")): item for item in pulled.get("systems") or []}
    modules: dict[str, dict] = {}
    # A chosen system backed by a shelf module or a covering template brings
    # that module along; extras are the modules ticked directly.
    for capability in choice.get("capabilities") or []:
        system = systems.get(str(capability)) or {}
        if system.get("status") in ("module", "template") and system.get("module_id"):
            modules.setdefault(str(system["module_id"]), {
                "id": system["module_id"], "name": system.get("module_name"),
                "licence": system.get("licence"), "for": capability})
    for module_id in choice.get("modules") or []:
        item = extras.get(module_id) or {}
        modules.setdefault(module_id, {"id": module_id, "name": item.get("name"),
                                       "licence": item.get("licence")})
    return {
        "schema": "cinti-dex.shelf-choice/1",
        "engine": choice.get("engine"),
        "capabilities": list(choice.get("capabilities") or []),
        "planned_builds": list(choice.get("playbook_capabilities") or []),
        "modules": list(modules.values()),
        "playbooks": list(choice.get("playbooks") or []),
        "session_id": session.get("id"),
    }


def select_shelf(store: GuidedStore, session_id: str, selection: dict | None,
                 *, skip: bool = False) -> dict:
    """Apply the user's ticked shelf items (or skip) and continue the interview."""
    session = store.get(session_id)
    if not session.get("shelf"):
        raise ValueError("no shelf has been pulled for this session")
    if session.get("status") == "created":
        raise ValueError("the project is already created; change it in the project")
    _invalidate_plan(session)
    was_step = (session.get("state") or {}).get("step") == "shelf"
    choose_shelf(session, selection, skip=skip)
    if was_step:
        _after_shelf(session)
    elif summary(session)["ready"] and session.get("status") != "created":
        _review(session)
    record_checkpoint(session, "shelf chosen")
    return store.save(session)


def refresh_shelf(store: GuidedStore, session_id: str) -> dict:
    """Pull the shelf again for the current draft (pitch or features changed)."""
    session = store.get(session_id)
    draft = session.get("draft") or {}
    if not (session.get("state") or {}).get("engine_confirmed"):
        raise ValueError("choose the engine before pulling the shelf")
    if not draft.get("engine"):
        raise ValueError("choose the engine before pulling the shelf")
    _offer_shelf(session, then_scope=False, blocking=False)
    record_checkpoint(session, "shelf refreshed")
    return store.save(session)


def resolve_plan(store: GuidedStore, session_id: str, *,
                 constraints: dict | None = None,
                 provider_store=None,
                 capabilities: list[str] | None = None,
                 capability_modules: dict[str, str] | None = None,
                 auto_capabilities: bool = True) -> dict:
    session = store.get(session_id)
    draft = session.get("draft") or {}
    missing = []
    if not draft.get("name"):
        missing.append("name")
    if not draft.get("engine"):
        missing.append("engine")
    if not any(feature.get("name") for feature in draft.get("features") or []):
        missing.append("features")
    if missing:
        raise ValueError("plan needs " + ", ".join(missing))
    plan = guided_plan.build_plan(
        session, constraints=constraints, provider_store=provider_store,
        capabilities=capabilities, capability_modules=capability_modules,
        auto_capabilities=auto_capabilities)
    session["plan"] = plan
    session["plan_summary"] = guided_plan.summary(plan)
    session["plan_approved"] = False
    text = (
        f"Plan {plan['id']} resolved: engine {plan['engine_recommendation'].get('engine')}, "
        f"{len(plan['capability_plan'].get('capabilities') or [])} capabilities, "
        f"{len(plan['capability_plan'].get('selected_modules') or [])} modules, "
        f"{len(plan.get('gaps') or [])} gap(s). No project or spend was created."
    )
    session["messages"].append(new_message(
        "assistant", text, kind="plan",
        payload={"plan_id": plan["id"],
                 "gaps": plan.get("gaps") or [],
                 "engine": plan["engine_recommendation"].get("engine"),
                 "assembly_status": plan["capability_plan"].get("status")},
    ))
    record_checkpoint(session, "plan resolved")
    return store.save(session)


def approve_plan(store: GuidedStore, session_id: str,
                 approved_by: str = "Studio Owner") -> dict:
    session = store.get(session_id)
    plan = session.get("plan")
    if not plan:
        raise ValueError("resolve the Plan Room plan first")
    if (plan.get("capability_plan") or {}).get("status") != "ready" or plan.get("gaps"):
        raise ValueError("the plan has blocking capability gaps; resolve them first")
    session["plan_approved"] = True
    session["plan_approved_at"] = utcnow()
    session["plan_approved_by"] = approved_by or "Studio Owner"
    plan["approved"] = True
    plan["approved_by"] = session["plan_approved_by"]
    plan["approved_at"] = session["plan_approved_at"]
    session["messages"].append(new_message(
        "assistant",
        f"Plan {plan.get('id')} approved by {session['plan_approved_by']}. "
        "Build mode can now prepare approval cards for this project.",
        kind="notice",
        payload={"plan_id": plan.get("id"), "approved_by": session["plan_approved_by"]},
    ))
    record_checkpoint(session, "plan approved")
    return store.save(session)


def _next_step(draft: dict, state: dict) -> str:
    if not draft.get("name"):
        return "name"
    if not state.get("engine_confirmed", True):
        return "engine"
    if not state.get("scope_confirmed", True):
        return "scope"
    if not (draft.get("style") or draft.get("tone")):
        return "style"
    if not draft.get("selected"):
        return "cast"
    return "review"


def _apply_tool(draft: dict, state: dict, name: str, args: dict,
                text: str) -> None:
    pending = state.setdefault("pending_decisions", [])
    if name == "set_identity":
        if "name" in args:
            draft["name"] = str(args["name"]).strip()[:60]
        if "studio" in args:
            draft["studio"] = str(args["studio"]).strip()[:80]
        if "logline" in args:
            draft["logline"] = str(args["logline"]).strip()[:1000]
        if "pitch" in args:
            draft["pitch"] = str(args["pitch"]).strip()[:2000]
        return
    if name == "set_engine":
        engine = _engine_from(str(args.get("engine") or ""))
        if not engine:
            raise ValueError("engine must be Unity, Godot, Unreal, or Bevy")
        if "engine" not in pending and state.get("step") != "engine" and \
                _engine_from(text) != engine:
            raise ValueError("engine change requires an engine decision")
        draft["engine"] = engine
        draft["engineVersion"] = ENGINE_VERSIONS[engine]
        state["engine_confirmed"] = True
        state["pending_decisions"] = [item for item in pending if item != "engine"]
        return
    if name == "set_game":
        genres = args.get("genres")
        if isinstance(genres, list):
            genres = ", ".join(str(item).strip() for item in genres if str(item).strip())
        if genres is not None:
            draft["genres"] = str(genres).strip()[:200]
        if "perspective" in args:
            draft["perspective"] = str(args["perspective"]).strip()[:60]
        if "players" in args:
            players = str(args["players"]).strip().lower()
            if players not in guided_orchestrator.ALLOWED_PLAYERS:
                raise ValueError("players must be single, coop, multiplayer, or mmo")
            draft["playersMode"] = players
        for key in ("setting", "tone", "style"):
            if key in args:
                draft[key] = str(args[key]).strip()[:1000]
        return
    if name == "set_features":
        items = args.get("features")
        if isinstance(items, str):
            items = [item.strip() for item in re.split(r"[,;\n]", items) if item.strip()]
        if not isinstance(items, list) or not items:
            raise ValueError("features must be a non-empty list")
        if len(items) > 8:
            raise ValueError("features is limited to 8 entries")
        features = []
        for index, item in enumerate(items, 1):
            if isinstance(item, dict):
                feature_name = str(item.get("name") or "").strip()
                priority = str(item.get("priority") or "must").strip().lower()
                if priority not in ("must", "should", "could"):
                    raise ValueError("feature priority must be must, should, or could")
            else:
                feature_name = str(item or "").strip()
                priority = "must"
            if not feature_name or len(feature_name) > 80:
                raise ValueError("each feature needs a name (max 80 chars)")
            feature = build_feature(feature_name, index)
            feature["priority"] = priority
            features.append(feature)
        draft["features"] = features
        state["scope_confirmed"] = False
        return
    if name == "confirm_scope":
        lowered = text.lower()
        approved = (
            "scope" in pending or state.get("step") == "scope" or
            any(word in lowered for word in
                ("use these", "approve", "yes", "looks good", "keep them"))
        )
        if not approved:
            raise ValueError("scope confirmation requires an approved scope decision")
        state["scope_confirmed"] = True
        state["pending_decisions"] = [item for item in pending if item != "scope"]
        return
    if name == "set_cast":
        wanted = str(args.get("asset") or "").strip().lower()
        options = state.get("cast_options") or _starter_options(draft)
        chosen = next((option for option in options
                       if option["label"].lower() == wanted), None)
        if chosen is None:
            chosen = next((option for option in options
                           if option["label"].lower() in wanted), None)
        if chosen is None:
            raise ValueError("cast asset must be one of the listed starter characters")
        _set_cast(draft, state, chosen)
        state["pending_decisions"] = [item for item in pending if item != "cast"]
        return
    raise ValueError(f"unknown tool: {name}")


def _seed_from_intro(session: dict) -> None:
    draft = session.get("draft") or {}
    intro = next((str(message.get("text") or "") for message in
                  session.get("messages") or []
                  if message.get("role") == "user"), "")
    if not intro:
        return
    inferred = _infer(intro)
    if not draft.get("name") and inferred.get("name"):
        draft["name"] = inferred["name"]
    if not draft.get("pitch"):
        draft["pitch"] = intro.strip()[:2000]
    if not draft.get("logline"):
        draft["logline"] = intro.strip().rstrip(".")[:1000]
    if not draft.get("setting") and inferred.get("setting"):
        draft["setting"] = inferred["setting"]
    if draft.get("genres") in ("", "action_rpg, third_person") and inferred.get("genres"):
        draft["genres"] = inferred["genres"]
    if draft.get("playersMode") == "single" and inferred.get("playersMode") != "single":
        draft["playersMode"] = inferred["playersMode"]
    if inferred.get("features") and not any(
            feature.get("name") for feature in draft.get("features") or []):
        draft["features"] = [build_feature(name, index + 1)
                             for index, name in enumerate(inferred["features"])]
        session.setdefault("state", {})["scope_confirmed"] = False


def _prompt_next(session: dict) -> None:
    draft = session["draft"]
    state = session["state"]
    step = _next_step(draft, state)
    state["step"] = step
    if step == "name":
        session["messages"].append(new_message(
            "assistant", "What should we call it?", kind="question"))
    elif step in ASK_HANDLERS:
        ASK_HANDLERS[step](session)
    elif summary(session)["ready"]:
        _review(session)


def _apply_envelope(session: dict, envelope: dict, text: str) -> None:
    if not isinstance(envelope, dict):
        raise ValueError("envelope is not an object")
    draft = copy.deepcopy(session.get("draft") or {})
    state = copy.deepcopy(session.get("state") or {})
    prior_step = state.get("step")
    prior_engine = (draft.get("engine"), bool(state.get("engine_confirmed")))
    tool_calls = envelope.get("tool_calls") or []
    if not isinstance(tool_calls, list):
        raise ValueError("tool_calls must be a list")
    for call in tool_calls:
        if not isinstance(call, dict):
            raise ValueError("tool call must be an object")
        name = str(call.get("name") or "")
        args = call.get("args") or {}
        if not isinstance(args, dict):
            raise ValueError(f"{name} args must be an object")
        _apply_tool(draft, state, name, args, text)
    # The user answered the style question but the model did not record it.
    if prior_step == "style" and not (draft.get("style") or draft.get("tone")) \
            and text.strip():
        draft["style"] = text.strip()[:1000]
        draft["tone"] = text.strip().split(".")[0][:120]
    session["draft"] = draft
    session["state"] = state
    _seed_from_intro(session)
    draft = session["draft"]
    state = session["state"]
    engine_now = (draft.get("engine"), bool(state.get("engine_confirmed")))
    needs_shelf = engine_now[1] and (engine_now != prior_engine or
                                     state.get("shelf_engine") != draft.get("engine"))
    if not state.get("cast_options"):
        state["cast_options"] = _cast_options(session)
    message = str(envelope.get("message") or "").strip()
    if message:
        session["messages"].append(new_message("assistant", message))
    if needs_shelf:
        _offer_shelf(session, then_scope=False, blocking=False)
    blockers = [str(item) for item in (envelope.get("blockers") or []) if str(item).strip()]
    if blockers:
        session["blockers"] = blockers
        session["messages"].append(new_message(
            "assistant", "Blockers: " + "; ".join(blockers), kind="notice"))
    questions = envelope.get("questions") or []
    asked = False
    for question in questions:
        qid = str(question.get("id") or "question")
        if qid == "scope" and not any(
                feature.get("name") for feature in draft.get("features") or []):
            _ask_scope(session)
            asked = True
            continue
        if qid == "create" and not summary(session)["ready"]:
            continue
        options = [str(item) for item in (question.get("options") or [])]
        session["messages"].append(new_message(
            "assistant", str(question.get("text") or "").strip(),
            kind="decision" if options else "question",
            options=options or None,
            decision_id=qid if options else None,
        ))
        asked = True
        if options:
            state["pending_decisions"] = list(dict.fromkeys(
                (state.get("pending_decisions") or []) + [qid]))
    pending = state.get("pending_decisions") or []
    if pending:
        state["step"] = pending[0]
    else:
        state["step"] = _next_step(draft, state)
    ready = summary(session)["ready"]
    if not pending and not asked and not ready and session.get("status") != "created":
        _prompt_next(session)
        pending = state.get("pending_decisions") or []
        if pending:
            state["step"] = pending[0]
        ready = summary(session)["ready"]
    if not pending and ready:
        if session.get("status") != "created":
            _review(session)
    elif ready:
        session["status"] = "ready"
    else:
        session["status"] = "interview"


def _record_usage(session: dict, result: dict, start: int = 0) -> None:
    usage = guided_orchestrator.normalize_usage(result.get("usage"))
    cost = float(result.get("cost_usd") or 0.0)
    total = session.setdefault("usage", {
        "prompt_tokens": 0, "completion_tokens": 0,
        "total_tokens": 0, "cost_usd": 0.0, "turns": 0,
    })
    for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
        total[key] = int(total.get(key) or 0) + usage[key]
    total["cost_usd"] = round(float(total.get("cost_usd") or 0.0) + cost, 8)
    total["turns"] = int(total.get("turns") or 0) + 1
    last = {
        "provider": result.get("provider") or session.get("provider"),
        "model": result.get("model") or session.get("model"),
        "mode": result.get("mode"),
        "usage": usage,
        "cost_usd": cost,
        "repair_attempted": bool(result.get("repair_attempted")),
        "tools": [
            str(call.get("name"))
            for call in ((result.get("envelope") or {}).get("tool_calls") or [])
            if isinstance(call, dict)
        ],
    }
    session["last_turn"] = last
    messages = session.get("messages") or []
    target = next((message for message in messages[start:]
                   if message.get("role") == "assistant"), None)
    if target is None:
        target = next((message for message in reversed(messages)
                       if message.get("role") == "assistant"), None)
    if target is not None:
        target["payload"] = {**(target.get("payload") or {}), **last}


def set_mode(store: GuidedStore, session_id: str, mode: str) -> dict:
    mode = (mode or "").strip().lower()
    if mode not in ("plan", "build"):
        raise ValueError("mode must be plan or build")
    session = store.get(session_id)
    session["mode"] = mode
    session["messages"].append(new_message(
        "assistant",
        "Switched to " + mode + " mode." +
        (" Build actions require an approved plan and a per-action card." if mode == "build" else ""),
        kind="text",
    ))
    record_checkpoint(session, f"mode:{mode}")
    return store.save(session)


def set_model(store: GuidedStore, session_id: str, provider: str,
              model: str) -> dict:
    session = store.get(session_id)
    provider = (provider or "deterministic").strip()
    model = (model or "guided-g1").strip()
    if provider != "deterministic" and not model:
        raise ValueError("model is required for a provider orchestrator")
    changed = (session.get("provider"), session.get("model")) != (provider, model)
    session["provider"] = provider
    session["model"] = model
    if changed:
        label = "deterministic interviewer" if provider == "deterministic" else f"{provider} / {model}"
        session["messages"].append(new_message(
            "assistant", f"Orchestrator set to {label}.", kind="notice"))
        record_checkpoint(session, "model changed")
    return store.save(session)


def summary(session: dict) -> dict:
    draft = session.get("draft") or {}
    state = session.get("state") or {}
    missing = []
    if not draft.get("name"):
        missing.append("name")
    if not (draft.get("logline") or draft.get("pitch")):
        missing.append("pitch")
    if not state.get("engine_confirmed", True):
        missing.append("engine")
    if not state.get("scope_confirmed", True):
        missing.append("scope")
    if not draft.get("features") or not draft["features"][0].get("name"):
        missing.append("features")
    if not draft.get("selected"):
        missing.append("starter asset")
    usage = session.get("usage") or {
        "prompt_tokens": 0, "completion_tokens": 0,
        "total_tokens": 0, "cost_usd": 0.0, "turns": 0,
    }
    return {
        "ready": not missing,
        "missing": missing,
        "name": draft.get("name"),
        "engine": draft.get("engine"),
        "engine_version": draft.get("engineVersion"),
        "genres": draft.get("genres"),
        "players": draft.get("playersMode"),
        "setting": draft.get("setting"),
        "features": [feature.get("name") for feature in draft.get("features") or []],
        "milestones": len(draft.get("milestones") or []),
        "tests": len(draft.get("tests") or []),
        "blockers": session.get("blockers") or [],
        "usage": usage,
        "cost_usd": usage.get("cost_usd", 0.0),
        "tokens": usage.get("total_tokens", 0),
        "fallback_count": int(session.get("fallback_count") or 0),
        "plan": session.get("plan_summary"),
        "plan_approved": bool(session.get("plan_approved")),
        "build_ready": bool(
            session.get("project_id") and session.get("plan_approved")
            and (session.get("plan_summary") or {}).get("assembly_status") == "ready"),
        "build_actions": len(session.get("build_actions") or []),
        "checkpoints": len(session.get("checkpoints") or []),
        "last_checkpoint": (list_checkpoints(session) or [None])[-1],
        "status": session.get("status"),
        "mode": session.get("mode"),
        "provider": session.get("provider"),
        "model": session.get("model"),
    }
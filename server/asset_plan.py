"""DEX-first asset planning after reference approval.

The plan searches the indexed DEX catalog before anything is generated. Each
need gets ranked candidates and alternatives; only needs with no credible match
are marked as generation gaps.
"""

from __future__ import annotations

import json
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

import database

SCHEMA = "cinti-dex.asset-plan/1"
PLAN_DIR = "asset-plans"
STOPWORDS = {
    "the", "and", "with", "from", "for", "into", "that", "this", "your",
    "a", "an", "of", "to", "in", "on", "or", "as", "is", "be", "no",
    "not", "has", "have", "using", "use", "one", "all", "any", "very",
    "suitable", "right", "proper", "good", "best",
}


from dex_util import utcnow as _utcnow

def _tokens(text: str) -> list[str]:
    raw = re.split(r"[^a-z0-9]+", (text or "").lower())
    return [word for word in raw if len(word) > 2 and word not in STOPWORDS]


CATEGORY_GROUPS = {
    "3d": {"3d", "model"},
    "model": {"3d", "model"},
    "texture": {"texture", "material"},
    "material": {"texture", "material"},
    "audio": {"audio", "music", "sfx"},
    "music": {"audio", "music", "sfx"},
    "sfx": {"audio", "music", "sfx"},
    "interface": {"interface", "ui"},
    "ui": {"interface", "ui"},
    "animation": {"animation"},
    "vfx": {"vfx", "fx"},
}


def _category_matches(asset_category: str, need_category: str) -> bool:
    asset_category = (asset_category or "").lower()
    need_category = (need_category or "").lower()
    if not need_category:
        return True
    return asset_category in CATEGORY_GROUPS.get(need_category, {need_category})


def _category_for(text: str, default: str = "3d") -> str:
    words = {word for word in re.split(r"[^a-z0-9]+", (text or "").lower()) if word}
    if words & {"music", "soundtrack", "song"}:
        return "music"
    if words & {"sfx", "sound", "audio", "wind", "footstep", "steps",
                "swing", "bark", "ambience", "voice"}:
        return "audio"
    if words & {"texture", "albedo", "material", "moss"}:
        return "texture"
    if words & {"hud", "ui", "menu", "panel", "icon", "cursor",
                "screens", "screen"}:
        return "interface"
    return default


# Extensions that only one engine can consume. Cached/cooked editor artefacts
# must never be recommended for a different engine.
ENGINE_EXCLUSIVE = {
    ".uasset": "unreal",
    ".umap": "unreal",
    ".unitypackage": "unity",
}
ENGINE_PREFERRED = {
    "unity": {
        "3d": {".fbx", ".gltf", ".glb", ".obj", ".blend"},
        "texture": {".png", ".tga", ".psd", ".jpg", ".jpeg"},
        "interface": {".png", ".jpg", ".jpeg", ".psd"},
    },
    "godot": {
        "3d": {".glb", ".gltf", ".obj", ".fbx", ".blend"},
        "texture": {".png", ".jpg", ".jpeg", ".webp", ".tga"},
        "interface": {".png", ".jpg", ".jpeg", ".webp", ".svg"},
    },
    "unreal": {
        "3d": {".uasset", ".fbx", ".gltf", ".obj"},
        "texture": {".uasset", ".png", ".tga", ".jpg", ".jpeg"},
        "interface": {".uasset", ".png", ".jpg", ".jpeg"},
    },
}
AUDIO_EXTS = {".wav", ".ogg", ".mp3", ".flac"}


def _engine_compatible(asset: dict, engine: str | None) -> bool:
    ext = str(asset.get("file_ext") or "").lower()
    owner = ENGINE_EXCLUSIVE.get(ext)
    if owner and engine and owner != engine:
        return False
    return True


def _extension_bonus(ext: str, category: str, engine: str | None = None) -> float:
    ext = (ext or "").lower()
    if category in ("audio", "music", "sfx"):
        return 2.0 if ext in AUDIO_EXTS else 0.0
    preferred = (ENGINE_PREFERRED.get(engine or "") or {}).get(category, set())
    return 2.0 if ext in preferred else 0.0


def _score(asset: dict, terms: list[str], category: str,
           engine: str | None = None) -> float:
    haystack = " ".join([
        str(asset.get("file_name") or ""),
        str(asset.get("rel_path") or ""),
        str(asset.get("pack_name") or ""),
        str(asset.get("source") or ""),
    ]).lower()
    matched = sum(1 for term in terms if term in haystack)
    score = float(matched * 2)
    if matched == len(terms) and terms:
        score += 2.0
    if category and category in (asset.get("category") or ""):
        score += 2.0
    score += _extension_bonus(str(asset.get("file_ext") or ""), category, engine)
    return round(score, 3)


def _candidate(asset: dict, terms: list[str], category: str,
               engine: str | None = None) -> dict:
    return {
        "asset_id": str(asset.get("id")) if asset.get("id") is not None else None,
        "name": asset.get("file_name"),
        "rel_path": asset.get("rel_path"),
        "category": asset.get("category"),
        "source": asset.get("source"),
        "pack_name": asset.get("pack_name"),
        "file_ext": asset.get("file_ext"),
        "file_size": asset.get("file_size"),
        "engine_compatible": _engine_compatible(asset, engine),
        "score": _score(asset, terms, category, engine),
        "why": f"matched {sum(1 for term in terms if term in (str(asset.get('file_name') or '') + ' ' + str(asset.get('rel_path') or '')).lower())}/{len(terms)} terms",
    }


def _need(need_id: str, description: str, category: str, limit: int,
          engine: str | None = None) -> dict:
    terms = _tokens(description)[:5]
    # Search with the strongest 3 terms; scoring still considers all terms.
    search = " ".join(terms[:3])
    candidates: list[dict] = []
    rows_by_id: dict = {}
    if search:
        # One misspelled or over-specific adjective should not hide a real DEX
        # match. Search the strongest terms independently, then rank the union.
        for term in terms[:4]:
            try:
                rows = database.list_assets(
                    category=category, search=term, limit=max(6, limit * 4),
                    include_missing=False, sort_by="file_name", sort_dir="asc")
            except Exception:  # noqa: BLE001
                rows = []
            for row in rows:
                if _engine_compatible(row, engine):
                    rows_by_id[row.get("id")] = row
        candidates = [_candidate(row, terms, category, engine)
                      for row in rows_by_id.values()]
        candidates.sort(key=lambda item: (-item["score"], item["name"] or ""))
        candidates = [item for item in candidates if item["score"] > 0]
    recommended = candidates[0] if candidates else None
    alternatives = candidates[1:limit]
    return {
        "id": need_id,
        "description": description,
        "category": category,
        "search_terms": terms,
        "status": "dex_match" if recommended else "gap",
        "recommended": recommended,
        "alternatives": alternatives,
        "candidate_count": len(candidates),
        "selected": None,
        "selected_by": None,
        "selected_at": None,
    }


def _rerank(needs: list[dict], provider_store, use_provider: bool) -> dict:
    eligible = [need for need in needs if need.get("recommended")]
    if not use_provider or provider_store is None or not eligible:
        return {"used": False, "status": "disabled" if not use_provider else "no_candidates",
                "reason": "provider rerank disabled" if not use_provider else "no candidates"}
    system = (
        "You are Cinti DEX's asset director. Pick the best DEX asset for each "
        "need. Prefer semantic fit over lexical score. Return ONLY compact JSON:\n"
        '{"picks":[{"need_id":"NEED-001","asset_id":"...","why":"..."}],'
        '"questions":["..."]}\n'
        "Use asset_id values exactly as supplied. If no candidate is a good fit, "
        "omit that need and add a short question. Do not invent assets."
    )

    def batch(items: list[dict]) -> dict:
        payload = []
        for need in items:
            candidates = [need["recommended"], *(need.get("alternatives") or [])][:3]
            payload.append({
                "need_id": need["id"],
                "description": need["description"],
                "category": need["category"],
                "candidates": [{
                    "asset_id": item["asset_id"],
                    "name": str(item["name"])[:80],
                    "rel_path": str(item["rel_path"])[:140],
                    "source": item["source"],
                    "pack": item["pack_name"],
                } for item in candidates],
            })
        completion = provider_store.complete(
            "planner",
            [{"role": "system", "content": system},
             {"role": "user", "content": json.dumps(payload, ensure_ascii=False)}],
            max_tokens=2000, temperature=0.1, timeout=150.0)
        text = completion.get("text") or ""
        start = text.find("{")
        end = text.rfind("}")
        if start < 0 or end <= start:
            raise ValueError("provider returned non-JSON")
        return {"parsed": json.loads(text[start:end + 1]), "completion": completion}

    by_need = {need["id"]: need for need in eligible}
    applied = 0
    questions: list[str] = []
    provider = model = None
    failed: list[str] = []
    # Small batches keep each provider call inside its timeout and let the plan
    # survive one slow batch instead of losing every pick.
    for offset in range(0, len(eligible), 4):
        chunk = eligible[offset:offset + 4]
        try:
            result = batch(chunk)
        except Exception as exc:  # noqa: BLE001
            failed.append(str(exc)[:200])
            continue
        provider = result["completion"].get("provider") or provider
        model = result["completion"].get("model") or model
        for pick in result["parsed"].get("picks") or []:
            need_id = str(pick.get("need_id") or "")
            asset_id = str(pick.get("asset_id") or "")
            need = by_need.get(need_id)
            if need is None:
                continue
            candidates = [need["recommended"], *(need.get("alternatives") or [])]
            chosen = next((item for item in candidates
                           if str(item.get("asset_id")) == asset_id), None)
            if chosen is None:
                continue
            need["recommended"] = chosen
            need["alternatives"] = [item for item in candidates if item is not chosen]
            need["ai_reason"] = str(pick.get("why") or "")
            applied += 1
        for item in result["parsed"].get("questions") or []:
            item = str(item).strip()
            if item and item not in questions:
                questions.append(item)
    if applied and failed:
        status = "partial"
    elif applied:
        status = "applied"
    elif failed:
        status = "fallback"
    else:
        status = "no_valid_picks"
    return {
        "used": bool(applied), "status": status,
        "provider": provider, "model": model,
        "applied": applied, "questions": questions,
        "reason": ("; ".join(failed))[:500] if failed else None,
    }


def build_plan(blueprint_store, project_id: str, *, reference_board: dict | None = None,
               limit: int = 3, provider_store=None, use_provider: bool = True) -> dict:
    project = blueprint_store.get_project(project_id)
    document = project.get("blueprint") or {}
    game = document.get("game") or {}
    production = document.get("production") or {}
    assets = document.get("assets") or {}
    engine = str((document.get("engine") or {}).get("name") or "").lower() or None
    needs: list[dict] = []
    seen: set[tuple[str, str]] = set()

    def add(description: str, category: str) -> None:
        description = (description or "").strip()
        if not description:
            return
        key = (description.lower(), category)
        if key in seen:
            return
        seen.add(key)
        needs.append(_need(f"NEED-{len(needs) + 1:03d}", description, category,
                          limit, engine))

    # Existing asset gaps are the strongest signal: DEX has already said these
    # are missing, but search again in case a newly scanned pack resolves them.
    for gap in assets.get("gaps") or []:
        if isinstance(gap, dict):
            add(str(gap.get("description") or ""), _category_for(
                str(gap.get("description") or "")))

    # Content matrix rows become search needs when they are not already covered
    # by an approved selected asset.
    for row in game.get("content_matrix") or []:
        if not isinstance(row, dict):
            continue
        add(f"{row.get('content_type') or ''} {row.get('area') or ''}",
            _category_for(f"{row.get('content_type') or ''} {row.get('area') or ''}"))

    # Audio lists and features with no cast asset are explicit gaps.
    for name in (game.get("audio") or {}).get("music") or []:
        add(str(name), "music")
    for name in (game.get("audio") or {}).get("sfx") or []:
        add(str(name), "audio")
    for feature in game.get("features") or []:
        if not isinstance(feature, dict):
            continue
        if not (feature.get("asset_ids") or []):
            add(str(feature.get("name") or ""), "3d")

    for need in needs:
        need["reference_board_id"] = (reference_board or {}).get("id")
        need["reference_prompt"] = (reference_board or {}).get("prompt")
    rerank = _rerank(needs, provider_store, use_provider)
    summary = {
        "needs": len(needs),
        "dex_matches": len([item for item in needs if item["status"] == "dex_match"]),
        "gaps": len([item for item in needs if item["status"] == "gap"]),
    }
    plan = {
        "schema": SCHEMA,
        "id": f"ASSETPLAN-{project_id}-{uuid.uuid4().hex[:8]}",
        "project_id": project_id,
        "revision": int(project.get("revision") or document.get("revision") or 0),
        "engine": engine,
        "reference_board": {
            "id": (reference_board or {}).get("id"),
            "prompt": (reference_board or {}).get("prompt"),
            "status": (reference_board or {}).get("status"),
        },
        "status": "draft",
        "created_at": _utcnow(),
        "summary": summary,
        "rerank": rerank,
        "questions": rerank.get("questions") or [],
        "needs": needs,
    }
    AssetPlanStore(project["directory"]).add(plan)
    return plan


class AssetPlanStore:
    def __init__(self, project_dir: str | Path):
        self.project_dir = Path(project_dir)
        self.root = self.project_dir / PLAN_DIR
        self.path = self.root / "plans.json"

    def _load(self) -> dict:
        if not self.path.exists():
            return {"schema": SCHEMA, "plans": []}
        try:
            data = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"asset plans could not be read: {exc}") from exc
        if not isinstance(data, dict) or not isinstance(data.get("plans"), list):
            raise ValueError("asset plans have an invalid shape")
        return data

    def _save(self, data: dict) -> None:
        self.root.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def add(self, plan: dict) -> dict:
        data = self._load()
        data["plans"].append(plan)
        self._save(data)
        return plan

    def list(self, limit: int = 20) -> list[dict]:
        plans = sorted(self._load()["plans"],
                       key=lambda item: item.get("created_at") or "",
                       reverse=True)
        return plans[:max(1, min(100, int(limit)))]

    def latest(self) -> dict | None:
        plans = self.list(limit=1)
        return plans[0] if plans else None

    def get(self, plan_id: str) -> dict:
        for plan in self._load()["plans"]:
            if plan.get("id") == plan_id:
                return plan
        raise KeyError(plan_id)

    def select(self, plan_id: str, need_id: str, asset_id: str,
               selected_by: str) -> dict:
        selected_by = (selected_by or "").strip()
        if not selected_by:
            raise ValueError("selected_by is required")
        data = self._load()
        for plan in data["plans"]:
            if plan.get("id") != plan_id:
                continue
            for need in plan.get("needs") or []:
                if need.get("id") != need_id:
                    continue
                chosen = None
                if need.get("recommended") and need["recommended"].get("asset_id") == asset_id:
                    chosen = need["recommended"]
                else:
                    chosen = next((item for item in need.get("alternatives") or []
                                   if item.get("asset_id") == asset_id), None)
                if chosen is None:
                    raise KeyError(asset_id)
                need["selected"] = chosen
                need["selected_by"] = selected_by
                need["selected_at"] = _utcnow()
                self._save(data)
                return plan
            raise KeyError(need_id)
        raise KeyError(plan_id)

    def replace(self, plan_id: str, need_id: str, asset_id: str,
                selected_by: str, note: str = "") -> dict:
        """Select a specific DEX asset, even when it was not a search candidate.

        Search is lexical, so a curator occasionally knows a better asset than
        the ranked shortlist. The replacement is validated against the live
        catalogue, the need category, and the project engine before it becomes
        the selection.
        """
        selected_by = (selected_by or "").strip()
        if not selected_by:
            raise ValueError("selected_by is required")
        asset_id = str(asset_id or "").strip()
        if not asset_id.isdigit():
            raise KeyError(asset_id)
        row = database.get_asset(int(asset_id))
        if row is None:
            raise KeyError(asset_id)

        data = self._load()
        for plan in data["plans"]:
            if plan.get("id") != plan_id:
                continue
            engine = plan.get("engine")
            for need in plan.get("needs") or []:
                if need.get("id") != need_id:
                    continue
                if need.get("cast"):
                    raise ValueError("need is already cast; create a new revision before replacing it")
                category = str(need.get("category") or "")
                if not _category_matches(str(row.get("category") or ""), category):
                    raise ValueError(
                        f"asset category {row.get('category')!r} does not match need {category!r}")
                if not _engine_compatible(row, engine):
                    raise ValueError(f"asset is not compatible with {engine}")
                terms = need.get("search_terms") or _tokens(
                    str(need.get("description") or ""))
                chosen = _candidate(row, terms, category, engine)
                alternatives = need.setdefault("alternatives", [])
                if not any(str(item.get("asset_id")) == asset_id
                           for item in [need.get("recommended"), *alternatives] if item):
                    alternatives.append(chosen)
                need["selected"] = chosen
                need["selected_by"] = selected_by
                need["selected_at"] = _utcnow()
                need["selection"] = "manual"
                need["replacement_note"] = (note or "").strip()
                if need.get("status") == "gap":
                    need["status"] = "dex_match"
                need["candidate_count"] = max(
                    int(need.get("candidate_count") or 0), len(alternatives) + 1)
                self._save(data)
                return plan
            raise KeyError(need_id)
        raise KeyError(plan_id)

    def reject(self, plan_id: str, need_id: str, rejected_by: str,
               reason: str = "") -> dict:
        """Remove a selection and turn the need back into a generation gap."""
        rejected_by = (rejected_by or "").strip()
        if not rejected_by:
            raise ValueError("rejected_by is required")
        data = self._load()
        for plan in data["plans"]:
            if plan.get("id") != plan_id:
                continue
            for need in plan.get("needs") or []:
                if need.get("id") != need_id:
                    continue
                if need.get("cast"):
                    raise ValueError("need is already cast; create a new revision before rejecting it")
                if need.get("status") == "generated":
                    raise ValueError("need already has a generated asset")
                need["selected"] = None
                need["selected_by"] = None
                need["selected_at"] = None
                need["selection"] = None
                need["replacement_note"] = ""
                need["status"] = "gap"
                need["rejection"] = {
                    "rejected_by": rejected_by,
                    "reason": (reason or "").strip(),
                    "rejected_at": _utcnow(),
                }
                self._save(data)
                return plan
            raise KeyError(need_id)
        raise KeyError(plan_id)

    def accept(self, plan_id: str, accepted_by: str, *,
               note: str = "", select_recommended: bool = True) -> dict:
        """Accept every current recommendation and the open questions.

        Provisional acceptance means the plan becomes actionable without
        pretending the unanswered questions were answered. Answers stay in
        ``accepted_questions`` with a provisional decision so the UI and the
        release gate can still show what was assumed.
        """
        accepted_by = (accepted_by or "").strip()
        if not accepted_by:
            raise ValueError("accepted_by is required")
        now = _utcnow()
        data = self._load()
        for plan in data["plans"]:
            if plan.get("id") != plan_id:
                continue
            if plan.get("status") == "accepted":
                return plan
            selected = 0
            for need in plan.get("needs") or []:
                if need.get("selected"):
                    continue
                if select_recommended and need.get("recommended"):
                    need["selected"] = need["recommended"]
                    need["selected_by"] = accepted_by
                    need["selected_at"] = now
                    need["selection"] = "provisional"
                    selected += 1
            plan["accepted_questions"] = [
                {"question": str(question), "decision": "accepted_provisionally",
                 "answered_by": accepted_by, "answered_at": now}
                for question in plan.get("questions") or []
            ]
            plan["status"] = "accepted"
            plan["provisional"] = True
            plan["accepted_by"] = accepted_by
            plan["accepted_at"] = now
            plan["accept_note"] = (note or "").strip()
            plan["accepted_selections"] = selected
            self._save(data)
            return plan
        raise KeyError(plan_id)

    def record_cast(self, plan_id: str, casts: list[dict], revision: int,
                    cast_by: str) -> dict:
        data = self._load()
        by_need = {str(item.get("need_id")): item for item in casts or []}
        for plan in data["plans"]:
            if plan.get("id") != plan_id:
                continue
            for need in plan.get("needs") or []:
                item = by_need.get(str(need.get("id")))
                if item is None:
                    continue
                need["cast"] = {
                    "entry_id": item.get("entry_id"),
                    "asset_id": item.get("asset_id"),
                    "revision": revision,
                    "cast_by": cast_by,
                    "cast_at": _utcnow(),
                }
            self._save(data)
            return plan
        raise KeyError(plan_id)

    def record_generated(self, plan_id: str, need_id: str,
                         asset: dict) -> dict:
        if not isinstance(asset, dict) or not asset.get("asset_id"):
            raise ValueError("generated asset record is required")
        data = self._load()
        for plan in data["plans"]:
            if plan.get("id") != plan_id:
                continue
            for need in plan.get("needs") or []:
                if need.get("id") != need_id:
                    continue
                need["generated_asset"] = asset
                need["status"] = "generated"
                need["generated_at"] = _utcnow()
                plan["summary"]["gaps"] = len([
                    item for item in plan["needs"]
                    if item.get("status") == "gap"
                ])
                plan["summary"]["generated"] = len([
                    item for item in plan["needs"]
                    if item.get("status") == "generated"
                ])
                self._save(data)
                return plan
            raise KeyError(need_id)
        raise KeyError(plan_id)
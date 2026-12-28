"""Provider-backed Guided Create orchestrator (G2).

The model is asked for one strict JSON envelope. The server validates the
envelope and tool names before any draft mutation. Invalid output gets one
repair turn, then the caller falls back to the deterministic interviewer.
"""

from __future__ import annotations

import json
import os
import re
from typing import Any

import engine_catalog
import providers

SCHEMA = "cinti-dex.guided-envelope/1"
MAX_HISTORY = 8
MAX_TOOL_CALLS = 8
MAX_QUESTIONS = 4

TOOL_SPECS = {
    "set_identity": {"name", "studio", "logline", "pitch"},
    "set_engine": {"engine", "version"},
    "set_game": {"genres", "perspective", "players", "setting", "tone", "style"},
    "set_features": {"features"},
    "confirm_scope": set(),
    "set_cast": {"asset"},
}

ALLOWED_PLAYERS = {"single", "coop", "multiplayer", "mmo"}


class GuidedOrchestrationError(RuntimeError):
    def __init__(self, message: str, *, detail: dict | None = None):
        super().__init__(message)
        self.detail = detail or {}


def normalize_usage(usage: dict | None) -> dict:
    return providers.normalize_usage(usage)


def estimate_cost(usage: dict, mode: str | None) -> float:
    return providers.cost_usd(usage, mode)


def _starter_labels(draft: dict) -> list[str]:
    # Keep this independent of guided_create to avoid a circular import.
    text = (str(draft.get("setting") or "") + " " +
            str(draft.get("genres") or "")).lower()
    if any(word in text for word in ("space", "sci-fi", "starship", "alien")):
        return ["Space Soldier", "Crew Captain", "War Robot"]
    return ["Soldier", "Mage", "Headsman"]


def _shelf_context(session: dict) -> str:
    """Read-only summary of the engine shelf the server pulled for this draft."""
    pulled = session.get("shelf") or {}
    if not pulled:
        return "Shelf: not pulled yet (the server pulls it after the engine is set).\n"
    systems = [f"{item.get('id')}={item.get('status')}"
               + (f"({item.get('module_name')})" if item.get("module_name") else "")
               for item in pulled.get("systems") or []]
    extras = [f"{item.get('name')} [{item.get('category')}, {item.get('usage')}]"
              for item in (pulled.get("extras") or [])[:8]]
    playbooks = [str(item.get("id")) for item in pulled.get("playbooks") or []]
    choice = (session.get("draft") or {}).get("shelf")
    return (
        f"Shelf for {pulled.get('engine')} (read-only, server-owned):\n"
        f"- systems: {', '.join(systems) or 'none'}\n"
        f"- top modules: {'; '.join(extras) or 'none'}\n"
        f"- playbooks: {', '.join(playbooks) or 'none'}\n"
        f"- user choice: {json.dumps(choice) if choice else 'not chosen yet'}\n"
    )


def system_prompt(session: dict) -> str:
    draft = session.get("draft") or {}
    state = session.get("state") or {}
    cast_labels = [str(item.get("label")) for item in state.get("cast_options") or []
                   if isinstance(item, dict) and item.get("label")] or _starter_labels(draft)
    tools = "\n".join(
        f"- {name}({', '.join(sorted(args))})"
        for name, args in TOOL_SPECS.items()
    )
    return (
        "You are the Cinti DEX Guided Create orchestrator. You conduct a short "
        "interview and fill the same draft the classic Studio wizard uses. "
        "Return exactly one JSON object, with no markdown fence and no prose "
        "outside it.\n\n"
        "Response schema:\n"
        '{"message":"assistant text (plain, concise)","questions":['
        '{"id":"engine","text":"...","options":["..."],"why":"..."}],'
        '"tool_calls":[{"name":"set_identity","args":{"name":"..."}}],'
        '"blockers":["..."]}\n\n'
        f"Allowed tools:\n{tools}\n\n"
        "Rules:\n"
        "- Fill missing draft fields with tools; do not repeat a question the "
        "user already answered. An empty feature name counts as missing.\n"
        "- First turn checklist: if features are missing, call set_features "
        "with 3-5 concrete features from the user's pitch; if the name is "
        "missing, call set_identity; then ask exactly one engine question.\n"
        "- Engine, scope, and cast are decisions. Ask for the engine before "
        "calling set_engine; ask a scope question after set_features and only "
        "call confirm_scope when the user approves the list. Use set_cast with "
        "one of the starter labels.\n"
        "- After set_engine the server shows a shelf card (modules, templates, "
        "playbooks and catalogue assets for that engine). Do not ask a shelf "
        "question yourself; refer to the shelf only by the names listed below "
        "and never invent module, playbook or asset names.\n"
        "- Use only these question ids: name, engine, scope, style, cast, "
        "create. Never invent ids such as engine_confirm or "
        "perspective_players.\n"
        "- When confirming an existing engine, use id engine and option labels "
        "that contain Unity, Godot, Unreal, or Bevy. Do not ask about "
        "perspective or player count unless the user raises them; the draft "
        "defaults are acceptable.\n"
        "- Questions are limited to 4; tool calls to 8. Keep the interview to "
        "one or two questions per turn.\n"
        "- Do not create a project, run a build, spend money, change budgets, "
        "write files, call URLs, or reveal keys. Plan mode only.\n"
        f"- Engines: {', '.join(engine_catalog.ENGINES)}. Players: single, coop, "
        "multiplayer, mmo. Engine option labels must be "
        f"{', '.join(engine_catalog.LABELS[e] for e in engine_catalog.ENGINES)}.\n"
        "- When the draft is ready, say so and ask the user to create it; the "
        "UI creates the project and runs the audit.\n\n"
        f"Current draft:\n{json.dumps(draft, ensure_ascii=False)}\n\n"
        f"Current state:\n{json.dumps(state, ensure_ascii=False)}\n\n"
        f"Starter cast labels: {json.dumps(cast_labels)}\n"
        + _shelf_context(session)
    )


def _extract_json(text: str) -> dict:
    raw = str(text or "").strip()
    if raw.startswith("```"):
        raw = re.sub(r"^```(?:json)?\s*", "", raw, flags=re.IGNORECASE)
        raw = re.sub(r"\s*```$", "", raw)
    start = raw.find("{")
    end = raw.rfind("}")
    if start < 0 or end <= start:
        raise GuidedOrchestrationError("provider output has no JSON object")
    try:
        value = json.loads(raw[start:end + 1])
    except json.JSONDecodeError as exc:
        raise GuidedOrchestrationError(f"provider output is not valid JSON: {exc}") from exc
    if not isinstance(value, dict):
        raise GuidedOrchestrationError("provider output must be a JSON object")
    return value


def validate_envelope(envelope: dict) -> dict:
    if not isinstance(envelope, dict):
        raise GuidedOrchestrationError("envelope must be an object")
    message = envelope.get("message") or ""
    if not isinstance(message, str):
        raise GuidedOrchestrationError("message must be a string")
    if len(message) > 4000:
        raise GuidedOrchestrationError("message is too long")
    questions = envelope.get("questions") or []
    tool_calls = envelope.get("tool_calls") or []
    blockers = envelope.get("blockers") or []
    if not isinstance(questions, list) or len(questions) > MAX_QUESTIONS:
        raise GuidedOrchestrationError(f"questions must be a list of at most {MAX_QUESTIONS}")
    if not isinstance(tool_calls, list) or len(tool_calls) > MAX_TOOL_CALLS:
        raise GuidedOrchestrationError(f"tool_calls must be a list of at most {MAX_TOOL_CALLS}")
    if not isinstance(blockers, list) or len(blockers) > 8:
        raise GuidedOrchestrationError("blockers must be a list of at most 8 strings")

    clean_questions = []
    for item in questions:
        if not isinstance(item, dict):
            raise GuidedOrchestrationError("each question must be an object")
        qid = str(item.get("id") or "").strip()
        text = str(item.get("text") or "").strip()
        if not qid or len(qid) > 40:
            raise GuidedOrchestrationError("question id is required (max 40 chars)")
        if not text or len(text) > 600:
            raise GuidedOrchestrationError("question text is required (max 600 chars)")
        options = item.get("options") or []
        if not isinstance(options, list) or len(options) > 6:
            raise GuidedOrchestrationError("question options must be a list of at most 6")
        clean_options = []
        for option in options:
            label = str(option or "").strip()
            if not label or len(label) > 80:
                raise GuidedOrchestrationError("question option labels are required (max 80 chars)")
            clean_options.append(label)
        clean_questions.append({
            "id": qid,
            "text": text,
            "options": clean_options,
            "why": str(item.get("why") or "")[:400],
        })

    clean_calls = []
    for item in tool_calls:
        if not isinstance(item, dict):
            raise GuidedOrchestrationError("each tool call must be an object")
        name = str(item.get("name") or "").strip()
        if name not in TOOL_SPECS:
            raise GuidedOrchestrationError(f"unknown tool: {name or '(empty)'}")
        args = item.get("args") or {}
        if not isinstance(args, dict):
            raise GuidedOrchestrationError(f"{name}.args must be an object")
        extra = set(args) - TOOL_SPECS[name]
        if extra:
            raise GuidedOrchestrationError(
                f"{name} has unsupported arguments: {', '.join(sorted(extra))}"
            )
        clean_calls.append({"name": name, "args": args})

    return {
        "schema": SCHEMA,
        "message": message,
        "questions": clean_questions,
        "tool_calls": clean_calls,
        "blockers": [str(item)[:400] for item in blockers],
    }


class ProviderOrchestrator:
    """One provider-backed Guided Create turn with validation and repair."""

    def __init__(self, provider_store: providers.ProviderStore | None = None,
                 *, max_tokens: int = 1600, timeout: float = 90.0):
        self.provider_store = provider_store or providers.ProviderStore()
        self.max_tokens = max(400, min(4000, int(max_tokens)))
        self.timeout = max(10.0, float(timeout))

    def _messages(self, session: dict) -> list[dict]:
        history = []
        for message in (session.get("messages") or [])[-MAX_HISTORY:]:
            role = message.get("role")
            if role not in ("user", "assistant"):
                continue
            text = str(message.get("text") or "").strip()
            if text:
                history.append({"role": role, "content": text[:4000]})
        return [{"role": "system", "content": system_prompt(session)}] + history

    def _complete(self, session: dict, messages: list[dict],
                  temperature: float = 0.2) -> tuple[dict, dict, float, str]:
        completion = self.provider_store.complete(
            "planner", messages,
            max_tokens=self.max_tokens,
            temperature=temperature,
            timeout=self.timeout,
            provider=session.get("provider"),
            model=session.get("model"),
        )
        usage = normalize_usage(completion.get("usage"))
        mode = str(completion.get("mode") or "")
        cost = completion.get("cost_usd")
        if cost is None:
            cost = estimate_cost(usage, mode)
        return completion, usage, cost, mode

    def turn(self, session: dict) -> dict:
        messages = self._messages(session)
        try:
            completion, usage, cost, mode = self._complete(session, messages)
            try:
                envelope = validate_envelope(_extract_json(completion.get("text") or ""))
                return {
                    "envelope": envelope,
                    "provider": completion.get("provider") or session.get("provider"),
                    "model": completion.get("model") or session.get("model"),
                    "mode": mode,
                    "usage": usage,
                    "cost_usd": cost,
                    "repair_attempted": False,
                    "raw": completion.get("text") or "",
                }
            except GuidedOrchestrationError as first_error:
                repair = messages + [
                    {"role": "assistant", "content": str(completion.get("text") or "")[:6000]},
                    {"role": "user", "content": (
                        "Your previous reply was not a valid Guided Create JSON envelope: "
                        f"{first_error}. Return only the corrected JSON object with the "
                        "required message/questions/tool_calls/blockers fields."
                    )},
                ]
                repaired, repair_usage, repair_cost, repair_mode = self._complete(
                    session, repair, temperature=0.0)
                for key in ("prompt_tokens", "completion_tokens", "total_tokens"):
                    usage[key] += repair_usage.get(key, 0)
                cost = round(cost + repair_cost, 8)
                mode = repair_mode or mode
                try:
                    envelope = validate_envelope(_extract_json(repaired.get("text") or ""))
                except GuidedOrchestrationError as second_error:
                    raise GuidedOrchestrationError(
                        f"provider returned an invalid envelope twice: {second_error}",
                        detail={"first_error": str(first_error),
                                "second_error": str(second_error)},
                    ) from second_error
                return {
                    "envelope": envelope,
                    "provider": repaired.get("provider") or session.get("provider"),
                    "model": repaired.get("model") or session.get("model"),
                    "mode": mode,
                    "usage": usage,
                    "cost_usd": cost,
                    "repair_attempted": True,
                    "raw": repaired.get("text") or "",
                }
        except providers.ProviderError:
            raise
        except GuidedOrchestrationError:
            raise
        except Exception as exc:  # noqa: BLE001
            raise GuidedOrchestrationError(f"provider turn failed: {exc}") from exc
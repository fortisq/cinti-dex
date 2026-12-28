"""Model catalogue: turn each provider's live model list into picker entries.

The provider APIs are the source of truth for which models exist and, where
they report it, for what each model can do. Two things are not reported by
Anthropic's Models API and are kept here with their source: list prices and
fast-mode availability. An unknown model still appears; it just shows no price.

Pure functions only. Network access and keys stay in ``providers``.
"""

from __future__ import annotations

import re
from typing import Any

EFFORTS = ("low", "medium", "high", "xhigh", "max")
SPEEDS = ("standard", "fast")

# USD per 1M tokens (input, output).
# Source, read 2026-12-22: https://platform.claude.com/docs/en/about-claude/pricing
ANTHROPIC_PRICES: dict[str, tuple[float, float]] = {
    "claude-fable-5-2": (8.0, 40.0),
    "claude-fable-5-1": (10.0, 50.0),
    "claude-fable-5": (10.0, 50.0),
    "claude-opus-5-6": (4.0, 20.0),
    "claude-opus-5-5": (4.0, 20.0),
    "claude-opus-5": (5.0, 25.0),
    "claude-opus-4-8": (5.0, 25.0),
    "claude-opus-4-7": (5.0, 25.0),
    "claude-opus-4-6": (5.0, 25.0),
    "claude-opus-4-5": (5.0, 25.0),
    "claude-sonnet-5-6": (2.0, 10.0),
    "claude-sonnet-5-5": (2.0, 10.0),
    "claude-sonnet-5": (2.0, 10.0),
    "claude-sonnet-4-6": (3.0, 15.0),
    "claude-haiku-5-5": (0.10, 0.50),
    "claude-haiku-4-5": (1.0, 5.0),
}
# Haiku 5.5 charges more once the prompt passes 100K tokens.
HAIKU_55_LONG_PROMPT = (100_000, (0.50, 2.50))

# Fast mode on Anthropic's own API without special access.
# Source, read 2026-12-22: https://platform.claude.com/docs/en/build-with-claude/fast-mode
# Opus 5.6 has fast mode on Google Cloud only; Opus 5 needs an account manager.
ANTHROPIC_FAST_PRICES: dict[str, tuple[float, float]] = {
    "claude-fable-5-2": (16.0, 80.0),
    "claude-opus-5-5": (8.0, 40.0),
}

# Billing modes a provider can really have. The first entry is the default.
PROVIDER_MODES: dict[str, tuple[str, ...]] = {
    "anthropic": ("paid",),
    "openai": ("paid",),
    "atlascloud": ("paid",),
    "nvidia": ("free_preview", "paid"),
    "openrouter": ("paid",),  # but see FREE_OPENROUTER
    "typesafe": ("paid",),
    "local": ("local",),
    "claude-cli": ("subscription",),
}

FREE_OPENROUTER = ":free"  # how the ids of the models end that OpenRouter gives away

ROLE_KINDS = {
    "planner": "text", "designer": "text", "coder": "text",
    "vision_critic": "vision", "image_generator": "image",
    "model_3d": "3d", "audio": "music", "sfx_generator": "sfx",
}

_DATE_SUFFIX = re.compile(r"-\d{8}$")
_NOT_CHAT = re.compile(
    r"embed|rerank|nvclip|guard|safety|detector|translate|gliner|calibration|"
    r"decider|decision|whisper|tts|transcribe|moderation|dall-e|gpt-image|"
    r"sora|realtime|audio|reward|parakeet|ocr", re.I)

_EFFORT_LABELS = {
    "low": "Low - quickest, cheapest", "medium": "Medium", "high": "High",
    "xhigh": "Extra high", "max": "Max - slowest, most expensive",
}

# Options the calling job sets for itself (shape, length, file type), plus
# resolution (and any "*_quality" tier), because the budget reservation is made before the call and a
# higher tier would cost more than was reserved.
_JOB_OPTIONS = {
    "model", "prompt", "text", "aspect_ratio", "size", "resolution", "duration",
    "duration_seconds", "output_format", "seed", "image", "images", "image_url",
    "mode", "geometry_resolution", "texture_resolution", "should_remesh",
    "topology", "target_polycount", "face_count", "num_images", "n",
}
OPTION_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,47}$")


def billing_mode(provider: str | None, mode: str | None, model: str | None = "") -> str:
    """The mode this provider can really bill as.

    A route saved as "free preview" on a paid-only provider would otherwise
    record real spend as zero and slip past the budget caps.
    """
    allowed = PROVIDER_MODES.get(str(provider or ""))
    if provider == "openrouter" and str(model or "").endswith(FREE_OPENROUTER):
        allowed = ("free_preview",)
    mode = str(mode or "") or (allowed[0] if allowed else "paid")
    return mode if not allowed or mode in allowed else allowed[0]


def _base_id(model: str) -> str:
    return _DATE_SUFFIX.sub("", str(model or ""))


def supports_fast(provider: str, model: str) -> bool:
    return provider == "anthropic" and _base_id(model) in ANTHROPIC_FAST_PRICES


def text_cost(provider: str, model: str, usage: dict, speed: str = "standard") -> float | None:
    """USD for one completion, or None when the price is not known."""
    if provider != "anthropic":
        return None
    base = _base_id(model)
    prices = (ANTHROPIC_FAST_PRICES if speed == "fast" else ANTHROPIC_PRICES).get(base)
    if prices is None:
        return None
    prompt = int(usage.get("input_tokens") or usage.get("prompt_tokens") or 0)
    output = int(usage.get("output_tokens") or usage.get("completion_tokens") or 0)
    if base == "claude-haiku-5-5" and prompt > HAIKU_55_LONG_PROMPT[0]:
        prices = HAIKU_55_LONG_PROMPT[1]
    return round((prompt * prices[0] + output * prices[1]) / 1_000_000, 8)


def validate_options(options: Any) -> dict:
    """Clean per-route options; raise ValueError on anything unusable."""
    if options in (None, ""):
        return {}
    if not isinstance(options, dict):
        raise ValueError("options must be an object")
    if len(options) > 24:
        raise ValueError("too many options")
    out: dict[str, Any] = {}
    for key, value in options.items():
        if not OPTION_KEY_RE.match(str(key)):
            raise ValueError(f"invalid option name '{str(key)[:48]}'")
        if value is None or value == "":
            continue  # "model default"
        if key in _JOB_OPTIONS:
            raise ValueError(f"option '{key}' is set by each job, not by the route")
        if not isinstance(value, (str, int, float, bool)) or len(str(value)) > 200:
            raise ValueError(f"option '{key}' must be a simple value")
        out[key] = value
    if "effort" in out and out["effort"] not in EFFORTS:
        raise ValueError(f"effort must be one of {', '.join(EFFORTS)}")
    if "speed" in out and out["speed"] not in SPEEDS:
        raise ValueError(f"speed must be one of {', '.join(SPEEDS)}")
    return out


# ---------------------------------------------------------------------------
# Provider payload -> picker entries
# ---------------------------------------------------------------------------

def _money(value: Any) -> str:
    try:
        return f"${float(value):.3f}".rstrip("0").rstrip(".")
    except (TypeError, ValueError):
        return ""


def _effort_setting(levels) -> dict:
    return {
        "key": "effort", "label": "Strength", "type": "select",
        "options": [{"value": n, "label": _EFFORT_LABELS[n]} for n in levels],
        "help": "How hard the model thinks. Higher is slower and costs more.",
    }


def _anthropic_entry(item: dict) -> dict:
    model = str(item.get("id") or "")
    base = _base_id(model)
    caps = item.get("capabilities") or {}

    def supported(node: Any) -> bool:
        return isinstance(node, dict) and node.get("supported") is True

    settings = []
    effort = caps.get("effort") or {}
    levels = [name for name in EFFORTS if supported(effort.get(name))]
    if levels:
        settings.append(_effort_setting(levels))
    fast = ANTHROPIC_FAST_PRICES.get(base)
    if fast:
        settings.append({
            "key": "speed", "label": "Speed", "type": "select",
            "options": [{"value": "fast", "label":
                         f"Fast - {_money(fast[0])} in / {_money(fast[1])} out per 1M"}],
            "default_label": "Standard",
            "help": "Same model, faster output, higher price.",
        })
    price = ANTHROPIC_PRICES.get(base)
    notes = []
    if item.get("lifecycle") == "deprecated":
        retires = str(item.get("retires_at") or "")[:10]
        notes.append("retiring" + (f" {retires}" if retires else ""))
    return {
        "id": model,
        "label": str(item.get("display_name") or model),
        "kinds": ["text"] + (["vision"] if supported(caps.get("image_input")) else []),
        "price": (f"{_money(price[0])} in / {_money(price[1])} out per 1M tokens"
                  if price else ""),
        "note": ", ".join(notes),
        "settings": settings,
    }


def _atlas_entry(item: dict) -> dict:
    model = str(item.get("model") or item.get("id") or "")
    kind = str(item.get("type") or "").lower()
    tags = {str(t).upper() for t in (item.get("categories") or []) + (item.get("tags") or [])}
    lower = model.lower()
    kinds: list[str] = []
    if "3d" in lower:
        kinds = ["3d"] if "text-to-3d" in lower else ["image-to-3d"]
    elif kind == "text":
        kinds = ["text"]
        if "image" in (item.get("input_modalities") or []):
            kinds.append("vision")
    elif kind == "image":
        kinds = ["image"] if "TEXT-TO-IMAGE" in tags or "text-to-image" in lower else ["image-edit"]
    elif kind == "audio":
        if "SOUND-EFFECTS" in tags or "sound-effect" in lower:
            kinds.append("sfx")
        if "MUSIC" in tags or "music" in lower:
            kinds.append("music")
        if re.search(r"video-to|lyrics|remix", lower):
            kinds = ["audio-other"]  # needs a video or a song, not just a prompt
        kinds = kinds or ["speech"]
    elif kind:
        kinds = [kind]
    actual = (item.get("price") or {}).get("actual") or {}
    price = ""
    if actual.get("input_price") is not None:
        price = (f"{_money(actual.get('input_price'))} in / "
                 f"{_money(actual.get('output_price'))} out per 1M tokens")
    elif actual.get("base_price") is not None:
        price = _money(actual["base_price"]) + (f" per {actual['unit']}" if actual.get("unit") else "")
        price = f"from {price}"
    return {
        "id": model, "label": str(item.get("displayName") or model), "kinds": kinds,
        "price": price, "note": "", "settings": [],
        "schema_url": str(item.get("schema") or "") if "text" not in kinds else "",
    }


def _generic_entry(item: Any) -> dict:
    if not isinstance(item, dict):
        item = {"id": str(item)}
    model = str(item.get("id") or item.get("name") or item.get("model") or "")
    kinds = ["other"] if _NOT_CHAT.search(model) else ["text", "vision"]
    return {"id": model, "label": str(item.get("display_name") or model),
            "kinds": kinds, "price": "", "note": "", "settings": []}


def _openrouter_entry(item: dict) -> dict:
    entry = _generic_entry(item)
    entry["label"] = str(item.get("name") or entry["id"])
    pricing = item.get("pricing") or {}
    try:
        cost_in, cost_out = (float(pricing[k]) * 1e6 for k in ("prompt", "completion"))
        if cost_in >= 0 and cost_out >= 0:
            entry["price"] = ("free" if cost_in == cost_out == 0 else
                              f"{_money(cost_in)} in / {_money(cost_out)} out per 1M tokens")
    except (KeyError, TypeError, ValueError):
        pass
    return entry


def build(provider: str, items: list) -> list[dict]:
    """Picker entries for one provider, in the provider's own order."""
    parse = {"anthropic": _anthropic_entry, "atlascloud": _atlas_entry,
             "openrouter": _openrouter_entry}.get(provider, _generic_entry)
    entries = []
    for item in items if isinstance(items, list) else []:
        entry = parse(item) if isinstance(item, dict) else _generic_entry(item)
        if provider == "typesafe":
            entry["kinds"] = ["decision"]  # Jev answers choices; it is not a chat model
        if entry["id"]:
            entries.append(entry)
    if provider == "nvidia" and not any(e["id"] == "microsoft/trellis" for e in entries):
        # NVIDIA serves TRELLIS on a separate endpoint that its list omits.
        entries.append({"id": "microsoft/trellis", "label": "microsoft/trellis",
                        "kinds": ["3d"], "price": "", "settings": [],
                        "note": "not in NVIDIA's list; separate preview endpoint"})
    return entries


def cli_entries(anthropic: list[dict]) -> list[dict]:
    """Claude models for the CLI, which cannot list them itself.

    Fast mode is left out: on a plan it is billed separately from the plan.
    """
    source = [e for e in anthropic if not e.get("note")] or [
        {"id": model, "label": "Claude " + re.sub(
            r"^(\w+)-(\d+)(?:-(\d+))?$",
            lambda m: f"{m[1].title()} {m[2]}" + (f".{m[3]}" if m[3] else ""),
            model.removeprefix("claude-")),
         "kinds": ["text"], "settings": [_effort_setting(EFFORTS)]}
        for model in ANTHROPIC_PRICES]
    return [{**entry, "kinds": ["text"], "price": "uses your Claude plan", "note": "",
             "settings": [x for x in entry["settings"] if x["key"] == "effort"]}
            for entry in source]


def settings_from_schema(document: Any) -> list[dict]:
    """Settings a media model publishes in its AtlasCloud input schema."""
    if not isinstance(document, dict):
        return []
    schema = (((document.get("components") or {}).get("schemas") or {}).get("Input") or {})
    properties = schema.get("properties") or {}
    order = [k for k in schema.get("x-order-properties") or [] if k in properties]
    out = []
    for key in order + [k for k in properties if k not in order]:
        spec = properties[key]
        if (key in _JOB_OPTIONS or key.endswith(("_seed", "_quality")) or not OPTION_KEY_RE.match(key)
                or not isinstance(spec, dict) or spec.get("x-hidden")):
            continue
        kind = spec.get("type")
        setting = {"key": key, "label": key.replace("_", " ").capitalize(),
                   "help": str(spec.get("description") or "")[:300],
                   "default": spec.get("default")}
        if isinstance(spec.get("enum"), list) and spec["enum"]:
            setting.update(type="select", value_type=kind, options=[
                {"value": v, "label": str(v)} for v in spec["enum"]])
        elif kind == "boolean":
            setting["type"] = "boolean"
        elif kind in ("integer", "number"):
            setting.update(type="number", integer=kind == "integer",
                           min=spec.get("minimum"), max=spec.get("maximum"))
        else:
            continue
        out.append(setting)
    return out

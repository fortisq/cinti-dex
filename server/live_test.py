"""Live playtests: launch a packaged build, optionally record with OBS, drive it.

Policies:
- ``scripted``: presses a fixed key rotation (no AI, no key) and captures stills.
- ``jev``: polls a local game bridge for structured state, asks TypeSafe Jev for a
  typed choice from the state's legal actions, and posts the chosen action back.
  With ``goals`` Jev plays as a tester: it knows what to try and what changed.
- ``rounds``: plays whole rounds on every map to win them, without an AI, and says
  which promises of the ``template`` were seen (round_player.py); ``jev_seconds``
  lets Jev try the rest at the end.
  Jev needs ``TYPESAFE_API_KEY`` (server-side) and a game that exposes the bridge
  contract documented in docs/LIVE_PLAYTEST.md.
"""

from __future__ import annotations

import http.client
import json
import os
import socket
import subprocess
import threading
import time
import urllib.error
import urllib.parse
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Callable

import game_log
import jev
import live_windows
import obs_control

SCHEMA = "cinti-dex.live-test/1"
ENGINE_STATUS = {
    "unity": "unity-adapter.json",
    "godot": "godot-adapter.json",
    "unreal": "unreal-adapter.json",
    "bevy": "bevy-adapter.json",
}
DEFAULT_ACTIONS = {
    "forward": "move forward toward the objective",
    "back": "back away from danger",
    "left": "strafe or turn left",
    "right": "strafe or turn right",
    "attack": "attack or interact with what is in front",
    "wait": "wait and observe for a moment",
}
SCRIPT_KEYS = ("w", "space", "d", "w", "a", "s", "w", "space")
MAX_SECONDS = 300
MAX_ROUND_SECONDS = 720  # whole rounds on every map
MAX_ACTIONS = 64  # offered to Jev at once
MAX_STATE_CHARS = 6000  # of a game's own state, per decision
MAX_ANSWER_BYTES = 8_000_000  # no game has more to say about itself at once
READY_SECONDS = 45.0
STUCK_AFTER = 2  # tries without any effect, before an action is taken off the list for now
WATCH = "watch"  # Jev's own choice to let the game run; never sent to the game
WATCH_AFTER = 5  # as STUCK_AFTER, for watching
JEV_RETRIES = 3  # failed decisions in a row before a run gives up
CLOCK_KEYS = ("time", "elapsed", "tick", "frame", "seconds", "clock", "uptime", "fps")
TESTER_RULES = (
    "You are play-testing a game, as a curious and thorough player. Each turn you get the "
    "game's own state, the actions a player can take right now, and what your last actions "
    "changed. Pick the one action that brings you closest to the first goal that is not "
    "reached yet. If an action changed nothing, do not repeat it: try another one. Try every "
    "kind of action at least once. Watching is only right while something is under way."
)


class LiveTestError(RuntimeError):
    pass


from dex_util import utcnow as _utcnow

def _stamp() -> str:
    return datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S") + "-" + uuid.uuid4().hex[:6]


def engine_of(project: dict) -> str:
    return str(((project.get("blueprint") or {}).get("engine") or {}).get("name")
               or project.get("engine") or "unity").lower()


def _status_path(project_dir: Path, engine: str) -> Path:
    return project_dir / ENGINE_STATUS.get(engine, "unity-adapter.json")


def resolve_executable(project_dir: Path, engine: str) -> tuple[Path, dict]:
    path = _status_path(project_dir, engine)
    if not path.exists():
        raise LiveTestError(f"no {engine} adapter status at {path.name}; build the project first")
    status = json.loads(path.read_text(encoding="utf-8"))
    candidates = []
    build = (status.get("builds") or {}).get("windows") or {}
    if build.get("executable_path"):
        candidates.append(Path(build["executable_path"]))
    last = status.get("last_build") or {}
    if last.get("executable_path"):
        candidates.append(Path(last["executable_path"]))
    for candidate in candidates:
        if candidate.is_file():
            return candidate, status
    raise LiveTestError(f"no Windows executable recorded in {path.name}; build Windows first")


def _launch(exe: Path, engine: str, env: dict, printed: Path | None = None) -> subprocess.Popen:
    """Start the game; `printed` keeps what it writes, such as the reason of a crash."""
    args = [str(exe)]
    if engine == "unreal":
        args += ["-windowed", "-ResX=1280", "-ResY=720"]
    elif engine == "unity":
        # Windowed mode avoids the fullscreen/display path hanging before
        # GameBootstrap.Start on some workstation GPUs.
        args += ["-screen-width", "1280", "-screen-height", "720",
                 "-screen-fullscreen", "0"]
    if printed is None:
        return subprocess.Popen(args, cwd=str(exe.parent), env=env,
                                stdin=subprocess.DEVNULL,
                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    printed.parent.mkdir(parents=True, exist_ok=True)
    with printed.open("wb") as output:
        return subprocess.Popen(args, cwd=str(exe.parent), env=env, stdin=subprocess.DEVNULL,
                                stdout=output, stderr=subprocess.STDOUT)


def _bridge_allowed(url: str) -> bool:
    parsed = urllib.parse.urlparse(url)
    return parsed.scheme == "http" and parsed.hostname in ("127.0.0.1", "localhost")


def _bridge_port(url: str) -> int:
    try:
        port = urllib.parse.urlparse(url).port
    except ValueError as error:
        raise LiveTestError(f"invalid bridge URL: {error}") from None
    if not port:
        raise LiveTestError("the game bridge URL needs an explicit port (http://127.0.0.1:PORT)")
    return port


def _ask(url: str, timeout: float, data: bytes | None = None) -> bytes:
    """One question to the running game. ``timeout`` alone only limits every single wait: a dying game that sends a byte
    now and then would hold the test for ever. So the whole answer has a limit too, in time and in size."""
    asked = urllib.parse.urlparse(url)
    link = http.client.HTTPConnection(asked.hostname, asked.port, timeout=timeout)
    late = threading.Event()

    def cut() -> None:
        late.set()
        try:
            link.sock.shutdown(socket.SHUT_RDWR)
        except (OSError, AttributeError):
            pass

    clock = threading.Timer(1.5 * timeout, cut)
    clock.daemon = True
    clock.start()
    try:
        link.request("GET" if data is None else "POST", (asked.path or "/") + (f"?{asked.query}" if asked.query else ""),
                     body=data, headers={} if data is None else {"Content-Type": "application/json"})
        answer = link.getresponse()
        raw = answer.read(MAX_ANSWER_BYTES + 1)
        if answer.status >= 400:
            raise urllib.error.HTTPError(url, answer.status, answer.reason, answer.headers, None)
    except http.client.HTTPException as error:
        raise OSError(f"the game broke off its answer ({type(error).__name__})") from None
    finally:
        clock.cancel()
        link.close()
    if late.is_set():
        raise TimeoutError("the game took too long for one answer")
    if len(raw) > MAX_ANSWER_BYTES:
        raise ValueError("the answer of the game is too long")
    return raw


def _bridge_get(url: str, timeout: float = 4.0) -> dict:
    return json.loads(_ask(url, timeout).decode("utf-8"))


def _bridge_post(url: str, payload: dict, timeout: float = 4.0) -> dict:
    raw = _ask(url, timeout, json.dumps(payload).encode("utf-8"))
    return json.loads(raw.decode("utf-8")) if raw else {}


def free_port() -> int:
    """A local port nobody uses, for the bridge of one run."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        probe.bind(("127.0.0.1", 0))
        return int(probe.getsockname()[1])


def legal_actions(state) -> dict[str, str]:
    """What the game says a player can do now, as {id: description}.

    Games written by the coder describe their own actions. The usual shape is a
    map, but a list of ids or of {id, label} objects is understood too.
    """
    found = state.get("actions") if isinstance(state, dict) else None
    out: dict[str, str] = {}
    if isinstance(found, dict):
        pairs = [(key, value) for key, value in found.items()]
    elif isinstance(found, list):
        pairs = []
        for item in found:
            if isinstance(item, dict):
                name = item.get("id") or item.get("name") or item.get("action")
                pairs.append((name, item.get("label") or item.get("about")
                              or item.get("description") or name))
            elif isinstance(item, (list, tuple)) and len(item) == 2:
                pairs.append((item[0], item[1]))
            else:
                pairs.append((item, item))
    else:
        pairs = []
    for key, value in pairs:
        name = str(key or "").strip()
        # The bridges read the action name up to the next quote.
        if name and not any(mark in name for mark in '"\\\n') and len(out) < MAX_ACTIONS:
            out[name] = str(value or name)[:240]
    return out


def _flat(value, prefix: str = "", depth: int = 0) -> dict[str, object]:
    """A state as {"player.health": 80}, small enough to compare and to read."""
    out: dict[str, object] = {}
    if isinstance(value, dict) and depth < 3:
        for key, item in value.items():
            if depth == 0 and key in ("actions", "ready"):
                continue
            out.update(_flat(item, f"{prefix}.{key}" if prefix else str(key), depth + 1))
    elif isinstance(value, list):
        out[prefix + ".count"] = len(value)
        for index, item in enumerate(value[:12]):
            if isinstance(item, dict) and depth < 2:
                out.update(_flat(item, f"{prefix}[{index}]", depth + 1))
            elif isinstance(item, (str, int, float, bool)):
                out[f"{prefix}[{index}]"] = item
    elif value is not None:
        out[prefix or "state"] = value
    return out


def state_changes(before, after, limit: int = 8) -> list[str]:
    """What is different between two states, in short "key: old -> new" lines.

    Clocks always run and positions always jitter a little; neither says that
    an action did something.
    """
    old, new = _flat(before), _flat(after)
    lines = []
    for key in list(dict.fromkeys([*old, *new])):
        leaf = key.rsplit(".", 1)[-1].lower()
        if any(leaf == word or leaf.endswith("_" + word) or leaf.startswith(word + "_")
               for word in CLOCK_KEYS):
            continue
        a, b = old.get(key), new.get(key)
        if a == b:
            continue
        if (isinstance(a, (int, float)) and isinstance(b, (int, float))
                and not isinstance(a, bool) and abs(a - b) < 0.05):
            continue
        lines.append(f"{key}: {str(a)[:60]} -> {str(b)[:60]}")
    return lines[:limit]


def _compact_state(state, limit: int = MAX_STATE_CHARS):
    """The state without the action list, cut down when a game reports too much."""
    if not isinstance(state, dict):
        return str(state)[:limit]
    slim = {key: value for key, value in state.items() if key != "actions"}
    if len(json.dumps(slim, default=str)) <= limit:
        return slim
    out: dict[str, object] = {}
    used = 0
    for key, value in _flat(slim).items():
        used += len(key) + len(str(value)) + 8
        if used > limit:
            break
        out[key] = value
    return out


def _empty_places(state) -> list[str]:
    """The parts of the screen that DEX draws and the game has never filled (bevy_templates/hud.rs.tmpl).

    Apart from the state, because that is cut when a game reports a lot."""
    hud = state.get("hud") if isinstance(state, dict) else None
    empty = hud.get("empty") if isinstance(hud, dict) else None
    return [str(name)[:60] for name in empty[:40]] if isinstance(empty, list) else []


def _wait_until_ready(bridge: str, seconds: float, *, cancel=None, alive=None) -> bool:
    """Loading models takes a while; decisions before that are wasted."""
    deadline = time.monotonic() + seconds
    while time.monotonic() < deadline:
        if (cancel and cancel()) or (alive and not alive()):
            return False
        try:
            state = _bridge_get(bridge.rstrip("/") + "/state")
            if isinstance(state, dict) and state.get("ready") is not False:
                return True
        except (urllib.error.URLError, OSError, ValueError):
            pass
        time.sleep(0.5)
    return False


def _capture_still(hwnd: int, path: Path) -> dict | None:
    return live_windows.capture_window_png(hwnd, path)


def _still_metrics(paths: list[Path]) -> dict:
    metrics = {"count": len(paths), "moving": None, "brightest_mean": None, "darkest_mean": None}
    if not paths:
        return metrics
    try:
        from PIL import Image, ImageChops, ImageStat
    except Exception:  # noqa: BLE001
        return metrics
    means = []
    fractions = []
    previous = None
    for path in paths:
        try:
            image = Image.open(path).convert("L").resize((160, 90))
        except Exception:  # noqa: BLE001
            continue
        means.append(ImageStat.Stat(image).mean[0])
        if previous is not None:
            diff = ImageChops.difference(previous, image).histogram()
            total = sum(diff) or 1
            fractions.append(sum(diff[8:]) / total)
        previous = image
    if means:
        metrics["brightest_mean"] = round(max(means), 2)
        metrics["darkest_mean"] = round(min(means), 2)
    if fractions:
        metrics["moving"] = max(fractions) > 0.002
    return metrics


def _run_scripted(hwnd: int, seconds: float, actions: list[dict], *,
                  focus_every: float = 5.0, still_hook=None) -> None:
    started = time.monotonic()
    index = 0
    last_focus = 0.0
    while time.monotonic() - started < seconds:
        elapsed = time.monotonic() - started
        if elapsed - last_focus >= focus_every:
            live_windows.focus_window(hwnd)
            last_focus = elapsed
        key = SCRIPT_KEYS[index % len(SCRIPT_KEYS)]
        ok = live_windows.press_key(key, hold=0.12)
        actions.append({"at": round(elapsed, 2), "action": key, "sent": ok})
        if still_hook is not None:
            still_hook(elapsed, key)
        index += 1
        time.sleep(max(0.2, 1.0 - (time.monotonic() - started - elapsed)))


def _until_handled(bridge: str, number: int, seconds: float = 4.0) -> None:
    """Until the game has carried out this action. It counts that in pictures (bridge.rs.tmpl, GET /handled), so a slow game
    is not asked too early, when all that has changed since the last look is the work of the action before."""
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        try:
            told = _bridge_get(bridge.rstrip("/") + "/handled")
        except (urllib.error.URLError, OSError, ValueError):
            return
        done = told.get("handled") if isinstance(told, dict) else None
        if not isinstance(done, int) or done >= number:
            return
        time.sleep(0.05)


def _run_jev(bridge: str, seconds: float, actions: list[dict], *,
             still_hook=None, goals: list[str] | None = None,
             instructions: str | None = None, cancel: Callable[[], bool] | None = None,
             alive: Callable[[], bool] | None = None,
             watch: Callable[..., None] | None = None, second: Any = None) -> dict:
    """Let Jev play. With goals it plays like a tester: see TESTER_RULES.

    ``watch`` hears every state, and every action Jev has chosen. ``second`` (quiet_play.Second) is there in a game of
    turns, days or chapters: it tells him what his actions did, and takes off his list what only opens and shuts.
    """
    coached = bool(goals or instructions)
    prompt = None
    if coached:
        prompt = instructions or TESTER_RULES
        if second:
            prompt += " " + second.RULES
        if goals:
            prompt += "\n\nGoals, in this order:\n" + "\n".join(
                f"{number}. {str(goal)[:300]}" for number, goal in enumerate(goals[:12], 1))
        _wait_until_ready(bridge, READY_SECONDS, cancel=cancel, alive=alive)
    started = time.monotonic()
    transcript: list[dict] = []
    counts: dict[str, int] = {}
    effective: set[str] = set()
    offered: dict[str, str] = {}
    spent = 0.0
    failures = 0
    idle: dict[str, int] = {}  # tries without effect since something last happened
    ended = None
    state = previous = None
    while time.monotonic() - started < seconds:
        if cancel and cancel():
            ended = "cancelled"
            break
        if alive and not alive():
            ended = "the game closed by itself"
            break
        elapsed = time.monotonic() - started
        try:
            state = _bridge_get(bridge.rstrip("/") + "/state")
        except (urllib.error.URLError, OSError, ValueError) as error:
            actions.append({"at": round(elapsed, 2), "error": f"state unavailable: {error}"})
            time.sleep(1.0)
            continue
        if watch:
            watch(state)
        choices = legal_actions(state)
        if coached and not choices and isinstance(state, dict) and "actions" in state:
            # The game itself says there is nothing to do right now; made-up actions
            # would only hide that.
            time.sleep(1.0)
            continue
        choices = choices or dict(DEFAULT_ACTIONS)
        offered.update(choices)
        if coached and second:
            if second.rests():      # the game plays by itself, or the others have their turn: nobody has to be asked
                time.sleep(0.5)
                continue
            choices = second.choices(choices)
        question = state
        if coached:
            choices.setdefault(WATCH, "do nothing for a moment and let the last action play out")
            last = transcript[-1] if transcript else None
            if last is not None:
                last["changed"] = state_changes(previous, state)
                if last["changed"]:
                    effective.add(last["choice"])
                    idle.clear()
                else:
                    idle[last["choice"]] = idle.get(last["choice"], 0) + 1
                fresh = {name: about for name, about in choices.items() if idle.get(name, 0)
                         < (WATCH_AFTER if name == WATCH else STUCK_AFTER)}
                if fresh:
                    choices = fresh
                else:  # nothing at all helps; start over
                    idle.clear()
            question = {
                "game": _compact_state(state),
                "seconds_left": round(seconds - elapsed),
                "your_last_actions": [
                    {"action": item["choice"], "changed": item.get("changed") or "nothing"}
                    for item in transcript[-6:]],
                "never_tried": [name for name in choices
                                if name not in counts and name in offered][:20],
            }
            if second:
                question = second.told(question, choices)
        try:
            decision = (jev.decide(question, choices, instructions=prompt) if coached
                        else jev.decide(question, choices))
            failures = 0
        except jev.JevError as error:
            failures += 1
            actions.append({"at": round(elapsed, 2), "error": f"no decision: {error}"})
            if failures >= JEV_RETRIES:
                raise
            time.sleep(1.0)
            continue
        spent += decision["cost_usd"]
        entry = {"at": round(elapsed, 2), "choice": decision["choice"],
                 "state": state if isinstance(state, (str, int, float, bool)) or len(str(state)) < 600 else "<large>",
                 "cost_usd": decision["cost_usd"], "latency_ms": decision["latency_ms"],
                 "request_id": decision.get("request_id")}
        try:
            if decision["choice"] == WATCH and WATCH not in offered:
                entry["watched"] = True
            else:
                reply = _bridge_post(bridge.rstrip("/") + "/act",
                                     {"action": decision["choice"],
                                      "request_id": decision.get("request_id")})
                entry["applied"] = reply.get("ok", True) if isinstance(reply, dict) else True
                if watch:
                    watch(state, decision["choice"])
                if coached and isinstance(reply, dict) and isinstance(reply.get("number"), int):
                    _until_handled(bridge, reply["number"])
        except (urllib.error.URLError, OSError, ValueError) as error:
            entry["applied"] = False
            entry["error"] = f"act failed: {error}"
        actions.append(entry)
        transcript.append(entry)
        counts[decision["choice"]] = counts.get(decision["choice"], 0) + 1
        previous = state
        if still_hook is not None:
            still_hook(elapsed, decision["choice"])
        time.sleep(max(0.2, 1.0 - (time.monotonic() - started - elapsed)))
    result = {"calls": len(transcript), "cost_usd": round(spent, 8)}
    if coached:
        result.update({
            "goals": list(goals or [])[:12], "choices": counts, "offered": offered,
            "no_effect": sorted(name for name in counts
                                if name not in effective and name in offered),
            "never_tried": sorted(name for name in offered if name not in counts),
            "final": _compact_state(state, 3000) if state is not None else None,
            "empty": _empty_places(state),
        })
    if ended:
        result["ended"] = ended
    return result


def _bridge_decision(state: dict) -> str:
    """Deterministic autoplay policy used to verify the bridge without an AI key."""
    if not isinstance(state, dict) or state.get("ready") is False:
        return "wait"
    if state.get("rts_selection_available") and not state.get("rts_selected"):
        return "select"
    player = state.get("player") if isinstance(state.get("player"), dict) else {}
    if bool(player.get("dead")):
        return "restart"
    try:
        quest = int(state.get("quest") or 0)
    except (TypeError, ValueError):
        quest = 0
    objective = state.get("distance_to_objective")
    enemy = state.get("enemy") if isinstance(state.get("enemy"), dict) else {}
    enemy_alive = bool(enemy.get("visible", True)) and not bool(enemy.get("dead"))
    numeric = isinstance(objective, (int, float))
    if quest == 0:
        return "approach" if not numeric or objective > 2.0 else "interact"
    if quest == 1:
        return "approach" if not numeric or objective > 3.2 else "interact"
    if enemy_alive:
        distance = state.get("distance_to_enemy")
        if not isinstance(distance, (int, float)) or distance > 2.8:
            return "approach"
        return "attack"
    return "wait"


def _own_action(choice: str, state, counts: dict[str, int]) -> str:
    """Keep to the actions a game offers itself: the least used one goes first."""
    offered = legal_actions(state)
    if not offered or choice in offered:
        return choice
    return min(offered, key=lambda name: counts.get(name, 0))


def _run_bridge(bridge: str, seconds: float, actions: list[dict], *,
                still_hook=None, cancel: Callable[[], bool] | None = None,
                alive: Callable[[], bool] | None = None) -> dict:
    started = time.monotonic()
    counts: dict[str, int] = {}
    final_state = None
    calls = 0
    ended = None
    seen_animations: set[str] = set()
    while time.monotonic() - started < seconds:
        if cancel and cancel():
            ended = "cancelled"
            break
        if alive and not alive():
            ended = "the game closed by itself"
            break
        elapsed = time.monotonic() - started
        try:
            state = _bridge_get(bridge.rstrip("/") + "/state")
        except (urllib.error.URLError, OSError, ValueError) as error:
            actions.append({"at": round(elapsed, 2), "error": f"state unavailable: {error}"})
            time.sleep(1.0)
            continue
        final_state = state if isinstance(state, dict) else None
        if isinstance(state, dict) and state.get("player_animation"):
            seen_animations.add(str(state["player_animation"]))
        choice = _own_action(_bridge_decision(state), state, counts)
        entry = {"at": round(elapsed, 2), "choice": choice}
        if isinstance(state, dict):
            entry["quest"] = state.get("quest")
            entry["objective_distance"] = state.get("distance_to_objective")
            entry["player_animation"] = state.get("player_animation")
            entry["rts_selected"] = state.get("rts_selected")
            entry["rts_selection_available"] = state.get("rts_selection_available")
            player = state.get("player") if isinstance(state.get("player"), dict) else {}
            if player:
                entry["player_health"] = player.get("health")
                entry["player_dead"] = player.get("dead")
        try:
            reply = _bridge_post(bridge.rstrip("/") + "/act",
                                 {"action": choice, "request_id": f"bridge-{len(actions)}"})
            entry["applied"] = reply.get("ok", True) if isinstance(reply, dict) else True
        except (urllib.error.URLError, OSError, ValueError) as error:
            entry["applied"] = False
            entry["error"] = f"act failed: {error}"
        counts[choice] = counts.get(choice, 0) + 1
        calls += 1
        actions.append(entry)
        if still_hook is not None:
            still_hook(elapsed, choice)
        time.sleep(max(0.2, 1.0 - (time.monotonic() - started - elapsed)))
    result = {"calls": calls, "choices": counts,
              "animations": sorted(seen_animations)}
    if ended:
        result["ended"] = ended
    if final_state:
        enemy = final_state.get("enemy") if isinstance(final_state.get("enemy"), dict) else {}
        player = final_state.get("player") if isinstance(final_state.get("player"), dict) else {}
        result["final"] = {
            "quest": final_state.get("quest"),
            "crates_remaining": final_state.get("crates_remaining"),
            "enemy_health": enemy.get("health"),
            "enemy_dead": enemy.get("dead"),
            "player_health": player.get("health"),
            "player_dead": player.get("dead"),
            "player_animation": final_state.get("player_animation"),
            "enemy_animation": final_state.get("enemy_animation"),
            "rts_selection_available": final_state.get("rts_selection_available"),
            "rts_selected": final_state.get("rts_selected"),
        }
        result["empty"] = _empty_places(final_state)
    return result


def _run_selection(hwnd: int, bridge: str, seconds: float, actions: list[dict], *,
                   still_hook=None) -> dict:
    """Click module-exposed selectable units and read the selection back."""
    started = time.monotonic()
    clicks = 0
    final_state = None
    units_seen = 0
    while time.monotonic() - started < seconds:
        elapsed = time.monotonic() - started
        try:
            state = _bridge_get(bridge.rstrip("/") + "/state")
        except (urllib.error.URLError, OSError, ValueError) as error:
            actions.append({"at": round(elapsed, 2),
                            "error": f"state unavailable: {error}"})
            time.sleep(1.0)
            continue
        final_state = state if isinstance(state, dict) else None
        units = state.get("rts_units") if isinstance(state, dict) else None
        if not isinstance(units, list):
            actions.append({"at": round(elapsed, 2),
                            "error": "bridge state has no rts_units"})
            break
        units_seen = max(units_seen, len(units))
        target = next((unit for unit in units
                       if isinstance(unit, dict) and not unit.get("selected")), None)
        if target is None:
            if still_hook is not None:
                still_hook(elapsed, "selection")
            time.sleep(0.8)
            continue
        try:
            x = max(1, min(1279, int(round(float(target.get("screen_x"))))))
            y = max(1, min(719, int(round(float(target.get("screen_y"))))))
        except (TypeError, ValueError):
            actions.append({"at": round(elapsed, 2),
                            "error": f"unit {target.get('name')} has no screen coordinate"})
            break
        sent = live_windows.click_at(hwnd, x, y, shift=clicks > 0)
        clicks += 1
        time.sleep(0.8)
        try:
            state = _bridge_get(bridge.rstrip("/") + "/state")
            final_state = state if isinstance(state, dict) else final_state
        except (urllib.error.URLError, OSError, ValueError):
            pass
        selected = (final_state or {}).get("rts_selected")
        actions.append({
            "at": round(elapsed, 2),
            "action": "click",
            "unit": target.get("name"),
            "x": x,
            "y": y,
            "shift": clicks > 1,
            "sent": sent,
            "rts_selected": selected,
        })
        if still_hook is not None:
            still_hook(elapsed, "select")
        time.sleep(max(0.2, 1.0 - (time.monotonic() - started - elapsed)))
    result = {
        "clicks": clicks,
        "units_seen": units_seen,
        "rts_selected": (final_state or {}).get("rts_selected"),
        "rts_units": (final_state or {}).get("rts_units"),
    }
    return result


def _run_save_load(hwnd: int, bridge: str, seconds: float, actions: list[dict], *,
                   still_hook=None) -> dict:
    """Save, move, load, and verify the state round-trip through the bridge."""
    started = time.monotonic()

    def state_now():
        return _bridge_get(bridge.rstrip("/") + "/state")

    def summary(state: dict) -> dict:
        player = state.get("player") if isinstance(state, dict) else {}
        enemy = state.get("enemy") if isinstance(state, dict) else {}
        return {
            "x": player.get("x"),
            "y": player.get("y"),
            "z": player.get("z"),
            "health": player.get("health"),
            "quest": state.get("quest") if isinstance(state, dict) else None,
            "enemy_health": enemy.get("health"),
            "enemy_dead": enemy.get("dead"),
        }

    def act(action: str, label: str):
        try:
            reply = _bridge_post(bridge.rstrip("/") + "/act",
                                 {"action": action,
                                  "request_id": f"save-load-{label}-{len(actions)}"})
            actions.append({"at": round(time.monotonic() - started, 2),
                            "action": action, "applied":
                            reply.get("ok", True) if isinstance(reply, dict) else True})
        except (urllib.error.URLError, OSError, ValueError) as error:
            actions.append({"at": round(time.monotonic() - started, 2),
                            "action": action, "applied": False,
                            "error": str(error)})

    try:
        before_state = state_now()
    except (urllib.error.URLError, OSError, ValueError) as error:
        return {"ok": False, "error": f"state unavailable: {error}"}
    if not before_state.get("save_load_available"):
        return {"ok": False, "error": "bridge reports no save-load system"}
    before = summary(before_state)
    act("save", "save")
    time.sleep(0.9)
    saved_state = state_now()
    saved = summary(saved_state)
    act("forward", "move")
    time.sleep(1.2)
    act("wait", "stop")
    time.sleep(0.3)
    moved_state = state_now()
    moved = summary(moved_state)
    act("load", "load")
    time.sleep(0.9)
    loaded_state = state_now()
    loaded = summary(loaded_state)
    try:
        distance = (
            (float(loaded.get("x")) - float(before.get("x"))) ** 2 +
            (float(loaded.get("z")) - float(before.get("z"))) ** 2
        ) ** 0.5
    except (TypeError, ValueError):
        distance = None
    moved_distance = None
    try:
        moved_distance = (
            (float(moved.get("x")) - float(before.get("x"))) ** 2 +
            (float(moved.get("z")) - float(before.get("z"))) ** 2
        ) ** 0.5
    except (TypeError, ValueError):
        pass
    ok = bool(
        saved_state.get("save_has_data")
        and moved_distance is not None and moved_distance >= 0.5
        and distance is not None and distance <= 0.5
        and loaded.get("health") == before.get("health")
        and loaded.get("quest") == before.get("quest")
        and loaded.get("enemy_health") == before.get("enemy_health")
        and loaded.get("enemy_dead") == before.get("enemy_dead")
    )
    if still_hook is not None:
        still_hook(time.monotonic() - started, "save-load")
    remaining = seconds - (time.monotonic() - started)
    if remaining > 0:
        time.sleep(remaining)
    return {
        "ok": ok,
        "before": before,
        "saved": saved,
        "moved": moved,
        "loaded": loaded,
        "moved_distance": round(moved_distance, 3) if moved_distance is not None else None,
        "restore_distance": round(distance, 3) if distance is not None else None,
        "save_profile": loaded_state.get("save_profile"),
        "save_has_data": loaded_state.get("save_has_data"),
    }


def _run_dialogue(hwnd: int, bridge: str, seconds: float, actions: list[dict], *,
                  still_hook=None) -> dict:
    """Drive the module dialogue through start, lines, a choice, and ending."""
    started = time.monotonic()

    def state_now():
        return _bridge_get(bridge.rstrip("/") + "/state")

    def act(action: str, *, index: int | None = None, label: str = "") -> bool:
        payload = {"action": action,
                   "request_id": f"dialogue-{label}-{len(actions)}"}
        if index is not None:
            payload["index"] = index
        try:
            reply = _bridge_post(bridge.rstrip("/") + "/act", payload)
            applied = reply.get("ok", True) if isinstance(reply, dict) else True
        except (urllib.error.URLError, OSError, ValueError) as error:
            applied = False
            actions.append({"at": round(time.monotonic() - started, 2),
                            "action": action, "applied": False, "error": str(error)})
            return False
        actions.append({"at": round(time.monotonic() - started, 2),
                        "action": action, "applied": applied})
        return applied

    state = None
    ready_deadline = time.monotonic() + max(5.0, min(15.0, seconds))
    while time.monotonic() < ready_deadline:
        try:
            state = state_now()
        except (urllib.error.URLError, OSError, ValueError) as error:
            actions.append({"at": round(time.monotonic() - started, 2),
                            "error": f"state unavailable: {error}"})
            time.sleep(0.4)
            continue
        dialogue = state.get("dialogue") if isinstance(state, dict) else None
        if isinstance(dialogue, dict) and dialogue.get("available"):
            break
        time.sleep(0.4)
    dialogue = state.get("dialogue") if isinstance(state, dict) else None
    if not isinstance(dialogue, dict) or not dialogue.get("available"):
        return {"ok": False, "error": "bridge reports no dialogue module"}

    act("dialogue_start", label="start")
    choices_seen: list[list[str]] = []
    chosen: str | None = None
    finished = False
    error: str | None = None
    last_menu: list[str] | None = None
    last_line_count = 0
    while time.monotonic() - started < seconds:
        try:
            state = state_now()
        except (urllib.error.URLError, OSError, ValueError) as error:
            actions.append({"at": round(time.monotonic() - started, 2),
                            "error": f"state unavailable: {error}"})
            time.sleep(0.5)
            continue
        dialogue = state.get("dialogue") if isinstance(state, dict) else {}
        if not isinstance(dialogue, dict):
            break
        if dialogue.get("error"):
            error = str(dialogue["error"])
            break
        line_count = int(dialogue.get("line_count") or 0)
        if line_count > last_line_count:
            last_line_count = line_count
            if still_hook is not None:
                still_hook(time.monotonic() - started, "dialogue-line")
            time.sleep(0.35)
        if dialogue.get("finished"):
            finished = True
            break
        if dialogue.get("waiting_menu"):
            choices = [str(choice) for choice in (dialogue.get("choices") or [])]
            if choices and choices != last_menu:
                last_menu = choices
                choices_seen.append(choices)
                chosen = choices[0]
                if still_hook is not None:
                    still_hook(time.monotonic() - started, "dialogue-menu")
                # Hold the menu on screen long enough for the recording to show
                # the module's choice UI before selecting.
                time.sleep(1.2)
                act("dialogue_choose", index=0, label=f"choose{len(choices_seen)}")
                time.sleep(0.4)
                continue
        if dialogue.get("waiting_step"):
            act("dialogue_advance", label=f"advance{line_count}")
            time.sleep(0.4)
            continue
        time.sleep(0.2)

    try:
        final_state = state_now()
    except (urllib.error.URLError, OSError, ValueError):
        final_state = state or {}
    final = final_state.get("dialogue") if isinstance(final_state, dict) else {}
    if not isinstance(final, dict):
        final = dialogue if isinstance(dialogue, dict) else {}
    transcript = [str(entry) for entry in (final.get("transcript") or [])]
    lines = [entry for entry in transcript if not entry.startswith("> ")]
    ok = bool(
        finished
        and len(lines) >= 5
        and len(choices_seen) == 1
        and final.get("choice_count") == 1
        and chosen is not None
        and not (error or final.get("error"))
    )
    if still_hook is not None:
        still_hook(time.monotonic() - started, "dialogue")
    remaining = seconds - (time.monotonic() - started)
    if remaining > 0:
        time.sleep(remaining)
    return {
        "ok": ok,
        "module": final.get("module"),
        "lines": lines,
        "line_count": len(lines),
        "choices": choices_seen,
        "chosen": chosen,
        "choice_count": final.get("choice_count"),
        "last_choice_text": final.get("last_choice_text"),
        "finished": finished,
        "active": final.get("active"),
        "transcript": transcript,
        "error": error or final.get("error"),
        "duration_seconds": round(time.monotonic() - started, 2),
    }


def _capture_mode(engine: str) -> str:
    requested = (os.environ.get("DEX_OBS_CAPTURE") or "auto").strip().lower()
    if requested in ("game", "window", "monitor"):
        return requested
    # Godot's OpenGL window renders black through WGC window capture; its
    # game-capture hook returns real frames. Unity/Unreal use window capture.
    return "game" if engine == "godot" else "window"


def run(blueprint_store, project_id: str, *, seconds: int = 20, record: bool = True,
        policy: str = "scripted", bridge_url: str | None = None,
        still_interval: float = 5.0, headless: bool = False,
        goals: list[str] | None = None, instructions: str | None = None,
        cancel: Callable[[], bool] | None = None, template: dict | None = None,
        maps: list[str] | None = None, jev_seconds: int = 0, again: list[str] | None = None, standards: dict | None = None) -> dict:
    """Play the packaged game and keep the evidence.

    ``goals`` and ``instructions`` tell Jev what to try; ``cancel`` is asked
    before every action and ends the run early when it returns True. The policy
    ``rounds`` reads the promises from ``template``, plays only ``maps`` when some are
    named, gives those in ``again`` the time of a whole round, and gives the last ``jev_seconds`` to Jev
    (needs its key; costs money), who tries ``goals`` first and then the promises nobody has seen yet.
    ``standards``: what an earlier test of the same build has found out about what every game has (standard_test.py).
    """
    policy = (policy or "scripted").lower()
    seconds = max(3, min(MAX_ROUND_SECONDS if policy == "rounds" else MAX_SECONDS, int(seconds)))
    if policy not in ("scripted", "selection", "save-load", "dialogue", "bridge", "jev", "rounds"):
        raise LiveTestError(f"unsupported policy: {policy}")
    if policy in ("selection", "save-load", "dialogue", "bridge", "jev", "rounds"):
        if not bridge_url:
            raise LiveTestError("bridge playtests need a local game bridge URL (http://127.0.0.1:PORT)")
        if not _bridge_allowed(bridge_url):
            raise LiveTestError("the game bridge must be local (http://127.0.0.1:PORT)")
    if policy == "jev" or (policy == "rounds" and jev_seconds):
        if not jev.api_key():
            raise LiveTestError("TYPESAFE_API_KEY is not set on the server")

    project = blueprint_store.get_project(project_id)
    project_dir = Path(project["directory"])
    engine = engine_of(project)
    exe, status = resolve_executable(project_dir, engine)
    requested_capture = (os.environ.get("DEX_OBS_CAPTURE") or "auto").strip().lower()
    if requested_capture in ("game", "window", "monitor"):
        capture_mode = requested_capture
    else:
        capture_mode = _capture_mode(engine)

    run_id = _stamp()
    out = project_dir / "live-tests" / run_id
    out.mkdir(parents=True, exist_ok=True)
    record_json = {
        "schema": SCHEMA,
        "run_id": run_id,
        "project_id": project_id,
        "engine": engine,
        "executable": str(exe),
        "policy": policy,
        "seconds_requested": seconds,
        "record": bool(record),
        "started_at": _utcnow(),
        "finished_at": None,
        "window": None,
        "actions": [],
        "stills": [],
        "still_metrics": None,
        "video": None,
        "obs": None,
        "jev": None,
        "bridge": None,
        "selection": None,
        "save_load": None,
        "dialogue": None,
        "error": None,
    }
    if headless:
        if policy not in ("bridge", "jev"):
            raise LiveTestError("headless live tests require the bridge or jev policy")
        return _run_headless(project_id, project_dir, exe, seconds, policy,
                             bridge_url, record_json, out, goals=goals,
                             instructions=instructions, cancel=cancel)
    obs_process = None
    websocket = None
    game = None
    hwnd = None
    try:
        env = jev.child_env()
        env["DEX_WINDOW"] = "window"  # a game under test never covers the whole desk, also without a bridge
        env.update(game_log.folder(out / "log"))
        if policy in ("selection", "save-load", "dialogue", "bridge", "jev", "rounds") and bridge_url:
            env["DEX_BRIDGE_PORT"] = str(_bridge_port(bridge_url))
        if policy == "rounds":
            env["DEX_PICTURE_DIR"] = str(out / "stills")  # a game that can photograph itself does it here
            game = _launch(exe, engine, env, out / "printed.txt")
        else:
            game = _launch(exe, engine, env)
        window = live_windows.wait_for_window(game.pid, timeout=90)
        if window is None:
            raise LiveTestError("the game window did not appear within 90 s")
        hwnd, title = window
        record_json["window"] = {"hwnd": hwnd, "title": title,
                                 "pid": game.pid}
        live_windows.focus_window(hwnd)

        obs_root = None
        before: set[Path] = set()
        websocket = None
        if record:
            if obs_control.obs_running():
                raise LiveTestError("OBS is already running; close it before a recorded live test")
            obs = obs_control.find_obs()
            if obs is None:
                raise LiveTestError("OBS Studio was not found (set DEX_OBS_PATH)")
            prepared = obs_control.prepare(
                output_dir=out,
                window=f"{title}:{live_windows.window_class(hwnd)}:{exe.name}",
                capture=capture_mode,
            )
            obs_root = Path(prepared["root"])
            websocket = obs_control.enable_websocket(obs_root)
            before = set(obs_control._videos(out))
            obs_process = obs_control.launch(obs, env=jev.child_env())
            record_json["obs"] = {**prepared,
                                  "capture_mode": capture_mode,
                                  "websocket": {"port": websocket["port"]},
                                  "pid": obs_process.pid}
            video_path = obs_control.wait_for_recording(out, before, timeout=120)
            if video_path is None:
                raise LiveTestError("OBS did not start a recording file")
            capture = None
            capture_error = None
            deadline = time.monotonic() + 20
            while time.monotonic() < deadline:
                try:
                    capture = obs_control.websocket_capture(
                        websocket["port"], websocket["password"],
                        obs_control.SOURCE, out / "obs-capture.png")
                    if capture and not capture.get("black") and not capture.get("flat"):
                        break
                    capture_error = "OBS capture was black or flat; retrying"
                except Exception as exc:  # noqa: BLE001
                    capture_error = f"{type(exc).__name__}: {exc}"
                time.sleep(0.7)
            record_json["obs"]["capture"] = capture or {"error": capture_error}
            if capture:
                capture["rel"] = f"{run_id}/obs-capture.png"

        shots_dir = out / "stills"
        stills: list[Path] = []
        last_still = [-999.0]

        def take_still(elapsed: float, label: str = "still") -> None:
            if elapsed - last_still[0] < still_interval:
                return
            last_still[0] = elapsed
            path = shots_dir / f"{label}-{len(stills) + 1:02d}-{int(elapsed):03d}s.png"
            info = _capture_still(hwnd, path)
            if (not info or info.get("client_flat")
                    or (info.get("client_stddev") or 0) < 8.0
                    or (info.get("mean") or 0) < 8) \
                    and websocket is not None:
                try:
                    fallback = obs_control.websocket_capture(
                        websocket["port"], websocket["password"],
                        obs_control.SOURCE, path)
                    if fallback and not fallback.get("black") and not fallback.get("flat"):
                        info = fallback
                        info["source"] = "obs"
                except Exception as error:  # noqa: BLE001
                    record_json.setdefault("still_errors", []).append(str(error))
            if info:
                info.setdefault("source", "printwindow")
                info["rel"] = f"{run_id}/stills/{path.name}"
                record_json["stills"].append({**info, "at": round(elapsed, 2)})
                stills.append(path)

        def alive() -> bool:
            return game.poll() is None

        started = time.monotonic()
        if policy == "jev":
            record_json["jev"] = _run_jev(bridge_url, seconds, record_json["actions"],
                                          still_hook=take_still, goals=goals,
                                          instructions=instructions, cancel=cancel,
                                          alive=alive)
        elif policy == "bridge":
            record_json["bridge"] = _run_bridge(bridge_url, seconds, record_json["actions"],
                                                still_hook=take_still, cancel=cancel,
                                                alive=alive)
        elif policy == "rounds":
            import round_player

            record_json.update(round_player.test(
                bridge_url, seconds, record_json["actions"], template=template, maps=maps, again=again,
                jev_seconds=int(jev_seconds), instructions=instructions, cancel=cancel,
                alive=alive, hwnd=hwnd, folder=shots_dir, goals=goals))
            stills = [Path(item["path"]) for item in record_json["pictures"]]
            record_json["stills"] = [{**item, "rel": f"{run_id}/stills/{Path(item['path']).name}"}
                                     for item in record_json["pictures"]]
        elif policy == "selection":
            record_json["selection"] = _run_selection(
                hwnd, bridge_url, seconds, record_json["actions"],
                still_hook=take_still)
        elif policy == "save-load":
            record_json["save_load"] = _run_save_load(
                hwnd, bridge_url, seconds, record_json["actions"],
                still_hook=take_still)
        elif policy == "dialogue":
            record_json["dialogue"] = _run_dialogue(
                hwnd, bridge_url, seconds, record_json["actions"],
                still_hook=take_still)
        else:
            _run_scripted(hwnd, seconds, record_json["actions"], still_hook=take_still)
            take_still(seconds)
        record_json["closed_by_itself"] = not alive()
        if policy != "rounds":
            take_still(time.monotonic() - started)
        elif record_json["closed_by_itself"]:
            record_json["exit_code"] = game.returncode
            record_json["printed"] = _last_words(out / "printed.txt")
        record_json["duration_seconds"] = round(time.monotonic() - started, 2)
        record_json["still_metrics"] = _still_metrics(stills)

        if obs_process is not None:
            if websocket is not None:
                try:
                    record_json["obs"]["websocket_stop"] = \
                        obs_control.websocket_stop_recording(
                            websocket["port"], websocket["password"])
                except Exception as exc:  # noqa: BLE001
                    record_json["obs"]["websocket_stop"] = {"error": str(exc)}
            stop = obs_control.stop(obs_process, timeout=8)
            obs_process = None
            video_path = obs_control.wait_for_recording(out, before, timeout=30)
            video = None
            if video_path is not None:
                size, settled = obs_control.wait_settled(video_path)
                info = obs_control.inspect_video(video_path)
                info.update({"settled": settled, "stop": stop,
                             "size_settled": size})
                video = info
            record_json["obs"]["stop"] = stop
            record_json["video"] = video
            log = obs_control.newest_log(obs_root)
            if log is not None:
                try:
                    text = log.read_text(encoding="utf-8", errors="replace")
                except OSError:
                    text = ""
                record_json["obs"]["log"] = {"path": str(log),
                                             "tail": text[-4000:]}
    except Exception as exc:  # noqa: BLE001
        record_json["error"] = str(exc)
    finally:
        if obs_process is not None:
            try:
                if websocket is not None:
                    try:
                        obs_control.websocket_stop_recording(
                            websocket["port"], websocket["password"])
                    except Exception:  # noqa: BLE001
                        pass
                stop = obs_control.stop(obs_process, timeout=8)
                record_json.setdefault("obs", {})["stop"] = stop
            except Exception:  # noqa: BLE001
                pass
        obs_control.restore_websocket(websocket)
        if game is not None:
            if hwnd is not None:
                live_windows.post_close(hwnd)
            deadline, asked = time.monotonic() + 8, time.monotonic() + 2
            while game.poll() is None and time.monotonic() < deadline:
                time.sleep(0.5)
                if hwnd is not None and game.poll() is None and time.monotonic() > asked:
                    live_windows.post_close(hwnd)       # a game that asks before a round is lost closes at the second time
                    asked = deadline
            if game.poll() is None:
                game.terminate()
                try:
                    game.wait(timeout=8)
                except subprocess.TimeoutExpired:
                    game.kill()
            record_json["game_exit_code"] = game.poll()
        if record_json["error"] or record_json.get("closed_by_itself") or game_log.stood_still(out / "log"):
            record_json["log"] = game_log.matters(out / "log")      # what the game itself wrote down, for the AI that repairs it
        if (record_json.get("has_levels") or record_json.get("first_steps") or record_json.get("has_an_end")) and not record_json["error"] and not (cancel and cancel()):
            _try_levels(record_json, exe, engine, env, out, template, cancel, standards, project_dir / "Bevy/assets" if engine == "bevy" else None)
        if record_json.get("saves_itself") and not record_json["error"] and not (cancel and cancel()):
            _try_saves(record_json, exe, engine, env, out, template, cancel, project_dir / "Bevy/assets" if engine == "bevy" else None)
        record_json["finished_at"] = _utcnow()
        (out / "live-test.json").write_text(json.dumps(record_json, indent=2) + "\n",
                                            encoding="utf-8")
        folder = project_dir / "live-tests"
        (folder / "latest.json").write_text(json.dumps(record_json, indent=2) + "\n",
                                            encoding="utf-8")
    if record_json["error"]:
        raise LiveTestError(record_json["error"])
    return record_json


def _try_levels(record: dict, exe: Path, engine: str, env: dict, out: Path, template: dict | None, cancel, known: dict | None = None,
                assets: Path | None = None) -> None:
    """Do the first steps, win a level, see the next one open, close the game and find it so again (level_test.py), and see how it ends. On the way
    goes what every game has (standard_test.py), unless an earlier test has proven it (``known``). It never spoils a test that went well."""
    import dead_buttons
    import level_test
    import standard_test

    try:
        found = level_test.run(exe, engine, {key: value for key, value in env.items() if key != "DEX_PICTURE_DIR"}, out, cancel=cancel, template=template, known=known,
                               assets=assets)
    except Exception as error:  # noqa: BLE001
        record["levels"] = {"error": f"{type(error).__name__}: {error}"}
        return
    record["levels"] = found
    mine, buttons = level_test.faults(found, template), found.get("buttons")
    record["faults"] = [*dead_buttons.once(record.get("faults") or [], dead_buttons.faults(buttons)), *mine]
    if standards := found.pop("standards", None):
        # What worked once in this build is not pressed again after every repair.
        works = {**(((known or {}).get("buttons") or {}).get("works") or {}), **((buttons or {}).get("works") or {})}
        record["standards"] = {**standards, **({"buttons": {"works": works}} if works else {})}
        standards = record["standards"]
        record["faults"] += standard_test.agree(standards, record.get("menus"))


def _try_saves(record: dict, exe: Path, engine: str, env: dict, out: Path, template: dict | None, cancel, assets: Path | None = None) -> None:
    """Play a long game, pull the plug, open it again and compare (save_test.py). It never spoils a test that went well."""
    import save_test

    try:
        found = save_test.run(exe, engine, {key: value for key, value in env.items() if key != "DEX_PICTURE_DIR"}, out, cancel=cancel, template=template,
                              assets=assets)
    except Exception as error:  # noqa: BLE001
        record["saves"] = {"error": f"{type(error).__name__}: {error}"}
        return
    record["saves"] = found
    record["faults"] = [*(record.get("faults") or []), *save_test.faults(found)]


def _last_words(path: Path) -> str:
    """What the game wrote before it closed by itself: the crash if there is one, else the end."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""
    return text[max(text.rfind("panicked at") - 200, 0):][:1500] if "panicked at" in text else text[-1500:]


def latest_record(project_dir: str | Path) -> dict | None:
    path = Path(project_dir) / "live-tests" / "latest.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _launch_headless(exe: Path, env: dict, log_path: Path) -> subprocess.Popen:
    log_path.parent.mkdir(parents=True, exist_ok=True)
    args = [str(exe), "-batchmode", "-nographics", "-logFile", str(log_path)]
    return subprocess.Popen(args, cwd=str(exe.parent), env=env,
                            stdin=subprocess.DEVNULL,
                            stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def _run_headless(project_id: str, project_dir: Path, exe: Path,
                  seconds: int, policy: str, bridge_url: str,
                  record_json: dict, out: Path, *, goals: list[str] | None = None,
                  instructions: str | None = None,
                  cancel: Callable[[], bool] | None = None) -> dict:
    """Drive a Unity bridge without a window.

    Windowed standalone launches can stall before ``GameBootstrap.Start`` on
    headless/RDP sessions. Batchmode + nographics still runs the scene and the
    bridge, so bridge/jev evidence can be collected reliably.
    """
    record_json["headless"] = True
    record_json["record"] = False
    record_json["window"] = None
    log_path = out / "player.log"
    env = jev.child_env()
    env["DEX_BRIDGE_PORT"] = str(_bridge_port(bridge_url))
    game = _launch_headless(exe, env, log_path)
    try:
        deadline = time.monotonic() + 60
        ready = False
        while time.monotonic() < deadline:
            try:
                _bridge_get(bridge_url.rstrip("/") + "/state", timeout=2.0)
                ready = True
                break
            except (urllib.error.URLError, OSError, ValueError):
                time.sleep(0.5)
        if not ready:
            raise LiveTestError("headless game bridge did not become ready within 60 s")
        started = time.monotonic()
        if policy == "jev":
            record_json["jev"] = _run_jev(bridge_url, seconds, record_json["actions"],
                                          goals=goals, instructions=instructions,
                                          cancel=cancel, alive=lambda: game.poll() is None)
        else:
            record_json["bridge"] = _run_bridge(bridge_url, seconds,
                                                record_json["actions"], cancel=cancel,
                                                alive=lambda: game.poll() is None)
        record_json["closed_by_itself"] = game.poll() is not None
        record_json["duration_seconds"] = round(time.monotonic() - started, 2)
    except Exception as exc:  # noqa: BLE001
        record_json["error"] = str(exc)
    finally:
        game.terminate()
        try:
            game.wait(timeout=8)
        except subprocess.TimeoutExpired:
            game.kill()
        record_json["game_exit_code"] = game.poll()
        record_json["finished_at"] = _utcnow()
        text = json.dumps(record_json, indent=2) + "\n"
        (out / "live-test.json").write_text(text, encoding="utf-8")
        (project_dir / "live-tests" / "latest.json").write_text(text, encoding="utf-8")
    if record_json["error"]:
        raise LiveTestError(record_json["error"])
    return record_json
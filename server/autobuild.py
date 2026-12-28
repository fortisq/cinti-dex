"""Step 3 of the Studio chat: DEX builds the whole game by itself.

One approval starts it, then nobody is asked anything. The run reads the game
template and goes from an empty project to a played, repaired, filmed and
packed game: set up, models, plan, code, test, fix, film, finish.

Rules this module keeps:
- A build runs in a process of its own (``autobuild_worker``), so a restart of
  DEX does not end it; one build at a time per PC.
- Everything is saved as it happens (``<project>/autobuild/run.json`` and
  ``log.txt``), so a build goes on where it was, also when its process died.
- When the AI that writes the game takes a break, the build waits and goes on
  by itself. What only the player can solve is said in one plain sentence.
- A helper that fails costs its own step, never the run. The player always
  gets an ending that says what works and what does not.
- Every paid call is reserved first against the one limit the player gave.
- The player reads plain words; technical text goes to the log only.

Everything outside this file is reached through ``Deps``. With stand-ins for it
the whole thing runs in a thread of the caller, which is how tests use it.
"""

from __future__ import annotations

import copy
import hashlib
import itertools
import json
import logging
import os
import re
import shutil
import sqlite3
import threading
import time
import traceback
import urllib.request
import uuid
from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable, Iterable

import bodies
import build_agents as agents
import cast_fetch
import cast_languages
import cast_look
import cast_people
import cast_tell
import craft_words
import fault_places
import film_judge
import film_people
import film_scenes
import film_sound
import first_steps
import game_face
import game_kinds
import game_log
import game_package
import game_saves
import game_title
import hud_designer
import hud_mend
import hud_step
import import_keep
from round_facts import ENDED
import part_picture
import picture_judge
import play_pictures
import prove_again
import quality
import quiet_play
import rule_check
import safe_write
import own_words
import owner_notes
import shelf_use
import sound_audition
import sound_finder
import sound_mend
import systems_shelf
import winning
from dex_util import utcnow

SCHEMA = "cinti-dex.autobuild/1"
# key, what the player reads, share of the progress bar
STEPS = (
    ("setup", "Setting up your game", 2),
    ("models", "Finding the models", 13),
    ("split", "Planning the work", 3),
    ("code", "Writing the game", 46),
    ("test", "Playing it to find problems", 8),
    ("fix", "Fixing what it found", 12),
    ("film", "Filming the fly-through and trailer", 11),
    ("finish", "Packing it up", 5),
)
FINISHED = ("done", "failed", "skipped")
FULL_ENGINES = ("bevy", "godot")
SEEING = ("anthropic", "claude-cli")  # services whose models all understand pictures
SOURCE_DIRS = {"bevy": ("Bevy", "src/game.rs", "src/game", "*.rs"),
               "godot": ("Godot", "game/game.gd", "game", "*.gd")}

MAX_FIX_ROUNDS = 3
FIXES_PER_ROUND = 3
MAX_POLISH_ROUNDS = 2           # after the repairs, for what works but is weak
POLISH_PER_ROUND = 3
SMALLER_TRIES = 2
CODE_SECONDS = 4 * 3600         # after this long, finish with what there is
PLAY_SECONDS = 720              # whole rounds on every map of a new game
SHORT_PLAY_SECONDS = 420        # after a repair
CHANGE_PLAY_SECONDS = 150       # after a small change: one round on the map it is about
# "on all three maps", "auf jeder Karte"; not "on every map card", which is about a menu.
_EVERY_MAP = re.compile(
    r"\b(?:all|every|each|both|alle[nr]?|jede[rmns]?|beide[nr]?)\b(?:\W+\w+){0,2}?\W+(?:maps?|levels?|missions?|karten?|missionen)\b"
    r"(?!['’]?s?[\s-]+(?:cards?|buttons?|pictures?|names?|pages?|screens?|menus?|titles?|previews?|descriptions?)\b)", re.I)
JEV_SECONDS = 60                # of these, for what the test player could not show by itself
SIMPLE_SECONDS = 60             # a game in which no round can be played
LONG_ROUND_SECONDS = 90         # so long, a round shows whether units get stuck
COUNTED_SECONDS = 20            # a shorter look at a map proves nothing (census.py says nothing about it either)
FILM_FPS = 30
FLY_SECONDS = 14
MAP_FLY_SECONDS = 7             # for each map when there are several
OWN_FLIGHT_SECONDS = 3.2         # so much longer it goes on: that piece is for the trailer and not in the fly-through
MAP_PLAY_SECONDS = 8
FILMED_MAPS = 4
REPLAY_SECONDS = 24
REHEARSED_SECONDS = 330         # of play on all maps together, without pictures, to find what is worth filming
LONGEST_REHEARSAL = 110
FILMED_SCENES = 15              # of play on all maps together; the trailer shows about ten of them
FILM_LOOKS = 2                  # so many answers about its films a build may ask for
FILM_AGAIN_SECONDS = 1500       # so long after the first film was begun, none is made a second time
SLOW_ROUND_SECONDS = 170        # a round that took longer to film: this computer is busy, the next ones are filmed shorter
JOURNEY_SECONDS = 6             # so long somebody may go somewhere before the film sends him elsewhere
SCENE_FPS = 15                  # enough to show the tester's moves to the reviewer
SCENE_SECONDS = 14
TRAILER_SECONDS = 30
FLYTHROUGH = "The fly-through over your game world"
NO_FLYTHROUGH = "There is no fly-through this time: what I filmed did not show your game well enough."
FILMS_UNSEEN = "No AI looked at the films this time. Please watch them yourself before you show them to anybody."
SILENT_FILMS = "The films are silent, because the game itself has no sound yet."
MAP_SHOT_SECONDS = 3            # a new map stands for so long before its picture is taken
START_MAP = "start_map:"        # the action of the host that starts a map, only while testing and filming
REVIEW_PICTURES = 10            # of the game, spread over its maps
MENU_PICTURES = 4               # of these, pages of the menus that the test player opened
FEW_PICTURES = 6                # for AIs that are not known to take many
EYES = ("vision_critic", "picture_judge")     # questions for an AI that sees
MENDED_PARTS = 3                # so many parts of a build are written once more because of what their picture shows

JEV_RESERVE_USD = 0.02          # a test really costs well under a cent
MUSIC_COST_USD = 0.30           # the music service has no price list; a careful guess
HOLD_BACK = 0.06                # share of the limit kept for testing and the trailer

SERVICE_WAITS = (30, 120, 300, 600)  # seconds between tries when an AI does not answer
SLOW_ANSWER = 15.0              # the Claude program needs a second or two to say who is signed in
CLOSED_FROM_OUTSIDE = (0xFFFFFFFF, -1)   # how a game ends that another program has closed; a crash has other numbers
PLANNED_KEYS = "These are the planned keys. Nobody has tried them yet."
PLAN_WAIT = 15 * 60             # a used up Claude plan that names no time: how often to ask
PLAN_PATIENCE = 24 * 3600       # and for how long in one go
GOING = ("running", "waiting")  # "waiting": paused by itself, goes on by itself


class AutobuildError(RuntimeError):
    pass


class _Stopped(Exception):
    """The player pressed stop."""


class _GiveUp(Exception):
    """Nothing further is possible. The message is what the player reads.

    ``decide`` means going on needs a decision from the player (another limit,
    another engine), so the chat goes back to the page where those are made.
    ``pause`` means nothing is broken: the player does one thing outside this
    chat, presses Keep building, and it goes on.
    """

    def __init__(self, text: str, *, decide: bool = False, pause: bool = False):
        super().__init__(text)
        self.decide, self.pause = decide, pause


class _NoMoney(Exception):
    """The limit is used up; finish with what there is."""


class _NoCoder(Exception):
    """The AI that writes the code cannot be reached."""


class _NoUse(Exception):
    """The one answer that a small question may cost was of no use."""


# ---------------------------------------------------------------------------
# The outside world
# ---------------------------------------------------------------------------

class Deps:
    """Everything a run needs from other modules, looked up when it is used."""

    service_waits = SERVICE_WAITS

    # -- the chat -----------------------------------------------------------
    def update(self, session_id: str, fn: Callable[[dict], Any]) -> dict:
        import studio_chat

        return studio_chat.update(session_id, fn)

    def load(self, session_id: str) -> dict:
        import studio_chat

        return studio_chat.get(session_id)

    def picture_path(self, session_id: str, picture: dict) -> Path | None:
        import studio_chat

        name = Path(str(picture.get("file") or "")).name
        path = studio_chat.folder(session_id) / "pictures" / name
        return path if name and path.is_file() else None

    def chat_folder(self, session_id: str) -> Path:
        """Where the chat keeps the screen of the game (hud_step)."""
        import studio_chat

        return studio_chat.folder(session_id)

    def note(self, session_id: str, text: str) -> None:
        """The chat's own log, for what happens before there is a project."""
        import studio_chat

        studio_chat.log(session_id, text)

    # -- stores and engines -------------------------------------------------
    def store(self) -> Any:
        import game_api_state

        return game_api_state.get_store()

    def providers(self) -> Any:
        import game_api_state

        return game_api_state.get_provider_store()

    def adapter(self, engine: str) -> Any:
        import game_api_state

        return {"bevy": game_api_state.get_bevy_adapter,
                "godot": game_api_state.get_godot_adapter}[engine]()

    # -- the specialists ----------------------------------------------------
    def template(self) -> Any:
        import game_template

        return game_template

    def assets_for(self, template: dict, engine: str) -> list[dict]:
        import cast_finder

        return cast_finder.assets_for(template, engine)

    def can_fetch(self) -> bool:
        """Whether there is a shelf to fetch more models from (cast_fetch)."""
        import cast_finder
        import config

        packs = [archives[0] for archives in cast_finder._catalogue()._archives.values() if archives]
        return any((Path(config.USB_ROOT) / pack).is_file() for pack in packs[:12])         # the list is there without the drive too

    def coder_route(self, providers: Any) -> dict:
        import coder

        return coder.route(providers)

    def plan_problem(self) -> str:
        """What the Claude program says when it is asked one tiny thing; "" when all is well."""
        done = self.providers().test_connection("claude-cli")
        return "" if done.get("ok") else str(done.get("message") or "no answer")

    def plan_break(self, text: str) -> tuple[float, datetime | None]:
        """How long to leave a used up plan alone, and until when if it named a time."""
        now = datetime.now().astimezone()
        until = agents.limit_ends(text, now)
        if until is None:
            return PLAN_WAIT, None
        return max(300.0, (until - now).total_seconds() + 90), until

    def coder_price(self, route: dict) -> float:
        """The most one try can cost; 0 when it is covered by a plan or free."""
        import coder

        return coder.estimate(route["provider"], route["model"], route["mode"],
                              route.get("options") or {}, 120_000, images=3,
                              max_tokens=coder.GAME_OUTPUT_TOKENS)

    def run_coder(self, store: Any, project_id: str, **kwargs: Any) -> dict:
        import coder

        return coder.run(store, project_id, **kwargs)

    def coder_limit(self) -> int:
        import coder

        return int(coder.MAX_INSTRUCTIONS)

    def jev_ready(self) -> bool:
        import jev

        try:
            return bool(jev.api_key())
        except jev.JevError:
            return False

    def try_out(self, package: Path, place: Path, stop: Callable[[], bool], assets: Path | None = None) -> dict:
        """Unpack the finished file into an empty folder, start the game there, play it to a win and an ending, and open it once more.
        ``assets``: the open files of the project; what is unpacked has them closed."""
        photos = place.parent / "packed"
        shutil.rmtree(photos, ignore_errors=True)
        return game_package.try_out(package, place, keep=photos, stop=stop, assets=assets)

    def play(self, store: Any, project_id: str, **kwargs: Any) -> dict:
        import live_test

        return live_test.run(store, project_id, **kwargs)

    def look_at_part(self, project_dir: Path, engine: str, want: dict, folder: Path, **kwargs: Any) -> dict | None:
        """Start the packed game and take a picture of what a part has made (part_guide.take)."""
        import live_test
        import part_guide

        return part_guide.take(live_test.resolve_executable(project_dir, engine)[0], engine, want, folder, **kwargs)

    def try_again(self, exe: Path | str | None, project_dir: Path, engine: str, folder: Path, items: list[dict], **kwargs: Any) -> dict:
        """One fresh start, only to see whether these faults show again (prove_again.look). ``exe`` None: the version of now."""
        import jev
        import live_test

        return prove_again.look(Path(exe or live_test.resolve_executable(project_dir, engine)[0]), engine, jev.child_env(), folder, items, **kwargs)

    def keep_version(self, project_dir: Path, engine: str) -> str | None:
        """The finished program of now, laid aside as the version from before (prove_again.keep)."""
        import live_test

        place = prove_again.keep(live_test.resolve_executable(project_dir, engine)[0]) if engine == "bevy" else None
        return str(place) if place else None

    def faults(self, census: dict, template: dict, own_words: set[str] | None = None) -> list[dict]:
        """What the counts from the running game say is wrong with it. ``own_words``: hud_step.own_words, see census.faults."""
        try:
            import census as counting
        except ImportError:
            return []
        return counting.faults(census, template, own_words)

    def last_play(self, project_dir: Path) -> dict | None:
        import live_test

        return live_test.latest_record(project_dir)

    def free_port(self) -> int:
        import live_test

        return live_test.free_port()

    def film(self) -> Any:
        import film

        return film

    def image_part(self, provider: str, path: Path) -> dict | None:
        import providers

        return providers.image_part(provider, path)

    def download(self, url: str, path: Path) -> Path:
        request = urllib.request.Request(url, headers={"User-Agent": "CintiDEX/1.0"})
        with urllib.request.urlopen(request, timeout=120) as response:
            data = response.read()
        if not data:
            raise AutobuildError("the downloaded file is empty")
        path.write_bytes(data)
        return path


# ---------------------------------------------------------------------------
# Starting, stopping, looking
# ---------------------------------------------------------------------------

_log = logging.getLogger("dex.autobuild")
_guard = threading.Lock()
_live: dict[str, "_Run"] = {}      # builds in a thread of this process, only with own ``deps``
_one_at_a_time = threading.Lock()


def start(session_id: str, *, cap_usd: float, change: str | None = None,
          deps: Deps | None = None) -> None:
    """Begin a build (or one change to a finished game) and return at once.

    A build that was stopped or failed goes on where it was, with this new
    limit, as long as the template is still the same. So does a finished one
    that had to leave parts out, when no change is asked for.
    """
    _launch(session_id, deps, cap_usd=max(0.0, float(cap_usd or 0)),
            change=(change or "").strip() or None)


def resume(session_id: str, *, deps: Deps | None = None) -> None:
    """Go on with a build that was stopped, failed, or cut off by a restart."""
    _launch(session_id, deps, cap_usd=None, change=None)


def stop(session_id: str) -> None:
    """Ask a build to stop. What it is just running is ended, what is finished stays."""
    with _guard:
        run = _live.get(session_id)
    if run:
        run.ask_to_stop()
    else:
        _worker().ask_to_stop(session_id)


def is_running(session_id: str) -> bool:
    with _guard:
        if session_id in _live:
            return True
    try:
        return _worker().working(session_id)
    except KeyError:
        return False


def wait(session_id: str, timeout: float | None = None) -> bool:
    """Block until the build of this chat has ended (for tests and tools)."""
    with _guard:
        run = _live.get(session_id)
    if run and run.thread:
        run.thread.join(timeout)
        return not run.thread.is_alive()
    until = None if timeout is None else time.monotonic() + timeout
    while is_running(session_id):
        if until is not None and time.monotonic() > until:
            return False
        time.sleep(0.2)
    return True


def recover(*, every: float | None = None) -> None:
    """Go on with every build whose process died, a few times at most. Never raises.

    The server calls this once in a thread when it starts. With ``every`` it
    stays and looks again after that many seconds, because a build can also
    lose its process while DEX is running.
    """
    first = True
    while True:
        try:
            for session_id in _worker().broken_off(first):
                try:
                    done = _worker().pick_up(session_id)
                    if done:
                        Deps().note(session_id, f"build without a process: {done}")
                except Exception:  # noqa: BLE001 - one broken chat must not cost the others
                    _log.exception("the build of %s could not be picked up", session_id)
        except Exception:  # noqa: BLE001
            _log.exception("looking for broken off builds failed")
        if not every:
            return
        first = False
        time.sleep(every)


def _worker() -> Any:
    import autobuild_worker

    return autobuild_worker


def _launch(session_id: str, deps: Deps | None, *, cap_usd: float | None,
            change: str | None) -> None:
    if deps is None:
        before = summary(Deps().load(session_id)) if cap_usd is None else None
        _worker().order(session_id, cap_usd=cap_usd, change=change, shown={
            **(before or _public(_new_doc(session_id, cap_usd, change))),
            "status": "running", "now": "Getting ready", "finished_at": None})
        return
    with _guard:
        run = _live.get(session_id)
        if run and run.go_on():
            return
        run = _Run(session_id, deps, cap_usd=cap_usd, change=change)
        _live[session_id] = run
        run.thread = threading.Thread(target=run.main, name=f"autobuild-{session_id}",
                                      daemon=True)
        run.thread.start()


def summary(session: dict) -> dict | None:
    """The run as the chat shows it, or None when nothing was ever built."""
    session_id = str(session.get("id") or "")
    with _guard:
        run = _live.get(session_id)
    if run:
        return run.public()
    shown = _worker().look(session)
    if shown:
        return shown
    saved = session.get("run")
    if not isinstance(saved, dict) or not saved.get("steps"):
        return None
    saved = deepcopy(saved)
    if saved.get("status") in GOING:
        # The program was closed in the middle of it.
        return _worker().paused(saved, "DEX was restarted. Everything that was finished is safe.")
    return saved


def _write_json(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:6]}.tmp")
    safe_write.text(temp, json.dumps(value, indent=1, ensure_ascii=False, default=str) + "\n")
    _put_in_place(temp, path)


def _put_in_place(source: Path, target: Path) -> Path:
    """Swap a finished file in, also when somebody is reading the old one."""
    target.parent.mkdir(parents=True, exist_ok=True)
    for attempt in range(12):
        try:
            os.replace(source, target)
            return target
        except PermissionError:  # Windows: open in the browser or a virus scanner
            time.sleep(0.05 * (attempt + 1))
    source.unlink(missing_ok=True)
    raise AutobuildError(f"could not write {target.name}")


def _read_json(path: Path) -> dict | None:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return value if isinstance(value, dict) else None


def _empty_picture(path: Path) -> bool:
    """True when there is nothing but one colour inside the frame of the window."""
    from PIL import Image, ImageStat

    try:
        with Image.open(path) as image:
            width, height = image.size
            inside = image.convert("L").crop((width // 12, height // 10, width - width // 12,
                                              height - height // 12))
            return ImageStat.Stat(inside).stddev[0] < 2.0
    except (OSError, ValueError):
        return False


def _on_map(name: str) -> list[tuple]:
    """The film begins on this map: the action is given before the first picture is taken."""
    return [(-10.0, f"{START_MAP}{name}")]


def _add_take(reel: Path, take: Path, fps: float) -> None:
    """Put the pictures of a take, and the list of its sounds, behind what is on the reel already."""
    before = len(list(reel.glob("frame-*.png")))
    pictures = sorted(take.glob("*.png"))
    for number, picture in enumerate(pictures, before + 1):
        try:
            os.link(picture, reel / f"frame-{number:05d}.png")     # the take may be needed for another film
        except OSError:
            shutil.copyfile(picture, reel / f"frame-{number:05d}.png")
    heard = _read_json(take / "sounds.json")   # what the game would have played
    if not heard:
        return
    start, end = before / fps, (before + len(pictures)) / fps
    whole = _read_json(reel / "sounds.json") or {**heard, "sounds": [], "loops": []}
    whole["seconds"] = round(end, 3)
    whole["sounds"] += [{**item, "at": float(item["at"]) + start} for item in heard.get("sounds") or [] if "at" in item]
    for item in heard.get("loops") or []:
        keys = [[float(key[0]) + start, *key[1:]] for key in item.get("keys") or [] if len(key) >= 4]
        if keys:   # it stops with its take
            whole["loops"].append({**item, "keys": [*keys, [max(end, keys[-1][0]) + 0.03, 0.0, 0.0, keys[-1][3]]]})
    _write_json(reel / "sounds.json", whole)


def _fingerprint(template: dict) -> str:
    slim = {key: value for key, value in (template or {}).items() if key != "updated_at"}
    return hashlib.sha256(json.dumps(slim, sort_keys=True, default=str).encode("utf-8")).hexdigest()


def _money(value: float) -> str:
    return f"${value:.2f}" if value >= 0.01 or value <= 0 else "less than 1 cent"


# A service that answered has worked for its money, also when the answer is of no use.
_BILLED = re.compile(r"unreachable|whole token allowance|declined this request|empty completion"
                     r"|invalid JSON|poll HTTP")


def _lost_cost(exc: Exception | None, most: float) -> float:
    """What a call without a usable answer has cost. ``most`` was put aside for it.

    Only a call that was turned away at the door is free. When nobody says what the
    others cost, the full amount counts: the limit must never be passed unseen.
    """
    known = getattr(exc, "cost_usd", None)
    if known is not None:
        return float(known)
    return most if _BILLED.search(str(exc or "")) or "HTTP 5" in str(exc or "") else 0.0


def _word(number: int) -> str:
    words = ("none", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten")
    return words[number] if 0 <= number < len(words) else str(number)


def _times(number: int) -> str:
    return "twice" if number == 2 else f"{_word(number)} times"


def _tries(tries: dict[str, int], problem: dict) -> int:
    """How often the coder has worked on this problem, on all of it."""
    return min(tries.get(part, 0) for part in agents.parts(problem))


def _spoken(name: str) -> str:
    """"way_finding" -> "way finding"."""
    return name.replace("_", " ")


def _listed(names: list[str], limit: int = 6) -> str:
    names = [str(name) for name in names if name]
    if len(names) > limit:
        names = names[:limit] + [f"{len(names) - limit} more"]
    return ", ".join(names[:-1]) + " and " + names[-1] if len(names) > 1 else "".join(names)


def _with_writer(store: Any, writer: dict | None) -> Any:
    """The provider store as this one game sees it: its own writer in the coder's place.

    The copy shares keys, prices and the ledger with the original. Because the
    store asks itself for the routes, everybody who gets the copy (the coder's
    calls, their settings, the budget, the plan of the project) sees the same choice.
    """
    provider, model = (str((writer or {}).get(key) or "") for key in ("provider", "model"))
    if not provider or not model:
        return store
    import model_catalog

    routes = store.get_routes()
    saved = routes.get("coder") or {}
    same = next((route for route in (saved, *routes.values())
                 if route.get("provider") == provider and route.get("model") == model), None)
    if same is None:  # the same model somewhere else keeps its strength, nothing more
        effort = (saved.get("options") or {}).get("effort") if saved.get("model") == model else None
        same = {"options": {"effort": effort} if effort else {}}
    routes["coder"] = {**same, "provider": provider, "model": model, "approved": True, "fallback": [],
                       "mode": model_catalog.billing_mode(provider, same.get("mode"), model)}
    chosen = copy.copy(store)
    chosen.get_routes = lambda: deepcopy(routes)
    return chosen


def _new_doc(session_id: str, cap_usd: float | None, change: str | None, *, project_id: str = "",
             build: int = 1, results: dict | None = None) -> dict:
    return {
        "schema": SCHEMA, "session_id": session_id, "project_id": project_id or None,
        "build": build, "change": change, "status": "running",
        "steps": [{"key": key, "label": label, "state": "later", "note": ""}
                  for key, label, _share in STEPS],
        "percent": 0, "now": "Getting ready", "started_at": utcnow(), "finished_at": None,
        "limit_usd": cap_usd or 0.0, "spent_before_usd": 0.0, "cost_usd": 0.0,
        "results": results or {}, "works": [], "problems": [], "asked": [],
        "data": {"jobs": [], "lost": []},
    }


def _public(doc: dict) -> dict:
    """What the chat needs to know of a build."""
    keep = ("status", "steps", "percent", "now", "started_at", "finished_at", "cost_usd",
            "limit_usd", "results", "works", "problems", "asked", "build", "change")
    done = doc.get("status") == "done"
    missing, why = _left_out(doc) if done else ([], None)
    found = ((doc.get("data") or {}).get("review") or {}).get("problems") or [] if done else []
    return {**{key: deepcopy(doc.get(key)) for key in keep},
            "left_out": [job["title"] for job in missing], "left_out_why": why,
            "to_fix": [item["what"] for item in found if item["bad"] >= 2 and not item.get("no_code")]}


def _left_out(doc: dict) -> tuple[list[dict], str | None]:
    """The parts that are not in the game, and why: "money", "time", "no_answer" or "failed"."""
    data = doc.get("data") or {}
    open_now = [job for job in data.get("jobs") or [] if job.get("state") != "done"]
    known = {job["title"] for job in open_now} | set(data.get("built_parts") or [])
    before = [job for job in data.get("left_out") or []
              if job.get("state") != "done" and job["title"] not in known]
    why = ("money" if data.get("out_of_money") else "no_answer" if data.get("coder_gone")
           else "time" if data.get("out_of_time") else "failed")
    if not open_now:
        why = data.get("left_out_why") or "failed"
    return open_now + before, why if open_now or before else None


# ---------------------------------------------------------------------------
# One build
# ---------------------------------------------------------------------------

class _Run:
    def __init__(self, session_id: str, deps: Deps, *, cap_usd: float | None,
                 change: str | None):
        self.session_id = session_id
        self.deps = deps
        self.cap_usd = cap_usd          # None: go on with the limit there was
        self.change = change
        self.thread: threading.Thread | None = None
        self.turn: Any = _one_at_a_time
        self._my_turn = False
        self._stop = threading.Event()
        self._back = False               # the player took a stop back
        self._over = False
        self._lock = threading.RLock()
        self._began = time.monotonic()
        self.session: dict = {}
        self.project_id = ""
        self.folder: Path | None = None  # <project>/autobuild
        self._early_log: list[str] = []
        self._part = 0.0                 # how far the step of the moment is, 0 to 1
        self._writer_seen = False        # the Claude plan answered during this pass
        self._only_thought = 0           # paid answers in a row without a single line of code
        self._counted: tuple[dict | None, dict | None] | None = None        # what the game said of itself while the last part was photographed,
                                                                            # and whether it showed nothing but one colour
        self._put_aside: dict[str, float] = {}   # calls that run right now, and what they may cost
        self.doc = _new_doc(session_id, cap_usd, change)

    # -- life of the run ---------------------------------------------------
    def ask_to_stop(self) -> None:
        self._back = False
        self._stop.set()
        with self._lock:
            if self.doc["status"] in GOING:
                self.doc["now"] = "Stopping. This takes a moment"

    def go_on(self) -> bool:
        """Take back a stop. False when this run is already over."""
        with self._lock:
            if self._over:
                return False
            if self._stop.is_set():
                self._back = True
            return True

    def _called_back(self) -> bool:
        """The stop was taken back, so this is no real end."""
        return self._back

    def _goes_again(self) -> bool:
        """Asked once at the very end of a pass; after a no this run is over."""
        with self._lock:
            again, self._back = self._back, False
            if again:
                self._stop.clear()
                self.cap_usd = self.change = None
            else:
                self._over = True
            return again

    def _shown(self, shown: dict) -> None:
        """Called with every new summary; a build in its own process passes it on."""

    def main(self) -> None:
        while True:
            try:
                self._pass()
            except Exception:  # noqa: BLE001 - the last net: the player must hear something
                self.log("the run ended unexpectedly\n" + traceback.format_exc())
                self._safely(self._end_badly, "Something went wrong inside DEX, so the build "
                             "stopped. What was finished is safe. Press Keep building and I'll "
                             "go on from there.")
            if not self._goes_again():
                break
        with _guard:
            if _live.get(self.session_id) is self:
                del _live[self.session_id]

    def _pass(self) -> None:
        self._began = time.monotonic()
        self._writer_seen = False
        self._only_thought = 0
        self._put_aside.clear()
        self._open()
        try:
            self._take_turn()
            self._steps()
        except _Stopped:
            self._end_stopped()
        except _GiveUp as exc:
            if self._stop.is_set():  # what broke was only what the stop ended
                self._end_stopped()
            elif exc.pause:
                self._end_paused(str(exc))
            else:
                self._end_badly(str(exc), decide=exc.decide)
        finally:
            self._give_turn()

    def _take_turn(self) -> None:
        """One build at a time on this PC."""
        said = False
        while not self.turn.acquire(timeout=0.5):
            self._check_stop()
            if not said:
                said = True
                self._rest("Waiting for another build to finish")
        self._my_turn = True
        self._go_on()

    def _give_turn(self) -> None:
        if self._my_turn:
            self._my_turn = False
            self.turn.release()

    def _rest(self, why: str) -> None:
        with self._lock:
            self.doc["status"] = "waiting"
        self.touch(now=why)

    def _go_on(self) -> None:
        if self.doc["status"] == "waiting":
            with self._lock:
                self.doc["status"] = "running"
            self.touch(now="Going on")

    def _steps(self) -> None:
        for key, _label, _share in STEPS:
            step = self.step(key)
            if step["state"] in FINISHED:
                continue
            self._check_stop()
            step.update(state="now", note="")
            self._part = 0.0
            self.log(f"== {key}")
            try:
                note = getattr(self, "_do_" + key)()
                if step["state"] == "now":
                    step["state"] = "done"
                step["note"] = note or step["note"]
            except (_Stopped, _GiveUp):
                step["state"] = "later"
                raise
            except Exception:  # noqa: BLE001 - one broken step is not the end
                self.log(f"{key} failed\n" + traceback.format_exc())
                if self._stop.is_set():  # it broke because the stop ended its programs
                    step["state"] = "later"
                    raise _Stopped() from None
                step["state"] = "failed"
                if key == "setup":
                    raise _GiveUp("I couldn't set up the project for your game, so nothing was "
                                  "built. Your template is safe. Press Keep building and I'll "
                                  "try again.") from None
                step["note"] = _TROUBLE.get(key, "")
            self.touch()
        if self.doc["status"] == "running":
            raise _GiveUp("The game was written, but I couldn't finish packing it. Everything is "
                          "safe. Press Keep building and I'll try that again.")

    # -- state -------------------------------------------------------------
    @property
    def data(self) -> dict:
        return self.doc["data"]

    def step(self, key: str) -> dict:
        return next(item for item in self.doc["steps"] if item["key"] == key)

    def _open(self) -> None:
        """Load the chat and decide: go on with an earlier build, or begin."""
        self.session = self.deps.load(self.session_id)
        self.project_id = str(self.session.get("project_id") or "")
        old = None
        if self.project_id:
            try:
                project = self.deps.store().get_project(self.project_id)
                self.folder = Path(project["directory"]) / "autobuild"
                old = _read_json(self.folder / "run.json")
            except KeyError:
                self.log(f"project {self.project_id} is gone; making a new one")
                self.project_id = ""
        shown = self.session.get("run") if isinstance(self.session.get("run"), dict) else {}
        if self.cap_usd is None and not old:
            # Cut off before there was a project: begin again as it was asked.
            allowed = (self.session.get("allowance") or {}).get("build_cap_usd")
            self.cap_usd = float((shown.get("limit_usd") if shown else allowed) or 0)
            self.change = shown.get("change") or None
        same = old and old.get("data", {}).get("fingerprint") == _fingerprint(
            self.session.get("template") or {})
        missing, why = _left_out(old or {})
        open_parts = [job for job in (old or {}).get("data", {}).get("jobs") or []
                      if job["state"] != "done"]
        unfinished = old and (old.get("status") != "done" or open_parts)
        goes_on = old and (self.cap_usd is None or (
            unfinished and same and self.change in (None, old.get("change"))))
        with self._lock:
            if goes_on:
                self.doc = self._reopen(old)
            else:
                old = old or {}
                was = old.get("data") or {}
                self.doc = _new_doc(self.session_id, self.cap_usd, self.change,
                                    project_id=self.project_id, build=int(old.get("build") or 0) + 1,
                                    results=old.get("results"))
                # A change that broke off says nothing about the game as it still is.
                broke_off = old.get("status") != "done" and was.get("before")
                review = {} if broke_off else was.get("review") or {}
                if old.get("change") and self.change:  # parts of a change are not parts of the game
                    missing = [job for job in missing if job not in open_parts]
                self.data.update(
                    before=bool((old.get("results") or {}).get("game_zip")),
                    before_works=(was.get("before_works") if broke_off else old.get("works")) or [],
                    before_problems=(was.get("before_problems") if broke_off
                                     else old.get("problems")) or [],
                    before_asked=(was.get("before_asked") if broke_off else old.get("asked")) or [],
                    before_rows=review.get("rows") or was.get("before_rows") or [],
                    before_serious=[item for item in review["problems"] if item["bad"] >= 2] if review.get("problems")
                    else [] if review else was.get("before_serious") or [],
                    before_measured=review.get("measured") or was.get("before_measured") or [],
                    before_own_tests=review.get("own_tests") or was.get("before_own_tests"),
                    left_out=missing if self.change else [], left_out_why=why if self.change else None,
                    built_parts=was.get("built_parts") or [], in_game=was.get("in_game"),
                    shot=int(was.get("shot") or 0), package=was.get("package"), exe=was.get("exe"),
                    stale=was.get("stale", False), flags=was.get("flags") or "", lines_due=owner_notes.still_due(was),
                    notes=owner_notes.of_before(was, self.session.get("messages") or []))
                if missing and same and not self.change:
                    # "Build the rest" after a later change: the plan for these parts is there.
                    self.data["jobs"] = [{**job, "state": "later", "problem": ""} for job in missing]
                if self.project_id:
                    self.doc["spent_before_usd"] = self._total_spent()
            coder = self.data.get("coder") or {}
            writer = self.session.get("writer") or coder
            if any(coder.get(key) != writer.get(key) for key in ("provider", "model")):
                self._state(self.doc, "setup", "later")  # another writer goes into the plan too
        self._undo_half_written()
        if not goes_on or self.step("code")["state"] not in FINISHED:
            self._go_back("something new is built now")    # on the version that was judged, not on one nobody has looked at
        self._close_open_money(self.data if goes_on else (old or {}).get("data") or {})
        self.log(f"build {self.doc['build']} {'goes on' if goes_on else 'begins'}, "
                 f"limit ${self.doc['limit_usd']:.2f}"
                 + (f", change: {self.doc['change']}" if self.doc["change"] else ""))

        def begin(session: dict) -> None:
            session["stage"] = "building"
            session.pop("order", None)  # it is in good hands now
        self._chat(begin)
        self.touch(now="Getting ready")

    def _reopen(self, old: dict) -> dict:
        doc = deepcopy(old)
        self.change = doc.get("change")
        doc.update(status="running", finished_at=None, percent=0)
        if self.cap_usd is not None:
            doc["started_at"] = utcnow() if old.get("status") == "done" else doc["started_at"]
            doc["data"]["cost_so_far"] = round(
                float(doc["data"].get("cost_so_far") or 0) + float(doc.get("cost_usd") or 0), 4)
            doc["spent_before_usd"] = self._total_spent()
            doc["limit_usd"] = self.cap_usd
            self._state(doc, "setup", "later")  # the new limit has to be written down
        again = False
        for job in doc["data"].get("jobs") or []:
            if job["state"] != "done":
                job.update(state="later", problem="")
                again = True
        if again:
            for made in ("best_play", "films"):  # the game will be another one
                doc["data"].pop(made, None)
        doc["data"].update(lost=[], out_of_money=False, coder_gone=False, out_of_time=False)
        order = [key for key, _label, _share in STEPS]
        for step in doc["steps"]:
            late = order.index(step["key"]) > order.index("code")
            if step["state"] not in ("done", "later") or (
                    again and (step["key"] == "code" or late)):
                step.update(state="later", note="")
        if old.get("status") == "done":  # nothing was open: pack and film once more
            for key in ("film", "finish"):
                self._state(doc, key, "later")
        return doc

    @staticmethod
    def _state(doc: dict, key: str, state: str) -> None:
        next(item for item in doc["steps"] if item["key"] == key)["state"] = state

    def public(self) -> dict:
        with self._lock:
            return _public(self.doc)

    def _mark(self) -> str:
        """Changes only when the build really got somewhere."""
        with self._lock:
            return "{}.{}.{}".format(
                self.doc["build"], sum(step["state"] in FINISHED for step in self.doc["steps"]),
                sum(job["state"] in FINISHED for job in self.data.get("jobs") or []))

    def _percent(self) -> int:
        total = 0.0
        for key, _label, share in STEPS:
            state = self.step(key)["state"]
            if state in FINISHED:
                total += share
            elif state == "now":
                jobs = self.data.get("jobs") or []
                part = (sum(job["state"] in FINISHED for job in jobs) / len(jobs)
                        if key == "code" and jobs else self._part)
                total += share * part
        return min(99, round(total))

    def touch(self, *, now: str | None = None, note: str | None = None,
              part: float | None = None) -> None:
        """Save where the build is and let the chat see it. ``part``: how much of this step."""
        with self._lock:
            if part is not None:
                self._part = part
            if now is not None and not self._stop.is_set():
                self.doc["now"] = now
            if note is not None:
                current = next((s for s in self.doc["steps"] if s["state"] == "now"), None)
                if current:
                    current["note"] = note
            if self.project_id:
                try:
                    # What a running call may cost counts for the limit, but nobody has spent it yet.
                    self.doc["cost_usd"] = round(max(0.0, self._total_spent() - self.doc["spent_before_usd"]
                                                     - sum(self._put_aside.values())), 4)
                except Exception:  # noqa: BLE001 - a busy database is no reason to stop
                    self.log("the ledger could not be read")
            if self.doc["status"] in GOING:
                self.doc["percent"] = max(self.doc["percent"], self._percent())
            if self.folder:
                try:
                    _write_json(self.folder / "run.json", self.doc)
                except (OSError, AutobuildError) as exc:
                    self.log(f"run.json: {exc}")
            shown = self.public()
        self._shown(shown)

        def put(session: dict) -> None:
            session["run"] = shown
        self._chat(put)

    def _chat(self, change: Callable[[dict], Any]) -> None:
        def apply(session: dict) -> dict:
            change(session)
            return session
        try:
            self.session = self.deps.update(self.session_id, apply) or self.session
        except Exception:  # noqa: BLE001 - the build is worth more than one chat line
            self.log("the chat could not be written\n" + traceback.format_exc())

    def tell(self, text: str, *, kind: str = "progress", **extra: Any) -> None:
        """One line in the chat."""
        message = {"id": "m-" + uuid.uuid4().hex[:8], "role": "assistant", "kind": kind,
                   "text": text, "at": utcnow(), **extra}
        if kind == "progress":
            message.setdefault("status", "now" if self.doc["status"] in GOING else "done")
        self.log(f"chat ({kind}): {text}")
        self._chat(lambda session: session.setdefault("messages", []).append(message))

    def tell_once(self, topic: str, text: str) -> None:
        """The same, but not said again when a new process begins this step once more."""
        told = self.data.setdefault("told", {})
        if told.get(topic) == text:
            self.log(f"already said: {text}")
            return
        told[topic] = text
        self.tell(text)
        self.touch()

    @property
    def _heard(self) -> dict:
        """What the owner has been told about this game: see owner_notes."""
        if not isinstance(self.data.get("notes"), dict):
            self.data["notes"] = owner_notes.of_before(self.data, self.session.get("messages") or [])
        return self.data["notes"]

    def log(self, text: str) -> None:
        line = f"{utcnow()} {text}\n"
        if not self.folder:  # perhaps there never will be one, so the chat keeps it as well
            self._early_log.append(line)
            try:
                self.deps.note(self.session_id, f"build: {text}")
            except Exception:  # noqa: BLE001 - a log line is never worth a build
                pass
            return
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            with (self.folder / "log.txt").open("a", encoding="utf-8") as handle:
                handle.write("".join(self._early_log) + line)
            self._early_log.clear()
        except OSError:
            pass

    def _check_stop(self) -> None:
        if self._stop.is_set():
            raise _Stopped()

    def _pause(self, seconds: float) -> None:
        if self._stop.wait(seconds):
            raise _Stopped()

    def _safely(self, fn: Callable, *args: Any, **kwargs: Any) -> Any:
        """Run something that may fail without taking the build with it."""
        try:
            return fn(*args, **kwargs)
        except (_Stopped, _GiveUp):
            raise
        except Exception as exc:  # noqa: BLE001
            detail = str(getattr(exc, "detail", "") or "")  # the film desk keeps the reason there
            self.log(f"{getattr(fn, '__name__', fn)} failed\n" + traceback.format_exc()
                     + (f"detail: {detail}\n" if detail else ""))
            return None

    def _providers(self) -> Any:
        return _with_writer(self.deps.providers(), self.session.get("writer"))

    # -- money ---------------------------------------------------------------
    def _total_spent(self) -> float:
        return float(self.deps.providers().spend_summary(self.project_id).get("total") or 0)

    def _room(self) -> float:
        return self.doc["limit_usd"] - max(
            0.0, self._total_spent() - self.doc["spent_before_usd"])

    def _project(self) -> dict:
        return self.deps.store().get_project(self.project_id)

    def _reserve(self, role: str, category: str, cost: float, note: str, *,
                 provider: str, model: str) -> str:
        job_id = f"BUILD-{self.doc['build']}-{role}-{uuid.uuid4().hex[:8]}"
        self._providers().reserve(
            self._project().get("blueprint") or {}, project_id=self.project_id, job_id=job_id,
            role=role, category=category, estimated_cost=cost, note=note,
            provider_override=provider, model_override=model)
        self._put_aside[job_id] = cost
        return job_id

    def _settle(self, job_id: str, actual: float, **kwargs: Any) -> None:
        self._providers().settle(self.project_id, job_id, actual, **kwargs)
        self._put_aside.pop(job_id, None)

    def _close_open_money(self, data: dict) -> None:
        """The last process ended in the middle of a test. What Jev had cost by then is in the record of that test;
        when it is not, all that was set aside counts."""
        aside = data.pop("jev_money", None)
        if not aside or not self.project_id:
            return
        record = self._safely(self.deps.last_play, self.project_dir) or {}
        spent = self._jev_cost(record) if record.get("run_id") != aside.get("was") else 0.0
        self._safely(self._settle, aside["job"], round(float(aside.get("spent") or 0) + spent, 6) or JEV_RESERVE_USD,
                     note="test player, broken off")

    @staticmethod
    def _jev_cost(record: dict | None) -> float:
        record = record or {}
        part = record.get("jev") if isinstance(record.get("jev"), dict) else {}
        return quality._number(part.get("cost_usd")) or sum(
            quality._number(item.get("cost_usd")) for item in record.get("actions") or [] if isinstance(item, dict))

    # -- asking an AI ----------------------------------------------------------
    def _who(self, role: str) -> list[dict]:
        """Who can answer, best first: the AI of this chat, then the one from the settings.

        When the player's Claude plan writes the game it also helps here, because it
        sees pictures; behind it only what is free, never something that is billed.
        """
        store = self._providers()
        routes = store.get_routes()
        plan = self._on_plan()
        wanted = [(routes["coder"], True)] if plan else []
        if role in EYES:
            wanted.append((routes.get("vision_critic") or {}, True))
        chosen = {"provider": self.session.get("provider"), "model": self.session.get("model")}
        if chosen["provider"] and chosen["model"]:
            match = next((route for route in routes.values()
                          if route.get("provider") == chosen["provider"]
                          and route.get("model") == chosen["model"]), {})
            wanted.append(({**match, **chosen}, False))
        coder = routes.get("coder") or {}
        if role in EYES and coder.get("provider") in SEEING and (
                coder.get("mode") != "paid" or self._room() > self.doc["limit_usd"] / 4):
            # Better one careful look from the coder's AI than a verdict without eyes.
            wanted.append((coder, True))
        wanted.append((routes.get("planner") or {}, False))
        import model_catalog

        out, seen = [], set()
        for route, sees in wanted:
            key = (route.get("provider"), route.get("model"))
            mode = model_catalog.billing_mode(key[0], route.get("mode"), key[1])
            if not all(key) or key in seen or route.get("approved") is False or (
                    plan and mode == "paid"):
                continue
            seen.add(key)
            if store.is_configured(key[0]):
                out.append({"provider": key[0], "model": key[1], "mode": mode,
                            "options": route.get("options") or {},
                            "sees": sees or key[0] in SEEING})
        return out

    @staticmethod
    def _price(who: dict, chars: int, images: int, max_tokens: int) -> float | None:
        """The most one answer can cost, or None when nobody knows."""
        if who["mode"] != "paid":
            return 0.0
        import model_catalog
        import providers

        room = (providers.ANTHROPIC_EFFORT_ROOM[who["options"].get("effort") or "medium"][0]
                if who["provider"] == "anthropic" else 0)
        usage = {"input_tokens": chars // 2 + images * providers.IMAGE_TOKENS,
                 "output_tokens": max_tokens + room}
        cost = model_catalog.text_cost(who["provider"], who["model"], usage,
                                       who["options"].get("speed") or "standard")
        cost = providers.cost_usd(usage, "paid") if cost is None else cost
        return cost if cost > 0 else None

    def _answer(self, role: str, who: dict, messages: list[dict], max_tokens: int) -> str:
        cheap = {"effort": "low"} if role == "picture_judge" else {}
        import providers

        chars = images = 0
        for message in messages:
            content = message["content"]
            for part in content if isinstance(content, list) else [{"type": "text", "text": content}]:
                if part.get("type") == "text":
                    chars += len(part.get("text") or "")
                else:
                    images += 1
        if who["mode"] != "paid":  # free models think out loud before they answer
            max_tokens = min(16_000, max_tokens * 3)
        cost = self._price(who, chars, images, max_tokens)
        if cost is None:
            raise providers.ProviderError("DEX does not know the price, so the limit cannot be kept")
        job_id = self._reserve(role, "text", cost, "build helper", provider=who["provider"],
                               model=who["model"]) if cost else None
        try:
            done = self._unless_stopped(lambda: self._providers().complete(
                role, messages, max_tokens=max_tokens, temperature=0.3, timeout=300.0,
                provider=who["provider"], model=who["model"], **cheap))
        except providers.ProviderError as exc:
            if job_id:
                self._settle(job_id, _lost_cost(exc, cost), status="failed", note=str(exc)[:200])
            raise
        actual = done.get("cost_usd")
        if actual and not job_id:  # the player's extra credits paid for an answer of the plan
            job_id = self._reserve(role, "text", 0.0, "build helper", provider=who["provider"], model=who["model"])
        if job_id:
            self._settle(job_id, float(cost if actual is None else actual), note="build helper")
        return str(done.get("text") or "")

    def ask(self, role: str, make: Callable[[dict], list[dict]], parse: Callable[[str], Any], *,
            max_tokens: int = 6000, worth_waiting: bool = True, once: bool = False) -> Any:
        """Ask a helper, repair once, then try the next AI. None when nobody could.

        When only the break of the Claude plan is in the way and the answer is
        ``worth_waiting`` for, the build takes that break too. ``once``: a small question that comes with every part. One answer
        is all it may cost, also when that answer is of no use, and nobody waits for an AI that is busy.
        """
        import providers

        while True:
            limit = ""
            for who in sorted(self._who(role), key=lambda who: once and who["mode"] == "paid"):
                for last in (False, True):
                    try:
                        answer = self._ask_one(role, who, make(who), parse, max_tokens, once)
                        self._answered(who["provider"])
                        return answer
                    except (_Stopped, _GiveUp):
                        raise
                    except _NoUse:
                        return None
                    except Exception as exc:  # noqa: BLE001 - wait a little, or ask the next one
                        self._check_stop()
                        self.log(f"{role} {who['provider']} / {who['model']}: {type(exc).__name__}: {exc}")
                        kind = (agents.trouble(who["provider"], str(exc))
                                if isinstance(exc, providers.ProviderError) else "")
                        if kind == "limit":
                            limit = str(exc)
                        if kind == "sign_in" and self._on_plan() \
                                and self.step("code")["state"] not in FINISHED:
                            if self._signed_out(str(exc)):
                                # The same plan has to write the game, so say it now.
                                raise _GiveUp(_plan_words(str(exc)), pause=True) from None
                            kind = "busy"
                        if last or once or kind != "busy":
                            break
                        self._pause(self.deps.service_waits[0])
            if not (limit and worth_waiting):
                return None
            self._wait_for_plan(limit)

    def _unless_stopped(self, call: Callable[[], Any]) -> Any:
        """Wait for a service, but not a moment longer than the player wants to."""
        import providers

        box: dict[str, Any] = {}
        ready = threading.Event()

        def work() -> None:
            try:
                box["answer"] = call()
            except BaseException as exc:  # noqa: BLE001 - handed over to the one who waits
                box["error"] = exc
            ready.set()

        threading.Thread(target=work, name="autobuild-ask", daemon=True).start()
        while not ready.wait(0.2):
            if self._stop.is_set():
                # Nobody waits for this answer any more, but it may still be billed.
                raise providers.ProviderError("provider unreachable: stopped by the player")
        if "error" in box:
            raise box["error"]
        return box["answer"]

    # -- the Claude plan -----------------------------------------------------------
    def _on_plan(self) -> bool:
        """Is the game written on the player's Claude plan?"""
        route = self._providers().get_routes().get("coder") or {}
        return route.get("provider") == "claude-cli" or (
            self.data.get("coder") or {}).get("provider") == "claude-cli"

    def _signed_out(self, text: str) -> bool:
        """Is it true that nobody is signed in to the plan?

        On a busy PC the Claude program needs too long to say who is signed in, and
        that sounds the same. So it is asked again, and a slow answer does not count.
        """
        if "not signed in" not in text:
            return True
        for seconds in (0, *self.deps.service_waits[:2]):
            self._pause(seconds)
            began = time.monotonic()
            problem = self.deps.plan_problem()
            self._check_stop()
            if not problem or agents.trouble("claude-cli", problem) != "sign_in":
                self.log("the plan is signed in after all; the PC was only slow")
                return False
            if "not signed in" not in problem or time.monotonic() - began < SLOW_ANSWER:
                return True
        return True

    def _answered(self, provider: str | None) -> None:
        if provider == "claude-cli":
            self._writer_seen = True
            self.data.pop("resting_since", None)

    def _wait_for_plan(self, text: str) -> None:
        """The plan is used up for now: keep everything, rest, and go on by itself."""
        now = datetime.now(timezone.utc)
        since = self.data.get("resting_since")
        if not since:
            self.data["resting_since"] = now.isoformat()
        left = PLAN_PATIENCE - (now - datetime.fromisoformat(since)).total_seconds() \
            if since else PLAN_PATIENCE
        seconds, until = self.deps.plan_break(text)
        self.log(f"the plan is used up; going on in {seconds:.0f} s: {text[:300]}")
        here = until or datetime.now().astimezone()
        words = agents.clock_words(until, datetime.now(here.tzinfo)) if until else ""
        extra = (" Going on now would use your extra credits, and those cost real money."
                 if "extra credits" in text else "")
        if seconds > left:
            self.data.pop("resting_since", None)
            raise _GiveUp(
                "Your Claude plan has reached its limit"
                + (f" and only comes back at about {words}" if words else
                   " and hasn't come back for a whole day")
                + f". That is too long to wait, so I've paused the build.{extra} Everything that was finished "
                  "is safe. Press Keep building when your plan is back and I'll go on from here.",
                pause=True)
        said = f"Your Claude plan needs a break until about {words}. I go on by myself then." if words \
            else ("Your Claude plan has reached its limit for now. I look every "
                  f"{round(PLAN_WAIT / 60)} minutes and go on by myself.")
        said += extra
        was = self.doc["now"]
        self._give_turn()
        self._rest(said)
        if not since:
            self.tell(said + " Nothing is lost, and you don't have to do anything.")
        began = time.monotonic()
        try:
            self._pause(seconds)
            self._take_turn()
        finally:
            self._began += time.monotonic() - began  # a break is not working time
        self.touch(now=was)

    def _ask_one(self, role: str, who: dict, chat: list[dict], parse: Callable[[str], Any],
                 max_tokens: int, once: bool = False) -> Any:
        """One AI, with one chance to correct a reply that can't be used."""
        text = self._answer(role, who, chat, max_tokens)
        try:
            return parse(text)
        except ValueError as exc:
            self.log(f"{role} reply from {who['model']} not usable: {exc}\n{text[:4000]}")
            self._check_stop()
            if once:
                raise _NoUse from None
            chat = chat + [
                {"role": "assistant", "content": text[:12000] or "(empty)"},
                {"role": "user", "content": f"That reply cannot be used: {exc}. Send the whole "
                 "reply again as one correct JSON object, nothing around it."}]
        return parse(self._answer(role, who, chat, max_tokens))

    # -- 1 setup ----------------------------------------------------------------
    def _do_setup(self) -> str:
        self.touch(now="Setting up your game")
        kit = self.deps.template()
        if not self.data.get("template"):
            self.data["template"] = deepcopy(self.session.get("template") or {})
            self.data["fingerprint"] = _fingerprint(self.data["template"])
        template = self.template
        engine = str((template.get("tech") or {}).get("engine") or "bevy").lower()
        self.data["engine"] = engine
        if engine not in FULL_ENGINES:
            name = engine.capitalize()
            raise _GiveUp(f"DEX can't write a whole game in {name} by itself yet, so I haven't "
                          "started and nothing was spent. Tell me \"use Bevy\" and I'll build the "
                          "same game there.", decide=True)
        self._check_coder()

        liked = self._liked_pictures()
        picture = f"docs/pictures/{liked[0].name}" if liked else None
        blueprint = self._blueprint(None, picture)
        store = self.deps.store()
        if self.project_id:
            store.save_revision(self.project_id, blueprint)
        else:
            name = (template.get("idea") or {}).get("name") or "My game"
            project = store.create_project(name, blueprint)
            self.project_id = self.doc["project_id"] = project["id"]
            self.folder = Path(project["directory"]) / "autobuild"

            def remember(session: dict) -> None:
                session["project_id"] = project["id"]
            self._chat(remember)
        self._approve()
        self._write_documents(kit, liked)
        return ""

    @property
    def template(self) -> dict:
        return self.data.get("template") or {}

    @property
    def engine(self) -> str:
        return self.data.get("engine") or "bevy"

    @property
    def project_dir(self) -> Path:
        assert self.folder is not None
        return self.folder.parent

    def _look_up_coder(self) -> dict:
        """The settings, or the player's choice, may have changed since the build was stopped."""
        route = self.deps.coder_route(self._providers())
        self.data["coder"] = {key: route.get(key) for key in ("provider", "model", "mode")}
        return route

    def _check_coder(self) -> None:
        """Say it now when the code cannot be written, before anything is spent."""
        route = self._look_up_coder()
        self._check_plan(route)
        if not route.get("ready") or not route.get("model") or not route.get("approved", True):
            raise _GiveUp("The AI that writes the code isn't connected, so I can't build the game "
                          "yet. Nothing was spent. Connect it under Studio settings, then press "
                          "Keep building.")
        if route.get("mode") == "paid":
            import coder

            try:
                price = self.deps.coder_price(route)
            except coder.CoderError:
                raise _GiveUp(_NO_PRICE, pause=True) from None
            if self.doc["limit_usd"] < price:
                needed = max(3, round(price * 5))
                raise _GiveUp(f"The AI that writes the code can cost up to {_money(price)} for one "
                              f"try, and the limit is {_money(self.doc['limit_usd'])}. That is not "
                              "enough to begin, so nothing was spent. A limit of about "
                              f"${needed} or more gets a small game done.", decide=True)

    def _check_plan(self, route: dict) -> None:
        """The Claude program says "signed in" long after that stopped being true. Only a real
        question shows it, and it is better asked now than after the first long wait."""
        if route.get("provider") != "claude-cli" or self._writer_seen:
            return
        self.touch(now="Checking your Claude plan")
        problem = self.deps.plan_problem()
        self._check_stop()
        if problem:
            self.log(f"the plan was asked: {problem}")
            if agents.trouble("claude-cli", problem) == "sign_in" and self._signed_out(problem):
                raise _GiveUp(_plan_words(problem), pause=True)
        self._writer_seen = True

    def _blueprint(self, assets: list[dict] | None, picture: str | None = None) -> dict:
        base = self._project().get("blueprint") if self.project_id else None
        # The project's limit counts everything it ever spent, the player's only this build.
        cap = self.doc["limit_usd"]
        cap = round(self.doc["spent_before_usd"] + cap, 4) if cap > 0 else 0.0
        if picture is None and base:
            targets = (base.get("art") or {}).get("targets") or []
            picture = targets[0].get("path") if targets else None
        document = self.deps.template().to_blueprint(
            self.template, cast_assets=assets, cap_usd=cap,
            routes=self._providers().get_routes(), picture=picture, base=base)
        lacks = cast_fetch.lacks(cast_fetch.read_book(self._book)) if assets and self.folder else []
        if lacks:                               # the only things the code may build itself, see cast_lacks.of
            document["assets"]["x-not-found"] = lacks
        return document

    def _approve(self) -> None:
        """The player already approved the template; record it on the project."""
        def record() -> None:
            store = self.deps.store()
            revision = store.get_project(self.project_id)["revision"]
            store.run_audit(self.project_id, revision)
            store.approve_revision(self.project_id, revision, approved_by="Approved in the chat")
        self._safely(record)

    def _liked_pictures(self) -> list[Path]:
        """The pictures the player liked, main one first."""
        items = [item for item in self.session.get("pictures") or []
                 if item.get("liked") is True and item.get("status", "ready") == "ready"]
        order = list((self.template.get("look") or {}).get("pictures") or [])
        items.sort(key=lambda item: order.index(item["id"]) if item.get("id") in order else 99)
        paths = [self.deps.picture_path(self.session_id, item) for item in items]
        return [path for path in paths if path][:6]

    def _write_documents(self, kit: Any, liked: list[Path]) -> None:
        """Everything the build reads lives in the project from here on."""
        def put() -> None:
            pictures = self.project_dir / "docs" / "pictures"
            pictures.mkdir(parents=True, exist_ok=True)
            kept = []
            for path in liked:
                target = pictures / path.name
                shutil.copyfile(path, target)
                kept.append(str(target))
            self.data["pictures"] = kept
            # Whose each one is, for the first minute of the game (game_title).
            told = {str(item.get("file") or ""): item for item in self.session.get("pictures") or []}
            rows = [{"file": path.name, "title": str(told.get(path.name, {}).get("title") or ""),
                     "yours": told.get(path.name, {}).get("source") == "yours"} for path in liked]
            (pictures / "pictures.json").write_text(json.dumps(rows, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")
            text = kit.to_markdown(self.template, self.session.get("pictures") or [])
            (self.project_dir / "GAME_TEMPLATE.md").write_text(text, encoding="utf-8")
        self._safely(put)

    @property
    def pictures(self) -> list[Path]:
        return [Path(item) for item in self.data.get("pictures") or [] if Path(item).is_file()]

    # -- 2 models ------------------------------------------------------------
    def _do_models(self) -> str:
        self.touch(now="Looking for the right models")
        adapter, store = self.deps.adapter(self.engine), self.deps.store()
        assets = self._choose()
        assets = self._safely(self._keep_its_sounds, assets) or assets
        assets = self._safely(sound_audition.apply, self.project_dir, assets) or assets
        models = agents.model_lines(assets)
        fresh = assets != self.data.get("in_game") or not self._packed_exe()
        self.data["assets"] = assets
        missing = agents.missing_models(self.template, assets)
        self.data["missing_models"] = [cast_tell.name(item) for item in missing]
        other = {asset.get("x-role") for asset in assets if asset.get("x-other-look")}      # see cast_real
        self.data["other_look"] = [cast_tell.name(item) for item in (self.template.get("cast") or {}).get("items") or []
                                   if item.get("role") in other]
        if not fresh:
            return "The same models as before"
        if self.engine == "godot" and not models:
            raise _GiveUp("I found no ready model that fits this game, and the Godot engine can't "
                          "start without one. Nothing was spent. Tell me \"use Bevy\" and I'll "
                          "build the same game there.", decide=True)

        store.save_revision(self.project_id, self._blueprint(assets))
        self._approve()
        cast = [item for item in (self.template.get("cast") or {}).get("items") or []
                if item not in missing and not cast_people.unseen(item)]      # "you", when nobody is seen there
        self.data["differs"] = self._safely(cast_tell.sentences, cast, assets, most=12) or []
        # After the first build only what is new about them: a change is no reason to hear the whole list again.
        notes = self._heard
        first = not notes.get("models")
        cast, gone = owner_notes.new_cast(notes, cast, assets), owner_notes.new_names(notes, "missing", self.data["missing_models"])
        simpler = owner_notes.new_names(notes, "other_look", self.data["other_look"])
        too = owner_notes.new_names(notes, "brought", filter(None, [self.data.get("brought_too")]))
        if models:
            found = _listed([cast_tell.name(item) for item in cast])
            said = " ".join(filter(None, (
                f"I found {'' if first else 'new '}models for {found}." if found else "",
                " ".join(self._safely(cast_tell.sentences, cast, assets) or []),
                *too,
                f"For {_listed(gone)} there is no ready model, so the "
                "nearest thing I have stands in, or the game does without it." if gone else "",
                f"There is no realistic model for {_listed(simpler)} yet, so you get "
                "a simpler one." if simpler else "")))
            if said or first:
                self.tell_once("models", said or "I found models for your game.")
        if owner_notes.once(notes, "no_models", not models):
            self.tell_once("models", "I found no ready models that fit this game, so I'll put everything "
                           "together from simple shapes with a picture on them, such as stone or snow.")

        if owner_notes.once(notes, "no_sounds", bool(self._wants_sound() and not agents.sound_lines(assets))):
            self.tell_once("sounds", "I found no sounds for this game, so it stays silent for now.")

        self.touch(now="Bringing the models into the game", part=0.05)
        try:
            adapter.generate(store, self.project_id)
        except Exception:
            self.log("generate failed\n" + traceback.format_exc())
            raise _GiveUp("I couldn't prepare the game engine on this PC, so there is nothing to "
                          "build on. Your template is safe. Press Keep building and I'll try "
                          "again.") from None
        self._check_stop()
        came = True
        if assets:
            # Some models may be refused; the ones that made it are usable.
            brought = self._import_or_keep(adapter, store, assets)
            came = brought is not None
            self.data["flags"] = str((brought or {}).get("flags") or "")
            if self.data["flags"] and owner_notes.new_flags(self._heard, assets):
                self.tell_once("flags", self.data["flags"])
        self._check_stop()
        self.touch(now="Warming up the game engine" + (
            ". The first time this takes about 10 minutes" if self.engine == "bevy" else ""), part=0.35)
        try:
            self._build(adapter)
        except Exception:
            self.log("first build failed\n" + traceback.format_exc())
            if not self.data.get("built_parts"):
                raise _GiveUp("The game engine on this PC didn't manage to build even an empty "
                              "game, so I stopped before spending anything on code. Press Keep "
                              "building and I'll try again.") from None
        self.data["in_game"] = assets if came else None         # what never came in is brought in by the next build
        return f"{len(models)} kinds of models" if len(models) > 1 else ""

    def _import_or_keep(self, adapter: Any, store: Any, assets: list[dict]) -> dict | None:
        """The models into the game. A game that has some already keeps those when the new import loses one of them, as it does when the
        drive with the packs is not there. A model that is broken in itself and that the game's code never names holds nothing up: the
        others come in without it. None when nothing came in."""
        kept = self.folder / "kept-models"
        written = bool(self.data.get("built_parts")) and self.engine == "bevy"
        if written:
            self._safely(import_keep.keep, self.project_dir, kept)
        try:
            brought = adapter.import_assets(store, self.project_id) or {}
            lost = set(self._not_in(brought, assets)) & import_keep.roles(kept) if written else set()
            if gone := {role for role in lost & set(brought.get("unfit") or []) if not import_keep.named(self.project_dir, role)}:
                self.log(f"broken in themselves and never named by the game, so it goes on without them: {sorted(gone)}")
                lost -= gone
        except (_Stopped, _GiveUp):
            raise
        except Exception:  # noqa: BLE001 - the game that is there goes on
            self.log("import_assets failed\n" + traceback.format_exc())
            brought, lost = None, set()
        if lost:
            self.log(f"the import lost {sorted(lost)}: the models from before stay")
        if lost or brought is None:
            brought = None
            if written and self._safely(import_keep.put_back, self.project_dir, kept):
                self.tell("I couldn't read all of my models just now, so your game keeps the ones it has. Is the drive with the models "
                          "connected? The next change tries it again.")
        import_keep.drop(kept)
        return brought

    @staticmethod
    def _not_in(brought: dict, assets: list[dict]) -> list[str]:
        """The roles that an import could not bring in."""
        there = {str(model.get("role")) for model in brought.get("models") or []}
        return [str(asset["x-role"]) for asset in assets if asset.get("type") == "model" and there and str(asset.get("x-role")) not in there]

    def _find_assets(self) -> list[dict]:
        """Models and sounds. When something promised is not among them, it is looked for once more."""
        def missing(found: list[dict]) -> int:
            return len(agents.missing_models(self.template, found)) \
                + (self._wants_sound() and not agents.sound_lines(found))
        first = self._safely(self.deps.assets_for, self.template, self.engine) or []
        if not missing(first):
            return first
        self._check_stop()
        again = self._safely(self.deps.assets_for, self.template, self.engine) or []
        return again if missing(again) < missing(first) else first

    @property
    def _book(self) -> Path:
        """What was fetched for this game because its plan or a tester names it (cast_fetch). Every later build brings it in again."""
        assert self.folder is not None
        return self.folder / "fetched.json"

    def _choose(self) -> list[dict]:
        """The cast, what usually stands in such a place, and what the words of the places name one by one: that is compared once for each
        plan, before the first line of code, and what is missing comes from the shelf as well."""
        assets, book, plan = self._find_assets(), cast_fetch.read_book(self._book), cast_fetch.plan_of(self.template)
        written = bool(self.data.get("built_parts"))            # code names these models already
        first = self._safely(cast_look.unknown, self.template, assets) or []
        wanted = self._things_of_the_change() if self.change else []
        if self.engine != "bevy" or not wanted and (book.get("plan") == plan if book else written) or not self._safely(self.deps.can_fetch):
            return cast_fetch.apply(self._look_at(assets, first), book)
        self.touch(now="Reading what stands in your places")
        there = cast_fetch.apply(assets, book)
        asked = self._from_the_shelf(there, cast_fetch.ask_repair(self.template, there, wanted), cast_fetch.MOST_IN_A_REPAIR, faults=len(wanted), first=first) \
            if wanted else self._from_the_shelf(there, cast_fetch.ask(self.template, there), cast_fetch.MOST, first=first)
        if first:
            assets = self._find_assets() or assets
            there = cast_fetch.apply(assets, book)
        if asked is None:
            return there
        if written:
            asked[0]["drop"] = []
        more = self._safely(cast_fetch.settle, *asked, self.template, there, self.engine)
        if more is None:
            return there
        book = {**cast_fetch.together(book, more), "plan": plan}
        cast_fetch.write_book(self._book, book)
        self.log("fetched: " + json.dumps([[thing["role"], thing["as"], thing["got"]] for thing in more["things"]], ensure_ascii=False)[:4000]
                 + f", left out: {more['drop']}")
        assets = cast_fetch.apply(assets, book)
        self.data["brought_too"] = cast_fetch.for_owner(more)
        if wanted:
            self.data["brought"] = cast_fetch.for_code(more, assets, asked[0]["check"])
            for item in wanted:                 # when the test still finds it, whoever repairs it then knows what was done
                item["ways"] = [*(item.get("ways") or []), {"in": fault_places.MODELS, "did": cast_fetch.did(more) or "nothing was found"}][-4:]
        return assets

    def _things_of_the_change(self) -> list[dict]:
        """What a change says about things and people that stand in the game: the faults of "Try to fix it", or the owner's own words."""
        faults = [item for item in self._placed(self._to_repair()) if fault_places.MODELS in item["in"]]
        return faults or ([{"what": self.change, "fix": ""}] if not self._to_repair() and cast_fetch.names_things(self.change) else [])

    def _from_the_shelf(self, assets: list[dict], question: list[dict], most: int, *, faults: int = 0, first: list = ()) -> tuple[dict, dict, list[str]] | None:
        """Somebody reads what is missing, DEX looks for it, and the best of each is looked at on one sheet: (what is wanted, what was found,
        what suits each other best). None when nobody could say what is missing."""
        wishes = self.ask("planner", lambda _who: question, max_tokens=6000,
                          parse=lambda text: cast_fetch.parse(text, self.template, assets, most=most, faults=faults))
        if wishes is None:
            self._look_at(assets, first)
            return None
        self._check_stop()
        self.touch(now="Looking for more models")
        found = self._safely(cast_fetch.search, wishes, self.template, assets) or {}
        rows = self._safely(cast_fetch.rows, found, wishes, assets, first) or []
        seen = self._see(rows, cast_fetch.draw, lambda part: cast_fetch.look(rows, self.template, part), lambda text: cast_fetch.judge(text, rows)) or {}
        if seen:
            self._safely(cast_fetch.learn, seen["seen"])
        return wishes, found, seen.get("best") or []

    def _see(self, rows: list, draw: Callable, messages: Callable[[dict], list[dict]], parse: Callable[[str], Any]) -> Any:
        """One sheet with pictures of models, looked at once. What is seen is kept for every later game."""
        if not rows or not any(who.get("sees") for who in self._who("vision_critic")):
            return None
        self._check_stop()
        self.touch(now="Looking at the models")
        sheet = self._safely(draw, rows, self.folder / "models.png")

        def make(who: dict) -> list[dict]:
            part = self._safely(self.deps.image_part, who["provider"], sheet) if sheet and who.get("sees") else None
            if part is None:
                raise ValueError("this one sees no pictures")
            return messages(part)

        seen = self.ask("vision_critic", make, parse, max_tokens=4000, worth_waiting=False)
        if seen:
            self.log("looked at: " + json.dumps(seen, ensure_ascii=False)[:6000])
        return seen

    def _look_at(self, assets: list[dict], rows: list) -> list[dict]:
        """Things nobody can judge by their name are looked at once, all on one picture."""
        seen = self._see(rows, cast_look.draw, lambda part: cast_look.messages(rows, [part]), lambda text: cast_look.parse(text, rows))
        if not seen:
            return assets
        self._safely(cast_look.learn, seen)
        return self._find_assets() or assets

    def _bring_in(self, assets: list[dict]) -> list[str]:
        """Other models for a game that is written already. Returns the roles that did not make it."""
        adapter, store = self.deps.adapter(self.engine), self.deps.store()
        store.save_revision(self.project_id, self._blueprint(assets))
        self._approve()
        brought = adapter.import_assets(store, self.project_id) or {}
        self.data.update(assets=assets, in_game=assets, stale=True)
        return self._not_in(brought, assets)

    @property
    def _models_of_before(self) -> Path:
        """The finished models of the version before, as long as another one is on trial (import_keep)."""
        assert self.folder is not None
        return self.folder / "trial-models"

    def _fetch_for(self, faults: list[dict], trial: dict) -> dict:
        """What a tester misses or finds wrong comes from the shelf before anybody writes code, all of one place together.
        {"code": what the coder hears, "did": what was tried, "owner": a sentence}; the version before stays in the trial."""
        nothing = {"code": "", "did": "", "owner": ""}
        if not faults or self.engine != "bevy" or not self._safely(self.deps.can_fetch):
            return nothing
        assets, book = self.data.get("assets") or [], cast_fetch.read_book(self._book)
        asked = self._from_the_shelf(assets, cast_fetch.ask_repair(self.template, assets, faults), cast_fetch.MOST_IN_A_REPAIR, faults=len(faults))
        more = asked and self._safely(cast_fetch.settle, *asked, self.template, assets, self.engine)
        if not more:
            return nothing
        fresh = cast_fetch.apply(assets, more)
        if fresh != assets:
            self.touch(now="Bringing the models into the game")
            try:
                import_keep.keep(self.project_dir, self._models_of_before)
                trial["models"] = {"assets": assets, "book": book}
                _write_json(self._trial, trial)
                more, fresh = self._bring_the_best(asked, more, assets, book)
            except (_Stopped, _GiveUp):
                raise
            except Exception:  # noqa: BLE001 - the code can still do its part
                self.log("the models for the repair could not be brought in\n" + traceback.format_exc())
                self._put_models_back(trial)
                return nothing
        self.log("fetched for the repair: " + json.dumps([[thing["role"], thing["as"], thing["got"]] for thing in more["things"]], ensure_ascii=False)[:3000]
                 + f", put right: {json.dumps(more['fix'])}")
        return {"code": cast_fetch.for_code(more, fresh, asked[0]["check"]), "did": cast_fetch.did(more), "owner": cast_fetch.for_owner(more)}

    def _bring_the_best(self, asked: tuple, more: dict, assets: list[dict], book: dict | None) -> tuple[dict, list[dict]]:
        """The chosen models into the game, and where one is damaged the next best. A model that the game had and that is lost now is no
        repair: then this raises, and the version from before comes back."""
        wishes, found, best = asked
        mine = {str(asset["x-role"]) for asset in assets if asset.get("type") == "model"}
        had = import_keep.roles(self._models_of_before) & mine or mine
        for last in (False, True):
            fresh = cast_fetch.apply(assets, more)
            cast_fetch.write_book(self._book, {"plan": cast_fetch.plan_of(self.template), **cast_fetch.together(book, more)})
            lost = self._bring_in(fresh)
            again = {} if last or not lost else cast_fetch.others(found, more, lost)
            second = again and self._safely(cast_fetch.settle, wishes, again, best, self.template, assets, self.engine)
            if not second or second["add"] == more["add"]:
                break
            self.log(f"damaged: {lost}. The next best of them is tried")
            found, more = again, second
        if gone := had & set(lost):
            raise RuntimeError(f"models of the game got lost: {sorted(gone)}")
        return cast_fetch.without(more, lost), fresh

    def _put_models_back(self, trial: dict) -> bool:
        """The models from before this trial: their finished files, so neither the drive with the packs nor Blender is needed. True when the
        game had others."""
        before = trial.get("models")
        if not before:
            return False
        self._safely(cast_fetch.write_book, self._book, before["book"])
        back = self._safely(import_keep.put_back, self.project_dir, self._models_of_before)
        if back:
            self._safely(lambda: self.deps.store().save_revision(self.project_id, self._blueprint(before["assets"])))
            self._approve()
            self.data.update(assets=before["assets"], in_game=before["assets"], stale=True)
        elif self._safely(self._bring_in, before["assets"]) is None:
            self.log("the models from before could not be brought in again; the next build does it")
            self.data.update(assets=before["assets"], in_game=None, stale=True)
        trial.pop("models")
        return True

    def _keep_its_sounds(self, assets: list[dict]) -> list[dict]:
        """A game that has code goes on with the recordings it had (sound_mend.kept)."""
        code = quality.Named(self._code_texts())
        chosen = (((self._project().get("blueprint") or {}).get("assets") or {}).get("selected") or []) if code.known else []
        return sound_mend.kept(chosen, assets, code.names) if chosen else assets

    def _wants_sound(self) -> bool:
        sound = self.template.get("sound") or {}
        return bool(sound.get("music") or sound.get("effects"))

    def _last_packed(self) -> dict:
        status = _read_json(self.project_dir / f"{self.engine}-adapter.json") or {}
        return (status.get("builds") or {}).get("windows") or status.get("last_build") or {}

    def _packed_exe(self) -> bool:
        path = self._last_packed().get("executable_path")
        return bool(path and Path(path).is_file())

    def _build(self, adapter: Any) -> dict:
        built = adapter.build(self.deps.store(), self.project_id, target="windows")
        self.data["stale"] = False
        self._note_build(built)
        return built

    def _note_build(self, built: dict) -> None:
        if built.get("artifact_path"):
            self.data["package"] = str(built["artifact_path"])
        if built.get("exe_name") or built.get("executable_path"):
            self.data["exe"] = str(built.get("exe_name") or Path(built["executable_path"]).name)

    # -- 3 split -------------------------------------------------------------
    def _brief(self) -> str:
        return self.deps.template().brief(self.template)

    def _coder_brief(self) -> str:
        """The template, and by what the game will be judged. A single change keeps to itself."""
        return self._brief() if self.change else self._brief() + "\n\n" + agents.builder_rubric(drawn=self._screen_is_drawn(), template=self.template)

    def _do_split(self) -> str:
        self._safely(self._put_screen_in)
        if self.data.get("jobs"):
            return self.step("split")["note"]
        self.touch(now="Planning the work")
        jobs = self._safely(self._repair_only_the_screen if self._to_repair() else self._change_the_screen) if self.change else None
        if jobs:
            self.data["jobs"] = jobs
            return ""
        parts = self.data.get("built_parts") or []
        wanted: list[str] = []   # new things on the screen that a change needs
        own = self._safely(self._does_by_hand) or [] if self.change else []
        sent_back: list[bool] = []

        def read(text: str) -> list[dict]:
            jobs = agents.parse_jobs(text, self.template, change=self.change)
            wanted[:] = [agents.screen_wish(text)] if self.change else []
            strict = not sent_back
            sent_back.append(True)
            return shelf_use.two_ways(jobs, own, strict=strict)

        def make(_who: dict) -> list[dict]:
            return agents.architect_messages(
                engine=self.engine, brief=self._brief(), assets=self.data.get("assets") or [],
                template=self.template, change=self.change + self._known_about_it() if self.change else None, done=parts,
                code_size=self._code_size(), left_out=self.data.get("left_out") or [],
                screen=hud_step.for_architect(self.project_dir, change=bool(self.change)),
                systems=self._safely(self._on_the_shelf) or [], by_hand=shelf_use.planner_part(own))

        jobs = self.ask("planner", make, max_tokens=9000, parse=read)
        if jobs is None:
            self.log("no planner answered; using the built-in plan")
            jobs = agents.own_jobs(self.template, change=self.change, left_out=self.data.get("left_out") or [],
                                   taught=first_steps.shown_by_dex(self.project_dir / "Bevy", self._code_texts()))
        elif any(wanted):
            self._more_on_the_screen(wanted[0], jobs)
        self.data["jobs"] = jobs
        self.log("plan: " + json.dumps(jobs, ensure_ascii=False)[:20000])
        if self.change:
            self.tell("I know what to do: " + "; ".join(job["title"] for job in jobs) + ".")
        else:
            self.tell(f"I split the work into {len(jobs)} parts:\n" + "\n".join(
                f"{number}. {job['title']}" for number, job in enumerate(jobs, 1)))
        return f"{len(jobs)} parts" if len(jobs) > 1 else ""

    # -- systems that games share: all of it is in systems_shelf ---------------------
    def _engine_version(self) -> str:
        found = ((self._project().get("blueprint") or {}).get("engine") or {}).get("version")
        if not found and self.engine == "bevy":
            from bevy_adapter import DEFAULT_BEVY_VERSION as found
        return str(found or "")

    def _on_the_shelf(self) -> list[str]:
        return systems_shelf.planner_lines(systems_shelf.offer(self.engine, self._engine_version()))

    def _does_by_hand(self) -> list[dict]:
        """What a finished game does itself although the shelf has it, for the plan of a change."""
        runs = sorted((self.project_dir / "evidence" / "coder").glob("CODE-*/job.json"))[-40:]
        before = [str((_read_json(path) or {}).get("instructions") or "") for path in runs]
        earlier = "\n".join(line for text in before if text.startswith("JOB: Repair the game") for line in re.findall(r"SEEN: (.+)", text))
        words = "\n".join([str(self.change), *(f"{item['what']} {item.get('fix') or ''}" for item in self._to_repair())])
        return shelf_use.own_code(self.engine, self._source_root(), self._copy_code(), systems_shelf.offer(self.engine, self._engine_version()),
                                  words=words, earlier=earlier)

    def _source_root(self) -> Path:
        return self.project_dir / SOURCE_DIRS[self.engine][0]

    def _systems_in_the_game(self) -> list[str]:
        """The names of the general systems the project has by now, wherever they came from."""
        return [name for path in self._code_files() if (name := systems_shelf.name_of(self.engine, path))] + sorted(
            path.name for path in (self._source_root() / systems_shelf.PACKAGES).glob("[a-z]*"))

    def _take_systems(self) -> None:
        """What the plan picked from the shelf comes into the project before anybody writes code."""
        names = dict.fromkeys(agents.system_name(line) for job in self.data["jobs"] for line in job.get("systems") or [])
        there = self._systems_in_the_game()
        facts = self._facts(there)
        self.data.setdefault("used_before", [name for name, fact in facts.items() if fact["used"]])
        got = systems_shelf.take([name for name in names if name not in self.data.get("unfit_systems", [])],
                                 self.engine, self._engine_version(), self._source_root(),
                                 unused=[name for name, fact in facts.items() if fact["there"] and not fact["mentioned"]])
        while any(map(systems_shelf.is_package, got)):
            # Every part of the game is compiled with a whole package. One that does not build here must go before
            # anybody pays for code that could never run. The compiler says which one it is, and the others stay.
            self.touch(now="Trying out what is ready from earlier work")
            started = time.time()
            try:
                self._build(self.deps.adapter(self.engine))
                systems_shelf.settle(self._source_root())
                break
            except Exception as exc:  # noqa: BLE001 - the game does without it
                self._check_stop()  # the stop ended the compiler, which says nothing about the package: next time again
                log = self._source_root() / "Builds" / "bevy-build.log"
                words = f"{exc}\n" + (log.read_text(encoding="utf-8", errors="replace") if log.is_file() and log.stat().st_mtime >= started - 2 else "")
                gone = systems_shelf.give_back(got, self._source_root(), systems_shelf.blamed(got, self._source_root(), words))
                self.data["unfit_systems"] = [*self.data.get("unfit_systems", []), *gone]
                self.log(f"does not build with this game and is out of it again: {', '.join(gone)}\n" + traceback.format_exc())
                got = [item for item in got if item["name"] not in gone]
        # Nobody hears about it yet: that it lies in the project says nothing. See _what_is_used.
        self.data["taken"] = list(dict.fromkeys([*(self.data.get("taken") or []), *(item["name"] for item in got),
                                                 *(name for name in names if name in there)]))
        if got:
            self.log("from the shelf: " + ", ".join(f"{item['name']} {item['version']}" for item in got))

    def _facts(self, names: list[str]) -> dict[str, dict]:
        return shelf_use.facts(self.engine, self._source_root(), self._copy_code(), names)

    def _called(self, names: list[str], language: str = "en") -> list[dict]:
        """Systems with their names for people, and the lines nobody had to write (or DEX wrote and kept)."""
        about = {item["name"]: item for item in systems_shelf.offer(self.engine, self._engine_version())}
        counted = shelf_use.lines(self.engine, self._source_root(), self._copy_code(), names)
        return [{"name": name, "called": shelf_use.called(about.get(name) or name, language), "lines": counted.get(name, 0),
                 "nameless": shelf_use.nameless(about.get(name) or name)} for name in names]

    def _asleep(self, names: Iterable[str]) -> list[str]:
        """Those that did nothing in the last round a test has played. A part whose test played none brings no news."""
        return shelf_use.idle(self.data.get("counted") or {}, names, self.data.get("silent") or ())

    def _what_is_used(self, report: dict | None = None) -> None:
        """After every part, counted in the code and in the running test: what came from the shelf and is used now is told to the
        owner, once. What no line uses and no later part wants leaves the project, and nobody says a word about it. The last look,
        when everything is written, has no test of its own and goes by what the last one counted."""
        facts = self._facts(self.data.get("taken") or [])
        if (news := (report or {}).get("counted")) is not None:
            self.data["counted"] = {**(self.data.get("counted") or {}), **news}
            self.data["silent"] = [name for name in shelf_use.counting(self.engine, self._source_root(), facts) if name not in news]
        counted = self.data.get("counted") or {}
        known = [*(self.data.get("systems") or []), *(self.data.get("used_before") or [])]
        later = {agents.system_name(line) for job in self.data["jobs"] if job["state"] not in FINISHED for line in job.get("systems") or []}
        asleep = self._asleep(facts)
        fresh = [name for name, fact in facts.items() if fact["used"] and name not in known and name not in asleep]
        gone = [name for name, fact in facts.items() if fact["there"] and not fact["mentioned"] and name not in later]
        for name, fact in facts.items():
            if fact["there"] and (not fact["used"] or name in asleep):
                self.log(f"from the shelf and not used: {name}: {fact['missing'] or 'it had nothing to do in the running game'}")
        gone += [name for name, fact in facts.items() if fact["there"] and fact["mentioned"] and not fact["used"]
                 and name not in later and self._let_go(name)]
        if gone:
            gone = systems_shelf.drop(gone, self.engine, self._source_root())
            self.data["taken"] = [name for name in self.data["taken"] if name not in gone]
            self.log("nobody uses it, so it is out of the game again: " + ", ".join(gone))
        if fresh:
            self.data["systems"] = [*(self.data.get("systems") or []), *fresh]
            rows = self._called(fresh, own_words.language(self.session) or "en")
            self.log("from the shelf and used: " + json.dumps({name: {"calls": facts[name].get("calls"), **counted.get(name, {})} for name in fresh}))
            self.tell("This was ready from earlier work, and your game uses it now: " + shelf_use.told(rows) + ". Nobody had to write that again.")

    def _let_go(self, name: str) -> bool:
        """Takes out the lines that only announce a system nobody calls. The game is compiled without them, once; else it stays as it was."""
        before = self._copy_code()
        after = shelf_use.let_go(self.engine, self._source_root(), before, name)
        if after is None or name in self.data.setdefault("stays", []):
            return False
        self._keep_working_code()
        try:
            self._put_code(after, self.engine)
            self._build(self.deps.adapter(self.engine))
            return True
        except Exception:  # noqa: BLE001 - the game stays as it was
            self._put_code(before, self.engine)
            self.data["stale"] = True
            self._check_stop()
            self.data["stays"].append(name)
            self.log(f"{name} is not used and cannot be taken out:\n" + traceback.format_exc())
            return False
        finally:
            (self.folder / "working-code.json").unlink(missing_ok=True)

    def _for_the_shelf(self) -> None:
        """The last part is written. What this game made itself and another one could use goes onto the shelf too, also when the plan
        named no system for it. A file that knows nothing of the game becomes a kit_ file here, without an AI; the tests that follow
        judge it. For one that hangs on the game the writer gets a job, when there is money and time. The rest is written down."""
        offered = [item["name"] for item in systems_shelf.offer(self.engine, self._engine_version())]
        found = shelf_use.general(self.engine, self._copy_code(), on_the_shelf=[*offered, *self._systems_in_the_game()])
        for item in found:
            self.log(f"another game could use {item['path']} ({item['lines']} lines): {item['what']}")
        if self.change:
            return
        for item in [item for item in found if item["free"]][:3]:
            self._check_stop()
            before = self._copy_code()
            made = shelf_use.as_kit(before, item["path"])
            if not made or made[0] in offered:
                continue
            self.touch(now="Tidying up a piece that your next games can use too")
            self._keep_working_code()
            try:
                self._put_code(made[1], self.engine)
                self._build(self.deps.adapter(self.engine))
                self.log(f"{item['path']} is kit_{made[0]} now")
            except Exception:  # noqa: BLE001 - the game stays as it was
                self._put_code(before, self.engine)
                self.data["stale"] = True
                self._check_stop()
                self.log(f"{item['path']} stays an ordinary file:\n" + traceback.format_exc())
            finally:
                (self.folder / "working-code.json").unlink(missing_ok=True)
        tied = next((item for item in found if item["work"] and not item["free"]), None)
        if tied and self._has_time_to_tidy():
            self.touch(now=f"Keeping something for your next games: {shelf_use.called(tied['work'], own_words.language(self.session) or 'en')}")
            result, problem = self._code(shelf_use.kit_job(tied), tries=2)
            self.log(f"moving {tied['path']} into a kit_ file: " + ("done" if result else f"not done, {problem[:600]}"))

    def _has_time_to_tidy(self) -> bool:
        """An extra order to the writer only when every part stands, half the time is left, and it costs nothing or little."""
        paid = (self.data.get("coder") or {}).get("mode") == "paid"
        return all(job["state"] == "done" for job in self.data["jobs"]) and not self._no_more_writing() \
            and time.monotonic() - self._began < CODE_SECONDS / 2 and (not paid or self._room() > self.doc["limit_usd"] / 2)

    def _keep_systems(self) -> None:
        """A game that works leaves its general systems on the shelf, for the next one."""
        self._safely(self._what_is_used)
        there = self._facts(self._systems_in_the_game())
        for name in self._asleep(there):        # it stands in the code, and nothing hung on it when the game ran
            there[name]["used"] = False
        self.data["systems"] = [name for name in self.data.get("systems") or [] if (there.get(name) or {}).get("used")]
        review = self.data.get("review") or {}
        if not self._worth_testing() or not review.get("starts") or any(item["bad"] >= 3 for item in review.get("problems") or []):
            return
        code = self._copy_code()
        faults = [f"{item['what']} {item.get('fix') or ''}" for item in review.get("problems") or [] if item["bad"] >= 2]
        ill = shelf_use.ill(there, faults)
        if ill:
            self.log("not on the shelf, the test found a fault in what it is for: " + ", ".join(ill))
        in_use = {name for name in systems_shelf.wired(self.engine, code) if there.get(name, {}).get("used") and name not in ill}
        kept = systems_shelf.keep(self.engine, self._engine_version(), self._source_root(), code, self._name(), used=in_use)
        systems_shelf.used(self.engine, self._source_root(), self._name(), [name for name, fact in there.items() if fact["used"]])
        for item in kept["not"]:
            self.log(f"not on the shelf: {item['name']}: {item['why']}")
        fresh = [item["name"] for item in (*kept["new"], *kept["better"])]
        self.log("systems: " + json.dumps({key: [item["name"] for item in found] for key, found in kept.items()}))
        if fresh:
            self.data["kept_systems"] = fresh
            self.tell("I kept these parts of the game for your next games, so nobody has to write them again: "
                      + shelf_use.told(self._called(fresh, own_words.language(self.session) or "en"), 8) + ".")
        offered = [item["name"] for item in systems_shelf.offer(self.engine, self._engine_version())]
        wishes = systems_shelf.wish(self.engine, self._name(), self.project_dir, shelf_use.general(self.engine, code, on_the_shelf=[*offered, *there]))
        if wishes:
            self.log("written down for the shelf: " + ", ".join(f"{item['path']} ({item['lines']} lines)" for item in wishes))

    def _shelf_line(self) -> str:
        """One line of the report: what came from the shelf, and what went onto it."""
        came, went = (self._called(self.data.get(key) or []) for key in ("systems", "kept_systems"))
        out = []
        for words, more, rows in (("Ready from earlier work", " nobody had to write", came), ("Kept for your next games", "", went)):
            count = sum(row["lines"] for row in rows)
            out += [f"{words}, {count:,} line{'s' if count != 1 else ''}{more}: {shelf_use.told([{**row, 'lines': 0} for row in rows], 12)}."] if rows else []
        return " ".join(out)

    # -- the screen of the game: all of it is in hud_step ---------------------------
    def _put_screen_in(self) -> None:
        """The approved screen goes into a new game before anybody writes code for it. When no AI has designed it yet, that comes first."""
        if self.engine == "bevy" and (gone := self._safely(hud_step.mend, self.project_dir, self.template)):
            self.data["stale"] = True
            self.log(f"screen: these names meant nothing and are gone: {gone}")
        if self.change or self.data.get("screen"):
            return
        old = bool(self.data.get("before") or self.data.get("built_parts"))
        ended: list[Exception] = []             # a stop is not an AI that failed: the screen is then designed at the next start

        def ask(messages: list[dict], max_tokens: int = 6000) -> str:
            try:
                return self._ask_designer(messages, max_tokens)
            except (_Stopped, _GiveUp) as exc:
                ended.append(exc)
                raise

        def going_on() -> None:
            self._check_stop()
            if ended:
                raise ended[0]
        self.touch(now="Drawing the screen of your game")
        try:
            sees = next((who["mode"] == "subscription" and who["sees"] for who in self._who("planner")), False)     # a look at the picture costs nothing extra
            ready = hud_step.prepare(self.project_dir, self.engine, self.deps.chat_folder(self.session_id), self.template, old_game=old, ask=ask,
                                     look=ask if sees else None, log=self.log, going_on=going_on)
        except (_Stopped, _GiveUp):
            raise
        except Exception:
            if self.engine == "bevy" and hud_step.of_the_game(self.project_dir / "Bevy") is None and not old:
                self.tell_once("screen", "I couldn't bring the screen you approved into the game, so the AI that writes "
                               "the game draws one after your wishes. It will look different.")
            raise
        self.data["screen"] = True
        said = (["I worked on the screen of your game once more before building, so it looks a little different from the picture you saw. "
                 "The new one is in our chat."] if ready["other"] and ready["kit"] else []) + (
            [f"I could still do this on the screen: {' '.join(ready['done'])}"] if ready["done"] else []) + (
            ["These wishes for the screen I couldn't do: " + "; ".join(ready["open"]) + "."] if ready["open"] and ready["kit"] else []) + (
            ["The drive with my art isn't connected, so the screen of your game gets plain frames and signs instead of the ones you saw."]
            if ready["plain"] else []) + (
            ["I couldn't design the screen for playing yet: no AI answered, and I wasn't sure what your lines about it mean. The game will show nothing "
             "there until you ask me for it, for example with: show the goal at the top left."] if ready.get("bare") and ready["kit"] else [])
        if said:
            self.tell_once("screen", " ".join(said))

    def _screen_is_drawn(self) -> bool:
        """DEX draws the screen of this game from its file, so no code does."""
        return hud_step.of_the_game(self.project_dir / "Bevy") is not None

    def _screen_to_draw(self) -> list[Path]:
        """The approved picture, for a game whose code draws its screen itself: that is the wished look."""
        if self._screen_is_drawn():
            return []
        shown = self._safely(hud_step.picture, self.project_dir, self.deps.chat_folder(self.session_id))
        return [shown] if shown else []

    def _ask_designer(self, messages: list[dict], max_tokens: int) -> str:
        text = self.ask("planner", lambda who: hud_designer.for_provider(messages, who["provider"]), max_tokens=max_tokens,
                        parse=lambda text: agents.json_object(text) and text)
        if not text:
            raise RuntimeError("no planner answered")
        return text

    def _change_the_screen(self) -> list[dict] | None:
        """ "Make the map bigger" is done in the file of the screen. None when it is work for the coder."""
        done = hud_step.change(self.project_dir, self.deps.chat_folder(self.session_id), self.template, self.change,
                               about=str(self.session.get("change_about") or ""), ask=self._ask_designer, log=self.log)
        if not done or not done["done"]:
            return None
        self.data["stale"] = self.data.get("stale") or done["changed"]
        words = " ".join(done["done"])
        self.tell(("I changed the screen of your game. " if done["changed"] else "") + words + (
            f" This I couldn't do: {'; '.join(part.rstrip('.') for part in done['left'])}." if done["left"] else ""))
        self._not_on_screen("; ".join(part.rstrip(". ") for part in done["left"]))
        jobs = [{**agents.screen_job("The screen", words), "state": "done"}]
        if done["new"] or done.get("code"):         # what the display leaves to the code is written, and nobody has to read of it
            jobs.append(agents.screen_job("What is new on it", "The new things on the screen work.",
                                          hud_step.new_things(self.project_dir / "Bevy", done["new"], done.get("code") or [])))
            self._left_to_the_code(self.change, done, jobs[-1]["title"])
        return jobs

    def _not_on_screen(self, missing: str, wish: str = "") -> None:
        """What the owner will not see: for the card and the last message."""
        if missing:
            self.data["not_on_screen"] = agents.plain(missing, "", 300) or agents.plain(wish, "something new that this change needs", 300)

    def _left_to_the_code(self, wish: str, done: dict, job: str) -> None:
        """What nobody told the owner, because the code of the game does it: the test looks whether it does."""
        self.data["screen_work"] = {"wish": wish, "rows": done.get("code") or []}
        self.data["lines_due"] = [*(self.data.get("lines_due") or []), *({"text": text, "job": job} for text in done.get("lines") or [])]

    def _repair_only_the_screen(self) -> list[dict] | None:
        """ "Try to fix it" about names, keys and menus alone: nobody writes code for it, except for what is new there. None when
        something else has to be repaired too: then the test comes first, and the repairs do both."""
        faults = self._placed(self._to_repair())
        on_screen, others = fault_places.share_out(faults, {}, agents.same, screen=self._screen_is_drawn())
        if others or not on_screen:
            return None
        made = self._mend_the_screen([{**item, "tried": fault_places.tried_text(item.get("ways") or ())} for item in on_screen])
        if not made["changed"]:
            return None
        for number, item in enumerate(faults, 1):       # when the test still finds it, whoever repairs it then knows what was done
            item["ways"] = [*(item.get("ways") or []), {"in": fault_places.SCREEN, "did": made["about"].get(number) or made["words"]}][-4:]
        words = " ".join(made["said"])
        self.tell(f"I changed the screen of your game. {words}".strip())
        jobs = [{**agents.screen_job("The screen", words), "state": "done"}]
        if left := hud_mend.left_for_code(on_screen, made):
            jobs.append(agents.screen_job("What belongs to it in the game", "What is new on the screen works.", agents.fix_text(
                left, [], limit=self.deps.coder_limit(), screen=hud_mend.for_code(self.project_dir / "Bevy", made))))
        return jobs

    def _placed(self, problems: list[dict]) -> list[dict]:
        """Every problem knows where it can be repaired, also one from a test before DEX asked for that."""
        fault_places.settle(problems, hud_step.of_the_game(self.project_dir / "Bevy"), self.data.get("before_serious") or [],
                            lambda what: cast_fetch.is_about(what, self.data.get("template") or {}))
        return problems

    def _mend_the_screen(self, faults: list[dict]) -> dict:
        """What a test found wrong on the screen that DEX draws, put right in its file (hud_mend). Costs no code."""
        nothing = {"changed": False, "done": {}, "code": {}, "new": [], "gone": [], "said": [], "words": "", "about": {}}
        if not faults:
            return nothing
        ended: list[Exception] = []         # a stop is not an AI that failed: nothing of this round stays then

        def ask(messages: list[dict], max_tokens: int = 6000) -> str:
            try:
                return self._ask_designer(messages, max_tokens)
            except (_Stopped, _GiveUp) as exc:
                ended.append(exc)
                raise
        sees = next((who["mode"] == "subscription" and who["sees"] for who in self._who("planner")), False)     # a look costs nothing extra there
        shots = [Path(path) for path, _label in (self.data.get("review") or {}).get("shots") or []]
        shown = dict.fromkeys(shots[number - 1] for item in faults for number in item.get("shown") or () if 0 < number <= len(shots))
        made = self._safely(hud_mend.mend, self.project_dir, self.deps.chat_folder(self.session_id), self.template, faults, self._code_texts(),
                            ask=ask, look=ask if sees else None, pictures=[path for path in shown or shots[:1] if path.is_file()] if sees else (), log=self.log)
        self._check_stop()
        if ended:
            raise ended[0]
        if made is None:
            raise RuntimeError("the repair of the screen broke off")
        self.data["stale"] = self.data.get("stale") or made["changed"]
        return made

    def _mend_the_sounds(self, others: tuple[list[dict], ...], trial: dict) -> list[dict]:
        """Faults of the sounds in these lists: DEX takes another recording or looks once more (sound_mend). Returned is what needs no
        code any more, and that leaves its list; for the rest the job says which sound plays at which moment."""
        faults = [item for items in others for item in items if item.get("at") == fault_places.SOUNDS]
        if not faults:
            return []
        assets = self.data.get("assets") or []
        away = getattr(self.deps.adapter(self.engine), "sounds_away", None) or (lambda _assets: "")
        made = self._safely(sound_mend.mend, self.project_dir, self.template, assets, faults, quality.plays(assets, self._code_texts()), away)
        if not made:
            return []
        for why in made["away"].values():
            self.log("sounds: " + why)
        if made["changed"]:
            self.log("sounds: " + made["words"])
            trial["sounds"] = assets
            _write_json(self._trial, trial)     # whoever stops now gets the ones from before back
            lost = self._put_sounds_in(made["assets"])
            if lost:                            # nobody is told to play what did not come in
                self.log("sounds that did not come in: " + ", ".join(sorted(lost)))
                made.update(done=[], words="the new recording did not come into the game, so it keeps the one from before",
                            code={number: job for number, job in made["code"].items() if not any(f'"{name}"' in job for name in lost)})
        # A weak side of the game ("the sound is thin") asks for more than this one wish: it keeps its own words, and stays the code's.
        done = [item for number, item in enumerate(faults, 1) if number in made["done"] and not item.get("lift")]
        for number, item in enumerate(faults, 1):
            if number in made["code"]:
                item["fix"] = "\n   ".join([made["code"][number]] + [item["fix"]] * bool(item.get("lift")))
        for number, item in enumerate(faults, 1):
            item["heard"] = made["away"].get(number) or made["words"] or "it was looked at, and the recordings stayed"
        # What DEX itself found (sound_mend.faults) is about a recording: without a name to play there is nothing for the coder in it.
        gone = done + [item for number, item in enumerate(faults, 1) if item.get("wish") and number not in made["code"]]
        # No code can bring a recording that is not there now. The fault stays in the report, and no further round is spent on it.
        waits = [item for number, item in enumerate(faults, 1) if number in made["away"] and not item.get("lift")]
        self.data[trial["kind"]]["given_up"] += [agents.same(item) for item in waits]
        for items in others:
            items[:] = [item for item in items if not any(item is one for one in [*gone, *waits])]
        return done

    def _put_sounds_in(self, assets: list[dict], again: bool = False) -> set[str]:
        """The game gets these sounds. Files that are there already are not made again. Returned are the names that did not come in; for
        those the game keeps what it had."""
        adapter, store, before = self.deps.adapter(self.engine), self.deps.store(), self.data.get("assets") or []
        store.save_revision(self.project_id, self._blueprint(assets))
        self._approve()
        # A model that was refused when the game was made is refused again and says so; everything else is in the game all the same.
        self._safely(adapter.import_assets, store, self.project_id)
        scene, lost = self.project_dir / "Bevy" / "src" / "scene.rs", set()
        if scene.is_file() and "DexSound" in (text := scene.read_text(encoding="utf-8", errors="replace")):
            wanted = {str(item.get("x-role")): item for item in assets if item.get("type") == "audio" and item.get("x-recipe")}
            lost = {re.sub(r"-\d+$", "", role) for role in wanted if f'"{role}"' not in text}
            assets = [item for item in assets if str(item.get("x-role")) not in wanted or f'"{item["x-role"]}"' in text]
        had = [item for item in before if item.get("x-recipe") and re.sub(r"-\d+$", "", str(item.get("x-role"))) in lost]
        self.data.update(assets=assets, in_game=assets, stale=True)
        if had and not again:
            self._put_sounds_in([item for item in assets if not item.get("x-recipe") or re.sub(r"-\d+$", "", str(item.get("x-role"))) not in lost] + had, again=True)
        return lost

    def _more_on_the_screen(self, wish: str, jobs: list[dict]) -> None:
        """A change of the game that needs a new number, button or menu: made before its code is written. What DEX cannot make
        is said to the owner and to the coder, or both would wait for it. What only the game itself can do, such as when a line
        comes and goes, is no loss: it goes into the job it belongs to, and nobody reads that something is missing."""
        done = self._safely(hud_step.change, self.project_dir, self.deps.chat_folder(self.session_id), self.template, wish,
                            about="screen", ask=self._ask_designer, log=self.log)
        self.log(f"the plan needs on the screen: {wish}. " + json.dumps(done, ensure_ascii=False))
        missing = "; ".join(part.rstrip(". ") for part in done["left"]) if done else wish.rstrip(". ")
        if done and (job := owner_notes.into_the_job(jobs, wish, done.get("code") or [], made=done["changed"])):
            self._left_to_the_code(wish, done, job)
        if missing:
            for job in jobs:
                job["instructions"] = (f"DEX could not add this to the screen: {missing[:600]}. Do not draw it and do not wait for new "
                                       "ids: use one that is there if it can say the same, and do the rest of the job without it.\n\n"
                                       + job["instructions"])
            self._not_on_screen(missing, wish)
            self.tell(f"{owner_notes.missing(self.data['not_on_screen'], now=True)} The rest of the change goes on.")

    def _faults_of_the_screen(self, facts: dict) -> None:
        """What nobody fills on the screen that DEX draws, and what its buttons do not do, beside the faults that playing and
        counting have shown."""
        found = self._safely(hud_step.faults, self.project_dir / "Bevy", self._code_texts(), facts["empty"],
                             works=facts.get("pressed") or (), told=bool(facts.get("filled")), words=facts.get("words") or ())
        if found is None:       # nobody has looked, so nothing from before counts as gone
            return
        found = [*found, *(self._safely(self._messages_nobody_says) or [])]
        for item in found:
            # A name out of the template that looks like code must not turn the sentence into one that says nothing.
            without_names = item["what"].split(":")[0].rstrip(".") + "."
            facts["faults"].append({**item, "craft": "hud", "what": agents.plain(item["what"], without_names, 220)})
        facts["faults"].sort(key=lambda item: -item.get("bad", 1))
        if facts["by"]:         # only a game that was played says what stayed empty
            facts["measured"].append(["screen"])

    def _messages_nobody_says(self) -> list[dict]:
        """A short message that was made for the screen, and the code never says it. One that is said once is off this list for good."""
        due, made = self.data.get("lines_due") or [], {job["title"] for job in self.data["jobs"] if job["state"] == "done"}
        silent = hud_step.unsaid_lines(self.project_dir / "Bevy", self._code_texts(), [row["text"] for row in due])
        self.data["lines_due"] = due = [row for row in due if row["text"] in silent]
        # What a part did not get done stands on the card as that part. A row without a part is from an earlier change.
        out = []
        for new in (True, False):
            lines = [row["text"] for row in due if (row["job"] in made if new else not row["job"])]
            out += [{**owner_notes.silent(lines), **({"by_change": True} if new else {})}] if lines else []
        return out

    # -- what the last test knows ----------------------------------------------------
    def _to_repair(self) -> list[dict]:
        """Problems of the version before that the order names: that is the button "Try to fix it"."""
        wish = str(self.change or "").lower()
        return [item for item in self.data.get("before_serious") or [] if item["what"].lower() in wish]

    def _known_about_it(self) -> str:
        """The order names a problem in one sentence; the last test knows much more about it."""
        on_screen, others = fault_places.share_out(self._placed(self._to_repair()), {}, agents.same, screen=self._screen_is_drawn())
        known = [f"- {item['what']} {item['fix'][:agents.MAX_FIX_TEXT]}" for item in others if item.get("fix")]
        return ("\n\nWHAT THE LAST TEST SAID ABOUT IT\n" + "\n".join(known) if known else "") + (
            "\n\nNO JOB FOR THE CODE: these stand in the file of the screen, and DEX repairs them there after the next test\n"
            + "\n".join(f"- {item['what']}" for item in on_screen) if on_screen else "") + (
            f"\n\n{self.data['brought']}" if self.data.get("brought") else "")

    def _code_files(self, engine: str | None = None) -> dict[str, Path]:
        top, entry, helpers, pattern = SOURCE_DIRS[engine or self.engine]
        root = self.project_dir / top
        paths = [root / entry, *sorted((root / helpers).glob(pattern))]
        return {path.relative_to(root).as_posix(): path for path in paths if path.is_file()}

    def _code_size(self) -> list[str]:
        out = []
        for name, path in self._code_files().items():
            text = path.read_text(encoding="utf-8", errors="replace")
            out.append(f"{name}: {text.count(chr(10))} lines")
        return out

    # -- 4 code -----------------------------------------------------------------
    def _do_code(self) -> str:
        jobs = self.data["jobs"]
        self._safely(self._take_systems)
        for number, job in enumerate(jobs, 1):
            if job["state"] in FINISHED:
                continue
            self._check_stop()
            self._check_plan(self._look_up_coder())
            if self._out_of_time():
                break
            job["state"] = "now"
            self.touch(now=f"Writing part {number} of {len(jobs)}: {job['title']}",
                       note=f"Part {number} of {len(jobs)}")
            try:
                result = self._write(job)
            except (_Stopped, _GiveUp):
                job["state"] = "later"
                raise
            except _NoMoney:
                job["state"] = "later"
                self.data["out_of_money"] = True
                self.tell("What's left of the spending limit isn't enough for another part, so I "
                          "stop writing here. I'll test, film and pack what is finished.")
                break
            except _NoCoder:
                job["state"] = "later"
                self.data["coder_gone"] = True
                break
            if result:
                job["state"] = "done"
                if not self.change or any(job["title"] == item["title"]
                                          for item in self.data.get("left_out") or []):
                    self.data["built_parts"] = (self.data.get("built_parts") or []) + [job["title"]]
                # Nobody has tested it yet, so this says what was written and not what works.
                written = (f"Part {number} of {len(jobs)} is written: {job['title']}." if len(jobs) > 1
                           else "The change is written." if self.change else "The game is written.")
                shot, seen = self._safely(self._picture_of, job, jobs[:number - 1]) or (None, "This is how the game looks now.")
                shot = shot or self._safely(self._shoot_the_map_of, job, jobs[:number - 1]) \
                    or self._safely(self._keep_shot, result.get("screenshot_path")) \
                    or self._safely(self._shoot)
                shot, seen = self._look_at_it_first(job, jobs[:number - 1], shot, seen)
                self._show(shot, f"{written} {seen}" if shot else written)
            else:
                job["state"] = "skipped"
                self.data["lost"].append(job["title"])
                self.tell(f"\"{job['title']}\" didn't work, even in a smaller version. I left it "
                          "out so the rest of the game stays in one piece.")
            self._safely(self._what_is_used, result)
            self.touch()
        done = [job for job in jobs if job["state"] == "done"]
        if not done and not self.data.get("before") and not self.data.get("built_parts"):
            self._no_game()
        if len(done) < len(jobs):
            self.step("code")["state"] = "failed" if not done else "done"
        else:
            self._safely(self._for_the_shelf)
        return f"{len(done)} of {len(jobs)} parts written" if len(jobs) > 1 else ""

    def _no_game(self) -> None:
        if self.data.get("coder_gone"):
            raise _GiveUp("The AI that writes the code isn't answering, so there is no game yet. "
                          "Everything else is ready and safe. Press Keep building a little later "
                          "and I'll go on from here.")
        if self.data.get("out_of_money"):
            raise _GiveUp("The spending limit was reached before the first part of the game "
                          "worked. Everything so far is safe. Let me build it again with a new "
                          "limit and I'll go on from here.", decide=True)
        raise _GiveUp("I tried several ways to write the game, but none of them ran, so there is "
                      "nothing to play yet. The template and the models are safe. Press Keep "
                      "building and I'll try again, or tell me to make the game simpler.")

    def _write(self, job: dict) -> dict | None:
        """One job, then once more in a smaller version. None when neither worked."""
        parts = self.data.get("built_parts") or []
        limit = self.deps.coder_limit()
        ready = self._systems_in_the_game()
        if (plan := job.get("exchange")) and plan["system"] not in ready:
            # It did not build with this game, or the drive with the shelf is away. Nobody can exchange something for nothing.
            self.log(f"no exchange, {plan['system']} is not in the game: {', '.join(plan['goes'])} is repaired instead")
            shelf_use.no_exchange(job)
        text = agents.job_text(job, done=parts, lost=self.data["lost"], change=self.change, limit=limit,
                               ready=ready, file=systems_shelf.path_of(self.engine, "{}"))
        result, problem = self._code(text, shelf=shelf_use.order(job, ready))
        if result:
            return result
        job["problem"] = problem[:2000]
        self._check_stop()
        self.touch(now=f"That didn't work yet. Trying a simpler way: {job['title']}")
        shelf_use.no_exchange(job)      # the smaller version repairs the own code; the shelf stays out of it
        result, problem = self._code(agents.smaller_job_text(job, problem, done=parts, limit=limit, ready=ready),
                                     tries=SMALLER_TRIES, shelf=shelf_use.order(job, ready))
        if not result:
            job["problem"] = problem[:2000]
        return result

    def _code(self, instructions: str, *, tries: int | None = None, shelf: dict | None = None) -> tuple[dict | None, str]:
        """One coder run: (report, "") or (None, what went wrong). ``shelf``: what it has to use, see shelf_use.order.

        Raises _NoMoney or _NoCoder when more tries make no sense, and _GiveUp
        when only the player can help.
        """
        self._keep_working_code()
        try:
            return self._try_code(instructions, {**({"max_attempts": tries} if tries else {}), **({"shelf": shelf} if shelf else {})})
        finally:  # the coder puts the old code back itself when it fails
            (self.folder / "working-code.json").unlink(missing_ok=True)

    def _try_code(self, instructions: str, extra: dict) -> tuple[dict | None, str]:
        import providers

        limit = self.doc["limit_usd"]
        coder = self.data.get("coder") or {}
        waits = list(self.deps.service_waits)
        broken_tools = 0
        while True:
            if coder.get("mode") == "paid" and self._room() < limit * HOLD_BACK:
                raise _NoMoney()
            watched = _Watched(self)
            try:
                report = self.deps.run_coder(
                    self.deps.store(), self.project_id, adapter=self.deps.adapter(self.engine),
                    provider_store=watched, instructions=instructions, brief=self._coder_brief(),
                    images=[*self._screen_to_draw(), *self.pictures][:3], cancel=self._stop.is_set, **extra)
                self.data["stale"] = not report.get("artifact_path")
                self._note_build(report)
                self._only_thought = 0
                return report, ""
            except Exception as exc:  # noqa: BLE001 - sorted out below
                if self._stop.is_set() or watched.halt:
                    self.data["stale"] = True  # the packed game may be a half finished try
                    raise (watched.halt or _Stopped()) from None
                self.log(f"coder: {type(exc).__name__}: {exc}")
                reason = exc.__cause__
                if isinstance(reason, providers.BudgetBlocked):
                    raise _NoMoney() from None
                service = isinstance(reason, providers.ProviderError)
                if coder.get("mode") == "paid" and re.search("token allowance|empty completion", str(reason)):
                    self._only_thought += 1
                    if self._only_thought >= 2:
                        raise _GiveUp(
                            "The AI that writes the code used up its whole answer twice just by "
                            "thinking and wrote nothing, and that costs money each time. So I've "
                            "paused the build before it eats up your limit. Everything that was "
                            "finished is safe. Pick another AI for the writing, or give this one a "
                            "lower strength in Studio settings, then press Keep building.",
                            pause=True) from None
                if service or re.search(
                        r"already working|is not ready|not approved|does not know the price", str(exc)):
                    self._coder_service(str(reason if service else exc), coder, waits,
                                        tired=watched.tired)
                    if service and agents.trouble(coder.get("provider"), str(reason)) == "reply":
                        return None, str(exc)
                    continue
                if re.search(r"outside the game code|could not be run for checking|could not import"
                             r"|database is locked", str(exc)):
                    broken_tools += 1
                    if broken_tools < 2:
                        self._pause(min(20, waits[0]) if waits else 0)
                        continue
                return None, str(exc)

    def _coder_service(self, text: str, coder: dict, waits: list[float], *, tired: bool) -> None:
        """The AI that writes the code did not answer: wait for it, or say who can help."""
        if "does not know the price" in text:
            raise _GiveUp(_NO_PRICE, pause=True)
        kind = agents.trouble(coder.get("provider"), text)
        if kind == "sign_in" and not self._signed_out(text):
            kind = "busy"
        if kind == "limit":
            self._wait_for_plan(text)
        elif kind == "sign_in":
            raise _GiveUp(_plan_words(text), pause=True)
        elif kind == "refused":
            raise _GiveUp(
                "The service that writes the code turned me away: it doesn't accept DEX's key any more, "
                "or there is no credit left on it. I've paused the build, and everything that was "
                "finished is safe. Check it under Studio settings, then press Keep building.", pause=True)
        elif kind == "busy":
            if tired or not waits:
                raise _NoCoder()
            self._wait_for_service(waits.pop(0))

    def _wait_for_service(self, seconds: float) -> None:
        self.touch(now="The AI that writes the code isn't answering. I'll try again in "
                       + (f"{seconds:.0f} seconds" if seconds < 90 else f"{seconds / 60:.0f} minutes"))
        self._pause(seconds)

    def _patiently(self, call: Callable[[], dict], coder: dict, watched: "_Watched") -> dict:
        """One question of the coder, also when the service needs a break in between.

        Waiting here and not outside keeps the tries the coder already made.
        """
        import providers

        waits = list(self.deps.service_waits)
        while True:
            before = self.doc["now"]
            try:
                answer = self._unless_stopped(call)
                self._answered(coder.get("provider"))
                return answer
            except providers.ProviderError as exc:
                text = str(exc)
                kind = agents.trouble(coder.get("provider"), text)
                # A paid call that got lost may be billed, so its reservation has to be closed first.
                lost = coder.get("mode") == "paid" and _BILLED.search(text)
                if self._stop.is_set() or kind not in ("limit", "busy") or lost:
                    raise
                self.log(f"coder's AI: {text}")
                if kind == "limit":
                    self._wait_for_plan(text)
                elif waits:
                    self._wait_for_service(waits.pop(0))
                else:
                    watched.tired = True
                    raise
                self.touch(now=before)

    # -- the code as it last worked ---------------------------------------------------
    def _keep_working_code(self) -> None:
        """While the coder works its tries lie in the project. Should this process die in the
        middle of that, the copy tells the next one which code really worked."""
        assert self.folder is not None
        _write_json(self.folder / "working-code.json",
                    {"engine": self.engine, "files": self._copy_code()})

    def _undo_half_written(self) -> None:
        if not self.folder:
            return
        copy_of = self.folder / "working-code.json"
        kept = _read_json(copy_of)
        if kept and isinstance(kept.get("files"), dict):
            self.log("the last process ended while code was being written; the working code is back")
            self._put_code(kept["files"], str(kept.get("engine") or self.engine))
            self.data["stale"] = True
        copy_of.unlink(missing_ok=True)

    def _out_of_time(self) -> bool:
        if time.monotonic() - self._began < CODE_SECONDS:
            return False
        if not self.data.get("out_of_time"):
            self.data["out_of_time"] = True
            self.tell("This has taken long enough. I'll test, film and pack what is finished now.")
        return True

    # -- pictures and films for the chat ------------------------------------------
    @property
    def files(self) -> Path:
        """What the player gets; the chat serves these files by name."""
        assert self.folder is not None
        return self.folder / "files"

    def _publish(self, source: Path, name: str) -> str:
        """Hand a finished file over and return its address in the chat."""
        target = _put_in_place(source, self.files / name)
        # The number makes a browser fetch the new one instead of an old copy.
        return f"/api/studio-chat/{self.session_id}/files/{name}?v={int(target.stat().st_mtime)}"

    def _keep_shot(self, source: str | Path | None) -> str | None:
        """Keep one picture of the game; returns its address."""
        if not source or not Path(source).is_file():
            return None
        self.data["shot"] = int(self.data.get("shot") or 0) + 1
        name = f"shot-{self.data['shot']:03d}.png"
        self.files.mkdir(parents=True, exist_ok=True)
        part = self.files / f"{name}.part"
        shutil.copyfile(source, part)
        url = self._publish(part, name)
        self.data.setdefault("shots", []).append([name, url])
        return url

    def _shot_paths(self) -> list[Path]:
        paths = [self.files / name for name, _url in self.data.get("shots") or []]
        return [path for path in paths if path.is_file()]

    def _shoot(self) -> str | None:
        """A fresh picture of the packaged game."""
        self._package()
        shot = self.deps.adapter(self.engine).screenshot(self.deps.store(), self.project_id)
        return self._keep_shot(shot.get("screenshot_path"))

    def _map_names(self) -> list[str]:
        return [str(item["name"]) for item in (self.template.get("world") or {}).get("maps") or []
                if isinstance(item, dict) and item.get("name")]

    def _map_of(self, job: dict, earlier: list[dict]) -> str | None:
        """The map this part is about, when the game does not begin on it anyway."""
        maps = self._map_names()

        def names(*texts: Any) -> list[str]:
            text = " ".join(map(str, texts)).lower()
            return [name for name in maps if name.lower() in text]
        # The instructions name old maps too ("Ruined City must play as before").
        known = names(*(one.get(key) for one in earlier for key in ("title", "instructions")))
        about = names(job.get("title"), job.get("plain")) or [
            name for name in names(job.get("instructions")) if name not in known]
        return about[-1] if about and about[-1] != maps[0] else None

    def _picture_of(self, job: dict, earlier: list[dict]) -> tuple[str, str] | None:
        """What this part made, in a picture with words that are true for it: the test player goes there (part_picture). None: the
        picture of the start has to do."""
        if self.engine != "bevy":
            return None
        self._package()
        assert self.folder is not None
        self.touch(now=f"Taking a picture of it: {job['title']}")
        folder = self.folder / "work" / "part"
        shutil.rmtree(folder, ignore_errors=True)
        try:
            want = part_picture.wanted(job, self._map_names(), self._map_of(job, earlier))
            found = self.deps.look_at_part(self.project_dir, self.engine, want, folder, template=self.template, cancel=self._stop.is_set,
                                           unlike=self._shot_paths()[-4:])
            self._check_stop()
            if not found:
                return None
            self.log(f"picture of {job['title']!r}: wanted {want['kind']} {want['names']}, reached {found['reached']}, {found['says']}")
            shot = self._keep_shot(found["path"])
            self._counted = (found.get("census"), found.get("blank"))
            return (shot, agents.plain(found["says"], "This is how the game looks now.", 200)) if shot else None
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def _broken_on(self, job: dict, shot: str | None, seen: str, before: dict | None = None) -> dict | None:
        """What is plainly wrong on the picture of a part: by the bones of the figures or because it is empty, else in the eyes of an AI.
        {}: nothing. None: nobody could look, so nobody knows. ``before``: what was wrong until a moment ago; what the game has counted
        is gone when the game counts it no more, whoever looks."""
        paths, told, self._counted = self._shot_paths(), self._counted, None
        census, gone = told or (None, None)
        census = self._safely(bodies.named, census, self.template)
        if found := picture_judge.blank(gone) or self._safely(picture_judge.counted, census):
            return found
        unknown = {} if before and told and (before.get("blank") or before.get("rows") and bodies.seen(census)) else None
        if not shot or not paths or f"/{paths[-1].name}?" not in shot:
            return unknown
        self.touch(now=f"Looking at the picture myself first: {job['title']}")
        assert self.folder is not None
        look = self._safely(picture_judge.small, paths[-1], self.folder / "work" / "look.jpg")
        idea = self.template.get("idea") or {}

        def make(who: dict) -> list[dict]:
            if not who["sees"] or not look:
                raise AutobuildError("this AI has no eyes")
            return picture_judge.messages(f"{idea.get('name') or ''}: {idea.get('one_line') or ''}", f"{job['title']}. {job.get('plain') or ''}", seen,
                                          self.deps.image_part(who["provider"], look), self._safely(picture_judge.doubts, census, gone) or ())
        found = self.ask("picture_judge", make, picture_judge.read, max_tokens=400, worth_waiting=False, once=True)
        return unknown if found is None else found

    def _look_at_it_first(self, job: dict, earlier: list[dict], shot: str | None, seen: str) -> tuple[str | None, str]:
        """No picture goes to the owner that nobody has looked at. What is broken on it goes back to the writer once, when this part
        worked at the first go; what stays broken is said with the picture, and the test at the end has to answer it. So it does when
        nobody could look a second time: a repair that nobody has seen is no repair yet."""
        found, repaired = self._broken_on(job, shot, seen), False
        if found and not job.get("problem") and self.data.get("mended_parts", 0) < MENDED_PARTS and not self._no_more_writing():
            self.data["mended_parts"] = self.data.get("mended_parts", 0) + 1
            self.log(f"seen on the picture of {job['title']!r}: {found}")
            self.touch(now=f"Something on it isn't right yet, so I'm repairing it: {found['what']}")
            try:
                result, _problem = self._code(picture_judge.order(found, job["title"]), tries=SMALLER_TRIES)
            except (_NoMoney, _NoCoder):
                result = None       # the next part meets the same and says it
            if result:
                fresh = self._safely(self._picture_of, job, earlier)
                again = self._broken_on(job, *fresh, found) if fresh else None
                if fresh and again == {}:
                    return fresh
                (shot, seen), found, repaired = fresh or (shot, "This picture is from before the repair."), again or found, again is None
        if not found:
            return shot, seen
        known = self.data.setdefault("seen_broken", [])
        for entry in picture_judge.faults(found, job["title"]):
            known[:] = [*(item for item in known if agents.same(item) != agents.same(entry)), entry][-8:]
        if repaired:
            return shot, f"{seen} This wasn't right, and I've repaired it: {found['what']} I'll check it again when I play the game."
        return shot, f"{seen} One thing on it isn't right yet: {found['what']} I've put it on my list."

    def _shoot_the_map_of(self, job: dict, earlier: list[dict]) -> str | None:
        """A picture of the map a part has just added. A plain picture would show the first one again."""
        name, adapter = self._map_of(job, earlier), self.deps.adapter(self.engine)
        if not name or not hasattr(adapter, "film"):
            return None
        self._package()
        assert self.folder is not None
        frames = self.folder / "work" / "map"
        try:
            pictures = sorted(self._take(adapter, frames, "play", MAP_SHOT_SECONDS, _on_map(name)).glob("*.png"))
            return self._keep_shot(pictures[-1]) if pictures and not _empty_picture(pictures[-1]) else None
        finally:
            shutil.rmtree(frames, ignore_errors=True)

    def _show(self, url: str | None, caption: str) -> None:
        if url:
            self.tell(caption, kind="image", url=url, caption=caption)
        else:
            self.tell(caption, status="done")

    def _package(self) -> None:
        """Make the packaged game match the code (Godot is only checked, not packed)."""
        if self.data.get("stale"):
            self._build(self.deps.adapter(self.engine))

    # -- 5 test ------------------------------------------------------------------
    def _do_test(self) -> str:
        if not self._worth_testing():
            self.step("test")["state"] = "skipped"
            return "Nothing new to test"
        pictures = len(self.data.get("shots") or [])
        self._end_trial()
        for done in ("repairs", "polish", "standards", "mended"):   # what was tried on an earlier version does not count for this one
            self.data.pop(done, None)
        known = self.data.get("before_serious") or [] if self.change else []
        known = [*known, *(item for item in self.data.get("seen_broken") or () if agents.same(item) not in set(map(agents.same, known)))]
        self.data["review"] = self._test_once(PLAY_SECONDS, known)
        self.data.pop("seen_broken", None)
        review = self.data["review"]
        serious = [item for item in review["problems"] if item["bad"] >= 2 and not item.get("old")]
        known = sum(item["bad"] >= 2 for item in review["problems"]) - len(serious)
        # Nobody wants to hear what works well about a game he cannot play.
        works = 0 if any(item["bad"] >= 3 for item in serious) else len(review["works"])
        self.tell((f"{self._player()} has played your game. " if review.get("played") else "")
                  + (f"{works} things already work well. " if works > 1 else "")
                  + (f"{len(serious)} thing{'s need' if len(serious) != 1 else ' needs'} fixing."
                     if serious else "Your change broke nothing." if known else "Nothing serious needs fixing.")
                  + self._where_tested(review),
                  status="done")
        shots = self.data.get("shots") or []
        if len(shots) > pictures + 1:  # the first one is only the start of the game
            self._show(shots[-1][1], f"{self._player()} in the middle of playing it.")
        return ""

    def _worth_testing(self) -> bool:
        """A change that didn't work left the game exactly as it was."""
        return not self.change or any(job["state"] == "done" for job in self.data["jobs"])

    def _player(self) -> str:
        return {"jev": "Jev, the test player,", "rounds": "The test player"}.get(
            self.data.get("player"), "A simple test player")

    def _test_part(self, part: float) -> float | None:
        """Playing again after a repair must not move the bar of the repairs."""
        return part if self.step("test")["state"] == "now" else None

    def _test_once(self, seconds: int, before: list[dict] = (), was: dict | None = None,
                   look: list[list[str]] = (), worked_on: list[str] = ()) -> dict:
        """Start it, look at it, play it, judge it.

        ``before``: problems known so far, ``was``: the review of the version before, ``look``: some of its
        pictures, to compare the subjects that were ``worked_on``.
        """
        adapter, store = self.deps.adapter(self.engine), self.deps.store()
        self.touch(now="Starting the game to see how it looks")
        self._safely(self._package)
        shot = self._safely(self._shoot)
        facts = {"starts": bool(shot), "by": None, "seconds": 0, "calls": 0, "offered": {},
                 "choices": {}, "no_effect": [], "events": [], "crashed": False, "final": None, "empty": []}
        facts["blank"] = bool(shot and _empty_picture(self._shot_paths()[-1]))
        if not shot and hasattr(adapter, "smoke"):
            smoke = self._safely(adapter.smoke, store, self.project_id)
            facts["starts"] = bool(smoke and smoke.get("ok"))
        self._check_stop()
        known = was or {"own_tests": self.data.get("before_own_tests")}
        proven = (self._safely(self._check_the_rules, adapter, known) or {}) if facts["starts"] else {}
        self._check_stop()
        record, scenes, on_maps = None, [], []
        if facts["starts"]:
            record, by = self._play(seconds)
            if record:
                facts.update(agents.play_facts(record, by=by), starts=True)
                self.data["player"] = by
                self.data["maps"] = quality.film_maps(record)
                self.data["standards"] = record.get("standards") or self.data.get("standards")
                moves = self._replay(record)
                if len(moves) >= len(self.data.get("best_play") or []):
                    self.data["best_play"] = moves
                self._check_stop()
                on_maps = self._safely(self._map_pictures, record) or []
                if not on_maps:
                    self.touch(now="Taking pictures while it is being played",
                               part=self._test_part(0.6))
                    scenes = self._safely(self._scenes, adapter, moves) or self._good_stills(record)
        self._check_stop()
        self.touch(now="Looking closely at what happened", part=self._test_part(0.8))
        opening = [path for path in self._shot_paths() if shot and f"/{path.name}?" in shot]
        shots = [(path, "the start of the game") for path in opening]
        shots += on_maps or [(path, "") for path in scenes[:4 - len(opening)]]
        facts["censuses"] = [bodies.named(census, self.template) for census in quality.censuses(record)]
        self.data["ended_maps"] = sorted({*(self.data.get("ended_maps") or []), *(
            str(item.get("map") or "") for item in quality.rounds(record)
            if str(item.get("result")) in ENDED and not item.get("failed"))})
        found = self._faults(record or {}, facts["censuses"])
        facts["faults"] = [item for item in found if not item.get("hint")]
        facts["hints"] = [item for item in found if item.get("hint")]     # only for the reviewer to look at
        facts["measured"] = self._measured(record or {}, facts["censuses"]) + (proven.get("measured") or [])
        facts["faults"] += proven.get("faults") or []
        if self.engine == "bevy":
            self._faults_of_the_screen(facts)
        rows = self._safely(self._ledger, record) or []
        review = self._review(facts, shots[:REVIEW_PICTURES], before, rows, was or {}, look, worked_on)
        review["shots"] = [[str(path), label] for path, label in shots[:REVIEW_PICTURES]]
        rule_check.keep(review, proven, known)
        review.update(played=bool(record and facts["calls"]), crashed=facts["crashed"], starts=facts["starts"],
                      measured=facts["measured"], cut_short=bool(record and record.get("cut_short")),
                      events=facts["events"][-20:], seconds=facts["seconds"], calls=facts["calls"])
        if far := self._safely(quiet_play.owner_line, record or {}, self.template, self._german()):
            review["how_far"] = far         # no round of cards, no day, no chapter came to its end: how far it came, and why
        if wish := winning.wish(record, str(game_kinds.of(self.template).get("id") or "")):
            review["wish"] = wish
        if self.change:
            self._name_old_problems(review)
        self.log("verdict: " + json.dumps({key: value for key, value in review.items() if key not in rule_check.KEYS}, ensure_ascii=False)[:12000])
        return review

    def _check_the_rules(self, adapter: Any, was: dict) -> dict:
        """What this version proves about itself without a picture: the writer's own tests, and quick rounds at a table (rule_check)."""
        if self.engine != "bevy":
            return {}
        self.touch(now="Trying the rules of the game by themselves")
        code = {name: path.read_text(encoding="utf-8", errors="replace") for name, path in self._code_files().items()}
        return rule_check.look(
            adapter, self.project_dir / "Bevy", code, template=self.template, state=self.data.setdefault("rules_checked", {}), before=was,
            tried=(_read_json(self._trial) or {}).get("work") or [], hopeless=self.data.setdefault("repairs", {"rounds": 0, "given_up": []})["given_up"],
            exe=self._last_packed().get("executable_path"), port=self.deps.free_port, stop=self._stop.is_set, log=self.log)

    def _name_old_problems(self, review: dict) -> None:
        """A small change stays small: what was wrong before it, or was never looked at before it, is told to the
        owner, who can press "Try to fix it". Only what the change itself broke is repaired right away, and what the
        wish itself complains of: "units stop on the way" is no old fault after a change that was to end just that. The test
        player says so too (by_change), and its word counts when the wish says it in other words than the fault."""
        today = {agents.same(item) for item in self._to_repair()}
        known = {part for item in self.data.get("before_serious") or [] for part in agents.parts(item)}
        looked = self.data.get("before_measured") or []
        for item in review["problems"]:
            if shelf_use.same_complaint(str(self.change), str(item["what"])) or item.get("by_change") is True and agents.parts(item) <= known:
                item["wished"] = True
            elif agents.same(item) not in today and (
                    agents.parts(item) <= known or (item.get("by_change") is False and item["bad"] < 3) or (
                    item.get("by") and item["bad"] < 3 and not all(place in looked for place in item["by"]))):
                item["old"] = True

    def _faults(self, record: dict, censuses: list[dict]) -> list[dict]:
        """What playing and counting prove. Silence is no fault of the code when there is no sound to play."""
        silent = not agents.sound_lines(self.data.get("assets") or [])
        found = [{**item, "by": ["a whole round" if item.get("kind") in ("endless", "too long") else "playing", str(item.get("map") or "")]}
                 for item in record.get("faults") or [] if isinstance(item, dict)]
        own_words = self._safely(hud_step.own_words, self.project_dir) if censuses else None
        for census in censuses:
            found += [{**item, "by": ["counting", str(census.get("map") or "")]}
                      for item in self._safely(self.deps.faults, census, self.template, own_words=own_words) or []]
        found += self._safely(quality.map_faults, record) or []
        # Where a round has once come to its end, nobody may say that it never does.
        ended = self.data.get("ended_maps") or []
        return quality.grouped(item for item in found if item.get("what")
                               and not (silent and item.get("craft") == "sound")
                               and not (item.get("kind") == "endless" and str(item.get("map") or "") in ended))

    @staticmethod
    def _measured(record: dict, censuses: list[dict]) -> list[list[str]]:
        """Where this test looked closely enough to say that an earlier fault is gone. Whether a round ever ends is only known
        when it was not cut short by the end of the test."""
        ended = {str(item.get("map") or "") for item in quality.rounds(record) if not item.get("failed") and (
            str(item.get("result")) in ENDED or item.get("style") != "lose" and not item.get("cut") and item.get("note")
            and quality._number(item.get("seconds")) >= LONG_ROUND_SECONDS)}
        played = {str(item.get("map") or "") for item in quality.rounds(record) if not item.get("failed") and (
            str(item.get("result")) in ENDED or quality._number(item.get("seconds")) >= LONG_ROUND_SECONDS)}
        return [["playing", name] for name in sorted(played | {""} if played else ())] \
            + [["a whole round", name] for name in sorted(ended)] \
            + [["counting", str(item.get("map") or "")] for item in censuses
               if quality._number(item.get("seconds")) >= COUNTED_SECONDS]

    def _code_texts(self) -> dict[str, str]:
        """The code of the game, and "hud.json" when DEX draws its screen. That file is no code: the list of promises leaves it out."""
        texts = {name: path.read_text(encoding="utf-8", errors="replace")
                 for name, path in self._code_files().items()}
        screens = self.project_dir / SOURCE_DIRS[self.engine][0] / "assets" / "hud" / "hud.json"
        if screens.is_file():
            texts["hud.json"] = screens.read_text(encoding="utf-8", errors="replace")
        return texts

    def _map_pictures(self, record: dict) -> list[tuple[Path, str]]:
        """What the test player photographed, one picture of every map in turn, with a word on each. A page of the menus that was
        opened has to be among them: the reviewer cannot judge what he does not see."""
        shots = [{**item, "path": self.project_dir / item["path"]} for item in quality.pictures(record)]
        played = play_pictures.for_the_examiner([item for item in shots if item["path"].is_file() and (item["what"] == "play" or not _empty_picture(item["path"]))],
                                                [row for row in record.get("menus") or [] if isinstance(row, dict)], REVIEW_PICTURES - 1,
                                                self.project_dir / "live-tests", self._screen_is_drawn())
        if played:
            for name in dict.fromkeys(item["map"] for item in shots if item["what"] == "play"):      # the chat shows one of each map
                self._safely(self._keep_shot, next((path for path, label in played if label.startswith(f"{name}, the play") and play_pictures.shows_play(label)), None))
            return played
        telling = {"fight": "in the middle of a fight", "goal": "at the goal", "start": "the start of a round",
                   "won": "after winning", "lost": "after losing", "late": "late in the round", "menu": "a menu"}
        opened = {str(row.get("page")): str(row.get("opened_by")) for row in record.get("menus") or []
                  if isinstance(row, dict) and row.get("what") in ("page", "pause") and row.get("picture")}
        maps: dict[str, list[tuple[int, Path, str]]] = {}
        pages: list[tuple[Path, str]] = []
        for item in quality.pictures(record):
            path = self.project_dir / item["path"]   # a whole path stays as it is
            if path.is_file() and not _empty_picture(path):
                name, what, page = item["map"], item["what"], item.get("page")
                if name == "menu" and page in opened:
                    pages.append((path, f"the page \"{page}\" of the menus, just opened with \"{opened[page]}\""))
                    continue
                rank = list(telling).index(what) if what in telling else len(telling)
                label = [part for part in ("" if name == "menu" else name, (f"the page \"{page}\" of the menus" if page else "") or telling.get(what) or (
                    f"a menu, after \"{what.replace('_', ' ')}\"" if name == "menu" else what)) if part]
                maps.setdefault(name, []).append((rank, path, ", ".join(label)))
        out: list[tuple[Path, str]] = []
        # A menu says least about the game: it comes first in the chat, whose last picture is shown big.
        rows = [sorted(maps[name], key=lambda item: item[0]) for name in sorted(maps, key=lambda name: name != "menu")]
        for turn in range(max(map(len, rows), default=0)):
            out += [(items[turn][1], items[turn][2]) for items in rows if turn < len(items)]
        for items in rows:   # the chat shows one of each map
            self._safely(self._keep_shot, items[0][1])
        if not pages:
            return out[:REVIEW_PICTURES - 1]
        # They come right after the first picture of every map, so that an AI that takes fewer pictures sees some of them too. The
        # main menu is what the picture of the start shows already, and that the pause ends is proven by the clock.
        pages.sort(key=lambda item: item[1].startswith('the page "pause"'))
        first = [item for item in out[:len(rows)] if item[1] != "a menu" and "main menu" not in item[1]]
        rest = [item for item in out if item not in first]
        room = max(0, REVIEW_PICTURES - 1 - len(first) - bool(rest))
        some = min(MENU_PICTURES, room)
        return [*first, *pages[:some], *rest, *pages[some:]][:REVIEW_PICTURES - 1]     # a game of one map leaves room for more of them

    def _play(self, seconds: int) -> tuple[dict | None, str]:
        """Play whole rounds on every map, the end of the time with Jev if he is there.

        A game in which no round can be played is at least tried for a minute.
        """
        goals = agents.goals(self.template, self.change)
        only = None
        if self._to_repair():
            seconds = min(seconds, SHORT_PLAY_SECONDS)
        elif self.change:
            only = self._maps_of_the_change()
            seconds = min(seconds, CHANGE_PLAY_SECONDS if len(only) < 2 else SHORT_PLAY_SECONDS)
        job_id = None
        self.data["jev_too_dear"] = False
        if self._safely(self.deps.jev_ready):
            try:
                job_id = self._reserve("vision_critic", "text", JEV_RESERVE_USD, "test player",
                                       provider="typesafe", model="jev")
            except Exception as exc:  # noqa: BLE001 - mostly the limit; playing goes on without
                self.data["jev_too_dear"] = self._room() < JEV_RESERVE_USD
                self.log(f"Jev can't be paid, the simple player takes over: {exc}")
        try:
            return self._play_rounds(seconds, goals, only, job_id)
        finally:
            aside = self.data.pop("jev_money", None)
            if aside:       # also when somebody pressed stop: every try that was paid for counts
                self._safely(self._settle, aside["job"], aside["spent"], note="test player")

    def _maps_to_measure(self) -> list[str] | None:
        """Maps with a fault that only a whole round can show to be gone. A round that is cut short leaves it open for ever."""
        known = [item for item in (self.data.get("review") or {}).get("problems") or []
                 if item["bad"] >= 2 and item.get("kind") in ("endless", "too long", "stuck", "stands still")]
        return list(dict.fromkeys(str(place[1]) for item in known for place in item.get("by") or [] if len(place) > 1 and place[1])) or None

    def _play_rounds(self, seconds: int, goals: list[str], only: list[str] | None,
                     job_id: str | None) -> tuple[dict | None, str]:
        def try_it(policy: str, extra: dict) -> tuple[dict | None, Exception | None]:
            if job_id:
                self.data["jev_money"] = {**(self.data.get("jev_money") or {"job": job_id, "spent": 0.0}), "was": (
                    self._safely(self.deps.last_play, self.project_dir) or {}).get("run_id")}
                self.touch()
            record, error = self._play_once(policy, {"seconds": seconds, **extra})
            if self.data.get("jev_money"):
                self.data["jev_money"]["spent"] = round(self.data["jev_money"]["spent"] + self._jev_cost(record), 6)
            return record, error

        for policy in ("rounds", "bridge"):
            now = "The test player is playing your game, every map to the end"
            if policy != "rounds":
                now = "A simple test player is trying your game"
            elif only and len(maps := self._map_names()) > 1:
                now = f"The test player is trying your change on {'every map' if len(only) == len(maps) else cast_fetch._and(only)}"
            self.touch(now=now, part=self._test_part(0.2))
            # The test player knows the promises by itself; only a change has to be told to it.
            extra = {"template": self.template, "standards": self.data.get("standards"), "maps": only, "again": self._maps_to_measure(), "jev_seconds": JEV_SECONDS if job_id else 0,
                     "goals": goals[:1] if self.change else None} \
                if policy == "rounds" else {"seconds": min(seconds, SIMPLE_SECONDS), "goals": goals}
            record, error = try_it(policy, extra)
            if self._closed_from_outside(record):
                self.log("another program closed the game in the middle of the test; it is played once more")
                self.touch(now="Another program closed the game. I'll test it again in a moment")
                self._pause(self.deps.service_waits[1])
                again, error = try_it(policy, extra)
                record = again or record
                if self._closed_from_outside(record) and record["exit_code"] != 1:
                    record = {**record, "closed_by_itself": False, "cut_short": True}
            self._check_stop()
            if record and not error or (record and any(
                    item.get("choice") for item in record.get("actions") or [])):
                rounds = [item for item in quality.rounds(record) if not item.get("failed")]
                played = bool(rounds)
                self.data["tried_on"] = list(dict.fromkeys(str(item.get("map") or "") for item in rounds))
                return record, "jev" if record.get("jev") else "rounds" if played else "bridge"
        return None, ""

    def _play_once(self, policy: str, extra: dict) -> tuple[dict | None, Exception | None]:
        before = (self._safely(self.deps.last_play, self.project_dir) or {}).get("run_id")
        try:
            return self.deps.play(
                self.deps.store(), self.project_id, record=False, policy=policy,
                bridge_url=f"http://127.0.0.1:{self.deps.free_port()}", still_interval=10.0,
                cancel=self._stop.is_set, **extra), None
        except Exception as exc:  # noqa: BLE001 - what it saw until then still counts
            self.log(f"playing with {policy}: {type(exc).__name__}: {exc}")
            last = self._safely(self.deps.last_play, self.project_dir)
            return (last if last and last.get("run_id") != before else None), exc

    @staticmethod
    def _closed_from_outside(record: dict | None) -> bool:
        """Somebody ended the program from the task list, another project needed the graphics card, or its driver gave up."""
        record = record or {}
        printed = str(record.get("printed") or "").lower()
        if record.get("closed_by_itself") and game_log.CARD in str(record.get("log") or ""):
            return True
        return bool(record.get("closed_by_itself")) and "panicked" not in printed and (
            record.get("exit_code") in CLOSED_FROM_OUTSIDE
            # The task list ends a program with a 1, and so does a game that gives up, which says why.
            or record.get("exit_code") == 1 and "error" not in printed)

    def _maps_of_the_change(self) -> list[str]:
        """The maps the change speaks of; else the first one, because a small change is tested quickly.

        "On all three maps, above all on Ruined City" speaks of all of them. And where a part of the game was
        exchanged for a finished one, every map has to show that it works there: one minute on one map proved nothing.
        """
        maps = self._map_names()
        if _EVERY_MAP.search(str(self.change)) or any(
                job.get("exchange") and job.get("state") == "done" for job in self.data.get("jobs") or []):
            return maps
        named = [name for name in maps if name.lower() in str(self.change).lower()]
        return named or maps[:1]

    def _where_tested(self, review: dict) -> str:
        """After a change that was tried on some of the maps only: which ones. Nobody should think that all were played."""
        maps = self._map_names()
        if not self.change or len(maps) < 2 or not review.get("played"):
            return ""
        tried = [name for name in maps if name in (self.data.get("tried_on") or [])]
        return f" This was a short test on {cast_fetch._and(tried)} only." if tried and len(tried) < len(maps) else ""

    def _scenes(self, adapter: Any, moves: list[list]) -> list[Path]:
        """The tester's moves played once more in front of the game's own camera.

        A window cannot always be photographed from outside, the game itself can.
        """
        if not moves or not hasattr(adapter, "film"):
            return []
        assert self.folder is not None
        frames = self.folder / "work" / "scenes"
        shutil.rmtree(frames, ignore_errors=True)
        frames.mkdir(parents=True)
        seconds = min(SCENE_SECONDS, max(4, moves[-1][0] + 2))
        try:
            shot = adapter.film(self.deps.store(), self.project_id, kind="play",
                                frames=round(seconds * SCENE_FPS), fps=SCENE_FPS,
                                actions=[tuple(item) for item in moves], out_dir=frames)
            pictures = sorted(Path(shot.get("frames_dir") or frames).glob("*.png"))
            count = len(self.data.get("shots") or [])
            for part in (0.35, 0.7, 1.0) if len(pictures) > 2 else ():
                self._keep_shot(pictures[round((len(pictures) - 1) * part)])
            return self._shot_paths()[count:]
        finally:
            shutil.rmtree(frames, ignore_errors=True)

    @staticmethod
    def _good_stills(record: dict | None) -> list[Path]:
        """Pictures taken while playing, without the blank ones some windows give."""
        paths = [Path(str(item.get("path") or "")) for item in (record or {}).get("stills") or []]
        good = [path for path in paths if path.is_file() and not _empty_picture(path)]
        return good[1:2] + good[-1:] if len(good) > 2 else good

    @staticmethod
    def _replay(record: dict) -> list[list]:
        """The actions worth filming, closer together than a careful tester plays them."""
        items = [item for item in record.get("actions") or []
                 if item.get("choice") and not item.get("watched")]
        items, start = _Run._best_round(record, items)
        useful = [item for item in items if item.get("changed")] or [
            item for item in items if "wait" not in str(item["choice"]).lower()]
        out, clock, last, on_the_way = start, 1.0, None, {}
        for item in useful:
            at, name = float(item.get("at") or 0), str(item["choice"])
            if "_to_" in name or "_away_" in name:   # a film in which everybody turns round all the time shows nothing
                who = name.partition("_")[0]
                if clock - on_the_way.get(who, -JOURNEY_SECONDS) < JOURNEY_SECONDS:
                    continue
                on_the_way[who] = clock
            if last is not None:
                clock += min(1.6, max(0.6, at - last))
            last = at
            if clock > REPLAY_SECONDS - 1:
                break
            out.append([round(clock, 2), str(item["choice"])])
        return out

    @staticmethod
    def _best_round(record: dict, items: list[dict]) -> tuple[list[dict], list[list]]:
        """The actions of the one round that is worth a film, and what the film has to begin with.

        A film starts where the game starts. So it is a round on a map that can be started by its name,
        or the first round, together with the way through the menus.
        """
        rounds = [(number, item) for number, item in enumerate(quality.rounds(record), 1)
                  if not item.get("failed") and any(one.get("round") == number for one in items)]
        maps = quality.film_maps(record)
        if maps:
            rounds = [(number, item) for number, item in rounds if item.get("map") in maps]
        if not rounds:
            return items, [[-10.0, f"{START_MAP}{maps[0]}"]] if maps else []
        number, best = max(rounds, key=lambda pair: (
            pair[1].get("style") != "lose", pair[1].get("result") == "won", pair[1].get("map") in maps[:1], -pair[0])) \
            if maps else rounds[0]
        mine = [item for item in items if item.get("round") == number]
        if maps:
            return mine, [[-10.0, f"{START_MAP}{best['map']}"]]
        first = items.index(mine[0])
        return [item for item in items[:first] if not item.get("round")] + mine, []

    def _review(self, facts: dict, shots: list[tuple[Path, str]], before: list[dict],
                rows: list[dict], was: dict, look: list[list[str]] = (), worked_on: list[str] = ()) -> dict:
        chat = self.deps.chat_folder(self.session_id)
        approved = self._safely(hud_step.picture, self.project_dir, chat)
        wished = [(path, "") for path in self.pictures[:1 if approved else 2]]
        earlier = [(Path(path), label) for path, label in look if worked_on and Path(path).is_file()]
        brief = self.deps.template().brief(self.template, limit=60_000)  # all of it, nothing cut off
        # Pictures that were really sent, in the order in which reviewer_messages numbers them: of the game, of its approved
        # screen, of the wish, of the version before.
        counts, shown = [0, 0, 0, 0], []
        silent = [] if agents.sound_lines(self.data.get("assets") or []) else [
            "All sound and music: nobody has found sound files for this game yet, and code alone cannot make them"]
        silent = silent or [f"The sound \"{row['name']}\": no file was found for it. That is no job for the developer"
                            for row in self._no_sound_for(rows)]

        def make(who: dict) -> list[dict]:
            parts, labels, old = [], [], []
            counts[:], shown[:] = (0, 0, 0, 0), []
            if who["sees"]:
                many = who["provider"] in SEEING
                for index, images in enumerate((shots if many else shots[:FEW_PICTURES], [(approved, "")] if approved else [],
                                                wished, earlier if many else [])):
                    for path, label in images:
                        part = self._safely(self.deps.image_part, who["provider"], path)
                        if part:
                            parts.append(part)
                            counts[index] += 1
                            labels += [label] if index == 0 else []
                            shown.append(label)
                            old += [label] if index == 3 else []
            messages = agents.reviewer_messages(
                brief=brief, template=self.template, facts=facts, shots=counts[0],
                pictures=counts[2], lost=self.data["lost"] + silent, change=self.change,
                before=before, ledger=quality.ledger_text(rows), labels=labels, grades=was.get("grades"),
                earlier=old, worked_on=list(worked_on) if old else [], screen_shown=bool(counts[1]),
                screen=self._safely(hud_step.for_reviewer, self.project_dir, chat, shown=bool(counts[1]), code=self._code_texts()) or "")
            if work := owner_notes.for_the_judge(self.data.get("screen_work")):
                messages[-1]["content"] += work
            if parts:
                text = messages[-1]["content"]
                messages[-1] = {"role": "user", "content": [{"type": "text", "text": text}, *parts]}
            return messages

        review = self.ask("vision_critic", make, max_tokens=7000,
                          parse=lambda text: agents.parse_review(text, {**facts, "labels": list(shown), "of_game": counts[0], "heard": rows}, before))
        review = review or agents.own_review(facts)
        review["saw_pictures"] = bool(review["by_ai"] and counts[0])
        review["compared"] = {key: said for key, said in (review.get("compared") or {}).items()
                              if counts[0] and counts[3] and key in worked_on}
        rows = quality.mark_seen(rows, review.pop("seen", None), counts[0] if review["by_ai"] else 0)
        rows = quality.carried(rows, was.get("rows") or self.data.get("before_rows"))
        proven = {row["id"] for row in rows if row["state"] == quality.YES}
        review.update(rows=rows, not_checked=[item for item in review["not_checked"] if item not in proven],
                      grades=quality.settle(review.get("grades"), rows, facts["faults"],
                                            saw_pictures=review["saw_pictures"]))
        if not self.change or self._to_repair():        # nobody exchanges the sounds of a game whose owner asked for something else
            listed = " ".join(item["what"] for item in review["problems"]).lower()
            better = self._safely(sound_mend.faults, self.template, self.data.get("assets") or []) or []
            review["problems"] += [item for item in better if item["wish"].lower() not in listed]
        fault_places.settle(review["problems"], hud_step.of_the_game(self.project_dir / "Bevy"), before,
                            lambda what: cast_fetch.is_about(what, self.data.get("template") or {}))
        return review

    @staticmethod
    def _no_sound_for(rows: list[dict] | None) -> list[dict]:
        """Promised sounds for which there is no file. Only a new search helps, and every build begins with one."""
        return [row for row in rows or [] if row["kind"] in ("sound", "music") and row["handed"] is False and row["state"] == quality.NO]

    # -- 6 fix ---------------------------------------------------------------------
    def _do_fix(self) -> str:
        if not self.data.get("review"):
            self.step("fix")["state"] = "skipped"
            return ""
        done = self._judge_what_waits() + self._repair() + self._polish()
        left = sum(item["bad"] >= 2 for item in self.data["review"]["problems"])
        if left:
            return f"{left} thing{'s' if left != 1 else ''} not right yet"
        return "" if done else "Nothing to fix"

    def _repair(self) -> int:
        """What is broken, the worst first. Returns how many rounds stayed in the game.

        Every fault goes where it can be repaired (fault_places): the file of the screen first, then the code gets what is left. A round
        in which nothing could be changed is none.
        """
        tried, fixed = self.data.setdefault("repairs", {"rounds": 0, "given_up": []}), 0
        drawn = self._screen_is_drawn()
        while tried["rounds"] < MAX_FIX_ROUNDS:
            review = self.data["review"]
            tries = tried.setdefault("tries", {})
            ways = tried.setdefault("ways", {agents.same(item): item["ways"] for item in self._to_repair() if item.get("ways")})
            open_ones = [item for item in self._placed(review["problems"]) if not item.get("unsure") and not item.get("old")
                         and (drawn or not item.get("no_code")) and agents.same(item) not in tried["given_up"]
                         and not fault_places.used_up(item, ways.get(agents.same(item)) or (), screen=drawn)]
            waiting = [item for item in open_ones if item["bad"] >= 2]
            if not waiting or self._no_more_writing():
                break
            on_screen, others = fault_places.share_out(waiting, ways, agents.same, screen=drawn)
            if on_screen:       # small things on it cost nothing extra now
                on_screen += fault_places.share_out([item for item in open_ones if item["bad"] < 2], ways, agents.same, screen=drawn)[0]
                on_screen = on_screen[:hud_mend.MOST_FAULTS]
            # Another recording costs nothing extra either, and what of it needs code waits until there is room.
            others += [item for item in fault_places.share_out([item for item in open_ones if item["bad"] < 2], ways, agents.same, screen=drawn)[1]
                       if item["at"] == fault_places.SOUNDS]
            # What two repairs did not help makes room for what nobody has tried yet.
            others.sort(key=lambda item: _tries(tries, item) >= 2)
            self._check_stop()
            tried["rounds"] += 1
            number = tried["rounds"]
            self.touch(now=f"Fixing: {(on_screen or others)[0]['what']}", note=f"Round {number}",
                       part=(number - 1) / (MAX_FIX_ROUNDS + MAX_POLISH_ROUNDS))

            def for_the_code(left: list[dict], sure: int) -> tuple[list[dict], Callable[[str, str], str]]:
                work = left[:sure] + (left[sure:] + others)[:max(0, FIXES_PER_ROUND - sure)]
                if all(item.get("at") == fault_places.SOUNDS and item["bad"] < 2 for item in work):
                    work = []       # nobody is paid for a small sound alone
                return work, lambda screen, models: agents.fix_text(work, review.get("events") or [], limit=self.deps.coder_limit(), screen=screen, models=models)

            def say(work: list[dict]) -> None:
                for part in {part for item in work for part in agents.parts(item)}:
                    tries[part] = tries.get(part, 0) + 1
                serious = [item for item in work if item["bad"] >= 2]
                self.tell_once(f"fix {number}", ("I'm fixing this now:\n" if len(waiting) <= len(serious) else
                                                 f"There are {_word(len(waiting))}. I start with {'this one' if len(work) == 1 else 'these ' + _word(len(work))}:\n")
                               + "\n".join(f"- {item['what']}" for item in work))
            fixed += self._try_out("repairs", on_screen, (others,), for_the_code, say)
        return fixed

    def _polish(self) -> int:
        """The weakest sides of a game that runs, and promises it does not keep. Returns the rounds that stayed.

        A round that makes something serious worse is thrown away, and one that lifts
        nothing is the last. The owner's own changes are left as he asked for them, unless he
        asked to repair the game.
        """
        tried, kept = self.data.setdefault("polish", {"rounds": 0, "given_up": []}), 0
        wanted, drawn = not self.change or self._to_repair(), self._screen_is_drawn()
        while tried["rounds"] < MAX_POLISH_ROUNDS and wanted and not tried.get("enough"):
            review = self.data["review"]
            weak = [item for item in quality.weakest(review.get("grades"), review.get("rows"), drawn=drawn, template=self.template)
                    if agents.same(item) not in tried["given_up"]][:POLISH_PER_ROUND]
            if not weak or not review["starts"] or review["crashed"] or self._no_more_writing():
                break
            for item in weak:       # a better screen is made in its file; what of it is the code's, the designer says
                first = [] if item.get("kind") else [fault_places.SCREEN] if drawn and item["craft"] == "hud" else [fault_places.SOUNDS] if item["craft"] == "sound" else \
                    [fault_places.MODELS] if item["craft"] in ("look", "variety", "maps") and cast_fetch.names_things(item["fix"]) else []      # "a toy car for Pip"
                item.update(lift=True, **{"in": [*first, fault_places.CODE]})
            hopeless = {*tried["given_up"], *(self.data.get("repairs") or {}).get("given_up", ())}
            small = [item for item in self._placed(review["problems"]) if item["bad"] == 1 and agents.same(item) not in hopeless]
            on_screen, others = fault_places.share_out([*weak, *small], {}, agents.same, screen=drawn)
            order = [agents.same(item) for item in weak]        # the weakest first, wherever it is made better
            small, others = [item for item in others if agents.same(item) not in order], [item for item in others if agents.same(item) in order]
            small = [*filter(None, [review.get("wish")]), *small]       # what helps the test costs nothing extra now
            self._check_stop()
            tried["rounds"] += 1
            number = tried["rounds"]
            self.touch(now=f"Making it better: {weak[0]['what']}", note=f"Making it better, round {number}",
                       part=(MAX_FIX_ROUNDS + number - 1) / (MAX_FIX_ROUNDS + MAX_POLISH_ROUNDS))

            def for_the_code(left: list[dict], _sure: int) -> tuple[list[dict], Callable[[str, str], str]]:
                work = sorted(others + left, key=lambda item: order.index(agents.same(item)) if agents.same(item) in order else len(order))
                return work, lambda screen, models: agents.polish_text(work, small=small, limit=self.deps.coder_limit(), screen=screen, models=models)

            def say(work: list[dict]) -> None:
                self.tell_once(f"polish {number}", "Now I'm working on the weakest sides of the game:\n" + "\n".join(
                    f"- {craft_words.german(item['what']) if self._german() else item['what']}" for item in work))
            kept += self._try_out("polish", on_screen, (others, small), for_the_code, say, small)
        return kept

    def _no_more_writing(self) -> bool:
        return bool(self.data.get("out_of_money") or self.data.get("coder_gone") or self._out_of_time())

    # -- a new version is on trial until a test has judged it ----------------------------
    @property
    def _trial(self) -> Path:
        assert self.folder is not None
        return self.folder / "trial.json"

    def _end_trial(self) -> None:
        if self.folder:
            prove_again.drop((_read_json(self._trial) or {}).get("version"))
            self._trial.unlink(missing_ok=True)
            import_keep.drop(self._models_of_before)

    def _go_back(self, why: str) -> None:
        """A version on trial that nobody has judged to the end does not stay: the one from before comes back, its code and its screen."""
        trial = _read_json(self._trial) if self.folder and self.project_id else None
        if trial and isinstance(trial.get("files"), dict):
            engine = str(trial.get("engine") or self.engine)
            now = {name: path.read_text(encoding="utf-8", errors="replace") for name, path in self._code_files(engine).items()}
            other = trial["files"] != now
            self._from_here_on_back(trial)
            if other:
                self._put_code(trial["files"], engine)
            if self._put_back(trial) or other:
                self.log(f"a new version was never judged, and {why}: the version from before is back")
                self.data["stale"] = True
        self._end_trial()

    def _from_here_on_back(self, trial: dict) -> None:
        """Written down before the first file is put back: when the power goes in the middle, half of the old version and half of the new one
        lie there, and that is never tested as if it were one (see _judge_what_waits)."""
        trial["back"] = True
        _write_json(self._trial, trial)

    def _put_back(self, trial: dict) -> bool:
        """All that is no code: the screen and the models as they were before this trial. True when the game had others."""
        return any([self._put_models_back(trial), self._put_screen_back(trial)])

    def _put_screen_back(self, trial: dict) -> bool:
        """The file of the screen and the screen of the chat as they were before this trial, and its sounds. True when the game had another screen."""
        if trial.get("sounds"):
            self._safely(self._put_sounds_in, trial["sounds"])
        other = self._safely(hud_step.put_back, self.project_dir, self.deps.chat_folder(self.session_id), self.template, trial.get("screen"))
        self.data["stale"] = self.data.get("stale") or bool(other)
        return bool(other)

    def _keep_look(self, review: dict) -> list[list[str]]:
        """Three pictures of the version that is about to be changed, for the comparison afterwards."""
        shots = [(Path(path), label) for path, label in review.get("shots") or [] if "menu" not in label]
        first = {label.partition(",")[0]: (path, label) for path, label in reversed(shots)}
        chosen = [*first.values(), *(shot for shot in shots if shot not in first.values())][:3]
        folder, out = self.folder / "before", []
        shutil.rmtree(folder, ignore_errors=True)
        folder.mkdir(parents=True, exist_ok=True)
        for number, (path, label) in enumerate(chosen, 1):
            if path.is_file():
                shutil.copyfile(path, folder / f"{number}{path.suffix}")
                out.append([str(folder / f"{number}{path.suffix}"), label])
        return out

    def _try_out(self, kind: str, on_screen: list[dict], others: tuple[list[dict], ...], for_the_code: Callable, say: Callable[[list[dict]], None],
                 also: list[dict] = ()) -> int:
        """First DEX changes the file of the screen and the choice of the sounds and fetches the models that are missing, then the coder does
        what is left; then a test says whether it helped. 1 when the new version stays, else 0.

        ``others``: the lists of what does not belong to the screen; what another recording has settled is taken out of them.
        ``for_the_code(left, sure)`` = (work, text of the job for what the screen has): ``left`` is what the screen leaves to the code, and
        the first ``sure`` of it belong to what has just changed there, so they cannot wait for another round. ``also``: small things the
        coder hears of beside his work.
        ``say`` tells the owner what is worked on. A test takes many minutes, and DEX may be stopped or restarted in the middle of it. So the
        version from before, its code, its screen and its models, lies in a file until the new one is judged. A round that could change nothing does
        not count, and what it could not reach is given up.
        """
        tried = self.data[kind]
        trial = {"kind": kind, "engine": self.engine, "files": self._copy_code(), "work": [], "names": [], "parts": [], "worked_on": [], "ways": {},
                 "screen": self._safely(hud_step.keep, self.project_dir, self.deps.chat_folder(self.session_id)), "ready": False,
                 "look": (self._safely(self._keep_look, self.data["review"]) or []) if kind == "polish" else [],
                 "before": {key: deepcopy(self.data.get(key)) for key in ("shots", "best_play", "maps", "player", "standards")}}
        if kind == "polish" and not self.data.get("stale"):     # when something new goes wrong, the old one is asked too
            trial["version"] = self._safely(self.deps.keep_version, self.project_dir, self.engine)
        _write_json(self._trial, trial)
        try:
            made = self._mend_the_screen(on_screen)
        except (_Stopped, _GiveUp):
            raise
        except Exception as exc:  # noqa: BLE001 - then the code has to do what it can
            self.log(f"screen: {exc}")
            self._put_screen_back(trial)
            made = {"changed": False, "done": {}, "code": {}, "new": [], "gone": [], "said": [], "words": "", "about": {}}
        left = hud_mend.left_for_code(on_screen, made)
        did = {agents.same(item): made.get("about", {}).get(number) or made["words"] or "nothing could be changed there" for number, item in enumerate(on_screen, 1)}
        done = [item for number, item in enumerate(on_screen, 1) if made["done"].get(number)] + self._mend_the_sounds(others, trial)
        work, text = for_the_code(left, sum(number in made["code"] for number in range(1, len(on_screen) + 1)))
        here = [item for item in done if agents.same(item) not in {agents.same(one) for one in work}]
        brought, on_models = {}, [item for item in [*work, *also] if fault_places.MODELS in (item.get("in") or ())]
        reached, changed = {agents.same(item) for item in [*here, *work]}, {agents.same(item) for item in on_screen} if made["changed"] else set()
        for item in on_screen:
            key = agents.same(item)
            if key in {agents.same(one) for one in left} - reached:         # no room in this round: the next one goes on with the code
                tried.setdefault("ways", {}).setdefault(key, []).append({"in": fault_places.SCREEN, "did": did[key]})
            elif key not in reached:
                tried["given_up"].append(key)       # nobody sends it there again

        def note(items: list[dict]) -> None:
            crafts = dict.fromkeys(str(item.get("craft")) for item in items)
            trial.update(work=[agents.same(item) for item in items], names=[item["what"] for item in items],
                         small=[agents.same(item) for item in items if item["bad"] < 2],
                         parts=[sorted(agents.parts(item)) for item in items],
                         worked_on=[key for key in crafts if key in quality.BY_PICTURE] if kind == "polish" else [],
                         ways={agents.same(item): [{"in": fault_places.SCREEN, "did": did.get(agents.same(item))}] * (agents.same(item) in changed) + [
                             {"in": fault_places.MODELS, "did": brought.get("did")}] * bool(brought.get("did") and item in on_models) + [
                             {"in": fault_places.SOUNDS, "did": item["heard"]} for _ in [0] if item.get("heard")] + [
                             {"in": fault_places.CODE, "did": f"asked for this: {item['fix']}"[:260]}] * (item in work) for item in items})
            _write_json(self._trial, trial)
        if not work and not here:
            self._put_back(trial)        # a change that takes no fault away is none
            self._end_trial()
            tried["rounds"] -= 1
            self.log(f"{kind}: nothing could be changed for {[item['what'] for item in on_screen]}")
            return 0
        note([*here, *work])
        say([*here, *work])
        if work:
            report, problem = None, ""
            brought.update(self._fetch_for(on_models, trial))
            if brought["did"]:
                note([*here, *work])
            if brought["owner"]:
                self.tell(brought["owner"])
            try:
                report, problem = self._code(text(hud_mend.for_code(self.project_dir / "Bevy", made), brought["code"]))
            except _NoMoney:
                self.data["out_of_money"] = True
                self.tell("What's left of the spending limit isn't enough for another repair, so I stop fixing here."
                          if kind == "repairs" else
                          "What's left of the spending limit isn't enough to make it even better, so I stop here.")
            except _NoCoder:
                self.data["coder_gone"] = True
            if not report:
                if problem:
                    self.log(f"{kind} round {tried['rounds']} failed: {problem}")
                    tried["given_up"] += [agents.same(item) for item in work]
                if not here or made["new"] or made["gone"]:     # what is new on the screen would wait for code that never came
                    self._put_back(trial)
                    self._end_trial()
                    return 0
                self._put_models_back(trial)
                note(here)              # what the screen could do alone is worth its own test
        trial["ready"] = True
        _write_json(self._trial, trial)
        return self._judge(trial)

    def _judge_what_waits(self) -> int:
        """The last process ended, or was stopped, after a new version was made and before it was judged."""
        trial = _read_json(self._trial)
        if not trial or trial.get("kind") not in ("repairs", "polish"):
            return 0
        tried = self.data.setdefault(trial["kind"], {"rounds": 1, "given_up": []})
        if trial.get("back"):               # it was already judged, and the computer went off while it was taken back
            self.log("a version was being taken back when everything stopped; that is finished now")
            self._put_back(trial)
            self._safely(self._restore_code, trial["files"])
            tried["given_up"] += [key for key in trial.get("work") or [] if key not in tried["given_up"]]
            self.data.update(trial.get("before") or {})
            self.touch()
            self._end_trial()
            return 0
        if trial.get("files") == self._copy_code() and not trial.get("ready"):   # it broke off while it was still being made
            self._put_back(trial)
            tried["rounds"] = max(0, tried["rounds"] - 1)
            tries = tried.get("tries") or {}
            for part in {part for parts in trial.get("parts") or [] for part in parts if tries.get(part)}:
                tries[part] -= 1
            self._end_trial()
            return 0
        self.log("a new version was not judged yet; it is tested now")
        return self._judge(trial)

    def _judge(self, trial: dict) -> int:
        """Test the new version. It stays, or the one from before comes back."""
        review, before, polish = self.data["review"], trial["before"], trial["kind"] == "polish"
        tried = self.data[trial["kind"]]
        known = review["problems"]
        try:
            again = self._test_once(SHORT_PLAY_SECONDS, known, review, trial.get("look") or (), trial.get("worked_on") or ())
            if polish and again["starts"] and not again["crashed"] and quality.doubts(review, again):
                self._look_again(again)
        except (_Stopped, _GiveUp):
            raise
        except Exception:  # noqa: BLE001 - what nobody could judge does not stay
            self.log(f"the test of {trial['kind']} round {tried['rounds']} broke off\n" + traceback.format_exc())
            if self._stop.is_set():
                raise _Stopped() from None
            self._from_here_on_back(trial)
            self._put_back(trial)
            self._safely(self._restore_code, trial["files"])
            tried["given_up"] += trial["work"]
            self.data.update(before)
            self.tell("Nobody could check the new version, so I took it back. You keep the one from before.")
            self._end_trial()
            return 0
        why = quality.worse(review, again) if polish else \
            "it closes by itself" if again["crashed"] and not review["crashed"] else \
            "it does not start" if review["starts"] and not again["starts"] else ""
        said = ""
        if (polish or not again["starts"]) and quality.one_opinion(why, review, again) and (second := self._second_opinion(trial, known, review, why)):
            # What the first test measured and the second one did not look at stays on the list.
            second["problems"] += agents.unsure([item for item in again["problems"] if item.get("by")], second["problems"], second["measured"])
            again, why = second, quality.worse(review, second) if polish else \
                "it closes by itself" if second["crashed"] and not review["crashed"] else "it does not start" if not second["starts"] else ""
        if polish and why:
            why, said = self._proven_twice(review, again, trial, why)
        if why:
            self.log(f"{trial['kind']} round {tried['rounds']} is thrown away: {why}")
            self._from_here_on_back(trial)
            self._put_back(trial)
            self._restore_code(trial["files"])
            tried["given_up"] += trial["work"]
            self.data.update(before)
            if polish:
                # Perhaps the version that stays has it too, and only nobody saw it there.
                listed = {agents.same(item) for item in known}
                self.data["maybe"] = [item["what"] for item in again["problems"] if item["bad"] >= 2
                                      and not again["crashed"] and agents.same(item) not in listed]
                self.tell("Nobody could check the new version, so I took it back. You keep the one from before."
                          if review["by_ai"] and not again["by_ai"] and not again["crashed"] and again["starts"] else said or
                          "That made the game worse, so I took it back. You keep the version from before.")
            self.touch()
            self._end_trial()
            return 0
        if review["by_ai"] and not again["by_ai"]:
            # Nobody judged the repair, so what was wrong before is not proven right.
            again["problems"] += agents.unsure(known, again["problems"], again["measured"])
            again["works"] = list(dict.fromkeys(review["works"] + again["works"]))
            again.update(by_ai=True, not_checked=review["not_checked"], grades=review.get("grades") or {})
        if polish and not quality.lifted(review, again):
            self.log(f"polish round {tried['rounds']} lifted nothing; that is enough")
            tried["enough"] = True
        for key, way in (trial.get("ways") or {}).items():
            tried.setdefault("ways", {}).setdefault(key, []).extend(way)
        for item in again["problems"]:      # whoever repairs it next, also after "Try to fix it", hears what did not help
            if gone := (tried.get("ways") or {}).get(agents.same(item)):
                item["ways"] = gone[-4:]
        self.data["review"] = again
        self.touch()
        self._end_trial()
        if said:
            self.tell(said)
        if not polish:
            self.tell(self._what_is_fixed(trial, again) + self._what_is_new(known, again))
        shots = self.data.get("shots") or []
        if len(shots) > len(before.get("shots") or []):
            self._show(shots[-1][1], "This is how it looks now." if polish else "This is how it looks after the repair.")
        return 1

    def _second_opinion(self, trial: dict, known: list[dict], review: dict, why: str) -> dict | None:
        """One start failed, one answer did not come, or one look of an AI found it worse. All of that happens to a good version too, so the whole test
        is done once more, and what it says counts."""
        self.log(f"{why}: that was one look, so it is tested once more")
        self.touch(now="The new version did not convince me at first. I'm testing it once more, to be fair")
        self._pause(self.deps.service_waits[0])
        try:
            return self._test_once(SHORT_PLAY_SECONDS, known, review, trial.get("look") or (), trial.get("worked_on") or ())
        except (_Stopped, _GiveUp):
            raise
        except Exception:  # noqa: BLE001 - then the first look counts
            self.log("the second test broke off\n" + traceback.format_exc())
            self._check_stop()
            return None

    def _proven_twice(self, review: dict, again: dict, trial: dict, why: str) -> tuple[str, str]:
        """(why the new version must go or "", what the owner reads). A new fault that a measurement found, and that alone speaks against
        the new version, has to show again in a fresh start, and not in the version from before (prove_again.py)."""
        items = prove_again.suspects(review, again)
        if again["crashed"] or not items or quality.worse(review, prove_again.without(again, items, review)):
            return why, ""
        self.touch(now="Something went wrong that worked before. I'm trying just that once more, to be sure")
        assert self.folder is not None
        bevy, version = self.project_dir / "Bevy" / "assets", trial.get("version")

        def start(exe: str | None) -> Callable[[list[dict], float], dict]:
            def look(some: list[dict], seconds: float) -> dict:
                self._check_stop()
                return self._safely(self.deps.try_again, exe, self.project_dir, self.engine, self.folder / "work", some, template=self.template, seconds=seconds,
                                    assets=bevy if bevy.is_dir() else None, count=lambda census: self.deps.faults(census, self.template), cancel=self._stop.is_set) or {}
            return look
        came = prove_again.settle(items, start(None), start(version) if version and Path(version).is_file() else None)
        self._check_stop()
        self.log(f"tried once more: {came}")
        gone, rare, old = ([item for item in items if came.get(agents.same(item)) == state] for state in ("gone", "rare", "old too"))
        # What both versions have speaks against neither, and what comes and goes by chance does not cost the work either.
        why = quality.worse(review, prove_again.without(again, [*gone, *rare, *old], review))
        if not why:
            again.update(prove_again.without(again, gone, review))
        return why, prove_again.words(items, came, stays=not why, tested_before=bool(version), german=self._german())

    def _german(self) -> bool:
        """Whether the talk is German. Then what DEX says of its own small tables is German too."""
        return own_words.language(self.session) == "de"

    def _look_again(self, review: dict) -> None:
        """Something that worked before did not show, although it was tried. It may have been bad luck: one more look."""
        self.touch(now="Playing it once more, because something did not work as before")
        record, _by = self._play(SHORT_PLAY_SECONDS)
        if not record:
            return
        review["rows"] = quality.seen_again(review.get("rows") or [], self._ledger(record))
        review["crashed"] = bool(record.get("closed_by_itself"))

    def _ledger(self, record: dict | None) -> list[dict]:
        """Every promise and what is known of it. After a change, the parts that were left out before it still count."""
        jobs = self.data["jobs"]
        if self.change:
            gone = {row["name"] for row in self.data.get("before_rows") or []
                    if row["kind"] == "check" and row["state"] == quality.NO and row["broken"] == "used"}
            jobs = [{**job, "state": "skipped", "covers": [name for name in job.get("covers") or [] if name in gone]}
                    for job in self.data.get("left_out") or []
                    if job["title"] not in (self.data.get("built_parts") or [])]
        return quality.ledger(self.template, self.data.get("assets") or [], jobs, self._code_texts(), record)

    @staticmethod
    def _what_is_fixed(trial: dict, review: dict) -> str:
        """What became of the things just repaired. Of a fault that lists several things, some may be left."""
        small = trial.get("small") or ()        # a small thing that was worked on and is still there is not fixed either
        found = {agents.same(item): item for item in review["problems"] if item["bad"] >= 2 or agents.same(item) in small}
        names, worked_on = dict(zip(trial["work"], trial.get("names") or trial["work"])), dict(zip(trial["work"], trial.get("parts") or []))
        there, unsure, some = [], [], False
        for key in [key for key in names if key in found]:
            now, before = found[key], set(worked_on.get(key) or agents.parts(found[key]))
            left = before & agents.parts(now)
            if now.get("unsure"):
                unsure.append(names[key])
            elif left:
                some = some or left < before
                there.append(now["what"] if left < before else names[key])
        fixed = len(names) - len(there) - len(unsure)
        if len(names) == 1:
            return "That is fixed." if fixed else "The test could not show whether that is fixed." if unsure else \
                f"Part of that is fixed. Still there: {there[0]}" if some else "That is still there."
        nothing = len(there) == len(names) and not some
        said = ["All of it is fixed." if fixed == len(names) else "None of it is fixed yet." if nothing else
                f"{_word(fixed).capitalize()} of {_word(len(names))} {'is' if fixed == 1 else 'are'} fixed." if fixed else
                "Part of it is fixed." if some else ""]
        said += ["Still there: " + " ".join(there)] if there and not nothing else []
        said += ["The test could not show whether this is fixed: " + " ".join(unsure)] if unsure else []
        return " ".join(line for line in said if line)

    @staticmethod
    def _what_is_new(known: list[dict], review: dict) -> str:
        """Serious things that the test before did not find: a repair may have made them, and the owner hears of them at once."""
        before = {part for item in known for part in [agents.same(item), *agents.parts(item)]}
        new = [item["what"] for item in review["problems"] if item["bad"] >= 2 and not item.get("unsure") and not item.get("old")
               and not {agents.same(item), *agents.parts(item)} & before]
        return f" The test also found something new: {' '.join(new[:3])}" if new else ""

    def _copy_code(self) -> dict[str, str]:
        return {name: path.read_text(encoding="utf-8") for name, path in self._code_files().items()}

    def _put_code(self, files: dict[str, str], engine: str) -> None:
        root = self.project_dir / SOURCE_DIRS[engine][0]
        for name, path in self._code_files(engine).items():
            if name not in files:
                path.unlink()
        for name, text in files.items():
            (root / name).parent.mkdir(parents=True, exist_ok=True)
            (root / name).write_text(text, encoding="utf-8", newline="\n")

    def _restore_code(self, files: dict[str, str]) -> None:
        self._put_code(files, self.engine)
        self.data["stale"] = True  # if this build fails, the next step tries it again
        self._build(self.deps.adapter(self.engine))

    # -- 7 film ---------------------------------------------------------------------
    def _do_film(self) -> str:
        assert self.folder is not None
        if not self._worth_testing():
            self.step("film")["state"] = "skipped"
            return "The films are the ones from before"
        missing: list[str] = []
        self.data["film_problems"] = missing
        self._ready, self._flights, self._cut, self._roles = {}, [], {}, []
        self._films_began, self._looks = time.monotonic(), 0
        work = self.folder / "work"
        adapter = self.deps.adapter(self.engine)
        clips: list[Path] = []
        try:
            music = self._safely(self._music)
            scenes: list[dict] = []
            if hasattr(adapter, "film"):
                self._safely(self._package)
                maps = (self.data.get("maps") or [])[:FILMED_MAPS]
            if hasattr(adapter, "film_shots"):
                scenes = self._safely(self._film_scenes, adapter, work, maps, music) or []
                self._check_stop()
                clips = list(dict.fromkeys(Path(scene["clip"]) for scene in scenes))
            if hasattr(adapter, "film") and not scenes:
                self.touch(now="Filming the fly-through", part=0.1)
                fly = self._safely(self._fly_over, adapter, work, maps, music) if len(maps) > 1 else None
                self._check_stop()
                fly = fly or self._safely(self._clip, adapter, work, "fly", FLY_SECONDS, music)
                self._check_stop()
                if fly:
                    clips.append(fly)
                    self._ready["flythrough"] = {"path": fly, "caption": FLYTHROUGH, "poster_at": 3.0}
                self.touch(now="Filming the game while it is being played", part=0.35)
                played = self._safely(self._clip, adapter, work, "play", REPLAY_SECONDS, None)
                self._check_stop()
                if played:
                    clips.append(played)
                shown = str(((self.data.get("best_play") or [[0, ""]])[0])[1]).removeprefix(START_MAP)
                others = [name for name in maps if name != shown] if shown in maps else maps[1:]
                if self.change and not self._to_repair():
                    others = []   # a small change stays quick: its own map is enough
                for number, name in enumerate(others, 2):   # one map is in the clip above
                    self._check_stop()
                    more = self._safely(self._clip, adapter, work, "play", MAP_PLAY_SECONDS, None, name, number)
                    clips += [more] if more else []
            if "flythrough" not in self._ready:
                missing.append("I couldn't film the fly-through"
                               + (" with this game engine yet." if not hasattr(adapter, "film")
                                  else " this time."))
            self.touch(now="Cutting the trailer", part=0.7)
            trailer = self._safely(self._scene_trailer, film_people.without_broken(scenes), music, work) if scenes else None
            self._check_stop()
            # The fly-through is a film of its own; the trailer shows it only when there is nothing else.
            played = [scene["clip"] for scene in scenes if scene["view"] != "fly" and film_scenes.good(scene)]
            trailer = trailer or self._safely(self._trailer, played or [clip for clip in clips if clip.name != "fly.mp4"] or clips, music, work)
            self._check_stop()
            self.touch(now="Looking at the films", part=0.9)
            self._safely(self._look_at_films, work, scenes, music)
            self._check_stop()
            for name, film in sorted(self._ready.items()):
                self._safely(self._keep_film, name, film["path"], film["caption"], film["poster_at"])
            if not trailer:
                missing.append("I couldn't make the trailer this time.")
            own_music = any(film_sound.beside(clip)[1].is_file() for clip in clips)
            if clips and not music and not own_music:
                missing.append("The films have no music" + (
                    ", because music costs money and your limit didn't cover it."
                    if self._room() < MUSIC_COST_USD else " this time."))
        finally:
            shutil.rmtree(work, ignore_errors=True)
        made = self._made()
        if not made:
            self.step("film")["state"] = "failed"
        elif len(made) < 2:
            return "Only the " + ("trailer" if "trailer" in made else "fly-through") + " worked"
        return ""

    def _made(self) -> list[str]:
        """Which films belong to this build and not to an earlier one."""
        return self.data.get("films") or []

    def _take(self, adapter: Any, frames: Path, kind: str, seconds: int, actions: list[tuple]) -> Path:
        """Let the engine film into an empty folder."""
        shutil.rmtree(frames, ignore_errors=True)
        frames.mkdir(parents=True)
        shot = adapter.film(self.deps.store(), self.project_id, kind=kind, frames=seconds * FILM_FPS,
                            fps=FILM_FPS, actions=actions or None, out_dir=frames)
        if not shot.get("ok"):
            raise AutobuildError(f"no {kind} frames")
        self._check_stop()
        return Path(shot.get("frames_dir") or frames)

    def _film_scenes(self, adapter: Any, work: Path, maps: list[str], music: Path | None) -> list[dict]:
        """Play the best round on every map once more, first without pictures. Then film what was worth seeing, and the
        flight over the map when everybody stands in his place. Returns the scenes, each with what it shows."""
        records = [record for path in sorted((self.project_dir / "live-tests").glob("*/live-test.json"), reverse=True)
                   if isinstance(record := _read_json(path), dict)]
        rounds = film_scenes.best_rounds(records, maps) or [{"map": "", "seconds": 30.0, "actions": [
            list(item) for item in self.data.get("best_play") or []]}]
        many = max(3, FILMED_SCENES // len(rounds)) if len(rounds) > 1 else 9
        only = None
        if self.change and not self._to_repair():       # a small change stays quick: play on one map, and fly over the others
            shown = str(((self.data.get("best_play") or [[0, ""]])[0])[1]).removeprefix(START_MAP)
            only, many = shown if shown in maps else rounds[0]["map"], 9
        reel, scenes, stories = work / "frames-fly", [], []
        self._flights.clear()
        for folder in (reel, *work.glob("frames-shots-*"), *work.glob("frames-flight-*")):     # what is left when the power went off
            shutil.rmtree(folder, ignore_errors=True)
        reel.mkdir(parents=True)
        desk = ThreadPoolExecutor(3)                    # while the next map is played, the last one is made into clips
        waiting, failed, numbers = [], 0, itertools.count(1)

        def clip(take: Path, out: Path) -> None:
            self.deps.film().encode(take, out, fps=FILM_FPS, stop=self._stop.is_set)
            shutil.rmtree(take, ignore_errors=True)     # its pictures are 200 MB
        try:
            began, longest = time.monotonic(), REHEARSED_SECONDS / len(rounds)
            for number, one in enumerate(rounds, 1):
                self._check_stop()
                if time.monotonic() - began > SLOW_ROUND_SECONDS * (number - 1) > 0:
                    many, longest = min(many, 3), 0.65 * REHEARSED_SECONDS / len(rounds)
                name, folder = one["map"], work / f"frames-shots-{number}"
                self.touch(now=f"Filming the game{': ' + name if name else ''}", part=0.05 + 0.5 * (number - 1) / len(rounds))
                wanted, fly = many if only in (None, name) else 0, FLY_SECONDS if len(rounds) == 1 else MAP_FLY_SECONDS
                # A game that falls over late in the round is filmed as far as it goes.
                taken = self._safely(self._film_round, adapter, folder, one, wanted, fly, longest) \
                    or self._safely(self._film_round, adapter, folder, one, min(wanted, 4), fly, REPLAY_SECONDS)
                failed += not taken
                if failed == 2 and not scenes:
                    raise AutobuildError("this game cannot be filmed by its scenes")
                run, mine, flight = film_scenes.Story((taken or {}).get("story")), [], None
                for shot, take, story in (taken or {}).get("takes") or []:
                    if shot.get("flight"):
                        flight = {"map": name, "adapter": adapter, "actions": taken["actions"], "shot": shot, "run": run, "fly": fly,
                                  "folder": work / f"frames-flight-{number}", "turn": 0, "take": take, "told": taken["flights"]}
                    else:
                        mine.append(self._scene_of(shot, take, story, name, run, work, next(numbers)))
                        waiting.append(desk.submit(clip, take, mine[-1]["clip"]))
                if flight:
                    flight["own"] = [scene for scene in mine if scene["view"] in ("game", "clean")]
                    flight["now"] = self._landed(flight, flight["take"], flight["told"])
                    if flight["now"]["wrong"]:
                        self.log(f"the flight{' over ' + name if name else ''} is no good: {'; '.join(flight['now']['wrong'])}")
                        other = self._safely(self._fly_again, flight)
                        if other and len(other["wrong"]) < len(flight["now"]["wrong"]):
                            flight["now"] = other
                    self._flights.append(flight)
                    rest = self._rest_of(flight, work, next(numbers))
                    if rest:
                        waiting.append(desk.submit(clip, flight["now"]["rest"], rest["clip"]))
                        mine.insert(0, rest)
                scenes += mine
                stories += [run] * bool(taken)
            self.touch(now="Cutting the fly-through", part=0.6)
            self._cut_flights(work, "fly.mp4", music)
            for job in waiting:
                self._safely(job.result)                # a clip that is missing is left out of the trailer
        finally:
            desk.shutdown(cancel_futures=True)
            for folder in (reel, *work.glob("frames-shots-*")):     # the flights stay until somebody has looked at the films
                shutil.rmtree(folder, ignore_errors=True)
        self._check_stop()
        scenes = [scene for scene in scenes if Path(scene["clip"]).is_file()]
        self._known, self._things = film_scenes.known_names(stories, maps), film_scenes.own_names(stories, maps)
        self._roles = sorted({str(role) for run in stories for role in (*run.names, *(role for look in run.looks for role in look.get("seen") or {}))})
        return scenes if any(scene["view"] != "fly" and not scene.get("ending") for scene in scenes) else []

    def _scene_of(self, shot: dict, take: Path, story: dict | None, name: str, run: Any, work: Path, number: int) -> dict:
        """What a filmed scene shows, and where its clip will be."""
        scene = film_scenes.read(story, view=shot["view"], map_name=name, seconds=shot["seconds"], run=run)
        scene.update({"from": shot["from"], "clip": work / f"scene-{number}.mp4"}, **({"ending": True} if shot.get("ending") else {}))
        scene["strip"] = self._safely(film_scenes.strip, take, work / f"strip-{number}.jpg", scene["begin"] + scene["at"], FILM_FPS)
        scene["looks"] = self._safely(film_judge.measured, take) or {}
        if people := film_people.of(take):
            scene["people"] = people
        return scene

    def _landed(self, flight: dict, take: Path, told: list[dict]) -> dict:
        """A flight that was filmed. Its first part is the fly-through, the rest a scene of the trailer; "wrong" is what can be measured."""
        story, own = _read_json(take / "story.json") or {}, flight["own"]
        here = next((row for row in told if row.get("take") == str(take)), {})
        rest = film_scenes.cut_off(take, flight["fly"], FILM_FPS)
        scene = film_scenes.read(_read_json(take / "story.json"), view=flight["shot"]["view"], map_name=flight["map"],
                                 seconds=float(flight["fly"]), run=flight["run"])
        looks = self._safely(film_judge.measured, take) or {}
        wrong = [] if flight["shot"]["view"] != "fly" else film_judge.faults(
            looks, film_judge.usual(one.get("looks") for one in own), film_judge.seen(story.get("looks") or []),
            film_judge.seen(flight["run"].looks), here.get("views") or [], float(here.get("own_bare") or 0.0), int(here.get("own_folk") or 0))
        place = flight["folder"].with_name(flight["folder"].name + (f"-{flight['turn']}" if flight["turn"] else ""))
        return {"scene": scene, "wrong": wrong, "take": take.rename(place),
                "rest": rest.rename(place.with_name(place.name + "-rest")) if rest else None}

    def _fly_again(self, flight: dict, show: Iterable[str] = ()) -> dict | None:
        """The same seconds of the same round from other places. A flat board has only one side: other seconds of it."""
        if time.monotonic() - self._films_began > FILM_AGAIN_SECONDS:
            return None
        start = flight["shot"]["from"] if flight["shot"]["view"] == "fly" else film_scenes.lively_from(flight["run"], flight["shot"])
        if start is None:
            return None
        self._check_stop()
        flight["turn"] += 1
        shot = {**flight["shot"], "from": start, "turn": flight["turn"], **({"show": list(show)} if show else {})}
        folder = flight["folder"].with_name(f"{flight['folder'].name}-{flight['turn']}-film")
        try:
            done = flight["adapter"].film_shots(self.deps.store(), self.project_id, shots=film_scenes.foreseen(flight["run"], [shot]),
                                                actions=flight["actions"], fps=FILM_FPS, out_dir=folder)
            return {**self._landed(flight, Path(done["takes"][0]), done.get("flights") or []), "from": start}
        finally:
            shutil.rmtree(folder, ignore_errors=True)

    def _rest_of(self, flight: dict, work: Path, number: int) -> dict | None:
        """The piece of a flight that is not in the fly-through, as a scene of the trailer."""
        rest, shot = flight["now"]["rest"], flight["shot"]
        if not rest:
            return None
        flight["piece"] = self._scene_of({**shot, "from": flight["now"].get("from", shot["from"]) + flight["fly"], "seconds": shot["seconds"] - flight["fly"]}, rest,
                                         _read_json(rest / "story.json"), flight["map"], flight["run"], work, number)
        return flight["piece"]

    def _cut_flights(self, work: Path, name: str, music: Path | None) -> None:
        """The fly-through from the flights over all maps."""
        flights = [one for one in self._flights if film_scenes.good(one["now"]["scene"])] or self._flights      # a map in the dark is left out
        flights = [one for one in flights if not one["now"]["wrong"]] or flights
        if not flights:
            return
        brightest = max(one["now"]["scene"]["light"] for one in flights)
        flights = sorted(flights, key=lambda one: one["now"]["scene"]["light"] < brightest)    # it opens with that one, not with a dark one
        reel = work / "frames-fly"
        shutil.rmtree(reel, ignore_errors=True)
        reel.mkdir(parents=True)
        try:
            for one in flights:
                _add_take(reel, one["now"]["take"], FILM_FPS)
            self.deps.film().encode(reel, work / name, fps=FILM_FPS, music=music, fade=0.6, stop=self._stop.is_set)
        finally:
            shutil.rmtree(reel, ignore_errors=True)
        self._ready["flythrough"] = {"path": work / name, "caption": FLYTHROUGH, "poster_at": 3.0, "flights": flights}

    def _look_at_films(self, work: Path, scenes: list[dict], music: Path | None) -> None:
        """Nobody is shown a film that DEX has not seen itself: one look, one more try with what it said, and one look at both."""
        first, second = dict(self._ready), {}
        said = self._safely(self._judge_films, work, first) or {}
        if first and not said:
            self.data["film_problems"].append(FILMS_UNSEEN)
        for name, item in said.items():
            self.log(f"looked at the {name}: {'good' if item['good'] else item['wrong'] or 'not good'}")
        self._note_people(film_people.faults(said, first, scenes), bool(said))
        flown, cut = first.get("flythrough") or {}, first.get("trailer")
        flights = flown.get("flights") or []
        bad = [name for name in first if name in said and not said[name]["good"]]
        if "flythrough" not in said and flights and all(one["now"]["wrong"] for one in flights):
            bad.append("flythrough")                    # nobody could look at it, but it can be measured
        if not bad or not said and not flights:
            return
        old = {}
        if "flythrough" in said and "flythrough" in bad and flights:
            shown = {min(len(flights) - 1, int(at / flights[0]["fly"])) for at in (flown["looked"][n] for n in said["flythrough"]["bad"])}
            for flight in [flights[number] for number in sorted(shown)] or flights:
                other = self._safely(self._fly_again, flight, said["flythrough"]["show"])
                if other:
                    old[id(flight)], flight["now"] = (flight, flight["now"], flight.get("piece")), other
            if old:
                self._safely(self._cut_flights, work, "fly-2.mp4", music)
                if self._ready["flythrough"] is not flown:
                    second["flythrough"] = self._ready["flythrough"]
        if cut and cut.get("sources") and self._cut and "trailer" in bad and time.monotonic() - self._films_began < FILM_AGAIN_SECONDS:
            leave = {str(source) for n in said["trailer"]["bad"] if (source := cut["sources"][n])}
            usable = film_people.without_broken(scenes)
            fresh = [scene for scene in usable if str(scene["clip"]) not in leave]
            for number, (flight, _, piece) in enumerate(old.values(), 1):   # the new flight has a piece for the trailer too
                rest = self._safely(self._rest_of, flight, work, 100 + number)
                if rest:
                    self.deps.film().encode(flight["now"]["rest"], rest["clip"], fps=FILM_FPS, stop=self._stop.is_set)
                    fresh = [rest, *(scene for scene in fresh if scene is not piece)]
            if len(fresh) >= 3 and {id(scene) for scene in fresh} != {id(scene) for scene in usable} \
                    and self._safely(self._scene_trailer, fresh, music, work, "trailer-2.mp4"):
                second["trailer"] = self._ready["trailer"]
        better = self._safely(self._judge_films, work, {name: first[name] for name in second}, second) or {} if second else {}
        self._note_people(film_people.faults(better, {name: second[name] if better[name]["second"] else first[name] for name in better}, []))
        for name, film in second.items():
            # Without a second look the new one counts: it was made with what the first look said.
            told = better.get(name) or {"second": True, "good": name != "flythrough" or not any(one["now"]["wrong"] for one in film["flights"])}
            self.log(f"the {name}: the {'second' if told['second'] else 'first'} one is shown" + (
                "" if told["good"] else f", and that is not good either: {told.get('wrong') or ''}"))
            self._ready[name] = film if told["second"] else first[name]
            if told["good"]:
                bad.remove(name)
        if "flythrough" in bad:
            self._ready.pop("flythrough")
            self.data["film_problems"].append(NO_FLYTHROUGH)

    def _note_people(self, found: list[dict], afresh: bool = False) -> None:
        """Broken people in a film are broken in the game too: they go on the list for the next repair. ``afresh``: this look answers for all
        that an earlier film has shown."""
        review = self.data.get("review")
        if not isinstance(review, dict) or not found and not afresh:
            return
        known = review.get("problems") or []
        listed = {agents.same(one) for one in known}
        # What the test has counted from the bones is not said a second time because a film shows it too.
        found = [item for item in found if (afresh or agents.same(item) not in listed) and agents.same(item).replace("film people: ", "body: ") not in listed]
        review["problems"] = sorted(film_people.noted(known, found) if afresh else [*known, *found], key=lambda item: -item["bad"])
        if found:
            self.log("people in the films: " + " | ".join(item["what"] for item in found))

    def _judge_films(self, work: Path, films: dict[str, dict], others: dict[str, dict] | None = None) -> dict:
        """One look of an AI that sees at a sheet of every film; with ``others``: which of two is better."""
        if self._looks >= FILM_LOOKS:
            return {}
        sheets = []
        for version, some in (("A", films), ("B", others)) if others else (("", films),):
            for name, film in some.items():
                rows = [row for row in film.get("timeline") or [] if row.get("source") and row.get("kind") != "end"]
                if rows:                                # one picture of every scene, in the middle of it
                    rows = [rows[number * len(rows) // min(len(rows), film_judge.PICTURES)] for number in range(min(len(rows), film_judge.PICTURES))]
                    film["looked"], film["sources"] = [row["start"] + row["seconds"] / 2 for row in rows], [row["source"] for row in rows]
                else:
                    long = sum(one["fly"] for one in film.get("flights") or []) or (FLY_SECONDS if name == "flythrough" else TRAILER_SECONDS)
                    film["looked"] = [(number + 0.5) * long / film_judge.PICTURES for number in range(film_judge.PICTURES)]
                pictures = self.deps.film().glance(film["path"], film["looked"], work / "looks")
                title = f"{'THE FLY-THROUGH' if name == 'flythrough' else 'THE TRAILER'}{', VERSION ' + version if version else ''}"
                sheets.append((title, film_judge.sheet(pictures, work / f"look-{name}{version}.jpg", film_judge.LETTERS[name])))

        def make(who: dict) -> list[dict]:
            if not who["sees"]:
                raise AutobuildError("this AI has no eyes")
            parts = [(title, self.deps.image_part(who["provider"], path)) for title, path in sheets]
            return (film_judge.better_messages if others else film_judge.messages)(self.template, self._roles, parts)

        shown = {name: len(film["looked"]) for name, film in films.items()}

        def parse(text: str) -> dict:
            self._looks += 1
            try:
                return film_judge.read_better(text, shown) if others else film_judge.read(text, shown, self._roles)
            except ValueError:
                if self._looks < FILM_LOOKS:
                    raise
                return {}
        return self.ask("vision_critic", make, parse, max_tokens=1500, worth_waiting=False) or {}

    def _film_round(self, adapter: Any, folder: Path, one: dict, many: int, fly: float, longest: float) -> dict:
        """One round: rehearsed, and its best moments filmed. ``many`` 0: only the flight over it.

        No second is filmed for two things: the fly-through, the scenes and the view behind the title at the end are apart."""
        store = self.deps.store()
        actions = [*(_on_map(one["map"]) if one["map"] else []), *(tuple(item) for item in one["actions"])]
        seen = adapter.rehearse(store, self.project_id, actions=actions, fps=FILM_FPS, out_dir=folder,
                                seconds=min(one["seconds"] + 4, longest, LONGEST_REHEARSAL) if many else fly + 12)
        self._check_stop()
        story = film_scenes.Story(seen["story"])
        above = film_scenes.calm_from(story, float(seen.get("settled") or 6.0), fly)
        flight = {"from": above, "seconds": float(fly) + (OWN_FLIGHT_SECONDS if many else 0.0), "view": "game" if story.flat else "fly",
                  "flight": True, "cut": float(fly), "show": film_judge.named((self.template.get("trailer") or {}).get("flythrough"), story.names)}

        def scenes(begin: float) -> tuple[list[dict], list[dict]]:
            same = [flight] if story.flat else []           # seen with the same eyes, the same second is the same picture
            title = film_scenes.ending(story, same, begin) if many else None
            return film_scenes.choose(story, many, begin, [*same, *([title] if title else [])]), [title] if title else []
        shots, title = scenes(above + flight["seconds"] + film_scenes.APART)
        runs = [[flight, *sorted([*shots, *title], key=lambda shot: shot["from"])]]
        if len(shots) < 0.75 * many and len((whole := scenes(1.0))[0]) > len(shots):
            runs = [[flight], sorted([*whole[0], *whole[1]], key=lambda shot: shot["from"])]    # a short round: the flight would take its best seconds
        takes, flights = [], []
        for number, shots in enumerate(runs):
            done = adapter.film_shots(store, self.project_id, shots=film_scenes.foreseen(story, shots), actions=actions, fps=FILM_FPS,
                                      out_dir=folder / f"run-{number}")
            self._check_stop()
            for reason in done.get("broke") or []:
                self.log(f"the game ended while it was filmed; {len(done['takes'])} of {len(shots)} scenes are there now. {reason}")
            takes += [(shot, Path(take), _read_json(Path(take) / "story.json")) for shot, take in zip(done["shots"], done["takes"])]
            flights += done.get("flights") or []
        return {"story": seen["story"], "takes": takes, "flights": flights, "actions": actions}

    def _scene_trailer(self, scenes: list[dict], music: Path | None, work: Path, name: str = "trailer.mp4") -> bool:
        """The trailer from filmed scenes: words and scene are chosen together, and nothing is said that is not shown.

        The second time, with other scenes, it keeps the words that were chosen the first time."""
        known, look = self._known, self.template.get("look") or {}
        filmed = scenes
        endings = [scene for scene in scenes if scene.get("ending") and film_scenes.good(scene)]
        scenes = [scene for scene in scenes if not scene.get("ending")]
        idea = self.template.get("idea") or {}
        english = cast_languages.language_of(f"{idea.get('one_line')} {idea.get('pitch')}") is None
        broken = [item["what"] for item in (self.data.get("review") or {}).get("problems") or []] + self.data["lost"]
        lines = [film_scenes.line_for(number, scene) for number, scene in enumerate(scenes, 1)]
        sheet = self._safely(film_scenes.sheet, [scene.get("strip") for scene in scenes], work / "scenes.jpg")
        asked = []

        def make(who: dict) -> list[dict]:
            asked.clear()
            picture = self._safely(self.deps.image_part, who["provider"], sheet) if sheet and who.get("sees") else None
            return agents.scene_messages(self.template, lines, broken, picture)

        def parse(text: str) -> dict:
            asked.append(text)                          # a reply that cannot be read was the first one too
            cards = agents.parse_scene_trailer(text, len(scenes))
            wrong = film_scenes.refused(cards["moments"], scenes, known, english)
            if wrong and len(asked) == 1:
                raise ValueError("these words do not fit their scene: " + "; ".join(wrong))
            cards["moments"] = [item for item in cards["moments"] if not film_scenes.refused([item], scenes, known, english)]
            for line in wrong:
                self.log("left out of the trailer: " + line)
            if not cards["moments"]:
                raise ValueError("no words fit their scene")
            return cards

        before = self._cut
        cards = before.get("cards") or self.ask("planner", make, parse, max_tokens=2500, worth_waiting=False)
        wish = agents.own_trailer(self.template)
        if before:
            words = {number: before["words"][str(scene["clip"])] for number, scene in enumerate(scenes) if str(scene["clip"]) in before["words"]}
        elif cards:
            words = {item["scene"] - 1: item["words"] for item in cards["moments"]}
        else:
            cards = {**wish, "leave_out": []}
            words = film_scenes.own_words([*wish["moments"], *(item["name"] for item in agents.features(self.template))], scenes, known)
        if not before:
            left = [str(scenes[number - 1]["clip"]) for number in cards["leave_out"]]
            self._cut = {"cards": {**cards, "leave_out": []}, "left": left, "words": {str(scenes[number]["clip"]): line for number, line in words.items()}}
        cards = {**cards, "leave_out": [number for number, scene in enumerate(scenes, 1) if str(scene["clip"]) in self._cut["left"]]}
        chosen = [{**scenes[number], "words": words.get(number, "")} for number in film_scenes.without(
            scenes, [number - 1 for number in cards["leave_out"]], words)]
        order = film_scenes.arrange(chosen)
        whole = film_scenes.together(order, [self._name(), idea.get("one_line"), *self._things], broken)
        hook, end_line = (next((line for line in (cards[key], wish[key]) if not film_scenes.fits(line, whole, known)), "")
                          for key in ("hook", "end_line"))
        if hook.lower() in (line.lower() for line in words.values()):
            hook = ""                                   # it is said over its scene already
        if hook and order and not order[0]["words"] and not film_scenes.fits(hook, order[0], known):
            order[0]["words"] = hook                    # over the opening; else it gets a card of its own
        unseen = [*endings, *(one for one in chosen if film_scenes.good(one) and one["view"] != "fly" and one not in order)]
        out = work / name
        made = self.deps.film().trailer(
            out, title=self._name(), hook=hook, moments=[], end_line=end_line, clips=[], unseen=unseen, music=music, voice=None,
            seconds=TRAILER_SECONDS, work_dir=work, palette=look.get("palette") or None,
            look=str(look.get("style") or ""), stop=self._stop.is_set, scenes=order, **self._lettering())
        self._check_stop()
        long, said = float((made or {}).get("seconds") or TRAILER_SECONDS), [] if before else self.data.setdefault("film_problems", [])
        if film_scenes.too_dark(filmed):
            said.append("Nearly the whole game is almost black, so the films show little. "
                        "Tell me in the chat to make it brighter, and I'll film it again.")
        elif long < 0.8 * TRAILER_SECONDS:
            said.append(f"The trailer is only {long:.0f} seconds long, because so far the game shows few "
                        "different things. I'd rather show less than the same thing again and again.")
        if (made or {}).get("audio") == "silent":
            said.append("The trailer has no sound this time: I could not mix the sounds of the game."
                        if agents.sound_lines(self.data.get("assets") or []) else SILENT_FILMS)
        self._ready["trailer"] = {"path": out, "caption": "The trailer", "poster_at": float((made or {}).get("poster_at") or 26),
                                  "timeline": (made or {}).get("timeline") or []}
        return True

    def _fly_over(self, adapter: Any, work: Path, maps: list[str], music: Path | None) -> Path | None:
        """One fly-through over every map, a few seconds each. A map that cannot be filmed is left out."""
        reel, takes = work / "frames-maps", 0
        shutil.rmtree(reel, ignore_errors=True)
        reel.mkdir(parents=True)
        try:
            for number, name in enumerate(maps, 1):
                self._check_stop()
                self.touch(now=f"Filming the fly-through: {name}", part=0.1 + 0.2 * (number - 1) / len(maps))
                folder = work / "frames-map"
                taken = self._safely(self._take, adapter, folder, "fly", MAP_FLY_SECONDS, _on_map(name))
                if taken:
                    _add_take(reel, taken, FILM_FPS)
                    takes += 1
                shutil.rmtree(folder, ignore_errors=True)
            if not takes:
                return None
            out = work / "fly.mp4"
            self.deps.film().encode(reel, out, fps=FILM_FPS, music=music, fade=0.6, stop=self._stop.is_set)
            return out
        finally:
            shutil.rmtree(reel, ignore_errors=True)

    def _clip(self, adapter: Any, work: Path, kind: str, seconds: int, music: Path | None,
              on_map: str | None = None, number: int = 1) -> Path | None:
        frames = work / f"frames-{kind}"
        actions = [tuple(item) for item in self.data.get("best_play") or []] if kind == "play" else []
        try:
            taken = self._take(adapter, frames, kind, seconds, _on_map(on_map) if on_map else actions)
            out = work / (f"{kind}.mp4" if number == 1 else f"{kind}-{number}.mp4")
            self.deps.film().encode(taken, out, fps=FILM_FPS,
                                    music=music, fade=0.6 if kind == "fly" else 0.0,
                                    stop=self._stop.is_set)
            return out
        finally:
            shutil.rmtree(frames, ignore_errors=True)  # a gigabyte of pictures

    def _keep_film(self, name: str, path: Path, caption: str, poster_at: float) -> None:
        """Put a finished film, and the picture it opens with, where the player finds them."""
        results = self.doc["results"]
        posters = dict(results.get("posters") or {})
        posters.pop(name, None)
        picture = path.with_suffix(".png")
        if self._safely(self.deps.film().poster, path, picture, at=poster_at):
            posters[name] = self._publish(picture, f"poster-{name}.png")
        # The trailer is cut from the fly-through, so the original stays where it is.
        part = path.with_suffix(".copy")
        shutil.copyfile(path, part)
        results[name] = self._publish(part, f"{name}.mp4")
        results["posters"] = posters
        self.data["films"] = [*(item for item in self._made() if item != name), name]
        self.touch()
        self.tell(caption, kind="video", url=results[name], poster=posters.get(name),
                  caption=caption)

    def _music(self) -> Path | None:
        """A piece of music for the films, only when the limit has room for it."""
        import providers

        assert self.folder is not None
        path = self.folder / "music.mp3"
        if path.is_file():
            return path
        store = self._providers()
        route = store.get_routes().get("audio") or {}
        if self.doc["limit_usd"] <= 0 or not route.get("model") \
                or not store.is_configured(str(route.get("provider") or "")):
            return None
        try:
            job_id = self._reserve("audio", "audio", MUSIC_COST_USD, "trailer music",
                                   provider=route["provider"], model=route["model"])
        except providers.BudgetBlocked:
            return None
        self.touch(now="Making the music")
        try:
            done = self._unless_stopped(lambda: store.generate_audio(
                agents.music_prompt(self.template), role="audio", duration_seconds=22.0))
        except Exception as exc:
            # Stopped in the middle, the music is still being made, so it counts.
            self._settle(job_id, _lost_cost(exc, MUSIC_COST_USD), status="failed", note="no music")
            raise
        self._settle(job_id, MUSIC_COST_USD, note="trailer music (estimate)")
        part = self.folder / "music.part"
        self.deps.download(str(done["outputs"][0]), part)
        os.replace(part, path)
        return path

    def _trailer(self, clips: list[Path], music: Path | None, work: Path) -> bool:
        stills = self._shot_paths()[-3:]
        if not clips and not stills:
            return False
        review = self.data.get("review") or {}
        works = review.get("works") or []  # only what the test saw; a promise is not a proof
        broken = [item["what"] for item in review.get("problems") or []] + self.data["lost"]
        cards = self.ask("planner", lambda _who: agents.trailer_messages(self.template, works, broken),
                         agents.parse_trailer, max_tokens=1500, worth_waiting=False) \
            or agents.own_trailer(self.template)
        look = self.template.get("look") or {}
        work.mkdir(parents=True, exist_ok=True)
        out = work / "trailer.mp4"
        made = self.deps.film().trailer(
            out, title=self._name(), hook=cards["hook"], moments=cards["moments"],
            end_line=cards["end_line"], clips=clips, stills=stills, music=music, voice=None,
            seconds=TRAILER_SECONDS, work_dir=work, palette=look.get("palette") or None,
            look=str(look.get("style") or ""), stop=self._stop.is_set, **self._lettering())
        self._check_stop()
        self._ready["trailer"] = {"path": out, "caption": "The trailer", "poster_at": float((made or {}).get("poster_at") or 26),
                                  "timeline": (made or {}).get("timeline") or []}
        return True

    def _lettering(self) -> dict:
        """The name as the title page of the game shows it, for the last picture of the trailer."""
        picture = self.project_dir / "Bevy" / game_title.FOLDER / game_title.NAME
        return {"lettering": picture} if picture.is_file() else {}

    def _name(self) -> str:
        return str((self.template.get("idea") or {}).get("name") or "Your game")

    # -- 8 finish -------------------------------------------------------------------
    def _do_finish(self) -> str:
        self._go_back("the game is packed now")
        self.touch(now="Packing your game")
        if self._worth_testing() or not self.doc["results"].get("game_zip"):
            packed = self._safely(self._pack)
            if packed and self._mend_what_is_packed():
                packed = self._safely(self._pack) or packed
                self._what_only_the_packed_game_shows()
            if packed:
                self.doc["results"]["game_zip"] = packed
        else:
            packed = self.doc["results"]["game_zip"]  # nothing changed
        if not self.doc["results"].get("game_zip"):
            raise _GiveUp("The game was written, but I couldn't pack it so you can play it. "
                          "Everything is safe. Press Keep building and I'll try that again.")
        self.doc["results"]["shots"] = [url for _name, url in self.data.get("shots") or []] \
            or self.doc["results"].get("shots") or []
        self._verdict(bool(packed))
        self._safely(self._keep_systems)
        self._safely(self._report)
        to_check = owner_notes.to_check(self._heard, self._last_packed().get("before_selling") or {}, self.session.get("messages") or [])
        with self._lock:
            self.doc.update(status="done", percent=100, finished_at=utcnow(), now="Finished")
            self.step("finish")["state"] = "done"

        def finished(session: dict) -> None:
            session["stage"] = "done"
        self._chat(finished)
        self.touch()
        alone = game_package.alone(self._last_packed().get("bought"), self.data.get("packed"))
        self.tell(" ".join(filter(None, [self._last_words(), alone, to_check])), kind="finished", works=self.doc["works"],
                  problems=self.doc["problems"], asked=self.doc["asked"], results=deepcopy(self.doc["results"]),
                  cost_usd=self.doc["cost_usd"], limit_usd=self.doc["limit_usd"])
        return ""

    def _pack(self) -> str:
        """The download: the packaged game plus a page that says how to play it."""
        self._package()
        source = Path(self.data.get("package") or "")
        if not source.is_file():
            source = Path(self._build(self.deps.adapter(self.engine))["artifact_path"])
        self.files.mkdir(parents=True, exist_ok=True)
        part, built = self.files / "game.zip.part", self._last_packed()
        name, version = self._face()
        self.data["packed"] = game_package.pack(source, part, name=name, version=version, exe=str(built.get("exe_name") or ""),
                                                page=self._how_to_play(), closed=bool(built.get("closed")))
        if self.engine == "bevy":
            self._safely(game_saves.give_out, self.project_dir / SOURCE_DIRS[self.engine][0])
        address = self._publish(part, "game.zip")
        self.touch(now="Trying the packed game in an empty folder")
        self.data["tried"] = self._safely(self.deps.try_out, self.files / "game.zip", self.folder / "try", self._stop.is_set,
                                             self.project_dir / SOURCE_DIRS[self.engine][0] / "assets") or {}
        self.log("the packed game in an empty folder: " + json.dumps(self.data["tried"], ensure_ascii=False)[:2000])
        return address

    def _what_only_the_packed_game_shows(self) -> list[dict]:
        """The packed game was played once more, by its buttons (packed_test.py). What it showed counts for the whole; faults that are new are returned."""
        looked, review = (self.data.get("tried") or {}).get("looked") or {}, self.data.get("review")
        if not looked.get("handed") or not review:
            return []
        review["rows"] = quality.in_the_packed(review.get("rows") or [], looked.get("standards"))
        known = {agents.same(item) for item in review["problems"]}
        new = [{**item, "by": [["playing", ""]]} for item in looked.get("faults") or [] if item["bad"] >= 2 and agents.same(item) not in known]
        review["problems"] = sorted([*review["problems"], *new], key=lambda item: -item["bad"])
        return new

    def _mend_what_is_packed(self) -> bool:
        """One more repair, for what only the packed game has shown. True when there is a new version to pack."""
        work = self._what_only_the_packed_game_shows()[:FIXES_PER_ROUND]
        if not work or self.data.get("mended") or self._no_more_writing():
            return False
        self.data["mended"], self.data["standards"] = True, None        # the test after it goes through everything again
        tried = self.data.setdefault("repairs", {"rounds": 0, "given_up": []})
        tried["rounds"] += 1
        self.touch(now=f"Fixing: {work[0]['what']}")
        events = self.data["review"].get("events") or []

        def for_the_code(_left: list[dict], _sure: int) -> tuple[list[dict], Callable[[str, str], str]]:
            return work, lambda screen, models: agents.fix_text(work, events, limit=self.deps.coder_limit(), screen=screen, models=models)

        def say(_work: list[dict]) -> None:
            self.tell_once("fix packed", "I played the packed game once more, and this was not right. I'm fixing it now:\n" + "\n".join(f"- {item['what']}" for item in work))
        # All of it was met while playing, and that is the work of the code (fault_places).
        return bool(self._try_out("repairs", [], (work,), for_the_code, say))

    def _face(self) -> tuple[str, int]:
        """Name and number as the finished program itself says them."""
        face = self._last_packed().get("face") or {}
        return str(face.get("name") or self._name()), int(face.get("version") or self.doc["build"])

    def _file_lines(self) -> list[str]:
        """What the report says about the file that can be passed on."""
        built = self._last_packed()
        return game_package.block(self.data.get("packed") or {}, built.get("needs") or {}, self.data.get("tried") or {}, built.get("bought"))

    def _how_to_play(self) -> str:
        play = self.template.get("play") or {}
        name, version = self._face()
        lines = [name, f"Version {version}", "", str((self.template.get("idea") or {}).get("one_line") or ""), "",
                 "START", *game_package.start_lines(name, version, full_screen=bool(self._last_packed().get("face")), log=bool(self._last_packed().get("closed"))),
                 "", "KEYS"]
        lines += self._key_lines()
        lines += ["", "HOW TO WIN", str(play.get("win") or ""), "", "HOW YOU LOSE",
                  str(play.get("lose") or "") or "Nobody can lose this game."]
        # Only what the test has seen: closed hard, opened again, and everything was there.
        seen = any(row["id"] == "saving" and row["state"] == quality.YES for row in (self.data.get("review") or {}).get("rows") or [])
        if seen and (saves := game_saves.line(self.template)):
            lines += ["", "SAVING", saves]
        return "\r\n".join(lines) + "\r\n"

    def _key_lines(self) -> list[str]:
        """The keys, and what is known of each: only what was not seen to work is marked."""
        rows = {row["id"]: row for row in (self.data.get("review") or {}).get("rows") or self.data.get("before_rows") or []}
        out = []
        for number, item in enumerate((self.template.get("play") or {}).get("controls") or [], 1):
            row = rows.get(f"control.{number}") or {}
            mark = {quality.NO: "does not work yet", quality.PARTLY: str(row.get("why") or "only a part of it works"),
                    quality.YES: ""}.get(str(row.get("state")), "not checked" if rows else "")
            out.append(f"{item.get('press')}: {item.get('does')}" + (f" ({mark})" if mark else ""))
        return out if rows else [PLANNED_KEYS, "", *out]

    def _unchecked(self, review: dict) -> list[str]:
        """Details nobody could prove. A part of something that is not in the game is no open question."""
        gone = {row["id"] for row in review.get("rows") or [] if row["state"] == quality.NO}
        return agents.unchecked_lines({"not_checked": [
            item for item in review.get("not_checked") or [] if str(item).split()[0].rstrip(":") not in gone]}, self.template)

    def _verdict(self, packed: bool) -> None:
        """What works and what does not, gathered from every step."""
        review = self.data.get("review") or {}
        done = [job for job in self.data["jobs"] if job["state"] == "done"]
        if not self._worth_testing():
            why = self._why_left_out("none of my tries worked")
            self.doc["asked"] = self.data.get("before_asked") or []
            self.doc["works"] = self.data.get("before_works") or []
            self.doc["problems"] = [f"The change you asked for is not in the game, because {why}.",
                                    *(self.data.get("before_problems") or [])][:12]
            return
        self.doc["asked"] = quality.asked(review.get("rows"))
        works = list(review.get("works") or [])
        if not works and done:
            works = ["The game starts and runs."] if review.get("starts") else []
        proven = rule_check.works(self.data.get("rules_checked"), review, self.template)
        works = works[:10 - len(proven)] + proven
        tries = (self.data.get("repairs") or {}).get("tries") or {}
        problems = [item["what"] + owner_notes.tried(_tries(tries, item), bool(item.get("unsure") and not item.get("old")), _times)
                    + (" Tell me what to move or to make smaller, and I'll change the screen." if item.get("no_code") else "")
                    for item in review.get("problems") or [] if item["bad"] >= 2]
        not_made = [job["title"] for job in self.data["jobs"] if job["state"] != "done"]
        if not_made:
            why = self._why_left_out("it didn't work")
            what = "This change is not in the game" if self.change else "Not in the game"
            problems.append(f"{what}, because {why}: {_listed(not_made)}.")
        if self.data.get("not_on_screen"):
            problems.append(owner_notes.missing(self.data["not_on_screen"]))
        missing = [job["title"] for job in self.data.get("left_out") or []
                   if job["title"] not in (self.data.get("built_parts") or [])]
        if self.change and missing:
            problems.append(f"Still not in the game from before: {_listed(missing)}.")
        silent = not agents.sound_lines(self.data.get("assets") or [])   # that is said in its own words below
        no_sound = [] if silent else [quality.called(row) for row in self._no_sound_for(review.get("rows"))]
        if no_sound:
            problems.append("I found no sound for this: " + "; ".join(no_sound[:5])
                            + (f"; and {len(no_sound) - 5} more" if len(no_sound) > 5 else "") + ".")
        problems += quality.weak_words({key: grade for key, grade in (review.get("grades") or {}).items()
                                        if not (silent and key == "sound")},
                                       [item for item in review.get("problems") or [] if item["bad"] >= 2], template=self.template, german=self._german())
        if review.get("how_far"):
            problems.append(review["how_far"])
        if not packed and self.doc["results"].get("game_zip"):
            problems.append("The download is still the version from before.")
        problems += game_face.trouble(self._last_packed().get("needs") or {})
        if (self.data.get("tried") or {}).get("why"):
            problems.append("I unpacked the download into an empty folder, and the game did not start there.")
        if not review:
            problems.append("Nobody has test-played this version.")
        elif not review.get("played"):
            problems.append("It could only be checked by looking at it, not by playing it.")
        elif review.get("cut_short"):
            problems.append("Another program on this PC closed the game while it was being tested, so parts of it are "
                            "not checked.")
        elif self.data.get("player") not in ("jev", "rounds"):
            problems.append(
                "Jev, the AI test player, costs a few cents, and your limit didn't cover that, so only "
                "a simple test player tried the game." if self.data.get("jev_too_dear") else
                "Jev, the AI test player, wasn't available, so only a simple test player tried the game.")
        unchecked = len(self._unchecked(review))
        if unchecked > 1:
            problems.append(f"{unchecked} details from your template couldn't be proven by the test. "
                            "The report lists them, so you know what to try yourself.")
        if review and not review.get("saw_pictures"):
            problems.append("No AI looked at the pictures of the game this time, so problems with "
                            "how it looks may have been missed.")
        old = [name for name in ("flythrough", "trailer")
               if name not in self._made() and self.doc["results"].get(name)]
        for line in self.data.get("film_problems") or []:
            problems.append(line)
        if old:
            problems.append("The " + _listed(["fly-through" if name == "flythrough" else name
                                              for name in old])
                            + " still show" + ("s" if len(old) == 1 else "")
                            + " the version before this change.")
        if silent:
            problems += [] if SILENT_FILMS in problems else ["The game itself has no sound yet."]
        elif not no_sound and self._missing_sounds():      # said above in other words
            problems.append("Some sounds are missing, because nobody recorded them. The report lists them.")
        if not silent and self._other_sounds():
            problems.append("Some sounds are not quite what you asked for, because nobody recorded that. The report lists them.")
        self.doc["works"] = list(dict.fromkeys(works))[:10]
        self.doc["problems"] = list(dict.fromkeys(problems))[:20]

    def _missing_sounds(self) -> list[str]:
        assets = self.data.get("assets") or []
        return (self._safely(sound_finder.gaps, self.template, assets) or []) if agents.sound_lines(assets) else []

    def _other_sounds(self) -> list[str]:
        return self._safely(sound_finder.nearly, self.template, self.data.get("assets") or []) or []

    def _why_left_out(self, failed: str) -> str:
        return {"money": "the spending limit was reached",
                "no_answer": "the AI that writes the code stopped answering",
                "time": "it took too long"}.get(_left_out(self.doc)[1] or "", failed)

    def _report(self) -> None:
        review = self.data.get("review") or {}
        idea = self.template.get("idea") or {}
        lines = [f"# {self._name()}", "", str(idea.get("one_line") or ""), ""]
        if self.change:
            lines += ["## What you asked for", "", self.change, ""]
        lines += ["## What works", ""] + [f"- {line}" for line in self.doc["works"] or
                                         ["Nothing could be proven."]]
        lines += ["", "## Not right yet", ""] + [f"- {line}" for line in self.doc["problems"] or
                                                 ["Nothing we know of."]]
        if self.doc["asked"]:
            lines += ["", "## What you asked for, and is it in the game?", ""]
            lines += [f"- **{item['what']}**: {item['state']}." + (f" {item['why'].rstrip('.')}." if item["why"] else "")
                      for item in self.doc["asked"]]
        silent = self._missing_sounds()
        if silent:
            lines += ["", "## Silent, because nobody recorded it", ""] + [f"- {line}" for line in silent]
        if other := self._other_sounds():
            lines += ["", "## You hear it, but it is not quite what you asked for", ""] + [f"- {line}" for line in other]
        nicer = [item["what"] for item in review.get("problems") or [] if item["bad"] < 2]
        if nicer:
            lines += ["", "## Could be nicer", ""] + [f"- {line}" for line in nicer]
        unchecked = self._unchecked(review) + [item["what"] for item in filter(None, [review.get("wish")])]
        unchecked += [f"I saw this in a version I took back, so it may be in yours too: {line}"
                      for line in self.data.get("maybe") or [] if line not in self.doc["problems"]]
        if unchecked:
            lines += ["", "## Nobody has checked this yet", ""] + [f"- {line}" for line in unchecked]
        lines += ["", "## What DEX wrote", ""]
        lines += [f"- {job['title']}: " + ("written" if job["state"] == "done" else "not in the game")
                  for job in self.data["jobs"]]
        if shelf := self._safely(self._shelf_line):
            lines.append(f"- {shelf}")
        # What nobody has seen may not be there at all; the table says that.
        seen = {row["name"] for row in review.get("rows") or [] if row["kind"] == "cast" and row["seen"]}
        shapes = [name for name in self.data.get("missing_models") or [] if name in seen]
        if shapes:
            lines.append("- No ready model, so " + (
                "something else stands in: " if agents.model_lines(self.data.get("assets") or []) else
                "it is put together from simple shapes: ") + _listed(shapes, 12))
        if self.data.get("flags"):
            lines.append("- " + self.data["flags"])
        lines += [f"- {line}" for line in self.data.get("differs") or []]
        if self.data.get("other_look"):
            lines.append("- No realistic model yet, so a simpler one is used: " + _listed(self.data["other_look"], 12))
        if review.get("played"):
            minutes = max(1, round(float(review.get("seconds") or 0) / 60))
            lines.append(f"- {self._player()} played it for {minutes} minute{'s' if minutes > 1 else ''} and did "
                         f"{review.get('calls')} things in it")
        if about_the_file := self._file_lines():
            lines += ["", "## The file you can pass on", ""] + [f"- {line}" for line in about_the_file]
        to_check = self._last_packed().get("before_selling") or {}
        if to_check:
            lines += ["", "## Check this before you sell the game", ""]
            lines += [f"- {', '.join(things)}: {why}." for why, things in to_check.items()]
        lines += ["", "## How to play", ""] + [f"- {line}" if ": " in line else line for line in self._key_lines()]
        lines += ["", "## Money", "",
                  f"This build cost {_money(self.doc['cost_usd'])} of the "
                  f"{_money(self.doc['limit_usd'])} you allowed."
                  + (f" An earlier try at it cost {_money(self.data['cost_so_far'])}."
                     if self.data.get("cost_so_far") else ""), ""]
        self.files.mkdir(parents=True, exist_ok=True)
        part = self.files / "report.md.part"
        part.write_text("\n".join(lines), encoding="utf-8")
        self.doc["results"]["report"] = self._publish(part, "report.md")

    def _last_words(self) -> str:
        """One sentence. What works, what doesn't and how to start it stands on the card below it."""
        lost = [job for job in self.data["jobs"] if job["state"] != "done"]
        review = self.data.get("review") or {}
        serious = [item for item in review.get("problems") or [] if item["bad"] >= 2]
        worst = next(iter(serious), None)
        fixable = any(not item.get("no_code") for item in serious)
        broken = f"it has a big problem: {worst['what']}" if worst and worst["bad"] == 3 else ""
        if self.change:
            unseen = False
            opening = ("The change is in." if not lost else
                       "I couldn't get this change to work, so your game is as it was before."
                       if len(lost) == len(self.data["jobs"]) else
                       f"Most of the change is in, but not this: {_listed([job['title'] for job in lost], 4)}.")
            # First what the owner asked for and did not get, then what came with the change.
            asked = {agents.same(item) for item in self._to_repair()}
            wrong = [item for item in serious if agents.same(item) in asked or item.get("wished")] + [item for item in serious if item.get("by_change") is True]
            not_right = next((item for item in wrong if not item.get("unsure")), next(iter(wrong), None))
            tries = (self.data.get("repairs") or {}).get("tries") or {}
            seen = [item for item in serious if not (item.get("unsure") and _tries(tries, item))]
            big = next((item for item in seen if item["bad"] == 3), None)
            if self._worth_testing() and not_right and not_right not in seen and big:
                opening = f"{opening} And it has a big problem: {big['what']}" if lost else f"I've made the change, but it has a big problem: {big['what']}"
            elif self._worth_testing() and not_right and not_right not in seen:
                # It was repaired, and the test after that saw neither that it is right now nor that it is still wrong.
                unseen, fixable = True, False
                opening = owner_notes.not_seen([item for item in wrong if item not in seen], opening)
            elif self._worth_testing() and not_right:
                opening = f"{opening} And this isn't right yet: {not_right['what']}" if lost else f"I made the change, but it isn't right yet: {not_right['what']}"
            elif broken and self._worth_testing():
                opening = f"{opening} And {broken}" if lost else f"I've made the change, but {broken}"
            if self.data.get("not_on_screen") and self._worth_testing():
                opening += " " + owner_notes.missing(self.data["not_on_screen"])
            if unseen:
                older = [item for item in seen if not item.get("no_code")]
                opening += " Please have a look at that yourself." + (owner_notes.older(len(older)) if older else " If it is still wrong, press Try to fix it.")
            if worst and not lost and not not_right and not broken:
                return opening + (owner_notes.older(len(serious)) if fixable else "")
        else:
            unchecked = len(self._unchecked(review))
            if broken:
                opening = f"I've built {self._name()}, but {broken}"
            elif worst or lost or any(row["state"] == quality.NO for row in review.get("rows") or []):
                opening = f"You can play {self._name()}, but it isn't complete yet."
            elif not review.get("by_ai") or unchecked * 2 > len(agents.checks(self.template)):
                opening = (f"{self._name()} is built and it runs, but the test couldn't prove that "
                           "everything in it works.")
            else:
                opening = f"{self._name()} is ready to play."
        if fixable and (not lost or self.change and self._worth_testing() and (not_right or broken)):
            opening += " Press Try to fix it if you want me to work on that."
        elif lost and not self.change:
            opening += f" Press Build the rest for {_listed([job['title'] for job in lost], 4)}."
        return opening

    # -- other endings -----------------------------------------------------------------
    def _end_paused(self, text: str) -> None:
        """Only the player can take the next step; the build itself is fine."""
        self._put_down("Paused until you press Keep building")
        self.log("paused: " + text)
        self.touch()
        self.tell(text, kind="problem")

    def _put_down(self, now: str) -> None:
        with self._lock:
            for item in [*self.doc["steps"], *(self.data.get("jobs") or [])]:
                if item["state"] == "now":
                    item["state"] = "later"
            self.doc.update(status="stopped", now=now)

    def _end_stopped(self) -> None:
        self._put_down("Paused. Everything that was finished is safe.")
        self.log("stopped by the player")
        self.touch()
        if not self._called_back():
            self.tell("I've paused the build. Everything that was finished is safe. Press Keep "
                      "building and I'll go on from here.", status="done")

    def _end_badly(self, text: str, *, decide: bool = False) -> None:
        with self._lock:
            for step in self.doc["steps"]:
                if step["state"] == "now":
                    step["state"] = "failed"
            self.doc.update(status="failed", now="The build stopped", finished_at=utcnow(),
                            works=self.data.get("before_works") or [],
                            problems=[text, *(self.data.get("before_problems") or [])])
        # With an earlier version still there, the player keeps it at hand.
        playable = bool(self.doc["results"].get("game_zip"))

        def ended(session: dict) -> None:
            session["stage"] = "done" if playable else "template" if decide else "building"
        self._chat(ended)
        self.touch()
        self.tell(text + (" The version from before still works." if playable else ""),
                  kind="problem")


_NO_PRICE = ("I don't know what the AI that writes the code costs, so I can't keep to a limit with it. I've paused "
             "the build and nothing is lost. Pick another AI for the writing, then press Keep building.")


def _plan_words(text: str) -> str:
    """What the player has to do so that the Claude plan can write again."""
    if "not installed" in text:
        return ("The Claude program is not on the DEX PC any more, and it is what writes your game on "
                "your Claude plan. Everything that was finished is safe. Install it there, then press "
                "Keep building.")
    if "API account" in text:
        return ("The Claude program on the DEX PC is signed in with an account that is billed for every "
                "use, not with your plan, so I stopped before anything was billed. On the DEX PC, open a "
                "terminal and run: claude auth login. Choose your plan there, then press Keep building.")
    return ("Your Claude plan needs a new sign-in, so I've paused the build. Everything that was finished "
            "is safe. On the DEX PC, open a terminal and run: claude auth login. Then press Keep "
            "building and I'll go on from here.")


# What the player reads next to a step that broke.
_TROUBLE = {
    "models": "Some models are missing", "split": "Went on without a full plan",
    "code": "Not everything worked", "test": "Couldn't be tested properly",
    "fix": "Not everything could be fixed", "film": "The films didn't work this time",
    "finish": "Not everything could be packed",
}


class _Watched:
    """The provider store the coder gets: it knows this game's writer, waits when the
    writer needs a break, ends at once on a stop, and shows progress."""

    def __init__(self, run: _Run):
        self._run = run
        self._store = run._providers()
        self._tries = 0
        self._failed: Exception | None = None    # why the last call brought nothing
        self.tired = False                   # every wait was used up and still no answer
        self.halt: Exception | None = None   # the build has to end, whatever the coder says

    def __getattr__(self, name: str) -> Any:
        return getattr(self._store, name)

    def complete(self, *args: Any, **kwargs: Any) -> dict:
        import providers

        self._tries += 1
        if self._tries > 1:
            self._run.touch(note=f"Try {self._tries}: repairing the last one")
        coder = self._run.data.get("coder") or {}
        try:
            self._run._check_stop()
            answer = self._run._patiently(lambda: self._store.complete(*args, **kwargs), coder, self)
            self._run._only_thought = 0
            return answer
        except providers.ProviderError as exc:
            self._failed = exc
            raise
        except (_Stopped, _GiveUp) as exc:
            self.halt, self._failed = exc, None
            # Said in the coder's language, so it puts the old code back and closes its books.
            raise providers.ProviderError("stopped before there was an answer", cost_usd=0.0) from None

    def reserve(self, *args: Any, **kwargs: Any) -> dict:
        self._failed = None
        done = _when_free(lambda: self._store.reserve(*args, **kwargs))
        self._run._put_aside[str(kwargs.get("job_id"))] = float(kwargs.get("estimated_cost") or 0)
        return done

    def settle(self, project_id: str, job_id: str, actual: float, **kwargs: Any) -> dict:
        most = self._run._put_aside.get(str(job_id), 0.0)
        if kwargs.get("status") == "failed" and not actual:  # the coder does not know what it cost
            actual = _lost_cost(self._failed, most)
        done = _when_free(lambda: self._store.settle(project_id, job_id, actual, **kwargs))
        self._run._put_aside.pop(str(job_id), None)
        self._run.touch()
        return done


def _when_free(action: Callable[[], Any]) -> Any:
    """DEX itself writes to the same database; a busy moment must not cost a paid answer."""
    for attempt in range(6):
        try:
            return action()
        except sqlite3.OperationalError as exc:
            if attempt == 5 or "locked" not in str(exc):
                raise
            time.sleep(1 + attempt)

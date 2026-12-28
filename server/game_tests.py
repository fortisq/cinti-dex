"""The tests that the writer of a game puts into its own code: DEX runs them itself, for every kind of game.

A card game once came with 14 such tests. The one that dealt a thousand hands failed, and nobody ever knew, because a build
only compiles the game without them. So they are run after the last part and after every round of repairs, only the game's own
and not those of the host, without a window and with a time limit. Nothing here asks an AI.

    found(code)                    -> the tests that stand in the code, {name: Test}
    run(adapter, folder, code)     -> what came of them: Result as a dict, kept with the review of this version
    compare(result, before, code)  -> which tests of the version before are gone, emptied or switched off
    faults(result, asked)          -> what of it is work for the writer, once with the question who is wrong, game or test
    at_the_end(first, now)         -> the one plain sentence for the owner, "" when nothing was ever wrong

A test may be corrected, moved or renamed. It may be switched off with a reason (`#[ignore = "..."]`) when DEX has asked about it: that
counts as explained. It may not vanish, and it may not lose its checks.
"""

from __future__ import annotations

import difflib
import hashlib
import os
import re
import subprocess
import time
from pathlib import Path
from typing import Any, Callable, Iterable, NamedTuple

from coder_failures import rust_errors

FAILING, GONE = "own tests", "own tests gone"      # the kinds of the two faults
WHERE = ["own tests", ""]                          # "by" of both, and what is `measured` when the tests were run
RUN_SECONDS = 180           # for all tests together
ONE_SECONDS = 40            # for one that did not come to its end with the others
MOST_ALONE = 6              # so many are tried alone after that
BUILD_SECONDS = 2400
MOST_KEPT = 60              # tests whose whole text is kept, to know one again under another name; of the others only the beginning
MOST_NAMED = 600
MOST_TEXT, SHORT_TEXT = 1600, 260
ALIKE = 0.6                 # so much of its words found again, and a test has only got another name
REASON = 3                  # words of a reason

_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
_FN = re.compile(r"((?:#\s*\[[^\]]*\]\s*)+)(?:pub(?:\([^)]*\))?\s+)?(?:async\s+)?fn\s+(\w+)\s*\(")
_MOD = re.compile(r"\bmod\s+(\w+)\s*\{")
_CHECKS = re.compile(r"\b(?:debug_)?assert\w*\s*!|\bpanic\s*!|\bunreachable\s*!|\.\s*unwrap\w*\s*\(|\.\s*expect\w*\s*\(|\bErr\s*\(|\?\s*;|\b(?:check|prove|expect|must|holds?)\w*\s*\(")
_WEAK = re.compile(r"\.\s*unwrap\w*\s*\(|\.\s*expect\w*\s*\(|\bErr\s*\(|\?\s*;")          # says that something is there, and not that it is right
_ASSERT = re.compile(r"\b(?:debug_)?(assert\w*)\s*!\s*([(\[{])")
_NEVER = re.compile(r"\b(?:(?:if|while)\s+false|for\s+[^{;]*?\bin\s+\(?\s*(\d[\d_]*)\s*\.\.\s*(\d[\d_]*)\s*\)?|for\s+[^{;]*?\.\s*take\s*\(\s*0\s*\))\s*\{")
_NOT_COMPILED = re.compile(r"#\s*!?\s*\[\s*cfg\s*\(\s*(?:any\s*\(\s*\)|false|not\s*\(\s*test\s*\))\s*\)\s*\]")
_DEFINED = re.compile(r"\b(?:fn|struct|enum|const|static|trait|type)\s+([A-Za-z_]\w*)")


class Test(NamedTuple):
    file: str
    line: int
    text: str
    checks: int
    ignored: str | None         # the reason, "" for none, None when it is not switched off
    strong: int = 0             # those among the checks that say what is right
    panics: bool = False        # it passes when it falls over


def _blank(text: str) -> str:
    """The Rust source with comments and texts blanked out at the same length, to count brackets in."""
    pattern = (r'//[^\n]*|/\*.*?\*/|\bb?r(#*)".*?"\1|"(?:\\.|[^"\\])*"|' + r"'(?:\\.|[^'\\\n])'")
    return re.sub(pattern, lambda one: re.sub(r"[^\n]", " ", one[0]), text, flags=re.S)


def _closing(code: str, start: int) -> int:
    depth = 0
    for at in range(start, len(code)):
        depth += {"{": 1, "}": -1}.get(code[at], 0)
        if not depth:
            return at + 1
    return len(code)


def _parts(words: str, text: str) -> list[str]:
    """The words of a call, cut at its own commas. ``words`` is the ``text`` with its texts blanked."""
    out, depth, begin = [], 0, 0
    for at, sign in enumerate(words):
        depth += (sign in "([{") - (sign in ")]}")
        if sign == "," and not depth:
            out.append(text[begin:at])
            begin = at + 1
    return [part.strip() for part in [*out, text[begin:]]]


def _runs(body: str) -> str:
    """What of a test is ever done, every sign at its place: nothing after its first own `return`, and nothing in a loop without a round."""
    while (one := _NEVER.search(body)) is not None:
        if one[1] and int(one[1].replace("_", "")) < int(one[2].replace("_", "")):
            body = body[:one.start()] + " " * (one.end() - one.start() - 1) + body[one.end() - 1:]       # it has rounds: only its head goes
        else:
            end = _closing(body, one.end() - 1)
            body = body[:one.start()] + " " * (end - one.start()) + body[end:]
    depth = 0
    for one in re.finditer(r"[{}]|\breturn\b", body):
        depth += {"{": 1, "}": -1}.get(one[0], 0)
        if one[0] == "return" and not depth and not re.search(r"(?:=>|\|\|?|\belse)\s*$", body[:one.start()]):
            return body[:one.start()]
    return body


def _checks(bare: str, text: str) -> tuple[int, int]:
    """(all checks, those that say what is right) of the inside of a test. `assert!(true)` and `assert_eq!(a, a)` hold whatever the game does."""
    body, empty = _runs(bare), 0
    for one in _ASSERT.finditer(body):
        begin, depth = one.end(), 1
        end = next((at for at in range(begin, len(body)) if not (depth := depth + (body[at] in "([{") - (body[at] in ")]}"))), len(body))
        said = _parts(body[begin:end], text[begin:end])[:2 if one[1].startswith(("assert_eq", "assert_ne")) else 1]
        names = [word for word in re.findall(r"(?<![\w.])[A-Za-z_]\w*", _blank(" ".join(said))) if word not in ("true", "false")]
        empty += not names or one[1].startswith("assert_eq") and len(said) == 2 and said[0] == said[1]
    every = len(_CHECKS.findall(body)) - empty
    return max(every, 0), max(every - len(_WEAK.findall(body)), 0)


def module_of(path: str) -> str:
    """ "src/game/cardgame.rs" -> "game::cardgame"."""
    parts = path.removeprefix("src/").removesuffix(".rs").split("/")
    return "::".join(parts[:-1] if parts[-1] == "mod" else parts)


def found(code: dict[str, str]) -> dict[str, Test]:
    """Every `#[test]` of the game by its full name, "game::cardgame::tests::a_thousand_random_deals"."""
    out: dict[str, Test] = {}
    for path, text in code.items():
        if not path.endswith(".rs") or "#[test]" not in text.replace(" ", ""):
            continue
        bare = _blank(text)
        mods = [(one.end() - 1, _closing(bare, one.end() - 1), one[1]) for one in _MOD.finditer(bare)]
        dead = [(mark.start(), _closing(bare, at) if (at := bare.find("{", mark.end())) >= 0 else len(bare)) for mark in _NOT_COMPILED.finditer(bare)
                if re.match(r"\s*(?:#\s*\[[^\]]*\]\s*)*(?:pub(?:\([^)]*\))?\s+)?mod\s+\w+\s*\{", bare[mark.end():])]
        for one in _FN.finditer(bare):
            marks = text[one.start(1):one.end(1)]
            if _NOT_COMPILED.search(bare[one.start(1):one.end(1)]) or any(start < one.start() < stop for start, stop in dead):
                continue
            if not re.search(r"#\s*\[\s*test\s*\]", bare[one.start(1):one.end(1)]):
                continue
            begin = bare.find("{", one.end())
            if begin < 0:
                continue
            end = _closing(bare, begin)
            inside = [name for start, stop, name in mods if start < one.start() < stop]
            off = re.search(r'#\s*\[\s*ignore\s*(?:=\s*"((?:\\.|[^"\\])*)")?\s*\]', marks)
            panics = bool(re.search(r"#\s*\[\s*should_panic", marks))
            checks, strong = _checks(bare[begin + 1:end - 1], text[begin + 1:end - 1])
            out["::".join([module_of(path), *inside, one[2]])] = Test(
                path, text.count("\n", 0, one.start(2)) + 1, text[one.start(2):end], checks + panics, None if off is None else (off[1] or "").strip(), strong + panics, panics)
    return out


def in_words(name: str) -> str:
    """ "game::cardgame::tests::a_thousand_random_deals" -> "a thousand random deals"."""
    return name.rsplit("::", 1)[-1].replace("_", " ").strip()


# ---------------------------------------------------------------------------
# Running them
# ---------------------------------------------------------------------------

def fingerprint(folder: Path, code: dict[str, str]) -> str:
    """The same code gives the same result, so nothing is compiled twice."""
    mark = hashlib.sha256()
    for name, text in sorted(code.items()):
        mark.update(f"{name}\0{text}\0".encode())
    for path in sorted((folder / "src").glob("*.rs")):
        if path.name != "game.rs":
            mark.update(path.name.encode() + path.read_bytes())
    for path in (folder / "Cargo.toml", folder / "systems.json"):
        mark.update(path.read_bytes() if path.is_file() else b"-")
    return mark.hexdigest()[:20]


def run(adapter: Any, folder: Path, code: dict[str, str], *, stop: Callable[[], bool] = lambda: False, before: dict | None = None) -> dict:
    """Compiles and runs the game's own tests. ``code``: its files, without those of the host.

    {"ran", "why", "sha", "total", "passed", "failed": [{"name", "file", "line", "said", "hangs"}], "off": {name: reason}, "tests": {name: {"file", "text", "checks",
    "uses"}}, "seconds", "build_seconds"}. "ran" is False with "why" when nobody can say anything: that is never a fault of the writer."""
    tests = found(code)
    out: dict[str, Any] = {"ran": True, "why": "", "sha": fingerprint(folder, code), "total": len(tests), "passed": 0, "failed": [],
                           "off": {name: test.ignored for name, test in tests.items() if test.ignored is not None},
                           "tests": _kept(tests, code), "seconds": 0.0, "build_seconds": 0.0}
    if before and before.get("ran") and before.get("sha") == out["sha"]:
        return {**before, "again": True}
    if len(out["off"]) == len(tests):
        return out                  # nothing to run
    began, log = time.monotonic(), folder / "Builds" / "bevy-own-tests.log"
    try:
        exit_code, said = adapter.runner([str(adapter.cargo_path), "test", "--release", "--no-run"], folder, log, BUILD_SECONDS)
    except Exception as exc:  # noqa: BLE001 - without a compiler nobody knows anything
        return {**out, "ran": False, "why": f"the compiler could not be started: {exc}"}
    out["build_seconds"] = round(time.monotonic() - began, 1)
    if exit_code:
        mine = [block for block in re.split(r"\n(?=error(?:\[|:))", "\n" + said) if re.search(r"-->\s*src[\\/]game(?:\.rs|[\\/])", block)]
        if not mine:
            return {**out, "ran": False, "why": "the tests of the host do not compile, so nobody could run those of the game: " + rust_errors(said, 600)}
        return {**out, "broken": rust_errors("\n".join(mine), 1500),
                "failed": [{"name": "", "file": "", "line": 0, "said": "", "hangs": False}]}
    program = next(iter(re.findall(r"(?m)^\s*Executable [^\n]*?\((.+\.exe|[^\n]+)\)\s*$", said)[-1:]), "")
    program = Path(program) if Path(program).is_absolute() else folder / program
    if not program.is_file():
        return {**out, "ran": False, "why": "the compiler did not say where the program with the tests lies"}
    began = time.monotonic()
    names = _listed(program, folder)
    if names is None:
        return {**out, "ran": False, "why": "the program with the tests did not say what is in it"}
    out["total"] = len(names)
    out["tests"] = _compiled(out["tests"], names)
    results = _all(program, folder, [name for name in names if name not in out["off"]], stop)
    out["seconds"] = round(time.monotonic() - began, 1)
    if stop():
        return {**out, "ran": False, "why": "the build was stopped"}
    out["passed"] = sum(one["ok"] for one in results.values())
    out["off"] = {name: reason for name, reason in out["off"].items() if name in names}
    for name, one in results.items():
        if not one["ok"]:
            test = tests.get(name)
            out["failed"].append({"name": name, "file": test.file if test else "", "line": test.line if test else 0, "said": one["said"][:700], "hangs": one["hangs"]})
    return out


def _compiled(tests: dict[str, dict], names: list[str]) -> dict[str, dict]:
    """Only those that are in the program. A test stands in the text all the same when no `mod` names its file any more. It counts by its own name, because
    a file may have got another place with `#[path]`."""
    left: dict[str, int] = {}
    for name in names:
        left[name.rsplit("::", 1)[-1]] = left.get(name.rsplit("::", 1)[-1], 0) + 1
    out = {}
    for name in sorted(tests, key=lambda name: name not in names):
        if left.get(short := name.rsplit("::", 1)[-1], 0) > 0:
            left[short] -= 1
            out[name] = tests[name]
    return {name: tests[name] for name in tests if name in out}


def _pieces(code: dict[str, str]) -> dict[str, str]:
    """What the game calls something -> its words without its name: so a piece is known again that only got another name."""
    out: dict[str, str] = {}
    for path, text in code.items():
        if path.endswith(".rs"):
            bare = _blank(text)
            for one in _DEFINED.finditer(bare):
                ends = re.compile(r"[;{]").search(bare, one.end())
                end = len(bare) if ends is None else _closing(bare, ends.start()) if ends[0] == "{" else ends.end()
                out.setdefault(one[1], " ".join(re.findall(r"\w+|[^\w\s]", bare[one.end():end]))[:240])
    return out


def _kept(tests: dict[str, Test], code: dict[str, str]) -> dict[str, dict]:
    """What the next version is compared with: the text of each test and which names of the game it uses."""
    own = set()
    for path, text in code.items():
        if path.endswith(".rs"):
            bare = _blank(text)
            cut = re.search(r"#\s*\[\s*cfg\s*\(\s*test\s*\)\s*\]", bare)
            own |= set(_DEFINED.findall(bare[:cut.start()] if cut else bare))
    pieces = _pieces(code)
    out = {}
    for number, (name, test) in enumerate(list(tests.items())[:MOST_NAMED]):
        uses = sorted({word for word in re.findall(r"\b[A-Za-z_]\w*\b", _blank(test.text)) if word in own} - {name.rsplit("::", 1)[-1]})[:24]
        out[name] = {"file": test.file, "checks": test.checks, "strong": test.strong, "panics": test.panics, "text": test.text[:MOST_TEXT if number < MOST_KEPT else SHORT_TEXT],
                     "uses": uses, "like": {word: pieces.get(word, "") for word in uses[:8]}}
    return out


def _start(program: Path, folder: Path, words: list[str], seconds: float, stop: Callable[[], bool]) -> tuple[int | None, str]:
    """Runs the tests in a folder where nobody sees a window. (None, what it said so far) when the time was up."""
    import jev

    env = jev.child_env({"RUST_BACKTRACE": "0", "NO_COLOR": "1"})
    for name in [name for name in env if name.upper().startswith("DEX_")]:      # a game must not think that it is filmed or played
        env.pop(name)
    out = folder / "Builds" / "bevy-own-tests-run.log"
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8", errors="replace") as log:
        child = subprocess.Popen([str(program), *words], cwd=str(folder), stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT, env=env, creationflags=_NO_WINDOW)
        until, code = time.monotonic() + seconds, None
        try:
            while code is None and time.monotonic() < until and not stop():
                try:
                    code = child.wait(timeout=0.25)
                except subprocess.TimeoutExpired:
                    pass
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=30)
    return code, out.read_text(encoding="utf-8", errors="replace")


def _listed(program: Path, folder: Path) -> list[str] | None:
    """The names of the game's own tests. The host has tests too, in files beside "game"."""
    code, said = _start(program, folder, ["--list", "--format", "terse"], 60, lambda: False)
    if code:
        return None
    return [name for name in re.findall(r"(?m)^(\S+): test\s*$", said) if name.startswith("game::")]


_LINE = re.compile(r"(?m)^test (\S+?)(?: - should panic)? \.\.\. (ok|FAILED|ignored)")


def _read(said: str) -> dict[str, dict]:
    out = {name: {"ok": word == "ok", "said": "", "hangs": False} for name, word in _LINE.findall(said) if word != "ignored"}
    # A test that prints has its words between its name and its result.
    for name, word in re.findall(r"(?ms)^test (\S+?)(?: - should panic)? \.\.\. (?!ok|FAILED|ignored)(?:(?!^test ).)*?^(ok|FAILED)\s*$", said):
        out.setdefault(name, {"ok": word == "ok", "said": "", "hangs": False})
    for name, words in re.findall(r"(?ms)^---- (\S+) stdout ----\n(.*?)(?=^---- \S+ stdout ----|^failures:\s*$|^test result:|\Z)", said):
        if name in out:
            out[name]["said"] = _heart(words)
    return out


def _heart(words: str) -> str:
    """What went wrong, without the lines that say the same in every test."""
    lines = [line.rstrip() for line in words.splitlines() if line.strip() and not re.match(r"\s*note: ", line)]
    at = next((number for number, line in enumerate(lines) if "panicked at" in line), 0)
    return "\n".join([re.sub(r"^thread '[^']*'(?: \(\d+\))? ", "", line) for line in lines[at:at + 9]] or lines[-6:])


def _all(program: Path, folder: Path, names: list[str], stop: Callable[[], bool]) -> dict[str, dict]:
    """Together, and what did not come to its end once more alone, so that one endless test does not hide the others."""
    out: dict[str, dict] = {}
    for at in range(0, len(names), 150):            # a command line has an end
        some = names[at:at + 150]
        _code, said = _start(program, folder, ["--exact", "--test-threads", "3", *some], RUN_SECONDS, stop)
        read = _read(said)
        out.update({name: read[name] for name in some if name in read})
    left = [name for name in names if name not in out]
    for number, name in enumerate(left):
        if stop():
            break
        if number >= MOST_ALONE:
            out[name] = {"ok": False, "said": "Nobody got to it: the tests before it did not come to an end in time.", "hangs": True}
            continue
        code, said = _start(program, folder, ["--exact", "--test-threads", "1", "--nocapture", name], ONE_SECONDS, stop)
        read = _read(said).get(name)
        if code is None:
            out[name] = {"ok": False, "said": f"It was still running after {ONE_SECONDS} seconds.", "hangs": True}
        elif code == 0:
            out[name] = {"ok": True, "said": "", "hangs": False}
        else:
            out[name] = {"ok": False, "said": (read or {}).get("said") or _heart(said) or f"The program ended with the code {code}.", "hangs": False}
    return out


# ---------------------------------------------------------------------------
# What has become of the tests of the version before
# ---------------------------------------------------------------------------

def _words(text: str) -> list[str]:
    return re.findall(r"\w+", text)


def compare(result: dict, before: dict | None, code: dict[str, str], asked: Iterable[str] = ()) -> list[dict]:
    """[{"name", "how": "gone" | "empty" | "off" | "panics", "text"}]: tests of the version before that can no longer say anything.

    One that only moved or was renamed is there. One whose own piece of the game is gone went with it, and a piece that only got another name is not gone. One that is switched off with a
    reason after DEX has ``asked`` about it is explained."""
    was, now, asked = (before or {}).get("tests") or {}, result.get("tests") or {}, set(asked)
    if not was:
        return []
    # With more than one keeps nobody can say that one is missing; that one was emptied can be said all the same.
    all_known = result.get("total", 0) <= MOST_NAMED
    short = {name.rsplit("::", 1)[-1]: name for name in now}
    taken = {name for name in was if name in now}
    known = set(_DEFINED.findall("\n".join(_blank(text) for path, text in code.items() if path.endswith(".rs"))))
    pieces = list(_pieces(code).values())
    out = []
    for name, old in was.items():
        there = name if name in now else short.get(name.rsplit("::", 1)[-1])
        if there is None:
            words = _words(old["text"])
            near = max(((difflib.SequenceMatcher(None, words, _words(one["text"][:len(old["text"])]), autojunk=False).ratio(), key) for key, one in now.items() if key not in taken), default=(0.0, ""))
            there = near[1] if near[0] >= ALIKE else None
        if there is None:
            uses, like = old.get("uses") or [], old.get("like") or {}
            # A piece of two words is like many others: it says nothing for or against.
            uses = [word for word in uses if word in known or len(like.get(word, "x" * 99).split()) > 3] or uses
            if all_known and (not uses or 2 * sum(word in known or _again(like.get(word, ""), pieces) for word in uses) >= len(uses)):
                out.append({"name": name, "how": "gone", "text": old["text"]})
            continue
        taken.add(there)
        off = (result.get("off") or {}).get(there)
        if off is not None and name not in ((before or {}).get("off") or {}):
            if not (name in asked and len(off.split()) >= REASON):
                out.append({"name": there, "how": "off", "text": old["text"]})
        elif old.get("checks") and not now[there]["checks"] or old.get("strong") and not now[there].get("strong"):
            out.append({"name": there, "how": "empty", "text": old["text"]})
        elif "panics" in old and now[there].get("panics") and not old["panics"]:
            out.append({"name": there, "how": "panics", "text": old["text"]})
    return out


def _again(piece: str, pieces: list[str]) -> bool:
    """Is a piece of the game with these words still there, whatever it is called now?"""
    words = piece.split()
    if len(words) < 4:
        return False
    return piece in pieces or any(abs(len(other.split()) - len(words)) <= len(words) // 2 and difflib.SequenceMatcher(None, words, other.split(), autojunk=False).ratio() >= 0.85 for other in pieces)


# ---------------------------------------------------------------------------
# What the writer and the owner hear
# ---------------------------------------------------------------------------

_WHO_IS_WRONG = ("First decide which of the two is wrong, the game or the test. Can what the test does ever happen in a round? When it can, the game is wrong: repair the game "
                 "and leave the test as it is. When the game never does it (a card chosen beyond the end of a row, a move the rules do not offer), the test is wrong: correct the "
                 "test, so that it does what the game does, and say in a comment above it what was wrong. Never delete a test, never empty it, never take its checks away. "
                 "Only one that cannot be put right may be switched off, with the reason: #[ignore = \"why, in one sentence\"].")


def faults(result: dict, lost: Iterable[dict] = ()) -> list[dict]:
    """In the shape of every counted fault (build_agents._counted_problems): what the owner reads and what the writer does."""
    out, failed, lost = [], result.get("failed") or [], list(lost)
    if result.get("broken"):
        out.append({"kind": FAILING, "bad": 2, "by": [WHERE], "ids": ["they do not compile"],
                    "what": "The game has checks of its own rules, but they cannot run.",
                    "fix": "Your own #[test] functions do not compile; `cargo build` never shows that. DEX runs them after every part. Repair the tests, or the game where they are right. "
                           "Never delete one to be rid of the message.\n" + result["broken"]})
    elif failed:
        names = [f'"{in_words(item["name"])}"' for item in failed]
        endless = [item for item in failed if item["hangs"]]
        out.append({"kind": FAILING, "bad": 2, "by": [WHERE], "ids": [item["name"] for item in failed],
                    "what": (f"The game checks its own rules, and one of these checks {'never comes to an end' if endless else 'fails'}: {names[0]}." if len(failed) == 1 else
                             f"The game checks its own rules, and {len(failed)} of these {result['total']} checks fail: {', '.join(names[:4])}{' and more' if len(names) > 4 else ''}."),
                    "fix": "Your own tests (#[test]) in the code of the game were run, and these do not pass:\n" + "\n".join(
                        f"- {item['name'].rsplit('::', 1)[-1]} ({item['file']}, line {item['line']}): {' '.join(item['said'].split())[:420]}" for item in failed[:6])
                    + f"\n{_WHO_IS_WRONG}"})
    if lost:
        said = {"gone": "is gone", "empty": "has no checks any more", "off": "was switched off", "panics": "passes now when it falls over (#[should_panic])"}
        out.append({"kind": GONE, "bad": 2, "by": [WHERE], "ids": [item["name"] for item in lost],
                    "what": f"{'One check' if len(lost) == 1 else f'{len(lost)} checks'} of the game's own rules {'has' if len(lost) == 1 else 'have'} vanished: "
                            f"{', '.join(chr(34) + in_words(item['name']) + chr(34) for item in lost[:4])}.",
                    "fix": "The version before had these tests, and what they check is still in the game. Put each one back with its checks, and repair what makes it fail:\n" + "\n".join(
                        f"- {item['name'].rsplit('::', 1)[-1]} {said[item['how']]}. It was:\n{item['text'][:max(300, 1500 // len(lost))]}" for item in lost[:4])})
    return out


def names_of(problems: Iterable[dict]) -> set[str]:
    return {name for item in problems if item.get("kind") in (FAILING, GONE) for name in item.get("ids") or []}


def record(result: dict) -> dict:
    """The numbers for the record of the build: what a person or a helper wants to know in a year."""
    return {"ran": result["ran"], "why": result["why"], "total": result["total"], "passed": result["passed"], "failed": [item["name"] for item in result["failed"]],
            "explained": result.get("off") or {}, "seconds": result["seconds"], "build_seconds": result["build_seconds"]}


def look(adapter: Any, folder: Path, code: dict[str, str], *, state: dict, before: dict | None, tried: Iterable[str] = (), hopeless: list[str] | None = None,
         stop: Callable[[], bool] = lambda: False) -> tuple[dict, list[dict]]:
    """One round for a build: (the result for the review, the faults). ``state``: what the build keeps about them over all rounds, {"asked", "rounds", "wrong"}.
    ``before``: the result of the version before, ``tried``: the keys of what the writer has just worked on. What he was asked about once and is
    still wrong goes to ``hopeless``: nobody sends it to him again, and it stays on the list as open."""
    result = adapter.own_tests(folder, code, stop=stop, before=before)
    asked = state.setdefault("asked", [])
    if before and FAILING in set(tried):
        asked += [name for name in [item["name"] for item in before.get("failed") or []] if name not in asked]
    if before and GONE in set(tried):
        asked += [f"{GONE}: {item['name']}" for item in before.get("lost") or [] if f"{GONE}: {item['name']}" not in asked]
    # What is missing is measured against the last version that had all of it, or a second round would find nothing to miss.
    known = {**before, "tests": before.get("whole") or before.get("tests") or {}} if before else None
    result["lost"] = lost = compare(result, known, code, asked) if result["ran"] and not result.get("broken") else (before or {}).get("lost") or []
    if lost or not result["ran"] or result.get("broken"):
        result["whole"] = (known or result)["tests"] or result["tests"]
    else:
        result.pop("whole", None)
    found_now = faults(result, lost)
    state["rounds"] = [*(state.get("rounds") or []), {**record(result), "lost": [item["name"] for item in lost]}][-12:]
    state["wrong"] = list(dict.fromkeys([*(state.get("wrong") or []), *names_of(found_now)]))[:40]
    if hopeless is not None:
        for kind, names in ((FAILING, [item["name"] for item in result["failed"]]), (GONE, [f"{GONE}: {item['name']}" for item in lost])):
            done = bool(names) and all(name in asked for name in names)
            if done and kind not in hopeless:
                hopeless.append(kind)
            elif not done and kind in hopeless:
                hopeless.remove(kind)
    return result, found_now


def at_the_end(state: dict | None, result: dict | None) -> str:
    """One plain sentence for the owner, only when something was wrong and is right now. What is still wrong stands in the list of what is not right yet."""
    wrong = (state or {}).get("wrong") or []
    if not wrong or not result or not result.get("ran") or result.get("failed") or result.get("lost"):
        return ""
    many = result["total"] - len(result.get("off") or {})
    if many < 1:
        return ""
    return f"The game checks its own rules, and {'something' if len(wrong) == 1 else f'{len(wrong)} things'} did not pass at first. Now all {many} checks do." if many > 1 else \
        "The game checks its own rules. That did not pass at first, and now it does."


def env_off() -> bool:
    """DEX_OWN_TESTS=off leaves them out, for a PC that has no time for it."""
    return os.environ.get("DEX_OWN_TESTS", "").lower() in ("off", "0", "no")

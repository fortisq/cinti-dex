"""Use the locally installed Claude Code CLI as a text model.

DEX starts the user's own, unmodified ``claude`` program, which is signed in
with the user's own Claude plan. DEX never reads, stores or forwards that
login. Usage counts against the plan's limits instead of being billed per token.

The CLI runs as a plain text model: no tools, no MCP servers, no hooks or
project settings, in an empty folder. It cannot read or change files; DEX
decides what to do with the text it returns.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from typing import Callable

SIGN_IN = "open a terminal on the DEX PC and run: claude auth login"
MIN_TIMEOUT = {"low": 180.0, "medium": 300.0, "high": 600.0,
               "xhigh": 900.0, "max": 1200.0}
STATUS_TTL_SECONDS = 60.0
UNSURE_SECONDS = 20.0  # for pages that look all the time; a real call always asks again
# A whole game is longer than what the CLI lets a model write in one go by itself.
MAX_OUTPUT_TOKENS = 128_000
# Two at a time: a plan has shared limits, and each run is its own process.
_SLOTS = threading.BoundedSemaphore(2)
_STATUS: dict[str, tuple[float, dict]] = {}
# Until when the plan is left alone, because going on would use the user's extra credits.
_REST: dict[str, float] = {}
REST_SECONDS = 5 * 3600  # when the program does not say how long: the shortest limit of a plan
_ties: list = []  # the job that takes the running programs along when DEX ends

# runner(command, stdin, timeout, env, cwd) -> (code, stdout, stderr)
Runner = Callable[[list[str], str, float, dict, str], tuple[int, str, str]]


class ClaudeCliError(RuntimeError):
    pass


def find() -> str | None:
    override = os.environ.get("DEX_CLAUDE_CLI")
    if override:
        return override if Path(override).is_file() else None
    found = shutil.which("claude")
    if found:
        return found
    local = Path.home() / ".local" / "bin" / ("claude.exe" if os.name == "nt" else "claude")
    return str(local) if local.is_file() else None


def clean_env() -> dict:
    """The environment without anything that would change who is billed.

    An inherited ANTHROPIC_API_KEY (or a cloud-provider switch) could make the
    CLI bill an API account instead of using the plan.
    """
    return {k: v for k, v in os.environ.items()
            if not k.upper().startswith(("ANTHROPIC_", "CLAUDE"))}


def _run(command: list[str], stdin: str, timeout: float, env: dict,
         cwd: str) -> tuple[int, str, str]:
    with subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                          stderr=subprocess.PIPE, text=True,
                          encoding="utf-8", errors="replace",
                          env=env, cwd=cwd,
                          creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)) as process:
        try:
            _tie(process)
            out, err = process.communicate(stdin, timeout=timeout)
        except BaseException as exc:  # the same as subprocess.run does
            process.kill()
            if isinstance(exc, subprocess.TimeoutExpired):
                exc.stdout, exc.stderr = process.communicate()
            raise
    return process.returncode, out or "", err or ""


def _tie(process: subprocess.Popen) -> None:
    """Killed or crashed, DEX takes this program along: nobody would read its answer, and
    it would go on using the plan. A build worker is a process of its own with its own ties."""
    import autobuild_worker

    if not _ties:
        _ties.append(autobuild_worker.Family(me=False))
    _ties[0].adopt(process)


def status(runner: Runner | None = None, *, refresh: bool = False) -> dict:
    """Installed and signed in? Account details are dropped on purpose."""
    path = find()
    if not path:
        return {"installed": False, "ready": False, "plan": None,
                "message": "Claude CLI is not installed on the DEX PC"}
    cached = _STATUS.get(path)
    if (runner is None and not refresh and cached
            and time.monotonic() - cached[0] < (
                UNSURE_SECONDS if cached[1].get("unsure") else STATUS_TTL_SECONDS)):
        return cached[1]
    unsure = "gave no clear answer"
    try:
        _code, out, _err = (runner or _run)(
            [path, "auth", "status"], "", 20.0, clean_env(), tempfile.gettempdir())
        info = json.loads(out)
    except subprocess.TimeoutExpired:
        info, unsure = None, "did not answer within 20 seconds"
    except (OSError, ValueError, subprocess.SubprocessError):
        info = None
    if not isinstance(info, dict) or "loggedIn" not in info:  # a slow PC, not a missing sign-in
        result = {"installed": True, "ready": False, "unsure": True, "plan": None,
                  "message": f"Claude CLI {unsure} when asked who is signed in; try again soon"}
        if runner is None:
            _STATUS[path] = (time.monotonic(), result)
        return result
    signed_in = bool(info.get("loggedIn"))
    on_plan = signed_in and info.get("authMethod") == "claude.ai"
    plan = str(info.get("subscriptionType") or "") if on_plan else ""
    if on_plan:
        message = f"signed in with a Claude {plan} plan".replace("  ", " ")
    elif signed_in:
        message = ("the CLI is signed in with an API account, which bills per token; "
                   f"to use your plan, {SIGN_IN}")
    else:
        message = f"not signed in; {SIGN_IN}"
    result = {"installed": True, "ready": on_plan, "plan": plan or None,
              "message": message}
    if runner is None:
        _STATUS[path] = (time.monotonic(), result)
    return result


def _split(messages: list[dict]) -> tuple[str, str]:
    system = "\n\n".join(str(m.get("content") or "") for m in messages
                         if m.get("role") == "system")
    chat = [m for m in messages if m.get("role") in ("user", "assistant")]
    if len(chat) == 1:
        return system, str(chat[0].get("content") or "")
    turns = [f"<{m['role']}>\n{m.get('content') or ''}\n</{m['role']}>" for m in chat]
    return system, ("The conversation so far is below. Write only the next assistant "
                    "reply, without tags.\n\n" + "\n\n".join(turns))


def _join(pieces: list[str]) -> str:
    """One text from an answer the CLI took in several pieces.

    A piece ends anywhere, and the model often begins the next one with the
    line it was in the middle of. That half line is dropped.
    """
    text = pieces[0]
    for piece in pieces[1:]:
        head, _, tail = text.rpartition("\n")
        if tail.strip() and piece.lstrip().startswith(tail.strip()):
            text = head
        text = text.rstrip("\n") + "\n" + piece.lstrip("\n")
    return text


def _read(out: str) -> dict:
    """The result object of a run, with the whole answer in it.

    When an answer is longer than the output limit, the CLI lets the model go
    on in a new message, and its result holds only the last one.
    """
    result, pieces = None, {}
    for line in out.splitlines():
        try:
            event = json.loads(line)
        except ValueError:
            continue
        if not isinstance(event, dict):
            continue
        if event.get("type") == "assistant":
            message = event.get("message") or {}
            text = "".join(str(block.get("text") or "") for block in message.get("content") or []
                           if isinstance(block, dict) and block.get("type") == "text")
            if text:
                key = message.get("id") or len(pieces)
                pieces[key] = pieces.get(key, "") + text
        elif "result" in event or event.get("type") == "result":
            result = event
    if result is None:
        raise ValueError("no result")
    if len(pieces) > 1 and not result.get("is_error"):
        result = {**result, "result": _join(list(pieces.values()))}
    return result


def _limits(out: str) -> dict:
    """What a run says about the plan: ``refused``, or paid with the user's ``extra`` credits,
    which is real money, and when the plan itself ``ends`` its break (0: not said)."""
    found = {"refused": False, "extra": False, "ends": 0}
    for line in out.splitlines():
        if "rate_limit_info" not in line:
            continue
        try:
            info = json.loads(line)["rate_limit_info"]
            extra = bool(info.get("isUsingOverage") or info.get("overageInUse"))
            if extra or info.get("status") == "rejected":
                found = {"refused": not extra, "extra": extra or found["extra"],
                         "ends": _moment(info.get("resetsAt"))}
        except (ValueError, KeyError, TypeError, AttributeError):
            continue
    return found


def _moment(value: object) -> int:
    """A time to come, in seconds. 0 when it is none, so that an odd time never hides the rest."""
    try:
        when = float(value)  # type: ignore[arg-type]
    except (TypeError, ValueError):
        return 0
    when = when / 1000 if when > 1e11 else when
    return int(when) if time.time() < when < time.time() + 40 * 86400 else 0


def _rest(path: str, limits: dict) -> None:
    """No further run before the plan is back: each would cost the user real money."""
    if limits["extra"]:
        now = time.time()
        _REST[path] = limits["ends"] if limits["ends"] > now else now + REST_SECONDS


def resting() -> str:
    """Why the plan must not be used now, "" when it may."""
    until = _REST.get(find() or "", 0)
    return ("your Claude plan's usage limit was reached, and going on would use your extra credits, "
            f"which cost real money|{int(until)}") if time.time() < until else ""


def _explain(text: str, limits: dict | None = None) -> str:
    lower = text.lower()
    # The limit comes first: its message may also mention /login, to switch accounts.
    if (limits or {}).get("refused") or (
            "limit" in lower and re.search(r"\b(reached|hit|resets?)\b", lower)):
        ends = (limits or {}).get("ends")
        return f"your Claude plan's usage limit was reached: {text[:200]}" + (f"|{ends}" if ends else "")
    if re.search(r"\b401\b|expired|authenticate|/login", lower):
        return f"the Claude CLI sign-in has expired; {SIGN_IN}"
    return f"Claude CLI: {text[:400]}"


def complete(messages: list[dict], *, model: str, effort: str | None = None,
             timeout: float = 90.0, runner: Runner | None = None) -> dict:
    path = find()
    if not path:
        raise ClaudeCliError("Claude CLI is not installed on the DEX PC")
    state = status(runner, refresh=bool(_STATUS.get(path, (0, {}))[1].get("unsure")))
    if not state["ready"]:
        # Never fall through to an API account: the user chose the plan.
        raise ClaudeCliError(state["message"])
    system, prompt = _split(messages)
    timeout = max(float(timeout), MIN_TIMEOUT[effort or "medium"])
    command = [path, "-p", "--output-format", "stream-json", "--verbose", "--model", model,
               "--tools", "", "--safe-mode", "--strict-mcp-config",
               "--permission-mode", "dontAsk", "--no-session-persistence"]
    if effort:
        command += ["--effort", effort]
    if len(system) < 6000:
        command += ["--system-prompt", system or "You are a helpful assistant."]
    else:  # Windows limits the length of a command line
        command += ["--system-prompt", "Follow the <instructions> in the message."]
        prompt = f"<instructions>\n{system}\n</instructions>\n\n{prompt}"
    with tempfile.TemporaryDirectory(prefix="dex-claude-") as folder, _SLOTS:
        if resting():  # asked here, because the run before this one may have found out
            raise ClaudeCliError(resting())
        try:
            code, out, err = (runner or _run)(
                command, prompt, timeout,
                {**clean_env(), "CLAUDE_CODE_MAX_OUTPUT_TOKENS": str(MAX_OUTPUT_TOKENS)}, folder)
        except subprocess.TimeoutExpired as exc:
            _rest(path, _limits(str(exc.stdout or "")))
            raise ClaudeCliError(
                f"Claude CLI did not answer within {int(timeout)} seconds") from None
        except OSError as exc:
            raise ClaudeCliError(f"Claude CLI could not start: {exc}") from None
        limits = _limits(out)
        _rest(path, limits)
    try:
        data = _read(out)
    except ValueError:
        raise ClaudeCliError(_explain((err or out[-400:] or f"exit code {code}").strip(), limits)) from None
    text = str(data.get("result") or "")
    if data.get("is_error") or code != 0:
        message = _explain(text or err or f"exit code {code}", limits)
        if runner is None and "sign-in has expired" in message:
            # "auth status" still says signed in, so remember what really happened.
            _STATUS[path] = (time.monotonic(), {**state, "ready": False, "message": message})
        raise ClaudeCliError(message)
    usage = data.get("usage") or {}
    cached = (int(usage.get("cache_read_input_tokens") or 0)
              + int(usage.get("cache_creation_input_tokens") or 0))
    return {
        "text": text,
        "usage": {"input_tokens": int(usage.get("input_tokens") or 0) + cached,
                  "output_tokens": int(usage.get("output_tokens") or 0)},
        "models": sorted(data.get("modelUsage") or {}),
        # What the same call would cost on the API. Informational only.
        "api_equivalent_usd": data.get("total_cost_usd"),
        # The same amount when the user's extra credits paid for it: that is real money.
        "extra_usd": float(data.get("total_cost_usd") or 0) if limits["extra"] else 0.0,
        "stop_reason": data.get("stop_reason"),
    }

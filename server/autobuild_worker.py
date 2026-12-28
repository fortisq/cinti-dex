"""A build runs in a process of its own, so nothing that happens to DEX can end it.

The server may be restarted while a game is being built: by its watchdog, just
because the build keeps the PC busy, or by the user. So the server only gives
the order; this program does the work and goes on when the server is gone.

What both sides know about a build lies in ``<chat folder>/autobuild``:

    run.json     who works on it (process, its start time, last sign of life),
                 which data it belongs to, the summary the page shows, and the
                 order until the process has really begun with it
    stop         a flag file: please stop
    next.json    the next order, when it came before this one had ended
    worker.log   whatever the process printed

A process counts as alive only when its start time fits as well, because
Windows gives the number of a dead process to a new one. Everything the build
starts (compiler, game, video tool, the Claude program) belongs to one Windows
job and ends together with this process, however that ends.

    python autobuild_worker.py <chat id> [--cap 10] [--change-file wish.txt]
"""

from __future__ import annotations

import argparse
import contextlib
import ctypes
import json
import os
import subprocess
import sys
import threading
import time
import uuid
from pathlib import Path
from typing import Any, Iterator

import config
from dex_util import utcnow

SCHEMA = "cinti-dex.autobuild-worker/1"
SCRIPT = Path(__file__).resolve()    # what is started; tests put their own in place
BEAT_SECONDS = 5.0
LOST_SECONDS = 180.0      # a dead build without a new process after this long is shown as stopped
UNWIND_SECONDS = 60.0     # a stop that takes longer than this is finished the hard way
PICK_UPS = 3              # tries at the same place before the user is asked
CHAT_SECONDS = 20.0       # how long a new process waits for its chat file
LOG_BYTES = 1_000_000
GOING = ("running", "waiting")
ENVIRONMENT = {"DEX_USB_ROOT": "USB_ROOT", "DEX_DB_PATH": "DB_PATH",
               "DEX_PROJECTS_ROOT": "PROJECTS_ROOT", "DEX_TEMPLATES_ROOT": "TEMPLATES_ROOT",
               "DEX_GENERATED_ROOT": "GENERATED_ROOT", "DEX_KITS_ROOT": "KITS_REGISTRY_ROOT",
               "DEX_KITS_MANIFEST_ROOT": "KITS_MANIFEST_ROOT",
               "DEX_OPENSOURCE_ROOT": "OPENSOURCE_ROOT"}
WINDOWS = os.name == "nt"


# ---------------------------------------------------------------------------
# Windows: processes, the job, locks
# ---------------------------------------------------------------------------

if WINDOWS:
    import msvcrt
    from ctypes import wintypes

    _kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    for _name, _result, *_arguments in (
            ("OpenProcess", wintypes.HANDLE, wintypes.DWORD, wintypes.BOOL, wintypes.DWORD),
            ("CloseHandle", wintypes.BOOL, wintypes.HANDLE),
            ("GetCurrentProcess", wintypes.HANDLE),
            ("WaitForSingleObject", wintypes.DWORD, wintypes.HANDLE, wintypes.DWORD),
            ("TerminateProcess", wintypes.BOOL, wintypes.HANDLE, wintypes.UINT),
            ("GetProcessTimes", wintypes.BOOL, wintypes.HANDLE,
             *[ctypes.POINTER(ctypes.c_uint64)] * 4),
            ("CreateJobObjectW", wintypes.HANDLE, ctypes.c_void_p, wintypes.LPCWSTR),
            ("SetInformationJobObject", wintypes.BOOL, wintypes.HANDLE, ctypes.c_int,
             ctypes.c_void_p, wintypes.DWORD),
            ("QueryInformationJobObject", wintypes.BOOL, wintypes.HANDLE, ctypes.c_int,
             ctypes.c_void_p, wintypes.DWORD, ctypes.c_void_p),
            ("GetPriorityClass", wintypes.DWORD, wintypes.HANDLE),
            ("AssignProcessToJobObject", wintypes.BOOL, wintypes.HANDLE, wintypes.HANDLE),
            ("IsProcessInJob", wintypes.BOOL, wintypes.HANDLE, wintypes.HANDLE,
             ctypes.POINTER(wintypes.BOOL))):
        _function = getattr(_kernel, _name)
        _function.restype, _function.argtypes = _result, _arguments

    class _JobLimits(ctypes.Structure):
        """JOBOBJECT_EXTENDED_LIMIT_INFORMATION; only the flags are used."""
        _fields_ = [("times", ctypes.c_int64 * 2), ("flags", wintypes.DWORD),
                    ("sizes", ctypes.c_size_t * 2), ("processes", wintypes.DWORD),
                    ("affinity", ctypes.c_size_t), ("classes", wintypes.DWORD * 2),
                    ("io", ctypes.c_uint64 * 6), ("memory", ctypes.c_size_t * 4)]

    class _JobMembers(ctypes.Structure):
        _fields_ = [("assigned", wintypes.DWORD), ("count", wintypes.DWORD),
                    ("ids", ctypes.c_size_t * 2048)]


def process_started(pid: int) -> int | None:
    """When this process began, as a number to compare; None when it is not running."""
    if not pid:
        return None
    if not WINDOWS:
        try:
            return int(Path(f"/proc/{int(pid)}/stat").read_text().rsplit(")", 1)[1].split()[19])
        except (OSError, ValueError, IndexError):
            return None
    handle = _kernel.OpenProcess(0x1000 | 0x100000, False, int(pid))  # limited query, wait
    if not handle:
        return None
    try:
        if _kernel.WaitForSingleObject(handle, 0) != 0x102:  # ended, somebody still holds it
            return None
        times = [ctypes.c_uint64() for _ in range(4)]
        ok = _kernel.GetProcessTimes(handle, *[ctypes.byref(item) for item in times])
        return int(times[0].value) if ok else None
    finally:
        _kernel.CloseHandle(handle)


def alive(worker: dict | None) -> bool:
    if not isinstance(worker, dict) or not worker.get("started"):
        return False
    return process_started(int(worker.get("pid") or 0)) == worker["started"]


class Family:
    """This process and everything it starts, however deep. Nobody survives it.

    Without ``me`` it holds only what it adopts, and that ends together with this process.
    """

    def __init__(self, me: bool = True) -> None:
        self.job = None
        if not WINDOWS:
            return
        job = _kernel.CreateJobObjectW(None, None)
        limits = _JobLimits(flags=0x2000)  # the last handle closes: everybody goes
        if job and _kernel.SetInformationJobObject(
                job, 9, ctypes.byref(limits), ctypes.sizeof(limits)) \
                and (not me or _kernel.AssignProcessToJobObject(job, _kernel.GetCurrentProcess())):
            self.job = job

    def adopt(self, process: subprocess.Popen) -> bool:
        return bool(self.job and _kernel.AssignProcessToJobObject(self.job, int(process._handle)))

    def children(self) -> list[int]:
        if not self.job:
            return []
        members = _JobMembers()
        if not _kernel.QueryInformationJobObject(
                self.job, 3, ctypes.byref(members), ctypes.sizeof(members), None):
            return []
        return [int(pid) for pid in members.ids[:members.count] if int(pid) != os.getpid()]

    def end_children(self) -> int:
        """End all of them, and only them; returns how many there were."""
        ended = 0
        for pid in self.children():
            handle = _kernel.OpenProcess(0x1 | 0x1000, False, pid)  # terminate, limited query
            if not handle:
                continue
            try:
                ours = wintypes.BOOL()  # the number may belong to a stranger by now
                if _kernel.IsProcessInJob(handle, self.job, ctypes.byref(ours)) and ours.value:
                    ended += bool(_kernel.TerminateProcess(handle, 1))
            finally:
                _kernel.CloseHandle(handle)
        return ended


class FileLock:
    """One owner on this PC. The system frees it when the owner dies.

    Used like a threading.Lock: ``acquire(timeout=...)`` and ``release()``.
    """

    def __init__(self, path: str | Path):
        self.path = Path(path)
        self._file: Any = None

    def _try(self) -> bool:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        try:
            handle = self.path.open("a+b")
        except PermissionError:  # somebody is just making it
            return False
        try:
            handle.seek(0)
            if WINDOWS:
                msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
            else:
                import fcntl

                fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            handle.close()
            return False
        self._file = handle
        return True

    def acquire(self, timeout: float = 0.0) -> bool:
        until = time.monotonic() + timeout
        while not self._try():
            if time.monotonic() >= until:
                return False
            time.sleep(0.1)
        return True

    def release(self) -> None:
        handle, self._file = self._file, None
        if handle:
            if WINDOWS:
                handle.seek(0)
                with contextlib.suppress(OSError):
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            handle.close()


# ---------------------------------------------------------------------------
# The folder both sides look at
# ---------------------------------------------------------------------------

def home(session_id: str) -> Path:
    import studio_chat

    return studio_chat.folder(session_id) / "autobuild"


def place() -> dict:
    """Which DEX this build belongs to; another one must keep its hands off."""
    return {"db": str(Path(config.DB_PATH).resolve()),
            "projects": str(Path(config.PROJECTS_ROOT).resolve())}


def turn() -> FileLock:
    """One build at a time on this PC, for everybody who uses the same data."""
    return FileLock(Path(config.DB_PATH).parent / "autobuild.lock")


@contextlib.contextmanager
def door(folder: Path, wait: float = 30.0) -> Iterator[None]:
    """Held for a moment by whoever decides about a build: order, end, pick up."""
    lock = FileLock(folder / "door.lock")
    if not lock.acquire(timeout=wait):
        raise TimeoutError(f"{lock.path} is in use")
    try:
        yield
    finally:
        lock.release()


class Held(OSError):
    """The file is there, but another program (a virus scanner, say) will not let go of it."""


def read(path: Path, *, sure: bool = False) -> dict | None:
    """A JSON file somebody else may be replacing right now. With ``sure`` a file that is there
    and cannot be opened raises Held, so that nobody takes it for a missing one."""
    for attempt in range(8):
        try:
            value = json.loads(path.read_text(encoding="utf-8"))
            return value if isinstance(value, dict) else None
        except PermissionError:
            time.sleep(0.02 * (attempt + 1))
        except (OSError, ValueError):
            return None
    if sure:
        raise Held(f"{path} is held by another program")
    return None


def write(path: Path, value: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temp = path.with_name(f"{path.name}.{uuid.uuid4().hex[:6]}.tmp")
    temp.write_text(json.dumps(value, ensure_ascii=False, default=str) + "\n", encoding="utf-8")
    for attempt in range(20):
        try:
            os.replace(temp, path)
            return
        except PermissionError:  # it is being read
            time.sleep(0.01 * (attempt + 1))
    temp.unlink(missing_ok=True)
    raise OSError(f"could not replace {path}")


# ---------------------------------------------------------------------------
# The server's side
# ---------------------------------------------------------------------------

def order(session_id: str, *, cap_usd: float | None, change: str | None, shown: dict) -> None:
    """Have it built and return at once. ``shown`` is what the page says until it begins."""
    import studio_chat

    folder = home(session_id)
    with door(folder):
        record = read(folder / "run.json") or {}
        if alive(record.get("worker")):
            if (record.get("run") or {}).get("status") in GOING and not (folder / "stop").exists():
                return  # a second click
            write(folder / "next.json", {"cap_usd": cap_usd, "change": change})
            return
        if cap_usd is None:  # go on: with what was asked for last, if nobody ever began with it
            last = _untaken(studio_chat.get(session_id), folder) or record.get("order") or {}
            cap_usd, change = last.get("cap_usd"), last.get("change")
        _start(session_id, folder, record, cap_usd=cap_usd, change=change, shown=shown)


def _untaken(session: dict, folder: Path) -> dict | None:
    """An order that no process has got yet, because DEX or the build before it ended too soon.

    It lies in the chat until the process is started, or in next.json until the
    process that is just ending reads it.
    """
    return session.get("order") or read(folder / "next.json")


def _start(session_id: str, folder: Path, record: dict, *, cap_usd: float | None,
           change: str | None, shown: dict, tries: dict | None = None) -> None:
    """Start the process. The door is held, so nobody else can do the same."""
    import studio_chat

    command = [sys.executable, str(SCRIPT), session_id,
               "--chats", str(Path(studio_chat.get_store().root).resolve())]
    if cap_usd is not None:
        command += ["--cap", repr(float(cap_usd))]
    if change:
        wish = folder / "change.txt"
        wish.write_text(change, encoding="utf-8")
        command += ["--change-file", str(wish)]
    log = folder / "worker.log"
    with log.open("ab" if log.exists() and log.stat().st_size < LOG_BYTES else "wb") as output:
        output.write(f"-- {utcnow()} {' '.join(command[2:])}\n".encode())
        output.flush()
        process = _spawn(command, output)
    try:
        write(folder / "run.json", {
            "schema": SCHEMA, "session_id": session_id, "place": place(), "run": shown,
            "order": {"cap_usd": cap_usd, "change": change} if cap_usd is not None else None,
            "mark": record.get("mark"), "tries": tries, "worker": {
                "pid": process.pid, "started": process_started(process.pid), "beat": utcnow()}})
    except OSError:
        process.kill()  # nobody would know about it
        raise
    # The new process does not get past the door before this is done.
    for name in ("stop", "next.json"):
        (folder / name).unlink(missing_ok=True)


def _spawn(command: list[str], output: Any) -> subprocess.Popen:
    environment = {**os.environ, "PYTHONUNBUFFERED": "1", "PYTHONIOENCODING": "utf-8",
                   **{name: str(getattr(config, value)) for name, value in ENVIRONMENT.items()}}
    if not WINDOWS:
        return subprocess.Popen(command, cwd=str(config.SERVER_DIR), env=environment,
                                stdin=subprocess.DEVNULL, stdout=output, stderr=output,
                                start_new_session=True)
    # No window of its own, and none for the tools it starts. Its children inherit the
    # low priority, so DEX keeps answering while the compiler uses the whole PC.
    flags = (subprocess.CREATE_NO_WINDOW | subprocess.BELOW_NORMAL_PRIORITY_CLASS
             | subprocess.CREATE_NEW_PROCESS_GROUP)
    # A scheduled task or a terminal may end everything it started; step out if allowed.
    for flag in (flags | subprocess.CREATE_BREAKAWAY_FROM_JOB, flags):
        try:
            return subprocess.Popen(command, cwd=str(config.SERVER_DIR), env=environment,
                                    stdin=subprocess.DEVNULL, stdout=output, stderr=output,
                                    creationflags=flag)
        except PermissionError:
            if flag == flags:
                raise
    raise AssertionError("unreachable")


_seen: dict[str, dict] = {}  # what look() read last, for each chat


def look(session: dict) -> dict | None:
    """The build as the page shows it, straight from the process that does it."""
    session_id = str(session.get("id") or "")
    try:
        folder = home(session_id)
    except KeyError:
        return None
    try:
        record = read(folder / "run.json", sure=True) or {}
        _seen[session_id] = record
    except Held:  # what was read last is closer to the truth than "DEX was restarted"
        record = _seen.get(session_id) or {}
    here, waits = alive(record.get("worker")), _untaken(session, folder)
    if waits and not here:
        shown = _shown_for(session_id, record, waits)
        if _seconds_since(waits.get("at") or (record.get("worker") or {}).get("beat")) < LOST_SECONDS:
            return {**shown, "status": "running", "now": "Getting ready"}
        return paused(shown, "The build could not begin. Nothing is lost.")
    if not isinstance(record.get("run"), dict):
        return None
    shown = record["run"]
    if here and (folder / "next.json").exists():
        return {**shown, "status": "running", "now": "Getting ready"}
    if shown.get("status") not in GOING:
        return shown
    if here:
        if (folder / "stop").exists():
            return {**shown, "status": "running", "now": "Stopping. This takes a moment"}
        return shown
    if _seconds_since((record.get("worker") or {}).get("beat")) < LOST_SECONDS:
        return {**shown, "status": "running", "now": "Picking up where it stopped"}
    return paused(shown, "The build broke off. Everything that was finished is safe.")


def _shown_for(session_id: str, record: dict, wanted: dict) -> dict:
    """What the page shows for an order nobody has begun with."""
    import autobuild

    return record.get("run") or autobuild._public(autobuild._new_doc(
        session_id, wanted.get("cap_usd"), wanted.get("change")))


def paused(shown: dict, now: str) -> dict:
    """The same summary, not working any more."""
    return {**shown, "status": "stopped", "now": now, "steps": [
        {**step, "state": "later" if step.get("state") == "now" else step.get("state")}
        for step in shown.get("steps") or []]}


def _seconds_since(stamp: str | None) -> float:
    from datetime import datetime, timezone

    try:
        then = datetime.fromisoformat(str(stamp).replace("Z", "+00:00"))
    except ValueError:
        return float("inf")
    return (datetime.now(timezone.utc) - then).total_seconds()


def working(session_id: str) -> bool:
    return alive((read(home(session_id) / "run.json") or {}).get("worker"))


def ask_to_stop(session_id: str) -> None:
    import studio_chat

    folder = home(session_id)
    with door(folder):
        record = read(folder / "run.json") or {}
        if alive(record.get("worker")):
            (folder / "stop").touch()
            (folder / "next.json").unlink(missing_ok=True)
        elif (record.get("run") or {}).get("status") in GOING \
                or _untaken(studio_chat.get(session_id), folder):
            # It broke off before; without this it would be picked up again by itself.
            _close(session_id, folder, record, "Paused. Everything that was finished is safe.",
                   "I've paused the build. Everything that was finished is safe. Press Keep "
                   "building and I'll go on from here.", kind="progress")


def _close(session_id: str, folder: Path, record: dict, now: str, text: str, *,
           kind: str) -> None:
    """End a build whose process is gone, in the record and in the chat.

    An order it had not begun with stays in the record, for Keep building.
    """
    import studio_chat

    wanted = _untaken(studio_chat.get(session_id), folder) or record.get("order")
    shown = paused(_shown_for(session_id, record, wanted or {}), now)
    write(folder / "run.json", {"schema": SCHEMA, "session_id": session_id, "place": place(), **record,
                                "run": shown, "worker": None, "tries": None, "order": wanted})
    for name in ("stop", "next.json"):
        (folder / name).unlink(missing_ok=True)

    def tell(session: dict) -> None:
        session["run"] = shown
        session.pop("order", None)
        session.setdefault("messages", []).append(
            {"id": "m-" + uuid.uuid4().hex[:8], "role": "assistant", "kind": kind, "text": text,
             "at": utcnow(), **({"status": "done"} if kind == "progress" else {})})
    studio_chat.update(session_id, tell)


def pick_up(session_id: str) -> str | None:
    """Go on with a build whose process died. Returns what was done, for the log."""
    import studio_chat

    folder = home(session_id)
    with door(folder, wait=5.0):
        try:
            record = read(folder / "run.json", sure=True) or {}
        except Held:  # it may well be going on: the next look will tell
            return None
        if alive(record.get("worker")) or record.get("place") not in (None, place()):
            return None
        session = studio_chat.get(session_id)
        shown = record.get("run") or session.get("run") or {}
        waits = _untaken(session, folder)
        if session.get("stage") != "building" or not waits and shown.get("status") not in GOING:
            return None
        if not record and not _knows_project(session):
            return None
        wanted = waits or record.get("order") or {}
        shown = shown or _shown_for(session_id, record, wanted)
        record = {**record, "run": shown}
        if (folder / "stop").exists() and not (folder / "next.json").exists():
            _close(session_id, folder, record, "Paused. Everything that was finished is safe.",
                   "I've paused the build. Everything that was finished is safe. Press Keep "
                   "building and I'll go on from here.", kind="progress")
            return "it was being stopped"
        before = record.get("tries") or {}
        count = int(before.get("count") or 0) + 1 if before.get("mark") == record.get("mark") else 1
        if count > PICK_UPS:
            _close(session_id, folder, record, "The build keeps breaking off",
                   f"The build broke off {count} times at the same place, so I've stopped trying by "
                   "myself. Everything that was finished is safe. Press Keep building and I'll try "
                   "it once more from there.", kind="problem")
            return "given up"
        _start(session_id, folder, record, cap_usd=wanted.get("cap_usd"), change=wanted.get("change"),
               shown={**shown, "status": "running",
                      "now": "Getting ready" if waits else "Picking up where it stopped"},
               tries={"mark": record.get("mark"), "count": count})
        return f"picked up, try {count}"


def _knows_project(session: dict) -> bool:
    """An older chat does not say which DEX built it, but its project does."""
    import autobuild

    if not session.get("project_id"):
        return True
    try:
        autobuild.Deps().store().get_project(str(session["project_id"]))
        return True
    except KeyError:
        return False


def broken_off(everything: bool) -> list[str]:
    """Chats whose build may have lost its process."""
    import studio_chat

    root = Path(studio_chat.get_store().root)
    found = [path.parent.parent.name for path in root.glob("GDL-*/autobuild/run.json")
             if (path.parent / "next.json").exists()
             or ((read(path) or {}).get("run") or {}).get("status") in GOING]
    if everything:  # a build from before it had a process of its own
        found += [str(item.get("id")) for item in studio_chat.get_store().list(limit=500)
                  if item.get("stage") == "building"]
    return list(dict.fromkeys(found))


# ---------------------------------------------------------------------------
# The process itself
# ---------------------------------------------------------------------------

def _claim(folder: Path) -> dict | None:
    """Sign the record as the one who builds. None when somebody else does."""
    me = {"pid": os.getpid(), "started": process_started(os.getpid()), "beat": utcnow()}
    with door(folder):
        record = read(folder / "run.json") or {}
        other = record.get("worker") or {}
        # A Python from a virtual environment is started through a second process.
        if other.get("pid") not in (os.getpid(), os.getppid()) and alive(other):
            return None
        record.update(schema=SCHEMA, session_id=folder.parent.name, place=place(), worker=me)
        write(folder / "run.json", record)
        return record


def _wait_for_chat(session_id: str) -> None:
    """The server may still be writing the file this process was started for."""
    import studio_chat

    until = time.monotonic() + CHAT_SECONDS
    while True:
        try:
            studio_chat.get(session_id)
            return
        except (KeyError, ValueError, OSError):
            if time.monotonic() > until:
                raise
            time.sleep(0.25)


def main(argv: list[str], deps: Any = None) -> int:
    parser = argparse.ArgumentParser(description="Build the game of one Studio chat.")
    parser.add_argument("session_id")
    parser.add_argument("--cap", type=float, help="spending limit; without it an earlier build goes on")
    parser.add_argument("--change-file", type=Path, help="text file with the change that is wanted")
    parser.add_argument("--chats", type=Path, help="folder with the chat files")
    options = parser.parse_args(argv)

    import autobuild
    import guided_create
    import studio_chat

    if options.chats:
        studio_chat.configure(store=guided_create.GuidedStore(options.chats))

    family = Family()
    if WINDOWS and not family.job:
        print("no job for the programs this build starts, so a stop cannot end them")
    folder = home(options.session_id)
    record = _claim(folder)
    if record is None:
        print("another process is building this one already")
        return 3
    _wait_for_chat(options.session_id)
    change = options.change_file.read_text(encoding="utf-8").strip() if options.change_file else None
    run = _worker_run(autobuild)(options.session_id, deps or autobuild.Deps(), cap_usd=options.cap,
                                 change=change, folder=folder, record=record, family=family)
    threading.Thread(target=run.watch, name="autobuild-watch", daemon=True).start()
    run.main()
    return 0


def _worker_run(autobuild: Any) -> type:
    """autobuild's run, living in a process instead of a thread."""

    class WorkerRun(autobuild._Run):
        def __init__(self, session_id: str, deps: Any, *, cap_usd: float | None,
                     change: str | None, folder: Path, record: dict, family: Family):
            super().__init__(session_id, deps, cap_usd=cap_usd, change=change)
            self.desk, self.record, self.family = folder, record, family
            self.turn = turn()
            self._stopping_since: float | None = None

        def _open(self) -> None:
            super()._open()
            with self._lock:  # from here on the build itself knows its limit and the change
                self.record["order"] = None
                self._shown(self.record["run"])

        def _shown(self, shown: dict) -> None:
            with self._lock:
                self.record.update(run=shown, mark=self._mark())
                self.record["worker"]["beat"] = utcnow()
                try:
                    write(self.desk / "run.json", self.record)
                except OSError as exc:
                    self.log(f"the record could not be written: {exc}")

        def watch(self) -> None:
            """Look for the stop flag, end what runs then, and show signs of life."""
            beat = time.monotonic()
            while True:
                time.sleep(0.4)
                try:
                    if (self.desk / "stop").exists():
                        self.ask_to_stop()
                    self._end_what_runs()
                    if time.monotonic() - beat >= BEAT_SECONDS:
                        beat = time.monotonic()
                        if self.record.get("run"):
                            self._shown(self.record["run"])
                except Exception as exc:  # noqa: BLE001 - this thread must outlive everything
                    self.log(f"watch: {type(exc).__name__}: {exc}")

        def _end_what_runs(self) -> None:
            with self._lock:  # going on again clears the stop under the same lock
                if not self._stop.is_set():
                    self._stopping_since = None
                    return
                self._stopping_since = self._stopping_since or time.monotonic()
                ended = self.family.end_children()
            if ended:
                self.log(f"stopping: ended {ended} running programs")
            if time.monotonic() - self._stopping_since < UNWIND_SECONDS:
                return
            self.log("the build does not let go, so this process ends now")
            self._end_stopped()
            with door(self.desk):
                self._sign_off()
            os._exit(0)

        def _called_back(self) -> bool:
            return (self.desk / "next.json").exists()

        def _goes_again(self) -> bool:
            """The last word: another order came in meanwhile, or this process is done."""
            with door(self.desk), self._lock:
                order = read(self.desk / "next.json")
                if order is None:
                    (self.desk / "next.json").unlink(missing_ok=True)
                    self._over = True
                    self._sign_off()
                    return False
                (self.desk / "stop").unlink(missing_ok=True)
                self._stop.clear()
                self.cap_usd, self.change = order.get("cap_usd"), order.get("change") or None
                if self.cap_usd is not None:
                    self.record["order"] = order  # should this process end before it has begun
                if self.record.get("run"):
                    self._shown({**self.record["run"], "status": "running", "now": "Getting ready"})
                (self.desk / "next.json").unlink(missing_ok=True)
                return True

        def _sign_off(self) -> None:
            self.record["worker"] = None
            (self.desk / "stop").unlink(missing_ok=True)
            write(self.desk / "run.json", self.record)

    return WorkerRun


if __name__ == "__main__":
    import autobuild_worker  # the module everybody else sees, not a second copy of it

    sys.exit(autobuild_worker.main(sys.argv[1:]))

"""HTTP for removing games and chats: ``/api/studio-remove``.

GET says what would go, with ``confirm``, which stands for exactly that answer. POST takes it back and removes in a thread,
because a large game on a slow disk needs minutes; the page asks for the job until it is ``done``. When something in it
has changed since the question, nothing is removed and the job holds the new answer (``changed``), so that the page asks again.
"""

from __future__ import annotations

import logging
import threading
import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel

import studio_remove
from studio_chat_api import _own_page

router = APIRouter(prefix="/api/studio-remove", tags=["studio-remove"], dependencies=[Depends(_own_page)])
_log = logging.getLogger("dex.studio_remove")
_jobs: dict[str, dict] = {}

TROUBLE = "Something went wrong inside DEX. Open the list again to see what is still there."
NO_JOB = "DEX was started again in the meantime. Open the list again to see what is still there."
QUICK_SECONDS = 1.0     # most are done by then, and the page needs to ask only once


class Remove(BaseModel):
    games: list[str] = []
    chats: list[str] = []
    confirm: str


@router.get("")
def look(game: list[str] = Query([]), chat: list[str] = Query([])) -> dict:
    """What would go with these games and chats; without any, only what an earlier removal left behind."""
    try:
        return {**studio_remove.look(game, chat), "unfinished": studio_remove.unfinished()}
    except studio_remove.Trouble as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - details belong in the server log, not on the page
        _log.exception("could not look at what would be removed")
        raise HTTPException(status_code=500, detail=TROUBLE) from exc


@router.post("", status_code=202)
def remove(request: Remove) -> dict:
    """Remove what was shown, and finish what an earlier removal left behind."""
    job = {"id": uuid.uuid4().hex, "done": False, "items": [], "changed": None, "problem": ""}
    for old in [name for name, item in list(_jobs.items()) if item["done"]][:-20]:
        _jobs.pop(old, None)
    _jobs[job["id"]] = job
    thread = threading.Thread(target=_work, args=(job, request), name="studio-remove", daemon=True)
    thread.start()
    thread.join(QUICK_SECONDS)
    return job


@router.get("/jobs/{job_id}")
def job(job_id: str) -> dict:
    if job_id not in _jobs:
        raise HTTPException(status_code=404, detail=NO_JOB)
    return _jobs[job_id]


def _work(job: dict, request: Remove) -> None:
    try:
        studio_remove.remove(request.games, request.chats, confirm=request.confirm, report=job["items"])
    except studio_remove.Changed as exc:
        job.update(changed=exc.plan, problem=str(exc))
    except studio_remove.Trouble as exc:
        job["problem"] = str(exc)
    except Exception:  # noqa: BLE001 - details belong in the server log, not on the page
        _log.exception("removing failed")
        job["problem"] = TROUBLE
    finally:
        job["done"] = True

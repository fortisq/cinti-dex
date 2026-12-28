"""HTTP for the archive: ``/api/studio-archive``.

Packing, checking and bringing back take minutes, so they are jobs: the answer comes at once, and the page asks for the job
until its ``state`` is no longer "waiting" or "working". A job goes on when the page is closed. Every text is for the person.
"""

from __future__ import annotations

import logging
from typing import Any, Callable, Optional

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import Response
from pydantic import BaseModel

import studio_archive
from studio_chat_api import _own_page

router = APIRouter(prefix=studio_archive.API, tags=["studio-archive"], dependencies=[Depends(_own_page)])
_log = logging.getLogger("dex.studio_archive")

TROUBLE = "Something went wrong inside DEX. Open the list again to see how things are."
ONE = "Say which game or which chat, one at a time."


class Archive(BaseModel):
    game: Optional[str] = None
    chat: Optional[str] = None


class BringBack(BaseModel):
    name: Optional[str] = None      # a new name, when its own is taken
    then_delete: bool = False       # the archive file goes when the game is back


class Delete(BaseModel):
    confirm: str


def _answer(work: Callable[[], Any]) -> Any:
    try:
        return work()
    except studio_archive.Missing as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except studio_archive.Trouble as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except Exception as exc:  # noqa: BLE001 - details belong in the server log, not on the page
        _log.exception("an archive request failed")
        raise HTTPException(status_code=500, detail=TROUBLE) from exc


def _one(game: str | None, chat: str | None) -> tuple[str, str]:
    if bool(game) == bool(chat):
        raise HTTPException(status_code=400, detail=ONE)
    return ("game", game) if game else ("chat", chat)


@router.get("")
def everything() -> dict:
    """The files in the archive and the jobs."""
    return _answer(lambda: {**studio_archive.listing(), "jobs": studio_archive.jobs()})


@router.get("/look")
def look(game: Optional[str] = Query(None), chat: Optional[str] = Query(None)) -> dict:
    """What archiving would do with it, for the question before. Measuring a large game takes some seconds."""
    kind, key = _one(game, chat)
    return _answer(lambda: studio_archive.look(kind, key))


@router.post("", status_code=202)
def archive(request: Archive) -> dict:
    kind, key = _one(request.game, request.chat)
    return _answer(lambda: studio_archive.archive(kind, key))


@router.get("/jobs")
def jobs() -> dict:
    return {"jobs": studio_archive.jobs()}


@router.get("/jobs/{job_id}")
def job(job_id: str) -> dict:
    return _answer(lambda: studio_archive.job(job_id))


@router.post("/jobs/{job_id}/stop")
def stop(job_id: str) -> dict:
    return _answer(lambda: studio_archive.stop(job_id))


@router.get("/files/{file}")
def details(file: str) -> dict:
    return _answer(lambda: studio_archive.details(file))


@router.get("/files/{file}/cover")
def cover(file: str) -> Response:
    return Response(_answer(lambda: studio_archive.cover(file)), media_type="image/jpeg",
                    headers={"Cache-Control": "private, max-age=3600", "X-Content-Type-Options": "nosniff"})


@router.post("/files/{file}/check", status_code=202)
def check(file: str) -> dict:
    return _answer(lambda: studio_archive.check(file))


@router.post("/files/{file}/bring-back", status_code=202)
def bring_back(file: str, request: BringBack) -> dict:
    """``taken`` says why nothing has begun, with a name that is free; else ``job`` is what has begun."""
    return _answer(lambda: studio_archive.bring_back(file, request.name, request.then_delete))


@router.get("/files/{file}/delete")
def shown(file: str) -> dict:
    """What would be deleted for good, with ``confirm``, which stands for exactly this file."""
    return _answer(lambda: studio_archive.shown(file))


@router.post("/files/{file}/delete")
def delete(file: str, request: Delete) -> dict:
    """Delete what was shown. When the file is another one by now it stays, and ``changed`` is how it is."""
    def work() -> dict:
        try:
            return {"deleted": True, "why": "", "changed": None, **studio_archive.delete(file, request.confirm)}
        except studio_archive.Changed as exc:
            return {"deleted": False, "why": str(exc), "changed": exc.shown}
    return _answer(work)

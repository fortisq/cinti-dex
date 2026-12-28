"""HTTP for the Studio chat: ``/api/studio-chat``.

Thin on purpose. Every POST changes the chat through ``studio_chat`` and
answers with the whole view, so the page always knows where it stands. Every
error text is written for the person in front of the screen.
"""

from __future__ import annotations

import logging
import re
from typing import Any, Callable, Optional
from urllib.parse import unquote

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import FileResponse
from pydantic import BaseModel

import game_package
import studio_chat
import studio_uploads

NOT_OURS = "Only the page of DEX itself can open this chat."


async def _own_page(request: Request) -> None:
    """Another website that is open in the same browser gets nothing: the chats hold private pictures and documents. DEX's own
    page calls the address it came from, on every device, so there the two are the same."""
    origin = request.headers.get("origin")
    if origin is not None and origin.split("://", 1)[-1].lower() != request.headers.get("host", "").lower():
        raise HTTPException(status_code=403, detail=NOT_OURS)


router = APIRouter(prefix="/api/studio-chat", tags=["studio-chat"], dependencies=[Depends(_own_page)])
_log = logging.getLogger("dex.studio_chat")

NO_CHAT = "I can't find that chat any more. Go back to Your games and open it from there."
NO_FILE = "That isn't here yet. It appears as soon as DEX has made it."
TROUBLE = "Something went wrong inside DEX. Nothing is lost. Try it again in a moment."

_MEDIA = {".mp4": "video/mp4", ".png": "image/png", ".jpg": "image/jpeg",
          ".zip": "application/zip", ".md": "text/plain; charset=utf-8"}


class NewChat(BaseModel):
    message: Optional[str] = None


class Say(BaseModel):
    text: str = ""
    brought: list[str] = []     # files that wait beside the text box and go along with this message


class AllowPictures(BaseModel):
    allow: bool
    cap_usd: float = studio_chat.PICTURE_CAP_USD


class MorePictures(BaseModel):
    text: str = ""


class Like(BaseModel):
    liked: Optional[bool] = None


class Build(BaseModel):
    cap_usd: float = studio_chat.BUILD_CAP_USD
    seen: str = ""          # which template the page showed


class ChooseAI(BaseModel):
    value: str


def _answer(work: Callable[[], Any], *, missing: str = NO_CHAT) -> Any:
    """Run it; turn every failure into a status and a sentence for the user."""
    try:
        return work()
    except studio_chat.NotYet as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except (KeyError, FileNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=missing) from exc
    except Exception as exc:  # noqa: BLE001 - details belong in the server log, not on the page
        _log.exception("studio chat request failed")
        raise HTTPException(status_code=500, detail=TROUBLE) from exc


def _view(work: Callable[[], dict]) -> dict:
    return _answer(lambda: studio_chat.view(work()))


@router.post("", status_code=201)
def new_chat(request: NewChat) -> dict:
    return _view(lambda: studio_chat.create(request.message))


@router.get("")
def list_chats(limit: int = Query(30, ge=1, le=200)) -> dict:
    return {"chats": _answer(lambda: studio_chat.list_chats(limit))}


@router.get("/by-project/{project_id}")
def chat_of_project(project_id: str) -> dict:
    return _view(lambda: studio_chat.by_project(project_id))


@router.get("/{session_id}")
def read_chat(session_id: str) -> dict:
    return _view(lambda: studio_chat.get(session_id))


@router.post("/{session_id}/say")
def say(session_id: str, request: Say) -> dict:
    return _view(lambda: studio_chat.say(session_id, request.text, request.brought))


@router.post("/{session_id}/brought", status_code=201)
async def bring(session_id: str, request: Request) -> dict:
    """One file: the body is the file itself, its name stands percent-encoded in X-File-Name."""
    data = bytearray()
    async for chunk in request.stream():
        if len(data) <= studio_uploads.MAX_BYTES:       # the rest of a file that is too big is read and dropped
            data += chunk
    name = unquote(request.headers.get("x-file-name", ""))[:300]
    return await run_in_threadpool(_view, lambda: studio_chat.bring(session_id, name, bytes(data)))


@router.post("/{session_id}/brought/{item_id}/remove")
def take_back(session_id: str, item_id: str) -> dict:
    return _view(lambda: studio_chat.take_back(session_id, item_id))


@router.get("/{session_id}/brought/{item_id}")
def brought_file(session_id: str, item_id: str) -> FileResponse:
    """A picture that waits to be sent, or the text DEX took out of a document."""
    path = _answer(lambda: studio_chat.brought_path(studio_chat.get(session_id), item_id), missing=NO_FILE)
    return FileResponse(path, media_type="image/jpeg" if path.suffix == ".jpg" else "text/plain; charset=utf-8",
                        headers={"Cache-Control": "private, max-age=86400", "X-Content-Type-Options": "nosniff"})


@router.post("/{session_id}/retry")
def retry(session_id: str) -> dict:
    return _view(lambda: studio_chat.retry(session_id))


@router.post("/{session_id}/pictures/allow")
def allow_pictures(session_id: str, request: AllowPictures) -> dict:
    return _view(lambda: studio_chat.allow_pictures(session_id, request.allow, request.cap_usd))


@router.post("/{session_id}/pictures/more")
def more_pictures(session_id: str, request: MorePictures) -> dict:
    return _view(lambda: studio_chat.more_pictures(session_id, request.text))


@router.post("/{session_id}/pictures/{picture_id}")
def like_picture(session_id: str, picture_id: str, request: Like) -> dict:
    return _view(lambda: studio_chat.like_picture(session_id, picture_id, request.liked))


@router.get("/{session_id}/pictures/{picture_id}/file")
def picture_file(session_id: str, picture_id: str) -> FileResponse:
    path = _answer(lambda: studio_chat.picture_path(studio_chat.get(session_id), picture_id), missing=NO_FILE)
    # The address carries the time it was drawn, so a browser may keep it.
    return FileResponse(path, media_type=_MEDIA.get(path.suffix), headers={
        "Cache-Control": "private, max-age=31536000, immutable"})


@router.get("/{session_id}/screen/{version}/{name}")
def screen_file(session_id: str, version: int, name: str) -> FileResponse:
    """The screen of the game: "play" and the menus. A version never changes, so a browser may keep it."""
    path = _answer(lambda: studio_chat.screen_path(studio_chat.get(session_id), version, name), missing=NO_FILE)
    return FileResponse(path, media_type="image/jpeg", headers={"Cache-Control": "private, max-age=31536000, immutable"})


@router.post("/{session_id}/review")
def review(session_id: str) -> dict:
    return _view(lambda: studio_chat.review(session_id))


@router.post("/{session_id}/back")
def back(session_id: str) -> dict:
    return _view(lambda: studio_chat.back(session_id))


@router.post("/{session_id}/build")
def build(session_id: str, request: Build) -> dict:
    return _view(lambda: studio_chat.build(session_id, request.cap_usd, request.seen))


@router.post("/{session_id}/change/drop")
def drop_change(session_id: str) -> dict:
    """"Leave it as it is", next to "Make this change"."""
    return _view(lambda: studio_chat.drop_change(session_id))


@router.post("/{session_id}/stop")
def stop(session_id: str) -> dict:
    return _view(lambda: studio_chat.stop(session_id))


@router.post("/{session_id}/continue")
def keep_building(session_id: str) -> dict:
    return _view(lambda: studio_chat.keep_building(session_id))


@router.get("/{session_id}/files/{name}")
def run_file(session_id: str, name: str) -> FileResponse:
    """The game, the films, their pictures, the report. Videos can be scrubbed (Range)."""
    session = _answer(lambda: studio_chat.get(session_id))
    path = _answer(lambda: studio_chat.run_file(session, name), missing=NO_FILE)
    title = None
    if name == "game.zip":  # saved under the name of the game and its number
        title = game_package.called(path) or (re.sub(r"[^\w -]+", "", studio_chat.game_name(session)).strip() or "game") + ".zip"
    return FileResponse(path, media_type=_MEDIA.get(path.suffix), filename=title,
                        headers={"Cache-Control": "no-cache"})


@router.get("/{session_id}/ai")
def ai_choices(session_id: str) -> dict:
    return _answer(lambda: studio_chat.ai_choices(session_id))


@router.post("/{session_id}/ai")
def choose_ai(session_id: str, request: ChooseAI) -> dict:
    return _view(lambda: studio_chat.set_ai(session_id, request.value))


@router.post("/{session_id}/use-free-ai")
def use_free_ai(session_id: str) -> dict:
    """The main button "Go on with the free AI": switch, and answer what is still open."""
    return _view(lambda: studio_chat.use_free_ai(session_id))


@router.post("/{session_id}/writer")
def choose_writer(session_id: str, request: ChooseAI) -> dict:
    return _view(lambda: studio_chat.set_writer(session_id, request.value))


@router.post("/{session_id}/writer/check")
def check_writer(session_id: str) -> dict:
    return _view(lambda: studio_chat.check_writer(session_id))

"""
Cinti DEX — Backend API Server
FastAPI REST API + optional MCP server for the portable asset catalog.
Run with:  python -m uvicorn app:app --host 127.0.0.1 --port 8765
"""

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from typing import Optional
from contextlib import asynccontextmanager
import os
import sys
import socket
import threading

# Before anything loads numpy: its math library reserves about 25 MB for every processor core, in every Python program.
# On a PC with 32 threads that was 790 MB each for DEX and for every program it starts; with two threads it is 50 MB.
for _name in ("OPENBLAS_NUM_THREADS", "OMP_NUM_THREADS"):
    os.environ.setdefault(_name, "2")

try:
    from PIL import Image, ImageDraw, ImageStat, ImageOps, ImageEnhance
    _HAVE_PIL = True
except Exception:  # Pillow optional
    _HAVE_PIL = False

try:
    import soundfile as sf
    _HAVE_SF = True
except Exception:
    _HAVE_SF = False

# Ensure server directory is on path for imports
SERVER_DIR = Path(__file__).resolve().parent
if str(SERVER_DIR) not in sys.path:
    sys.path.insert(0, str(SERVER_DIR))

from config import DEX_VERSION, USB_ROOT, API_HOST, API_PORT, rel_path, abs_path, friendly_name
import database
import scan_api
import live_api
import skills_api
import design_api
import plan_room_api
import reference_board_api
import asset_plan_api
import cinematic_api
import guided_api
import studio_archive
import studio_archive_api
import studio_chat_api
import studio_remove_api
import worker_api
import kits_api
import capabilities_api
import refresh_api
import dex_refresh
import archive_index
import files_api
import game_api
import autobuild
import keep_listening

keep_listening.install()  # before the port opens: one caller who hangs up must not make the server deaf

# Expose the MCP tools over HTTP from the same process/port as the REST API.
# Remote AI clients can then use http://<dex-host>:8765/mcp directly, with no
# Python install or stdio launcher on the client PC.
_mcp_http_app = None
_mcp_session_manager = None
try:
    _prev_api_url = os.environ.pop("DEX_API_URL", None)
    try:
        import mcp_server as _mcp_server
    finally:
        if _prev_api_url is not None:
            os.environ["DEX_API_URL"] = _prev_api_url

    def _primary_lan_ip():
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.connect(("8.8.8.8", 80))
            ip = s.getsockname()[0]
            s.close()
            return ip
        except Exception:
            return "127.0.0.1"

    _mcp_server.PUBLIC_BASE_URL = f"http://{_primary_lan_ip()}:{API_PORT}"
    _mcp_http_app = _mcp_server.app.streamable_http_app(
        streamable_http_path="/",
        json_response=False,
        stateless_http=False,
        host=API_HOST,
    )
    _low = getattr(_mcp_server.app, "_lowlevel_server", None)
    _mcp_session_manager = getattr(_low, "_session_manager", None)
except Exception:
    _mcp_http_app = None
    _mcp_session_manager = None


@asynccontextmanager
async def _dex_lifespan(application):
    database.init_db()      # a fresh copy has no tables yet, however it is started
    if os.environ.get("DEX_REFRESH_INTERVAL"):
        dex_refresh.start_watcher()
    # A game that was being built when DEX or its build ended goes on by itself.
    threading.Thread(target=autobuild.recover, kwargs={"every": 60}, name="autobuild-recover",
                     daemon=True).start()
    # A game that was being put into the archive then: finished when its file was checked already, else as it was before.
    threading.Thread(target=studio_archive.recover, name="archive-recover", daemon=True).start()
    if _mcp_session_manager is not None:
        async with _mcp_session_manager.run():
            yield
    else:
        yield


app = FastAPI(title="Cinti DEX API", version=DEX_VERSION, lifespan=_dex_lifespan)

if _mcp_http_app is not None:
    app.mount("/mcp", _mcp_http_app)

DEX_DIR = Path(__file__).resolve().parent.parent

# CORS so the local UI (file:// or localhost) can call the API
app.add_middleware(
    CORSMiddleware,
    allow_origin_regex=r"https?://(localhost|127\.0\.0\.1)(:\d+)?",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(game_api.router)
app.include_router(files_api.router)
app.include_router(scan_api.router)
app.include_router(live_api.router)
app.include_router(skills_api.router)
app.include_router(design_api.router)
app.include_router(plan_room_api.router)
app.include_router(reference_board_api.router)
app.include_router(asset_plan_api.router)
app.include_router(cinematic_api.router)
app.include_router(guided_api.router)
app.include_router(studio_chat_api.router)
app.include_router(studio_remove_api.router)
app.include_router(studio_archive_api.router)
app.include_router(worker_api.router)
app.include_router(kits_api.router)
app.include_router(capabilities_api.router)
app.include_router(refresh_api.router)


# Serve the DEX portal UI at the root URL
@app.get("/")
def serve_ui():
    return FileResponse(
        str(DEX_DIR / "index.html"),
        headers={"Cache-Control": "no-store, must-revalidate"},
    )


# Serve UI static assets (CSS, JS)
app.mount("/assets/css", StaticFiles(directory=str(DEX_DIR / "assets" / "css")), name="css")
app.mount("/assets/js", StaticFiles(directory=str(DEX_DIR / "assets" / "js")), name="js")


# ---------------- Health ----------------

@app.get("/health")
def health():
    return {"status": "ok", "usb_root": str(USB_ROOT)}


# ---------------- Packs: grouped browse ----------------

@app.get("/api/packs")
def list_packs(
    source: Optional[str] = None,
    category: Optional[str] = None,
    search: Optional[str] = None,
    sort_by: str = Query("pack_name", regex="^(pack_name|source|category|file_count)$"),
    sort_dir: str = Query("asc", regex="^(asc|desc)$"),
    limit: int = Query(100, le=1000),
    offset: int = Query(0, ge=0),
):
    """One entry per pack (source + pack_name), with file counts and a hero image."""
    return database.list_packs(
        source=source,
        category=category,
        search=search,
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=limit,
        offset=offset,
    )


# ---------------- Assets: list ----------------

@app.get("/api/assets")
def list_assets(
    category: Optional[str] = None,
    source: Optional[str] = None,
    pack: Optional[str] = None,
    search: Optional[str] = None,
    include_missing: bool = False,
    sort_by: str = Query("file_name", regex="^(file_name|category|source|pack_name|file_size|date_added|file_ext)$"),
    sort_dir: str = Query("asc", regex="^(asc|desc)$"),
    limit: int = Query(50, le=1000),
    offset: int = Query(0, ge=0),
):
    assets = database.list_assets(
        category=category,
        source=source,
        pack=pack,
        search=search,
        include_missing=include_missing,
        sort_by=sort_by,
        sort_dir=sort_dir,
        limit=limit,
        offset=offset,
    )
    for a in assets:
        a["friendly_name"] = friendly_name(a["file_name"])
    # Get total count for pagination
    total = database.count_assets(
        category=category,
        source=source,
        pack=pack,
        search=search,
        include_missing=include_missing,
    )
    return {"assets": assets, "count": len(assets), "total": total, "offset": offset, "limit": limit}


# ---------------- Assets: get one ----------------

@app.get("/api/assets/{asset_id}")
def get_asset(asset_id: int):
    asset = database.get_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    asset["friendly_name"] = friendly_name(asset["file_name"])
    return asset


@app.get("/api/assets/pack/{pack_name}")
def get_pack(pack_name: str):
    """Get all assets in a pack, plus identify the hero/preview image."""
    assets = database.list_assets(pack=pack_name, include_missing=False)
    for a in assets:
        a["friendly_name"] = friendly_name(a["file_name"])
    # Find hero image (first image file, or first file if none)
    hero = None
    for a in assets:
        ext = (a.get("file_ext") or "").lower()
        if ext in [".png", ".jpg", ".jpeg", ".tga", ".bmp", ".psd", ".tif", ".tiff", ".exr", ".hdr"]:
            hero = a
            break
    if not hero and assets:
        hero = assets[0]
    return {"pack_name": pack_name, "hero": hero, "assets": assets, "count": len(assets)}


@app.get("/api/assets/path/{rel_path:path}")
def get_asset_by_path(rel_path: str):
    # rel_path comes in like "Assets/Synty/foo.fbx"; FastAPI may decode it
    asset = database.get_asset_by_path(rel_path)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")
    return asset


@app.get("/api/members")
def members(
    search: str = "",
    source: Optional[str] = None,
    category: Optional[str] = None,
    limit: int = Query(48, le=200),
    offset: int = Query(0, ge=0),
):
    """Search file names inside all indexed packs (zips/RARs)."""
    return archive_index.search_members(search, source, category, limit, offset)


@app.get("/api/index/status")
def index_status():
    return archive_index.stats()


@app.post("/api/index/archives")
def start_archive_index(force: bool = False):
    st = archive_index.get_status()
    if st.get("running"):
        return {"started": False, "status": st}
    threading.Thread(target=archive_index.index_archives, kwargs={"force": force}, daemon=True).start()
    return {"started": True, "status": archive_index.get_status()}


# ---------------- Categories / Sources ----------------

@app.get("/api/categories")
def categories():
    return {"categories": database.list_categories()}


@app.get("/api/sources")
def sources():
    return {"sources": database.list_sources()}


# ---------------- Scan ----------------
# Scan endpoints live in scan_api.py so they can be tested in isolation.


# ---------------- Asset metadata (manual edit) ----------------

@app.patch("/api/assets/{asset_id}")
def update_asset(asset_id: int, payload: dict):
    ok = database.update_asset_metadata(
        asset_id,
        category=payload.get("category"),
        source=payload.get("source"),
        pack_name=payload.get("pack_name"),
        license_text=payload.get("license"),
        tags=payload.get("tags"),
        notes=payload.get("notes"),
        engine=payload.get("engine"),
        preview_path=payload.get("preview_path"),
        custom_fields=payload.get("custom_fields"),
    )
    if not ok:
        raise HTTPException(status_code=404, detail="Asset not found or nothing updated")
    return {"success": True, "asset": database.get_asset(asset_id)}


@app.delete("/api/assets/{asset_id}")
def delete_asset(asset_id: int):
    ok = database.delete_asset(asset_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Asset not found")
    return {"success": True}


# ---------------- Manual asset add ----------------

@app.post("/api/assets/manual")
def add_manual_asset(payload: dict):
    """
    Manually add an asset that already exists on the USB.
    Expected payload fields:
      rel_path (required), category, source, pack_name, license, tags,
      notes, engine, preview_path, custom_fields
    """
    rel_path_val = payload.get("rel_path")
    if not rel_path_val:
        raise HTTPException(status_code=400, detail="rel_path is required")

    full = abs_path(rel_path_val)
    if not full.exists():
        raise HTTPException(status_code=400, detail="File not found on USB")

    stat = full.stat()
    ext = full.suffix.lower()
    from config import EXTENSION_MAP
    category = payload.get("category") or EXTENSION_MAP.get(ext, "other")

    asset_id = database.upsert_asset(
        rel_path=rel_path_val,
        file_name=full.name,
        category=category,
        source=payload.get("source", ""),
        pack_name=payload.get("pack_name", ""),
        file_size=stat.st_size,
        file_ext=ext,
        is_manual=1,
        custom_fields=payload.get("custom_fields"),
    )
    return {"success": True, "id": asset_id, "asset": database.get_asset(asset_id)}


# ---------------- Prompt generation (Click to Prompt) ----------------

@app.get("/api/prompt/{asset_id}")
def generate_prompt(asset_id: int, project_type: str = "unity"):
    asset = database.get_asset(asset_id)
    if asset is None:
        raise HTTPException(status_code=404, detail="Asset not found")

    prompt = (
        f"I need to add the following asset to my {project_type} project:\n"
        f"- Asset: {asset['file_name']}\n"
        f"- Category: {asset['category']}\n"
        f"- Pack: {asset['pack_name'] or 'N/A'}\n"
        f"- Source: {asset['source'] or 'N/A'}\n"
        f"- USB path: {asset['rel_path']}\n"
        f"\n"
        f"Please place this asset in the appropriate folder in my project "
        f"and configure any needed import settings.\n"
    )
    return {"prompt": prompt, "asset_id": asset_id}


@app.post("/api/prompt/batch")
def generate_batch_prompt(payload: dict):
    """
    Generate a prompt for multiple assets.
    Payload: {"asset_ids": [1, 2, 3], "project_type": "unity"}
    """
    ids = payload.get("asset_ids", [])
    project_type = payload.get("project_type", "unity")
    lines = [f"I need to add the following assets to my {project_type} project:"]
    for aid in ids:
        asset = database.get_asset(aid)
        if asset:
            lines.append(
                f"- {asset['file_name']} ({asset['category']}) -> {asset['rel_path']}"
            )
    lines.append(
        "\nPlease place each asset in the appropriate folder in my project "
        "and configure any needed import settings."
    )
    return {"prompt": "\n".join(lines), "count": len(ids)}


# ---------------- MCP Server (optional) ----------------

MCP_AVAILABLE = _mcp_http_app is not None
if not MCP_AVAILABLE:
    try:
        from mcp.server import Server
        from mcp.server.models import InitializationOptions
        MCP_AVAILABLE = True
    except Exception:
        MCP_AVAILABLE = False


@app.get("/api/network")
def network_info(request: Request):
    """Return the host addresses so the AI Toolkit can show working URLs."""
    host_header = request.headers.get("host", "")
    hostname = socket.gethostname()
    ips = set()
    try:
        for info in socket.getaddrinfo(hostname, None, socket.AF_INET):
            ip = info[4][0]
            if ip and not ip.startswith("127.") and not ip.startswith("169.254."):
                ips.add(ip)
    except Exception:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(("8.8.8.8", 80))
        ip = s.getsockname()[0]
        s.close()
        if ip and not ip.startswith("127."):
            ips.add(ip)
    except Exception:
        pass

    port = API_PORT
    page_url = f"http://{host_header}" if host_header else None
    page_host = host_header.split(":")[0] if host_header else ""
    urls = []
    if page_url:
        urls.append(page_url)
    for ip in sorted(ips):
        u = f"http://{ip}:{port}"
        if u not in urls:
            urls.append(u)
    hostname_url = f"http://{hostname}:{port}" if hostname else None
    if hostname_url and hostname_url not in urls:
        urls.append(hostname_url)
    return {
        "host_header": host_header,
        "hostname": hostname,
        "lan_ips": sorted(ips),
        "port": port,
        "local_url": f"http://127.0.0.1:{port}",
        "network_urls": urls,
        "hostname_url": hostname_url,
        "page_url": page_url,
        "page_host": page_host,
        "usb_root": str(USB_ROOT),
        "mcp_path": str(DEX_DIR / "server" / "mcp_server.py"),
        "mcp_endpoint": "/mcp",
        "mcp_remote": _mcp_http_app is not None,
        "cli_path": str(DEX_DIR / "server" / "cli.py"),
    }


@app.get("/api/ai/mcp_server.py")
def download_mcp_server():
    return FileResponse(str(DEX_DIR / "server" / "mcp_server.py"),
                        filename="mcp_server.py", media_type="text/x-python")


@app.get("/api/ai/cli.py")
def download_cli():
    return FileResponse(str(DEX_DIR / "server" / "cli.py"),
                        filename="cli.py", media_type="text/x-python")


@app.get("/api/mcp/status")
def mcp_status():
    return {
        "mcp_available": MCP_AVAILABLE,
        "remote_mcp": _mcp_http_app is not None,
        "transport": "streamable-http",
        "endpoint": "/mcp",
        "tools": ["dex_search", "dex_search_members", "dex_get_asset",
                  "dex_download_url", "dex_list_categories", "dex_list_sources",
                  "dex_scan", "dex_generate_prompt"],
    }


if __name__ == "__main__":
    import uvicorn
    database.init_db()
    uvicorn.run(app, host=API_HOST, port=API_PORT)

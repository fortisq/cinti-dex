"""
Cinti DEX — MCP Server
Exposes the DEX catalog to AI assistants via the Model Context Protocol.

Local (on the DEX PC, reads the USB database directly):
    python DEX/server/mcp_server.py

Remote (on another PC, talks to the DEX REST API):
    set DEX_API_URL=http://192.168.1.20:8765
    python mcp_server.py
"""

import os
import sys
import json
import urllib.request
import urllib.parse
from pathlib import Path

API_URL = (os.environ.get("DEX_API_URL") or "").rstrip("/")
REMOTE = bool(API_URL)
# Set by the in-process HTTP MCP server so download URLs point at this DEX.
PUBLIC_BASE_URL = (os.environ.get("DEX_PUBLIC_URL") or "").rstrip("/")


def _base_url() -> str:
    return (API_URL or PUBLIC_BASE_URL or "").rstrip("/")

if not REMOTE:
    SERVER_DIR = Path(__file__).resolve().parent
    if str(SERVER_DIR) not in sys.path:
        sys.path.insert(0, str(SERVER_DIR))
    import database
    import scanner
    import archive_index
    import skills

from mcp.server import MCPServer
from mcp.types import TextContent

app = MCPServer("cinti-dex")
# The tools below are plain functions on purpose: the library runs those on a worker thread. As `async def` they ran inside
# the event loop of the DEX server, and one search through the catalogue on a slow drive silenced the whole server.


def _api_get(path: str, params: dict | None = None):
    url = API_URL + path
    if params:
        clean = {k: v for k, v in params.items() if v not in (None, "")}
        if clean:
            url += "?" + urllib.parse.urlencode(clean)
    with urllib.request.urlopen(url, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def _api_post(path: str):
    req = urllib.request.Request(API_URL + path, data=b"", method="POST")
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read().decode("utf-8"))


def _text(s: str):
    return [TextContent(type="text", text=s)]


@app.tool()
def dex_search(search: str = "", category: str = "", source: str = "", limit: int = 20):
    """Search the Cinti DEX asset catalog by keyword, category, or source."""
    if REMOTE:
        data = _api_get("/api/assets", {
            "search": search, "category": category, "source": source, "limit": limit,
        })
        assets = data.get("assets", [])
    else:
        assets = database.list_assets(
            search=search or None, category=category or None,
            source=source or None, limit=limit,
        )
    lines = [f"Found {len(assets)} asset(s):"]
    for a in assets:
        miss = " [MISSING]" if a.get("is_missing") else ""
        lines.append(f"  [{a['id']}] {a['file_name']} ({a['category']}) — {a['rel_path']}{miss}")
    return _text("\n".join(lines))


@app.tool()
def dex_search_members(search: str, category: str = "", source: str = "", limit: int = 20):
    """Search file names INSIDE packs (trees, cars, characters, etc.)."""
    if REMOTE:
        data = _api_get("/api/members", {
            "search": search, "category": category, "source": source, "limit": limit,
        })
        members = data.get("members", [])
        total = data.get("total", len(members))
    else:
        data = archive_index.search_members(
            search, source=source or None, category=category or None, limit=limit,
        )
        members = data.get("members", [])
        total = data.get("total", len(members))
    lines = [f"Found {total} file(s) inside packs (showing {len(members)}):"]
    for m in members:
        lines.append(
            f"  {m['member_name']} ({m.get('category', '')}) — pack: {m.get('pack_name', '')} "
            f"[inside {m.get('archive_rel', '')}]"
        )
    return _text("\n".join(lines))


@app.tool()
def dex_get_asset(asset_id: int):
    """Get full metadata for a single asset by its ID."""
    if REMOTE:
        try:
            a = _api_get(f"/api/assets/{asset_id}")
        except Exception:
            return _text(f"Asset {asset_id} not found.")
    else:
        a = database.get_asset(asset_id)
        if not a:
            return _text(f"Asset {asset_id} not found.")
    return _text(json.dumps(a, indent=2, default=str))


@app.tool()
def dex_download_url(asset_id: int):
    """Return a direct HTTP URL for pulling an asset file into a project.

    The URL can be fetched by the AI harness (curl/Invoke-WebRequest) on the
    machine where the project lives. Use dex_search or dex_search_members to
    find the asset id first.
    """
    if REMOTE:
        try:
            a = _api_get(f"/api/assets/{asset_id}")
        except Exception:
            return _text(f"Asset {asset_id} not found.")
    else:
        a = database.get_asset(asset_id)
        if not a:
            return _text(f"Asset {asset_id} not found.")
    base = _base_url() or "http://127.0.0.1:8765"
    rel = a.get("rel_path", "")
    url = base + "/api/file/" + urllib.parse.quote(rel)
    return _text(
        f"{a.get('file_name', rel)}\n"
        f"  category: {a.get('category', '')}\n"
        f"  source:   {a.get('source', '')}\n"
        f"  rel_path: {rel}\n"
        f"  URL:      {url}\n"
        f"Download this URL into the project, preserving the relative folder path."
    )


@app.tool()
def dex_list_categories():
    """List all asset categories in the catalog."""
    if REMOTE:
        cats = _api_get("/api/categories").get("categories", [])
    else:
        cats = database.list_categories()
    return _text("Categories:\n  " + "\n  ".join(cats))


@app.tool()
def dex_list_sources():
    """List all asset sources in the catalog."""
    if REMOTE:
        srcs = _api_get("/api/sources").get("sources", [])
    else:
        srcs = database.list_sources()
    return _text("Sources:\n  " + "\n  ".join(srcs))


@app.tool()
def dex_scan():
    """Run a DEX scan of the USB assets folder and return summary statistics."""
    if REMOTE:
        result = _api_post("/api/scan")
    else:
        result = scanner.scan_assets()
    return _text(
        f"DEX Scan complete\n"
        f"  Files found:  {result['files_found']}\n"
        f"  New:          {result['files_new']}\n"
        f"  Updated:      {result['files_updated']}\n"
        f"  Removed:      {result['files_removed']}\n"
        f"  Status:       {result['status']}"
    )


@app.tool()
def dex_generate_prompt(asset_ids: list[int], project_type: str = "unity"):
    """Generate an AI placement prompt for one or more assets."""
    lines = [f"I need to add the following assets to my {project_type} project:"]
    for aid in asset_ids:
        if REMOTE:
            try:
                prompt = _api_get(f"/api/prompt/{aid}", {"project_type": project_type}).get("prompt", "")
            except Exception:
                prompt = ""
            if prompt:
                lines.append(prompt)
        else:
            a = database.get_asset(aid)
            if a:
                lines.append(f"- {a['file_name']} ({a['category']}) -> {a['rel_path']}")
    if not REMOTE:
        lines.append(
            "\nPlease place each asset in the appropriate folder in my project "
            "and configure any needed import settings."
        )
    return _text("\n".join(lines))


@app.tool()
def dex_game_skills(query: str, project_id: str = "", engine: str = "",
                          limit: int = 4, include_context: bool = False):
    """Route a game-development request to the 2-4 best gamedev playbooks.

    The catalog is a pinned snapshot of awesome-gamedev-agent-skills (Apache-2.0)
    covering Unity, Godot, Unreal, Bevy, web engines, art direction, level
    design, game feel, UI, audio, AI, genres and shipping. Returns skill ids,
    descriptions and optionally the full prompt context.
    """
    if REMOTE:
        data = _api_get("/api/skills/route", {
            "q": query,
            "project_id": project_id or None,
            "engine": engine or None,
            "limit": limit,
            "include_context": str(bool(include_context)).lower(),
        })
    else:
        data = skills.route(
            query,
            project_dir=os.environ.get("DEX_PROJECT_DIR") or None,
            engine=engine or None,
            limit=limit,
            include_context=include_context,
        )
        if project_id:
            data["project_id"] = project_id
    lines = [
        f"Engine: {data.get('engine') or 'unknown'} "
        f"(source: {data.get('engine_source')})",
    ]
    for skill in data.get("skills") or []:
        lines.append(f"- {skill['id']} [{skill.get('category')}] {skill.get('description', '')}")
    if data.get("needs_engine"):
        lines.append("No engine detected. Pass engine=unity|godot|unreal|bevy or a project_id.")
    if include_context and data.get("context"):
        lines.append("")
        lines.append(data["context"])
    return _text("\n".join(lines))


@app.tool()
def dex_game_skill(skill_id: str):
    """Read one gamedev skill playbook by id (SKILL.md body plus references)."""
    if REMOTE:
        data = _api_get(f"/api/skills/{urllib.parse.quote(skill_id)}")
    else:
        data = skills.get_skill(skill_id)
    references = data.get("references") or []
    lines = [
        f"# {data.get('id')} ({data.get('category_label')})",
        data.get("description", ""),
        "",
        data.get("body", "").strip(),
    ]
    if references:
        lines += ["", "References:"]
        lines += [f"- {ref['name']} ({ref['bytes']} bytes)" for ref in references]
    return _text("\n".join(lines))


@app.tool()
def dex_project_skills(project_id: str, query: str = "", limit: int = 4):
    """Return engine-detected skill context for a DEX project.

    Requires a remote DEX API (DEX_API_URL) or DEX_PROJECT_DIR for local use.
    """
    if REMOTE:
        data = _api_get(f"/api/projects/{urllib.parse.quote(project_id)}/skills/context", {
            "q": query or None, "limit": limit,
        })
    else:
        project_dir = os.environ.get("DEX_PROJECT_DIR")
        if not project_dir:
            return _text("Set DEX_API_URL or DEX_PROJECT_DIR to use project skill context.")
        data = skills.route(
            query or "game design, implementation and production",
            project_dir=project_dir, limit=limit, include_context=True,
        )
        data["project_id"] = project_id
    lines = [
        f"Project: {data.get('project_id')}",
        f"Engine: {data.get('engine') or 'unknown'}",
        f"Task: {data.get('query')}",
    ]
    for skill in data.get("skills") or []:
        lines.append(f"- {skill['id']}: {skill.get('description', '')}")
    if data.get("context"):
        lines += ["", data["context"]]
    return _text("\n".join(lines))


async def main():
    await app.run_stdio_async()


if __name__ == "__main__":
    import asyncio
    if not REMOTE:
        database.init_db()
    asyncio.run(main())
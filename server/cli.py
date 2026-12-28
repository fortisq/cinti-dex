"""
Cinti DEX — Command Line Interface

Local (on the DEX PC):
  python DEX/server/cli.py scan
  python DEX/server/cli.py list --category 3d
  python DEX/server/cli.py get 42
  python DEX/server/cli.py prompt 42 --project unity

Remote (from another PC, talks to the REST API):
  set DEX_API_URL=http://192.168.1.20:8765
  python cli.py list --search tree
"""

import os
import sys
import json
import argparse
import urllib.request
import urllib.parse
from pathlib import Path

API_URL = (os.environ.get("DEX_API_URL") or "").rstrip("/")
REMOTE = bool(API_URL)

if not REMOTE:
    SERVER_DIR = Path(__file__).resolve().parent
    if str(SERVER_DIR) not in sys.path:
        sys.path.insert(0, str(SERVER_DIR))
    import database
    import scanner


def _api_get(path, params=None):
    url = API_URL + path
    if params:
        clean = {k: v for k, v in params.items() if v not in (None, "")}
        if clean:
            url += "?" + urllib.parse.urlencode(clean)
    with urllib.request.urlopen(url, timeout=120) as r:
        return json.loads(r.read().decode("utf-8"))


def _api_post(path, payload=None):
    data = json.dumps(payload).encode() if payload is not None else b""
    headers = {"Content-Type": "application/json"} if payload is not None else {}
    req = urllib.request.Request(API_URL + path, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=600) as r:
        return json.loads(r.read().decode("utf-8"))


def cmd_scan(args):
    result = _api_post("/api/scan") if REMOTE else scanner.scan_assets()
    print("DEX Scan complete")
    print(f"  Files found:  {result['files_found']}")
    print(f"  New:          {result['files_new']}")
    print(f"  Updated:      {result['files_updated']}")
    print(f"  Removed:      {result['files_removed']}")
    print(f"  Status:       {result['status']}")


def cmd_refresh(args):
    if REMOTE:
        result = _api_post("/api/dex/refresh", {"generate": True, "scan": True})
    else:
        import dex_refresh
        result = dex_refresh.run(generate=True, scan=True, trigger="cli")
    counts = (result.get("after") or {}).get("counts") or {}
    delta = (result.get("delta") or {}).get("counts") or {}
    created = (result.get("manifests") or {}).get("created") or []
    print("DEX refresh complete")
    print(f"  Manifests created: {len(created)}")
    print(f"  Kits:              {counts.get('kits', 0)} ({delta.get('kits', 0):+d})")
    print(f"  Modules:           {counts.get('modules', 0)} ({delta.get('modules', 0):+d})")
    print(f"  Capabilities:      {counts.get('capabilities', 0)} ({delta.get('capabilities', 0):+d})")
    print(f"  Asset scan:        {'started' if (result.get('scan') or {}).get('started') else 'not started'}")


def cmd_list(args):
    if REMOTE:
        data = _api_get("/api/assets", {
            "category": args.category, "source": args.source,
            "search": args.search, "limit": args.limit,
        })
        assets = data.get("assets", [])
    else:
        assets = database.list_assets(
            category=args.category, source=args.source,
            search=args.search, limit=args.limit,
        )
    if not assets:
        print("No assets found.")
        return
    for a in assets:
        missing = " [MISSING]" if a.get("is_missing") else ""
        print(f"[{a['id']}] {a['file_name']}  ({a['category']})  {a['rel_path']}{missing}")


def cmd_members(args):
    if REMOTE:
        data = _api_get("/api/members", {
            "search": args.search, "category": args.category,
            "source": args.source, "limit": args.limit,
        })
    else:
        import archive_index
        data = archive_index.search_members(
            args.search, source=args.source, category=args.category, limit=args.limit,
        )
    members = data.get("members", [])
    print(f"{data.get('total', len(members))} match(es) inside packs (showing {len(members)}):")
    for m in members:
        print(f"  {m['member_name']}  ({m.get('category', '')})  "
              f"pack: {m.get('pack_name', '')}  inside: {m.get('archive_rel', '')}")


def cmd_get(args):
    if REMOTE:
        try:
            asset = _api_get(f"/api/assets/{args.id}")
        except Exception:
            print(f"Asset {args.id} not found.")
            return
    else:
        asset = database.get_asset(args.id)
        if not asset:
            print(f"Asset {args.id} not found.")
            return
    for k, v in asset.items():
        print(f"{k}: {v}")


def cmd_prompt(args):
    if REMOTE:
        if args.batch:
            ids = [int(x) for x in args.batch.split(",")]
            result = _api_post("/api/prompt/batch", {"asset_ids": ids, "project_type": args.project})
            print(result.get("prompt", ""))
        else:
            result = _api_get(f"/api/prompt/{args.id}", {"project_type": args.project})
            print(result.get("prompt", ""))
        return
    if args.batch:
        ids = [int(x) for x in args.batch.split(",")]
        lines = [f"I need to add the following assets to my {args.project} project:"]
        for aid in ids:
            a = database.get_asset(aid)
            if a:
                lines.append(f"- {a['file_name']} ({a['category']}) -> {a['rel_path']}")
        lines.append("\nPlease place each asset in the appropriate folder in my project "
                     "and configure any needed import settings.")
        print("\n".join(lines))
        return
    asset = database.get_asset(args.id)
    if not asset:
        print(f"Asset {args.id} not found.")
        return
    print(
        f"I need to add the following asset to my {args.project} project:\n"
        f"- Asset: {asset['file_name']}\n"
        f"- Category: {asset['category']}\n"
        f"- Pack: {asset['pack_name'] or 'N/A'}\n"
        f"- Source: {asset['source'] or 'N/A'}\n"
        f"- USB path: {asset['rel_path']}\n"
        f"\nPlease place this asset in the appropriate folder in my project "
        f"and configure any needed import settings.\n"
    )


def cmd_add(args):
    if REMOTE:
        print("The 'add' command requires access to the USB files. Run it on the DEX host.")
        return
    from config import abs_path, EXTENSION_MAP
    full = abs_path(args.file)
    if not full.exists():
        print(f"File not found on USB: {args.file}")
        sys.exit(1)
    ext = full.suffix.lower()
    category = args.category or EXTENSION_MAP.get(ext, "other")
    asset_id = database.upsert_asset(
        rel_path=args.file,
        file_name=full.name,
        category=category,
        source=args.source or "",
        pack_name=args.pack or "",
        file_size=full.stat().st_size,
        file_ext=ext,
        is_manual=1,
    )
    print(f"Added asset id {asset_id}: {full.name}")


def main():
    parser = argparse.ArgumentParser(prog="dex", description="Cinti DEX CLI")
    sub = parser.add_subparsers(dest="command", required=True)

    p_scan = sub.add_parser("scan", help="Run a DEX scan of the USB assets folder")
    p_scan.set_defaults(func=cmd_scan)

    p_refresh = sub.add_parser(
        "refresh",
        help="Generate missing kit manifests, refresh registry/capabilities, and start a scan")
    p_refresh.set_defaults(func=cmd_refresh)

    p_list = sub.add_parser("list", help="List indexed assets")
    p_list.add_argument("--category", help="Filter by category")
    p_list.add_argument("--source", help="Filter by source")
    p_list.add_argument("--search", help="Search keyword")
    p_list.add_argument("--limit", type=int, default=50)
    p_list.set_defaults(func=cmd_list)

    p_members = sub.add_parser("members", help="Search files inside packs")
    p_members.add_argument("--search", required=True, help="Search keyword")
    p_members.add_argument("--category", help="Filter by member category")
    p_members.add_argument("--source", help="Filter by pack source")
    p_members.add_argument("--limit", type=int, default=50)
    p_members.set_defaults(func=cmd_members)

    p_get = sub.add_parser("get", help="Get asset details by id")
    p_get.add_argument("id", type=int)
    p_get.set_defaults(func=cmd_get)

    p_prompt = sub.add_parser("prompt", help="Generate AI placement prompt")
    p_prompt.add_argument("id", type=int, nargs="?", help="Asset id")
    p_prompt.add_argument("--batch", help="Comma-separated asset ids")
    p_prompt.add_argument("--project", default="unity", help="Project type")
    p_prompt.set_defaults(func=cmd_prompt)

    p_add = sub.add_parser("add", help="Manually add an asset")
    p_add.add_argument("--file", required=True, help="Relative path on USB")
    p_add.add_argument("--category", help="Category")
    p_add.add_argument("--source", help="Source")
    p_add.add_argument("--pack", help="Pack name")
    p_add.set_defaults(func=cmd_add)

    args = parser.parse_args()
    if not REMOTE:
        database.init_db()
    args.func(args)


if __name__ == "__main__":
    main()
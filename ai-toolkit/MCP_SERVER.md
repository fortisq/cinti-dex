# MCP Server — Cinti DEX

## TL;DR — nothing to install on the AI PC

The DEX server is **already running as an MCP server** at:

```
http://<DEX-HOST>:8765/mcp
```

It uses the MCP **Streamable HTTP** transport. Any MCP client that supports a
remote URL can connect directly — no Python, no downloaded script, and no
`pip install mcp` on the client PC.

## OpenCode

Config (`opencode.jsonc`; global config is `~/.config/opencode/opencode.jsonc`):

```jsonc
{
  "$schema": "https://opencode.ai/config.json",
  "mcp": {
    "servers": {
      "cinti-dex": {
        "type": "remote",
        "url": "http://<DEX-HOST>:8765/mcp",
        "oauth": false
      }
    }
  }
}
```

Or add it with the CLI:

```sh
opencode mcp add cinti-dex --url http://<DEX-HOST>:8765/mcp
opencode mcp list
```

`oauth: false` is only needed if OpenCode tries to start an OAuth flow; the DEX
MCP endpoint has no authentication. It is reachable by anyone who can reach the
DEX REST API, so keep it on your LAN.

## Other clients

Use the same URL with any remote-MCP / Streamable HTTP client. A generic config:

```json
{
  "mcpServers": {
    "cinti-dex": {
      "url": "http://<DEX-HOST>:8765/mcp",
      "oauth": false
    }
  }
}
```

## Tools exposed

| Tool | Description |
|------|-------------|
| `dex_search` | Search assets by keyword, category, source |
| `dex_search_members` | Search file names INSIDE packs (trees, cars, characters) |
| `dex_get_asset` | Get full metadata for one asset by ID |
| `dex_download_url` | Get a direct HTTP URL to pull the asset file into a project |
| `dex_list_categories` | List all categories |
| `dex_list_sources` | List all sources |
| `dex_scan` | Run a USB scan and return stats |
| `dex_generate_prompt` | Generate an AI placement prompt for asset IDs |

## Why was there a downloadable Python script?

MCP originally had only the **stdio** transport: the MCP client launches a local
process and talks to it over stdin/stdout. A remote client cannot launch a
process on the DEX PC, so the old instructions required downloading
`mcp_server.py` and running it locally with `DEX_API_URL` pointing at the DEX
REST API.

The DEX now exposes MCP directly over HTTP, so that bridge is only a fallback
for clients that cannot use a remote URL.

## Stdio fallback

### On the DEX PC (reads the USB database directly)

```json
{
  "mcpServers": {
    "cinti-dex": {
      "command": "python",
      "args": ["C:\\DEX\\server\\mcp_server.py"],
      "cwd": "G:\\"
    }
  }
}
```

### On another PC (stdio-only clients)

1. In the DEX UI: **AI Toolkit → Download stdio fallback**.
2. On the AI PC: `pip install mcp`.
3. Configure:

```json
{
  "mcpServers": {
    "cinti-dex": {
      "command": "python",
      "args": ["C:\\path\\to\\mcp_server.py"],
      "env": {
        "DEX_API_URL": "http://<DEX-HOST>:8765"
      }
    }
  }
}
```

This bridge simply forwards MCP calls to the DEX REST API.
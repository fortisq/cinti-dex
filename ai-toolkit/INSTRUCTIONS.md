# Cinti DEX — AI Toolkit

Connect your AI assistant to your portable game asset catalog on the USB drive.

## Base URL (important)

The DEX is served on port **8765**. Use the address that matches where the AI runs:

- **AI on the DEX PC:** `http://127.0.0.1:8765`
- **AI on another PC:** `http://<DEX-HOST>:8765` — for example `http://192.168.1.20:8765`

`127.0.0.1` means "this computer", so it will **not** reach the DEX from another PC.

The AI Toolkit view detects the host and LAN address automatically. Open **AI Toolkit → Connection**, choose the URL, and click **Test connection** / **Copy AI Instructions**.

## Three ways to access the DEX

### 1. REST API
Start the server on the DEX PC:
```
python DEX/server/app.py
```
Then query from any PC on the network:
```
GET http://<DEX-HOST>:8765/api/assets?search=dungeon
GET http://<DEX-HOST>:8765/api/members?search=tree&limit=50
GET http://<DEX-HOST>:8765/api/assets/42
POST http://<DEX-HOST>:8765/api/scan
```

### 2. CLI
On the DEX PC (from the USB root):
```
python DEX/server/cli.py scan
python DEX/server/cli.py list --category 3d
python DEX/server/cli.py members --search tree
python DEX/server/cli.py prompt 42 --project unity
```

From another PC, download `cli.py` from **AI Toolkit → Download remote CLI**, then:
```
PowerShell:  $env:DEX_API_URL="http://<DEX-HOST>:8765"; python cli.py list --search tree
CMD:         set DEX_API_URL=http://<DEX-HOST>:8765 && python cli.py list --search tree
```

### 3. MCP Server (recommended for OpenCode, Claude, Cursor)
The running DEX server **is** the MCP server. There is nothing to install on the
AI PC — no Python, no downloaded script, no `pip install mcp`.

Endpoint:
```
http://<DEX-HOST>:8765/mcp
```

OpenCode (`opencode.jsonc`; global config is `~/.config/opencode/opencode.jsonc`):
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
Or the CLI:
```
opencode mcp add cinti-dex --url http://<DEX-HOST>:8765/mcp
opencode mcp list
```

Any remote-MCP client that supports Streamable HTTP can use the same URL.
Tools: `dex_search`, `dex_search_members`, `dex_get_asset`,
`dex_list_categories`, `dex_list_sources`, `dex_scan`, `dex_generate_prompt`.

**Why did the toolkit have a downloaded Python script?** Older MCP clients only
supported the stdio transport, which requires a local process. The script is a
small stdio-to-REST bridge for those clients. If your client supports a remote
URL (OpenCode does), you do not need it.

Stdio fallback for old clients:
- On the DEX PC: `python DEX/server/mcp_server.py` (reads the USB DB directly).
- On another PC: download the stdio fallback, `pip install mcp`, set
  `DEX_API_URL=http://<DEX-HOST>:8765`, and launch the script.
See `MCP_SERVER.md` for both configs.

## Click to Prompt
In the DEX UI, open the AI Toolkit view, enter an Asset ID, and click "Generate Prompt". Copy the prompt and paste it to your AI to get placement instructions for your project.

## Manifest & Instructions
Each asset pack can include:
- `manifest.json` — machine-readable metadata
- `INSTRUCTIONS.md` — human-readable placement/import instructions

These are referenced by the "Click to Prompt" feature to enrich AI prompts.

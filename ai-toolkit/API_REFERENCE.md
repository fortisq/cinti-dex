# REST API Reference — Cinti DEX

Base URL: `http://<DEX-HOST>:8765`

- The DEX PC itself: `http://127.0.0.1:8765`
- Another PC: use the DEX's LAN IP or hostname, e.g. `http://192.168.1.20:8765`

The AI Toolkit view detects the address automatically (Connection → base URL).

Start server: `python DEX/server/app.py`

## Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| GET | `/health` | Health check + USB root |
| GET | `/api/network` | Host name, LAN IPs, detected base URLs, MCP endpoint/CLI paths |
| GET | `/api/assets` | List assets (query: category, source, search, limit, offset) |
| GET | `/api/assets/{id}` | Get one asset |
| GET | `/api/assets/path/{rel_path}` | Get asset by USB-relative path |
| GET | `/api/file/{rel_path}` | Download/preview the actual asset file |
| GET | `/api/members` | Search files INSIDE packs (query: search, source, category, limit, offset) |
| GET | `/api/index/status` | Pack-content index statistics |
| POST | `/api/index/archives` | Build/refresh the pack-content index |
| GET | `/api/zip/list` | List a zip's contents |
| GET | `/api/zip/file` | Stream one file from a zip |
| GET | `/api/zip/uasset` | Inspect a UE .uasset inside a zip |
| GET | `/api/unitypackage/list` | List a Unity package |
| GET | `/api/rar/list` | List a RAR's contents |
| PATCH | `/api/assets/{id}` | Update asset metadata |
| DELETE | `/api/assets/{id}` | Remove asset from catalog |
| POST | `/api/assets/manual` | Manually add an asset (JSON body) |
| GET | `/api/categories` | List categories |
| GET | `/api/sources` | List sources |
| POST | `/api/scan` | Run a DEX scan |
| GET | `/api/scan/status` | Last scan summary |
| GET | `/api/prompt/{id}` | Generate AI prompt for one asset |
| POST | `/api/prompt/batch` | Generate AI prompt for multiple assets |
| POST | `/api/download/prepare` | Prepare a multi-file/pack download token |
| POST | `/api/download/selection` | Stream a zip for the selected files/packs/members |
| GET | `/api/download/{token}` | Download a prepared zip |
| GET | `/api/ai/mcp_server.py` | Download the stdio fallback MCP bridge |
| GET | `/api/ai/cli.py` | Download the remote-capable CLI |
| GET | `/api/mcp/status` | MCP availability, transport, endpoint, tool list |
| POST/GET/DELETE | `/mcp` | MCP Streamable HTTP endpoint (use in OpenCode/Claude/Cursor) |

## Example

```
GET /api/assets?search=forest&category=3d
GET /api/members?search=tree&limit=50
```

# Cinti DEX

DEX does two things on your own PC:

1. **Asset catalog.** It scans your folders of models, textures, sounds and music and makes them searchable, for you and for AI tools (REST API, command line, MCP server).
2. **Studio.** You talk with an AI director about a game. Together you fill in a game template, you approve it once, and DEX has the game written, built, tested and filmed. Bevy (Rust) is the furthest along; there are adapters for Godot, Unity and Unreal.

> **This repository holds the program only.** There are no assets, no API keys and no finished games in it. You bring your own library, keys and engines.

It is a personal project that grew on one Windows PC. Expect rough edges.

## What you need

- Windows 10/11 or Windows Server
- Python 3.12
- For building games: the engine you want. For Bevy that is Rust (`rustup`) with the Visual Studio C++ build tools.
- For the Studio: an API key of an AI provider, or a signed-in Claude Code command line
- Optional: Blender 4.5 (prepares models), ffmpeg (films)

## Set up

DEX looks for your library **beside** its own folder, so put it like this:

```text
D:\
  DEX\            this repository
  Assets\         your own folders of assets
  FreeAssets\
  Synty\  Humble\  ...
```

The folder names it scans are in `ASSET_FOLDERS` in `server/config.py`; add your own there. If the library is somewhere else, set `DEX_USB_ROOT` to the folder that contains it.

```powershell
git clone https://github.com/fortisq/cinti-dex D:\DEX
cd D:\DEX
pip install -r requirements.txt
.\start.bat
```

Then open <http://127.0.0.1:8765/>:

1. **Scan** your library. An empty catalog is normal before that.
2. Open **Studio**, then its settings, and enter your own API key. On Windows it is stored encrypted for your user account, in `db/`, which git ignores.
3. Choose the models for each role. Calls to paid providers cost you money; set your budget there first.

## Settings

| Variable | What for | Default |
| --- | --- | --- |
| `DEX_USB_ROOT` | folder that contains your asset folders | the parent of the DEX folder |
| `DEX_HOST` | address DEX listens on | `127.0.0.1`, this PC only |
| `DEX_PROJECTS_ROOT` | where games are made | `projects/` |
| `DEX_SYSTEMS_ROOT` | shelf of ready-made game systems | `systems/` |
| `DEX_GAME_READY_ROOT` | finished models, see `tools/` | `GameReady` in your library |
| `DEX_ARCHIVE_ROOT` | games you put away | `DEX-Archive` in your library |

**DEX has no login.** Whoever can reach it can use your stored keys. Leave it on `127.0.0.1` unless you trust everybody in the network.

## Not included, and how to get it

| What | How |
| --- | --- |
| Models, textures, sounds, music | your own library. `server/sound_data.py` and the sound banks name the packs DEX knows how to use; without them a game is quieter |
| Game development skills for the AI | clone [awesome-gamedev-agent-skills](https://github.com/gamedev-skills/awesome-gamedev-agent-skills) (Apache-2.0) into `vendor/` |
| Trees, people, vehicles | make them with the scripts in `tools/`; each folder says what it needs |
| Pictures and pieces of the card and board tables | `tools/table/`, see `packages/table/assets/README.md`. Needed before you put `packages/table` on the shelf |
| Fire and smoke films | `server/bevy_films/simulate.py`, then `make_films.py` |
| Picture comparison models (optional) | `u2netp.onnx` and a CLIP vision model in `server/models/`; DEX works without them |

To put a system on the shelf: `python server/systems_shelf.py add packages/ways`

## Read more

- `docs/HOST_API.md`: what a Bevy game made by DEX can call
- `docs/SYSTEMS_SHELF.md`: ready-made systems, and how to add yours
- `docs/GAME_SYSTEMS.md`: which systems a game can have and what is missing
- `ai-toolkit/`: REST API, command line and MCP server

## Rights

DEX is under the MIT licence, see `LICENSE`.

You are responsible for the licences of the assets you use and for the games you publish. Parts by others keep their licence beside them: the dialogue system for Godot (`server/godot_templates/dialogue/`) and the selection and save systems for Unity (`server/unity_templates/`), all MIT.

# overte-mcp

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Python 3.12+](https://img.shields.io/badge/python-3.12+-blue.svg)](https://www.python.org/downloads/)
[![Status: beta, core tools verified live](https://img.shields.io/badge/status-beta%2C%20verified%20live-brightgreen.svg)](#what-you-can-do)

## What this wraps

An MCP server for **[Overte](https://overte.org)**, the open-source social-VR
platform — a C++ desktop client ("Interface") + domain-server + entity-server,
descended from High Fidelity's codebase. **Not the same thing as current
"Vircadia"** — see [docs/WRAPPEE.md](docs/WRAPPEE.md) for the full
disambiguation and official links (site, docs, community). Complements the
fleet's other virtual-world servers: `resonite-mcp`, `vrchat-mcp`,
`godot-mcp`, `unity3d-mcp`, `gazebo-mcp`.

Plus a companion React web dashboard.

## Local sandbox or join a domain

Two ways to be in a world — the dashboard keeps them separate on purpose:

- **Local sandbox** (default): your own `domain-server` on this machine
  (`localhost:40100`). Private, free, and the only setup where the dashboard's
  Start/Stop buttons can launch things for you.
- **Join a domain**: point the dashboard's **Watching** switcher at someone
  else's domain-server (host + admin port) to monitor it, and join it in
  Interface with *Connect to Domain…*. You get admin/scripting power there only
  if they gave you credentials.

One rule for both: spawning, injecting, and animating always act through the
**bridge**, which lives in whatever domain your assignment-client or Interface
joined. The Watching switcher changes which domain you *look at*; your spawns
land where you *stand*. To flip it around — host a domain others can join,
gate it to specific people, and send `hifi://` invites — see
[docs/ONBOARDING.md](docs/ONBOARDING.md) ("Hosting a domain others can join")
and the Help Hub in the dashboard.

## What You Can Do

**How it runs**: Overte (domain-server + assignment-client, optionally Interface) is a
separate application you install yourself, never bundled. Entity work runs through a
bridge script inside Overte's script engine. Since 2026-10-31 the bridge runs **headless**
as a domain persistent script on an assignment-client: no GUI, no logged-in user
(`overte_bridge_install` sets it up). Loading it in the desktop Interface client still
works when you want to watch. See [docs/ONBOARDING.md](docs/ONBOARDING.md).

| Direction | Artifacts | Notes |
|-----------|-----------|-------|
| **Hands-in** | Entity properties (position, scale, type), JS behavior scripts, GLB/FBX/OBJ model URLs | Via MCP tool calls or the dashboard's Entities/Scripting pages |
| **Hands-out** | Live domain-server telemetry, spawned in-world entities, animated/scripted entities | Real result or an error saying why (`bridge_not_connected`, `domain_unreachable`, ...); no simulated mode |

**Tools** - **29 MCP tools**. Per-row status says what was verified live and on which Overte version; the project is checked against 2026.10.1, the latest upstream tag on 2026-12-20 (the list is checked against the code by `tests/unit/test_docs_consistency.py`):

| Tool | Status |
|------|--------|
| `overte_domain_status` | **Verified live** 2026-07-30 against 2026.04.1 (headless run on 2026.10.1 also passed): domain-server `/nodes.json` + `/settings.json` on port `40100` |
| `overte_bridge_status` / `overte_bridge_install` | Bridge mode (agent/interface) and headless install as a persistent script. **Verified live** 2026-12-04 |
| `overte_entity_spawn` | **Verified live**: in-world entity spawning via WebSocket bridge. `permanent=True` sets `lifetime=-1` explicitly; script-created entities already default to `lifetime=-1` in Overte 2026.04.1 and 2026.10.1 (verified live 2026-12-04), so they persist either way |
| `overte_script_inject` | **Verified live**: in-world JS behavior injection; `server=True` attaches a server script |
| `overte_entity_update` / `overte_entity_delete` / `overte_entity_animate` | Live-only entity lifecycle (move/resize, delete, spin/bob/bounce). Update and delete **verified live** 2026-12-04; animate is not covered by the live e2e |
| `overte_nearby_entities` / `overte_fixture_spawn` | Live world search + gripper test fixtures (box/cup/ball/table/chair). Nearby **verified live** 2026-12-04; fixture spawn with a position has not been run live |
| `overte_project_save` | **Unreleased.** Saves an area of the live world as a project file (also: "Select area" on the World Map). Unit and bridge-harness tested only; **not live**. Saved projects cannot be spawned yet |
| `overte_library_list` / `overte_library_get` / `overte_library_delete` / `overte_location_save` | **Unreleased.** Saved locations in `~/.xr-library` (format shared with xrcraft). Files only, needs no Overte. Projects can be listed, read and deleted, not yet spawned |
| `overte_places_browse` | **Unreleased.** Public places online now, from Overte's live directory. Read against the real directory 2026-12-24; joining a place from it is not verified |
| `overte_props_list` / `overte_prop_spawn` | **New in 0.4.0.** 27 ready-made props in 8 categories. Unit and bridge-harness tested only; **not live**, not verified on any Overte version (see STATUS.md) |
| `overte_zone_spawn` / `overte_scene_import` | Skybox/sun/haze zones; whole scenes in one call. **Verified live** 2026-12-05 |
| `overte_content_backups` / `overte_content_backup_create` / `overte_content_backup_restore` / `overte_content_backup_delete` | Domain-server content archives. **Verified live** 2026-12-05 |
| `overte_domain_permissions` / `overte_domain_permissions_set` | Standard-rank permissions with read-back. **Verified live** 2026-12-05 |
| `overte_script_status` | Server script run state (needs an Interface bridge). **Verified live** 2026-12-05 |
| `overte_sampling_assist` | Multi-step planning by a local LLM (Ollama, LM Studio, vLLM) through the backend `/api/llm` proxy. Not verified against a real LLM |
| `overte_shutdown` | Orderly self-termination (`confirm=True`) + `POST /api/shutdown`. Not verified live |

**Dashboard pages**:

| Page | Route | Features |
|------|-------|----------|
| Dashboard | `/` | Domain status, node list, settings viewer |
| Avatars | `/avatars` | Connected avatar-mixer/agent nodes |
| Entities | `/entities` | Spawn form + entity explorer |
| Scripting | `/scripting` | JS code editor + script injection |
| Chat | `/chat` | Skill-first LLM chat with 4 personalities |
| Settings | `/settings` | Backend health + LLM provider detection |
| Tools | `/tools` | Dynamic tool discovery + search |
| Skills | `/skills` | Skill content viewer (markdown) |
| Logs | `/logs` | Ring-buffer log viewer with level filter |
| Inbox | `/inbox` | Server events needing attention (search/filter/sort/paginate) |
| World Map | `/map` | Top-down live view, Y slice, select and nudge entities (controller pad + keys), duplicate/delete, prop palette |
| Locations | `/locations` | Saved places: add, edit, delete, copy, hop in. Discover: public places online now, from Overte's directory |
| Models | `/models` | Model depot: upload, list, spawn |
| Textures | `/textures` | Texture depot |
| Backups | `/backups` | Local depot zip backups and restore (domain content backups are MCP tools) |
| Help | `/help` | Get Overte, domain setup, hosting + invites, World Building (map, props, tools), JS API reference |

## Building a world in 5 minutes

1. Install Overte 2026.10.1 (domain-server and assignment-client; see Help, "Get Overte"), start both, then `./start.ps1`.
2. On the Dashboard, follow the first-run checklist: click **Install bridge** and wait for the domain to restart until "Bridge connected" turns green.
3. Open **World Map** (`/map`). Pick a prop in the palette, click the map to drop it. Select it and move it with the controller pad or keys (W/A/S/D or arrows, R/F up/down, Q/E rotate, Esc disarms the palette).

Agents do the same with `overte_props_list` and `overte_prop_spawn`.

## Quick Install

### Claude Desktop (`.mcpb`) — Claude-only one-liner
```powershell
irm https://github.com/sandraschi/overte-mcp/releases/latest/download/install.ps1 | iex
```
One command: downloads the latest `.mcpb`, installs Python/`uv` if missing, and registers the bundle. Claude Desktop only.

Other clients (Cursor / VS Code / Codex / Opencode) — no bundle needed:
```json
{
  "mcpServers": {
    "overte-mcp": {
      "command": "uvx",
      "args": ["--from", "git+https://github.com/sandraschi/overte-mcp.git", "overte-mcp"]
    }
  }
}
```

From source: `just mcpb-pack` → `dist/overte-mcp.mcpb`, then drag the `.mcpb` into Claude Desktop. Full install paths: [INSTALL.md](INSTALL.md).

### Full stack (dashboard + bridge)
```powershell
./start.ps1
```
Syncs deps, starts FastAPI backend (`11110`) and Vite dashboard (`11111`),
opens the browser. Then start Overte `domain-server.exe` and
`assignment-client.exe -n 9`, and run `overte_bridge_install` once. Or let
`just e2e-headless` do it all and report pass/fail. See
[docs/ONBOARDING.md](docs/ONBOARDING.md).

## Example Prompts

- "What's the status of my Overte domain?"
- "Spawn a permanent box entity at the origin"
- "Attach the dance script to that entity"

## Lint / test
```powershell
just lint      # pyright + Ruff + Biome
just test      # unit + e2e
just mcpb-pack # validate + pack Claude Desktop bundle
just release   # mcpb + NSIS installer + GitHub release (Windows; see docs/DEVELOPMENT.md)
```

## Documentation
- [docs/WRAPPEE.md](docs/WRAPPEE.md) — what Overte is, disambiguation from Vircadia, official links
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — data flow, ports, WebSocket bridge
- [INSTALL.md](INSTALL.md) — Overte setup, MCPB, Claude Desktop config
- [STATUS.md](STATUS.md) — current verification status, remaining work
- [ASSESSMENT.md](ASSESSMENT.md) — fleet audit findings and improvement plan
- [PROJECT_PAGE.md](PROJECT_PAGE.md) — roadmap and task tracker
- [CHANGELOG.md](CHANGELOG.md) — release notes
- [docs/ONBOARDING.md](docs/ONBOARDING.md) — first-time Overte + bridge setup
- [docs/CONFIGURATION.md](docs/CONFIGURATION.md) — env vars, ports
- [docs/DEVELOPMENT.md](docs/DEVELOPMENT.md) — dev setup, contributing
- [docs/TOOLS.md](docs/TOOLS.md) — full MCP tool reference
- [docs/TROUBLESHOOTING.md](docs/TROUBLESHOOTING.md) — common issues
- [llms.txt](llms.txt) / [llms-full.txt](llms-full.txt) — LLM index + full corpus
- [mcpb/README.md](mcpb/README.md) — Claude Desktop bundle layout

## Requirements
- Python 3.12+ with `uv`
- [Bun](https://bun.sh) (webapp + Biome)
- [Overte Client + Server](https://overte.org/downloads.html) installed separately for live domain + bridge features

## License
MIT

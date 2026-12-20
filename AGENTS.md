# overte-mcp — Agent Navigation

Overte MCP server: domain-server admin + in-world entity/script ops via WebSocket bridge.

## Quick Reference

| Item | Value |
|------|-------|
| Backend port | 11110 |
| Frontend port | 11111 |
| Domain admin | 40100 (admin/admin) |
| GLB model URLs | `http://localhost:11110/models/Nekomimi-chan.glb` (character) / `.../contemporary-living-room.glb` (scene) |
| just serve | `./start.ps1` |
| just lint | `ruff + biome` |
| just test | `pytest -q` |

## Key Files

| File | Purpose |
|------|---------|
| `src/overte_mcp/server.py` | FastMCP stdio + dual-transport proxy |
| `src/overte_mcp/http_server.py` | FastAPI REST + WS bridge hub |
| `src/overte_mcp/tools/domain.py` | Domain status (live :40100) |
| `src/overte_mcp/tools/entities.py` | Entity spawn/update/delete/animate/nearby/fixture (live bridge only, error when not connected) |
| `src/overte_mcp/tools/scripting.py` | Script inject (live bridge only) |
| `scripts/overte-mcp-bridge.js` | In-world WS client; runs headless as a domain persistent script (agent mode) or inside Interface |
| `scripts/vrm_to_glb_converter.py` | Blender VRM->GLB pipeline (preserves textures) |
| `scripts/ply_to_glb.py` | Blender headless PLY->GLB (3DGS addon) |
| `scripts/parse_ngsp.py` | NGSP v2 binary format parser (Marble SPZ) |
| `scripts/splat_to_glb_converter.py` | Python SPZ/PLY->mesh converter + `load_ply_to_splats()` |
| `models/README.md` | Model depot documentation |
| `webapp/src/pages/` | 10 pages: Dashboard, Avatars, Entities, Scripting, Help, Chat, Settings, Tools, Skills, Logs |

## Tool Patterns

- Tool responses are live results or `status: "error"` with a `source` naming the failure (bridge_not_connected, domain_unreachable, backend_unreachable). There is no simulated mode since 2026-10-31.
- Entity spawn accepts `permanent=True`, which sets `lifetime=-1` explicitly; script-created entities already default to -1 in Overte 2026.04.1 and 2026.10.1, so they persist either way
- VRM files NOT supported as Overte Model entities — use FBX or glTF

## Repo rules

- Line endings: LF only (`.gitattributes` enforces `eol=lf`; only `.bat`/`.cmd` are CRLF). Do not commit CRLF files.
- Single trunk: work on `main` only. No leftover agent branches or WIP branches; merge or delete before ending a session.
- No separate `TODO.md`: open work lives in the "Remaining" section of `STATUS.md`.
- Never claim "verified" without a run against real Overte; record the run in `STATUS.md`.

# Latest release notes

## [0.5.0] - 2026-12-29 - Locations, projects, FastMCP 4; desktop app stops its backend on exit

### Changed
- FastMCP pin `>=4.2,<5` (was `>=3.4.4,<4`); the MCP SDK moves from 1.x to 2.x with it.
- `overte_sampling_assist` plans through the backend's local LLM proxy (`/api/llm/chat`)
  instead of `ctx.sample`, which FastMCP 4 removed (MCP SEP-2577). New optional `provider`
  and `model` parameters, with `OVERTE_MCP_PLAN_PROVIDER` / `OVERTE_MCP_PLAN_MODEL` as
  defaults. Returns `{plan, llm_used, provider, model}` (`sampling_used` is gone). With no
  backend, provider or chat model it fails with the reason; the canned three-step plan it
  used to fall back to is removed.

### Added
- Locations page (`/locations`): saved places with add, edit, delete, copy and hop in, and a
  Discover tab with the public places online now from Overte's own directory. Hopping in
  through a `hifi://` link has **not been tried with a real client** yet.
- Shared library `~/.xr-library` (`library.py`, format version 1), with cases for xrcraft in
  `tests/fixtures/xr-library`. Project files are validated and listed; spawning them follows.
- MCP tools `overte_library_list`, `overte_library_get`, `overte_library_delete`,
  `overte_location_save`, `overte_places_browse`.
- Save an area as a project: "Select area" on the World Map, a Projects page, and the MCP tool
  `overte_project_save` (29 tools now). Tested against the bridge test double only, **not yet on a
  real domain**. Spawning a saved project is not built.
- Bridge 2.4.0: `read_entities` returns full properties in pages, and `find_nearby` takes
  `full_detail`, which also finds small things far away. Restart the assignment-client to load it.
- `just project-spikes`: answers, in a real domain, how parented copies move and delete.
- Hillside house (`models/hillside-house/`): a furnished mid-century house over a stream, 24
  entities, about 340,000 triangles, 30 MB, with collision, fire, lamps, sky and sun.
  `just house-spawn` / `just house-remove`, or `overte_scene_import` with its `scene.json`.
  **Not yet seen in a real Overte client**; checked in a separate viewer and against the
  bridge test double.
- `just release` / `release-dry` / `release-build`: mcpb bundle, Tauri NSIS installer and
  GitHub release in one run, with a sidecar smoke gate.

### Fixed
- Desktop app: closing the window left the backend running and port 11110 taken, so the next
  start met a stale server. The app stopped only the launcher half of the packaged backend;
  it now stops the whole process tree on exit (BUG-136). **0.4.1 and 0.4.0 have this defect.**
- Installer: registering in AI tools no longer overwrites an `overte-mcp` entry that points
  somewhere else (a source checkout, a `.mcpb`), and uninstalling no longer removes it.
- Bridge 2.3.0: changing or deleting an entity the headless bridge had not received did
  nothing and still answered success, so small things far from the origin were never deleted.
  It now looks where it placed or last saw the entity, checks after deleting, and answers
  `not_found` or `not_deleted` otherwise. Verified live on Overte 2026.10.1 through XRCraft,
  which ships the same script.
- Dashboard: a CSS reset switched off every Tailwind padding and margin class, so text sat
  against the edges on all pages.
- Dashboard: "Copy invite link" used the admin page's port (40100), which guests cannot join on.
  The link now has no port, so clients use the default 40102.
- The packaged backend (and so the desktop app) served an empty prop catalogue and had no
  packaged bridge script.
- `/api/health` and the Settings page reported 23 tools; there are 29.

### Not verified
- The installer was not installed on a clean machine. The app built from this source was
  started from the build folder: its backend answered `/api/health`, and after closing the
  window no backend process and no listener on port 11110 remained.
- Locations hop-in, project saving and the hillside house are untried on a real Overte
  domain or client, as marked above.
- The app still shares port 11110 with a dev backend and stops whatever listens there when
  it starts.

Full history: `CHANGELOG.md`.

# Changelog

All notable changes to this project will be documented in this file. The format is based on [Keep a Changelog](https://keepachangelog.com/en/latest/), and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0/).

---

## [Unreleased]

### Changed
- FastMCP pin `>=4.2,<5` (was `>=3.4.4,<4`); the MCP SDK moves from 1.x to 2.x with it.
- `overte_sampling_assist` plans through the backend's local LLM proxy (`/api/llm/chat`)
  instead of `ctx.sample`, which FastMCP 4 removed (MCP SEP-2577). New optional `provider`
  and `model` parameters, with `OVERTE_MCP_PLAN_PROVIDER` / `OVERTE_MCP_PLAN_MODEL` as
  defaults. Returns `{plan, llm_used, provider, model}` (`sampling_used` is gone). With no
  backend, provider or chat model it fails with the reason; the canned three-step plan it
  used to fall back to is removed.

### Added
- `just release` / `release-dry` / `release-build` (`scripts/release.ps1`): mcpb bundle,
  Tauri NSIS installer and GitHub release in one run, with a sidecar smoke gate. Points
  `server.json` at the new bundle before the tag, because the tag publishes it to the MCP
  registry. Uploads `overte-mcp.mcpb` and `install.ps1` too, for the README one-liner.

### Fixed
- Bridge 2.3.0: changing or deleting an entity the headless bridge had not received did
  nothing and still answered success, so small things far from the origin were never deleted.
  It now looks where it placed or last saw the entity, checks after deleting, and answers
  `not_found` or `not_deleted` otherwise. Verified live on Overte 2026.10.1 through XRCraft,
  which ships the same script.
- The PyInstaller sidecar (and so the NSIS app) served an empty prop catalogue and had no
  packaged bridge script: `overte-mcp-backend.spec` now ships `data/props`, `data/scripts`
  and the bridge as `overte_mcp/_data`, like the wheel.

## [0.4.1] - 2026-12-22 - Desktop app starts again; bundle carries its dependencies

### Fixed
- Desktop app (NSIS installer): the app ended itself within seconds of every start, with no
  window and no log. At startup it killed processes by its own image name
  (`overte_mcp-native`) to clear stale instances, and so killed itself. The kill now leaves
  out the running app's own process. **The 0.4.0 installer has this defect; use 0.4.1.**
- Desktop app: the backend's output is now written to `backend-spawn.log` in the app's log
  folder. It was piped and never read, so it was lost, and a full pipe could have stalled
  the backend.
- mcpb bundle: 0.4.0 shipped with no dependencies and only started where they were already
  installed. The bundle now runs through `uv run` with its own runtime `pyproject.toml`.

### Changed
- Build: `native/build.ps1` and `scripts/release.ps1` no longer stop under Windows
  PowerShell 5.1 when a build tool writes to stderr; the bundle hash is computed with .NET.

### Not verified
- The installer was not installed on a clean machine. The built app was started from the
  build folder and its backend answered `/api/health`.

## [0.4.0] - 2026-12-20 - World map, entity controller, prop catalogue, docs refresh

### Added
- Prop catalogue: `data/props/catalogue.json` (27 props in 8 categories), validated by
  `props.py` (parts with type, offset, dimensions, yaw/pitch/roll, color, extra
  properties, scripts; unknown fields and reserved keys rejected; a bad entry is
  reported by id and does not hide the others).
- REST `GET /api/overte/props`, `POST /api/overte/props/spawn` (rolls back earlier parts
  when a part fails; `permanent=False` gives a 1 hour lifetime) and
  `GET /api/overte/scripts/{name}/raw`.
- MCP tools `overte_props_list` and `overte_prop_spawn` (23 tools now).
- Bridge 2.2.0: `find_nearby` returns each entity's rotation.
- Dashboard World Map (`/map`): top-down SVG view with true footprints, Y slice, 3 s
  polling with pause, selection, controller pad and keys (W/A/S/D or arrows, R/F, Q/E,
  Esc), step sizes 0.05 to 5 m, duplicate, delete with confirm, prop palette. On a 503 the
  last drawing stays, greyed, with the reason.
- Dashboard first-run checklist: domain reachable, bridge installed, bridge connected,
  first entity.
- Help: "Get Overte", "World Building" tab (map and controller keys, prop catalogue and
  part schema, v0.3.0 tools). `/help#get-overte` and `/help#world-building` deep links.
- Node Playwright smokes `scripts/map-smoke.mjs` and `scripts/dashboard-smoke.mjs`;
  `just smoke`.
- `tests/unit/test_docs_consistency.py`: README tool count, tool names in docs, version
  agreement.
- `GET /api/overte/bridge` (and `overte_bridge_status`) reports `installed`: true/false
  from the domain's persistent scripts, null when the domain admin API cannot be read
  (cached 10 s, at most 2.5 s per lookup, cleared by install/uninstall).
  The checklist uses it (true done, false todo with Install, null/absent unknown).
- The wheel ships the prop catalogue, the script depot and the bridge script as
  `overte_mcp/_data`, so uvx/pip installs work without the repo; a checkout still uses
  `data/`. Script writes on the packaged copy return 409.

### Changed
- README, TOOLS, ARCHITECTURE, ONBOARDING, llms.txt, llms-full.txt and the overte-user
  skill brought up to date (23 tools, Overte 2026.10.1, World Map, props).
- Version 0.4.0 in pyproject, mcpb manifest and pyproject, server.json, glama.json,
  `overte_mcp.__version__` (was stuck at 0.2.0) and the native wrapper.
- Prop spawn rejects NaN/Infinity in `position`, `yaw`, `color` (422); catalogue part
  dimensions must be finite and > 0, offsets and angles finite.
- `/api/health`, `/api/v1/diagnostics` and `/api/capabilities` report the package version
  (they said 0.2.2).
- Dashboard pages load on demand (route-level code splitting).

### Fixed
- Content restore no longer trusts the reply to `/api/backups/recover/<id>`: the domain-server
  can drop it while restoring. A dropped reply is tolerated, and success is confirmed by
  `installed_content` (filename and a newer install time); otherwise 502. The restore response
  now carries `installed_content`. Ported from xrcraft.
- Catalogue `ramp` description no longer claims parts only rotate about the vertical axis.
- Map Duplicate copies all fetched properties (shape, text, light, particle fields, scripts) and respects the Permanent toggle; rotate buttons and Q/E are disabled for entities without a known rotation.
- `spinning-pedestal` spins through server-side `angularVelocity` instead of a per-frame entity script; Text props use `backgroundColor` (the loader rejects `color` on Text parts); `spawn-pad` no longer overrides the request name.
- REST `/api/tools`, `/api/capabilities` and `/api/v1/diagnostics` list all 23 tools.
- `round-table` leg and `text-sign` post now meet the part above them (were 1 cm and 10 cm
  short).
- Checklist: no flash before the first answers; "overte-mcp backend not reachable" when
  the backend itself is down, "No domain server answered" only for an HTTP error.
- World Map: focusing and blurring a centre field no longer recentres the map; Duplicate
  skips `local*`, certificate/marketplace fields, `actionData`, `scriptTimestamp`,
  `parentJointIndex` and `userDataChanged`; rotating renormalises the quaternion.
- Docs: removed the claim that spawned entities are temporary by default.
- Local backup restore (`POST /api/overte/backups/{name}/restore`) refuses the whole archive
  with 400 if any member would land outside its depot (`scripts/../..`, absolute paths);
  nothing is written. Gitignored `data/scripts/_e2e-*` files are left out of the wheel.

### Not verified live
- Every catalogue prop on Overte 2026.10.1 (especially ParticleEffect, Web, Light parts
  with pitch, Torus orientation), rotation read-back from a real agent, and the map
  against a real domain. Tested in a Linux container against fakes only.

## [0.3.0] - 2026-12-05 - World building, content backups, permissions, two bridges

### Added
- `overte_zone_spawn`: Zone with skybox (panorama/cube map/color), sun, ambient, haze.
- `overte_scene_import`: many entities in one call, parents first, id/parentID remapped,
  Overte export JSON or URL; partial failures list what was created.
- Domain content backups via the domain-server's `/api/backups`: list, create, restore
  (confirm required), delete.
- Standard-rank permissions read/set with read-back (`overte_domain_permissions*`).
- `overte_script_status` and `overte_script_inject(server=True)` for server entity
  scripts; depot example `server-heartbeat.js`.
- Nearby search filters `entity_type` and `name_contains`.
- Bridge hub (`bridge_hub.py`): agent and Interface bridges side by side, routing by
  action; persisted handshake token in the served bridge script.
- `world_routes.py` router and `domain_admin.py` helpers (write-then-read-back), so
  `http_server.py` stops growing. `scripts/sync_glama_tools.py` regenerates glama.json
  from the live tools/list (21 tools).

### Found live (Overte 2026.10.1)
- `Entities.getServerScriptStatus` crashes assignment-client agents (no
  `EntityScriptClient`). Status is now Interface-only and refused up front headless.
- Bridge refused children placed only by `localPosition` in agent mode; fixed.

### Verified
- `just e2e-headless` 40/40 against Overte 2026.10.1 on Goliath; unit tests 41;
  bridge protocol harness 14/14.

## [0.2.2] - 2026-11-01 - Headless bridge, no simulated success

### Assfix 2026-10-31 p2 (fix-all remaining: self-assessed SOTA 23 -> 95)
- Backend LLM proxy: GET /api/llm/discover|providers|models|onboarding, POST /api/llm/chat|/api/llm/chat/stream (SSE byte-relay), server-side GPU detect; versions 0.2.1; 8 proxy tests.
- Frontend via proxy only: Zustand store/llm.ts (keys llm_provider/llm_model), chat/settings/scripting rewritten, apiUrl() same-host (LAN/Tailscale tabs work), under-hero LLM opportunity cue (data-testid onboarding-cue).
- Inbox page (/inbox): search/filter/sort/paginate/count over /api/logs + route + nav.
- E2E: free port 11981 (was sdr-mcp collision), identity-pinned health wait, sys.executable spawn (no orphans), DEVNULL stdio (no PIPE deadlock); full suite 29 passed.
- Tool-sync: glama.json 12 tools v0.2.1, skills + docs/TOOLS + llms-full de-simulated (no more D:/ paths).
- Gates: pyright dep + 0 errors, CI format/pyright/tsc/biome-ci, just fmt/gates-green/cua-*-test, pre-commit + biome hook + gitattributes + CLAUDE.md + windsurfrules.
- Error handling: shared _error_response + logger.exception; fonts P4 sweep (zero text-xs/slate-400 outside pre, tsc+biome clean).
- Packaging: fleet mcpb-pack shim (rm vendored), Claude one-liner + uvx configs, NOREG mcp-clients register/unregister + vendoring, tauri 0.2.1.
- CUA drivers: real scripts/cua-webapp-test.py (PASS) + scripts/cua-smoke.py (honest SKIP exit 2, no installer built).
- Hardening: uvicorn loopback default (was 0.0.0.0), MCPB audit warned/BROKEN 0.
- Deferred: Playwright browser nav (manual until wired), pre-existing ignored *.bak dross on disk.

### Assfix 2026-10-31 (SOTA 0 -> 23 self-assessed)
- Fixed CRITICAL MCPB NONSPEC ${PWD} -> ${__dirname} and SIDECAR run_server.py -> python -m overte_mcp (mcpb/manifest.json).
- Added overte_shutdown MCP tool (confirm-gated) + POST /api/shutdown + GET /api/capabilities.
- Fixed /mcp double-prefix (http_app(path="/")) + composed FastMCP lifespan (BUG-008/038).
- Added .pre-commit-config.yaml, scripts/pre-commit-biome.ps1, .gitattributes, CLAUDE.md, .windsurfrules.
- webapp/package.json: added @tauri-apps/api, biome:ci + check scripts.
- pyproject.toml: added T20 + per-file-ignores; ruff format applied (4 files).
### Assfix 2026-11-01 p3 (docs + hero usability)

- Dashboard hero: kicker (what this is), what Overte is, 3-step quickstart with links; hero action row (domain toggle, Interface toggle, Install bridge); every not-running report now ships its fix (domain banner start/download, card download link, entities bridge install).
- Domain switcher: Local sandbox vs Join a domain presets + localStorage, explainer of watch-vs-act split; Copy invite link button (`hifi://`).
- Docs: Help Hub hosting panel (host/join/gate/invite with official Overte doc links), ONBOARDING hosting + Steve walkthrough, README local-vs-join + one-liner/uvx, STATUS v0.2.1 refresh, llms.txt/llms-full/ARCHITECTURE/CONFIGURATION/mcpb-README de-simulated and de-hardcoded.
- Deferred (no fix this run) in p1 below: backend LLM proxy, Inbox page, e2e failures, glama list, fonts, skill drift — **all fixed in p2/p3 above**.

### Added
- Headless bridge: `scripts/overte-mcp-bridge.js` v2.0.0 runs as a domain persistent
  script on an assignment-client (agent mode, no GUI) as well as in Interface. Sends a
  `hello` (mode, version, can_rez), waits for the entity server, keeps a standing
  `EntityViewer` query and re-queries before searches and reads, adds a `ping` action
  and error `code`s (`position_required`, `cannot_rez`, `not_found`, `no_avatar`).
- `GET /bridge/overte-mcp-bridge.js` serves the bridge with its WebSocket URL rewritten
  to the serving host. `data/scripts/overte-mcp-bridge.js` is now a stub that includes it.
- `GET /api/overte/bridge`, `POST /api/overte/bridge/install`, `POST
  /api/overte/bridge/uninstall`; MCP tools `overte_bridge_status`, `overte_bridge_install`.
  Admin credentials from `OVERTE_ADMIN_USER` / `OVERTE_ADMIN_PASSWORD` (default
  admin/admin), script URL override `OVERTE_BRIDGE_PUBLIC_URL`.
- `scripts/headless_e2e.py` (`just e2e-headless`): live end-to-end check against a real
  domain with no GUI, including persistence across a domain restart; JSON report.
- `tests/bridge_harness/` (`just test-bridge-protocol`): the real bridge script under Node
  in a fake agent engine, driven through the REST API. 14 checks.
- `tests/unit/test_bridge.py`.

### Changed
- **Removed every simulated-success path.** No bridge: 503 `bridge_not_connected` (REST)
  or `success: false` (MCP). No domain-server: 502 `domain_unreachable`. Previously
  spawn, inject, avatar and domain status returned `status: "success"` with invented
  entities/nodes. Dashboard and entities page updated accordingly.
- Fixtures in agent mode require a position (400 `position_required`).
- Docs: ARCHITECTURE, TOOLS, ONBOARDING, TROUBLESHOOTING, DEVELOPMENT, README, both
  skills, STATUS, ASSESSMENT. "Headless Assignment Client bridge" removed from
  out-of-scope.

### Fixed
- MCP `overte_entity_spawn` silently dropped `parent_id`, `color`, `intensity`,
  `is_spotlight`, `falloff_radius` on the way to the backend.
- Bridge `get_entity` with a property filter that omitted `type` reported existing
  entities as not found (found by the protocol harness).
- `/api/overte/status` wrapped its own HTTP errors into a 500.

### Verification
- Linux VM: unit tests 16 passed, protocol harness 14/14, ruff clean, webapp `tsc --noEmit` clean.
- **Not yet run:** live `just e2e-headless` on Goliath (machine overloaded at the time),
  Windows `just test`, webapp Biome.

## [Unreleased] - 2026-09-03

### Added (overte-user skill; overte-admin refresh; skill endpoints deduplicated)
- New `overte-user` skill (`src/overte_mcp/skills/overte-user/SKILL.md`, registered as
  `skill://overte-user` in `server.py` and `/api/skill/overte-user` via `http_server.py`):
  task-oriented recipes (spawn+light a scene, animate, fixture-spawn, nearby search, cleanup)
  for building/testing content, as distinct from `overte-admin`'s reference-style tool/
  architecture inventory.
- `overte-admin` refreshed: was 3 tools (from an early stage of this repo), now documents all
  9 current MCP tools plus the REST-only model/texture/backup/scripts endpoints that have no
  MCP-tool equivalent. Corrected an inaccurate claim in the draft of this refresh itself:
  `overte_entity_spawn`/`overte_script_inject` still have a `"source": "simulated"` fallback
  when the WebSocket bridge is disconnected; only `overte_entity_update`/`_delete`/`_animate`/
  `overte_nearby_entities`/`overte_fixture_spawn` are live-only with no simulation.
- **Bug fixed while refreshing**: `/api/skills` and `/api/skill/overte-admin` in
  `http_server.py` had a *third*, independently-hardcoded copy of the skill content inline in
  Python (separate from `server.py`'s `skill://overte-admin` resource and the SKILL.md file
  itself) - it only listed 3 tools too, and would have silently drifted from the SKILL.md file
  again the next time either one was edited without editing the other two. Both endpoints now
  read straight from the SKILL.md files (one source of truth for all three surfaces: MCP
  resource, REST endpoint, and the file itself); `/api/skill/overte-admin` is now
  `/api/skill/{name}`, matching what the webapp's `skills.tsx` was already calling
  dynamically.
- **Verification**: offline only - imported both modified modules directly and called
  `list_skills()`/`get_skill()`/the two MCP resource functions, confirmed correct content and
  length from all four surfaces. Not tested through a running server or the webapp UI.

## [Unreleased] - 2026-09-02

### Added (model + texture depots, backup/restore, entities UI wiring)
- **Model depot**: `GET/POST /api/overte/models`, `GET/PUT/DELETE /api/overte/models/{name}`,
  binary upload (glb/gltf/fbx/obj), manifest.json metadata (description/category), static
  serve at `/models/{name}`. Supersedes the old passive `/models` static-only mount (no
  manifest, no CRUD) that predated this. One-time reconciliation back-fills manifest entries
  for the two GLBs that already existed on disk (Nekomimi-chan, the living-room scene) so
  they show up instead of the depot looking empty.
- **Texture depot**: same CRUD shape at `/api/overte/textures`, restricted to png/jpg/jpeg
  (the two formats apidocs.overte.org confirms; KTX unconfirmed, not allowed pending a real
  test). Static serve at `/textures/{name}`.
- **Backup/restore**: `POST /api/overte/backup` zips the scripts/models/textures depots +
  tracked-entities list into `data/backups/<timestamp>.zip`; `GET /api/overte/backups` lists
  them; `POST /api/overte/backups/{name}/restore` restores (overwrites matching files only,
  doesn't delete anything the backup doesn't mention). Live round-trip tested: uploaded a
  texture, backed up, deleted the texture, restored, confirmed it came back with its original
  metadata intact. Local to this server only - does not touch the Overte domain-server's own
  world persistence. `data/backups/` gitignored (regenerable, and can get large).
- **Webapp**: new Model Depot, Texture Depot, and Backups pages (upload/list/delete/copy-URL;
  texture page shows thumbnails). `entities.tsx` gained the delete/move/animate UI that was
  missing despite the backend already supporting it, plus a live "Nearby" search panel
  (queries the real world via `overte_nearby_entities`, not just this backend's own
  spawn-tracking memory like the existing entity list). Full spawn→move→animate→delete cycle
  browser-tested end to end, zero console errors, tsc/biome clean.
- No MCP tool wrappers added for models/textures/backups - matches the existing precedent
  that the scripts depot is also REST+webapp-only, no `@mcp.tool` equivalents.

### Added (capability exploration: shapes, particles, textures, real bounce)
- `extra_properties: dict | None` escape hatch on `EntitySpawnInput`/`EntityUpdateInput` -
  merged into the properties dict verbatim. Needed because Overte has far more entity
  properties (shape, particle emission, textures, ...) than are worth dedicated Pydantic
  fields for each.
- `get_entity` bridge command now accepts an optional custom `properties` list from the
  caller (`GET /api/overte/entity/{id}?properties=a,b,c` or `?properties=all`) instead of a
  fixed hardcoded set - needed to inspect `textures`/`shape`/particle fields.
- **Correction**: earlier claimed "Overte has no cylinder primitive" - wrong. Live-verified:
  `type="Shape"` entities support a `shape` property with Cylinder, Dodecahedron (also
  tested), and per Overte's documented enum also Cone/Icosahedron/Octahedron/Tetrahedron/
  Torus/etc. `FIXTURE_PRESETS`' comment corrected.
- **Verified live**: `textures` is a real, settable, persisting property on Model entities
  (tested on the spawned Nori A3 - wrote a JSON material-override string, read it back
  unchanged; visual effect unconfirmed since the guessed material-slot name almost certainly
  doesn't match the model's real ones). `ParticleEffect` entities work (spawned a flame-like
  emitter: `isEmitting`, `emitRate`, `color`, `alpha`, `particleRadius`,
  `emitAcceleration` all accepted and read back correctly) - fog/smoke/sparkle would use the
  same entity type with different presets, not yet built.
- `overte_entity_animate` gained a `bounce` mode: real drop-and-rebound physics (position as
  a closed-form function of elapsed time within the current bounce segment, energy loss via
  `damping` per landing) rather than `bob`'s constant-period sine wave. Verified numerically
  before running live (peak heights decay geometrically, settles instead of bouncing
  forever) and live-tested on a spawned ball fixture (59 ticks over 6s, no errors).

### Changed (color default)
- `EntitySpawnInput.color` and `FixtureSpawnInput.color` now default to white `[1,1,1]`
  instead of `None`/hardcoded per-part presets, applied uniformly - `overte_entity_update`'s
  `color` stays `None`-default deliberately (an update with no color shouldn't reset one).
  Live-verified: a freshly spawned box read back `color: {red:255, green:255, blue:255}`.
- `FIXTURE_PRESETS` dropped its hardcoded per-part colors (table/chair were brown, ball
  orange) now that color is a request-time parameter instead.

### Added (fixture spawner)
- `overte_fixture_spawn` + `POST /api/overte/fixture` — one-call preset test fixtures for
  gripper/manipulation testing: `box`, `cup`, `ball`, `table`, `chair`. Box/Sphere primitive
  approximations sized for realistic grip-testing dimensions - Overte has no cylinder
  primitive and this doesn't fabricate fake model URLs for objects no GLB actually exists
  for. `table`/`chair` spawn as several independent Box parts (not parented - static
  set-dressing that never needs to move as a unit). No bridge-script change needed - reuses
  the existing `spawn` command. Omit `position` to place it in front of the local user's
  current facing direction (reuses the same avatar-relative math added for `get_avatar`).
  Live-verified: spawned `cup` and `table` successfully.

### Added
- `GET /api/overte/avatar` + a matching `get_avatar` bridge command in
  `scripts/overte-mcp-bridge.js` — queries the local user's real `MyAvatar.position`/
  `orientation` via the WebSocket bridge. Same live/simulated labeling discipline as every
  other endpoint. Found the need for this live: `overte_entity_spawn` only ever accepted an
  absolute world coordinate, and the bridge's own dead "spawn in front of user if no position
  given" fallback could never trigger because the backend always fills in a concrete
  `{x,y,z}` default before forwarding to the bridge — spawned entities landed at literal
  (2,0,2)-style coordinates unrelated to wherever the user's avatar actually was (in this
  case, off by roughly 2000 units on every axis). No teleport/position-set tool yet — this is
  read-only.
- `overte_entity_spawn`'s `scale`/`dimensions` no longer default to a forced `[1,1,1]` box —
  found live: dimensions stretches/squishes a model to fit that exact bounding box, it is not
  a uniform scale multiplier, so the previous default silently deformed every non-cubic
  model. Now omitted unless explicitly requested, letting Overte size the entity from the
  model's own natural dimensions.
- Real move/delete/animate/search capability — the bridge previously only knew how to create
  entities, so every correction meant spawning another copy on top of the last one:
  - `overte_entity_update` (+ `update` bridge command, `Entities.editEntity`) — move, resize,
    re-parent, or toggle visibility/intensity/color on an existing entity
  - `overte_entity_delete` (+ `delete` bridge command, `Entities.deleteEntity`)
  - `overte_entity_animate` (+ reuses `update`) — server-driven spin/bob loop on an entity,
    same pattern as `norirobotics-mcp`'s Resonite wave-demo script; blocks for `duration_s`
  - `overte_nearby_entities` (+ `find_nearby` bridge command, `Entities.findEntities`) —
    queries the *live world*, unlike `GET /api/overte/entities` which only ever reflected
    this server's own in-memory spawn-tracking dict
  - `get_entity` bridge command + `GET /api/overte/entity/{id}` — read one entity's live
    properties (needed by `animate` to read a starting position/rotation before looping)
- Light entities: `overte_entity_spawn`/`overte_entity_update` gained `parent_id` (Overte's
  `parentID` — pass `"MyAvatar"` to attach to the local user, e.g. a headlight), `color`
  (0.0-1.0 RGB, converted to Overte's 0-255 byte range at the boundary), `intensity`,
  `is_spotlight`, `falloff_radius`. `type="Light"` was already a valid Overte entity type
  (undocumented here until now) — no bridge change needed, `Entities.addEntity`/`editEntity`
  already forward arbitrary properties through.
- `tool_count` in `/api/health` and `/api/v1/diagnostics`, and the tool lists in `/api/tools`
  and `/api/v1/diagnostics`, were hardcoded at 4/3 tools and already stale before this pass
  (missing `overte_sampling_assist`); updated to the real 8.

## [0.2.1] - 2026-07-30

### Added
- Entity persistence: `permanent` flag on `overte_entity_spawn` sets `lifetime: -1` for cross-restart persistence
- GLB model serving: Nekomimi-chan GLB (11.6 MB) with full armature + embedded textures at `/models/Nekomimi-chan.glb`
- VRM->GLB conversion pipeline: `scripts/vrm_to_glb_converter.py` (headless Blender 4.4)
- SOTA dashboard pages: Chat (skill-first, 4 personalities, provider detection), Settings (health KPIs, LLM probes), Tools (dynamic discovery, search), Skills (markdown rendering), Logs (level filter, auto-refresh)
- `AGENTS.md` — per-repo agent navigation map
- `.env.example` — documented env vars
- `scripts/bridge-stress-test.ps1` — rapid restart lifecycle test
- `scripts/test_vrm_ext.py` — VRM addon loader for Blender
- World Labs Marble living room scene: collider GLB (4.3 MB), full SPZ splat (66.8 MB), panorama skybox (10.5 MB) at `/models/contemporary-living-room_*`
- `scripts/parse_ngsp.py` — NGSP v2 binary format parser for Marble SPZ files
- `scripts/ply_to_glb.py` — Blender headless PLY→GLB converter (uses ReshotAI 3DGS addon)
- `load_ply_to_splats()` in `splat_to_glb_converter.py` — reads standard 3DGS PLY files
- `models/README.md` — model depot documentation
- `scripts/inspect_spz.py` — SPZ binary format inspector

### Changed
- `ARCHITECTURE.md` — fully rewritten from stale vircadia-era doc to verified live architecture
- `glama.json`, `mcpb/manifest.json`, `README.md`, `STATUS.md` — all metadata updated to reflect all 3 tools verified live
- Dependencies: gsplat, scipy, trimesh, plyfile added for splat→mesh pipeline

### Fixed
- **VRM conversion: switched from FBX to GLB** — initial FBX export caused missing textures (MToon shader lost in FBX) and geometry clipped by stray Cube/Light/Camera objects (scene clear missed collections). GLB preserves MToon textures via glTF PBR material pipeline. Aggressive collection-level scene clear prevents object bleed.
- VRM skeletal investigation: Overte does NOT support VRM as Model entity format (FBX/glTF/OBJ only)
- Domain-server persistence: entities default temporary without explicit `lifetime`
  - **Correction (2026-12-20):** this was wrong. Script-created entities read back
    `lifetime: -1` on Overte 2026.04.1 and 2026.10.1 (verified live 2026-12-04) and persist
    with or without `permanent=True`. Only an explicit finite `lifetime` expires (props with
    `permanent=False` get 3600 s since 0.4.0).
- **SPZ splat→mesh blocked** — NGSP v2 is an undocumented binary format readable only by gsplat C++/CUDA. Workaround: use SuperSplat editor (https://superspl.at/editor) to convert SPZ→PLY, then `scripts/ply_to_glb.py` for GLB.

## [0.2.0] - 2026-07-30

### Added
- Tailwind CSS v4 wired (was missing — app rendered unstyled)
- SOTA webapp pages: Chat (skill-first, personalities, localStorage), Settings (LLM provider detection), Tools, Skills, Logs, Apps Hub
- Zustand LLM store with manual "Detect LLM" button (auto-probe removed — was causing connection pool exhaustion)
- Topbar with backend health dot (green/red)
- Sidebar collapse toggle at top (per SOTA standard)
- `overte_sampling_assist` tool with `ctx.sample()` fallback
- `GET /api/tools`, `/api/skills`, `/api/v1/diagnostics`, `/api/logs` endpoints
- Ring-buffer logger in backend
- BUG-007 documented in fleet pitfalls (Tailwind not wired)

### Fixed
- Bridge WebSocket `readyState` check: Overte QtScript engine doesn't have `WebSocket.OPEN` — hardcoded `1`
- Socket race condition: capture socket in `onmessage` closure for response
- `start.ps1`: removed `-NoNewWindow` parameter (PowerShell 5.1 incompatible)
- `start.ps1`: backend entry point uses `run_server.py` (not `-m` module)
- Zombie kill: retry loop for TIME_WAIT ports
- `api-base.ts`: use `127.0.0.1` not `localhost` (IPv6 resolution mismatch)
- Removed oxlint, keep Biome only

### Verified
- `overte_domain_status` — live against `domain-server.exe` on port 40100
- `overte_entity_spawn` — live via WebSocket bridge, entity `{42501700-...}` spawned in-world
- Overte 2026.04.1 installed on Goliath (Client + Server)

## [0.2.0-beta] - 2026-07-21

### Added
- Stateful **WebSocket Bridge** server at `/api/overte/ws` to connect FastAPI backend with in-world Overte environments.
- In-world script [overte-mcp-bridge.js](scripts/overte-mcp-bridge.js) for live entity spawn and JS behavior injection (reconnect with exponential backoff).
- Local domain-server verification for live `/nodes.json` + `/settings.json` on port `40100`.
- **MCPB (Claude Desktop) packaging**: `mcpb/` pack root, `scripts/build-mcpb-package.ps1`, `just mcpb-pack`, `.mcpbignore`, 3-4-100 prompts (`system.md` / `user.md` / `examples.json`), output `dist/overte-mcp.mcpb`.
- Fleet docs refresh: `INSTALL.md`, `ARCHITECTURE.md`, `PROJECT_PAGE.md`, `llms.txt`, new required `llms-full.txt`.

### Changed
- Refactored `overte_entity_spawn` and `overte_script_inject` to prefer local bridge/REST when connected, falling back to labeled simulated data when the bridge client is disconnected.

---

## [0.1.0-alpha] - 2026-07-20

### Changed
- Renamed project from stale `vircadia-mcp` to `overte-mcp` to focus on the active Overte VR lineage.
- Re-aligned service ports across the entire fleet to prevent conflicts with Vienna Life Assistant:
  - Backend API: port **11110**
  - Frontend Vite Dashboard: port **11111**
- Upgraded Python backend dependencies to **FastMCP 3.4.4+** and **prefab-ui 0.14.0**.
- Migrated Vite React dashboard frontend package manager from `npm` to `bun`.
- Implemented `/health` and `/api/health` endpoints returning uptime, Bound Port, and Git SHA metadata.
- Configured local CORS origin whitelist regex patterns according to `CORS_STANDARD.md` (supporting localhost, tailnets, and LAN domains).
- Created a robust startup launcher `start.ps1` with zombie-process killing, command prerequisite checking, and health status polling.

# Status — overte-mcp

**Status**: v0.5.0 (2026-12-29: Locations and Projects pages, shared library, 29 tools, FastMCP 4, desktop app stops its backend on exit; locations hop-in, project saving and the hillside house not yet tried on a real domain, see CHANGELOG). Previously v0.4.1 (2026-12-22: desktop app no longer kills itself at start, mcpb bundle carries its dependencies; no feature change). Previously v0.4.0 (2026-12-20: World Map, prop catalogue, 23 tools; tested against fakes only, see "Map & props" below). Previously v0.3.0 (2026-12-05: 9 new tools, two bridges at once, e2e 40/40 live on Overte 2026.10.1; see "World-building tools" below). Earlier: v0.2.2. `overte_domain_status`, spawn and script inject were verified live on 2026-07-30 through an Interface-hosted bridge. **2026-10-31: headless bridge implemented** (bridge runs as a domain persistent script on an assignment-client, no GUI) and the simulated-success fallbacks were removed. **2026-10-31 assfix (SOTA 0 → 95 self-assessed):** 12 MCP tools, backend LLM proxy (`/api/llm/*`) with the dashboard fully behind it, Inbox page, domain switcher + hero actions, e2e green on Goliath (29 passed), ruff + format + pyright + biome + tsc all clean, MCPB audit `clean, BROKEN 0`. **2026-12-04: headless mode verified live** on Goliath, `just e2e-headless` 20/20 against Overte 2026.04.1 and again 20/20 after upgrading to 2026.10.1 (see "Live headless run" below); the run found and fixed a bug that had kept the bridge from ever installing. FastAPI backend, React dashboard, Tauri 2.0 native wrapper.

**Repo**: `D:\Dev\repos\overte-mcp`
**Ports**: Backend 11110, Frontend 11111, Overte domain-server admin 40100
**Updated**: 2026-12-20

## Runtime

| Process | Command | Port |
|---------|---------|------|
| MCP gateway + dashboard API | `just serve` or `start.ps1` | 11110 / 11111 |
| Overte Domain Server | Overte `domain-server.exe` external | 40100 |
| Overte assignment-client (mixers, entity server, bridge agent) | `assignment-client.exe -n 9` | (UDP) |

Verify: `curl http://127.0.0.1:11110/api/health` or open `http://127.0.0.1:11111`

## Architecture

Overte Domain Server HTTP admin API (`/nodes.json`, `/settings.json`) + WebSocket bridge (`overte-mcp-bridge.js` loaded in-world) + Python FastAPI MCP gateway + React SPA dashboard.

## Map & props (2026-12-20, v0.4.0)

Built: bridge 2.2.0 (`find_nearby` returns rotation), prop catalogue (27 props, 8
categories) with REST routes and the MCP tools `overte_props_list` / `overte_prop_spawn`
(23 tools now), the World Map page (top-down view, Y slice, controller pad and keys,
duplicate, delete, prop palette), the dashboard first-run checklist, and the Help,
README and docs refresh. Latest upstream Overte tag checked 2026-12-20: 2026.10.1.

**Verified here** (a Linux container, no Overte, everything against fakes):
- Python unit tests, including catalogue loading, validation, spawn rollback and the
  docs-consistency test.
- The bridge protocol harness (the real bridge script in a fake agent engine under Node),
  including rotation in `find_nearby`.
- `bun test` for the map geometry and controller key logic; Biome, tsc and the production
  build.
- Node Playwright smokes `scripts/map-smoke.mjs` and `scripts/dashboard-smoke.mjs`
  against a fake backend: page renders, selection and nudging, Pause, the Y slice,
  committed inputs, the Duplicate deny-list, the 503 banner keeping the last drawing, the
  checklist steps (installed flag, no flash, backend vs domain errors).

Review follow-ups to PR #5, also 2026-12-20: `GET /api/overte/bridge` reports `installed`
(true/false/null, cached 10 s, lookup bounded to 2.5 s) and the checklist uses it; the wheel ships the catalogue, script depot
and bridge (`overte_mcp/_data`, read-only, script writes 409); NaN/Infinity rejected in
prop spawns and catalogue dimensions; health/diagnostics report the package version;
`round-table` and `text-sign` gaps closed; route-level code splitting; local backup restore
refuses members that would land outside their depot (zip slip).

**NOT verified live on Goliath** (open until `just e2e-headless` is extended and run):
- Every catalogue prop on Overte 2026.10.1. Highest risk: ParticleEffect, Web, and Light
  child parts with pitch (spotlight direction), and the Torus orientation, which is
  assumed flat in local XZ and has not been checked.
- Rotation read-back from a real assignment-client agent (the map's footprints depend on
  it; older bridges and Zones fall back to a 0.2 m square or an outline).
- The map and controller against a real domain, including polling cost on a large domain.
- Prop scripts and server scripts attached from the depot on a live domain.

## Headless bridge (2026-10-31)

**Problem.** Every in-world action went through `overte-mcp-bridge.js` loaded inside the
Overte desktop client, so nothing worked without a GUI session, and nothing could be
tested automatically. Separately, spawn, inject, avatar and domain status returned
`status: "success"` with invented data (`source: "simulated"`) when nothing was
connected; callers that only checked `status` believed entities existed.

**Fix.**
- The bridge (v2.0.0) runs as a domain *persistent script* on an assignment-client
  (agent mode). Overte's API docs list `Entities` and `WebSocket` as available to
  Assignment Client scripts. It detects its context, sends a `hello` with mode and
  `can_rez`, waits for the entity server, keeps a standing `EntityViewer` query and
  re-queries before searches/reads, and refuses avatar-relative calls with
  `no_avatar` / `position_required`.
- Backend serves it at `/bridge/overte-mcp-bridge.js` (WS URL rewritten to the serving
  host), reports it at `GET /api/overte/bridge`, and registers it in the domain settings
  via `POST /api/overte/bridge/install` (+ `/uninstall`). MCP tools
  `overte_bridge_status`, `overte_bridge_install`.
- Simulated success removed everywhere: 503 `bridge_not_connected`, 502
  `domain_unreachable`. Dashboard and entities page updated to match.
- Also fixed on the way: the MCP spawn tool dropped `parent_id`, `color`, `intensity`,
  `is_spotlight`, `falloff_radius` before reaching the backend; filtered `get_entity`
  reads (properties without `type`) were reported as not found.

**Verified (2026-10-31, in the Linux VM, not on Goliath):**
- `tests/unit`: 16 passed (tool impls, bridge route, 503s, install idempotency,
  WS round trip with a test-double bridge). Ruff clean.
- `tests/bridge_harness/run_harness.py`: 14/14. Runs the real bridge script under Node
  in a fake agent engine against the real backend. Found and fixed the filtered-read bug.

## World-building tools (2026-12-05, v0.3.0)

Added and verified live (`just e2e-headless` 40/40 against Overte 2026.10.1, unit 41,
harness 14/14): `overte_zone_spawn`, `overte_scene_import`, `overte_content_backups` /
`_create` / `_restore` / `_delete` (the domain's own `/api/backups`),
`overte_domain_permissions` / `_set`, `overte_script_status`, `overte_script_inject(server=True)`,
nearby filters `entity_type` / `name_contains`. Bridge hub: agent + Interface bridges at
once with per-action routing and a persisted handshake token.

Live findings:
- `Entities.getServerScriptStatus` crashes assignment-client agents (log:
  `DependencyManager::get(): No instance available for class EntityScriptClient`, then the
  agent node is killed and restarted). Server-script status is therefore Interface-only;
  headless it is refused with 409 before the agent is asked (e2e checks the agent keeps
  its connection). **Not verified live: status through an Interface bridge** (unit-tested
  only; needs Interface running, and the domain's `localhost` rank currently has
  `id_can_connect: false`).
- The bridge refused children placed only by `localPosition` in agent mode; fixed.
- 13 of the domain's 20 automatic backups from July and early November are flagged
  `isCorrupted` by the domain-server (pre-existing, not caused by these tools).

## Live headless run (2026-12-04)

`just e2e-headless` against Overte 2026.04.1 (domain-server + `assignment-client -n 9`,
no Interface): **20/20 PASS**. Goliath then upgraded to **Overte 2026.10.1** (official
installer, unsigned like every Overte release, SHA-256 `7213A117CA4B1C380ACDE0E9A153ACF46DC9E42233419955EBD3DDA5DCD63CB6`)
and re-run: **20/20 PASS**, including restart + reconnect (upstream #2156, sporadic
script-engine crash on server restart, did not show). Report `reports/headless-e2e.json`. Answers to the open
questions from 2026-10-31:

- Persistent-script agent gets `can_rez: true`: **yes**.
- Registering the bridge restarts the domain and starts the agent: **yes**, once the write
  goes to the right endpoint (see bug below).
- `WebSocket` from the agent to localhost works: **yes**.
- `permanent=True` entities survive a domain-server + assignment-client restart: **yes**;
  the bridge reconnects on its own after the restart.

**Bug found and fixed:** `bridge/install` posted `scripts.persistent_scripts` to
`/settings.json`. Overte marks persistent scripts `content_setting: true` and only serves
them at `/content-settings.json`; the domain answered `{"status": "success"}` to the wrong
endpoint and dropped the write, so the bridge was never actually registered (the first run
waited 180 s for an agent that was never assigned). Read and write now use
`/content-settings.json`, and the install reads the table back after writing and returns
502 if it did not stick. Unit tests now use a stateful fake domain, including one that
acknowledges and drops writes.

**Finding, not fixed (needs a decision):** entities spawned with `permanent=False` also
read back `lifetime: -1` (on both 2026.04.1 and 2026.10.1). The backend sends no lifetime and Overte's default for
script-created entities is -1, so the flag changes nothing and every spawn persists. Tool
descriptions now say so. Making non-permanent spawns expire (a default finite lifetime)
would change behaviour, so it is left open below.

**Not verified yet (historical list from 2026-10-31, answered above):**
- `just e2e-headless` against a real Overte install. Open questions it
  answers: does the persistent-script agent get `can_rez` true; does posting
  `scripts.persistent_scripts` via `/settings.json` restart the domain-server and start
  the agent; does `WebSocket` to localhost work from the agent in practice; do
  `permanent=True` entities survive a restart.
- Playwright browser nav walk (dashboard renders are covered by `just cua-webapp-test`; clicked-through browser verification is manual until Playwright is wired).

## MCP tools

| Tool | Status |
|------|--------|
| `overte_domain_status` | **Real & verified** (2026-07-30) — calls live domain-server at localhost:40100. `/nodes.json` returns `{"nodes":[...]}`, `/settings.json` returns full settings tree. |
| `overte_entity_spawn` | **Real & verified** (2026-07-30) — spawned Box entity in-world via WebSocket bridge. `permanent=True` sets `lifetime=-1` explicitly; script-created entities already default to `lifetime=-1` in Overte 2026.04.1 and 2026.10.1 (verified live 2026-12-04), so they persist either way. Returns `source: "live"` with real entity UUID. |
| `overte_script_inject` | **Verified live** (2026-07-30) — injected dance-script.js onto entity `{717ad8f1-...}` via WebSocket bridge. Entity bobs up/down + spins. |
| `overte_bridge_status` / `overte_bridge_install` | **Verified live headless** (2026-12-04, after the content-settings fix). |
| `overte_entity_update` / `delete` | **Verified live headless** (2026-12-04): edit visible on read-back, delete gone on read-back. |
| `overte_entity_animate` | Live-only; not covered by the e2e yet. |
| `overte_nearby_entities` / `fixture_spawn` | Nearby **verified live headless** (2026-12-04). Fixture verified to refuse without position in agent mode; fixture spawn with position not yet run live. |
| `overte_props_list` / `overte_prop_spawn` | Unit and fake-bridge tested (2026-12-20). **Not verified live.** |
| `overte_sampling_assist` | Plans from a local LLM through the backend `/api/llm` proxy; an error when none is running. |
| `overte_shutdown` | Orderly self-termination + `POST /api/shutdown` (assfix 2026-10-31). |

## Native app

| Artifact | Path |
|----------|------|
| NSIS installer | `native/target/release/bundle/nsis/Overte MCP_*_x64-setup.exe` |
| MCPB bundle | `dist/overte-mcp.mcpb` |

## Standards compliance

| Standard | Status | Notes |
|----------|--------|-------|
| `glama.json` | ✅ | Root |
| `llms.txt` + `llms-full.txt` | ✅ | Root |
| `justfile` | ✅ | 14 recipes (serve/test/lint/fmt/gates-green/mcpb-pack/build-native/cua-*/precommit/...) |
| `start.ps1` + `start.bat` | ✅ | SOTA pattern with zombie kill, health poll, browser auto-open |
| `pyright` + CI gates | ✅ | ruff, ruff format, pyright, pytest, biome:ci, tsc check, build |
| Tauri NSIS build | ✅ | `native/build.ps1` full pipeline + mcp-clients register/unregister |
| CORS origins | ✅ | Tauri + Tailscale + LAN |
| Session context injection | ✅ | `.cursorrules` + `.claude-plugin/` |
| `AGENTS.md` | ✅ | Root — agent navigation map |
| `.env.example` | ✅ | Root — documented env vars |
| `STATUS.md` | ✅ | This file |
| `docs/` structure | ✅ | ONBOARDING, CONFIGURATION, DEVELOPMENT, ARCHITECTURE, TOOLS, WRAPPEE, TROUBLESHOOTING (retrofitted 2026-07-30) |

## Investigation findings (2026-07-30)

### Entity persistence
Domain-server has persistence enabled (`NoPersist: false`, `persistInterval: 30000ms`, `persistFilePath: models.json.gz`). Added a `permanent` flag to `overte_entity_spawn` that sets `lifetime: -1`. **Corrected 2026-12-20** (from the live run of 2026-12-04): the original note here said bridge-spawned entities default to temporary; they do not. Script-created entities read back `lifetime: -1` on 2026.04.1 and 2026.10.1 and persist with or without the flag (see the finding above). Only entities given a finite `lifetime` expire, e.g. props spawned with `permanent=False` (3600 s).

### VRM joint animation
Overte does NOT support VRM as a Model entity format. Supported formats: FBX, glTF, OBJ. VRM is an avatar-only format (loaded via .fst files). When loaded as a Model entity, `Entities.getJointNames()` returns 0 because VRM skeletal data is stored in glTF extensions that the entity pipeline doesn't parse. **Fixed:** Created Blender VRM→GLB conversion pipeline (`scripts/vrm_to_glb_converter.py`). Nekomimi-chan GLB (11.6 MB) with full armature + embedded textures hosted at `http://localhost:11110/models/Nekomimi-chan.glb`. Uses GLB instead of FBX because VRM is built on glTF — FBX loses MToon shader textures.

### World Labs scene
Three assets downloaded from Marble CDN and served at `/models/`:

| File | Size | Use in Overte |
|------|------|---------------|
| `contemporary-living-room.glb` | 4.3 MB | Collider mesh — spawn as Model entity for room geometry |
| `contemporary-living-room_pano.png` | 10.5 MB | 360 panorama — spawn as skybox sphere entity with texture |
| `contemporary-living-room_full.spz` | 66.8 MB | Full-res gaussian splat (NGSP v2). Needs SPZ→PLY→GLB conversion |

**SPZ→mesh — see correction below.** The file is SPZ v4 (NGSP-header), Niantic's documented open-source format, not an undocumented binary — Niantic's own `nianticlabs/spz` Python library (nanobind bindings) reads it directly. Workaround via SuperSplat editor is no longer needed; see the 3DGS pipeline section below for the real path.

### 3DGS pipeline

**Correction (2026-07-30): the "undocumented NGSP v2" claim below was wrong.**
"NGSP" is not gsplat's internal format — it's the magic bytes of **SPZ v4**,
Niantic's official open-source (Apache 2.0/MIT) splat format
(github.com/nianticlabs/spz). Niantic ships an official Python library with
nanobind bindings for loading/saving `.spz` directly:

```
git clone https://github.com/nianticlabs/spz.git
cd spz
pip install .
```

This reads the Marble `.spz` file directly in Python — no SuperSplat-editor
GUI roundtrip needed. Output feeds straight into the existing
`scripts/ply_to_glb.py` Blender pipeline. Note: it's a C++ library with
Python bindings, not pure-Python — building on Windows needs a C++ toolchain
(MSVC Build Tools) and libz; confirm build succeeds on Goliath before relying
on it.

- ReshotAI `gaussian-splatting-blender-addon` installed at `extensions/user_default/gaussian_splatting_addon/`
- `scripts/ply_to_glb.py` — headless Blender PLY→GLB converter (uses the addon)
- `splat_to_glb_converter.py` — has `load_ply_to_splats()` for reading standard 3DGS PLY
- Dependencies: gsplat, scipy, trimesh, plyfile installed

### Dashboard SOTA pages
Chat (backend LLM proxy, 4 personalities), Settings (proxy-based LLM detect + GPU), Inbox, Tools, Skills, Logs, domain switcher + hero actions (domain/bridge start), hosting + invite docs, and Logs pages built and verified. TypeScript and Biome check clean. All pages have `data-testid` attributes for CUA/Playwright targeting.

## Hillside house (2026-12-23, unreleased)

- [x] Exported, placed and walkable by test (`tests/unit/test_hillside_house.py`); spawn and remove
  run through the real backend and bridge script against `tests/bridge_harness/fake_overte.mjs`
- [ ] **Never seen in a real Overte client.** Check on Goliath: do all 12 models load; floors, stairs
  and windows collide (`compoundShapeURL`, 152 blocks); lamp, fire and sun brightness; sky
  orientation; leaf edges; frame rate in VR
- [ ] Model URLs are `127.0.0.1`, so only a client on the backend's own machine can see it

## Library and locations (2026-12-24, unreleased)

- [x] Step 3 and the first half of step 6 of the projects/locations design: format, storage, shared
  cases, Locations page, live directory. The directory was read for real on 2026-12-24
- [ ] **`hifi://` links not tried with a real client**, neither while it is closed nor running
- [ ] Run `just project-spikes` on Goliath before building project spawn and move
- [x] Saving an area as a project (2026-12-28): bridge 2.4.0, `overte_project_save`, map selection,
  Projects page. Test double only
- [ ] **Saving not tried on a real domain.** Restart the assignment-client first, so that it loads
  bridge 2.4.0. Check: a small object at the edge of a 40 m area is found, a depot model is
  stored as `depot:models/...`, and a child keeps its place
- [ ] Spawn, preview, move and remove of projects are not built
- [ ] `overte_location_go` (hop from a tool) and "show on map" are not built

## Remaining

- [ ] End-to-end: spawn Nekomimi-chan GLB with dance script in Overte, verify joints and textures work
- [ ] End-to-end: spawn contemporary-living-room panorama skybox + collider mesh in Overte
- [ ] SPZ→PLY: `pip install` Niantic's `nianticlabs/spz` Python library on Goliath (needs C++ toolchain + libz), decode the Marble `.spz` directly, feed output to `scripts/ply_to_glb.py` — no SuperSplat GUI roundtrip needed
- [ ] ~~NGSP parser: complete Python parser for the NGSP v2 binary format~~ — not needed, use Niantic's official library instead (see 3DGS pipeline section)
- [x] **Run `just e2e-headless` on Goliath** - 20/20 on 2026-12-04, recorded above and in ASSESSMENT.md
- [ ] Bridge stress-test (`scripts/bridge-stress-test.ps1`) against the headless bridge
- [x] Verify world persistence: spawn with `permanent=True`, restart domain-server, confirm reload - passed 2026-12-04
- [x] Upgrade Overte on Goliath 2026.04.1 -> 2026.10.1 and re-run `just e2e-headless` - done 2026-12-04, 20/20. Original note: 2026.10.1 fixes script-engine crashes on world switch/shutdown (PR2305) and script timer reliability (PR2104); known issue #2156 (sporadic script-engine crash on server restart) is still open, so watch the bridge reconnect check. Docker image `overte/overte-server:2026.10.1` is an alternative for CI-style runs.
- [ ] Decide `overte_entity_spawn` `permanent=False` semantics (see finding above). Today it sends no lifetime, so the entity reads back `lifetime: -1` and persists exactly like `permanent=True`; `overte_prop_spawn` already gives `permanent=False` a 3600 s lifetime. Keep "entity spawns always persist", or give them a finite default lifetime as props have (owner's decision).
- [x] One bridge slot - done 2026-12-05 (`bridge_hub.py`: agent + interface, routing, handshake token)
- [x] Tool gaps - done 2026-12-05: zones/skybox, scene import (JSON list, Overte export, URL), content backup/restore/delete, standard-rank permissions, server-script status + server inject, nearby type/name filters. Notes: script *errors* are readable only through an Interface bridge (agent crash, see above); Overte's pick-filter parameter (PR1608) is not used, filters are type/name
- [x] Content restore - done 2026-12-06: the domain-server can drop the connection while answering `/api/backups/recover/<id>` and still apply the restore (seen live from xrcraft). Ported xrcraft's fix (`domain_admin.restore_and_verify`): a dropped reply is tolerated and success means `installed_content.filename` is the backup with a newer `install_time`; otherwise 502 "did not show as installed"
- [ ] Successor: `xrcraft` (`D:\Dev\repos\xrcraft`, Rust) took over the Overte driver on 2026-12-06 (live 24/24). xrcraft covers URL scene import since 2026-12-06 (full parity with v0.3.0). **Not archiving this repo** (Sandra, 2026-12-22): people may install one and not the other, so both are kept and share a project/location file format, see `docs/superpowers/specs/2026-12-22-projects-locations-design.md`
- [ ] Verify `overte_script_status` live through an Interface bridge (needs Interface open and the bridge loaded; localhost rank cannot connect at the moment)
- [ ] glTF scene import: a glTF file is one Model entity today (`overte_entity_spawn`); splitting a multi-node glTF into entities is not built
- [ ] Split `http_server.py` into routers - started 2026-12-05 (`world_routes.py`); the older routes are still in `http_server.py` (about 1,860 lines)
- [ ] Large assets tracked in git (`models/`, about 83 MB incl. a 67 MB `.spz`): move to LFS or the model depot
- [ ] Pre-existing `ruff format` drift in four test files (`tests/bridge_harness/run_harness.py`, `tests/e2e/test_e2e.py`, `tests/unit/test_llm_proxy.py`, `tests/unit/test_tools.py`)
- [ ] Explore Overte's own Create app (tablet Ctrl+E) — entity palette, lighting/sky controls, as a sanity check against what the MCP tools do programmatically

### Lower priority
- [ ] MCPB 3-4-100 prompt check — verify `system.md` (3k+ words), `user.md` (4k+), `examples.json` (100+ entries)
- [ ] CUA-NSIS smoke test — `just cua-nsis-test`
- [ ] Playwright e2e — verify webapp pages render with no console errors
- [ ] `glama.json` — update if publishing to the Glama registry

### Fixed since last pass
- Bridge auto-reconnect — fixed a QtScript compatibility issue (`Script.setTimeout` instead of the browser-standard timer API Interface's script engine doesn't support)
- `ARCHITECTURE.md` — rewritten; the previous version described a stale Vircadia-era architecture that no longer matched the real Overte-based implementation

### Explicitly out of scope
- Vircadia World / Bun-TypeScript compatibility
- Direct octree/UDP protocol parsing

## References
- Overte downloads: https://overte.org/downloads.html
- Overte docs: https://docs.overte.org
- Supported model formats: FBX, glTF, OBJ (NOT VRM for entities — see VRM joint animation note above)
- models depot: `D:\Dev\repos\avatar-mcp\models\` (Nekomimi-chan.vrm, AnimeGirl2.vrm)
- bridge script: `scripts/overte-mcp-bridge.js`
- dance script: `scripts/dance-script.js`
- Domain admin panel: http://localhost:40100/settings (admin/admin)

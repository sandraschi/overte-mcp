# Map view, entity controller, prop catalogue, docs refresh — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let a user build a world from the dashboard: see the domain from above, select and nudge entities, and drop ~25 ready-made props, with docs and onboarding that match the current tool set.

**Architecture:** The bridge's `find_nearby` returns rotation, so the map can draw true footprints. A JSON prop catalogue (`data/props/catalogue.json`) is loaded and validated by `props.py`. The new `props_routes.py` router spawns catalogue props through the existing bridge hub, and MCP tools wrap those routes. The React `/map` page draws SVG from `/api/overte/nearby`, with a controller panel that calls the existing `/update`, `/spawn` and `/delete` routes and a palette that calls `/props/spawn`.

**Tech Stack:** Python 3.12, FastAPI, FastMCP 3.x, pydantic; React 19, TanStack Query, Tailwind 4, lucide-react; `bun test` for TS units; Playwright (headless) for the page smoke test.

**Spec:** `docs/superpowers/specs/2026-12-20-map-props-docs-design.md`

## Global Constraints

- Dialogic MCP tool returns `{success, message, data}`. Spawn tools are `_MUTATING`, list tools `_READ_ONLY`.
- No simulated data. A missing bridge gives HTTP 503 `bridge_not_connected` (`_require_bridge`), and the UI shows that text.
- Agent (headless) mode needs an explicit position. Prop spawn without a position follows the fixture rule (avatar-relative only with an Interface bridge, otherwise 400 `position_required`).
- Overte `color` is a 0–255 `{red,green,blue}`. Convert from 0–1 floats with `_rgb01_to_overte`.
- No hardcoded user paths (BUG-079). Data paths are resolved relative to the package, the same way `_SCRIPTS_DEPOT` is.
- Ports: backend 11110, frontend 11111.
- Gates: `uv run ruff check src/`, `uv run ruff format --check src/`, `uv run pytest -q tests/unit`, `cd webapp && bunx biome check src && bunx tsc --noEmit -p tsconfig.app.json`, `uv run python tests/bridge_harness/run_harness.py`.
- Version bump to **0.4.0** (pyproject, mcpb/manifest.json, server.json, glama.json as they carry it).

## Review Focus

1. **Bridge down while the map is open.** The map keeps the last drawing greyed out with the 503 reason as a banner. It never shows an empty map as if the domain were empty. Pinned by the Playwright test in Task 6.
2. **Entities without `dimensions` or `rotation`** (older bridge 2.1.0, Zones with huge sizes). Geometry falls back to a 0.2 m square with no yaw, and Zones draw as outlines under everything else. Pinned by `footprint` tests in Task 5.
3. **A malformed catalogue entry** (bad type, wrong-length vector, unknown script). It is rejected at load time with the prop id in the message, and one bad prop does not hide the others: `load_catalogue` returns the valid props plus `errors`. Pinned in Task 2.
4. **A multi-part prop failing halfway.** Parts already spawned are deleted, and the error names the failed part. Pinned in Task 3.
5. **Keyboard controller firing while typing** in a text input (the name filter). Keys are ignored when focus is in an input, textarea or select. Pinned by `shouldHandleKey` test in Task 5.

---

### Task 1: Bridge returns rotation from find_nearby

**Files:**
- Modify: `scripts/overte-mcp-bridge.js` (find_nearby property list + item; `BRIDGE_VERSION` → `"2.2.0"`)
- Modify: `tests/bridge_harness/run_harness.py` (one check)

**Interfaces:**
- Produces: each `/api/overte/nearby` item gains `rotation: {x,y,z,w}` (a quaternion, possibly absent from older bridges).

- [ ] **Step 1:** Add a harness check after the existing "nearby finds it": `ck("nearby returns rotation", "rotation" in next(i for i in r.json()["items"] if i["id"] == eid), body(r))`. Re-use the first nearby response, saved to a variable.
- [ ] **Step 2:** Run `uv run python tests/bridge_harness/run_harness.py`. Expect that check to FAIL.
- [ ] **Step 3:** Add `"rotation"` to the `getEntityProperties` list in `find_nearby` and `rotation: p.rotation` to the pushed item. Bump the version.
- [ ] **Step 4:** Rerun the harness. Expect all checks PASS (15/15).
- [ ] **Step 5:** Commit `feat(bridge): find_nearby returns rotation (2.2.0)`.

### Task 2: Prop catalogue data and loader

**Files:**
- Create: `data/props/catalogue.json`
- Create: `src/overte_mcp/props.py`
- Test: `tests/unit/test_props.py`

**Interfaces:**
- Produces (in `props.py`):
  - `PART_TYPES: frozenset[str] = {"Box","Sphere","Shape","Light","Text","Web","ParticleEffect","Zone","Model","Image"}`
  - `class PropPart(BaseModel)`: `type: str`, `offset: list[float] = [0,0,0]`, `dimensions: list[float]`, `yaw: float = 0.0` (degrees), `color: list[float] | None` (0–1), `properties: dict[str, Any] = {}` (raw Overte props merged last), `script: str | None` (name in data/scripts, client entity script), `server_script: str | None`. Validators: the vectors have length 3, `color` values lie in [0,1], `type` is in `PART_TYPES`.
  - `class Prop(BaseModel)`: `id: str` (kebab-case), `name: str`, `category: Literal["furniture","lighting","signage","nature","fx","navigation","showcase","utility"]`, `description: str`, `parts: list[PropPart]` (min 1), `recolorable: bool = True`.
  - `def load_catalogue(path: Path | None = None, scripts_dir: Path | None = None) -> tuple[list[Prop], list[str]]`. Returns `(valid_props, errors)`. Each error string starts with the prop id (or `#index`). A script name that does not exist in `scripts_dir` is an error. A duplicate id is an error on the second entry.
  - `CATALOGUE_PATH`, resolved like `_SCRIPTS_DEPOT` (the repo's `data/props/catalogue.json`).
- File shape: `{"version": 1, "props": [Prop, ...]}`.

- [ ] **Step 1: Write the failing tests** in `tests/unit/test_props.py`:
  - `test_shipped_catalogue_is_valid`: `props, errors = load_catalogue()`, then `errors == []`, `len(props) >= 25`, the ids are unique, every category from the Literal is used at least once, and the five fixture names `box,cup,ball,table,chair` are NOT ids (avoids confusion with `overte_fixture_spawn`).
  - `test_bad_entry_reported_others_kept(tmp_path)`: catalogue with one good prop, one with `type:"Teapot"`, one with `dimensions:[1,2]`, and one with `script:"nope.js"`. Expect `len(props)==1`, `len(errors)==3`, and each error starting with that prop's id.
  - `test_duplicate_id(tmp_path)`: two entries with id `a`. Expect 1 prop and 1 error containing `duplicate`.
- [ ] **Step 2:** Run `uv run pytest -q tests/unit/test_props.py`. Expect it to FAIL with an import error.
- [ ] **Step 3:** Implement `props.py` as above.
- [ ] **Step 4:** Write `data/props/catalogue.json` with at least 25 props across all 8 categories. Use `Shape` + `shape: "Cylinder"` (or `"Cone"`, `"Torus"`) where the real object is round. The builder picks the dimensions. Required ids:
  - furniture: `round-table`, `bench`, `stool`, `bookshelf`, `sofa`
  - lighting: `floor-lamp` (cylinder pole + Light child part, `intensity` 3, `falloffRadius` 4), `spotlight`, `string-lights`
  - signage: `text-sign` (Text, `text` "Hello", `lineHeight` 0.2), `web-screen` (Web, `sourceUrl` "https://overte.org"), `notice-board`
  - nature: `tree` (cylinder trunk + sphere crown), `bush`, `rock`, `planter`
  - fx: `particle-fountain` (ParticleEffect, `emitRate` 50), `fire-pit`, `mirror` (Box, 0.95 reflective look)
  - navigation: `portal-arch` (torus), `spawn-pad` (flat cylinder, name prefix `spawn`), `waypoint-pillar`
  - showcase: `spinning-pedestal` (cylinder + cube with `script: "spin.js"`), `display-plinth`
  - utility: `floor-tile-4m`, `wall-panel-4m`, `ramp`, `heartbeat-cube` (`server_script: "server-heartbeat.js"`)
- [ ] **Step 5:** Run the tests. Expect PASS.
- [ ] **Step 6:** Commit `feat(props): JSON prop catalogue + validated loader`.

### Task 3: Prop REST routes

**Files:**
- Create: `src/overte_mcp/props_routes.py` (an `APIRouter`, mounted in `http_server.py` next to `world_router`)
- Modify: `src/overte_mcp/http_server.py` (include the router; add `GET /api/overte/scripts/{name}/raw` returning `PlainTextResponse` of the .js; add `_served_script_url(name: str) -> str`, built like `_bridge_script_url` but with path `/api/overte/scripts/{name}/raw`, honouring `OVERTE_BRIDGE_PUBLIC_URL`'s origin when set)
- Modify: `src/overte_mcp/models.py` (`PropSpawnInput`)
- Test: `tests/unit/test_props_routes.py`

**Interfaces:**
- Consumes: `load_catalogue`, `Prop`, `PropPart` (Task 2); `hub.send`, `_require_bridge`, `_rgb01_to_overte`, `_send_ws_command`, `_tracked_entities`, `_rotate_vector` from `http_server`. Import them lazily inside the handlers to avoid a cycle, or move the shared helpers. The builder chooses; nothing else depends on it.
- Produces:
  - `GET /api/overte/props` → `{"status":"success","props":[Prop.model_dump()...],"errors":[...],"categories":[...]}`. Needs no bridge.
  - `POST /api/overte/props/spawn` with `PropSpawnInput{prop: str, position: list[float]|None, yaw: float = 0, forward_distance: float = 1.5, name: str|None, color: list[float]|None, permanent: bool = True}` → `{"status":"success","source":"live","prop":id,"entity_ids":[...],"position":{x,y,z},"message":...}`.
  - Placement: part world position = base + (offset rotated by the prop `yaw` about Y). Part rotation = quaternion of (`yaw` + part.`yaw`) about Y. Properties merge order: type/name/position/rotation/dimensions → color (request color if `recolorable` and given, else part color) → part.`properties` → `script`/`serverScripts` URLs via `_served_script_url`. Name: `name or prop.name`, with ` #i` appended per part when there is more than one part. `permanent=False` sets `lifetime: 3600`. That is a deliberate new default for props only, so the open lifetime finding in STATUS.md does not apply to them; say so in TOOLS.md.

- [ ] **Step 1: Write the failing tests** (use the `client`/`WS`/`_answer`/`_in_thread` helpers pattern from `tests/unit/test_world.py`; copy the helpers, do not import test modules):
  - `test_props_list_needs_no_bridge`: GET → 200, `len(props)>=25`.
  - `test_prop_spawn_places_and_rotates_parts`: agent bridge, spawn `bench` at `[10,0,5]` with `yaw:90`. Answer every spawn. Expect each command's `position` to equal base + offset rotated 90° (assert with `pytest.approx`), `rotation` to be a quaternion with `abs(y)≈0.7071`, and the response `entity_ids` to have length `len(parts)`.
  - `test_prop_spawn_script_url`: spawn `spinning-pedestal`. The part with the script has `properties["script"]` ending `/api/overte/scripts/spin.js/raw`. GET that path returns the JS text.
  - `test_prop_spawn_rolls_back_on_part_failure`: a 2+ part prop. The first spawn succeeds (`entity_id="{a}"`), the second answers `{"status":"error","message":"boom"}`. Then the bridge receives a `delete` for `{a}`, and the response is 400 with detail containing `part 1` and `boom`.
  - `test_prop_spawn_headless_needs_position`: agent only, no position → 400 `position_required`.
  - `test_prop_spawn_unknown_prop`: → 400 listing known ids. Without a bridge → 503.
  - `test_prop_spawn_not_permanent_sets_lifetime`: `permanent:false` → every spawned part has `lifetime == 3600`.
- [ ] **Step 2:** Run `uv run pytest -q tests/unit/test_props_routes.py`. Expect FAIL (404s).
- [ ] **Step 3:** Implement the router, the model, the raw-script route and `_served_script_url`.
- [ ] **Step 4:** Run `uv run pytest -q tests/unit`. Expect all PASS, with existing tests unchanged.
- [ ] **Step 5:** Commit `feat(props): REST list + spawn with rollback`.

### Task 4: MCP tools for props

**Files:**
- Create: `src/overte_mcp/tools/props.py` (`list_props_impl() -> dict`, `spawn_prop_impl(body: dict) -> dict`, both via the `_call` helper pattern of `tools/world.py`)
- Modify: `src/overte_mcp/server.py` (tools `overte_props_list` `_READ_ONLY`, `overte_prop_spawn` `_MUTATING`; docstrings in the existing Return Format/Examples style; envelope via `_wrap`)
- Modify: `src/overte_mcp/http_server.py` (the three tool listings at ~L251/331/356 that enumerate tool names/schemas)
- Modify: `glama.json` (`uv run python scripts/sync_glama_tools.py`)
- Test: `tests/unit/test_tools.py`

**Interfaces:**
- Consumes: the REST routes from Task 3.
- Produces: `overte_props_list(category: str | None = None)` → `data: {"props":[{id,name,category,description,parts:int}], "errors":[...]}` (a compact list, filtered by category client-side in the impl). `overte_prop_spawn(prop, position=None, yaw=0, name=None, color=None, permanent=True)` → `data: {"source","entity_ids","position"}`.

- [ ] **Step 1:** Add tests in the style of `test_entity_spawn_forwards_all_fields`: patch `httpx.AsyncClient.request` and assert `spawn_prop_impl({...})` POSTs to `/props/spawn` with every field. Add `test_props_tools_registered`, which asserts both names are in the FastMCP tool list and in `/api/tools` from the TestClient.
- [ ] **Step 2:** Run. Expect FAIL.
- [ ] **Step 3:** Implement and run the glama sync.
- [ ] **Step 4:** Run `uv run pytest -q tests/unit && uv run ruff check src/ && uv run ruff format --check src/`. Expect PASS.
- [ ] **Step 5:** Commit `feat(mcp): overte_props_list / overte_prop_spawn`.

### Task 5: Map geometry and controller logic (pure TS)

**Files:**
- Create: `webapp/src/lib/map-geometry.ts`
- Test: `webapp/src/lib/map-geometry.test.ts` (run with `bun test`; add `"test": "bun test src"` to `webapp/package.json`; exclude `*.test.ts` from `tsconfig.app.json` if tsc complains about `bun:test` types)

**Interfaces:**
- Produces:
  - `type Vec3 = {x:number;y:number;z:number}`, `type Quat = {x:number;y:number;z:number;w:number}`
  - `interface MapEntity { id; name; type; position: Vec3; dimensions?: Vec3; rotation?: Quat; parentID?: string }`
  - `yawDeg(q?: Quat): number`: the Y-axis heading in degrees in (-180,180]; 0 when `q` is missing.
  - `yawQuat(deg: number): Quat`
  - `footprint(e: MapEntity): {cx:number; cz:number; w:number; d:number; yaw:number; outline:boolean; shape:"rect"|"ellipse"}`. Missing dims give w=d=0.2. Zones give `outline:true`. Sphere, and Shape whose name or type suggests round, give `"ellipse"` (Sphere only is enough).
  - `inSlice(e, minY, maxY): boolean` (true when the entity's vertical extent overlaps the slice)
  - `typeColor(type: string): string` (fixed palette for Box, Sphere, Shape, Model, Light, Text, Web, Zone, ParticleEffect, Image, and other)
  - `worldToScreen(p:{x:number;z:number}, view:{cx:number;cz:number;scale:number;width:number;height:number}): {sx,sy}` and the inverse `screenToWorld`. +X is right, **−Z is up** (Overte forward).
  - `nudge(e: MapEntity, key: NudgeKey, step: number, yawStep = 15): {position: Vec3; rotation?: Quat}`, where `NudgeKey = "left"|"right"|"fwd"|"back"|"up"|"down"|"rotL"|"rotR"`. Moves are world-axis, not entity-relative.
  - `keyToNudge(key: string): NudgeKey | null`: W/S = fwd/back (−Z/+Z), A/D = left/right, R/F = up/down, Q/E = rotL/rotR, arrow keys same as WASD.
  - `shouldHandleKey(target: EventTarget | null): boolean`: false for INPUT/TEXTAREA/SELECT/contentEditable.

- [ ] **Step 1: Write the failing tests:**
  - yaw round trip: `yawDeg(yawQuat(90))≈90`, `yawDeg(yawQuat(-135))≈-135`, `yawDeg(undefined)===0`.
  - `footprint` of `{type:"Box", dims 2×1×4, rot yaw 90}` gives `w=2,d=4,yaw≈90`. Missing dims give 0.2. Zone gives `outline:true`.
  - `worldToScreen` and `screenToWorld` round trip. A point at z = cz−1 is above the centre (sy < height/2).
  - `nudge` fwd with step 0.5 gives z−0.5. rotR from yaw 0 gives yaw −15 (clockwise seen from above; document the sign).
  - `inSlice`: a box at y=5 with dy=2 against slice [0,4.5] is true (extent 4–6), and against [7,9] is false.
  - `shouldHandleKey(document-less stub {tagName:"INPUT"})` is false, and `{tagName:"DIV"}` is true.
- [ ] **Step 2:** Run `cd webapp && bun test`. Expect FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run `bun test`, `bunx biome check src` and `bunx tsc --noEmit -p tsconfig.app.json`. Expect PASS.
- [ ] **Step 5:** Commit `feat(webapp): map geometry + controller logic`.

### Task 6: Map page, controller panel, prop palette

**Files:**
- Create: `webapp/src/pages/map.tsx` (page state + layout)
- Create: `webapp/src/components/map/MapCanvas.tsx` (SVG: grid every 1/5/10 m by zoom, entity shapes, selection ring, drop marker, origin axes)
- Create: `webapp/src/components/map/ControllerPanel.tsx`
- Create: `webapp/src/components/map/PropPalette.tsx`
- Modify: `webapp/src/App.tsx` (route `/map`), `webapp/src/components/layout/Sidebar.tsx` (`{ href: "/map", label: "World Map", icon: Map, section: "space" }`, placed first in the space section)
- Test: `scripts/map-smoke.py` (Playwright headless against `bun run dev` with `page.route("**/api/**")` mocks; no backend needed)

**Interfaces:**
- Consumes: Task 5 functions; `POST /api/overte/nearby {position:[cx,0,cz], radius}`; `POST /api/overte/update {entity_id, position, extra_properties:{rotation}}` (check the `EntityUpdateInput` field for rotation; use `extra_properties` if there is no dedicated field); `POST /api/overte/spawn` for duplicate (copy type/dimensions/color via `GET /api/overte/entity/{id}?properties=all`, offset +1 m X); `POST /api/overte/delete`; `GET /api/overte/props`, `POST /api/overte/props/spawn`.
- Behaviour fixed by this plan:
  - Centre and radius inputs (default centre 0,0, radius 50, max 500). Wheel zooms, drag pans, and "Fit" frames all entities.
  - Y-slice: two numeric inputs (default −10 / 50). Entities outside the slice are hidden.
  - Polling every 3 s via React Query `refetchInterval`, with a Pause toggle. While a nudge is in flight, polling for that entity is skipped (optimistic position until the next poll).
  - Draw order: Zones (outline), then everything else by size, larger first. Labels appear only when the zoom is high enough (scale > 20 px/m).
  - Click an entity to select it. The side panel shows name, type, id (copyable), position, dims and yaw. Click empty space to set the drop point (crosshair) and deselect.
  - Controller: a 3×3 pad (fwd/back/left/right), up/down, rotL/rotR, step selector 0.05/0.1/0.5/1/5 m, Duplicate, and Delete (with confirm dialog). The keyboard follows `keyToNudge`, gated by `shouldHandleKey`.
  - Palette: prop list grouped by category with a search box. Click a prop to arm it, then clicking the map spawns it there (yaw from a palette yaw input), refetches and selects the first new entity. With nothing armed, map clicks only select or set the drop point. Esc disarms.
  - Errors: a non-2xx response shows its `detail` in a banner. With a 503, the last good entities stay drawn at 40 % opacity under the banner "Bridge not connected — …" (the detail text).
- [ ] **Step 1: Write `scripts/map-smoke.py`** (headless Chromium, deviceScaleFactor 1). It starts `bun run dev --port 11111 --strictPort` in `webapp/` as a subprocess, waits for the port, mocks `/api/overte/nearby` (3 entities: Box, Sphere, Zone with rotation), `/api/overte/props` (2 props) and `/api/overte/update` (records bodies), and asserts:
  - `/map` renders 3 `[data-testid=map-entity]`
  - clicking the Box shows its name in `[data-testid=selection-panel]`
  - pressing `d` POSTs an update with x + step
  - typing `d` in the props search box sends no update
  - arming a prop and clicking the map POSTs `/props/spawn` with a position near the click
  - after switching the nearby mock to 503, the banner contains "Bridge not connected" and the entities are still present
  - no console errors
  
  It writes a screenshot to `reports/map-smoke.png`.
- [ ] **Step 2:** Run `uv run python scripts/map-smoke.py`. Expect FAIL (no route).
- [ ] **Step 3:** Implement the page and components to the behaviour above, in the existing dashboard visual style (copy the card/heading classes from `entities.tsx`).
- [ ] **Step 4:** Run the smoke, `bunx biome check src`, `bunx tsc --noEmit -p tsconfig.app.json` and `bun run build`. Expect PASS. Look at the screenshot.
- [ ] **Step 5:** Commit `feat(webapp): World Map page with controller and prop palette`.

### Task 7: Dashboard first-run checklist

**Files:**
- Create: `webapp/src/components/FirstRunChecklist.tsx`
- Modify: `webapp/src/pages/dashboard.tsx` (render it at the top; hide it when all 4 steps are done, with a "show setup checklist" link to bring it back; dismissal is stored in `localStorage["overte-mcp.checklist.dismissed"]`)
- Test: extend `scripts/map-smoke.py` with a second scenario (or create `scripts/dashboard-smoke.py` the same way)

**Interfaces:**
- Consumes: `GET /api/overte/status` (domain reachable = 200 with nodes), `GET /api/overte/bridge` (`installed`/`connected`; check the actual field names in `http_server.py`), `POST /api/overte/nearby {radius:500}` (count > 0 means a first entity exists).
- Steps and actions:
  1. Domain reachable: link to Help → "Get Overte".
  2. Bridge installed: button calls `POST /api/overte/bridge/install`.
  3. Bridge connected: text "waiting for the assignment-client agent…" with a Help link.
  4. First entity: button "Open World Map" (`/map`).
  
  Each step shows ✓, ✗ or … and never claims done without data.

- [ ] **Step 1:** Write the smoke scenario. Mocks give domain OK, bridge not installed. Assert step 1 ✓, step 2 has an Install button, and clicking it POSTs `/api/overte/bridge/install`. With all mocks green, the checklist is hidden.
- [ ] **Step 2:** Run. Expect FAIL.
- [ ] **Step 3:** Implement.
- [ ] **Step 4:** Run the smoke and the lint/type gates. Expect PASS.
- [ ] **Step 5:** Commit `feat(webapp): first-run setup checklist on dashboard`.

### Task 8: Help, README, docs, version

**Files:**
- Modify: `webapp/src/pages/help.tsx` (new sections: "World Map & controller" with the key table, "Prop catalogue" covering the categories, adding props by editing `data/props/catalogue.json` and the part schema, and "World-building tools (v0.3.0)" covering zones, scene import, content backups, permissions, script status and fixtures, one paragraph + example each, taken from `docs/TOOLS.md`)
- Modify: `README.md` (tool count and table regenerated from the real tool list (count the `@mcp.tool` decorators in `server.py`), "verified live against Overte 2026.10.1", pages table adds World Map, Models, Textures, Backups, plus a short "Building a world in 5 minutes" section: install bridge → open map → drop props)
- Modify: `docs/TOOLS.md` (the two prop tools; note `permanent=False` → 1 h lifetime for props), `docs/ONBOARDING.md` ("Next" → checklist + World Map), `docs/ARCHITECTURE.md` (the 2026.04.1 mention at L185 becomes 2026.10.1 if it still describes the current domain; props router in the component list), `CHANGELOG.md` (0.4.0 entry), `STATUS.md` (header + "Map & props (2026-12-20)" section, with what is unit/smoke-verified versus **not verified live**), `llms.txt`/`llms-full.txt` (tool list), `src/overte_mcp/skills/overte-user/SKILL.md` (props usage)
- Modify: version 0.4.0 in `pyproject.toml`, `mcpb/manifest.json`, `server.json`, `src/overte_mcp/__init__.py` if it holds one; refresh `uv.lock` with `uv lock`

- [ ] **Step 1:** Write `tests/unit/test_docs_consistency.py`:
  - README's stated tool count equals the number of registered MCP tools
  - every registered tool name appears in `docs/TOOLS.md`
  - every tool name appears in `help.tsx` or `docs/TOOLS.md`. Assert the `overte_prop` and `overte_zone_spawn` names are in `help.tsx`.
  - pyproject version == mcpb manifest version == server.json version
- [ ] **Step 2:** Run it. Expect FAIL.
- [ ] **Step 3:** Make the doc and version edits.
- [ ] **Step 4:** Run the full gates from Global Constraints plus `bun run build`. Expect all PASS.
- [ ] **Step 5:** Commit `docs: help, README, onboarding for 0.4.0 (map, props, v0.3.0 tools)`.

---

**Not verified by this plan (needs Goliath):** live spawn of each catalogue prop on Overte 2026.10.1, especially ParticleEffect, Web and Light child parts in agent mode, and `rotation` read-back from a real agent. STATUS.md must list these as open until `just e2e-headless` is extended. Extending it is a follow-up, not part of this plan, because it needs the live domain.

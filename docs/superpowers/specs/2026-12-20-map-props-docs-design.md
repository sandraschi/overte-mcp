# Map view, entity controller, prop catalogue, docs refresh — design

Date: 2026-12-20. Status: approved in conversation (Sandra, "sounds good").

## Why
overte-mcp works (v0.3.0, headless e2e 40/40 on Overte 2026.10.1) but is thin for
actually building a world from the dashboard: only 5 Box/Sphere fixtures and 2 models to
drop in, no spatial view of the domain, no way to nudge things, and README/Help lag the
v0.3.0 tool set.

## Goals
1. **Map page** (`/map`): top-down 2D view of entities from `/api/overte/nearby`
   (centre + radius), drawn at true footprint (dimensions × yaw), colour by type;
   zoom, pan, Y-slice (min/max height). Click entity → select + property panel.
   Click empty floor → set drop point.
2. **Controller panel** beside the map: step-move ±X/±Z/±Y, yaw ±15°, step size
   selector, keyboard WASD/QE/R-F, duplicate, delete (confirm). Uses existing
   `/api/overte/update`, `/spawn`, `/delete`. Works headless.
3. **Prop catalogue**: ~25 presets in `data/props/catalogue.json` (not Python), each
   one or more parts (Box/Sphere/Shape with `shape`, Light, Text, Web, ParticleEffect,
   Zone, Model) with offsets, optional script from `data/scripts`. New endpoints
   `GET /api/overte/props`, `POST /api/overte/props/spawn`, MCP tools
   `overte_props_list` / `overte_prop_spawn`. Existing 5 fixtures stay working
   (`overte_fixture_spawn` unchanged). Palette on the map: pick prop, click map to drop.
4. **Docs/onboarding**: dashboard first-run checklist (domain reachable → bridge
   installed → bridge connected → first entity); Help sections for v0.3.0 tools, map,
   controller, props; README tool count/table, pages table, Overte version corrected;
   ONBOARDING "Next" points at map + props; TOOLS.md entries for new tools.

## Non-goals
- No Overte version migration: latest upstream tag is 2026.10.1, already verified.
- No avatar/camera driving (needs Interface).
- No 3D view in the browser.
- No multi-part prop grouping via parenting in v1 (parts spawn independent, like fixtures);
  builder may parent to the first part if live behaviour in agent mode allows — fixture
  notes say localPosition children were fixed, so parenting is allowed but optional.

## Anti-goals
- No simulated data on the map when the bridge is down: show the 503 reason.
- No hardcoded user paths.

## Approaches considered
- Map rendering: (a) SVG in React — chosen, enough for hundreds of entities, easy hit
  testing; (b) canvas — faster but more code; (c) three.js top camera — overkill.
- Catalogue storage: JSON data file (chosen; editable without code) vs Python dict.

## Constraints
- Dialogic responses `{success, message, data}`; annotations MUTATING for spawn.
- Agent mode requires explicit position: map always supplies one.
- Ruff, pyright, biome, tsc clean; unit tests for catalogue load/validation and
  prop spawn routing via the existing fake bridge.

## Left to the builder
Exact prop list and dimensions, colours, palette layout, polling interval (default 3 s,
pausable).

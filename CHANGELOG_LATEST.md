# Latest release notes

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

### Changed
- README, TOOLS, ARCHITECTURE, ONBOARDING, llms.txt, llms-full.txt and the overte-user
  skill brought up to date (23 tools, Overte 2026.10.1, World Map, props).
- Version 0.4.0 in pyproject, mcpb manifest and pyproject, server.json, glama.json,
  `overte_mcp.__version__` (was stuck at 0.2.0) and the native wrapper.

### Fixed
- Content restore no longer trusts the reply to `/api/backups/recover/<id>`: the domain-server
  can drop it while restoring. A dropped reply is tolerated, and success is confirmed by
  `installed_content` (filename and a newer install time); otherwise 502. The restore response
  now carries `installed_content`. Ported from xrcraft.
- Catalogue `ramp` description no longer claims parts only rotate about the vertical axis.

### Not verified live
- Every catalogue prop on Overte 2026.10.1 (especially ParticleEffect, Web, Light parts
  with pitch, Torus orientation), rotation read-back from a real agent, and the map
  against a real domain. Tested in a Linux container against fakes only.


# Troubleshooting

## Tools fail with `bridge_not_connected`
**Cause**: no bridge is connected to the backend.
**Fix (headless)**: `domain-server.exe` and `assignment-client.exe -n 9` running, backend
running on 11110, then `overte_bridge_install` once and poll `overte_bridge_status`.
If it never connects: check the domain admin panel > Content > Scripts lists
`http://127.0.0.1:11110/bridge/overte-mcp-bridge.js`; check the assignment-client log for
`[overte-mcp-bridge agent]` lines; make sure there are enough assignment-client children
(`-n 9`): with fewer, the static assignments take them all and the agent never starts.
**Fix (desktop)**: load `http://127.0.0.1:11110/bridge/overte-mcp-bridge.js` in Interface
(Edit > Running Scripts > Load from URL).

## `overte_domain_status` fails with `domain_unreachable`
**Cause**: nothing answers on the admin port (default 40100).
**Fix**: start `domain-server.exe`. (Before 2026-10-31 this returned fake nodes labeled
`simulated`.)

## Bridge connected but spawn fails with `cannot_rez`
**Cause**: `Entities.canRez()` is false for the bridge's node. `overte_bridge_status`
shows `can_rez: false`.
**Fix**: in the domain admin panel > Security, grant rez rights to the role the bridge
connects as. For the Interface bridge that is your user (`localhost` or a named
user). Agents run by the domain's own assignment-client should have full rights; if
not, record what you changed in STATUS.md.

## `position_required`
**Cause**: the bridge runs headless (agent mode) and has no avatar to place things in
front of. **Fix**: pass `position`.

## `overte_bridge_install` returns 401
**Cause**: admin credentials differ from `OVERTE_ADMIN_USER` / `OVERTE_ADMIN_PASSWORD`
(default admin/admin). **Fix**: set them, or add the script URL by hand in the admin
panel. `scripts/headless_e2e.py` falls back to editing the domain-server's
`config.json` while the domain-server is stopped (backup kept), only when it started
the domain-server itself.

## `overte_domain_status` returns a 401 error
**Cause**: Basic Auth credentials don't match what's set on the
domain-server.
**Fix**: Pass `username`/`password` matching the account created at
`http://localhost:40100/settings`. Local sandbox convention is `admin`/
`admin`.

## Dashboard loads but looks completely unstyled
**Cause**: Historical bug (fixed 2026-07-30) — Tailwind CSS was used
throughout the webapp components but never installed or wired into the Vite
build.
**Fix**: If you're on an old clone, `git pull`, then `cd webapp; bun install`
to pick up the `tailwindcss`/`@tailwindcss/vite` devDependencies, then
restart. If it recurs, check `webapp/package.json` devDependencies,
`webapp/vite.config.ts`'s plugin list, and `webapp/src/index.css`'s
`@import "tailwindcss";` line.

## Entity spawns but I don't see it in Interface
**Cause**: Spawned entities default to `Box` at `[0,0,0]` — you may be
looking somewhere else, or the entity is small/far from your avatar's spawn
point. Also check it was not given a finite lifetime that has run out (see next
item).

## Entity disappeared (after an hour, or after restarting the domain-server)
**Cause**: Script-created entities are *not* temporary by default: on Overte
2026.04.1 and 2026.10.1 they read back `lifetime: -1` and are written to
`models.json.gz` like any other entity (verified live 2026-12-04). An entity
only expires if something gave it a finite `lifetime`:
- `overte_prop_spawn` / the World Map palette with `permanent=False`: every
  part gets `lifetime: 3600` (1 hour).
- World Map Duplicate with the Permanent toggle off: the copy gets 3600 s.
- An explicit `lifetime` in `extra_properties` or a raw `properties` dict.

Entities created less than `persistInterval` (30 s) before the domain-server
was killed may also be missing, because the last autosave did not include them.
**Fix**: Spawn props with `permanent=True` (the default) and leave the World
Map's Permanent toggle on. Read an entity's `lifetime` with
`GET /api/overte/entity/{id}?properties=all` to check.

## VRM avatar loads but has no working joints/animation
**Cause**: Overte does not support VRM as a Model entity format (only FBX,
glTF, OBJ). VRM skeletal data lives in glTF extensions the entity pipeline
doesn't parse, so `Entities.getJointNames()` returns 0.
**Fix**: Convert VRM → GLB with `scripts/vrm_to_glb_converter.py` (Blender
pipeline, preserves armature + MToon textures) and spawn the GLB as a Model
entity instead. Or load the VRM as an avatar via an `.fst` file rather than
as a Model entity.

## Bridge keeps disconnecting / reconnect seems stuck
**Cause**: Interface's QtScript engine doesn't support the browser-standard
timer API — the bridge uses `Script.setTimeout` for reconnect scheduling
(fixed after an earlier compatibility bug).
**Fix**: Confirm you're running a current `scripts/overte-mcp-bridge.js` from
this repo, not an older cached copy inside Interface's script cache.

## `.spz` (Gaussian splat) file won't load / no reader available
**Cause**: this was previously misdiagnosed as "undocumented NGSP v2 binary
format" — that was wrong. The file is SPZ v4, Niantic's official
open-source splat format; "NGSP" is just its magic-byte header.
**Fix**: `git clone https://github.com/nianticlabs/spz.git && cd spz && pip
install .` — this needs a C++ toolchain (MSVC Build Tools) and libz since
it's C++ with Python bindings, not pure Python. Decode directly, then feed
output into `scripts/ply_to_glb.py`. See `STATUS.md`'s 3DGS pipeline section.

# Tool Reference

There is no simulated mode (removed 2026-10-31). A tool either does the real thing
(`source: "live"`) or fails with a reason: `bridge_not_connected` (no bridge),
`domain_unreachable` (no domain-server), `position_required` (headless bridge and no
position given), `cannot_rez` (domain forbids the bridge to create entities), or a 401
auth error.

The bridge runs headless as a domain persistent script (mode `agent`, set up with
`overte_bridge_install`) or inside the desktop Interface client (mode `interface`).

## `overte_domain_status`

Queries a running Overte domain-server's HTTP admin API for connected-node
telemetry and settings.

**Status**: Verified live (2026-07-30) against Overte 2026.04.1.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `host` | str | `"localhost"` | Domain-server host |
| `port` | int | `40100` | Domain-server admin port |
| `username` | str \| None | `None` | HTTP Basic Auth username |
| `password` | str \| None | `None` | HTTP Basic Auth password |

Hits `GET /nodes.json` and `GET /settings.json`. A 401 is a clear auth error; no
domain-server answering is `domain_unreachable` (previously placeholder nodes were
returned with `source: "simulated"`).

## `overte_bridge_status`

Reports whether a bridge is connected and how: `{"connected": bool, "bridge":
{"mode": "agent" | "interface", "version", "can_rez", "has_avatar", ...},
"script_url": str, "installed": bool | null}`. No parameters.

`installed` says whether `script_url` is registered as a domain persistent script (read
from the domain's `/content-settings.json`, the same match install and uninstall use):
`true`/`false`, or `null` when the domain admin API cannot be read (domain down, wrong
admin credentials, an error). A missing domain never makes this call fail. Backends older
than 0.4.0 do not send the field; the dashboard checklist then treats it as unknown.

## `overte_bridge_install`

Registers the bridge as a domain persistent script so an assignment-client runs it
headless. Reads the domain's `/content-settings.json`, appends
`{"url": <script_url>, "num_instances": 1, "pool": ""}` to
`scripts.persistent_scripts` if missing, posts it back. Idempotent (`changed: false`
when already present). The domain-server restarts to apply it; then poll
`overte_bridge_status`.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `script_url` | str \| None | backend `/bridge/overte-mcp-bridge.js` | URL the domain fetches the bridge from |

Admin credentials come from `OVERTE_ADMIN_USER` / `OVERTE_ADMIN_PASSWORD` (default
admin/admin). REST: `POST /api/overte/bridge/install`, `POST
/api/overte/bridge/uninstall`.

## `overte_entity_spawn`

Spawns an entity (Box, Sphere, Web, Model or Light) in-world through the connected
bridge (headless agent or Interface). Returns the real `entity_id`.

**Status**: Verified live (2026-07-30) — spawned a real Box entity, confirmed
in-world.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `name` | str | required | Entity name |
| `type` | str | `"Box"` | `Box`, `Sphere`, `Web`, or `Model` |
| `position` | list[float] | `[0,0,0]` | X, Y, Z coordinates |
| `scale` | list[float] | `[1,1,1]` | X, Y, Z dimensions |
| `model_url` | str \| None | `None` | GLB/FBX resource URL when `type="Model"` |
| `script_url` | str \| None | `None` | JS behavior script to attach on spawn |
| `permanent` | bool | `False` | If `True`, sets `lifetime=-1` so the entity survives a domain-server restart. Script-created entities already default to `lifetime=-1` in Overte 2026.04.1 and 2026.10.1 (verified live 2026-12-04), so they persist either way; the flag just sets it explicitly. Delete what you do not want kept. (`overte_prop_spawn` defaults to `True`; with `False` its parts get a 1 hour lifetime.) |

Requires a connected bridge. Headless (agent mode) has no avatar, so pass a
position; `parent_id="MyAvatar"` only works with an Interface bridge. Without a bridge
the call fails with `bridge_not_connected`; it never returns an invented entity.
`parent_id`, `color`, `intensity`, `is_spotlight` and `falloff_radius` are now
forwarded (the MCP tool used to drop them before reaching the backend).

## `overte_script_inject`

Attaches a JavaScript entity-behavior script to an existing in-world entity.

**Status**: Verified live (2026-07-30) — injected a dance script onto a real
entity, confirmed it animates.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `entity_id` | str | required | Target entity UUID |
| `script_url` | str | required | JavaScript behavior script URL |
| `script_data` | dict | `{}` | Metadata/parameters injected into the script's scope |

Same bridge dependency as `overte_entity_spawn`; fails with `bridge_not_connected`
when there is none.

## `overte_entity_update`

Moves, resizes, re-parents, or toggles an existing in-world entity. Live-only
(bridge required).

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `entity_id` | str | required | Target entity UUID |
| `position` | list[float] \| None | `None` | X, Y, Z translation coordinates |
| `dimensions` | list[float] \| None | `None` | X, Y, Z bounding-box dimensions in meters |
| `parent_id` | str \| None | `None` | Re-parent to a different entity/avatar UUID |
| `visible` | bool \| None | `None` | Show/hide without deleting |
| `intensity` | float \| None | `None` | Light entity brightness |
| `color` | list[float] \| None | `None` | RGB as 0.0-1.0 floats |

## `overte_entity_delete`

Permanently deletes an in-world entity. DESTRUCTIVE, no undo. Live-only.
Parameter: `entity_id` (required).

## `overte_entity_animate`

Loop-animates an entity in place: `spin` (continuous rotation), `bob`
(sinusoidal oscillation), or `bounce` (real drop-and-rebound physics with
per-landing energy loss, not a sine wave). Server-driven repeated WebSocket
updates, not a baked clip — this call blocks for `duration_s`. Live-only.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `entity_id` | str | required | Target entity UUID |
| `mode` | str | `"spin"` | `spin`, `bob`, or `bounce` |
| `axis` | list[float] | `[0,1,0]` | Rotation axis for `spin` (normalized) |
| `speed` | float | `1.0` | Radians/second (`spin`), oscillations/second (`bob`), pace (`bounce`) |
| `amplitude` | float | `0.1` | Peak height above settled position, meters (`bob`/`bounce`) |
| `damping` | float | `0.6` | Energy retained per bounce, 0–1 (`bounce` only) |
| `duration_s` | float | `5.0` | How long to animate before stopping |
| `tick_hz` | float | `10.0` | Update rate over the bridge |

## `overte_nearby_entities`

Finds entities near a point by querying the live world
(`Entities.findEntities`), not just this server's own tracked-entity list.
Live-only.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `position` | list[float] \| None | `None` | Search center; omit to search around the local user |
| `radius` | float | `20.0` | Search radius in meters |
| `entity_type` | str \| None | `None` | Only this type (Box, Sphere, Model, Zone, ...); uses `Entities.findEntitiesByType` |
| `name_contains` | str \| None | `None` | Only names containing this text, case-insensitive |

Other users' avatar entities are not visible to scripts since Overte 2026.10.1.

## `overte_fixture_spawn`

Spawns a preset gripper/manipulation test fixture: `box`, `cup`, `ball`,
`table`, or `chair`. Box/Sphere primitive approximations (Overte has no
cylinder primitive). Multi-part fixtures (table/chair) spawn as several
same-colored Box parts; their entity_ids are all in the response's
`data.entity_ids` list. Live-only.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `fixture` | str | required | `box`, `cup`, `ball`, `table`, or `chair` |
| `position` | list[float] \| None | `None` | Omit to spawn in front of the local user's facing direction |
| `forward_distance` | float | `1.5` | Meters in front of the user when position is omitted |
| `name` | str \| None | `None` | Override the entity name |
| `color` | list[float] | `[1,1,1]` | RGB 0.0-1.0, applied to every part of a multi-part fixture |

## `overte_shutdown`

Orderly self-termination for agents and the fleet launcher. Responds
immediately, then exits the process ~500 ms later so depot writes and
in-flight jobs can flush. Parameter: `confirm` (must be `True`).
REST twin: `POST /api/shutdown`.

## `overte_sampling_assist`

Multi-step planning helper. Sends the goal and this server's tool list to a local LLM
through the backend's `/api/llm` proxy and returns the model's ordered list of tool calls.
Read-only: the plan is advice, nothing in the world changes.

It does not use MCP sampling. FastMCP 4 has no `ctx.sample` (server-initiated sampling is
deprecated in MCP, SEP-2577); the name is kept so existing callers keep working.

Parameters: `goal` (required), `provider` (`ollama`, `lmstudio` or `vllm`), `model`.
Defaults: `OVERTE_MCP_PLAN_PROVIDER` / `OVERTE_MCP_PLAN_MODEL`, else the first running
provider and its first non-embedding model.

Returns `data: {plan, llm_used, provider, model}`. It fails with the reason, and
`plan: null`, when the backend is down, no provider is running, the provider has no chat
model, or the chat call fails. It never returns a canned plan.

Tested against a fake backend and a stand-in Ollama; not yet run against a real model.

## `overte_props_list` / `overte_prop_spawn`

Ready-made props from the catalogue in `data/props/catalogue.json` (27 props in 8
categories: furniture, lighting, signage, nature, fx, navigation, showcase, utility).
`overte_props_list(category=None)` returns each prop with its parts count and whether it
is recolorable; catalogue entries that fail validation are listed in `data.errors` while
the valid ones are still returned. `overte_prop_spawn` creates every part of a prop
around one base point. Live-only; no simulated mode. The dashboard's World Map page uses
the same routes (`GET /api/overte/props`, `POST /api/overte/props/spawn`).

| Parameter (`overte_prop_spawn`) | Type | Default | Description |
|---------------------------------|------|---------|-------------|
| `prop` | str | required | Prop id from `overte_props_list` |
| `position` | list[float] \| None | `None` | Base point (floor under the prop). Headless bridge: required (`position_required`) |
| `yaw` | float | `0.0` | Rotation about the vertical axis, degrees |
| `name` | str \| None | prop name | Entity name |
| `color` | list[float] \| None | `None` | 0.0-1.0 RGB tint; only for recolorable props |
| `permanent` | bool | `True` | `False` gives every part a **1 hour lifetime** (`lifetime=3600`) so test props clean themselves up |

`position`, `yaw` and `color` must be finite numbers: NaN or Infinity is rejected with
422 before anything is spawned. In the catalogue, every part dimension must be finite and
greater than 0, and offsets and angles finite; a part that breaks this is reported in
`errors` and its prop is not offered.

The catalogue and the script depot ship inside the wheel (`overte_mcp/_data`), so a uvx
or pip install lists and spawns props without the repo. A repo checkout uses its own
`data/` instead. On the packaged copy the depot is read-only: creating, editing or
deleting a script (and restoring a backup that contains scripts) returns 409.

If a part fails halfway, the parts already created are deleted and the error names the
failed part. Parts can carry pitch and roll, a script and a server script (resolved from
the script depot). Client `script` URLs are served by this backend at 127.0.0.1 unless `OVERTE_BRIDGE_PUBLIC_URL` is set, so visitors on other machines cannot load them. Text parts take `backgroundColor`/`textColor` (0-255 dicts) in `properties`; `color` is rejected. Not yet verified live on 2026.10.1: ParticleEffect, Web and Light
parts, and the orientation of Torus parts. See `STATUS.md`.

## `overte_library_list` / `overte_library_get` / `overte_library_delete`

Saved items, one JSON file each, in `~/.xr-library/locations` and `~/.xr-library/projects`
(`XR_LIBRARY_DIR` overrides the folder). xrcraft is meant to use the same folder and format. Items that
ship with overte-mcp have `source: "bundled"`; saving one stores your own copy, and deleting
that copy brings the original back. A file that cannot be read is listed in `data.errors`
with a reason and is never overwritten. None of these need Overte to run.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `section` | `"locations"` \| `"projects"` | `"locations"` (list) | Projects can be listed, read and deleted; save with `overte_project_save`; spawning is not built yet |
| `item_id` | str | required (get, delete) | Id from the list |
| `confirm` | bool | `False` (delete) | Must be `True`; there is no undo |

## `overte_project_save`

Save an area of the live world as a project file. An object is saved when its centre is in the
area and between `y_min` and `y_max`; everything attached to it comes along. The world is not
changed. On the World Map page the same is done with "Select area". Needs a bridge running 2.4.0
or later; an older one is refused with a request to restart it. **Not yet tried on a real
domain**, and saved projects cannot be spawned yet.

Run it with `dry_run=True` first: `members` lists what would be saved, and the ground is usually
among them, so pass its id in `exclude`. The answer also has `left_out` (with a reason each),
`notes` (addresses that only work on this computer, inline scripts and links that are not saved)
and `scripts` (every script address the project carries).

Positions are stored relative to the middle of the area's contents at their lowest point. Files
in this server's model, texture and script depots are stored as `depot:...`, so they work from
another port or computer that has the same files. Left out: zones (unless `include_zones`), avatar and
client-only entities, private user data, and models, images or web panels whose address is
hidden, which happens when the bridge may not view asset URLs in the domain. Over 200 objects
nothing is saved.

Without an area only the name, description, notes and tags change.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `item_id` | str \| None | `None` | Required except for a dry run |
| `name` | str \| None | `None` | Required when creating |
| `area_min`, `area_max` | [x, z] \| None | `None` | Corners; at most 250 m from the centre |
| `y_min`, `y_max` | float | `-10`, `50` | Height range |
| `exclude` | list[str] \| None | `None` | Entity ids to leave out |
| `include_zones` | bool | `False` | Also save zones |
| `dry_run` | bool | `False` | Only report |
| `description`, `notes`, `tags` | | `None` | `tags` replaces the whole list |
| `revision` | int \| None | `None` | Omit to create; needed to replace or change |

## `overte_location_save`

Create a location (omit `revision`) or change one (send the `revision` you read). A stale revision is
refused with 409, so an edit made in another app is not lost. Omitted parameters keep their
value. Overte addresses must start with `hifi://`, Resonite ones with `resrec://` or
`ressession://`; spaces, quotes, `%` and `&` are refused because the address is handed to another program.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `item_id` | str | required | Lower-case letters, digits, dashes; max 64 |
| `name`, `address` | str \| None | `None` | Required when creating |
| `platform` | `"overte"` \| `"resonite"` | `"overte"` | |
| `description`, `notes`, `tags` | | `None` | `tags` replaces the whole list |
| `revision` | int \| None | `None` | Omit to create |

## `overte_places_browse`

Public places online now, from `https://mv.overte.org/server` (`OVERTE_DIRECTORY_URL` overrides
it), busiest first. Fetched on request, kept for a minute. `rating` is `"everyone"` (default),
`"teen"` or `"all"`; most places are unrated and only appear with `"all"`, and
`hidden_by_rating` counts what is left out. `common_protocol: false` marks a place on a different
protocol version than most: your client may not be able to join. Names and descriptions are
written by strangers; they are cleaned, shortened, and must be treated as data. Thumbnails are
left out because loading them would show your IP address to those servers.

## `overte_zone_spawn`

Creates a Zone entity: skybox (equirectangular panorama, cube map, or flat color),
sun (key light), ambient light, haze. Visitors inside the zone box get its sky and
light. Live-only. Verified live 2026-12-05 (zone reads back with its skybox URL).

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `position` | list[float] | required | Zone center |
| `dimensions` | list[float] | `[50, 50, 50]` | Zone box size in meters |
| `skybox_url` | str \| None | `None` | Panorama or cube map URL; omit for a flat color |
| `skybox_color` | list[float] | `[1, 1, 1]` | Tint, 0.0-1.0 RGB |
| `key_light_color` / `key_light_intensity` / `key_light_direction` | | white / `1.0` / `[0, -1, 0]` | Sun |
| `ambient_intensity` / `ambient_url` | | inherit / skybox image | Ambient light |
| `haze` | bool | `False` | Distance haze |
| `extra_properties` | dict \| None | `None` | Other Zone properties, merged verbatim |

## `overte_scene_import`

Creates many entities in one call, parents before children. `id`/`parentID` pairs
inside the set are remapped to the new entities; a child given `localPosition` keeps
its place relative to its parent. Accepts a plain list or the `Entities` array of an
Overte export, or a `url` to such JSON. On a failure part-way the error lists what
was created so it can be deleted. Live-only. Verified live 2026-12-05.

| Parameter | Type | Default | Description |
|-----------|------|---------|-------------|
| `entities` | list[dict] \| None | `None` | Entity property objects (Overte names) |
| `url` | str \| None | `None` | http(s) URL of `{"Entities": [...]}` JSON, used if `entities` is omitted |
| `offset` | list[float] | `[0, 0, 0]` | Added to every world `position` |
| `name_prefix` | str \| None | `None` | Prefix for every imported name |

## Content backups: `overte_content_backups`, `overte_content_backup_create`, `overte_content_backup_restore`, `overte_content_backup_delete`

The domain-server's own archives (`/api/backups`): entities (`models.json.gz`), asset
mappings and content settings, including its automatic rolling backups. This is the
live world's content; the older REST-only `/api/overte/backup` only zips this
server's local depots. Restore is DESTRUCTIVE (replaces the current content) and needs
`confirm=True`. Archives flagged `isCorrupted` cannot be restored. Verified live
2026-12-05: create, restore removes an entity created after the backup, delete.

## `overte_domain_permissions` / `overte_domain_permissions_set`

Read and change the standard-rank permissions (`anonymous`, `friends`, `localhost`,
`logged-in`): `id_can_connect`, `id_can_rez`, `id_can_rez_tmp`,
`id_can_rez_avatar_entities`, `id_can_write_to_asset_server`, `id_can_adjust_locks`,
`id_can_kick`, `id_can_replace_content`, `id_can_connect_past_max_capacity`,
`id_can_get_and_set_private_user_data`, `id_can_view_asset_urls`. Flags not given stay
as they are; the change is read back before success is reported (the domain answers
"success" even to writes it drops). The domain restarts to apply it, so the bridge
reconnects. Verified live 2026-12-05.

## `overte_script_status`

Run state and last error of an entity's server script (`serverScripts`), as the
entity-script-server reports it. **Needs the bridge loaded in Interface:** Overte's
`Entities.getServerScriptStatus` needs `EntityScriptClient`, which assignment-client
agents do not have, and calling it there crashes the agent (seen live on 2026.10.1,
2026-12-05). With only the headless agent connected the tool returns
`needs_interface_bridge` and the agent is never asked. Headless alternative: let the
server script write a heartbeat into `userData` (depot example `server-heartbeat.js`)
and read it back. `overte_script_inject(server=True)` attaches a server script.

## Two bridges at once

The headless agent and an Interface bridge can be connected together. World edits go
to the agent; avatar calls (`get_avatar`, fixtures and searches without a position)
and server-script status go to Interface. The bridge script served by this backend
carries a handshake token (stored in `data/.bridge_token`, or `OVERTE_BRIDGE_TOKEN`);
copies without it are refused. It keeps stale bridge copies out; it is not
authentication against anyone who can already fetch the script from this server.

## Why entity/script tools need a bridge at all

Overte's entity-server speaks an internal octree protocol; the domain-server admin API
cannot create entities. Entity work must run in an Overte script engine. This repo's
bridge (`scripts/overte-mcp-bridge.js`) runs either as a headless agent on an
assignment-client (primary) or inside Interface. See `ARCHITECTURE.md` for the
protocol and agent-mode details.

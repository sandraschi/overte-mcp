# Saved projects and locations, shared by overte-mcp and xrcraft - design

Date: 2026-12-22. Status: draft for Sandra's review. Nothing here is built yet.

## Decisions already made (in conversation, 2026-12-22)

- Both apps get the feature. People may install one and not the other, and xrcraft is young.
- The apps share a **file format**, not code. Neither needs the other installed.
- overte-mcp goes first (it has the map and the props). xrcraft follows. Resonite spawning
  comes last, through xrcraft.
- overte-mcp is no longer due for archiving.

## What the user gets

- **Project**: a set of objects saved under a name. Select an area on the map, save it, then
  spawn it anywhere, move it, or remove it, as one unit. Create, read, update, delete.
- **Location**: a saved place with an address, notes and tags. Create, read, update, delete,
  and hop in.
- The same from the dashboard and from MCP tools.

## Non-goals for the first version

- Undo for single props, thumbnails, prompt-to-project, a CC0 model pack. Good follow-ups;
  none of them changes the format below.
- Live sync between a project file and its spawned copies. A copy is independent once spawned.
- Spawning on Resonite from overte-mcp.
- Sharing or downloading projects from a public gallery.

---

## 1. Storage

One folder per user, shared by both apps:

```
~/.xr-library/            XR_LIBRARY_DIR overrides it
  projects/<id>.json
  locations/<id>.json
```

- **Home folder, not `%APPDATA%`.** Apps started by a Store-packaged Windows app can have their
  AppData writes redirected to a private copy. The two apps would then see different
  libraries without any error.
- **One file per item**, so the apps never rewrite each other's data in a common file.
- `id` matches `^[a-z0-9]+(-[a-z0-9]+)*$`, at most 64 characters. Windows device names (`con`,
  `nul`, `com1`...) are refused. The id must equal the file name, or the file is reported as bad.
- Writes go to a temporary file in the same folder, then replace the original.
- `revision` is an integer that goes up by one per save. An update must send the revision it
  started from; a mismatch is a 409. This catches ordinary cross-app edits. It is not a lock:
  two saves in the same instant can still race, and the last one wins.
- One unreadable file is listed with its error and never hides the others (as with props).
- **Bundled examples** ship read-only in `data/projects` and `data/locations`. They are listed
  with `"source": "bundled"`. Changing one means saving a copy into the user folder.

## 2. File format, version 1

### Common fields

| Field | Rule |
|---|---|
| `format` | `"xr-project"` or `"xr-location"` |
| `format_version` | `1`. A higher number is refused with "made by a newer version" |
| `id`, `name` | required |
| `description`, `tags`, `notes` | optional |
| `revision`, `created_at`, `updated_at` | set by the app; UTC, ISO 8601 |

Unknown fields are kept when a file is rewritten, so an older app does not strip a newer one's
data.

### Coordinates

Metres, Y up, right-handed, forward is -Z: Overte's own system. Rotations are unit quaternions
`[x, y, z, w]`. All numbers must be finite.

The project origin is on the floor, in the middle: the centre of the selection's bounding box in
X and Z, and its lowest point in Y. Spawning "at" a point puts the project standing on it.

### Project

```json
{
  "format": "xr-project",
  "format_version": 1,
  "id": "reading-corner",
  "name": "Reading corner",
  "revision": 3,
  "bounds": [3.2, 2.1, 2.4],
  "objects": [
    {
      "id": "lamp-pole",
      "parent": null,
      "kind": "cylinder",
      "name": "Lamp pole",
      "position": [1.2, 0.75, -0.4],
      "rotation": [0, 0, 0, 1],
      "size": [0.05, 1.5, 0.05],
      "color": [0.2, 0.2, 0.2]
    },
    {
      "id": "lamp-light",
      "parent": "lamp-pole",
      "kind": "light",
      "position": [0, 0.8, 0],
      "size": [6, 6, 6],
      "color": [1, 0.9, 0.7],
      "overte": { "intensity": 5 }
    }
  ]
}
```

- `kind`: `box`, `sphere`, `cylinder`, `cone`, `torus`, `light`, `text`, `image`, `web`,
  `model`, `group`, or `overte:<Type>` for anything else (`overte:Zone`,
  `overte:ParticleEffect`).
- `position` and `rotation` are relative to `parent`, or to the project origin when there is
  none. `size` is always in metres and never inherited from the parent.
- `position` is the entity's position property. An unusual `registrationPoint` is kept in the
  `overte` block.
- Typed fields where they apply: `text`; `url` (model, image, web); `script`, `server_script`.
- `color` is 0 to 1, as elsewhere in the API.
- `overte` holds remaining Overte properties, merged last. It may not set anything a typed field
  covers, nor Overte's read-only properties. This is what makes an Overte project come back the
  way it was saved. A later `resonite` block can do the same job.
- Parents must exist and must not form a cycle. At most 200 objects.

### References to local files

Depot files are served from `127.0.0.1`, so their URLs mean nothing on another machine. Saving
turns them into `depot:models/<file>`, `depot:textures/<file>` or `depot:scripts/<file>`, and
spawning turns them back into a URL for the machine doing the spawning. Other `http(s)` URLs are
kept as they are. `file:` and `atp:` URLs are kept but flagged as not portable.

### Location

```json
{
  "format": "xr-location",
  "format_version": 1,
  "id": "home-reading-corner",
  "name": "Home, reading corner",
  "revision": 1,
  "platform": "overte",
  "address": "hifi://localhost:40102/12,0,-4/0,0,0,1",
  "map_view": { "center": [12, 0, -4], "radius": 20 },
  "tags": ["home"]
}
```

- `platform` is `overte` or `resonite`. Each app lists both but only opens its own.
- Allowed address schemes come from a fixed list per platform. Overte accepts only `hifi://`.
  This matters because the address is handed to another program.
- `map_view` is optional. Picking a location with a `map_view` moves the map there, but only if
  it belongs to the domain the bridge is in.

## 3. Spawned copies ("instances")

Moving or removing a copy later needs a record of what belongs to it. The backend's own list of
spawned entities is in memory and is lost at restart, so the record goes in the world:

- Each spawn creates one **anchor**: an invisible Box without collision, at the project origin,
  named `xr-project:<id>#<8 hex>`. Its `userData` holds the project id, revision and object count.
- Top-level objects are parented to the anchor. Moving the anchor moves the copy.
- Members are found by following `parentID` from the anchor. This works after a restart, and in
  the other app too.

**Removing** deletes children before parents and the anchor last, then reads the world again. The
bridge answers "success" to a delete without checking it, so only the re-read counts. If something
is left, the reply names it, and the anchor stays so removal can be retried.

**Undo last spawn** is removing the newest copy.

**Fallback if anchors do not work live** (see spike 1): keep the anchor as the record only, list
the members in it, and move them one by one.

## 4. Saving a selection

1. Selected: entities whose centre is inside the rectangle and the height slice.
2. Descendants of a selected entity are always included, even outside the rectangle. Leaving them
   out would break the object.
3. If a selected entity's parent is not selected, its world position is used instead.
4. Anchors are never saved. Their children are saved as top-level objects, so projects can be
   combined.
5. Zones are left out unless ticked: a domain-wide skybox zone often has its centre in the area.
   Avatar and local entities are always left out.
6. Over 200 objects, nothing is saved and the count is reported.

A spawned copy can be saved back to its own project ("update project from this copy").

**Bridge change (2.4.0; 2.3.0 went to another fix).** `get_entity` waits one second per call for the headless viewer to
settle, so 50 objects would take about 50 seconds. A new `read_entities` action takes a list of
ids and returns full properties, 25 per request so a single message stays small. The wait is in
`find_nearby`: with `full_detail` it asks the server for small distant things too and waits until
the number of entities stops growing (built 2026-12-28). A running agent only loads a new bridge script when it restarts, so
the backend recognises an old one and says "restart the bridge" instead of failing with
"unknown action". xrcraft's bridge (2.1.0) needs the same action.

## 5. Spawning

1. **Preview** changes nothing. It returns the object count, bounds, what will be skipped and why,
   missing depot files, non-portable URLs, and every script the project would attach.
2. **Spawn** takes a position, a yaw, and `permanent` (default true; false means one hour, as for
   props). Parents are created first, reusing the ordering in scene import.
3. If one object fails, everything already created is deleted again. Anything that could not be
   deleted is named in the error, as for props.

**Scripts.** A project file from someone else can carry scripts that run for every visitor.
Scripts from the user's own depot are attached. If any script comes from another address, spawning
is refused unless `allow_external_scripts` is set, and the message lists the addresses. This check
covers scripts in the `overte` block as well.

## 6. Hopping in

- **Dashboard:** a normal `hifi://` link, which the operating system passes to the Overte client.
- **MCP tool:** a new `goto` action, only through the Interface bridge. Without it the tool
  returns the address and says why it could not hop.

After a hop, the Interface bridge is in the new domain. If no headless agent is connected, the
next spawn would land in **someone else's world**. So bridges report their current domain, and
spawning, moving and removing are refused when that differs from the domain being watched, with
both names in the message. An explicit override exists.

**Online status** is `online` or `unknown`, never `offline`: most remote domains do not expose the
admin port, so silence proves nothing. The user asks for it; nothing polls other people's servers.

**Finding places: use Overte's live directory instead of a hand-made list.** The Places app inside
the client reads `GET <directory>/api/v1/places?status=online&per_page=1000`. The default directory
is `https://mv.overte.org/server`, and it is federated, so others can be added. The Places app
reads these fields per place: name, description, thumbnail, maturity, and the domain's
`num_users`, `capacity` and `protocol_version`.

- New read-only route `GET /api/overte/places` and tool `overte_places_browse`, sorted by people
  present, with "save as location".
- Places whose `protocol_version` differs from the installed client cannot be joined, so they are
  marked as incompatible. The client hides them.
- The maturity rating is always shown, and the list starts filtered to the tamest rating.
- Fetched when the page opens or on request, cached for a minute, never polled in the background.
- Directory text is written by strangers: it is shown as plain text and never followed as
  instructions by an agent.
- Checked live on 2026-12-23, 15:36 UTC: 29 places online, **0 people in any of them**, 28 on one
  protocol version. Each place also carries `address` (`host:port/position/orientation`), so it can
  become a location file directly. `maturity` was `everyone`, `teen`, `mature` or `unrated`.
- Since most places are empty most of the time, "people present" alone is a poor sort order. Ties
  sort by whether the place has a real description ("A place in X" is the default text), then name.
- The page also links to Overte's event calendar, because events are when people are there.

This gives `online` status for listed places. The bundled list contains only the local sandbox.

## 7. API and tools (overte-mcp)

| REST | MCP tool | Kind |
|---|---|---|
| `GET /api/overte/library/{projects,locations}` | `overte_library_list` | read-only |
| `GET .../{id}` | `overte_library_get` | read-only |
| `DELETE .../{id}` | `overte_library_delete` (needs `confirm`) | destructive |
| `POST .../projects/save` (area, ids or a copy) | `overte_project_save` | mutating |
| `PUT .../projects/{id}` (name, notes, tags) | same tool, no selection | mutating |
| `POST .../projects/{id}/preview` | `overte_project_spawn` with `dry_run` | read-only |
| `POST .../projects/{id}/spawn` | `overte_project_spawn` | mutating |
| `GET /api/overte/instances` | `overte_project_instances` | read-only |
| `POST /api/overte/instances/{anchor}/move` | `overte_project_move` | mutating |
| `DELETE /api/overte/instances/{anchor}` | `overte_project_remove` (needs `confirm`) | destructive |
| `PUT .../locations/{id}` | `overte_location_save` | mutating |
| `POST .../locations/{id}/go` | `overte_location_go` | mutating |

With `overte_places_browse` that is 11 new tools, 34 in total. Deleting a project file never touches spawned copies.
Import and export are plain file upload and download, with the same validation.

New modules: `library.py` (format, validation, storage), `library_routes.py`, `instances.py`
(anchors, spawn, move, remove). `http_server.py` is over 1,900 lines and gets nothing but the
router registration.

## 8. Dashboard

- **Map:** drag a rectangle to select; a bar shows the count and "Save as project". Copies are
  outlined, and clicking one offers move, remove and "update project".
- **Projects page:** list with search and tags, preview, "place on map", edit, delete, import,
  export.
- **Locations page:** saved places and a "Discover" tab (live directory); add, edit, delete, hop in, "show on map".
- When the bridge is down, the library still works. Only the actions that touch the world are
  disabled, with the reason shown.

## 9. xrcraft

`xrcraft-library`, a new crate, implements sections 1 and 2 independently. Commands mirror the
tools: `library.*`, `overte.project_*`, `overte.location_*`. They take ids, not paths, so the
`--automation-read-root` rule stays as it is. The window gets a list with spawn, move by typed
coordinates, and remove. No map is needed. xrcraft has no depot, so `depot:` references are
reported as missing in the preview.

## 10. Resonite, later

Blocked on xrcraft's first live test against a real client. Then:

- Resonite is left-handed with forward +Z. Conversion: position `(x, y, -z)`, rotation
  `(-x, -y, z, w)`.
- `size` goes into the mesh component, never the slot scale, because scale is inherited there.
- First set: `box`, `sphere`, `group`, then the other shapes, light and text. Models wait until
  the importer keeps UVs. `overte:*` kinds, scripts and web are skipped.
- The preview lists every skipped object before anything spawns.
- A slot replaces the anchor and is named the same way.

## 11. Testing

- **Shared fixtures** in `tests/fixtures/xr-library/`: valid files, invalid files with the
  expected reason, and a coordinate table for the Resonite conversion. xrcraft carries a copy with
  its version noted. Both test suites must accept, refuse and convert the same files.
- **Unit:** validation, storage (revision clash, bad file, reserved names, traversal), selection
  rules, depot references, spawn rollback, script refusal.
- **Bridge harness:** `read_entities` paging, `goto` refused for an agent, reported domain.
- **Round trip:** save, spawn, save again; both files match apart from ids and timestamps, within
  1 mm and 0.1 degree.
- **Live, `just e2e-headless` on Goliath:** the round trip on a real domain, move, remove, and
  finding a copy after a backend restart. Until this passes, STATUS says "not verified live".

## 12. Check these live first

Each takes minutes on Goliath, and the first can change section 3.

1. Does moving an invisible parent from the headless agent move its children, and do reads show
   their new world positions? Does it still hold after a domain restart?
2. Does deleting a parent also delete its children on Overte 2026.10.1?
3. How long does `read_entities` take for 200 objects, and does a page of 25 fit in one message?
4. Does the installed Overte client register `hifi://`, and does a link work while it is already
   running?
5. Which script call hops the client (`location.handleLookupString` is the candidate), and does
   the Interface bridge reconnect afterwards?
6. How does a script read the current domain's id, in both modes?

## 13. Order of work

1. Release 0.4.1 (PR #13, dependency fix) and run the open live checks on the map and props.
2. Section 12 checks; adjust this document.
3. Format, storage and shared fixtures.
4. Bridge 2.4.0, then save (built), then spawn, move and remove, with tools.
5. Dashboard: map selection, Projects page. Release 0.5.0.
6. Locations and hopping in. Release 0.5.1.
7. xrcraft: library crate and commands, then the window list.
8. Resonite spawning, once its live test has passed.

Rough effort with AI assistance: steps 3 to 6 about two to three days, step 7 one to two days.
Live testing on Goliath is the part most likely to stretch this.

## Answered by Sandra (2026-12-22)

1. `~/.xr-library` is the shared folder.
2. Bundled examples: reading corner, small gallery, campfire circle, info point, all from the
   existing 27 props, plus **a comfortable mid-century house over a stream on a wooded slope**.

### The house

An original design in the organic mid-century manner (stone chimney core, stacked cantilevered
terraces, water running underneath), not a copy of Fallingwater. Source: `assets-src/hillside-house/`
(plain Blender Python, runs headless or in Blender through blender-mcp). Look approved
2026-12-23; the Overte version is in `models/hillside-house/` and still needs its first live look:

- Exported as a few GLB models (terrain and stream, structure, interior, one per plant type), so
  it stays far below the 200-object limit. Trees are repeated instances of a few models.
- Simple invisible collision boxes for floors, walls and stairs; Overte would otherwise have to
  collide against dense masonry.
- Live extras as Overte entities: fire particles and warm lights, reusing the prop parts.
- Budget to check on Goliath in VR: about 1 million triangles or fewer in view, textures at most
  1024 px. Built at about 340,000.

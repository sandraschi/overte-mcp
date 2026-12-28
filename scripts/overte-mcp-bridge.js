// overte-mcp-bridge.js
// Bridge between the overte-mcp FastAPI WebSocket hub and an Overte script engine.
//
// Runs in two contexts:
//   agent      - headless: registered as a domain "persistent script" and run by an
//                assignment client (no GUI, no avatar). This is the primary mode.
//   interface  - loaded in the Overte desktop client (Edit > Running Scripts). Optional,
//                useful when you want to watch, and the only mode with MyAvatar.
//
// ES5 only: Overte's script engine is not a browser. Use Script.setTimeout /
// Script.setInterval, never the bare timer globals.
//
// The backend serves this file at /bridge/overte-mcp-bridge.js and rewrites WS_URL to
// point at itself, so the same file works on any host/port.

(function () {
    var BRIDGE_VERSION = "2.4.0";
    var WS_URL = "ws://localhost:11110/api/overte/ws";

    var MODE = (typeof Agent !== "undefined" && typeof MyAvatar === "undefined") ? "agent" : "interface";
    var HAS_VIEWER = (typeof EntityViewer !== "undefined");

    // Agent scripts only "see" entities inside the EntityViewer query volume. Keep a large
    // standing query around the origin and widen/move it on demand for searches.
    var VIEW_CENTER = { x: 0, y: 0, z: 0 };
    var VIEW_RADIUS = 2000;
    var QUERY_SETTLE_MS = 1000;

    var socket = null;
    var backoffMs = 1000;
    var maxBackoffMs = 30000;
    var stopping = false;

    function log(msg) {
        print("[overte-mcp-bridge " + MODE + "] " + msg);
    }

    function canRez() {
        try {
            return !!Entities.canRez();
        } catch (e) {
            return false;
        }
    }

    function queryView(center, radius) {
        if (!HAS_VIEWER) {
            return;
        }
        EntityViewer.setPosition(center || VIEW_CENTER);
        EntityViewer.setCenterRadius(radius || VIEW_RADIUS);
        EntityViewer.queryOctree();
    }

    // Run fn after the viewer has had time to receive entities (agent mode only).
    function afterQuery(center, radius, fn) {
        if (!HAS_VIEWER) {
            fn();
            return;
        }
        queryView(center, radius);
        Script.setTimeout(function () {
            fn();
            queryView(VIEW_CENTER, VIEW_RADIUS);
        }, QUERY_SETTLE_MS);
    }

    // The server leaves out what looks too small from the viewer; each step down halves that
    // limit, so -8 makes it 256 times smaller.
    var FULL_DETAIL = -8;
    var fullReads = 0;

    function setDetail(level) {
        if (typeof EntityViewer.setBoundaryLevelAdjust === "function") {
            EntityViewer.setBoundaryLevelAdjust(level);
        }
    }

    // Run fn(settled) once small things are in too: wait until the number of entities stops
    // growing for a second, or give up after 10 s with settled = false.
    function afterFullQuery(center, radius, fn) {
        if (!HAS_VIEWER) {
            fn(true);
            return;
        }
        var last = -1;
        var same = 0;
        var waited = 0;
        fullReads += 1;
        setDetail(FULL_DETAIL);
        queryView(center, radius);
        var timer = Script.setInterval(function () {
            waited += 500;
            var count = Entities.findEntities(center, radius).length;
            same = count === last ? same + 1 : 0;
            last = count;
            var settled = same >= 2;
            if (!settled && waited < 10000) {
                queryView(center, radius);
                return;
            }
            Script.clearInterval(timer);
            fn(settled);
            fullReads -= 1;
            if (fullReads === 0) {
                setDetail(0);
                queryView(VIEW_CENTER, VIEW_RADIUS);
            }
        }, 500);
    }

    function sendJSON(obj, sock) {
        var target = sock || socket;
        var WS_OPEN = 1;
        if (target && target.readyState === WS_OPEN) {
            try {
                target.send(JSON.stringify(obj));
            } catch (e) {
                log("send error: " + e);
            }
        } else {
            log("cannot send, state=" + (target ? target.readyState : "null"));
        }
    }

    function reply(reqId, sock, fields) {
        var r = { request_id: reqId };
        for (var k in fields) {
            if (fields.hasOwnProperty(k)) {
                r[k] = fields[k];
            }
        }
        sendJSON(r, sock);
    }

    function fail(reqId, sock, message, code) {
        reply(reqId, sock, { status: "error", message: String(message), code: code || "bridge_error" });
    }

    // Is the entity known to this script?
    function known(id) {
        var p = Entities.getEntityProperties(id, ["type"]);
        return !!(p && p.type && p.type !== "Unknown");
    }

    // Where entities were placed or last seen, by id. The entity server leaves out what looks
    // too small from the viewer, so a small thing far away is only received from close by.
    var seenAt = {};

    // Run found() once the entity is known here, else answer not_found. Overte ignores an edit
    // or delete of an entity the script has not received, without any error.
    function withEntity(reqId, sock, id, found) {
        function look(center, radius, otherwise) {
            afterQuery(center, radius, function () {
                try {
                    if (known(id)) {
                        found();
                    } else {
                        otherwise();
                    }
                } catch (err) {
                    fail(reqId, sock, err);
                }
            });
        }
        function wide() {
            look(null, null, function () {
                fail(reqId, sock, "entity " + id + " not found. If it is small and far from the origin, search near it first (find nearby), then try again.", "not_found");
            });
        }
        if (HAS_VIEWER && seenAt[id]) {
            look(seenAt[id], 10, wide);
        } else {
            wide();
        }
    }

    function hello(sock) {
        sendJSON({
            type: "hello",
            mode: MODE,
            version: BRIDGE_VERSION,
            can_rez: canRez(),
            has_avatar: MODE === "interface",
            servers_exist: (function () { try { return !!Entities.serversExist(); } catch (e) { return false; } })()
        }, sock);
    }

    function handleMessage(msg, sock) {
        var action = msg.action;
        var reqId = msg.request_id;

        if (action === "ping") {
            reply(reqId, sock, { status: "success", mode: MODE, version: BRIDGE_VERSION, can_rez: canRez() });
            return;
        }

        if (action === "spawn") {
            try {
                var props = msg.properties || {};
                if (props.lifetime === null) {
                    delete props.lifetime;
                }
                // A child placed relative to its parent needs no world position.
                var placed = props.position || (props.parentID && props.localPosition);
                if (!placed) {
                    if (MODE === "interface") {
                        var front = Vec3.multiplyQbyV(MyAvatar.orientation, { x: 0, y: 0, z: -2 });
                        props.position = Vec3.sum(MyAvatar.position, front);
                    } else {
                        fail(reqId, sock, "position is required in agent mode (there is no avatar to place it in front of)", "position_required");
                        return;
                    }
                }
                if (!canRez()) {
                    fail(reqId, sock, "this script may not create entities in this domain (Entities.canRez() is false); check the domain's permissions", "cannot_rez");
                    return;
                }
                var newId = Entities.addEntity(props);
                if (!newId || newId === "{00000000-0000-0000-0000-000000000000}") {
                    fail(reqId, sock, "Entities.addEntity returned no id", "spawn_failed");
                    return;
                }
                if (props.position) {
                    seenAt[newId] = props.position;
                }
                reply(reqId, sock, { status: "success", entity_id: newId, mode: MODE });
            } catch (err) {
                fail(reqId, sock, err);
            }
            return;
        }

        if (action === "get_avatar") {
            if (MODE !== "interface") {
                fail(reqId, sock, "no avatar in agent mode; pass an explicit position instead", "no_avatar");
                return;
            }
            reply(reqId, sock, { status: "success", position: MyAvatar.position, orientation: MyAvatar.orientation });
            return;
        }

        if (action === "update") {
            withEntity(reqId, sock, msg.entity_id, function () {
                var change = msg.properties || {};
                Entities.editEntity(msg.entity_id, change);
                if (change.position) {
                    seenAt[msg.entity_id] = change.position;
                }
                reply(reqId, sock, { status: "success" });
            });
            return;
        }

        if (action === "delete") {
            withEntity(reqId, sock, msg.entity_id, function () {
                Entities.deleteEntity(msg.entity_id);
                Script.setTimeout(function () {
                    if (known(msg.entity_id)) {
                        fail(reqId, sock, "entity " + msg.entity_id + " is still there; it may be locked", "not_deleted");
                    } else {
                        delete seenAt[msg.entity_id];
                        reply(reqId, sock, { status: "success" });
                    }
                }, 300);
            });
            return;
        }

        if (action === "get_entity") {
            withEntity(reqId, sock, msg.entity_id, function () {
                var wanted = msg.properties || ["name", "type", "position", "rotation", "dimensions", "parentID", "visible", "intensity", "color", "lifetime"];
                var props = wanted.length ? Entities.getEntityProperties(msg.entity_id, wanted)
                                          : Entities.getEntityProperties(msg.entity_id);
                reply(reqId, sock, { status: "success", properties: props });
            });
            return;
        }

        if (action === "find_nearby") {
            var center = msg.position;
            if (!center) {
                if (MODE === "interface") {
                    center = MyAvatar.position;
                } else {
                    center = { x: 0, y: 0, z: 0 };
                }
            }
            var radius = msg.radius || 20;
            var wantName = msg.name_contains ? String(msg.name_contains).toLowerCase() : null;
            var search = msg.full_detail ? afterFullQuery : afterQuery;
            search(center, Math.max(radius, 10), function (settled) {
                try {
                    var ids = msg.entity_type ? Entities.findEntitiesByType(msg.entity_type, center, radius)
                                              : Entities.findEntities(center, radius);
                    var items = [];
                    for (var i = 0; i < ids.length; i++) {
                        var p = Entities.getEntityProperties(ids[i], ["name", "type", "position", "rotation", "dimensions", "modelURL", "lifetime", "parentID"]);
                        if (wantName && String(p.name || "").toLowerCase().indexOf(wantName) < 0) {
                            continue;
                        }
                        seenAt[ids[i]] = p.position;
                        items.push({ id: ids[i], name: p.name, type: p.type, position: p.position,
                                     rotation: p.rotation, dimensions: p.dimensions, modelURL: p.modelURL, lifetime: p.lifetime,
                                     parentID: p.parentID });
                    }
                    reply(reqId, sock, { status: "success", items: items, settled: settled !== false });
                } catch (err) {
                    fail(reqId, sock, err);
                }
            });
            return;
        }

        // Every property of entities this script already knows; find_nearby comes first.
        if (action === "read_entities") {
            try {
                var entities = [];
                var missing = [];
                var ids = msg.ids || [];
                for (var j = 0; j < ids.length; j++) {
                    if (!known(ids[j])) {
                        missing.push(ids[j]);
                        continue;
                    }
                    var all = Entities.getEntityProperties(ids[j]);
                    all.id = ids[j];
                    entities.push(all);
                }
                var urls = typeof Entities.canViewAssetURLs !== "function" || !!Entities.canViewAssetURLs();
                reply(reqId, sock, { status: "success", entities: entities, missing: missing, can_view_urls: urls });
            } catch (err) {
                fail(reqId, sock, err);
            }
            return;
        }

        if (action === "inject") {
            try {
                var edit = { userData: JSON.stringify(msg.script_data || {}) };
                if (msg.server) {
                    edit.serverScripts = msg.script_url;
                } else {
                    edit.script = msg.script_url;
                }
                Entities.editEntity(msg.entity_id, edit);
                reply(reqId, sock, { status: "success", server: !!msg.server });
            } catch (err) {
                fail(reqId, sock, err);
            }
            return;
        }

        if (action === "server_script_status") {
            if (MODE !== "interface") {
                // Entities.getServerScriptStatus needs EntityScriptClient, which agents do not
                // have: calling it crashes the agent (seen live on Overte 2026.10.1).
                fail(reqId, sock, "server script status needs the Interface bridge; agents cannot query it", "needs_interface");
                return;
            }
            try {
                var answered = false;
                var ok = Entities.getServerScriptStatus(msg.entity_id, function (success, isRunning, status, errorInfo) {
                    answered = true;
                    if (!success) {
                        fail(reqId, sock, "entity-script-server did not answer for " + msg.entity_id, "no_status");
                        return;
                    }
                    reply(reqId, sock, { status: "success", is_running: !!isRunning,
                                         script_status: String(status || ""), error_info: String(errorInfo || "") });
                });
                if (ok === false && !answered) {
                    fail(reqId, sock, "getServerScriptStatus refused the request (no entity-script-server?)", "no_status");
                }
            } catch (err) {
                fail(reqId, sock, err);
            }
            return;
        }

        fail(reqId, sock, "Unknown action: " + action, "unknown_action");
    }

    function connect() {
        if (stopping) {
            return;
        }
        log("connecting to " + WS_URL);
        socket = new WebSocket(WS_URL);

        socket.onopen = function () {
            log("connected (bridge " + BRIDGE_VERSION + ", can_rez=" + canRez() + ")");
            backoffMs = 1000;
            hello(socket);
        };

        socket.onmessage = function (event) {
            var sock = socket;
            var message;
            try {
                message = JSON.parse(event.data);
            } catch (e) {
                log("bad message: " + e);
                return;
            }
            handleMessage(message, sock);
        };

        socket.onclose = function () {
            if (stopping) {
                return;
            }
            log("socket closed, reconnecting in " + backoffMs + " ms");
            Script.setTimeout(connect, backoffMs);
            backoffMs = Math.min(backoffMs * 2, maxBackoffMs);
        };

        socket.onerror = function (error) {
            log("socket error: " + error);
        };
    }

    // In agent mode, wait for the entity server before connecting so the first command
    // does not race the domain handshake.
    function start() {
        if (MODE === "agent") {
            var waited = 0;
            var timer = Script.setInterval(function () {
                waited += 500;
                var ready = false;
                try {
                    ready = Entities.serversExist();
                } catch (e) {
                    ready = false;
                }
                if (ready || waited >= 30000) {
                    Script.clearInterval(timer);
                    if (!ready) {
                        log("entity server not visible after 30 s, connecting anyway");
                    }
                    queryView(VIEW_CENTER, VIEW_RADIUS);
                    // Re-query periodically so entities created elsewhere stay visible.
                    Script.setInterval(function () {
                        if (fullReads === 0) {
                            queryView(VIEW_CENTER, VIEW_RADIUS);
                        }
                    }, 5000);
                    connect();
                }
            }, 500);
        } else {
            connect();
        }
    }

    Script.scriptEnding.connect(function () {
        stopping = true;
        log("shutting down");
        if (socket) {
            socket.close();
        }
    });

    start();
})();

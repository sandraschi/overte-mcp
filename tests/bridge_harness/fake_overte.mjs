// Test double for an Overte assignment-client agent script engine (NOT Overte).
// Provides Agent, Entities, EntityViewer, Script, Vec3 and WebSocket with Overte-like
// semantics, including "agents only see entities inside the EntityViewer query".
const src = await (await fetch(process.env.BRIDGE_URL)).text();
const world = new Map();       // id -> props (server truth)
const visible = new Set();     // ids the agent currently "sees"
let view = { pos: {x:0,y:0,z:0}, r: 0, lod: 0 };
let n = 0;
const dist = (a,b) => Math.hypot(a.x-b.x, a.y-b.y, a.z-b.z);
// world position; children are placed by localPosition (rotation of the parent is ignored here)
const at = (e) => { const p = e.parentID && world.get(e.parentID); if (!p) return e.position; const a = at(p), l = e.localPosition || {x:0,y:0,z:0}; return {x: a.x+l.x, y: a.y+l.y, z: a.z+l.z}; };
// like DiffTraversal::View::computePriority: small and far away is left out, 2^lod scales the limit
const bigEnough = (e) => { const d = e.dimensions || {x:1,y:1,z:1}; return Math.hypot(d.x,d.y,d.z) / 2 / (dist(at(e), view.pos) + 0.001) > 0.02 * 2 ** view.lod; };
const Entities = {
  serversExist: () => true,
  canRez: () => true,
  addEntity(p) { const id = `{e${++n}}`; world.set(id, {rotation: {x:0,y:0,z:0,w:1}, ...p, type: p.type}); visible.add(id); return id; },
  editEntity(id, p) { if (world.has(id)) Object.assign(world.get(id), p); },
  deleteEntity(id) { world.delete(id); visible.delete(id); },
  canViewAssetURLs: () => true,
  getEntityProperties(id, wanted) { if (!visible.has(id) || !world.has(id)) return { type: "Unknown" }; const e = { id, localPosition: world.get(id).position, ...world.get(id), position: at(world.get(id)) }; if (!wanted || !wanted.length) return {...e}; const o = {}; for (const k of wanted) o[k] = e[k]; return o; },
  findEntities(c, r) { return [...visible].filter(id => world.has(id) && at(world.get(id)) && dist(at(world.get(id)), c) <= r); },
};
const EntityViewer = {
  setPosition(p) { view.pos = p; }, setCenterRadius(r) { view.r = r; },
  queryOctree() { setTimeout(() => { for (const [id, e] of world) if (at(e) && dist(at(e), view.pos) <= view.r && bigEnough(e)) visible.add(id); }, 200); },
  setBoundaryLevelAdjust(n) { view.lod = n; },
};
// an entity created "elsewhere" that the agent must discover via the viewer
world.set("{pebble}", { type: "Sphere", name: "pebble", position: {x: 60, y: 0, z: 18}, dimensions: {x: 0.05, y: 0.05, z: 0.05} });
world.set("{external}", { type: "Sphere", name: "external", position: {x: 500, y: 0, z: 0} });
const Script = { setTimeout, setInterval, clearInterval, scriptEnding: { connect() {} } };
const Agent = {};
globalThis.print = (m) => console.log(m);
new Function("Agent","Entities","EntityViewer","Script","WebSocket","Vec3", src)(Agent, Entities, EntityViewer, Script, WebSocket, {});
setTimeout(() => process.exit(0), 120000);

// Headless smoke test for the World Map page. Starts the Vite dev server,
// mocks the backend via page.route, drives the page, writes reports/map-smoke.png.
// Run from the repo root:  node scripts/map-smoke.mjs
import { mkdirSync } from "node:fs";
import path from "node:path";
import {
  PORT,
  check,
  crashed,
  finish,
  fulfillJson,
  fulfillPreflight,
  happensWithin,
  launchBrowser,
  root,
  startDevServer,
  waitFor,
} from "./smoke-lib.mjs";

const ENTITIES = [
  {
    id: "box-1",
    name: "Test Box",
    type: "Box",
    position: { x: 0, y: 1, z: 0 },
    dimensions: { x: 2, y: 1, z: 2 },
    rotation: { x: 0, y: 0, z: 0, w: 1 },
  },
  {
    id: "sphere-1",
    name: "Test Sphere",
    type: "Sphere",
    position: { x: 5, y: 1, z: 3 },
    dimensions: { x: 1.5, y: 1.5, z: 1.5 },
    rotation: { x: 0, y: 0, z: 0, w: 1 },
  },
  {
    id: "zone-1",
    name: "Test Zone",
    type: "Zone",
    position: { x: 0, y: 5, z: 0 },
    dimensions: { x: 16, y: 10, z: 12 },
    rotation: { x: 0, y: 0.2588, z: 0, w: 0.9659 },
  },
  // Above the default Y slice (-10..50): returned by the bridge, never drawn by default.
  {
    id: "sky-1",
    name: "Sky Box",
    type: "Box",
    position: { x: 1, y: 100, z: 1 },
    dimensions: { x: 1, y: 1, z: 1 },
    rotation: { x: 0, y: 0, z: 0, w: 1 },
  },
];
const PROPS = {
  props: [
    { id: "bench", name: "Park Bench", category: "furniture", description: "A bench", parts: [{}], recolorable: true },
    { id: "lamp", name: "Street Lamp", category: "lighting", description: "A lamp", parts: [{}, {}], recolorable: false },
  ],
  errors: [],
  categories: ["furniture", "lighting"],
};
const DUP_SKIPPED = ["id", "created", "localDimensions", "itemName", "actionData"];

try {
  await startDevServer();
  const browser = await launchBrowser();
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();

  const consoleErrors = [];
  page.on("console", (m) => {
    if (m.type() === "error" && !m.text().includes("status of 503")) consoleErrors.push(m.text());
  });
  page.on("pageerror", (e) => consoleErrors.push(String(e)));

  let nearbyDown = false;
  const nearbyAt = [];
  const nearbyBodies = [];
  const updates = [];
  const spawns = [];
  const dupSpawns = [];
  const unexpected = [];
  await page.route("**/api/**", async (route) => {
    const req = route.request();
    const p = new URL(req.url()).pathname;
    const json = (status, body) => fulfillJson(route, status, body);
    if (req.method() === "OPTIONS") return fulfillPreflight(route);
    if (p === "/api/overte/nearby") {
      nearbyAt.push(Date.now());
      nearbyBodies.push(req.postDataJSON());
      return nearbyDown
        ? json(503, { detail: "bridge_not_connected: no Interface or headless bridge attached" })
        : json(200, { items: ENTITIES, count: ENTITIES.length });
    }
    if (p === "/api/overte/entity/box-1")
      return json(200, {
        properties: {
          id: "box-1",
          created: "2026-01-01T00:00:00Z",
          type: "Shape",
          shape: "Cylinder",
          text: "hi",
          backgroundColor: { red: 1, green: 2, blue: 3 },
          dimensions: { x: 2, y: 1, z: 2 },
          localDimensions: { x: 2, y: 1, z: 2 },
          itemName: "Certified Box",
          actionData: "AAAA",
          color: { red: 255, green: 0, blue: 0 },
        },
      });
    if (p === "/api/overte/spawn") {
      dupSpawns.push(req.postDataJSON());
      return json(200, { entity_id: "dup-1" });
    }
    if (p === "/api/overte/props") return json(200, PROPS);
    if (p === "/api/overte/update") {
      updates.push(req.postDataJSON());
      return json(200, { status: "success" });
    }
    if (p === "/api/overte/props/spawn") {
      spawns.push(req.postDataJSON());
      return json(200, { entity_ids: ["new-1"] });
    }
    unexpected.push(`${req.method()} ${p}`);
    return json(404, { detail: "unmocked" });
  });

  const drawn = () => page.locator("[data-testid=map-entity]").count();
  const isDrawn = (id) => page.locator(`[data-testid=map-entity][data-entity-id="${id}"]`).count();

  await page.goto(`http://127.0.0.1:${PORT}/map`);

  // 1. three entities inside the slice
  await waitFor(async () => (await drawn()) === 3, 8000);
  const n = await drawn();
  check("renders 3 map-entity elements", n === 3, `got ${n}`);

  // 1b. Y slice: the entity at y=100 is outside -10..50 and not drawn; widening shows it
  check("entity outside the Y slice is not drawn", (await isDrawn("sky-1")) === 0);
  await page.getByLabel("Y max").fill("200");
  check(
    "raising Y max to 200 draws it",
    await waitFor(async () => (await isDrawn("sky-1")) === 1, 3000),
  );
  await page.getByLabel("Y max").fill("50");
  check(
    "lowering Y max back to 50 hides it again",
    await waitFor(async () => (await isDrawn("sky-1")) === 0 && (await drawn()) === 3, 3000),
  );

  // 1c. Pause: no nearby request for 4 s while paused, polling resumes after
  await page.locator("[data-testid=pause-btn]").click();
  await waitFor(async () => (await page.locator("[data-testid=pause-btn]").getAttribute("aria-pressed")) === "true", 2000);
  const pausedAt = nearbyAt.length;
  const pollWhilePaused = await happensWithin(() => nearbyAt.length > pausedAt, 4000);
  check("no nearby request while paused for 4 s", !pollWhilePaused, `${nearbyAt.length - pausedAt} request(s)`);
  await page.locator("[data-testid=pause-btn]").click();
  const resumedAt = nearbyAt.length;
  check("polling resumes after Resume", await waitFor(() => nearbyAt.length > resumedAt, 6000));

  // 1d. committed inputs: focus + blur after a pan does not recentre; radius clamps
  const svgEl = page.locator("[data-testid=map-svg]");
  const viewOf = async () => JSON.parse(await svgEl.getAttribute("data-view"));
  const sb = await svgEl.boundingBox();
  await page.mouse.move(sb.x + sb.width * 0.5, sb.y + sb.height * 0.2);
  await page.mouse.down();
  await page.mouse.move(sb.x + sb.width * 0.3, sb.y + sb.height * 0.3, { steps: 5 });
  await page.mouse.up();
  const panned = await viewOf();
  await page.getByLabel("Centre X").focus();
  await page.getByLabel("Centre X").blur();
  const after = await viewOf();
  check(
    "focusing and blurring Centre X after a pan does not recentre",
    panned.cx !== 0 && after.cx === panned.cx && after.cz === panned.cz,
    `panned ${panned.cx},${panned.cz} after ${after.cx},${after.cz}`,
  );
  await page.getByLabel("Radius").fill("1000");
  await page.getByLabel("Radius").press("Enter");
  check(
    "radius 1000 is clamped to 500 and queried",
    await waitFor(() => nearbyBodies.some((b) => b.radius === 500), 3000),
    JSON.stringify(nearbyBodies.at(-1)),
  );
  await page.getByLabel("Radius").fill("1000");
  await page.getByLabel("Radius").press("Enter");
  check(
    'radius "1000" when already 500 shows "500"',
    await waitFor(async () => (await page.getByLabel("Radius").inputValue()) === "500", 2000),
    await page.getByLabel("Radius").inputValue(),
  );

  // 2. select the box
  try {
    await page.locator('[data-testid=map-entity][data-entity-id="box-1"]').click({ timeout: 3000 });
    const txt = (await page.locator("[data-testid=selection-panel]").textContent({ timeout: 3000 })) ?? "";
    check("clicking Box shows its name in selection-panel", txt.includes("Test Box"), txt.slice(0, 80));
  } catch (e) {
    check("clicking Box shows its name in selection-panel", false, String(e).split("\n")[0]);
  }

  // 3. d nudges +x by step
  await page.keyboard.press("d");
  await waitFor(() => updates.length > 0, 3000);
  const u = updates[0];
  check(
    "pressing d POSTs update with x + step",
    !!u && u.entity_id === "box-1" && Math.abs(u.position[0] - 0.5) < 1e-6 && u.position[1] === 1 && u.position[2] === 0,
    JSON.stringify(u),
  );

  // 4. typing in the props search sends no update
  const before = updates.length;
  await page.locator("[data-testid=prop-search]").click();
  await page.keyboard.type("dddd");
  check("typing d in the props search box sends no update", !(await happensWithin(() => updates.length > before, 500)));
  check(
    "search box keeps typed text",
    (await page.locator("[data-testid=prop-search]").inputValue()) === "dddd",
  );
  await page.locator("[data-testid=prop-search]").fill("");

  // 4b. Duplicate copies the fetched properties, minus instance/certificate/local ones
  await page.getByRole("button", { name: /Duplicate/ }).click();
  await waitFor(() => dupSpawns.length > 0, 3000);
  const d = dupSpawns[0];
  check(
    "Duplicate spawns with fetched properties at +1 x",
    !!d && d.extra_properties?.shape === "Cylinder" && d.extra_properties?.text === "hi" && Math.abs(d.position[0] - 1) < 1e-6,
    JSON.stringify(d),
  );
  const leaked = DUP_SKIPPED.filter((k) => d?.extra_properties && k in d.extra_properties);
  check(`Duplicate sends none of ${DUP_SKIPPED.join(", ")}`, !!d && leaked.length === 0, `sent ${leaked}`);

  // 5. arm a prop, click the map
  await page.locator('[data-testid=prop-item][data-prop-id="bench"]').click();
  const svg = page.locator("[data-testid=map-svg]");
  const box = await svg.boundingBox();
  const view = JSON.parse(await svg.getAttribute("data-view"));
  const cx = box.x + box.width * 0.1;
  const cy = box.y + box.height * 0.9;
  await page.mouse.click(cx, cy);
  await waitFor(() => spawns.length > 0, 3000);
  const expX = view.cx + (cx - box.x - view.width / 2) / view.scale;
  const expZ = view.cz + (cy - box.y - view.height / 2) / view.scale;
  const s = spawns[0];
  check(
    "arming a prop and clicking the map POSTs /props/spawn near the click",
    !!s && s.prop === "bench" && Math.abs(s.position[0] - expX) < 0.5 && Math.abs(s.position[2] - expZ) < 0.5,
    `${JSON.stringify(s)} expected x=${expX.toFixed(2)} z=${expZ.toFixed(2)}`,
  );

  check("prop spawn is permanent by default", spawns[0]?.permanent === true, JSON.stringify(spawns[0]));

  // 6. bridge goes down
  nearbyDown = true;
  await page.waitForSelector("[data-testid=map-banner]", { timeout: 8000 }).catch(() => {});
  const banner = (await page.locator("[data-testid=map-banner]").first().textContent().catch(() => "")) ?? "";
  const still = await drawn();
  check('503 shows "Bridge not connected" banner', banner.includes("Bridge not connected"), banner);
  check("entities stay drawn during the outage", still === 3, `got ${still}`);

  mkdirSync(path.join(root, "reports"), { recursive: true });
  await page.screenshot({ path: path.join(root, "reports", "map-smoke.png") });

  check("no unmocked API calls", unexpected.length === 0, unexpected.join(", "));
  check("no console errors", consoleErrors.length === 0, consoleErrors.join(" | "));
} catch (e) {
  crashed(e);
}
await finish();

// Headless smoke test for the World Map page. Starts the Vite dev server,
// mocks the backend via page.route, drives the page, writes reports/map-smoke.png.
// Run from the repo root:  node scripts/map-smoke.mjs
import { spawn } from "node:child_process";
import { mkdirSync } from "node:fs";
import net from "node:net";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

// Playwright is installed globally; ESM imports ignore NODE_PATH, require does not.
const { chromium } = createRequire(import.meta.url)("playwright");

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const PORT = 11111;
const results = [];
const check = (name, ok, detail = "") => {
  results.push(ok);
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${ok ? "" : detail ? ` -- ${detail}` : ""}`);
};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

function portOpen() {
  return new Promise((resolve) => {
    const s = net.connect(PORT, "127.0.0.1");
    s.on("connect", () => (s.destroy(), resolve(true)));
    s.on("error", () => resolve(false));
  });
}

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
];
const PROPS = {
  props: [
    { id: "bench", name: "Park Bench", category: "furniture", description: "A bench", parts: [{}], recolorable: true },
    { id: "lamp", name: "Street Lamp", category: "lighting", description: "A lamp", parts: [{}, {}], recolorable: false },
  ],
  errors: [],
  categories: ["furniture", "lighting"],
};

const dev = spawn("bun", ["run", "dev", "--port", String(PORT), "--strictPort"], {
  cwd: path.join(root, "webapp"),
  stdio: "ignore",
  detached: true,
});
const killDev = () => {
  try {
    process.kill(-dev.pid, "SIGTERM");
  } catch {}
};
process.on("exit", killDev);
for (const sig of ["SIGINT", "SIGTERM"])
  process.on(sig, () => {
    killDev();
    process.exit(130);
  });

let browser;
try {
  for (let i = 0; i < 100 && !(await portOpen()); i++) await sleep(200);
  if (!(await portOpen())) throw new Error("dev server did not start");

  browser = await chromium.launch({ headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 900 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();

  const consoleErrors = [];
  page.on("console", (m) => {
    if (m.type() === "error" && !m.text().includes("status of 503")) consoleErrors.push(m.text());
  });
  page.on("pageerror", (e) => consoleErrors.push(String(e)));

  let nearbyDown = false;
  const updates = [];
  const spawns = [];
  const dupSpawns = [];
  const unexpected = [];
  await page.route("**/api/**", async (route) => {
    const req = route.request();
    const p = new URL(req.url()).pathname;
    const json = (status, body) =>
      route.fulfill({
        status,
        contentType: "application/json",
        headers: { "access-control-allow-origin": "*" },
        body: JSON.stringify(body),
      });
    if (req.method() === "OPTIONS")
      return route.fulfill({
        status: 204,
        headers: {
          "access-control-allow-origin": "*",
          "access-control-allow-headers": "*",
          "access-control-allow-methods": "*",
        },
      });
    if (p === "/api/overte/nearby")
      return nearbyDown
        ? json(503, { detail: "bridge_not_connected: no Interface or headless bridge attached" })
        : json(200, { items: ENTITIES, count: ENTITIES.length });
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

  await page.goto(`http://127.0.0.1:${PORT}/map`);

  // 1. three entities
  let n = 0;
  try {
    await page.waitForSelector('[data-testid=map-entity]', { timeout: 8000 });
    await sleep(300);
    n = await page.locator("[data-testid=map-entity]").count();
  } catch {}
  check("renders 3 map-entity elements", n === 3, `got ${n}`);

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
  await sleep(400);
  const u = updates[0];
  check(
    "pressing d POSTs update with x + step",
    !!u && u.entity_id === "box-1" && Math.abs(u.position[0] - 0.5) < 1e-6 && u.position[1] === 1 && u.position[2] === 0,
    JSON.stringify(u),
  );

  // 4. typing in the props search sends no update
  const before = updates.length;
  await page.locator('[data-testid=prop-search]').click();
  await page.keyboard.type("dddd");
  await sleep(300);
  check("typing d in the props search box sends no update", updates.length === before);
  check(
    "search box keeps typed text",
    (await page.locator("[data-testid=prop-search]").inputValue()) === "dddd",
  );
  await page.locator("[data-testid=prop-search]").fill("");

  // 4b. Duplicate copies the fetched properties
  await page.getByRole("button", { name: /Duplicate/ }).click();
  await sleep(500);
  const d = dupSpawns[0];
  check(
    "Duplicate spawns with fetched properties, +1 x, no id/created",
    !!d &&
      d.extra_properties?.shape === "Cylinder" &&
      d.extra_properties?.text === "hi" &&
      !("id" in d.extra_properties) &&
      !("created" in d.extra_properties) &&
      Math.abs(d.position[0] - 1) < 1e-6,
    JSON.stringify(d),
  );

  // 5. arm a prop, click the map
  await page.locator('[data-testid=prop-item][data-prop-id="bench"]').click();
  const svg = page.locator("[data-testid=map-svg]");
  const box = await svg.boundingBox();
  const view = JSON.parse(await svg.getAttribute("data-view"));
  const cx = box.x + box.width * 0.1;
  const cy = box.y + box.height * 0.9;
  await page.mouse.click(cx, cy);
  await sleep(500);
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
  const still = await page.locator("[data-testid=map-entity]").count();
  check('503 shows "Bridge not connected" banner', banner.includes("Bridge not connected"), banner);
  check("entities stay drawn during the outage", still === 3, `got ${still}`);

  mkdirSync(path.join(root, "reports"), { recursive: true });
  await page.screenshot({ path: path.join(root, "reports", "map-smoke.png") });

  check("no unmocked API calls", unexpected.length === 0, unexpected.join(", "));
  check("no console errors", consoleErrors.length === 0, consoleErrors.join(" | "));
} catch (e) {
  console.log(`FAIL  smoke crashed -- ${e}`);
  results.push(false);
} finally {
  await browser?.close();
  killDev();
}
const failed = results.filter((r) => !r).length;
console.log(failed ? `\n${failed} check(s) failed` : "\nall checks passed");
process.exit(failed ? 1 : 0);

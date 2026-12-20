// Headless smoke test for the dashboard first-run checklist. Starts the Vite dev
// server, mocks the backend via page.route, writes reports/dashboard-smoke.png.
// Run from the repo root:  node scripts/dashboard-smoke.mjs
import { spawn } from "node:child_process";
import { mkdirSync } from "node:fs";
import net from "node:net";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

const { chromium } = createRequire(import.meta.url)("playwright");

const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
const PORT = 11111;
const URL_ = `http://127.0.0.1:${PORT}/`;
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

const DOMAIN = {
  status: "success",
  source: "live",
  domain: { host: "localhost", port: 40100, nodes: [{ type: "agent", uuid: "a" }], settings: {} },
};

let browser;
try {
  for (let i = 0; i < 100 && !(await portOpen()); i++) await sleep(200);
  if (!(await portOpen())) throw new Error("dev server did not start");

  browser = await chromium.launch({ headless: true });
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 1000 }, deviceScaleFactor: 1 });
  const page = await ctx.newPage();

  const consoleErrors = [];
  page.on("console", (m) => {
    if (m.type() === "error" && !m.text().includes("status of 503")) consoleErrors.push(m.text());
  });
  page.on("pageerror", (e) => consoleErrors.push(String(e)));

  const state = { connected: false, count: 0 };
  const installs = [];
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
    if (p === "/api/overte/status") return json(200, DOMAIN);
    if (p === "/api/overte/bridge")
      return json(200, { status: "success", connected: state.connected, bridge: null, bridges: {}, script_url: "x" });
    if (p === "/api/overte/bridge/install") {
      installs.push(req.method());
      return json(200, { status: "success", changed: true });
    }
    if (p === "/api/overte/nearby")
      return state.connected
        ? json(200, { items: [], count: state.count })
        : json(503, { detail: "bridge_not_connected: no bridge" });
    if (p === "/api/overte/app/detect") return json(200, { installed: false, paths: {}, running: {} });
    if (p === "/api/llm/onboarding") return json(200, { required: true, detected: [] });
    unexpected.push(`${req.method()} ${p}`);
    return json(404, { detail: "unmocked" });
  });

  const step = (n) => page.locator(`[data-testid=checklist-step-${n}]`);
  const stateOf = async (n) => (await step(n).getAttribute("data-state", { timeout: 6000 }).catch(() => null)) ?? "missing";

  // Scenario A: domain OK, bridge not connected
  await page.goto(URL_);
  await page.waitForSelector("[data-testid=first-run-checklist]", { timeout: 8000 }).catch(() => {});
  await page.waitForFunction(
    () => document.querySelector("[data-testid=checklist-step-1]")?.getAttribute("data-state") === "done",
    null,
    { timeout: 8000 },
  ).catch(() => {});
  check("step 1 (domain reachable) is done", (await stateOf(1)) === "done", await stateOf(1));
  check("step 2 (bridge installed) is not claimed done", (await stateOf(2)) === "unknown", await stateOf(2));
  check("step 3 (bridge connected) is todo", (await stateOf(3)) === "todo", await stateOf(3));
  check("step 4 (first entity) is todo", (await stateOf(4)) === "todo", await stateOf(4));
  check("step 2 has an Install button", (await page.locator("[data-testid=checklist-install]").count()) === 1);
  check("step 4 has an Open World Map link", (await step(4).locator('a[href="/map"]').count()) === 1);
  check("LLM onboarding-cue is kept", (await page.locator("[data-testid=onboarding-cue]").count()) === 1);
  mkdirSync(path.join(root, "reports"), { recursive: true });
  await page.screenshot({ path: path.join(root, "reports", "dashboard-smoke.png") });

  await page.locator("[data-testid=checklist-install]").click();
  await sleep(500);
  check("clicking Install POSTs /api/overte/bridge/install", installs.length === 1 && installs[0] === "POST", JSON.stringify(installs));

  // Scenario B: everything green -> checklist hidden, link brings it back
  state.connected = true;
  state.count = 4;
  await page.reload();
  await page.waitForSelector("[data-testid=show-checklist]", { timeout: 10000 }).catch(() => {});
  check("all steps done hides the checklist", (await page.locator("[data-testid=first-run-checklist]").count()) === 0);
  check("a show-setup-checklist link remains", (await page.locator("[data-testid=show-checklist]").count()) === 1);
  await page.locator("[data-testid=show-checklist]").click();
  await page.waitForSelector("[data-testid=first-run-checklist]", { timeout: 3000 }).catch(() => {});
  check("the link brings the checklist back", (await page.locator("[data-testid=first-run-checklist]").count()) === 1);
  const allDone = (await Promise.all([1, 2, 3, 4].map(stateOf))).every((s) => s === "done");
  check("all four steps show done", allDone);

  // Scenario C: dismiss persists
  state.connected = false;
  await page.evaluate(() => localStorage.clear());
  await page.reload();
  await page.waitForSelector("[data-testid=checklist-dismiss]", { timeout: 8000 }).catch(() => {});
  await page.locator("[data-testid=checklist-dismiss]").click();
  check(
    "dismissal stored in localStorage",
    (await page.evaluate(() => localStorage.getItem("overte-mcp.checklist.dismissed"))) === "1",
  );
  await page.reload();
  await page.waitForSelector("[data-testid=show-checklist]", { timeout: 8000 }).catch(() => {});
  check("dismissed checklist stays hidden after reload", (await page.locator("[data-testid=first-run-checklist]").count()) === 0);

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

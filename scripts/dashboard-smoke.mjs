// Headless smoke test for the dashboard first-run checklist. Starts the Vite dev
// server, mocks the backend via page.route, writes reports/dashboard-smoke.png.
// Run from the repo root:  node scripts/dashboard-smoke.mjs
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

const URL_ = `http://127.0.0.1:${PORT}/`;
const DOMAIN = {
  status: "success",
  source: "live",
  domain: { host: "localhost", port: 40100, nodes: [{ type: "agent", uuid: "a" }], settings: {} },
};
// Failures the browser logs on purpose in the outage scenarios.
const EXPECTED_ERRORS = ["status of 503", "status of 502", "ERR_FAILED"];

try {
  await startDevServer();
  const browser = await launchBrowser();
  const ctx = await browser.newContext({ viewport: { width: 1400, height: 1000 }, deviceScaleFactor: 1 });
  // Records whether the checklist panel was ever in the DOM, to catch a flash before data.
  // __vanished: the panel and the "Show setup checklist" link were both gone after one of
  // them had been shown (a later pending query must not blank the checklist area).
  await ctx.addInitScript(() => {
    window.__checklistSeen = false;
    window.__seenAny = false;
    window.__vanished = false;
    new MutationObserver(() => {
      const panel = document.querySelector("[data-testid=first-run-checklist]");
      const link = document.querySelector("[data-testid=show-checklist]");
      if (panel) window.__checklistSeen = true;
      if (panel || link) window.__seenAny = true;
      else if (window.__seenAny) window.__vanished = true;
    }).observe(document, { childList: true, subtree: true });
  });
  const page = await ctx.newPage();

  const consoleErrors = [];
  page.on("console", (m) => {
    if (m.type() === "error" && !EXPECTED_ERRORS.some((t) => m.text().includes(t))) consoleErrors.push(m.text());
  });
  page.on("pageerror", (e) => consoleErrors.push(String(e)));

  // installed: undefined = older backend without the field
  const state = { connected: false, installed: false, count: 0, delay: 0, nearbyDelay: 0, statusMode: "ok", bridgeDown: false };
  const installs = [];
  const unexpected = [];
  await page.route("**/api/**", async (route) => {
    const req = route.request();
    const p = new URL(req.url()).pathname;
    const json = (status, body) => fulfillJson(route, status, body);
    if (req.method() === "OPTIONS") return fulfillPreflight(route);
    if (p === "/api/overte/status" || p === "/api/overte/bridge") {
      if (state.delay) await new Promise((r) => setTimeout(r, state.delay));
    }
    if (p === "/api/overte/status") {
      if (state.statusMode === "network") return route.abort("failed");
      if (state.statusMode === "502") return json(502, { detail: "domain_unreachable: http://localhost:40100" });
      return json(200, DOMAIN);
    }
    if (p === "/api/overte/bridge") {
      if (state.bridgeDown) return route.abort("failed");
      const body = { status: "success", connected: state.connected, bridge: null, bridges: {}, script_url: "x" };
      if (state.installed !== undefined) body.installed = state.installed;
      return json(200, body);
    }
    if (p === "/api/overte/bridge/install") {
      installs.push(req.method());
      return json(200, { status: "success", changed: true });
    }
    if (p === "/api/overte/nearby" && state.nearbyDelay)
      await new Promise((r) => setTimeout(r, state.nearbyDelay));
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
  const textOf = async (n) => (await step(n).textContent({ timeout: 6000 }).catch(() => "")) ?? "";
  const installBtn = () => page.locator("[data-testid=checklist-install]").count();
  const settled = (n, want) => waitFor(async () => (await stateOf(n)) === want, 8000);
  const load = async () => {
    await page.goto(URL_);
    await page.waitForSelector("[data-testid=first-run-checklist], [data-testid=show-checklist]", { timeout: 10000 });
  };

  // Scenario A: domain OK, bridge not installed, not connected
  await load();
  await settled(1, "done");
  check("step 1 (domain reachable) is done", (await stateOf(1)) === "done", await stateOf(1));
  check("step 2 (bridge installed) is todo when installed=false", (await stateOf(2)) === "todo", await stateOf(2));
  check("step 2 says the bridge is not registered", (await textOf(2)).includes("not registered"), await textOf(2));
  check("step 3 (bridge connected) is todo", (await stateOf(3)) === "todo", await stateOf(3));
  check("step 4 (first entity) is todo", (await stateOf(4)) === "todo", await stateOf(4));
  check("step 2 has an Install button", (await installBtn()) === 1);
  check("step 4 has an Open World Map link", (await step(4).locator('a[href="/map"]').count()) === 1);
  check("LLM onboarding-cue is kept", (await page.locator("[data-testid=onboarding-cue]").count()) === 1);
  // Guests join on the UDP port (40102, the default), never on the admin page's port.
  await page.locator("[data-testid=domain-copy-invite]").click();
  const note = (await page.locator("[data-testid=domain-invite-note]").textContent()) ?? "";
  check("invite link leaves out the admin port", note.includes("hifi://localhost") && !note.includes("40100"), note);

  mkdirSync(path.join(root, "reports"), { recursive: true });
  await page.screenshot({ path: path.join(root, "reports", "dashboard-smoke.png") });

  await page.locator("[data-testid=checklist-install]").click();
  await waitFor(() => installs.length > 0, 3000);
  check("clicking Install POSTs /api/overte/bridge/install", installs.length === 1 && installs[0] === "POST", JSON.stringify(installs));

  // Scenario A2: installed=true but not yet connected -> step 2 done, no Install button
  state.installed = true;
  await load();
  await settled(2, "done");
  check("installed=true marks step 2 done before the bridge connects", (await stateOf(2)) === "done", await stateOf(2));
  check("no Install button once installed", (await installBtn()) === 0);

  // Scenario A3: older backend (no field) and installed=null -> unknown + Install
  for (const [label, value] of [["absent", undefined], ["null", null]]) {
    state.installed = value;
    await load();
    await settled(1, "done");
    check(`installed ${label}: step 2 unknown`, (await stateOf(2)) === "unknown", await stateOf(2));
    check(`installed ${label}: Install button offered`, (await installBtn()) === 1);
  }

  // Scenario A4: after the first settle, the bridge connects and the first entity count is
  // slow. The checklist must stay on screen while that query is pending.
  state.installed = true;
  await load();
  await settled(2, "done");
  Object.assign(state, { connected: true, count: 2, nearbyDelay: 2000 });
  // The checklist polls the bridge every 5 s; wait for it to see the connection.
  await settled(3, "done");
  const stillThere = (await page.locator("[data-testid=first-run-checklist]").count()) === 1;
  await settled(4, "done");
  check(
    "a later pending query does not hide the checklist",
    stillThere && (await page.evaluate(() => window.__vanished)) === false,
    `panel while pending: ${stillThere}`,
  );
  Object.assign(state, { connected: false, count: 0, nearbyDelay: 0 });

  // Scenario B: everything green, slow backend -> no checklist flash, link only
  Object.assign(state, { connected: true, installed: true, count: 4, delay: 800 });
  await page.reload();
  await page.waitForSelector("[data-testid=show-checklist]", { timeout: 10000 }).catch(() => {});
  check("all steps done hides the checklist", (await page.locator("[data-testid=first-run-checklist]").count()) === 0);
  check("the checklist never flashed while the first answers were pending", (await page.evaluate(() => window.__checklistSeen)) === false);
  check("a show-setup-checklist link remains", (await page.locator("[data-testid=show-checklist]").count()) === 1);
  state.delay = 0;
  await page.locator("[data-testid=show-checklist]").click();
  await page.waitForSelector("[data-testid=first-run-checklist]", { timeout: 3000 }).catch(() => {});
  check("the link brings the checklist back", (await page.locator("[data-testid=first-run-checklist]").count()) === 1);
  const allDone = (await Promise.all([1, 2, 3, 4].map(stateOf))).every((s) => s === "done");
  check("all four steps show done", allDone);

  // Scenario B2: nothing at all while the first answers are pending
  state.delay = 1500;
  await page.goto(URL_);
  const early = await happensWithin(
    async () => (await page.locator("[data-testid=first-run-checklist], [data-testid=show-checklist]").count()) > 0,
    700,
  );
  check("neither checklist nor link renders before the first answers", !early);
  state.delay = 0;

  // Scenario C: domain admin answered with an HTTP error -> "No domain server answered"
  Object.assign(state, { connected: false, installed: null, count: 0, statusMode: "502" });
  await load();
  await settled(1, "todo");
  check('HTTP 502 from /status: "No domain server answered"', (await textOf(1)).includes("No domain server answered"), await textOf(1));

  // Scenario D: backend itself unreachable (network error) -> backend message, step 3 "Checking…"
  Object.assign(state, { statusMode: "network", bridgeDown: true });
  await load();
  await settled(1, "todo");
  check('network error: "overte-mcp backend not reachable"', (await textOf(1)).includes("overte-mcp backend not reachable"), await textOf(1));
  check("network error: not blamed on the domain", !(await textOf(1)).includes("No domain server answered"));
  check("step 3 unknown says Checking…", (await stateOf(3)) === "unknown" && (await textOf(3)).includes("Checking…"), await textOf(3));
  Object.assign(state, { statusMode: "ok", bridgeDown: false });

  // Scenario E: dismiss persists
  await page.evaluate(() => localStorage.clear());
  await load();
  await page.waitForSelector("[data-testid=checklist-dismiss]", { timeout: 8000 }).catch(() => {});
  await page.locator("[data-testid=checklist-dismiss]").click();
  check(
    "dismissal stored in localStorage",
    (await page.evaluate(() => localStorage.getItem("overte-mcp.checklist.dismissed"))) === "1",
  );
  await load();
  check("dismissed checklist stays hidden after reload", (await page.locator("[data-testid=first-run-checklist]").count()) === 0);

  check("no unmocked API calls", unexpected.length === 0, unexpected.join(", "));
  check("no console errors", consoleErrors.length === 0, consoleErrors.join(" | "));
} catch (e) {
  crashed(e);
}
await finish();

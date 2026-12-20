// Shared plumbing for the Playwright smokes (map-smoke.mjs, dashboard-smoke.mjs): PASS/FAIL
// bookkeeping, the Vite dev server on 11111, condition waits, and clean shutdown on
// Ctrl+C / SIGTERM (browser closed, dev server killed).
import { spawn, spawnSync } from "node:child_process";
import net from "node:net";
import path from "node:path";
import { createRequire } from "node:module";
import { fileURLToPath } from "node:url";

// Playwright is installed globally; ESM imports ignore NODE_PATH, require does not.
export const { chromium } = createRequire(import.meta.url)("playwright");

export const root = path.resolve(path.dirname(fileURLToPath(import.meta.url)), "..");
export const PORT = 11111;

const results = [];
export function check(name, ok, detail = "") {
  results.push(ok);
  console.log(`${ok ? "PASS" : "FAIL"}  ${name}${ok ? "" : detail ? ` -- ${detail}` : ""}`);
}
export function crashed(e) {
  console.log(`FAIL  smoke crashed -- ${e}`);
  results.push(false);
}

/** Poll `cond` (sync or async) until it is truthy or `timeout` ms pass. Returns the result. */
export async function waitFor(cond, timeout = 5000, interval = 50) {
  const end = Date.now() + timeout;
  for (;;) {
    const v = await cond();
    if (v || Date.now() >= end) return v;
    await new Promise((r) => setTimeout(r, interval));
  }
}

/**
 * Watch for `ms` and report whether `cond` ever became true. Only for checking that
 * something does NOT happen (no request while paused, no update while typing): there is
 * no event to wait for, so a fixed observation window is the test itself.
 */
export async function happensWithin(cond, ms) {
  return Boolean(await waitFor(cond, ms));
}

function portOpen() {
  return new Promise((resolve) => {
    const s = net.connect(PORT, "127.0.0.1");
    s.on("connect", () => (s.destroy(), resolve(true)));
    s.on("error", () => resolve(false));
  });
}

let dev = null;
let browser = null;

function killDev() {
  if (!dev) return;
  try {
    if (process.platform === "win32") {
      // No process groups on Windows: kill the bun/vite tree by pid.
      spawnSync("taskkill", ["/pid", String(dev.pid), "/T", "/F"], { stdio: "ignore" });
    } else {
      process.kill(-dev.pid, "SIGTERM");
    }
  } catch {}
  dev = null;
}

async function shutdown() {
  try {
    await browser?.close();
  } catch {}
  browser = null;
  killDev();
}

process.on("exit", killDev);
// Conventional 128 + signal number: SIGINT (2) -> 130, SIGTERM (15) -> 143.
for (const [sig, code] of [
  ["SIGINT", 130],
  ["SIGTERM", 143],
])
  process.on(sig, async () => {
    console.log(`\n${sig}: closing the browser and stopping the dev server`);
    await shutdown();
    process.exit(code);
  });

/** Start `bun run dev` on 11111; refuse to start if something already listens there. */
export async function startDevServer() {
  if (await portOpen()) {
    console.log(
      `FAIL  port ${PORT} is already in use (a dev server or start.ps1 still running?). ` +
        "Stop it and run the smoke again; it needs its own dev server with mocked APIs.",
    );
    process.exit(2);
  }
  dev = spawn("bun", ["run", "dev", "--port", String(PORT), "--strictPort"], {
    cwd: path.join(root, "webapp"),
    stdio: "ignore",
    detached: true,
  });
  if (!(await waitFor(portOpen, 20000, 200))) throw new Error("dev server did not start");
}

export async function launchBrowser() {
  browser = await chromium.launch({ headless: true });
  return browser;
}

/** Close everything, print the tally and exit 0/1. */
export async function finish() {
  await shutdown();
  const failed = results.filter((r) => !r).length;
  console.log(failed ? `\n${failed} check(s) failed` : "\nall checks passed");
  process.exit(failed ? 1 : 0);
}

/** page.route handler body helpers: JSON reply with CORS, and the CORS preflight. */
export function fulfillJson(route, status, body) {
  return route.fulfill({
    status,
    contentType: "application/json",
    headers: { "access-control-allow-origin": "*" },
    body: JSON.stringify(body),
  });
}
export function fulfillPreflight(route) {
  return route.fulfill({
    status: 204,
    headers: {
      "access-control-allow-origin": "*",
      "access-control-allow-headers": "*",
      "access-control-allow-methods": "*",
    },
  });
}

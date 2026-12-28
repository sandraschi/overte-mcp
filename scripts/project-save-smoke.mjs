// Headless smoke test: drag an area on the World Map, save it as a project, see it on Projects.
// Mocks the backend via page.route, writes reports/project-save-smoke.png.
// Run from the repo root:  node scripts/project-save-smoke.mjs
import { mkdirSync } from "node:fs";
import path from "node:path";
import {
  PORT, check, crashed, finish, fulfillJson, fulfillPreflight, launchBrowser, root, startDevServer, waitFor,
} from "./smoke-lib.mjs";

const e = (id, name, x, z) => ({
  id, name, type: "Box", position: { x, y: 0.5, z }, dimensions: { x: 1, y: 1, z: 1 }, rotation: { x: 0, y: 0, z: 0, w: 1 },
});
const ENTITIES = [e("t", "Mock table", 0, 0), e("c", "Mock chair", 2, 1), e("far", "Mock tree", 12, 9)];
const den = { id: "den", name: "Mock den", revision: 4, source: "user", object_count: 7, bounds: [3, 2, 4], tags: [] };

try {
  await startDevServer();
  const browser = await launchBrowser();
  const page = await (await browser.newContext({ viewport: { width: 1400, height: 1000 } })).newPage();
  const errors = [], saves = [], deletes = [], edits = [], unexpected = [];
  page.on("console", (m) => m.type() === "error" && !/status of (409|503)/.test(m.text()) && errors.push(m.text()));
  page.on("pageerror", (x) => errors.push(String(x)));
  let refuse = null;
  await page.route("**/api/**", async (route) => {
    const req = route.request();
    const u = new URL(req.url());
    const json = (s, b) => fulfillJson(route, s, b);
    if (req.method() === "OPTIONS") return fulfillPreflight(route);
    if (u.pathname === "/api/overte/nearby") return json(200, { items: ENTITIES, count: 3 });
    if (u.pathname === "/api/overte/props") return json(200, { props: [], errors: [], categories: [] });
    if (u.pathname === "/api/overte/library/projects")
      return json(200, { items: [den], errors: [], folder: "~/.xr-library/projects" });
    if (u.pathname === "/api/overte/library/projects/den" && req.method() === "DELETE") {
      deletes.push(u.searchParams.get("confirm"));
      return json(200, { message: "Deleted" });
    }
    if (u.pathname === "/api/overte/library/projects/den" && req.method() === "PUT") {
      edits.push(req.postDataJSON());
      return json(200, { item: den });
    }
    if (u.pathname === "/api/overte/library/projects/save") {
      const b = req.postDataJSON();
      saves.push(b);
      if (refuse) return json(refuse[0], { detail: refuse[1] });
      const report = {
        members: [{ id: "t", name: "Mock table", type: "Box" }, { id: "c", name: "Mock chair", type: "Box" }],
        left_out: [{ id: "m", name: "Mock ghost", type: "Model", reason: "its model address is empty" }],
        notes: ["Only works on this computer: http://127.0.0.1/x.glb."], scripts: ["https://s.example/spin.js"], bounds: [3, 1, 2],
      };
      return json(200, b.dry_run ? { dry_run: true, ...report } : { dry_run: false, item: { ...den, id: b.id, name: b.name, object_count: 2 }, message: "Saved", ...report });
    }
    unexpected.push(`${req.method()} ${u.pathname}`);
    return json(404, { detail: "unmocked" });
  });

  await page.goto(`http://127.0.0.1:${PORT}/map`);
  await waitFor(async () => (await page.locator("[data-testid=map-entity]").count()) === 3, 15000);
  const svg = page.locator("[data-testid=map-svg]");
  const at = async (x, z) => {
    const box = await svg.boundingBox();
    const v = JSON.parse(await svg.getAttribute("data-view"));
    return [box.x + v.width / 2 + (x - v.cx) * v.scale, box.y + v.height / 2 + (z - v.cz) * v.scale];
  };
  const drag = async (a, b) => {
    await page.mouse.move(...(await at(...a)));
    await page.mouse.down();
    await page.mouse.move(...(await at(...b)), { steps: 5 });
    await page.mouse.up();
  };
  await page.getByRole("button", { name: "Select area" }).click();
  const before = await svg.getAttribute("data-view");
  await drag([3, 2], [-1, -1]); // backwards on purpose
  await page.getByText("2 objects").waitFor({ timeout: 5000 });
  const a = saves[0]?.area;
  const close = (p, q) => p.every((n, i) => Math.abs(n - q[i]) < 0.1);
  check("dragging selects, whatever the direction", !!a && close(a.min, [-1, -1]) && close(a.max, [3, 2]), JSON.stringify(a));
  check("the height slice is sent", a?.y_min === -10 && a?.y_max === 50, JSON.stringify(a));
  check("the first request only looks", saves[0]?.dry_run === true);
  check("the map does not pan while selecting", (await svg.getAttribute("data-view")) === before);
  check("what is left out is shown with the reason", await page.getByText(/Mock ghost.*address is empty/).isVisible());
  check("notes and scripts are shown", (await page.getByText(/Only works on this computer/).isVisible()) && (await page.getByText("https://s.example/spin.js").isVisible()));

  await page.getByLabel("Mock chair").uncheck();
  await page.getByLabel("Project name").fill("Den");
  refuse = [503, "The area is still loading"];
  await page.getByRole("button", { name: "Save project" }).click();
  await waitFor(async () => page.getByText(/still loading/).isVisible());
  check("a refusal is shown and the choice is kept", (await page.getByText(/still loading/).isVisible()) && !(await page.getByLabel("Mock chair").isChecked()));
  refuse = null;
  await page.getByRole("button", { name: "Save project" }).click();
  await page.getByText(/Saved/).first().waitFor({ timeout: 5000 });
  const s = saves.at(-1);
  check("saving sends a free id, the name and the unticked object", s.id === "den-2" && s.name === "Den" && s.exclude[0] === "c" && !s.dry_run && s.revision == null, JSON.stringify(s));
  mkdirSync(path.join(root, "reports"), { recursive: true });
  await page.screenshot({ path: path.join(root, "reports", "project-save-smoke.png") });

  await drag([-1, -1], [3, 2]);
  await page.getByText("2 objects").waitFor({ timeout: 5000 });
  await page.getByLabel("Save as").selectOption("den");
  await page.getByRole("button", { name: "Replace project" }).click();
  await waitFor(() => saves.at(-1).revision === 4);
  check("replacing sends the id and revision", saves.at(-1).id === "den" && saves.at(-1).revision === 4, JSON.stringify(saves.at(-1)));

  await page.keyboard.press("Escape");
  await page.locator("[data-testid=save-project]").waitFor({ state: "detached", timeout: 3000 });
  await drag([1, 4], [2, 4]);
  check("after Escape dragging pans again", (await svg.getAttribute("data-view")) !== before);

  await page.goto(`http://127.0.0.1:${PORT}/projects`);
  const card = page.locator("[data-testid=project-card]");
  await card.waitFor({ timeout: 15000 });
  check("the Projects page shows count and size", /7 objects/.test(await card.textContent()) && /3 × 4 m/.test(await card.textContent()), await card.textContent());
  await card.getByRole("button", { name: "Edit" }).click();
  await card.getByLabel("Notes").fill("cosy");
  await card.getByRole("button", { name: "Save" }).click();
  await waitFor(() => edits.length === 1);
  check("editing sends the details and revision", edits[0]?.notes === "cosy" && edits[0]?.revision === 4, JSON.stringify(edits));
  await card.getByRole("button", { name: "Delete" }).click();
  check("one click does not delete", deletes.length === 0);
  await card.getByRole("button", { name: "Really delete" }).click();
  await waitFor(() => deletes.length === 1);
  check("second click deletes with confirm", deletes[0] === "true");
  check("no unmocked API calls", unexpected.length === 0, unexpected.join(", "));
  check("no console errors", errors.length === 0, errors.join(" | "));
} catch (x) {
  crashed(x);
}
await finish();

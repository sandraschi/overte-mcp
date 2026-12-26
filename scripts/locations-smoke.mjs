// Headless smoke test for the Locations page: saved places, editing, and the Discover tab.
// Mocks the backend via page.route, writes reports/locations-smoke.png.
// Run from the repo root:  node scripts/locations-smoke.mjs
import { mkdirSync } from "node:fs";
import path from "node:path";
import {
  PORT, check, crashed, finish, fulfillJson, fulfillPreflight, launchBrowser, root, startDevServer, waitFor,
} from "./smoke-lib.mjs";

const loc = (id, name, address, extra = {}) => ({
  id, name, address, platform: "overte", revision: 1, source: "user", tags: [], ...extra,
});
const items = [
  loc("local-sandbox", "Local sandbox", "hifi://localhost/0,1,0", { source: "bundled" }),
  loc("den", "Mocky's den (mock)", "hifi://192.0.2.7:40102", { tags: ["mock"], revision: 4 }),
  loc("reso", "Resonite home (mock)", "resrec:///U-mock/R-1", { platform: "resonite" }),
];
const PLACES = [
  { name: "Mock Hub", description: "<img src=x onerror=alert(1)>", rating: "everyone", people: 3, capacity: 20, address: "hifi://192.0.2.1:40102/0,1,0", version: "2026.10.1", common_protocol: true },
  { name: "Mock Old", description: "", rating: "everyone", people: 0, capacity: null, address: "hifi://192.0.2.2:40102", version: "2025.1", common_protocol: false },
];

try {
  await startDevServer();
  const browser = await launchBrowser();
  const page = await (await browser.newContext({ viewport: { width: 1400, height: 1000 } })).newPage();
  const errors = [];
  page.on("console", (m) => m.type() === "error" && !/status of (409|502)/.test(m.text()) && errors.push(m.text()));
  page.on("pageerror", (e) => errors.push(String(e)));
  const puts = [], deletes = [], ratings = [], unexpected = [];
  let conflict = false, directoryDown = false;
  await page.route("**/api/**", async (route) => {
    const req = route.request();
    const u = new URL(req.url());
    const id = u.pathname.split("/").pop();
    const json = (s, b) => fulfillJson(route, s, b);
    if (req.method() === "OPTIONS") return fulfillPreflight(route);
    if (u.pathname === "/api/overte/library/locations")
      return json(200, { items, errors: [{ file: "broken.json", code: "bad_json", error: "Not readable as JSON" }], folder: "~/.xr-library/locations" });
    if (u.pathname.startsWith("/api/overte/library/locations/")) {
      if (req.method() === "DELETE") {
        deletes.push([id, u.searchParams.get("confirm")]);
        return json(200, { status: "success", message: "Deleted" });
      }
      const body = req.postDataJSON();
      puts.push([id, body]);
      if (conflict) return json(409, { detail: "'den' already exists at revision 5." });
      return json(200, { status: "success", item: { id, ...body.fields, revision: 1 } });
    }
    if (u.pathname === "/api/overte/places") {
      ratings.push(u.searchParams.get("rating"));
      return directoryDown
        ? json(502, { detail: "The Overte directory did not give a usable answer" })
        : json(200, { places: PLACES, hidden_by_rating: 9, people_online: 3, directory: "https://mv.example" });
    }
    unexpected.push(`${req.method()} ${u.pathname}`);
    return json(404, { detail: "unmocked" });
  });

  const card = (name) => page.locator("[data-testid=location-card]").filter({ hasText: name });
  await page.goto(`http://127.0.0.1:${PORT}/locations`);
  await waitFor(async () => (await page.locator("[data-testid=location-card]").count()) === 3, 15000);
  check("lists 3 saved locations", (await page.locator("[data-testid=location-card]").count()) === 3);
  check("names the unreadable file", await page.getByText("broken.json").isVisible());
  check("hop in is a hifi link", (await card("Mocky").getByRole("link", { name: "Hop in" }).getAttribute("href")) === "hifi://192.0.2.7:40102");
  check("no hop in for Resonite", (await card("Resonite").getByRole("link", { name: "Hop in" }).count()) === 0);
  check("bundled item has no delete", (await card("Local sandbox").getByRole("button", { name: "Delete" }).count()) === 0);
  check("directory is not contacted before Discover is opened", ratings.length === 0);

  await page.getByLabel("Search saved locations").fill("mock");
  check("search covers names and tags", (await page.locator("[data-testid=location-card]").count()) === 2);
  await page.getByLabel("Search saved locations").fill("");

  await page.getByRole("button", { name: "Add location" }).click();
  await page.getByLabel("Name", { exact: true }).fill("Den");
  await page.getByLabel("Address").fill("hifi://192.0.2.9");
  await page.getByLabel("Tags").fill("a, b,, ");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await waitFor(() => puts.length === 1);
  check("adding picks a free id and sends no revision", puts[0]?.[0] === "den-2" && puts[0][1].revision === null && JSON.stringify(puts[0][1].fields.tags) === '["a","b"]', JSON.stringify(puts[0]));

  conflict = true;
  await card("Mocky").getByRole("button", { name: "Edit" }).click();
  await page.getByLabel("Name", { exact: true }).fill("Renamed");
  await page.getByRole("button", { name: "Save", exact: true }).click();
  await waitFor(async () => page.getByText("already exists at revision 5").isVisible());
  check("editing sends the revision", puts[1]?.[0] === "den" && puts[1][1].revision === 4, JSON.stringify(puts[1]));
  check("a clash shows the reason and keeps the form", (await page.getByText("already exists at revision 5").isVisible()) && (await page.getByLabel("Name", { exact: true }).inputValue()) === "Renamed");
  await page.getByRole("button", { name: "Cancel" }).click();
  conflict = false;

  await card("Mocky").getByRole("button", { name: "Delete" }).click();
  check("one click does not delete", deletes.length === 0);
  await card("Mocky").getByRole("button", { name: "Really delete" }).click();
  await waitFor(() => deletes.length === 1);
  check("second click deletes with confirm", deletes[0]?.[0] === "den" && deletes[0][1] === "true", JSON.stringify(deletes));
  mkdirSync(path.join(root, "reports"), { recursive: true });
  await page.screenshot({ path: path.join(root, "reports", "locations-smoke.png") });

  await page.getByRole("button", { name: "Discover" }).click();
  const place = (n) => page.locator("[data-testid=place-card]").filter({ hasText: n });
  await place("Mock Hub").waitFor({ timeout: 5000 });
  check("starts with the tamest rating", ratings[0] === "everyone");
  check("says how many are hidden", await page.getByText("9 hidden by rating").isVisible());
  check("directory HTML is shown as text", await page.getByText("<img src=x onerror=alert(1)>").isVisible());
  check("odd version is flagged", (await place("Mock Old").getByText(/may not be able to join/).count()) === 1);
  await place("Mock Hub").getByRole("button", { name: "Save" }).click();
  await waitFor(() => puts.length === 3);
  check("saving a place stores its address", puts[2]?.[0] === "mock-hub" && puts[2][1].fields.address === PLACES[0].address, JSON.stringify(puts[2]));
  await page.screenshot({ path: path.join(root, "reports", "locations-discover-smoke.png") });
  directoryDown = true;
  await page.getByLabel("Rating").selectOption("all");
  await waitFor(async () => page.getByText("did not give a usable answer").isVisible(), 8000);
  check("a directory failure is shown, not an empty list", await page.getByText("did not give a usable answer").isVisible());

  check("no unmocked API calls", unexpected.length === 0, unexpected.join(", "));
  check("no console errors", errors.length === 0, errors.join(" | "));
} catch (e) {
  crashed(e);
}
await finish();

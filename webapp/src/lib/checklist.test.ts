import { describe, expect, test } from "bun:test";
import { allDone, deriveSteps, domainProblem } from "./checklist";
import { ApiError } from "./map-api";

describe("deriveSteps", () => {
  test("no data is unknown, never done", () => {
    const s = deriveSteps({});
    expect(Object.values(s).every((v) => v === "unknown")).toBe(true);
    expect(allDone(s)).toBe(false);
  });
  test("bridge down, older backend (no installed field): installed unknown", () => {
    const s = deriveSteps({ domainReachable: true, bridgeConnected: false });
    expect(s).toEqual({ domain: "done", installed: "unknown", connected: "todo", entity: "todo" });
  });
  test("installed null (domain admin API unreadable) behaves like an older backend", () => {
    expect(deriveSteps({ bridgeConnected: false, bridgeInstalled: null }).installed).toBe(
      "unknown",
    );
    expect(deriveSteps({ bridgeConnected: true, bridgeInstalled: null }).installed).toBe("done");
  });
  test("installed true is done even before the bridge connects", () => {
    expect(deriveSteps({ bridgeConnected: false, bridgeInstalled: true }).installed).toBe("done");
  });
  test("installed false is todo", () => {
    expect(deriveSteps({ bridgeConnected: false, bridgeInstalled: false }).installed).toBe("todo");
  });
  test("connected implies installed when the backend does not say; entity needs count > 0", () => {
    expect(deriveSteps({ domainReachable: true, bridgeConnected: true, entityCount: 0 })).toEqual({
      domain: "done",
      installed: "done",
      connected: "done",
      entity: "todo",
    });
    expect(
      allDone(deriveSteps({ domainReachable: true, bridgeConnected: true, entityCount: 3 })),
    ).toBe(true);
  });
  test("domain unreachable is todo", () => {
    expect(deriveSteps({ domainReachable: false }).domain).toBe("todo");
  });
});

describe("domainProblem", () => {
  test("an HTTP error from /api/overte/status means no domain answered", () => {
    expect(domainProblem(new ApiError(502, "domain_unreachable: x"))).toBe("domain");
  });
  test("a network failure means the overte-mcp backend is not reachable", () => {
    expect(domainProblem(new Error("Backend unreachable — is the stack running?"))).toBe("backend");
    expect(domainProblem(new TypeError("Failed to fetch"))).toBe("backend");
  });
  test("no error is no problem", () => {
    expect(domainProblem(null)).toBe(null);
  });
});

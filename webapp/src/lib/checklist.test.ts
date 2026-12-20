import { describe, expect, test } from "bun:test";
import { allDone, deriveSteps } from "./checklist";

describe("deriveSteps", () => {
  test("no data is unknown, never done", () => {
    const s = deriveSteps({});
    expect(Object.values(s).every((v) => v === "unknown")).toBe(true);
    expect(allDone(s)).toBe(false);
  });
  test("bridge down: installed unknown, connected todo, entity todo", () => {
    const s = deriveSteps({ domainReachable: true, bridgeConnected: false });
    expect(s).toEqual({ domain: "done", installed: "unknown", connected: "todo", entity: "todo" });
  });
  test("connected implies installed; entity needs count > 0", () => {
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

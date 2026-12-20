import { describe, expect, test } from "bun:test";
import {
  fitView,
  footprint,
  inSlice,
  keyToNudge,
  type MapEntity,
  nudge,
  type Quat,
  screenToWorld,
  shouldHandleKey,
  typeColor,
  worldToScreen,
  yawDeg,
  yawQuat,
} from "./map-geometry";

const box = (over: Partial<MapEntity> = {}): MapEntity => ({
  id: "a",
  name: "a",
  type: "Box",
  position: { x: 0, y: 0, z: 0 },
  ...over,
});

describe("yaw", () => {
  test("round trips", () => {
    expect(yawDeg(yawQuat(90))).toBeCloseTo(90, 6);
    expect(yawDeg(yawQuat(-135))).toBeCloseTo(-135, 6);
    expect(yawDeg(yawQuat(180))).toBeCloseTo(180, 6);
    expect(yawDeg(undefined)).toBe(0);
  });
  test("ignores pitch when extracting heading", () => {
    const yaw = yawQuat(60);
    const h = Math.sin(Math.PI / 8); // 45 deg pitch about X
    const p = { x: h, y: 0, z: 0, w: Math.cos(Math.PI / 8) };
    // q = yaw * pitch
    const q = {
      x: yaw.w * p.x + yaw.x * p.w + yaw.y * p.z - yaw.z * p.y,
      y: yaw.w * p.y - yaw.x * p.z + yaw.y * p.w + yaw.z * p.x,
      z: yaw.w * p.z + yaw.x * p.y - yaw.y * p.x + yaw.z * p.w,
      w: yaw.w * p.w - yaw.x * p.x - yaw.y * p.y - yaw.z * p.z,
    };
    expect(yawDeg(q)).toBeCloseTo(60, 6);
  });
});

describe("footprint", () => {
  test("box with dims and yaw", () => {
    const f = footprint(
      box({
        position: { x: 1, y: 0, z: 2 },
        dimensions: { x: 2, y: 1, z: 4 },
        rotation: yawQuat(90),
      }),
    );
    expect(f.w).toBe(2);
    expect(f.d).toBe(4);
    expect(f.yaw).toBeCloseTo(90, 6);
    expect(f.cx).toBe(1);
    expect(f.cz).toBe(2);
    expect(f.outline).toBe(false);
    expect(f.shape).toBe("rect");
  });
  test("missing dims fall back to 0.2 with no yaw", () => {
    const f = footprint(box());
    expect(f.w).toBe(0.2);
    expect(f.d).toBe(0.2);
    expect(f.yaw).toBe(0);
  });
  test("zone is an outline, sphere is an ellipse", () => {
    expect(footprint(box({ type: "Zone" })).outline).toBe(true);
    expect(footprint(box({ type: "Sphere" })).shape).toBe("ellipse");
  });
});

describe("screen transform", () => {
  const view = { cx: 3, cz: -2, scale: 20, width: 800, height: 600 };
  test("round trips", () => {
    const s = worldToScreen({ x: 5.5, z: -7 }, view);
    const w = screenToWorld(s, view);
    expect(w.x).toBeCloseTo(5.5, 9);
    expect(w.z).toBeCloseTo(-7, 9);
  });
  test("-Z is up, +X is right", () => {
    const c = worldToScreen({ x: view.cx, z: view.cz }, view);
    expect(c.sx).toBe(400);
    expect(c.sy).toBe(300);
    expect(worldToScreen({ x: view.cx, z: view.cz - 1 }, view).sy).toBeLessThan(300);
    expect(worldToScreen({ x: view.cx + 1, z: view.cz }, view).sx).toBeGreaterThan(400);
  });
});

describe("nudge", () => {
  test("fwd moves -Z", () => {
    expect(nudge(box(), "fwd", 0.5).position.z).toBe(-0.5);
    expect(nudge(box(), "back", 0.5).position.z).toBe(0.5);
    expect(nudge(box(), "left", 0.5).position.x).toBe(-0.5);
    expect(nudge(box(), "right", 0.5).position.x).toBe(0.5);
    expect(nudge(box(), "up", 0.5).position.y).toBe(0.5);
    expect(nudge(box(), "down", 0.5).position.y).toBe(-0.5);
  });
  test("rotR from yaw 0 gives -15, rotL gives +15", () => {
    const r = nudge(box(), "rotR", 0.5).rotation;
    expect(yawDeg(r)).toBeCloseTo(-15, 6);
    expect(yawDeg(nudge(box(), "rotL", 0.5).rotation)).toBeCloseTo(15, 6);
  });
  test("moves do not return a rotation", () => {
    expect(nudge(box(), "fwd", 1).rotation).toBeUndefined();
  });
});

describe("keyToNudge", () => {
  test("maps keys", () => {
    expect(keyToNudge("w")).toBe("fwd");
    expect(keyToNudge("S")).toBe("back");
    expect(keyToNudge("ArrowLeft")).toBe("left");
    expect(keyToNudge("d")).toBe("right");
    expect(keyToNudge("r")).toBe("up");
    expect(keyToNudge("f")).toBe("down");
    expect(keyToNudge("q")).toBe("rotL");
    expect(keyToNudge("e")).toBe("rotR");
    expect(keyToNudge("x")).toBeNull();
  });
});

describe("inSlice", () => {
  const e = box({ position: { x: 0, y: 5, z: 0 }, dimensions: { x: 1, y: 2, z: 1 } });
  test("overlap", () => {
    expect(inSlice(e, 0, 4.5)).toBe(true);
    expect(inSlice(e, 7, 9)).toBe(false);
  });
});

describe("shouldHandleKey", () => {
  test("ignores form fields", () => {
    expect(shouldHandleKey({ tagName: "INPUT" } as unknown as EventTarget)).toBe(false);
    expect(shouldHandleKey({ tagName: "TEXTAREA" } as unknown as EventTarget)).toBe(false);
    expect(shouldHandleKey({ tagName: "SELECT" } as unknown as EventTarget)).toBe(false);
    expect(
      shouldHandleKey({ tagName: "DIV", isContentEditable: true } as unknown as EventTarget),
    ).toBe(false);
    expect(shouldHandleKey({ tagName: "DIV" } as unknown as EventTarget)).toBe(true);
    expect(shouldHandleKey(null)).toBe(true);
  });
});

describe("typeColor", () => {
  test("known and fallback", () => {
    expect(typeColor("Box")).not.toBe(typeColor("Sphere"));
    expect(typeColor("Mystery")).toBe(typeColor("other"));
  });
});

const qmul = (a: Quat, b: Quat): Quat => ({
  x: a.w * b.x + a.x * b.w + a.y * b.z - a.z * b.y,
  y: a.w * b.y - a.x * b.z + a.y * b.w + a.z * b.x,
  z: a.w * b.z + a.x * b.y - a.y * b.x + a.z * b.w,
  w: a.w * b.w - a.x * b.x - a.y * b.y - a.z * b.z,
});
const norm = (q: Quat) => Math.hypot(q.x, q.y, q.z, q.w);
const scaleQ = (q: Quat, k: number): Quat => ({ x: q.x * k, y: q.y * k, z: q.z * k, w: q.w * k });
/** y of the forward vector (0,0,-1) rotated by q; q is used as given (no normalising). */
const forwardY = (q: Quat) => -2 * (q.y * q.z - q.w * q.x);

describe("rotating a pitched entity", () => {
  const half = (30 * Math.PI) / 360;
  const pitched = qmul(yawQuat(60), { x: Math.sin(half), y: 0, z: 0, w: Math.cos(half) });
  // As read back over the wire: float rounding leaves it slightly off unit length.
  const wire = scaleQ(pitched, 1.001);

  for (const [key, delta] of [
    ["rotL", 15],
    ["rotR", -15],
  ] as const) {
    test(`${key} changes yaw by exactly ${delta} and keeps pitch`, () => {
      const r = nudge(box({ rotation: wire }), key, 0.5).rotation as Quat;
      expect(Math.abs(norm(r) - 1)).toBeLessThan(1e-12);
      expect(Math.abs(yawDeg(r) - (yawDeg(pitched) + delta))).toBeLessThan(1e-9);
      expect(Math.abs(forwardY(r) - forwardY(pitched))).toBeLessThan(1e-9);
    });
  }

  test("24 quarter-steps come back to the start, still unit length", () => {
    let q: Quat = pitched;
    for (let i = 0; i < 24; i++) q = nudge(box({ rotation: q }), "rotL", 0.5).rotation as Quat;
    expect(Math.abs(norm(q) - 1)).toBeLessThan(1e-12);
    expect(Math.abs(yawDeg(q) - yawDeg(pitched))).toBeLessThan(1e-9);
    expect(Math.abs(forwardY(q) - forwardY(pitched))).toBeLessThan(1e-9);
  });
});

describe("fitView", () => {
  const size = { width: 800, height: 600 };
  const zone = box({
    id: "z",
    type: "Zone",
    position: { x: 100, y: 0, z: 100 },
    dimensions: { x: 50, y: 10, z: 50 },
  });
  test("frames the solids and ignores zones when there are solids", () => {
    const v = fitView([box({ position: { x: 2, y: 0, z: 4 } }), zone], size);
    expect(v?.cx).toBeCloseTo(2, 9);
    expect(v?.cz).toBeCloseTo(4, 9);
  });
  test("frames the zones when there are no solids", () => {
    const v = fitView([zone], size);
    expect(v?.cx).toBeCloseTo(100, 9);
    expect(v?.cz).toBeCloseTo(100, 9);
    // 50 m zone * 1.2 margin across the 600 px height
    expect(v?.scale).toBeCloseTo(600 / 60, 9);
  });
  test("nothing to frame gives null", () => {
    expect(fitView([], size)).toBeNull();
  });
});

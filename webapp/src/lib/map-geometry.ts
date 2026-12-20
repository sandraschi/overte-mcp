/**
 * Pure geometry and controller logic for the World Map page.
 *
 * Overte coordinates: Y up, right-handed, forward is -Z. On the top-down map
 * +X is right and -Z is up on screen.
 *
 * Yaw is rotation about +Y (right-handed), so positive yaw turns forward (-Z)
 * toward -X: counter-clockwise on the map. A clockwise turn on screen
 * (rotR) therefore DECREASES yaw.
 */

export type Vec3 = { x: number; y: number; z: number };
export type Quat = { x: number; y: number; z: number; w: number };

export interface MapEntity {
  id: string;
  name: string;
  type: string;
  position: Vec3;
  dimensions?: Vec3;
  rotation?: Quat;
  parentID?: string;
}

export type NudgeKey = "left" | "right" | "fwd" | "back" | "up" | "down" | "rotL" | "rotR";

export interface Footprint {
  cx: number;
  cz: number;
  w: number;
  d: number;
  yaw: number;
  outline: boolean;
  shape: "rect" | "ellipse";
}

export interface MapView {
  cx: number;
  cz: number;
  scale: number;
  width: number;
  height: number;
}

const DEFAULT_SIZE = 0.2;
const RAD = Math.PI / 180;

/** Heading about +Y in degrees, in (-180, 180]; 0 when no rotation. */
export function yawDeg(q?: Quat): number {
  if (!q) return 0;
  // Horizontal projection of the rotated forward vector (0,0,-1):
  // atan2(-fx, -fz) simplifies to this; robust to pitch and roll.
  const deg = Math.atan2(2 * (q.x * q.z + q.w * q.y), 1 - 2 * (q.x * q.x + q.y * q.y)) / RAD;
  return deg <= -180 ? 180 : deg;
}

export function yawQuat(deg: number): Quat {
  const half = (deg * RAD) / 2;
  return { x: 0, y: Math.sin(half), z: 0, w: Math.cos(half) };
}

export function footprint(e: MapEntity): Footprint {
  const d = e.dimensions;
  return {
    cx: e.position.x,
    cz: e.position.z,
    w: d ? d.x : DEFAULT_SIZE,
    d: d ? d.z : DEFAULT_SIZE,
    yaw: yawDeg(e.rotation),
    outline: e.type === "Zone",
    shape: e.type === "Sphere" ? "ellipse" : "rect",
  };
}

/** True when the entity's vertical extent overlaps [minY, maxY]. */
export function inSlice(e: MapEntity, minY: number, maxY: number): boolean {
  const half = (e.dimensions ? e.dimensions.y : DEFAULT_SIZE) / 2;
  return e.position.y + half >= minY && e.position.y - half <= maxY;
}

const TYPE_COLORS: Record<string, string> = {
  Box: "#3b82f6",
  Sphere: "#a855f7",
  Shape: "#06b6d4",
  Model: "#22c55e",
  Light: "#eab308",
  Text: "#f97316",
  Web: "#ec4899",
  Zone: "#64748b",
  ParticleEffect: "#ef4444",
  Image: "#14b8a6",
  other: "#94a3b8",
};

export function typeColor(type: string): string {
  return Object.hasOwn(TYPE_COLORS, type) ? TYPE_COLORS[type] : TYPE_COLORS.other;
}

export function worldToScreen(p: { x: number; z: number }, view: MapView) {
  return {
    sx: view.width / 2 + (p.x - view.cx) * view.scale,
    sy: view.height / 2 + (p.z - view.cz) * view.scale,
  };
}

export function screenToWorld(s: { sx: number; sy: number }, view: MapView) {
  return {
    x: view.cx + (s.sx - view.width / 2) / view.scale,
    z: view.cz + (s.sy - view.height / 2) / view.scale,
  };
}

/**
 * Move or rotate in world axes (not entity-relative). Rotation is composed
 * about world +Y so pitch and roll survive. rotL = +yaw (counter-clockwise on
 * the map), rotR = -yaw (clockwise).
 */
export function nudge(
  e: MapEntity,
  key: NudgeKey,
  step: number,
  yawStep = 15,
): { position: Vec3; rotation?: Quat } {
  const p = e.position;
  switch (key) {
    case "left":
      return { position: { ...p, x: p.x - step } };
    case "right":
      return { position: { ...p, x: p.x + step } };
    case "fwd":
      return { position: { ...p, z: p.z - step } };
    case "back":
      return { position: { ...p, z: p.z + step } };
    case "up":
      return { position: { ...p, y: p.y + step } };
    case "down":
      return { position: { ...p, y: p.y - step } };
    case "rotL":
    case "rotR": {
      const a = yawQuat(key === "rotL" ? yawStep : -yawStep);
      const q = e.rotation ?? { x: 0, y: 0, z: 0, w: 1 };
      // a * q (Hamilton product), a is a pure Y rotation
      return {
        position: { ...p },
        rotation: {
          x: a.w * q.x + a.y * q.z,
          y: a.w * q.y + a.y * q.w,
          z: a.w * q.z - a.y * q.x,
          w: a.w * q.w - a.y * q.y,
        },
      };
    }
  }
}

const KEYS: Record<string, NudgeKey> = {
  w: "fwd",
  s: "back",
  a: "left",
  d: "right",
  r: "up",
  f: "down",
  q: "rotL",
  e: "rotR",
  arrowup: "fwd",
  arrowdown: "back",
  arrowleft: "left",
  arrowright: "right",
};

export function keyToNudge(key: string): NudgeKey | null {
  const k = key.toLowerCase();
  return Object.hasOwn(KEYS, k) ? KEYS[k] : null;
}

/** False when focus is in a text-entry control, so typing never nudges. */
export function shouldHandleKey(target: EventTarget | null): boolean {
  if (!target) return true;
  const t = target as { tagName?: string; isContentEditable?: boolean };
  if (t.isContentEditable) return false;
  const tag = (t.tagName ?? "").toUpperCase();
  return tag !== "INPUT" && tag !== "TEXTAREA" && tag !== "SELECT";
}

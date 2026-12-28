import { useEffect, useRef, useState } from "react";
import {
  type Footprint,
  footprint,
  type MapEntity,
  type MapView,
  screenToWorld,
  typeColor,
  worldToScreen,
} from "../../lib/map-geometry";
import type { AreaRect } from "./SaveProjectPanel";

interface Props {
  entities: MapEntity[];
  selectedId: string | null;
  view: Omit<MapView, "width" | "height">;
  onViewChange: (v: Omit<MapView, "width" | "height">) => void;
  onSizeChange: (w: number, h: number) => void;
  onSelect: (id: string) => void;
  onGroundClick: (p: { x: number; z: number }) => void;
  dropPoint: { x: number; z: number } | null;
  armed: boolean;
  /** Dragging draws a rectangle instead of moving the map. */
  selecting: boolean;
  area: AreaRect | null;
  onArea: (a: AreaRect) => void;
  stale: boolean;
}

const MIN_SIDE = 0.05;
const GRID_STEPS = [1, 5, 10, 50, 100];

function gridStep(scale: number): number {
  return GRID_STEPS.find((s) => s * scale >= 28) ?? 100;
}

function sideOf(fp: Footprint) {
  const ok = (n: number) => (Number.isFinite(n) && n > 0 ? Math.max(n, MIN_SIDE) : MIN_SIDE);
  return { w: ok(fp.w), d: ok(fp.d) };
}

export function MapCanvas({
  entities,
  selectedId,
  view: v,
  onViewChange,
  onSizeChange,
  onSelect,
  onGroundClick,
  dropPoint,
  armed,
  selecting,
  area,
  onArea,
  stale,
}: Props) {
  const wrapRef = useRef<HTMLDivElement>(null);
  const svgRef = useRef<SVGSVGElement>(null);
  const [size, setSize] = useState({ width: 800, height: 600 });
  const drag = useRef<{ x: number; y: number; cx: number; cz: number; moved: boolean } | null>(
    null,
  );
  const suppressClick = useRef(false);
  const [drawn, setDrawn] = useState<AreaRect | null>(null);
  const viewRef = useRef(v);
  viewRef.current = v;

  useEffect(() => {
    const el = wrapRef.current;
    if (!el) return;
    const ro = new ResizeObserver(() => {
      const w = Math.max(1, Math.round(el.clientWidth));
      const h = Math.max(1, Math.round(el.clientHeight));
      setSize({ width: w, height: h });
      onSizeChange(w, h);
    });
    ro.observe(el);
    return () => ro.disconnect();
  }, [onSizeChange]);

  // Non-passive wheel listener so the page does not scroll while zooming.
  useEffect(() => {
    const el = svgRef.current;
    if (!el) return;
    const onWheel = (e: WheelEvent) => {
      e.preventDefault();
      const cur = viewRef.current;
      const rect = el.getBoundingClientRect();
      const full = { ...cur, width: rect.width, height: rect.height };
      const sx = e.clientX - rect.left;
      const sy = e.clientY - rect.top;
      const before = screenToWorld({ sx, sy }, full);
      const scale = Math.min(400, Math.max(1, cur.scale * (e.deltaY < 0 ? 1.15 : 1 / 1.15)));
      // keep the world point under the cursor fixed
      onViewChange({
        scale,
        cx: before.x - (sx - rect.width / 2) / scale,
        cz: before.z - (sy - rect.height / 2) / scale,
      });
    };
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
  }, [onViewChange]);

  const view: MapView = { ...v, ...size };
  const step = gridStep(v.scale);
  const topLeft = screenToWorld({ sx: 0, sy: 0 }, view);
  const bottomRight = screenToWorld({ sx: size.width, sy: size.height }, view);
  const vLines: number[] = [];
  for (let x = Math.ceil(topLeft.x / step) * step; x <= bottomRight.x; x += step) vLines.push(x);
  const hLines: number[] = [];
  for (let z = Math.ceil(topLeft.z / step) * step; z <= bottomRight.z; z += step) hLines.push(z);

  const zones = entities.filter((e) => e.type === "Zone");
  const others = entities
    .filter((e) => e.type !== "Zone")
    .sort((a, b) => {
      const fa = sideOf(footprint(a));
      const fb = sideOf(footprint(b));
      return fb.w * fb.d - fa.w * fa.d;
    });
  const origin = worldToScreen({ x: 0, z: 0 }, view);
  const rect = drawn ?? area;
  const showLabels = v.scale > 20;

  const renderEntity = (e: MapEntity) => {
    const fp = footprint(e);
    const { w, d } = sideOf(fp);
    const { sx, sy } = worldToScreen({ x: fp.cx, z: fp.cz }, view);
    const pw = w * v.scale;
    const pd = d * v.scale;
    const color = typeColor(e.type);
    const selected = e.id === selectedId;
    return (
      <g key={e.id} transform={`translate(${sx} ${sy})`}>
        <g transform={`rotate(${-fp.yaw})`}>
          {fp.shape === "ellipse" ? (
            // biome-ignore lint/a11y/noStaticElementInteractions: pointer-only map; keyboard control is on the controller panel
            <ellipse
              data-testid="map-entity"
              data-entity-id={e.id}
              rx={pw / 2}
              ry={pd / 2}
              fill={`${color}55`}
              stroke={color}
              strokeWidth={1.5}
              style={{ cursor: "pointer" }}
              onClick={(ev) => {
                ev.stopPropagation();
                if (!suppressClick.current) onSelect(e.id);
              }}
            />
          ) : (
            // biome-ignore lint/a11y/noStaticElementInteractions: pointer-only map; keyboard control is on the controller panel
            <rect
              data-testid="map-entity"
              data-entity-id={e.id}
              x={-pw / 2}
              y={-pd / 2}
              width={pw}
              height={pd}
              fill={fp.outline ? "none" : `${color}55`}
              stroke={color}
              strokeWidth={fp.outline ? 1.5 : 1.5}
              strokeDasharray={fp.outline ? "6 4" : undefined}
              pointerEvents={fp.outline ? "stroke" : "all"}
              style={{ cursor: "pointer" }}
              onClick={(ev) => {
                ev.stopPropagation();
                if (!suppressClick.current) onSelect(e.id);
              }}
            />
          )}
          {selected && (
            <rect
              x={-pw / 2 - 3}
              y={-pd / 2 - 3}
              width={pw + 6}
              height={pd + 6}
              fill="none"
              stroke="#f59e0b"
              strokeWidth={2}
              pointerEvents="none"
              data-testid="selection-ring"
            />
          )}
        </g>
        {showLabels && (
          <text
            y={-Math.max(pw, pd) / 2 - 6}
            textAnchor="middle"
            fontSize={11}
            fill="#e2e8f0"
            pointerEvents="none"
          >
            {e.name}
          </text>
        )}
      </g>
    );
  };

  return (
    <div
      ref={wrapRef}
      className="relative w-full h-full overflow-hidden rounded-xl border border-white/10 bg-slate-950"
    >
      {/* biome-ignore lint/a11y/useKeyWithClickEvents: pointer-only map; keyboard control is on the controller panel */}
      <svg
        ref={svgRef}
        data-testid="map-svg"
        data-view={JSON.stringify({ cx: v.cx, cz: v.cz, scale: v.scale, ...size })}
        width={size.width}
        height={size.height}
        style={{ display: "block", cursor: armed ? "copy" : "crosshair", touchAction: "none" }}
        onPointerDown={(e) => {
          // Keeps the drag alive when the pointer leaves the map.
          if (selecting) e.currentTarget.setPointerCapture(e.pointerId);
          drag.current = { x: e.clientX, y: e.clientY, cx: v.cx, cz: v.cz, moved: false };
          suppressClick.current = false;
        }}
        onPointerMove={(e) => {
          const d = drag.current;
          if (!d) return;
          const dx = e.clientX - d.x;
          const dy = e.clientY - d.y;
          if (!d.moved && Math.hypot(dx, dy) < 4) return;
          d.moved = true;
          suppressClick.current = true;
          if (selecting) {
            const r = e.currentTarget.getBoundingClientRect();
            const a = screenToWorld({ sx: d.x - r.left, sy: d.y - r.top }, view);
            const b = screenToWorld({ sx: e.clientX - r.left, sy: e.clientY - r.top }, view);
            setDrawn({
              min: [Math.min(a.x, b.x), Math.min(a.z, b.z)],
              max: [Math.max(a.x, b.x), Math.max(a.z, b.z)],
            });
            return;
          }
          onViewChange({ scale: v.scale, cx: d.cx - dx / v.scale, cz: d.cz - dy / v.scale });
        }}
        onPointerUp={() => {
          drag.current = null;
          if (drawn) onArea(drawn);
          setDrawn(null);
        }}
        onPointerLeave={() => {
          drag.current = null;
        }}
        onClick={(e) => {
          if (suppressClick.current) {
            suppressClick.current = false;
            return;
          }
          const rect = e.currentTarget.getBoundingClientRect();
          onGroundClick(
            screenToWorld({ sx: e.clientX - rect.left, sy: e.clientY - rect.top }, view),
          );
        }}
      >
        <title>World map, top-down</title>
        <g>
          {vLines.map((x) => {
            const { sx } = worldToScreen({ x, z: 0 }, view);
            return (
              <line
                key={`v${x}`}
                x1={sx}
                x2={sx}
                y1={0}
                y2={size.height}
                stroke="#fff"
                strokeOpacity={x % (step * 5) === 0 ? 0.12 : 0.05}
              />
            );
          })}
          {hLines.map((z) => {
            const { sy } = worldToScreen({ x: 0, z }, view);
            return (
              <line
                key={`h${z}`}
                x1={0}
                x2={size.width}
                y1={sy}
                y2={sy}
                stroke="#fff"
                strokeOpacity={z % (step * 5) === 0 ? 0.12 : 0.05}
              />
            );
          })}
        </g>
        <g pointerEvents="none">
          <line
            x1={0}
            x2={size.width}
            y1={origin.sy}
            y2={origin.sy}
            stroke="#ef4444"
            strokeOpacity={0.6}
          />
          <line
            x1={origin.sx}
            x2={origin.sx}
            y1={0}
            y2={size.height}
            stroke="#3b82f6"
            strokeOpacity={0.6}
          />
          <text x={origin.sx + 6} y={origin.sy - 6} fontSize={11} fill="#94a3b8">
            0,0
          </text>
        </g>
        <g opacity={stale ? 0.4 : 1}>
          {zones.map(renderEntity)}
          {others.map(renderEntity)}
        </g>
        {rect &&
          (() => {
            const p = worldToScreen({ x: rect.min[0], z: rect.min[1] }, view);
            const q = worldToScreen({ x: rect.max[0], z: rect.max[1] }, view);
            return (
              <rect
                data-testid="map-area"
                x={p.sx}
                y={p.sy}
                width={q.sx - p.sx}
                height={q.sy - p.sy}
                fill="#f59e0b22"
                stroke="#f59e0b"
                strokeDasharray="6 4"
                pointerEvents="none"
              />
            );
          })()}
        {dropPoint &&
          (() => {
            const p = worldToScreen(dropPoint, view);
            return (
              <g pointerEvents="none" data-testid="drop-marker" stroke="#f59e0b" strokeWidth={1.5}>
                <circle cx={p.sx} cy={p.sy} r={7} fill="none" />
                <line x1={p.sx - 12} x2={p.sx + 12} y1={p.sy} y2={p.sy} />
                <line x1={p.sx} x2={p.sx} y1={p.sy - 12} y2={p.sy + 12} />
              </g>
            );
          })()}
      </svg>
      <div className="absolute bottom-2 left-3 text-sm text-slate-300 pointer-events-none font-mono">
        grid {step} m · {v.scale.toFixed(1)} px/m
      </div>
    </div>
  );
}

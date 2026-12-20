import { keepPreviousData, useQuery } from "@tanstack/react-query";
import { AlertTriangle, Map as MapIcon, Maximize, Pause, Play } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { ControllerPanel } from "../components/map/ControllerPanel";
import { MapCanvas } from "../components/map/MapCanvas";
import { PropPalette } from "../components/map/PropPalette";
import { mapApi } from "../lib/map-api";
import {
  footprint,
  inSlice,
  keyToNudge,
  type MapEntity,
  type NudgeKey,
  nudge,
  type Quat,
  shouldHandleKey,
  type Vec3,
} from "../lib/map-geometry";

type View = { cx: number; cz: number; scale: number };
type Override = { position: Vec3; rotation?: Quat };

const DEFAULT_VIEW: View = { cx: 0, cz: 0, scale: 25 };
const MAX_RADIUS = 500;
const num = (v: string, fallback = 0) => {
  const n = Number(v);
  return Number.isFinite(n) ? n : fallback;
};

const field =
  "bg-slate-900 border border-white/10 rounded-lg px-2 py-1 text-slate-200 text-sm w-20";

export function MapPage() {
  const [centre, setCentre] = useState({ x: 0, z: 0 });
  const [radius, setRadius] = useState(50);
  const [yMin, setYMin] = useState(-10);
  const [yMax, setYMax] = useState(50);
  const [paused, setPaused] = useState(false);
  const [view, setView] = useState<View>(DEFAULT_VIEW);
  const [size, setSize] = useState({ width: 800, height: 600 });
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [drop, setDrop] = useState<{ x: number; z: number } | null>(null);
  const [step, setStep] = useState(0.5);
  const [armedId, setArmedId] = useState<string | null>(null);
  const [yaw, setYaw] = useState(0);
  const [dropY, setDropY] = useState(0);
  const [permanent, setPermanent] = useState(false);
  const [overrides, setOverrides] = useState<Record<string, Override>>({});
  const [busy, setBusy] = useState(false);
  const [actionError, setActionError] = useState<string | null>(null);
  const inflight = useRef<Record<string, number>>({});
  const fitted = useRef(false);

  const nearby = useQuery({
    queryKey: ["map-nearby", centre.x, centre.z, radius],
    queryFn: async () => {
      const r = await mapApi<{ items: MapEntity[]; count: number }>("/api/overte/nearby", {
        position: [centre.x, 0, centre.z],
        radius,
      });
      return r.items;
    },
    refetchInterval: paused ? false : 3000,
    retry: false,
    placeholderData: keepPreviousData,
  });
  const { refetch } = nearby;

  const entities: MapEntity[] = (nearby.data ?? [])
    .filter((e) => inSlice(e, yMin, yMax))
    .map((e) => (overrides[e.id] ? { ...e, ...overrides[e.id] } : e));
  const selected = entities.find((e) => e.id === selectedId) ?? null;
  const stale = nearby.isError && nearby.data !== undefined;
  const bannerText = actionError ?? (nearby.isError ? (nearby.error as Error).message : null);

  const fit = useCallback(
    (list: MapEntity[]) => {
      const solid = list.filter((e) => e.type !== "Zone");
      const use = solid.length ? solid : list;
      if (!use.length) return;
      let x0 = Infinity;
      let x1 = -Infinity;
      let z0 = Infinity;
      let z1 = -Infinity;
      for (const e of use) {
        const f = footprint(e);
        const hw = (Number.isFinite(f.w) ? f.w : 0.2) / 2;
        const hd = (Number.isFinite(f.d) ? f.d : 0.2) / 2;
        x0 = Math.min(x0, f.cx - hw);
        x1 = Math.max(x1, f.cx + hw);
        z0 = Math.min(z0, f.cz - hd);
        z1 = Math.max(z1, f.cz + hd);
      }
      const w = Math.max(x1 - x0, 1) * 1.2;
      const h = Math.max(z1 - z0, 1) * 1.2;
      setView({
        cx: (x0 + x1) / 2,
        cz: (z0 + z1) / 2,
        scale: Math.min(200, Math.max(2, Math.min(size.width / w, size.height / h))),
      });
    },
    [size],
  );

  // Frame the entities once, on the first successful load.
  useEffect(() => {
    if (!fitted.current && nearby.data && nearby.data.length) {
      fitted.current = true;
      fit(nearby.data);
    }
  }, [nearby.data, fit]);

  const onSizeChange = useCallback((width: number, height: number) => {
    setSize((s) => (s.width === width && s.height === height ? s : { width, height }));
  }, []);

  const fail = useCallback(
    (e: unknown) => setActionError(e instanceof Error ? e.message : String(e)),
    [],
  );

  const doNudge = useCallback(
    async (key: NudgeKey) => {
      if (!selected) return;
      const id = selected.id;
      const next = nudge(selected, key, step);
      setActionError(null);
      setOverrides((o) => ({ ...o, [id]: next }));
      inflight.current[id] = (inflight.current[id] ?? 0) + 1;
      try {
        await mapApi("/api/overte/update", {
          entity_id: id,
          position: [next.position.x, next.position.y, next.position.z],
          ...(next.rotation ? { extra_properties: { rotation: next.rotation } } : {}),
        });
        await refetch();
      } catch (e) {
        fail(e);
      } finally {
        inflight.current[id] -= 1;
        if (inflight.current[id] === 0) {
          setOverrides((o) => {
            const { [id]: _drop, ...rest } = o;
            return rest;
          });
        }
      }
    },
    [selected, step, refetch, fail],
  );

  const doNudgeRef = useRef(doNudge);
  doNudgeRef.current = doNudge;
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if (e.key === "Escape") {
        setArmedId(null);
        return;
      }
      if (e.ctrlKey || e.metaKey || e.altKey || !shouldHandleKey(e.target)) return;
      const k = keyToNudge(e.key);
      if (!k) return;
      e.preventDefault();
      void doNudgeRef.current(k);
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, []);

  const duplicate = async () => {
    if (!selected) return;
    setBusy(true);
    setActionError(null);
    try {
      const r = await mapApi<{ properties: Record<string, unknown> }>(
        `/api/overte/entity/${encodeURIComponent(selected.id)}?properties=all`,
      );
      const p = r.properties ?? {};
      const col = p.color as { red: number; green: number; blue: number } | undefined;
      const dims = (p.dimensions as Vec3 | undefined) ?? selected.dimensions;
      await mapApi("/api/overte/spawn", {
        name: `${selected.name || selected.type} copy`,
        type: selected.type,
        position: [selected.position.x + 1, selected.position.y, selected.position.z],
        ...(dims ? { scale: [dims.x, dims.y, dims.z] } : {}),
        ...(col ? { color: [col.red / 255, col.green / 255, col.blue / 255] } : {}),
        ...(typeof p.modelURL === "string" && p.modelURL ? { model_url: p.modelURL } : {}),
        ...(selected.rotation ? { extra_properties: { rotation: selected.rotation } } : {}),
        permanent,
      });
      await refetch();
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const remove = async () => {
    if (!selected) return;
    setBusy(true);
    setActionError(null);
    try {
      await mapApi("/api/overte/delete", { entity_id: selected.id });
      setSelectedId(null);
      await refetch();
    } catch (e) {
      fail(e);
    } finally {
      setBusy(false);
    }
  };

  const onGroundClick = async (p: { x: number; z: number }) => {
    setDrop(p);
    setSelectedId(null);
    if (!armedId) return;
    setActionError(null);
    try {
      const r = await mapApi<{ entity_ids: string[] }>("/api/overte/props/spawn", {
        prop: armedId,
        position: [p.x, dropY, p.z],
        yaw,
        permanent,
      });
      await refetch();
      if (r.entity_ids?.[0]) setSelectedId(r.entity_ids[0]);
    } catch (e) {
      fail(e);
    }
  };

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center gap-4">
        <div className="glass-panel" style={{ padding: "12px", borderRadius: "12px" }}>
          <MapIcon className="w-6 h-6 text-amber-500" />
        </div>
        <div>
          <h2 className="text-xl font-bold tracking-tight text-white">World Map</h2>
          <p className="text-sm text-slate-300">
            Top-down view of the domain. Select an entity to move it, or arm a prop and click the
            map to drop it.
          </p>
        </div>
      </div>

      {bannerText && (
        <div
          data-testid="map-banner"
          role="alert"
          className="glass-panel border border-amber-500/30 flex items-center gap-3 text-amber-300 text-sm px-4 py-2"
        >
          <AlertTriangle className="w-4 h-4 shrink-0" />
          <span className="flex-1">{bannerText}</span>
          {actionError && (
            <button
              type="button"
              onClick={() => setActionError(null)}
              className="text-sm font-bold uppercase text-amber-300 bg-transparent border-0 cursor-pointer"
            >
              Dismiss
            </button>
          )}
        </div>
      )}

      <div className="glass-panel flex flex-wrap items-end gap-4 text-sm text-slate-300">
        <label className="space-y-1">
          Centre X
          <input
            type="number"
            aria-label="Centre X"
            className={`${field} block`}
            value={centre.x}
            onChange={(e) => {
              const x = num(e.target.value);
              setCentre((c) => ({ ...c, x }));
              setView((v) => ({ ...v, cx: x }));
            }}
          />
        </label>
        <label className="space-y-1">
          Centre Z
          <input
            type="number"
            aria-label="Centre Z"
            className={`${field} block`}
            value={centre.z}
            onChange={(e) => {
              const z = num(e.target.value);
              setCentre((c) => ({ ...c, z }));
              setView((v) => ({ ...v, cz: z }));
            }}
          />
        </label>
        <label className="space-y-1">
          Radius (max {MAX_RADIUS})
          <input
            type="number"
            aria-label="Radius"
            className={`${field} block`}
            min={1}
            max={MAX_RADIUS}
            value={radius}
            onChange={(e) => setRadius(Math.min(MAX_RADIUS, Math.max(1, num(e.target.value, 1))))}
          />
        </label>
        <label className="space-y-1">
          Y min
          <input
            type="number"
            aria-label="Y min"
            className={`${field} block`}
            value={yMin}
            onChange={(e) => setYMin(num(e.target.value))}
          />
        </label>
        <label className="space-y-1">
          Y max
          <input
            type="number"
            aria-label="Y max"
            className={`${field} block`}
            value={yMax}
            onChange={(e) => setYMax(num(e.target.value))}
          />
        </label>
        <button
          type="button"
          data-testid="fit-btn"
          onClick={() => fit(entities)}
          className="flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/5 px-3 py-1.5 font-bold text-slate-200 hover:bg-amber-500/15 cursor-pointer"
        >
          <Maximize className="w-3.5 h-3.5" /> Fit
        </button>
        <button
          type="button"
          data-testid="pause-btn"
          aria-pressed={paused}
          onClick={() => setPaused((p) => !p)}
          className="flex items-center gap-1.5 rounded-lg border border-white/10 bg-white/5 px-3 py-1.5 font-bold text-slate-200 hover:bg-amber-500/15 cursor-pointer"
        >
          {paused ? <Play className="w-3.5 h-3.5" /> : <Pause className="w-3.5 h-3.5" />}
          {paused ? "Resume" : "Pause"}
        </button>
        <span className="ml-auto font-mono">
          {nearby.data ? `${entities.length}/${nearby.data.length} entities` : "…"}
          {drop ? ` · drop ${drop.x.toFixed(1)}, ${drop.z.toFixed(1)}` : ""}
        </span>
      </div>

      <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">
        <div className="lg:col-span-8 relative h-[calc(100vh-22rem)] min-h-[420px]">
          <MapCanvas
            entities={entities}
            selectedId={selectedId}
            view={view}
            onViewChange={setView}
            onSizeChange={onSizeChange}
            onSelect={setSelectedId}
            onGroundClick={onGroundClick}
            dropPoint={drop}
            armed={armedId !== null}
            stale={stale}
          />
          {nearby.isError && !nearby.data && (
            <div className="absolute inset-0 flex items-center justify-center text-sm text-slate-300 pointer-events-none">
              Map unavailable — no entity data yet.
            </div>
          )}
        </div>
        <div className="lg:col-span-4 space-y-6">
          <ControllerPanel
            entity={selected}
            step={step}
            onStep={setStep}
            onNudge={(k) => void doNudge(k)}
            onDuplicate={() => void duplicate()}
            onDelete={() => void remove()}
            busy={busy}
          />
          <PropPalette
            armedId={armedId}
            onArm={setArmedId}
            yaw={yaw}
            onYaw={setYaw}
            dropY={dropY}
            onDropY={setDropY}
            permanent={permanent}
            onPermanent={setPermanent}
          />
        </div>
      </div>
    </div>
  );
}

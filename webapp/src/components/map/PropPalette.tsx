import { useQuery } from "@tanstack/react-query";
import { Package, Search } from "lucide-react";
import { useState } from "react";
import { mapApi, type PropsResponse } from "../../lib/map-api";

interface Props {
  armedId: string | null;
  onArm: (id: string | null) => void;
  yaw: number;
  onYaw: (n: number) => void;
  dropY: number;
  onDropY: (n: number) => void;
  permanent: boolean;
  onPermanent: (b: boolean) => void;
}

const input =
  "bg-slate-900 border border-white/10 rounded-lg px-2 py-1 text-slate-200 text-sm w-full";

export function PropPalette({
  armedId,
  onArm,
  yaw,
  onYaw,
  dropY,
  onDropY,
  permanent,
  onPermanent,
}: Props) {
  const [q, setQ] = useState("");
  const { data, error, isLoading } = useQuery({
    queryKey: ["map-props"],
    queryFn: () => mapApi<PropsResponse>("/api/overte/props"),
    retry: false,
  });

  const needle = q.trim().toLowerCase();
  const shown = (data?.props ?? []).filter(
    (p) =>
      !needle ||
      p.name.toLowerCase().includes(needle) ||
      p.id.toLowerCase().includes(needle) ||
      p.category.toLowerCase().includes(needle),
  );
  const groups = new Map<string, typeof shown>();
  for (const p of shown) {
    const g = groups.get(p.category);
    if (g) g.push(p);
    else groups.set(p.category, [p]);
  }

  return (
    <div className="glass-panel space-y-3">
      <div className="flex items-center gap-2 border-b border-white/[0.05] pb-3">
        <Package className="w-4 h-4 text-amber-500" />
        <h3 className="text-sm font-bold uppercase tracking-wider text-white">Props</h3>
      </div>

      <div className="relative">
        <Search className="w-3.5 h-3.5 text-slate-300 absolute left-2.5 top-2" />
        <input
          data-testid="prop-search"
          value={q}
          onChange={(e) => setQ(e.target.value)}
          placeholder="Search props"
          aria-label="Search props"
          className={`${input} pl-8`}
        />
      </div>

      <div className="grid grid-cols-3 gap-2 text-sm">
        <label className="space-y-1 text-slate-300">
          Yaw °
          <input
            type="number"
            data-testid="prop-yaw"
            value={yaw}
            onChange={(e) => onYaw(Number(e.target.value) || 0)}
            className={input}
          />
        </label>
        <label className="space-y-1 text-slate-300">
          Y (m)
          <input
            type="number"
            step={0.1}
            data-testid="prop-y"
            value={dropY}
            onChange={(e) => onDropY(Number(e.target.value) || 0)}
            className={input}
          />
        </label>
        <label className="flex flex-col justify-end gap-1 text-slate-300">
          <span>Permanent</span>
          <input
            type="checkbox"
            checked={permanent}
            onChange={(e) => onPermanent(e.target.checked)}
            className="h-5 w-5"
          />
        </label>
      </div>

      {armedId && (
        <p
          data-testid="armed-note"
          className="text-sm text-amber-300 bg-amber-500/10 border border-amber-500/30 rounded-lg px-2.5 py-1.5"
        >
          Armed: <b>{armedId}</b>. Click the map to place it. Esc to cancel.
        </p>
      )}

      <div className="max-h-80 overflow-y-auto space-y-3 pr-1">
        {isLoading && <p className="text-sm text-slate-300">Loading catalogue…</p>}
        {error && <p className="text-sm text-red-300">{(error as Error).message}</p>}
        {data && data.errors.length > 0 && (
          <p className="text-sm text-amber-300">
            {data.errors.length} catalogue entr{data.errors.length === 1 ? "y" : "ies"} failed to
            load.
          </p>
        )}
        {data && shown.length === 0 && <p className="text-sm text-slate-300">No props match.</p>}
        {[...groups.entries()].map(([cat, items]) => (
          <div key={cat} className="space-y-1">
            <p className="text-sm font-bold uppercase tracking-wider text-slate-300">{cat}</p>
            {items.map((p) => (
              <button
                type="button"
                key={p.id}
                data-testid="prop-item"
                data-prop-id={p.id}
                aria-pressed={armedId === p.id}
                title={p.description}
                onClick={() => onArm(armedId === p.id ? null : p.id)}
                className={`w-full text-left rounded-lg border px-2.5 py-1.5 text-sm cursor-pointer transition-all ${
                  armedId === p.id
                    ? "border-amber-500/60 bg-amber-500/15 text-white"
                    : "border-white/10 bg-white/5 text-slate-200 hover:bg-white/10"
                }`}
              >
                <span className="font-semibold">{p.name}</span>
                <span className="text-slate-300">
                  {" "}
                  · {p.parts.length} part{p.parts.length === 1 ? "" : "s"}
                </span>
              </button>
            ))}
          </div>
        ))}
      </div>
    </div>
  );
}

import {
  ArrowDown,
  ArrowLeft,
  ArrowRight,
  ArrowUp,
  ChevronsDown,
  ChevronsUp,
  Copy,
  Move,
  RotateCcw,
  RotateCw,
  Trash2,
} from "lucide-react";
import { useState } from "react";
import { type MapEntity, type NudgeKey, yawDeg } from "../../lib/map-geometry";

export const STEPS = [0.05, 0.1, 0.5, 1, 5];

interface Props {
  entity: MapEntity | null;
  step: number;
  onStep: (s: number) => void;
  onNudge: (k: NudgeKey) => void;
  onDuplicate: () => void;
  onDelete: () => void;
  busy: boolean;
}

const fmt = (n: number) => n.toFixed(2);
const vec = (v: { x: number; y: number; z: number }) => `${fmt(v.x)}, ${fmt(v.y)}, ${fmt(v.z)}`;

const PAD: { key: NudgeKey | null; icon: typeof ArrowUp; label: string; hint: string }[] = [
  { key: "rotL", icon: RotateCcw, label: "Rotate left", hint: "Q" },
  { key: "fwd", icon: ArrowUp, label: "Forward (-Z)", hint: "W" },
  { key: "rotR", icon: RotateCw, label: "Rotate right", hint: "E" },
  { key: "left", icon: ArrowLeft, label: "Left (-X)", hint: "A" },
  { key: null, icon: Move, label: "", hint: "" },
  { key: "right", icon: ArrowRight, label: "Right (+X)", hint: "D" },
  { key: "down", icon: ChevronsDown, label: "Down (-Y)", hint: "F" },
  { key: "back", icon: ArrowDown, label: "Back (+Z)", hint: "S" },
  { key: "up", icon: ChevronsUp, label: "Up (+Y)", hint: "R" },
];

const btn =
  "flex items-center justify-center rounded-lg border border-white/10 bg-white/5 text-slate-200 hover:bg-amber-500/15 hover:text-white disabled:opacity-40 disabled:cursor-not-allowed cursor-pointer transition-all py-2";

export function ControllerPanel({
  entity,
  step,
  onStep,
  onNudge,
  onDuplicate,
  onDelete,
  busy,
}: Props) {
  const [confirming, setConfirming] = useState(false);
  const [copied, setCopied] = useState(false);

  const noRotation = !!entity && !entity.rotation;

  const copyId = async () => {
    if (!entity) return;
    try {
      await navigator.clipboard.writeText(entity.id);
      setCopied(true);
      setTimeout(() => setCopied(false), 1200);
    } catch {
      // clipboard unavailable (insecure context); id stays selectable text
    }
  };

  return (
    <div data-testid="selection-panel" className="glass-panel space-y-4">
      <h3 className="text-sm font-bold uppercase tracking-wider text-white border-b border-white/[0.05] pb-3">
        Controller
      </h3>
      {!entity ? (
        <p className="text-sm text-slate-300">
          Click an entity on the map to select it. Click empty space to set the drop point.
        </p>
      ) : (
        <>
          <div className="space-y-1 text-sm">
            <div className="flex items-center justify-between gap-2">
              <p className="font-bold text-white truncate" title={entity.name}>
                {entity.name || "(unnamed)"}
              </p>
              <span className="text-sm font-bold uppercase tracking-wider bg-white/5 border border-white/10 px-2.5 py-0.5 rounded-full text-slate-300">
                {entity.type}
              </span>
            </div>
            <button
              type="button"
              onClick={copyId}
              title="Copy entity id"
              className="font-mono text-sm text-slate-300 hover:text-white cursor-pointer bg-transparent border-0 p-0 text-left break-all"
            >
              {entity.id} {copied ? "(copied)" : ""}
            </button>
            <div className="grid grid-cols-[auto_1fr] gap-x-3 gap-y-1 bg-black/20 p-2.5 rounded-lg border border-white/[0.03]">
              <span className="text-slate-300">Position</span>
              <span className="font-mono text-slate-200 text-right">{vec(entity.position)}</span>
              <span className="text-slate-300">Dimensions</span>
              <span className="font-mono text-slate-200 text-right">
                {entity.dimensions ? vec(entity.dimensions) : "unknown"}
              </span>
              <span className="text-slate-300">Yaw</span>
              <span className="font-mono text-slate-200 text-right">
                {entity.rotation ? `${yawDeg(entity.rotation).toFixed(1)}°` : "unknown"}
              </span>
            </div>
          </div>

          <div className="flex items-center gap-2 text-sm">
            <label htmlFor="map-step" className="text-slate-300 font-bold uppercase tracking-wider">
              Step
            </label>
            <select
              id="map-step"
              data-testid="step-select"
              value={step}
              onChange={(e) => onStep(Number(e.target.value))}
              className="bg-slate-900 border border-white/10 rounded-lg px-2 py-1 text-slate-200"
            >
              {STEPS.map((s) => (
                <option key={s} value={s}>
                  {s} m
                </option>
              ))}
            </select>
          </div>

          <div className="grid grid-cols-3 gap-1.5">
            {PAD.map((p, i) =>
              p.key ? (
                <button
                  key={p.key}
                  type="button"
                  data-testid={`nudge-${p.key}`}
                  className={btn}
                  disabled={noRotation && (p.key === "rotL" || p.key === "rotR")}
                  title={`${p.label} (${p.hint})`}
                  aria-label={p.label}
                  onClick={() => p.key && onNudge(p.key)}
                >
                  <p.icon className="w-4 h-4" />
                </button>
              ) : (
                <div key={`c${i}`} className="flex items-center justify-center text-slate-600">
                  <p.icon className="w-4 h-4" />
                </div>
              ),
            )}
          </div>
          {noRotation && (
            <p data-testid="rotation-hint" className="text-sm text-amber-300">
              rotation unknown — update the bridge (2.2.0+) to rotate
            </p>
          )}
          <p className="text-sm text-slate-300">
            Keys: WASD/arrows move, R/F up/down, Q/E rotate 15°.
          </p>

          <div className="flex gap-2">
            <button
              type="button"
              className={`${btn} flex-1 gap-1.5 text-sm font-bold`}
              onClick={onDuplicate}
              disabled={busy}
            >
              <Copy className="w-3.5 h-3.5" /> Duplicate
            </button>
            <button
              type="button"
              className={`${btn} flex-1 gap-1.5 text-sm font-bold hover:bg-red-500/15 hover:text-red-300`}
              onClick={() => setConfirming(true)}
              disabled={busy}
            >
              <Trash2 className="w-3.5 h-3.5" /> Delete
            </button>
          </div>

          {confirming && (
            <div
              role="alertdialog"
              aria-label="Confirm delete"
              data-testid="delete-confirm"
              className="rounded-lg border border-red-500/30 bg-red-500/10 p-3 space-y-2 text-sm"
            >
              <p className="text-red-200">
                Delete <b>{entity.name || entity.id}</b> from the world?
              </p>
              <div className="flex gap-2">
                <button
                  type="button"
                  className={`${btn} flex-1 text-sm font-bold`}
                  onClick={() => setConfirming(false)}
                >
                  Cancel
                </button>
                <button
                  type="button"
                  data-testid="delete-confirm-yes"
                  className={`${btn} flex-1 text-sm font-bold bg-red-500/20 text-red-200`}
                  onClick={() => {
                    setConfirming(false);
                    onDelete();
                  }}
                >
                  Delete
                </button>
              </div>
            </div>
          )}
        </>
      )}
    </div>
  );
}

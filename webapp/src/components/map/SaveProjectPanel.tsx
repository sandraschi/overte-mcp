import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";
import { Link } from "react-router-dom";
import { type ProjectsResponse, uniqueId } from "../../lib/library";
import { mapApi } from "../../lib/map-api";

export interface AreaRect {
  min: [number, number];
  max: [number, number];
}

interface Report {
  members: { id: string; name: string; type: string }[];
  left_out: { id: string; name: string; type: string; reason: string }[];
  notes: string[];
  scripts: string[];
  bounds: [number, number, number];
}

const URL = "/api/overte/library/projects/save";
const input = "w-full bg-black/30 border border-white/10 rounded-lg px-3 py-2 text-sm text-white";
const btn =
  "px-3 py-1.5 rounded-lg border border-white/10 text-sm font-bold text-white hover:bg-white/5 disabled:opacity-40";
const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

/** What is in the selected area, and the form to save it. Remounted for each new area. */
export function SaveProjectPanel({
  area,
  drag,
  yMin,
  yMax,
  onClose,
}: {
  area: AreaRect;
  /** Number of the drag, so that the same rectangle drawn again is read again. */
  drag: number;
  yMin: number;
  yMax: number;
  onClose: () => void;
}) {
  const [zones, setZones] = useState(false);
  const [skip, setSkip] = useState<string[]>([]);
  const [target, setTarget] = useState("");
  const [name, setName] = useState("");
  const queryClient = useQueryClient();
  const request = { area: { ...area, y_min: yMin, y_max: yMax }, include_zones: zones };

  const look = useQuery({
    queryKey: ["project-look", drag, request],
    queryFn: () => mapApi<Report>(URL, { ...request, dry_run: true }),
    retry: false,
    staleTime: Number.POSITIVE_INFINITY,
    gcTime: 0,
  });
  const projects = useQuery({
    queryKey: ["projects"],
    queryFn: () => mapApi<ProjectsResponse>("/api/overte/library/projects"),
  });
  const existing = projects.data?.items ?? [];
  const old = existing.find((p) => p.id === target);
  const save = useMutation({
    mutationFn: () => {
      const taken = [
        ...existing.map((p) => p.id),
        ...(projects.data?.errors ?? []).map((e) => e.file.replace(/\.json$/, "")),
      ];
      return mapApi<Report & { item: { name: string; object_count: number } }>(URL, {
        ...request,
        exclude: skip,
        ...(old
          ? { id: old.id, revision: old.revision }
          : { id: uniqueId(name, taken), name: name.trim() }),
      });
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["projects"] }),
  });
  const found = look.data;
  const count = found ? found.members.filter((m) => !skip.includes(m.id)).length : 0;
  const error = save.error ?? look.error;

  return (
    <div className="glass-panel space-y-3 text-sm text-slate-300" data-testid="save-project">
      <h3 className="font-bold uppercase tracking-wider text-white">Save as project</h3>
      {look.isFetching && <p>Reading the area…</p>}
      {found && (
        <>
          <p>
            {count} {count === 1 ? "object" : "objects"}. Untick what should stay out, such as the
            ground.
          </p>
          <ul className="max-h-48 overflow-y-auto space-y-1">
            {found.members.map((m) => (
              <li key={m.id}>
                <label className="flex items-center gap-2">
                  <input
                    type="checkbox"
                    checked={!skip.includes(m.id)}
                    onChange={(e) =>
                      setSkip((s) =>
                        e.target.checked ? s.filter((i) => i !== m.id) : [...s, m.id],
                      )
                    }
                  />
                  <span>{m.name || "(no name)"}</span>
                  <span className="text-slate-500">{m.type}</span>
                </label>
              </li>
            ))}
          </ul>
          {found.left_out.map((l) => (
            <p key={l.id} className="text-amber-300">
              Left out: {l.name || l.type}: {l.reason}
            </p>
          ))}
          {found.notes.map((n) => (
            <p key={n} className="text-amber-300 break-words">
              {n}
            </p>
          ))}
          {found.scripts.length > 0 && (
            <div>
              Scripts it will carry:
              <ul className="font-mono text-xs break-all">
                {found.scripts.map((s) => (
                  <li key={s}>{s}</li>
                ))}
              </ul>
            </div>
          )}
        </>
      )}
      <label className="flex items-center gap-2">
        <input type="checkbox" checked={zones} onChange={(e) => setZones(e.target.checked)} />
        Include zones (sky, light, sound)
      </label>
      {error && (
        <p role="alert" className="text-red-300">
          {message(error)}
        </p>
      )}
      {save.data ? (
        <p className="text-emerald-300">
          Saved “{save.data.item.name}” with {save.data.item.object_count} objects.{" "}
          <Link to="/projects" className="underline">
            Projects
          </Link>
        </p>
      ) : (
        <form
          className="space-y-2"
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate();
          }}
        >
          <label className="block space-y-1">
            <span>Save as</span>
            <select className={input} value={target} onChange={(e) => setTarget(e.target.value)}>
              <option value="">New project</option>
              {existing.map((p) => (
                <option key={p.id} value={p.id}>
                  Replace “{p.name}”
                </option>
              ))}
            </select>
          </label>
          {!old && (
            <label className="block space-y-1">
              <span>Project name</span>
              <input
                className={input}
                required
                value={name}
                onChange={(e) => setName(e.target.value)}
              />
            </label>
          )}
          <button
            type="submit"
            className={btn}
            disabled={!count || !projects.data || save.isPending || look.isFetching}
          >
            {save.isPending ? "Saving…" : old ? "Replace project" : "Save project"}
          </button>
        </form>
      )}
      <button type="button" className={btn} onClick={onClose}>
        Close
      </button>
    </div>
  );
}

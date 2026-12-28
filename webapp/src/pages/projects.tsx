import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { FolderOpen } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { deleteItem, type ProjectsResponse, type SavedProject } from "../lib/library";
import { mapApi } from "../lib/map-api";

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));
const btn = "px-3 py-1.5 rounded-lg border border-white/10 font-bold hover:bg-white/5";
const metres = (n: number) => Number(n.toFixed(1));

function ProjectCard({ item }: { item: SavedProject }) {
  const [sure, setSure] = useState(false);
  const queryClient = useQueryClient();
  const remove = useMutation({
    mutationFn: () => deleteItem("projects", item.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["projects"] }),
  });
  const [edit, setEdit] = useState<{ name: string; description: string; notes: string } | null>(
    null,
  );
  const save = useMutation({
    mutationFn: () =>
      mapApi(
        `/api/overte/library/projects/${item.id}`,
        { ...edit, revision: item.revision },
        "PUT",
      ),
    onSuccess: () => {
      setEdit(null);
      return queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });
  const [w, h, d] = item.bounds;
  return (
    <div className="glass-panel space-y-2 text-sm text-slate-300" data-testid="project-card">
      <h3 className="font-bold text-base text-white">{item.name}</h3>
      <p>
        {item.object_count} {item.object_count === 1 ? "object" : "objects"}, {metres(w)} ×{" "}
        {metres(d)} m, {metres(h)} m high
      </p>
      {item.description && <p>{item.description}</p>}
      {item.notes && <p className="text-slate-400">{item.notes}</p>}
      {edit ? (
        <form
          className="space-y-2"
          onSubmit={(e) => {
            e.preventDefault();
            save.mutate();
          }}
        >
          {(["name", "description", "notes"] as const).map((k) => (
            <label key={k} className="block space-y-1">
              <span className="capitalize">{k}</span>
              <input
                className="w-full bg-black/30 border border-white/10 rounded-lg px-3 py-2 text-white"
                required={k === "name"}
                value={edit[k]}
                onChange={(e) => setEdit({ ...edit, [k]: e.target.value })}
              />
            </label>
          ))}
          {save.isError && (
            <p role="alert" className="text-red-300">
              {message(save.error)}
            </p>
          )}
          <button type="submit" className={`${btn} text-white`} disabled={save.isPending}>
            Save
          </button>{" "}
          <button type="button" className={`${btn} text-white`} onClick={() => setEdit(null)}>
            Cancel
          </button>
        </form>
      ) : (
        <button
          type="button"
          className={`${btn} text-white mr-2`}
          onClick={() => {
            save.reset();
            setEdit({
              name: item.name,
              description: item.description ?? "",
              notes: item.notes ?? "",
            });
          }}
        >
          Edit
        </button>
      )}
      {item.source === "user" && (
        <button
          type="button"
          className={`${btn} ${sure ? "text-red-300" : "text-white"}`}
          disabled={remove.isPending}
          onBlur={() => setSure(false)}
          onClick={() => (sure ? remove.mutate() : setSure(true))}
        >
          {sure ? "Really delete" : "Delete"}
        </button>
      )}
      {remove.isError && (
        <p role="alert" className="text-red-300">
          {message(remove.error)}
        </p>
      )}
    </div>
  );
}

export function ProjectsPage() {
  const { data, error, isLoading } = useQuery({
    queryKey: ["projects"],
    queryFn: () => mapApi<ProjectsResponse>("/api/overte/library/projects"),
  });
  return (
    <div className="space-y-6 animate-fade-in text-sm text-slate-300">
      <div className="flex items-center gap-4 border-b border-white/10 pb-4">
        <FolderOpen className="w-6 h-6 text-amber-500" />
        <div>
          <h2 className="text-xl font-bold tracking-tight text-white">Projects</h2>
          <p>Sets of objects saved from the world</p>
        </div>
      </div>
      <p>
        To save one, choose “Select area” on the{" "}
        <Link to="/map" className="text-sky-400 underline">
          World Map
        </Link>{" "}
        and drag a rectangle. Spawning a saved project is not built yet.
      </p>
      {isLoading && <p>Loading…</p>}
      {error && (
        <p role="alert" className="text-red-300">
          {message(error)}
        </p>
      )}
      {data?.errors.map((e) => (
        <p key={e.file} className="text-amber-300">
          <code>{e.file}</code> cannot be read: {e.error}
        </p>
      ))}
      {data && data.items.length === 0 && <p>No projects saved yet.</p>}
      <div className="grid lg:grid-cols-2 gap-4">
        {data?.items.map((i) => (
          <ProjectCard key={i.id} item={i} />
        ))}
      </div>
      {data && (
        <p className="text-xs text-slate-500">
          Files are in <code>{data.folder}</code>
        </p>
      )}
    </div>
  );
}

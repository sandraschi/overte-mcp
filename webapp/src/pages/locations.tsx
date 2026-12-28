import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { MapPin } from "lucide-react";
import { type FormEvent, useState } from "react";
import {
  deleteItem,
  type LocationFields,
  type LocationsResponse,
  type Place,
  type PlacesResponse,
  type SavedLocation,
  saveLocation,
  uniqueId,
} from "../lib/library";
import { mapApi } from "../lib/map-api";

const CALENDAR = "https://overte-website-sphinx.readthedocs.io/en/latest/calendar.html";
const btn =
  "px-3 py-1.5 rounded-lg border border-white/10 text-sm font-bold text-white hover:bg-white/5 disabled:opacity-40";
const field = "w-full bg-black/30 border border-white/10 rounded-lg px-3 py-2 text-sm text-white";
const ERR = "text-sm text-red-300";

const message = (e: unknown) => (e instanceof Error ? e.message : String(e));

function CopyButton({ text }: { text: string }) {
  const [state, setState] = useState("Copy address");
  return (
    <button
      type="button"
      className={btn}
      onClick={async () => {
        try {
          await navigator.clipboard.writeText(text);
          setState("Copied");
        } catch {
          setState("Copy failed");
        }
        setTimeout(() => setState("Copy address"), 2000);
      }}
    >
      {state}
    </button>
  );
}

/** The operating system passes a hifi:// link to the Overte client. */
function HopIn({ address }: { address: string }) {
  return (
    <a href={address} className={`${btn} text-amber-300!`}>
      Hop in
    </a>
  );
}

function LocationForm({
  start,
  ids,
  onDone,
}: {
  start: SavedLocation | null;
  ids: string[];
  onDone: () => void;
}) {
  const [v, setV] = useState({
    name: start?.name ?? "",
    address: start?.address ?? "hifi://",
    platform: start?.platform ?? "overte",
    description: start?.description ?? "",
    notes: start?.notes ?? "",
    tags: (start?.tags ?? []).join(", "),
  });
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: () => {
      const fields: LocationFields = {
        name: v.name.trim(),
        address: v.address.trim(),
        platform: v.platform as LocationFields["platform"],
        description: v.description.trim() || null,
        notes: v.notes.trim() || null,
        tags: v.tags
          .split(",")
          .map((t) => t.trim())
          .filter(Boolean),
      };
      return saveLocation(start?.id ?? uniqueId(v.name, ids), fields, start?.revision ?? null);
    },
    onSuccess: () => {
      queryClient.invalidateQueries({ queryKey: ["locations"] });
      onDone();
    },
  });
  const submit = (e: FormEvent) => {
    e.preventDefault();
    save.mutate();
  };
  const text = (key: "name" | "address" | "description" | "notes" | "tags", label: string) => (
    <label className="block text-sm text-slate-300 space-y-1">
      <span>{label}</span>
      <input
        className={field}
        value={v[key]}
        required={key === "name" || key === "address"}
        onChange={(e) => setV({ ...v, [key]: e.target.value })}
      />
    </label>
  );
  return (
    <form onSubmit={submit} className="glass-panel space-y-3" data-testid="location-form">
      <h3 className="text-sm font-bold text-white">
        {start ? `Edit ${start.name}` : "Add location"}
      </h3>
      <div className="grid md:grid-cols-2 gap-3">
        {text("name", "Name")}
        <label className="block text-sm text-slate-300 space-y-1">
          <span>Platform</span>
          <select
            className={field}
            value={v.platform}
            onChange={(e) => setV({ ...v, platform: e.target.value as typeof v.platform })}
          >
            <option value="overte">Overte</option>
            <option value="resonite">Resonite</option>
          </select>
        </label>
        {text("address", v.platform === "overte" ? "Address (hifi://…)" : "Address (resrec://…)")}
        {text("tags", "Tags, separated by commas")}
        {text("description", "Description")}
        {text("notes", "Your notes")}
      </div>
      {start?.source === "bundled" && (
        <p className="text-sm text-slate-400">
          This one ships with overte-mcp. Saving puts your own version in your library folder.
        </p>
      )}
      {save.isError && (
        <p role="alert" className={ERR}>
          {message(save.error)}
        </p>
      )}
      <div className="flex gap-2">
        <button type="submit" className={btn} disabled={save.isPending}>
          Save
        </button>
        <button type="button" className={btn} onClick={onDone}>
          Cancel
        </button>
      </div>
    </form>
  );
}

function LocationCard({ item, onEdit }: { item: SavedLocation; onEdit: () => void }) {
  const [sure, setSure] = useState(false);
  const queryClient = useQueryClient();
  const remove = useMutation({
    mutationFn: () => deleteItem("locations", item.id),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["locations"] }),
  });
  return (
    <div className="glass-panel space-y-2" data-testid="location-card">
      <div className="flex flex-wrap items-baseline gap-2">
        <h3 className="font-bold text-white">{item.name}</h3>
        {item.platform === "resonite" && <span className="text-xs text-sky-300">Resonite</span>}
        {item.source === "bundled" && <span className="text-xs text-slate-400">built in</span>}
        {item.tags?.map((t) => (
          <span key={t} className="text-xs px-2 rounded bg-white/5 text-slate-300">
            {t}
          </span>
        ))}
      </div>
      <code className="block text-sm text-slate-400 break-all">{item.address}</code>
      {item.description && <p className="text-sm text-slate-300">{item.description}</p>}
      {item.notes && <p className="text-sm text-slate-400 italic">{item.notes}</p>}
      <div className="flex flex-wrap gap-2">
        {item.platform === "overte" && <HopIn address={item.address} />}
        <CopyButton text={item.address} />
        <button type="button" className={btn} onClick={onEdit}>
          Edit
        </button>
        {item.source === "user" && (
          <button
            type="button"
            className={`${btn} ${sure ? "text-red-300!" : ""}`}
            disabled={remove.isPending}
            onBlur={() => setSure(false)}
            onClick={() => (sure ? remove.mutate() : setSure(true))}
          >
            {sure ? "Really delete" : "Delete"}
          </button>
        )}
      </div>
      {remove.isError && (
        <p role="alert" className={ERR}>
          {message(remove.error)}
        </p>
      )}
    </div>
  );
}

function PlaceCard({ place, ids }: { place: Place; ids: string[] }) {
  const queryClient = useQueryClient();
  const save = useMutation({
    mutationFn: (address: string) =>
      saveLocation(
        uniqueId(place.name, ids),
        {
          name: place.name,
          address,
          platform: "overte",
          description: place.description || null,
          tags: ["directory"],
        },
        null,
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["locations"] }),
  });
  const { address } = place;
  return (
    <div className="glass-panel space-y-2" data-testid="place-card">
      <div className="flex flex-wrap items-baseline gap-2">
        <h3 className="font-bold text-white">{place.name}</h3>
        <span className={`text-xs ${place.people ? "text-emerald-300" : "text-slate-400"}`}>
          {place.people} {place.people === 1 ? "person" : "people"}
          {place.capacity ? ` of ${place.capacity}` : ""}
        </span>
        <span className="text-xs px-2 rounded bg-white/5 text-slate-300">{place.rating}</span>
      </div>
      {place.description && <p className="text-sm text-slate-300">{place.description}</p>}
      {!place.common_protocol && (
        <p className="text-sm text-amber-300">
          Runs {place.version || "another version"}, unlike most places: your client may not be able
          to join.
        </p>
      )}
      {address ? (
        <div className="flex flex-wrap gap-2">
          <HopIn address={address} />
          <CopyButton text={address} />
          <button
            type="button"
            className={btn}
            disabled={save.isPending || save.isSuccess}
            onClick={() => save.mutate(address)}
          >
            {save.isSuccess ? "Saved" : "Save"}
          </button>
        </div>
      ) : (
        <p className="text-sm text-slate-400">The directory gives no usable address.</p>
      )}
      {save.isError && (
        <p role="alert" className={ERR}>
          {message(save.error)}
        </p>
      )}
    </div>
  );
}

function Discover({ ids }: { ids: string[] }) {
  const [rating, setRating] = useState("everyone");
  const { data, error, isFetching, refetch } = useQuery({
    queryKey: ["places", rating],
    queryFn: () => mapApi<PlacesResponse>(`/api/overte/places?rating=${rating}`),
    staleTime: 60_000,
    retry: false,
  });
  return (
    <div className="space-y-4">
      <div className="flex flex-wrap items-center gap-3 text-sm text-slate-300">
        <label className="flex items-center gap-2">
          <span>Rating</span>
          <select
            className="bg-black/30 border border-white/10 rounded-lg px-2 py-1 text-white"
            value={rating}
            onChange={(e) => setRating(e.target.value)}
          >
            <option value="everyone">Everyone</option>
            <option value="teen">Up to teen</option>
            <option value="all">All, also mature and unrated</option>
          </select>
        </label>
        <button type="button" className={btn} disabled={isFetching} onClick={() => refetch()}>
          Refresh
        </button>
        {data && (
          <>
            <span>{data.people_online} people online in all listed places</span>
            {data.hidden_by_rating > 0 && <span>{data.hidden_by_rating} hidden by rating</span>}
          </>
        )}
      </div>
      <p className="text-sm text-slate-400">
        Public places from Overte's own directory, busiest first. Most are empty most of the time;
        people meet at{" "}
        <a className="text-sky-400 underline" href={CALENDAR} target="_blank" rel="noreferrer">
          events in the Overte calendar
        </a>
        . Names and descriptions are written by the hosts.
      </p>
      {error && (
        <p role="alert" className={ERR}>
          {message(error)}
        </p>
      )}
      {isFetching && !data && <p className="text-sm text-slate-400">Asking the directory…</p>}
      <div className="grid lg:grid-cols-2 gap-4">
        {data?.places.map((p) => (
          <PlaceCard key={`${p.name} ${p.address}`} place={p} ids={ids} />
        ))}
      </div>
    </div>
  );
}

export function LocationsPage() {
  const [tab, setTab] = useState<"saved" | "discover">("saved");
  const [search, setSearch] = useState("");
  const [editing, setEditing] = useState<SavedLocation | "new" | null>(null);
  const { data, error, isLoading } = useQuery({
    queryKey: ["locations"],
    queryFn: () => mapApi<LocationsResponse>("/api/overte/library/locations"),
  });
  const items = data?.items ?? [];
  // Unreadable files count as taken too, so a new item never lands on one.
  const ids = [
    ...items.map((i) => i.id),
    ...(data?.errors ?? []).map((e) => e.file.replace(/\.json$/, "")),
  ];
  const needle = search.trim().toLowerCase();
  const shown = items.filter((i) =>
    [i.name, i.address, i.description, i.notes, ...(i.tags ?? [])].some((t) =>
      t?.toLowerCase().includes(needle),
    ),
  );

  return (
    <div className="space-y-6 animate-fade-in">
      <div className="flex items-center gap-4 border-b border-white/10 pb-4">
        <MapPin className="w-6 h-6 text-amber-500" />
        <div>
          <h2 className="text-xl font-bold tracking-tight text-white">Locations</h2>
          <p className="text-sm text-slate-300">Places to hop into, saved and live</p>
        </div>
      </div>
      <div className="flex gap-2">
        {(["saved", "discover"] as const).map((t) => (
          <button
            key={t}
            type="button"
            aria-pressed={tab === t}
            className={`${btn} ${tab === t ? "bg-white/10 text-amber-300!" : ""}`}
            onClick={() => setTab(t)}
          >
            {t === "saved" ? "Saved" : "Discover"}
          </button>
        ))}
      </div>
      <p className="text-sm text-slate-400">
        Hop in opens the Overte desktop client. If your bridge runs in that client, it moves with
        you: anything you spawn afterwards lands in the place you visit, not at home.
      </p>
      {tab === "discover" ? (
        <Discover ids={ids} />
      ) : (
        <>
          <div className="flex flex-wrap gap-2">
            <input
              aria-label="Search saved locations"
              placeholder="Search"
              className={`${field} max-w-xs`}
              value={search}
              onChange={(e) => setSearch(e.target.value)}
            />
            <button
              type="button"
              className={btn}
              disabled={!data}
              onClick={() => setEditing("new")}
            >
              Add location
            </button>
          </div>
          {editing && (
            <LocationForm
              key={editing === "new" ? "new" : editing.id}
              start={editing === "new" ? null : editing}
              ids={ids}
              onDone={() => setEditing(null)}
            />
          )}
          {isLoading && <p className="text-sm text-slate-400">Loading…</p>}
          {error && (
            <p role="alert" className={ERR}>
              {message(error)}
            </p>
          )}
          {data?.errors.map((e) => (
            <p key={e.file} className="text-sm text-amber-300">
              <code>{e.file}</code> cannot be read: {e.error}
            </p>
          ))}
          <div className="grid lg:grid-cols-2 gap-4">
            {shown.map((i) => (
              <LocationCard key={i.id} item={i} onEdit={() => setEditing(i)} />
            ))}
          </div>
          {data && (
            <p className="text-xs text-slate-500">
              Files are in <code>{data.folder}</code>
            </p>
          )}
        </>
      )}
    </div>
  );
}

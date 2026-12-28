import { mapApi } from "./map-api";

export interface SavedLocation {
  id: string;
  name: string;
  address: string;
  platform: "overte" | "resonite";
  revision: number;
  source: "user" | "bundled";
  description?: string;
  notes?: string;
  tags?: string[];
}

export interface LocationsResponse {
  items: SavedLocation[];
  errors: { file: string; code: string; error: string }[];
  folder: string;
}

export interface SavedProject {
  id: string;
  name: string;
  revision: number;
  source: "user" | "bundled";
  object_count: number;
  bounds: [number, number, number];
  description?: string;
  notes?: string;
}

export interface ProjectsResponse {
  items: SavedProject[];
  errors: { file: string; code: string; error: string }[];
  folder: string;
}

export interface Place {
  name: string;
  description: string;
  rating: string;
  people: number;
  capacity: number | null;
  address: string | null;
  version: string;
  common_protocol: boolean;
}

export interface PlacesResponse {
  places: Place[];
  hidden_by_rating: number;
  people_online: number;
  directory: string;
}

export interface LocationFields {
  name: string;
  address: string;
  platform: "overte" | "resonite";
  /** null removes the field from the file. */
  description?: string | null;
  notes?: string | null;
  tags?: string[];
}

const WINDOWS_DEVICE = /^(con|prn|aux|nul|com\d|lpt\d)$/;

/** File id for a new item: from the name, made free by adding a number. */
export function uniqueId(name: string, taken: string[]): string {
  let base =
    name
      .normalize("NFKD")
      .replace(/[\u0300-\u036f]/g, "")
      .toLowerCase()
      .replace(/[^a-z0-9]+/g, "-")
      .slice(0, 60)
      .replace(/^-+|-+$/g, "") || "place";
  if (WINDOWS_DEVICE.test(base)) base = `place-${base}`;
  let id = base;
  for (let n = 2; taken.includes(id); n++) id = `${base}-${n}`;
  return id;
}

export const saveLocation = (id: string, fields: LocationFields, revision: number | null) =>
  mapApi<{ item: SavedLocation }>(
    `/api/overte/library/locations/${id}`,
    { fields, revision },
    "PUT",
  );

export const deleteItem = (section: "locations" | "projects", id: string) =>
  mapApi<{ message: string }>(
    `/api/overte/library/${section}/${id}?confirm=true`,
    undefined,
    "DELETE",
  );

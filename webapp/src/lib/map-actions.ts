/** Pure helpers behind the World Map page's inputs and Duplicate action. */

/**
 * What a committed number field should do. `commit` is the value to apply, or null when
 * nothing changes (unparsable text, or the (clamped) value equals the current one);
 * `text` is what the field should show afterwards. Focusing and blurring a field without
 * editing it therefore never re-applies its value.
 */
export function resolveCommit(
  raw: string,
  current: number,
  clamp: (n: number) => number = (n) => n,
): { commit: number | null; text: string } {
  const n = Number(raw);
  if (raw.trim() === "" || !Number.isFinite(n)) return { commit: null, text: String(current) };
  const v = clamp(n);
  return { commit: v === current ? null : v, text: String(v) };
}

// Read-only, instance-specific or certificate properties that must not be copied onto a
// duplicate. name/type/dimensions/color/modelURL are sent as dedicated spawn fields instead.
// Every key starting with "local" is skipped too (parent-relative transforms, localEntity).
const DUPLICATE_SKIP = new Set([
  "id",
  "position",
  "parentID",
  "parentJointIndex",
  "lifetime",
  "created",
  "lastEdited",
  "lastEditedBy",
  "owningAvatarID",
  "age",
  "ageAsText",
  "clientOnly",
  "avatarEntity",
  "entityHostType",
  "queryAACube",
  "boundingBox",
  "naturalDimensions",
  "naturalPosition",
  "renderInfo",
  "cloneOriginID",
  "certificateID",
  "certificateType",
  "staticCertificateVersion",
  "itemName",
  "itemDescription",
  "itemCategories",
  "itemArtist",
  "itemLicense",
  "limitedRun",
  "editionNumber",
  "entityInstanceNumber",
  "marketplaceID",
  "actionData",
  "scriptTimestamp",
  "userDataChanged",
  "name",
  "type",
  "dimensions",
  "color",
  "modelURL",
]);

/** The properties of `props` that a duplicate may copy as extra_properties. */
export function duplicateExtra(props: Record<string, unknown>): Record<string, unknown> {
  const extra: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(props)) {
    if (!DUPLICATE_SKIP.has(k) && !k.startsWith("local")) extra[k] = v;
  }
  return extra;
}

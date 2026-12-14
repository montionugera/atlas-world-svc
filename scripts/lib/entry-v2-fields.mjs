// F-415: additive manifest v2 entry fields. Every field is optional; a legacy entry with none
// of them is valid, and a missing `visibility` means "public".
// Shared by the drift gate (scripts/check_asset_manifest.mjs) and intake (atelier/asset-forge/intake.mjs).

export const VISIBILITY = ["public", "internal_rig", "deprecated"];
export const V2_FIELDS = ["sourceCommit", "visibility", "race", "sockets", "customization", "weaponClass", "grip"];

const isText = (v) => typeof v === "string" && v.trim() !== "";
const isPlainObject = (v) => v !== null && typeof v === "object" && !Array.isArray(v);

/**
 * Problems with the v2 fields present on `entry` ([] = ok).
 * @param {object} entry
 * @returns {string[]}
 */
export function checkEntryV2Fields(entry) {
  const failures = [];
  const has = (f) => entry[f] !== undefined;
  if (has("visibility") && !VISIBILITY.includes(entry.visibility)) {
    failures.push(`'visibility' must be one of ${VISIBILITY.join(", ")} (got ${JSON.stringify(entry.visibility)})`);
  }
  for (const f of ["sourceCommit", "race", "weaponClass"]) {
    if (has(f) && !isText(entry[f])) failures.push(`'${f}' must be a non-empty string`);
  }
  if (has("sockets") && !(Array.isArray(entry.sockets) && entry.sockets.every(isText))) {
    failures.push("'sockets' must be an array of non-empty strings");
  }
  if (has("customization") &&
      !(isPlainObject(entry.customization) && Object.values(entry.customization).every((v) => typeof v === "boolean"))) {
    failures.push("'customization' must be an object of boolean flags");
  }
  if (has("grip") && !(isText(entry.grip) || isPlainObject(entry.grip))) {
    failures.push("'grip' must be a non-empty string or an object");
  }
  return failures;
}

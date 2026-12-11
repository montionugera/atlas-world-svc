import { readFileSync } from "node:fs";

// Returns a CONTRACT_LOCK_MISMATCH message, or null when the declared SHA matches the bundle.
export function contractLockError(declared, bundlePath) {
  let expected;
  try {
    expected = JSON.parse(readFileSync(bundlePath, "utf8"))?.bundleSha256;
  } catch (e) {
    return `CONTRACT_LOCK_MISMATCH: cannot read contracts bundle ${bundlePath} — ${e.message}`;
  }
  if (typeof expected === "string" && declared === expected) return null;
  return `CONTRACT_LOCK_MISMATCH: contractsBundleSha256 ${JSON.stringify(declared)} != bundleSha256 ${JSON.stringify(expected)} in ${bundlePath}`;
}

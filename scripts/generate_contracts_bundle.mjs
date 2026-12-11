#!/usr/bin/env node
// contracts/v1.0.0 bundle manifest: --write regenerates it, --check fails on any drift.
import { createHash } from "node:crypto";
import { readFileSync, writeFileSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "..");
const OUT = "contracts/bundle-sha256.json";
// manifest.json is left out on purpose: it is mutable and may declare bundleSha256, a hash cycle.
const FILES = [
  "content/generated/asset-keys.json",
  "content/mapkit/socket-types.json",
  "content/mapkit/walkable-contract.json",
  "content/schemas/mapkit-baked-map.schema.json",
  "content/schemas/mapkit-boundary-sockets.schema.json",
  "content/schemas/mapkit-module.schema.json",
  "content/schemas/mapkit-plan.schema.json",
  "content/schemas/mapkit-socket-types.schema.json",
  "content/schemas/mapkit-walkable-contract.schema.json",
  "content/studio/world_history_and_concept.json",
  "game-client/assets/render-spec.json",
  "scripts/lib/scale_anchor.py",
];

const sha256 = (data) => createHash("sha256").update(data).digest("hex");

// CRLF checkouts (core.autocrlf) must hash the same as LF ones.
const readLf = (path) =>
  readFileSync(join(ROOT, path), "utf8").replaceAll("\r\n", "\n");

function build() {
  const files = Object.fromEntries(
    [...FILES].sort().map((path) => [path, sha256(readLf(path))]),
  );
  const lines = Object.entries(files).map(
    ([path, hash]) => `${path}:${hash}\n`,
  );
  return { version: "1.0.0", files, bundleSha256: sha256(lines.join("")) };
}

const mode = process.argv[2];
if (mode !== "--write" && mode !== "--check") {
  console.error("usage: generate_contracts_bundle.mjs --write | --check");
  process.exit(2);
}
const expected = `${JSON.stringify(build(), null, 2)}\n`;
if (mode === "--write") {
  writeFileSync(join(ROOT, OUT), expected);
} else {
  const actual = readFileSync(join(ROOT, OUT), "utf8");
  if (actual !== expected) {
    const was = JSON.parse(actual);
    const now = JSON.parse(expected);
    for (const path of new Set([
      ...Object.keys(was.files ?? {}),
      ...Object.keys(now.files),
    ])) {
      if (was.files?.[path] !== now.files[path])
        console.error(
          `drift ${path}: ${was.files?.[path]} -> ${now.files[path]}`,
        );
    }
    console.error(
      `${OUT} is stale (bundleSha256 ${was.bundleSha256} != ${now.bundleSha256}); run --write`,
    );
    process.exit(1);
  }
}
console.log(`bundleSha256 ${JSON.parse(expected).bundleSha256}`);

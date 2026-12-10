// Ajv smoke for the 6 mapkit schemas (checkMapkit is wired in Phase 1B).
// valid-micro.json is an object keyed by schema short name ("module" holds an array of instances);
// every invalid/<rule>.json is { schema: <short name>, instance }. Run from repo root.
import { readFileSync, readdirSync } from "node:fs";
import { createRequire } from "node:module";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = join(here, "../../..");
const Ajv = createRequire(join(root, "scripts/x.js"))("ajv");
const ajv = new (Ajv.default ?? Ajv)({ allErrors: true });
const read = (p) => JSON.parse(readFileSync(p, "utf8"));
const names = [
  "walkable-contract",
  "socket-types",
  "boundary-sockets",
  "module",
  "plan",
  "baked-map",
];
const validators = Object.fromEntries(
  names.map((n) => [
    n,
    ajv.compile(read(join(root, `content/schemas/mapkit-${n}.schema.json`))),
  ]),
);

let bad = 0,
  passed = 0,
  rejected = 0;
const check = (cond, msg) => {
  if (!cond) {
    bad++;
    console.error("FAIL", msg);
  }
};
const valid = read(join(here, "valid-micro.json"));
for (const n of names) {
  for (const [i, inst] of []
    .concat(n === "module" ? valid[n] : [valid[n]])
    .entries()) {
    const ok = validators[n](inst);
    check(
      ok,
      `valid ${n}[${i}] ${ok ? "" : JSON.stringify(validators[n].errors)}`,
    );
    if (ok) passed++;
  }
}
const invalidFiles = readdirSync(join(here, "invalid"))
  .filter((x) => x.endsWith(".json"))
  .sort();
check(invalidFiles.length > 0, "invalid/ has 0 fixtures");
for (const f of invalidFiles) {
  const { schema, instance, expect } = read(join(here, "invalid", f));
  check(validators[schema], `invalid/${f}: unknown schema ${schema}`);
  check(expect, `invalid/${f}: missing expect`);
  const ok = validators[schema]?.(instance);
  check(ok === false, `invalid/${f} unexpectedly passed`);
  if (ok !== false) continue;
  rejected++;
  const hit = validators[schema].errors.some((e) =>
    `${e.instancePath} ${e.keyword} ${JSON.stringify(e.params)}`.includes(
      expect,
    ),
  );
  check(
    hit,
    `invalid/${f}: no error matches "${expect}": ${JSON.stringify(validators[schema].errors.map((e) => `${e.instancePath} ${e.keyword}`))}`,
  );
}
check(
  rejected === invalidFiles.length,
  `rejected ${rejected} !== ${invalidFiles.length} invalid files`,
);
const micro = validators["baked-map"](
  read(join(root, "server-rs/tests/fixtures/walkable_v1_micro.json")),
);
check(
  micro,
  `walkable_v1_micro.json ${micro ? "" : JSON.stringify(validators["baked-map"].errors)}`,
);
if (micro) passed++;
const legacyFiles = readdirSync(join(root, "content/maps")).filter(
  (x) => x.endsWith(".json") && !x.startsWith("_"),
);
for (const f of legacyFiles) {
  const ok = validators["baked-map"](read(join(root, "content/maps", f)));
  check(
    ok,
    `content/maps/${f} ${ok ? "" : JSON.stringify(validators["baked-map"].errors)}`,
  );
  if (ok) passed++;
}
// committed data files must satisfy their schemas
for (const [n, p] of [
  ["walkable-contract", "walkable-contract.json"],
  ["socket-types", "socket-types.json"],
]) {
  const ok = validators[n](read(join(root, "content/mapkit", p)));
  check(ok, `content/mapkit/${p}`);
  if (ok) passed++;
}
console.log(
  `mapkit ajv smoke: ${names.length} schemas, ${passed} valid passed, ${rejected} invalid rejected, ${legacyFiles.length} legacy maps, ${bad} failures`,
);
process.exit(bad ? 1 : 0);

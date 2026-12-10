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
for (const f of readdirSync(join(here, "invalid"))
  .filter((x) => x.endsWith(".json"))
  .sort()) {
  const { schema, instance } = read(join(here, "invalid", f));
  check(validators[schema], `invalid/${f}: unknown schema ${schema}`);
  const ok = validators[schema]?.(instance);
  check(ok === false, `invalid/${f} unexpectedly passed`);
  if (ok === false) rejected++;
}
const micro = validators["baked-map"](
  read(join(root, "server-rs/tests/fixtures/walkable_v1_micro.json")),
);
check(
  micro,
  `walkable_v1_micro.json ${micro ? "" : JSON.stringify(validators["baked-map"].errors)}`,
);
if (micro) passed++;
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
  `mapkit ajv smoke: ${names.length} schemas, ${passed} valid passed, ${rejected} invalid rejected, ${bad} failures`,
);
process.exit(bad ? 1 : 0);

// server-rs embeds repo files with include_str!, so each one must reach the
// image build through BOTH the .dockerignore whitelist and a Dockerfile COPY.
// cargo test runs outside Docker and cannot see a gap here: content/dungeons was
// missing from both for a day, and only the local image build failed.
import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync, readdirSync } from "node:fs";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const SRC = join(ROOT, "server-rs/src");

function embeddedDirs() {
  const dirs = new Set();
  for (const entry of readdirSync(SRC, { recursive: true })) {
    if (!String(entry).endsWith(".rs")) continue;
    // Test modules sit at the end of a file and do not compile in the image.
    const production = readFileSync(join(SRC, entry), "utf8").split(
      "#[cfg(test)]",
    )[0];
    for (const [, path] of production.matchAll(
      /include_(?:str|bytes)!\(\s*"((?:\.\.\/)+[^"]+)"/g,
    )) {
      const clean = path.replace(/^(\.\.\/)+/, "").split("/");
      dirs.add(clean.slice(0, 2).join("/"));
    }
  }
  return [...dirs].sort();
}

test("finds the embedded content directories", () => {
  assert.ok(embeddedDirs().includes("content/dungeons"));
  assert.ok(!embeddedDirs().some((d) => d.startsWith("client/")));
});

test("every embedded directory is in the server-rs image build context", () => {
  const ignore = readFileSync(join(ROOT, ".dockerignore"), "utf8");
  const docker = readFileSync(join(ROOT, "server-rs/Dockerfile"), "utf8");
  for (const dir of embeddedDirs()) {
    const allowed = [dir, dir.split("/")[0]].some((d) =>
      ignore.includes(`!${d}/**`),
    );
    assert.ok(allowed, `.dockerignore lacks !${dir}/**`);
    assert.ok(
      docker.includes(`COPY ${dir} /usr/src/${dir}`),
      `Dockerfile lacks COPY ${dir}`,
    );
  }
});

// The dependency-cache layer builds against stub sources. cargo refuses a
// manifest whose explicit [[bench]]/[[bin]]/[[example]] file is missing, and
// a `|| true` there once hid that, so the layer never cached (F-321).
const DEFAULT_DIR = { bench: "benches", bin: "src/bin", example: "examples" };

function explicitTargets(toml) {
  const targets = [];
  for (const [, kind, body] of toml.matchAll(
    /^\s*\[\[\s*(bench|bin|example)\s*\]\][^\n]*$([\s\S]*?)(?=^\s*\[|(?![\s\S]))/gm,
  )) {
    const name = body.match(/^\s*name\s*=\s*["']([^"']+)["']/m)?.[1];
    const path = body.match(/^\s*path\s*=\s*["']([^"']+)["']/m)?.[1];
    assert.ok(name || path, `[[${kind}]] without name or path`);
    targets.push({
      kind,
      name,
      path: path ?? `${DEFAULT_DIR[kind]}/${name}.rs`,
    });
  }
  const headers = toml.match(/^\s*\[\[\s*(bench|bin|example)\s*\]\]/gm) ?? [];
  assert.equal(
    targets.length,
    headers.length,
    "a target header was not parsed",
  );
  return targets;
}

function dependencyCacheRun(dockerfile) {
  const beforeSources = dockerfile.split(/^COPY server-rs\/src\b/m)[0];
  const runs = beforeSources
    .replace(/\\\n/g, " ")
    .split("\n")
    .filter((line) => /^RUN\b/.test(line) && /cargo build/.test(line));
  assert.equal(
    runs.length,
    1,
    "expected one dummy cargo build RUN before COPY server-rs/src",
  );
  return runs[0];
}

test("explicitTargets reads default and explicit paths", () => {
  const toml = `[package]\nname = "x"\n\n[[bench]]\nname = "a"\nharness = false\n\n[[ bin ]] # tool\nname = "b"\npath = 'tools/b.rs'\n[[example]]\nname = "c"\n`;
  assert.deepEqual(explicitTargets(toml), [
    { kind: "bench", name: "a", path: "benches/a.rs" },
    { kind: "bin", name: "b", path: "tools/b.rs" },
    { kind: "example", name: "c", path: "examples/c.rs" },
  ]);
});

const CARGO = readFileSync(join(ROOT, "server-rs/Cargo.toml"), "utf8");
const DOCKERFILE = readFileSync(join(ROOT, "server-rs/Dockerfile"), "utf8");

test("the dummy build stubs every explicit Cargo target", () => {
  const targets = explicitTargets(CARGO);
  assert.ok(
    targets.some((t) => t.path === "benches/sim_scale.rs"),
    "Cargo.toml [[bench]] sim_scale not found; parser out of step",
  );
  const run = dependencyCacheRun(DOCKERFILE);
  for (const { kind, path } of targets) {
    assert.ok(
      run.includes(`> ${path}`),
      `dummy RUN lacks a stub for [[${kind}]] ${path}`,
    );
    const dir = dirname(path);
    assert.ok(
      new RegExp(`mkdir -p [^&]*\\b${dir.replace(/[/.]/g, "\\$&")}\\b`).test(
        run,
      ),
      `dummy RUN does not mkdir ${dir}`,
    );
  }
});

test("the dummy build fails loudly", () => {
  const run = dependencyCacheRun(DOCKERFILE);
  assert.ok(
    !/\|\|/.test(run),
    "dummy cargo build must not swallow failure with || (e.g. || true)",
  );
  assert.ok(
    !/cargo build[^&]*;/.test(run),
    "dummy cargo build must chain with &&, not ;",
  );
});

test("the dummy build removes its stubs before the real COPY", () => {
  const run = dependencyCacheRun(DOCKERFILE);
  const built = run.lastIndexOf("cargo build");
  const removed = [...run.matchAll(/rm -rf ([^&;]+)/g)]
    .filter((m) => m.index > built)
    .flatMap((m) => m[1].trim().split(/\s+/));
  const stubDirs = explicitTargets(CARGO).map((t) => t.path.split("/")[0]);
  for (const dir of new Set(["src", "benches", ...stubDirs])) {
    assert.ok(
      removed.includes(dir),
      `dummy RUN must rm -rf ${dir} after cargo build`,
    );
  }
});

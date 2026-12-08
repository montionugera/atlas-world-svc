---
title: "server-rs Dockerfile: stub benches so the dependency cache layer builds without || true"
id: F-321
status: refined
from_idea: I-407
---

# server-rs Dockerfile: stub benches so the dependency cache layer builds without || true

## Problem

`server-rs/Dockerfile` builds dependencies in a dummy layer (`src/main.rs` + `src/lib.rs` stubs) and ends it with `cargo build --release --locked || true`. `server-rs/Cargo.toml` declares `[[bench]] name = "sim_scale"`, so cargo refuses to load the manifest when `benches/sim_scale.rs` is missing. The dummy build fails before compiling any crate, `|| true` swallows the error, and every image build recompiles all dependencies in the final layer.

## Why now

TASK-GAME-IMP-W49-04-RUST-DOCKER-CACHE (team_tasks #89): image rebuilds after a source-only change should reuse the cached dependency layer.

## Sketch

Stub `benches/sim_scale.rs` next to the src stubs, drop `|| true`, remove `src` and `benches` before the real COPY steps. Wave 2 (tooling-tests lane) adds a regression test.

## Acceptance criteria

- [ ] `server-rs/Dockerfile` dummy layer stubs every explicit Cargo target (`src/main.rs`, `src/lib.rs`, `benches/sim_scale.rs`) and has no `|| true`.
- [ ] The dummy layer removes both `src` and `benches` before the real `COPY` steps.
- [ ] `docker build -f server-rs/Dockerfile .` completes, and the dummy dependency layer compiles the dependency crates.
- [ ] A second build after a source-only change reports the dummy dependency layer as `CACHED`.
- [ ] `node --test scripts/tests/server-rs-docker-context.test.mjs` passes.

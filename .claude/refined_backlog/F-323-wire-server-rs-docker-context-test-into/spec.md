---
title: "Wire server-rs docker-context test into the Rust gate"
id: F-323
status: refined
from_idea: I-409
---

# Wire server-rs docker-context test into the Rust gate

## Problem

scripts/tests/server-rs-docker-context.test.mjs (F-321 follow-up, team_tasks #98) is not run by Gate 1, and editing it alone skips the Rust gate.

## Why now

A missing Docker build-context entry only shows up in the local image build.

## Sketch

Run the test inside rust_gates() after cargo test; mark the test file Rust-relevant in rust_paths_relevant(). Lane tooling-tests: scripts/precheck.sh and scripts/tests/precheck-rust-selector.test.mjs only.

## Acceptance criteria

- [ ] --print-rust-selector prints RUN for scripts/tests/server-rs-docker-context.test.mjs
- [ ] rust_gates() runs the docker-context test after cargo test and fails when it fails
- [ ] existing selector cases stay green (server-rs/Dockerfile RUN, unrelated docs/client SKIP)

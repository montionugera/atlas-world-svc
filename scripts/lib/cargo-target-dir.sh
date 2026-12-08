#!/usr/bin/env bash
# One cargo target for the primary checkout and every worktree, so worktrees
# never grow their own multi-GB server-rs/target. Source it for the functions,
# or run it to print the resolved directory for a checkout.

atlas_cargo_target_dir() {
  local root="${1:-$PWD}" main
  if [ -n "${CARGO_TARGET_DIR:-}" ]; then echo "$CARGO_TARGET_DIR"; return; fi
  if [ -n "${ATLAS_CARGO_TARGET_DIR:-}" ]; then echo "$ATLAS_CARGO_TARGET_DIR"; return; fi
  main="$(git -C "$root" worktree list --porcelain 2>/dev/null | awk 'NR==1{sub(/^worktree /,""); print}')"
  [ -n "$main" ] || echo "⚠️  git worktree list failed in $root — using a per-checkout cargo target" >&2
  echo "${main:-$root}/server-rs/target-agy"
}

# Holds an exclusive flock on <target>.lock for the rest of the calling
# (sub)shell: python locks fd 9, and the lock lives while the shell keeps fd 9
# open. The file sits beside the target so `cargo clean` cannot swap its inode.
# Children inherit fd 9; a leaked one could hold it forever, hence the timeout.
atlas_cargo_lock() {
  mkdir -p "$(dirname "$1")"
  exec 9>"$1.lock"
  python3 - "$1.lock" "${ATLAS_CARGO_LOCK_TIMEOUT:-1800}" <<'LOCKPY'
import fcntl, sys, time
lock, deadline = sys.argv[1], time.monotonic() + float(sys.argv[2])
waiting = False
while True:
    try:
        fcntl.flock(9, fcntl.LOCK_EX | fcntl.LOCK_NB)
        break
    except BlockingIOError:
        if time.monotonic() >= deadline:
            sys.exit(f"❌ timed out waiting for the shared cargo target lock {lock} (ATLAS_CARGO_LOCK_TIMEOUT={sys.argv[2]}s); see who holds it: lsof {lock}")
        if not waiting:
            print("⏳ another checkout is building in the shared cargo target; waiting", flush=True)
            waiting = True
        time.sleep(0.5)
LOCKPY
}

# server-rs embeds content/**/*.json (outside the crate) with include_str!, and
# cargo records those in dep-info as ABSOLUTE paths of whichever checkout built
# last. A target that was shared or cloned can therefore hold a server-rs
# fingerprint that watches ANOTHER worktree's JSON, and cargo reuses the test
# binary after this worktree's JSON changed. Drop every server-rs fingerprint
# whose dep-info names a /server-rs/ path not under this checkout, so cargo
# rebuilds it. A byte count, not a parse: the encoded dep-info is binary.
scrub_foreign_server_rs_depinfo() {
  local f d all own dropped=0
  # One grep over all dep-info files narrows to those naming any /server-rs/ path.
  while IFS= read -r f; do
    d="$(dirname "$f")"
    [ -d "$d" ] || continue
    all=$({ LC_ALL=C grep -aoF "/server-rs/" "$f" || true; } | wc -l)
    own=$({ LC_ALL=C grep -aoF "$2/server-rs/" "$f" || true; } | wc -l)
    if [ "$all" -ne "$own" ]; then rm -rf "$d"; dropped=$((dropped + 1)); fi
  done < <(find "$1"/*/.fingerprint -maxdepth 2 -path '*/server-rs-*/dep-*' -type f -print0 2>/dev/null | LC_ALL=C xargs -0 grep -laF "/server-rs/" 2>/dev/null)
  [ "$dropped" -gt 0 ] && echo "🧹 dropped $dropped server-rs fingerprint(s) recording another checkout's paths — server-rs will rebuild"
  return 0
}

# For a cargo run in checkout $1: export the shared CARGO_TARGET_DIR, take its
# lock for the rest of the calling (sub)shell, then drop foreign fingerprints.
# The cost of sharing: after another checkout built, server-rs (not its deps)
# rebuilds. The lock spans scrub + cargo, so no run scrubs a live build.
atlas_cargo_prepare() {
  CARGO_TARGET_DIR="$(atlas_cargo_target_dir "$1")"
  export CARGO_TARGET_DIR
  atlas_cargo_lock "$CARGO_TARGET_DIR" || return 1
  scrub_foreign_server_rs_depinfo "$CARGO_TARGET_DIR" "$1"
}

if [ "${BASH_SOURCE[0]}" = "$0" ]; then atlas_cargo_target_dir "$@"; fi

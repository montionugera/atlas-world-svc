#!/usr/bin/env bash
# F-296 whole Maro Bell town: the slice check's contract, bake, controller groups and mutants on maro_bell_v3_town.
# About 9 minutes on the owner Mac (541 s measured on 2026-12-01; the last line prints the runtime). Every generated case runs; none is sampled or skipped.
set -uo pipefail
HERE="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SECONDS=0
TOWN_V3_PLAN=maro_bell_v3_town TOWN_V3_CHECK_LABEL=town-v3-town-check "$HERE/town-v3-slice-check.sh"
rc=$?
python3 - "$HERE/../game-client/assets/data/towns/maro_bell_v3_town.baked.json" <<'PY'
import json, sys
t = json.load(open(sys.argv[1]))["tests"]
print("cases generated and run, none sampled or skipped: " + ", ".join(
    f"{k} {len(t[k]['rays'] if k == 'sightlines' else t[k])}" for k in ("lanes", "exits", "landings", "under_tier", "sealed", "blocks", "probes", "sightlines")))
PY
echo "town-v3-town-check runtime: ${SECONDS}s"
exit "$rc"

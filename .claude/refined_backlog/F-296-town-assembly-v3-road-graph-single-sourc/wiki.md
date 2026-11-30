# Maro Bell grey-box town (town assembly v3)

Maro Bell now has a plain grey-box town built from one plan file. The plan lists the roads, squares, river, gates, walls, buildings and trees. A generator turns it into a "baked" file, and the game scene draws and collides with that baked file only. Nothing is placed by hand in game code, so what you see and what you bump into always come from the same data.

- See the whole town from above: http://atlas-edit.joymify.local.com/?tab=art&group=town (card "Maro Bell v3 - town plan"). It shows roads, courts, stairs, buildings, the river, the four gates and the names of the six districts that have buildings.
- Walk it: run `~/.local/state/atlas-lane/walk-maro-v3-town-greybox.sh` (whole town) or `~/.local/state/atlas-lane/walk-maro-v3-greybox.sh` (small proof slice from the outer south gate to one stair and terrace).
- Run the rule checks: `./scripts/town-v3-slice-check.sh` takes about 4 minutes. `./scripts/town-v3-town-check.sh` covers the whole town and takes about 15 minutes. They check that you cannot fall off an edge, climb onto a roof, walk into a hill, and that no tree or planting bed blocks a road.
- Redraw the plan picture after the plan changes: `python3 tools/town_pipeline_v3/render_plan_image.py game-client/assets/data/towns/maro_bell_v3_town.json game-client/assets/art/towns/maro-bell-v3-town-plan.png`

## Not done yet, on purpose

- Finish art: real meshes, textures and lighting. The town is grey boxes until the layout is trusted.
- Market stalls (owner, 2026-11-28).
- The curved city wall and wall towers from the old v2.4 town. Walls are straight runs from each gate for now.
- A check for how sharp house fronts look. The v2.4 town had house fronts far blurrier than the sanctuary buildings next to them, and nothing measures that yet.

## Known limits, in brief

- Some railings on an upper edge stand above a player's head when standing lower on a stair beside it.
- The outer edge of the ground is stepped, a placeholder.
- One wall type applies along a whole road side, so one unsupported stretch makes the whole side a low railing.
- The camera pulls in when floors or stairs sit between it and the character; only walls and buildings fade out.

Full list and the reasons: `tools/town_pipeline_v3/README.md` and `tools/town_pipeline_v3/MARO_BELL_V3_TOWN_CHANGES.md`.

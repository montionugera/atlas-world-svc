---
title: "Clover South Gate Game DB sync: 5 concept-art plates + 2 starter monsters"
id: F-363
status: refined
from_idea: I-450
---

# Clover South Gate Game DB sync: 5 concept-art plates + 2 starter monsters

## Problem

The approved Clover South Gate plates (3 environment/plan, 2 monster turnarounds) and the two starter monsters (Warm Soot-Puff, Clover Dew-Beetle) exist only under OpenBot/Shared/reviews. They are not in the Game DB, so the review surface cannot show them.

## Why now

Owner rule: every produced artifact must be observable in a review surface. Brief: OpenBot/Shared/reviews/hunting-zone-clover-south-gate/gamedb-sync-brief.md (team_tasks #224).

## Sketch

Content-docs lane only (content/**): 5 webp + thumbs, 5 entries in content/concept-art/index.json, 2 entries in content/bestiary/bestiary.json, studio node preview_thumbnail if the web layer serves it.

## Acceptance criteria

- [ ] 5 plates exist as webp under content/concept-art/images and thumbs, each under 5 MB, and are registered in index.json with schema-valid values
- [ ] mob-soot-puff and mob-clover-dew-beetle are in bestiary.json and pass check_content.mjs and check_content.mjs --only=spine with zero warnings
- [ ] hunting-area-clover-south-gate preview_thumbnail points at the master aerial thumb only if served cleanly, otherwise reported
- [ ] check_content, check_world_digest, build_catalog_db, atlas-gamedb-evidence-coverage and atlas-web tests pass
- [ ] validate_org.py check-diff --lane content-docs passes

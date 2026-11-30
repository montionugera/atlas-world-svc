---
title: "precheck-groups test accepts digits in section function names (m6_kit_tests)"
id: F-303
status: refined
from_idea: I-387
---

# precheck-groups test accepts digits in section function names

## Problem

Gate 2 (`scripts/integration.sh`, the "content: gate test suite") fails `scripts/tests/precheck-groups.test.mjs` "section names are unique and each maps to a function". F-234 added the precheck section `M6 kit gates (F-234)|m6_kit_tests`, and the test's pattern `/^[^|]+\|[a-z_]+$/` rejects the digit in the function name. This blocks the 1.35 promote.

## Decision

Function names may contain digits after the first letter, as bash allows. Change the pattern to `/^[^|]+\|[a-z][a-z0-9_]*$/`. This still rejects empty names, a missing `|`, upper case and names that start with a digit.

## Acceptance criteria

- [ ] `node --test scripts/tests/precheck-groups.test.mjs` passes.
- [ ] A section entry `X|9bad` or `X|Bad` still fails the pattern; a one-off node assert proves it.

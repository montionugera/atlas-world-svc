import { test } from "node:test";
import assert from "node:assert/strict";
import {
  copyFileSync,
  mkdirSync,
  mkdtempSync,
  readFileSync,
  rmSync,
  symlinkSync,
  writeFileSync,
} from "node:fs";
import { tmpdir } from "node:os";
import { dirname, join, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { spawnSync } from "node:child_process";
import { scaleDocs } from "../lib/scale-law-docs.mjs";

const ROOT = resolve(dirname(fileURLToPath(import.meta.url)), "../..");
const SCRIPT = join(ROOT, "scripts/precheck.sh");

function select(input) {
  const r = spawnSync("bash", [SCRIPT, "--print-docs-fastpath-selector"], {
    cwd: ROOT,
    input,
    encoding: "utf8",
    timeout: 10000,
  });
  assert.equal(r.status, 0, r.stderr || r.stdout);
  return r.stdout.trim();
}

function git(cwd, args) {
  const r = spawnSync("git", args, { cwd, encoding: "utf8", timeout: 15000 });
  assert.equal(r.status, 0, `git ${args.join(" ")} failed:\n${r.stderr || r.stdout}`);
  return r.stdout.trim();
}

function makeFixtureRepo(t) {
  const dir = mkdtempSync(join(tmpdir(), "precheck-docs-fp-"));
  t.after(() => rmSync(dir, { recursive: true, force: true }));

  mkdirSync(join(dir, ".claude"), { recursive: true });
  mkdirSync(join(dir, "scripts/tests"), { recursive: true });
  mkdirSync(join(dir, "art-source"), { recursive: true });

  copyFileSync(SCRIPT, join(dir, "scripts/precheck.sh"));
  copyFileSync(join(ROOT, "scripts/tests/studio-pull.test.mjs"), join(dir, "scripts/tests/studio-pull.test.mjs"));
  copyFileSync(join(ROOT, "scripts/studio-pull.mjs"), join(dir, "scripts/studio-pull.mjs"));
  copyFileSync(join(ROOT, "scripts/lint_file_size.py"), join(dir, "scripts/lint_file_size.py"));
  symlinkSync(join(ROOT, "scripts/lib"), join(dir, "scripts/lib"));
  symlinkSync(join(ROOT, "scripts/tests/fixtures"), join(dir, "scripts/tests/fixtures"));

  copyFileSync(join(ROOT, ".gitignore"), join(dir, ".gitignore"));
  writeFileSync(
    join(dir, ".claude/team-org.json"),
    JSON.stringify(
      {
        version: 1,
        repo: "fixture-repo",
        archetype: "game-3d",
        bypass_threshold: { max_lines: 250, max_files: 3 },
        orchestrator: { role: "chief_of_staff", edits_code: false },
        lanes: [
          {
            id: "tooling-tests",
            role: "Scripts & Test Suite Specialist",
            owns: ["scripts/**", "art-source/**"],
            forbidden: ["CLAUDE.md", ".claude/team-org.json", ".gitignore"],
            verify_cmd: "bash -n scripts/precheck.sh",
            model_tier: "standard",
          },
        ],
        integrator: {
          role: "Integrator",
          owns: ["CLAUDE.md", ".claude/team-org.json", ".gitignore"],
          build_cmd: "./scripts/precheck.sh --no-install",
        },
        falsifiers: [
          {
            id: "code-falsifier",
            kind: "aios-review-chain",
            gate_cmd: "./scripts/precheck.sh --no-install",
            model_tier: "pro",
            veto: true,
          },
        ],
      },
      null,
      2,
    ) + "\n",
  );
  writeFileSync(join(dir, "CLAUDE.md"), "# Base\n");
  writeFileSync(join(dir, "art-source/LICENSES.md"), "# Licenses\n");

  git(dir, ["init", "-q", "-b", "release/1.37"]);
  git(dir, ["config", "user.email", "test@example.com"]);
  git(dir, ["config", "user.name", "Test User"]);
  git(dir, ["add", "."]);
  git(dir, ["commit", "-q", "-m", "base"]);
  const baseSha = git(dir, ["rev-parse", "HEAD"]);
  git(dir, ["checkout", "-q", "-b", "feat/F-test"]);

  return { dir, baseSha };
}

function runPrecheck(dir, baseSha, args = ["--no-install"], extraEnv = {}) {
  const env = {
    ...process.env,
    PSRW_GATE_BASE: baseSha,
    PRECHECK_FULL: "0",
    ATLAS_SKIP_STUDIO: "",
    ATLAS_PRECHECK_TEST_MODE: "",
    ATLAS_PRECHECK_TEST_PLAN: "",
    ...extraEnv,
  };
  delete env.NODE_TEST_CONTEXT;
  const started = Date.now();
  const r = spawnSync("bash", [join(dir, "scripts/precheck.sh"), ...args], {
    cwd: dir,
    encoding: "utf8",
    timeout: 20000,
    env,
  });
  return { ...r, elapsedMs: Date.now() - started };
}

test("selector: returns FASTPATH for eligible docs/config paths", () => {
  assert.equal(
    select(
      [
        ".claude/team-org.json",
        "CLAUDE.md",
        ".claude/refined_backlog/F-308/spec.md",
      ].join("\n") + "\n",
    ),
    "FASTPATH",
  );
  assert.equal(select("docs/my guide.md\n"), "FASTPATH");
});

test("selector: returns FULL for art-source/LICENSES.md and Gate-1-read markdown files", () => {
  for (const p of [
    "art-source/LICENSES.md",
    "art-source/licenses.md",
    "game-client/studio-cache/notes.md",
    "./art-source/LICENSES.md",
    "docs/superpowers/decisions/2026-10-18-e004-world-model-decision.md",
    "docs/superpowers/specs/2026-07-30-combat-stat-model-design.md",
    "content/maps/atlas-frontier.md",
  ]) {
    assert.equal(select(`${p}\n`), "FULL", p);
    assert.equal(select(`CLAUDE.md\n${p}\n`), "FULL", `mixed ${p}`);
  }
});

test("selector (F-429): .gitignore is never fast-path eligible, alone or mixed", () => {
  assert.equal(select(".gitignore\n"), "FULL");
  assert.equal(select("CLAUDE.md\n.gitignore\n"), "FULL");
  assert.equal(select(".claude/team-org.json\n.gitignore\nCLAUDE.md\n"), "FULL");
});

test("selector (F-429 H1): game-client/studio-cache/*.md is FULL and still runs manifest hygiene (W)", () => {
  assert.equal(select("game-client/studio-cache/notes.md\n"), "FULL");
  assert.equal(select("CLAUDE.md\nGame-Client/Studio-Cache/notes.md\n"), "FULL");
  const r = spawnSync("bash", [SCRIPT, "--print-sub-gates"], {
    cwd: ROOT, input: "game-client/studio-cache/notes.md\n", encoding: "utf8", timeout: 10000,
    env: { ...process.env, PRECHECK_FULL: "0" },
  });
  assert.equal(r.status, 0, r.stderr);
  assert.match(r.stdout, /^manifest_hygiene_gate=YES$/m);
});

test("selector: returns FULL for mixed diffs and non-matching config/doc paths", () => {
  for (const list of [
    ["CLAUDE.md", "foo/bar.xyz"],
    ["CLAUDE.md", "scripts/precheck.sh"],
    ["CLAUDE.md", "game-client/foo.gd"],
    ["CLAUDE.md", "server-rs/src/main.rs"],
    ["sub/.gitignore"],
    ["docs/readme.mdx"],
    [".claude/team-org.json.bak"],
  ]) {
    assert.equal(select(list.join("\n") + "\n"), "FULL", list.join(", "));
  }
});

test("selector: returns FULL on empty or whitespace-only stdin (fail-closed)", () => {
  assert.equal(select(""), "FULL");
  assert.equal(select("\n\n"), "FULL");
  assert.equal(select("   \n"), "FULL");
});

test("decision: uses real changed_paths() and ignores PRECHECK_FULL=1", (t) => {
  const { dir, baseSha } = makeFixtureRepo(t);
  assert.equal(
    runPrecheck(dir, baseSha, ["--print-docs-fastpath-decision"]).stdout.trim(),
    "FULL",
    "clean HEAD == base must fail closed to FULL",
  );

  writeFileSync(join(dir, "CLAUDE.md"), "# Updated\n");
  git(dir, ["add", "CLAUDE.md"]);
  git(dir, ["commit", "-q", "-m", "docs update"]);

  const dec = runPrecheck(
    dir,
    baseSha,
    ["--print-docs-fastpath-decision"],
    { PRECHECK_FULL: "1" },
  );
  assert.equal(dec.status, 0, dec.stderr || dec.stdout);
  assert.equal(dec.stdout.trim(), "FASTPATH");
});

test("e2e: simulated F-308 diff (.claude/team-org.json + CLAUDE.md) passes fast path in <5s; adding .gitignore forces FULL", (t) => {
  const { dir, baseSha } = makeFixtureRepo(t);
  const org = JSON.parse(readFileSync(join(dir, ".claude/team-org.json"), "utf8"));
  writeFileSync(join(dir, ".claude/team-org.json"), JSON.stringify(org, null, 2) + "\n");
  writeFileSync(join(dir, "CLAUDE.md"), "# Updated for F-308\n");
  git(dir, ["add", ".claude/team-org.json", "CLAUDE.md"]);
  git(dir, ["commit", "-q", "-m", "simulate F-308"]);

  const r = runPrecheck(dir, baseSha);
  assert.equal(r.status, 0, r.stdout + r.stderr);
  assert.ok(r.elapsedMs < 5000, `expected <5000ms, got ${r.elapsedMs}ms`);
  assert.match(r.stdout, /GATE 1 DOCS\/CONFIG-ONLY FAST PATH/);
  assert.match(r.stdout, /fastpath: \.claude\/team-org\.json validation — PASS/);
  assert.doesNotMatch(r.stdout, /\.gitignore studio-cache guard/);
  assert.match(r.stdout, /RESULT: GATE 1 PASS — docs\/config-only fast path/);

  writeFileSync(join(dir, ".gitignore"), readFileSync(join(dir, ".gitignore"), "utf8") + "\n# F-308 comment\n");
  git(dir, ["commit", "-qam", "gitignore comment"]);
  const dec = runPrecheck(dir, baseSha, ["--print-docs-fastpath-decision"]);
  assert.equal(dec.status, 0, dec.stderr || dec.stdout);
  assert.equal(dec.stdout.trim(), "FULL");
});

test("e2e: ATLAS_SKIP_STUDIO=1 STILL fails loudly even on docs-only diff (F-174 invariant)", (t) => {
  const { dir, baseSha } = makeFixtureRepo(t);
  writeFileSync(join(dir, "CLAUDE.md"), "# Docs only\n");
  git(dir, ["add", "CLAUDE.md"]);
  git(dir, ["commit", "-q", "-m", "docs only"]);

  const r = runPrecheck(dir, baseSha, ["--no-install"], { ATLAS_SKIP_STUDIO: "1" });
  assert.notEqual(r.status, 0, r.stdout);
  assert.match(r.stdout, /studio skip not allowed in Gate 1/);
  assert.doesNotMatch(r.stdout, /GATE 1 DOCS\/CONFIG-ONLY FAST PATH/);
  assert.doesNotMatch(r.stdout, /GATE 1 PASS/);
});

test("e2e: PRECHECK_FULL=1 bypasses fast path", (t) => {
  const { dir, baseSha } = makeFixtureRepo(t);
  writeFileSync(join(dir, "CLAUDE.md"), "# Docs only\n");
  git(dir, ["add", "CLAUDE.md"]);
  git(dir, ["commit", "-q", "-m", "docs only"]);

  const r = runPrecheck(dir, baseSha, ["--no-install"], {
    PRECHECK_FULL: "1",
    GATE_PARALLEL: "0",
    STUDIO_TOKEN: "t",
    ATLAS_STUDIO_URL: "http://127.0.0.1:9",
    ATLAS_STUDIO_CACHE_DIR: join(dir, ".tmp-studio-cache"),
  });
  assert.equal(r.error, undefined, String(r.error));
  assert.doesNotMatch(r.stdout, /GATE 1 DOCS\/CONFIG-ONLY FAST PATH/);
  assert.match(r.stdout, /contracts: tsc build/);
});

test("e2e: broken JSON in .claude/team-org.json fails fast path", (t) => {
  const { dir, baseSha } = makeFixtureRepo(t);
  writeFileSync(join(dir, ".claude/team-org.json"), "{ invalid json\n");
  git(dir, ["add", ".claude/team-org.json"]);
  git(dir, ["commit", "-q", "-m", "broken team-org"]);

  const r = runPrecheck(dir, baseSha);
  assert.notEqual(r.status, 0, r.stdout);
  assert.match(r.stdout, /GATE 1 DOCS\/CONFIG-ONLY FAST PATH/);
  assert.match(r.stdout, /fastpath: \.claude\/team-org\.json validation — FAIL/);
  assert.match(r.stdout, /RESULT: GATE 1 FAILURES ABOVE/);
});

test("e2e (F-429): a .gitignore edit dropping studio-cache takes full Gate 1, where manifest hygiene runs studio-pull.test.mjs", (t) => {
  const { dir, baseSha } = makeFixtureRepo(t);
  const stripped = readFileSync(join(dir, ".gitignore"), "utf8")
    .split("\n")
    .filter((line) => !line.includes("studio-cache"))
    .join("\n");
  writeFileSync(join(dir, ".gitignore"), stripped);
  git(dir, ["add", ".gitignore"]);
  git(dir, ["commit", "-q", "-m", "drop studio-cache ignore"]);

  const dec = runPrecheck(dir, baseSha, ["--print-docs-fastpath-decision"]);
  assert.equal(dec.status, 0, dec.stderr || dec.stdout);
  assert.equal(dec.stdout.trim(), "FULL");

  const routes = spawnSync("bash", [SCRIPT, "--print-sub-gates"], {
    cwd: ROOT, input: ".gitignore\n", encoding: "utf8", timeout: 10000, env: { ...process.env, PRECHECK_FULL: "0" },
  });
  assert.equal(routes.status, 0, routes.stderr);
  assert.match(routes.stdout, /^manifest_hygiene_gate=YES$/m);
  const body = readFileSync(SCRIPT, "utf8").match(/^manifest_hygiene_gate\(\) \{[\s\S]*?^\}/m);
  assert.ok(body, "manifest_hygiene_gate not found");
  assert.match(body[0], /scripts\/tests\/studio-pull\.test\.mjs/);
});

test("e2e: a scale doc drifting back to 1.05 m fails the fast path (F-409)", (t) => {
  const { dir } = makeFixtureRepo(t);
  const inputs = [
    "scripts/tests/scale-law-docs.test.mjs",
    "scripts/lib/scale-law-docs.mjs",
    "content/studio/world_history_and_concept.json",
    "content/review-queue.json",
    ...scaleDocs(ROOT),
  ];
  for (const f of inputs) {
    mkdirSync(dirname(join(dir, f)), { recursive: true });
    copyFileSync(join(ROOT, f), join(dir, f));
  }
  git(dir, ["add", "."]);
  git(dir, ["commit", "-q", "-m", "scale docs"]);
  const baseSha = git(dir, ["rev-parse", "HEAD"]);

  writeFileSync(join(dir, "README.md"), `${readFileSync(join(dir, "README.md"), "utf8")}\nPlayer reference 1.40 m.\n`);
  git(dir, ["commit", "-qam", "clean readme edit"]);
  const clean = runPrecheck(dir, baseSha);
  assert.equal(clean.status, 0, clean.stdout);
  assert.match(clean.stdout, /fastpath: scale law docs \(F-409\) — PASS/);

  writeFileSync(join(dir, "README.md"), `${readFileSync(join(dir, "README.md"), "utf8")}\nPlayer reference 1.05 m.\n`);
  git(dir, ["commit", "-qam", "stale readme edit"]);
  const stale = runPrecheck(dir, baseSha);
  assert.notEqual(stale.status, 0, stale.stdout);
  assert.match(stale.stdout, /GATE 1 DOCS\/CONFIG-ONLY FAST PATH/);
  assert.match(stale.stdout, /fastpath: scale law docs \(F-409\) — FAIL/);
});

test("e2e: art-source/LICENSES.md edit does NOT take fast path", (t) => {
  const { dir, baseSha } = makeFixtureRepo(t);
  writeFileSync(join(dir, "art-source/LICENSES.md"), "# Updated license\n");
  git(dir, ["add", "art-source/LICENSES.md"]);
  git(dir, ["commit", "-q", "-m", "update licenses"]);

  const dec = runPrecheck(dir, baseSha, ["--print-docs-fastpath-decision"]);
  assert.equal(dec.status, 0, dec.stderr || dec.stdout);
  assert.equal(dec.stdout.trim(), "FULL");

  const r = runPrecheck(dir, baseSha, ["--no-install"], {
    GATE_PARALLEL: "0",
    STUDIO_TOKEN: "t",
    ATLAS_STUDIO_URL: "http://127.0.0.1:9",
    ATLAS_STUDIO_CACHE_DIR: join(dir, ".tmp-studio-cache"),
  });
  assert.equal(r.error, undefined, String(r.error));
  assert.doesNotMatch(r.stdout, /GATE 1 DOCS\/CONFIG-ONLY FAST PATH/);
  assert.match(r.stdout, /contracts: tsc build/);
});

const DEAD_GLOB_VALIDATOR = `import fnmatch, json, os, sys
args = sys.argv[1:]
assert args[0] == "validate" and args[1] == "--repo-root", args
root, org_path = args[2], args[3]
files = []
for d, dirs, names in os.walk(root):
    dirs[:] = [x for x in dirs if x != ".git"]
    files += [os.path.relpath(os.path.join(d, n), root) for n in names]
org = json.load(open(org_path))
owners = [(f"lanes[{i}]", lane["owns"]) for i, lane in enumerate(org["lanes"])]
owners.append(("integrator", org["integrator"]["owns"]))
dead = [f"dead glob in {label}.owns: {p!r} matches 0 files" for label, pats in owners for p in pats
        if not any(fnmatch.fnmatch(f, p) for f in files)]
print("\\n".join(dead) or "ok")
sys.exit(1 if dead else 0)
`;

function homeWithValidator(t) {
  const home = mkdtempSync(join(tmpdir(), "precheck-validator-home-"));
  t.after(() => rmSync(home, { recursive: true, force: true }));
  const dir = join(home, ".claude/skills/wave-team/scripts");
  mkdirSync(dir, { recursive: true });
  writeFileSync(join(dir, "validate_org.py"), DEAD_GLOB_VALIDATOR);
  return { home, validator: join(dir, "validate_org.py") };
}

test("e2e: semantic invalid .claude/team-org.json fails fast path via validate_org.py", (t) => {
  const { dir, baseSha } = makeFixtureRepo(t);
  const { home, validator } = homeWithValidator(t);
  const orgPath = join(dir, ".claude/team-org.json");
  const valid = spawnSync("python3", [validator, "validate", "--repo-root", dir, orgPath], { encoding: "utf8" });
  assert.equal(valid.status, 0, valid.stdout + valid.stderr);

  const org = JSON.parse(readFileSync(orgPath, "utf8"));
  org.lanes[0].owns.push("nonexistent-dir/**");
  writeFileSync(orgPath, JSON.stringify(org, null, 2) + "\n");
  git(dir, ["add", ".claude/team-org.json"]);
  git(dir, ["commit", "-q", "-m", "dead glob in team-org"]);

  const r = runPrecheck(dir, baseSha, ["--no-install"], { HOME: home });
  assert.equal(r.error, undefined, String(r.error));
  assert.notEqual(r.status, 0, r.stdout);
  assert.doesNotMatch(r.stdout, /validate_org\.py unavailable/);
  assert.match(r.stdout + r.stderr, /dead glob in lanes\[0\]\.owns: 'nonexistent-dir\/\*\*'/);
  assert.match(r.stdout, /fastpath: \.claude\/team-org\.json validation — FAIL/);
});

test("e2e: missing validate_org.py falls back to json.tool with explicit note", (t) => {
  const { dir, baseSha } = makeFixtureRepo(t);
  const emptyHome = mkdtempSync(join(tmpdir(), "precheck-no-home-"));
  t.after(() => rmSync(emptyHome, { recursive: true, force: true }));
  writeFileSync(join(dir, "CLAUDE.md"), "# Clean CI runner test\n");
  git(dir, ["add", "CLAUDE.md"]);
  git(dir, ["commit", "-q", "-m", "docs update"]);

  const r = runPrecheck(dir, baseSha, ["--no-install"], { HOME: emptyHome });
  assert.equal(r.error, undefined, String(r.error));
  assert.equal(r.status, 0, r.stdout + r.stderr);
  assert.match(r.stdout, /validate_org\.py unavailable/);
  assert.match(r.stdout, /RESULT: GATE 1 PASS — docs\/config-only fast path/);
});

test("e2e: deleting .claude/team-org.json fails fast path instead of skipping validation", (t) => {
  const { dir, baseSha } = makeFixtureRepo(t);
  git(dir, ["rm", "-q", ".claude/team-org.json"]);
  git(dir, ["commit", "-q", "-m", "remove team-org"]);

  const r = runPrecheck(dir, baseSha);
  assert.equal(r.error, undefined, String(r.error));
  assert.notEqual(r.status, 0, r.stdout);
  assert.match(r.stdout, /fastpath: \.claude\/team-org\.json validation — FAIL/);
});

test("e2e: _release post-merge commit (psrw ship second run) and leading-dash .md filename pass fast path", (t) => {
  const { dir, baseSha } = makeFixtureRepo(t);
  writeFileSync(join(dir, "-notes.md"), "# Leading dash filename\n");
  git(dir, ["add", "--", "-notes.md"]);
  git(dir, ["commit", "-q", "-m", "add leading-dash doc"]);
  git(dir, ["checkout", "-q", "release/1.37"]);
  git(dir, ["merge", "--no-ff", "-q", "feat/F-test", "-m", "merge feat/F-test into release/1.37"]);

  const r = runPrecheck(dir, baseSha);
  assert.equal(r.error, undefined, String(r.error));
  assert.equal(r.status, 0, r.stdout + r.stderr);
  assert.match(r.stdout, /GATE 1 DOCS\/CONFIG-ONLY FAST PATH/);
  assert.match(r.stdout, /- -notes\.md/);
});

test("e2e: TEST_MODE=1 and --print-plan remain unaffected on docs-only diff", (t) => {
  const { dir, baseSha } = makeFixtureRepo(t);
  writeFileSync(join(dir, "CLAUDE.md"), "# Docs only\n");
  git(dir, ["add", "CLAUDE.md"]);
  git(dir, ["commit", "-q", "-m", "docs only"]);

  const plan = join(dir, "stub-plan.sh");
  writeFileSync(plan, 'sec_ok() { return 0; }\nGROUP_ORDER="a"\nGROUP_a=("one|sec_ok")\nSERIAL_PLAN=("one|sec_ok")\n');

  const tm = runPrecheck(dir, baseSha, ["--no-install"], {
    ATLAS_PRECHECK_TEST_MODE: "1",
    ATLAS_PRECHECK_TEST_PLAN: plan,
    GATE_PARALLEL: "0",
  });
  assert.equal(tm.status, 3, tm.stdout + tm.stderr);
  assert.doesNotMatch(tm.stdout, /GATE 1 DOCS\/CONFIG-ONLY FAST PATH/);

  const pp = runPrecheck(dir, baseSha, ["--print-plan"]);
  assert.equal(pp.status, 0, pp.stdout + pp.stderr);
  assert.match(pp.stdout, /^serial\t/m);
  assert.doesNotMatch(pp.stdout, /GATE 1 DOCS\/CONFIG-ONLY FAST PATH/);
});

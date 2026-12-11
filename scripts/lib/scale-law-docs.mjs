// F-409: which active instructions must follow
// content/studio/world_history_and_concept.json#character_scale_law, and what the retired law looks like.
import { existsSync, readdirSync } from "node:fs";
import path from "node:path";

const filesIn = (root, dir, ext) =>
  existsSync(path.join(root, dir))
    ? readdirSync(path.join(root, dir))
        .filter((f) => f.endsWith(ext))
        .map((f) => `${dir}/${f}`)
    : [];

// The docs fast path in scripts/precheck.sh re-runs the scan when a path under these .md roots changes.
export function scaleDocs(root) {
  const skills = existsSync(path.join(root, ".agents/skills"))
    ? readdirSync(path.join(root, ".agents/skills"))
        .map((d) => `.agents/skills/${d}/SKILL.md`)
        .filter((f) => existsSync(path.join(root, f)))
    : [];
  return [
    ...filesIn(root, ".claude/agents", ".md"),
    ...filesIn(root, ".claude/rules", ".md"),
    ...skills,
    ...filesIn(root, ".cursor/rules", ".mdc"),
    "README.md",
    ...filesIn(root, "scripts/atlas_world_web/frontend", ".js"),
  ].sort();
}

export const STALE_RULES = [
  ["retired 1.05 m reference", /(?<![\d.v])1\.05`?\s*(?:m\b|met(?:er|re))/i],
  [
    "retired 1.05 m reference",
    /(?:target|ref(?:erence)?|height\w*|\|\|)\W{0,4}1\.05(?!\d)/i,
  ],
  ["retired 105 cm reference", /(?<![\d.])105\s*(?:cm\b|centi)/i],
  [
    "retired 0.90-1.20 m band",
    /(?<![\d.])0\.90?\s*m?\s*(?:[-–—]|to|and)\s*1\.20?(?!\d)/,
  ],
  ["retired [0.90, 1.20] band", /\[\s*0\.90?\s*,\s*1\.20?\s*\]/],
  [
    "retired 90-120 cm band",
    /\b90\s*(?:cm)?\s*(?:[-–—]|to|and)\s*120\s*(?:cm\b|centi)/i,
  ],
  ["chibi player scale", /\bchibi/i],
  ["toddler / cute-kid scale", /\btoddler|\bcute\s+(?:kid|character)\b/i],
];

export const staleHits = (text) =>
  text
    .split("\n")
    .flatMap((line, i) =>
      STALE_RULES.filter(([, re]) => re.test(line)).map(
        ([rule]) => `${i + 1}: ${rule}: ${line.trim().slice(0, 140)}`,
      ),
    );

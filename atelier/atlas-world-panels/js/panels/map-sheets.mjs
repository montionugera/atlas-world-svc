// Map Sheets panel — SSOT merge W2-A.
//
// Mounts the mapforge sheet viewer (maps.mjs), the map vocabulary and the fabric
// census (maps-vocabulary.mjs / maps-fabric.mjs) and the Places & Meaning table
// inside #panelHost. maps.mjs does its own fetches (maps-index.json and
// world-index.json via SB_BASE, sheet assets and content/world via the
// document-relative REPO_ROOT_REL, which resolves to the server root from both "/"
// and "/atelier/atlas-world-panels/"). Its pan/zoom overlay is hosted on
// ATLAS_PANELS.overlayRoot(); hide() closes it so a tab switch never strands it.
import { buildMapsSection, closeMapSheetViewer } from "../maps.mjs";
import { REPO_ROOT_REL, SB_BASE } from "../state.mjs";
import { register } from "./registry.mjs";

const ENV_INDEX_URL = SB_BASE + "env-index.json";
let total = null;

async function loadEnvMilestoneRows() {
  try {
    const res = await fetch(ENV_INDEX_URL);
    if (!res.ok) throw new Error("HTTP " + res.status);
    const doc = await res.json();
    return {
      m6: Array.isArray(doc?.m6) ? doc.m6 : [],
      m7: Array.isArray(doc?.m7) ? doc.m7 : [],
    };
  } catch (err) {
    console.warn("[atlas-world-panels] env-index.json unavailable — Maro Bell M6/M7 sections disabled:", err);
    return { m6: null, m7: null };
  }
}

function buildMilestoneEnvSection(rows, { id, kind, title, leadText, emptyText }) {
  const sec = document.createElement("section");
  sec.className = "kind-section m6-plates-section";
  sec.id = id;
  sec.dataset.kind = kind;

  const h2 = document.createElement("h2");
  const count = Array.isArray(rows) ? rows.length : 0;
  h2.textContent = `${title} (${count})`;
  sec.appendChild(h2);

  const lead = document.createElement("p");
  lead.className = "m6-plates-lead";
  lead.textContent = leadText;
  sec.appendChild(lead);

  if (rows === null) {
    const errP = document.createElement("p");
    errP.className = "empty-state";
    errP.textContent = `env-index.json unavailable — ${title} plates could not be loaded.`;
    sec.appendChild(errP);
    return sec;
  }

  if (rows.length === 0) {
    const emptyP = document.createElement("p");
    emptyP.className = "empty-state";
    emptyP.textContent = emptyText;
    sec.appendChild(emptyP);
    return sec;
  }

  const grid = document.createElement("div");
  grid.className = "grid m6-plates-grid";

  for (const row of rows) {
    const card = document.createElement("article");
    card.className = "card m6-plate-card";
    card.dataset.kind = row.kind || "plate";
    card.dataset.id = row.id || "";

    const href = REPO_ROOT_REL + String(row.file || "");
    const viewport = document.createElement("a");
    viewport.className = "viewport m6-plate-viewport";
    viewport.href = href;
    viewport.target = "_blank";
    viewport.rel = "noopener";
    viewport.setAttribute("aria-label", `Open ${row.id} (${row.view})`);

    const img = document.createElement("img");
    img.src = href;
    img.alt = `${row.id} — ${row.view}`;
    img.loading = "lazy";
    viewport.appendChild(img);
    card.appendChild(viewport);

    const meta = document.createElement("div");
    meta.className = "meta";

    const key = document.createElement("p");
    key.className = "key";
    key.textContent = row.id;
    meta.appendChild(key);

    const badges = document.createElement("div");
    badges.className = "badges";
    const kindBadge = document.createElement("span");
    kindBadge.className = "badge m6-kind-badge";
    kindBadge.textContent = row.kind;
    badges.appendChild(kindBadge);

    if (row.view) {
      const viewBadge = document.createElement("span");
      viewBadge.className = "badge m6-view-badge";
      viewBadge.textContent = row.view;
      badges.appendChild(viewBadge);
    }
    meta.appendChild(badges);

    if (row.note) {
      const noteP = document.createElement("p");
      noteP.className = "m6-plate-note";
      noteP.textContent = row.note;
      meta.appendChild(noteP);
    }

    const prov = document.createElement("p");
    prov.className = "filename";
    const origShort = row.sha256_original ? String(row.sha256_original).slice(0, 12) : "—";
    prov.textContent = `build ${row.build || "—"} · orig ${origShort}`;
    meta.appendChild(prov);

    card.appendChild(meta);
    grid.appendChild(card);
  }

  sec.appendChild(grid);
  return sec;
}

register("map-sheets", {
  async mount(el) {
    el.replaceChildren(
      Object.assign(document.createElement("p"), {
        className: "empty-state",
        textContent: "Loading map sheets…",
      }),
    );
    const [built, envRows] = await Promise.all([buildMapsSection(), loadEnvMilestoneRows()]);
    const m7Section = buildMilestoneEnvSection(envRows.m7, {
      id: "section-m7-plates",
      kind: "m7-env-plates",
      title: "Maro Bell M7",
      leadText:
        "Maro Bell M7 full 9-zone town assembly comparison plates (1280 px JPEGs in m7-env-plates/) from env-index.json. Read-only; select a card image to open full size.",
      emptyText: "No Maro Bell M7 plates indexed yet.",
    });
    const m6Section = buildMilestoneEnvSection(envRows.m6, {
      id: "section-m6-plates",
      kind: "m6-env-plates",
      title: "Maro Bell M6",
      leadText:
        "Maro Bell architectural review plates (1280 px JPEGs in m6-env-plates/) and procedural kit/hero textures from env-index.json. Read-only; select a card image to open full size.",
      emptyText: "No Maro Bell M6 plates or textures indexed yet.",
    });
    if (!built) {
      total = 0;
      const missing = Object.assign(document.createElement("p"), {
        className: "empty-state",
        textContent:
          "No map sheets: maps-index.json is missing or empty (see the console).",
      });
      el.replaceChildren(missing, m7Section, m6Section);
      return;
    }
    total = built.count;
    el.replaceChildren(built.section, m7Section, m6Section);
  },
  hide() {
    closeMapSheetViewer();
  },
  count() {
    return total;
  },
});

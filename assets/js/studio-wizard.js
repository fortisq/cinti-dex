/*
 * Cinti DEX - Studio classic wizard: state, step rail/render, the six
 * step panels, navigation, and the client-side blueprint builder.
 *
 * Loaded after studio.js; function declarations only.
 */

// ---------------------------------------------------------------------------
// Wizard state
// ---------------------------------------------------------------------------

async function studioEnsureProviderRoutes() {
  if (studioState.providerRoutes) return studioState.providerRoutes;
  try {
    const doc = await studioFetch("/api/providers/routing");
    studioState.providerRoutes = doc.roles || {};
  } catch (err) {
    studioState.providerRoutes = {};
  }
  return studioState.providerRoutes;
}

function studioStartWizard() {
  studioState.mode = "wizard";
  studioState.step = 1;
  studioState.maxStep = 1;
  studioState.error = "";
  studioEnsureProviderRoutes().catch(() => {});
  studioState.report = null;
  studioState.currentProject = null;
  studioState.wizard = {
    name: "",
    studio: "Cinti Labs",
    logline: "",
    pitch: "",
    engine: "unity",
    engineVersion: "6000.0.32f1",
    perspective: "third_person",
    playersMode: "single",
    genres: "action_rpg, third_person",
    setting: "",
    tone: "",
    style: "",
    targetRender: "docs/concepts/ART-001-target.png",
    refTitle: "Style board",
    refPath: "docs/references/REF-001-style.png",
    refApproved: false,
    palette: [
      { name: "Primary", hex: "#1f2a24" },
      { name: "Accent", hex: "#f2a33a" },
      { name: "Sky", hex: "#b9c4c9" }
    ],
    features: [{
      id: "F-001", name: "", description: "", design_note: "", owner: "Gameplay",
      priority: "must", asset_ids: [], reference_ids: ["REF-001"], level_ids: ["LVL-main"]
    }],
    milestones: [{
      id: "M-01", name: "", objective: "", order: 1,
      target_render: "docs/concepts/ART-001-target.png"
    }],
    tests: [
      { id: "T-001", name: "Core acceptance", type: "play", expected: "Core loop works", status: "planned" },
      { id: "T-002", name: "Release gate", type: "release_gate", expected: "No raw AI geometry, untextured primitives, or placeholders", status: "planned" }
    ],
    selected: [],
    gaps: [],
    customAssets: [],
    searchResults: [],
    searchQuery: "",
    budgetSoft: 0,
    budgetHard: 0,
    paidJobs: false,
    approvedBy: "Studio Owner",
    projectId: null,
    revision: null,
    audit: null
  };
  studioWizardRender();
}

function studioWizardSet(key, value) {
  if (!studioState.wizard) return;
  studioState.wizard[key] = value;
}

function studioWizardFeatureSet(index, key, value) {
  const f = studioState.wizard && studioState.wizard.features[index];
  if (f) f[key] = value;
}

function studioWizardMilestoneSet(index, key, value) {
  const m = studioState.wizard && studioState.wizard.milestones[index];
  if (m) m[key] = value;
}

function studioWizardPaletteSet(index, key, value) {
  const p = studioState.wizard && studioState.wizard.palette[index];
  if (p) p[key] = value;
}

// ---------------------------------------------------------------------------
// Wizard render
// ---------------------------------------------------------------------------

function studioWizardStepRail() {
  return `<div class="wizard-steps">${STUDIO_STEPS.map((label, i) => {
    const n = i + 1;
    const cls = n === studioState.step ? "active" : (n < studioState.step ? "done" : (n <= studioState.maxStep ? "available" : "locked"));
    return `<button class="wizard-step ${cls}" ${n <= studioState.maxStep ? `onclick="studioWizardGo(${n})"` : "disabled"}>
      <span class="wizard-step-num">${n < studioState.step ? "✓" : n}</span>
      <span>${studioEsc(label)}</span>
    </button>`;
  }).join("")}</div>`;
}

function studioWizardGo(step) {
  if (step < 1 || step > studioState.maxStep || step === studioState.step) return;
  studioState.step = step;
  studioWizardRender();
}

function studioWizardRender() {
  const root = studioRoot();
  const w = studioState.wizard;
  if (!root || !w) return;
  let body = "";
  if (studioState.step === 1) body = studioWizardVisionHtml(w);
  else if (studioState.step === 2) body = studioWizardDirectionHtml(w);
  else if (studioState.step === 3) body = studioWizardCastingHtml(w);
  else if (studioState.step === 4) body = studioWizardPlanHtml(w);
  else if (studioState.step === 5) body = studioWizardAuditHtml(w);
  else body = studioWizardDoneHtml(w);

  const issueList = studioState.report && studioState.report.issues
    ? `<div class="studio-issues"><h4>Validation issues</h4><ul>${studioState.report.issues.slice(0, 12).map((i) =>
        `<li><code>${studioEsc(i.rule)}</code> ${studioEsc(i.path)} — ${studioEsc(i.message)}</li>`).join("")}</ul></div>`
    : "";

  root.innerHTML = `
    <div class="studio-head">
      <div>
        <button class="btn secondary small" onclick="studioCancelWizard()">← Studio</button>
        <h2>Create Game Template${w.name ? " — " + studioEsc(w.name) : ""}</h2>
        <p class="studio-sub">Step ${studioState.step} of ${STUDIO_STEPS.length} — ${studioEsc(STUDIO_STEPS[studioState.step - 1])}${w.projectId ? " · project " + studioEsc(w.projectId) : " · draft"}</p>
      </div>
      <div class="studio-actions">
        ${w.audit ? studioBadge(w.audit.status) : studioBadge("not audited")}
      </div>
    </div>
    ${studioWizardStepRail()}
    <div class="wizard-body">${body}</div>
    ${studioState.error ? `<div class="studio-error">${studioEsc(studioState.error)}</div>` : ""}
    ${issueList}
    ${wizardNavHtml()}
  `;
}

function wizardNavHtml() {
  const step = studioState.step;
  const w = studioState.wizard;
  const back = step > 1 && step < 6
    ? `<button class="btn secondary" onclick="studioWizardPrev()">Back</button>`
    : `<span></span>`;
  let next = "";
  if (step === 1 || step === 2 || step === 3) {
    next = `<button class="btn" onclick="studioWizardNext()">Continue →</button>`;
  } else if (step === 4) {
    next = `<button class="btn" onclick="studioWizardCreate()" ${w.projectId ? "" : ""}>${w.projectId ? "Save revision and audit" : "Create project and audit"}</button>`;
  } else if (step === 5) {
    const can = w.audit && ["green", "amber"].includes(w.audit.status) && w.audit.gate && w.audit.gate.can_generate;
    next = `<button class="btn" onclick="studioWizardApprove()" ${can ? "" : "disabled"}>Approve revision</button>`;
  } else {
    next = `<button class="btn" onclick="studioShowProject('${studioEsc(w.projectId)}')">Open project</button>`;
  }
  return `<div class="wizard-nav">${back}<span class="wizard-gate">${studioState.step < 4 ? "Everything stays local until you create the project." : ""}</span>${next}</div>`;
}

function studioCancelWizard() {
  if (studioState.wizard && studioState.wizard.projectId) {
    studioShowProject(studioState.wizard.projectId);
    return;
  }
  studioState.mode = "list";
  studioState.wizard = null;
  studioLoadProjects();
}

// ---------------------------------------------------------------------------
// Step 1 - Vision
// ---------------------------------------------------------------------------

function studioWizardVisionHtml(w) {
  const f = w.features[0];
  const m = w.milestones[0];
  return `
    <div class="wizard-two">
      <div>
        <h3>Identity</h3>
        <div class="field-group"><label>Project name *</label><input value="${studioEsc(w.name)}" oninput="studioWizardSet('name', this.value)" placeholder="Outpost 7"></div>
        <div class="field-group"><label>Studio</label><input value="${studioEsc(w.studio)}" oninput="studioWizardSet('studio', this.value)"></div>
        <div class="field-group"><label>Logline *</label><input value="${studioEsc(w.logline)}" oninput="studioWizardSet('logline', this.value)" placeholder="One sentence a player would repeat."></div>
        <div class="field-group"><label>Pitch</label><textarea rows="3" oninput="studioWizardSet('pitch', this.value)">${studioEsc(w.pitch)}</textarea></div>

        <h3>Engine</h3>
        <div class="wizard-row">
          <div class="field-group"><label>Engine</label><select onchange="studioWizardSet('engine', this.value)">
            ${["unity", "godot", "unreal", "bevy"].map((e) => `<option value="${e}" ${w.engine === e ? "selected" : ""}>${e}</option>`).join("")}
          </select></div>
          <div class="field-group"><label>Exact version *</label><input value="${studioEsc(w.engineVersion)}" oninput="studioWizardSet('engineVersion', this.value)"></div>
        </div>

        <h3>Game</h3>
        <div class="wizard-row">
          <div class="field-group"><label>Genres</label><input value="${studioEsc(w.genres)}" oninput="studioWizardSet('genres', this.value)" placeholder="action_rpg, third_person"></div>
          <div class="field-group"><label>Perspective</label><select onchange="studioWizardSet('perspective', this.value)">
            ${["third_person", "first_person", "top_down", "isometric", "side_scroller", "rts", "mixed", "other"].map((p) => `<option value="${p}" ${w.perspective === p ? "selected" : ""}>${p.replace(/_/g, " ")}</option>`).join("")}
          </select></div>
        </div>
        <div class="field-group"><label>Players</label><select onchange="studioWizardSet('playersMode', this.value)">
          ${["single", "local_coop", "online_coop", "competitive", "mmo"].map((p) => `<option value="${p}" ${w.playersMode === p ? "selected" : ""}>${p.replace(/_/g, " ")}</option>`).join("")}
        </select></div>
      </div>

      <div>
        <h3>World and art</h3>
        <div class="field-group"><label>Setting *</label><input value="${studioEsc(w.setting)}" oninput="studioWizardSet('setting', this.value)" placeholder="A forest outpost at dusk"></div>
        <div class="field-group"><label>Tone</label><input value="${studioEsc(w.tone)}" oninput="studioWizardSet('tone', this.value)" placeholder="Quiet, grounded, overcast"></div>
        <div class="field-group"><label>Art direction</label><textarea rows="3" oninput="studioWizardSet('style', this.value)">${studioEsc(w.style)}</textarea></div>
        <div class="field-group"><label>Milestone target render</label><input value="${studioEsc(w.targetRender)}" oninput="studioWizardSet('targetRender', this.value)"></div>

        <h3>First playable</h3>
        <div class="field-group"><label>Feature name *</label><input value="${studioEsc(f.name)}" oninput="studioWizardFeatureSet(0, 'name', this.value)" placeholder="Player locomotion and camera"></div>
        <div class="field-group"><label>Feature design note *</label><textarea rows="2" oninput="studioWizardFeatureSet(0, 'description', this.value)">${studioEsc(f.description)}</textarea></div>
        <div class="field-group"><label>Milestone name *</label><input value="${studioEsc(m.name)}" oninput="studioWizardMilestoneSet(0, 'name', this.value)" placeholder="First playable"></div>
        <div class="field-group"><label>Milestone objective</label><textarea rows="2" oninput="studioWizardMilestoneSet(0, 'objective', this.value)">${studioEsc(m.objective)}</textarea></div>
      </div>
    </div>
    <p class="studio-hint">The AI may propose scope, but the blueprint keeps your ambition. Later steps add references, assets, features, milestones, and tests.</p>
  `;
}

// ---------------------------------------------------------------------------
// Step 2 - Direction
// ---------------------------------------------------------------------------

function studioWizardDirectionHtml(w) {
  return `
    <div class="wizard-two">
      <div>
        <h3>Style anchor</h3>
        <div class="field-group"><label>Style</label><textarea rows="4" oninput="studioWizardSet('style', this.value)" placeholder="Stylized naturalism, chunky silhouettes, soft overcast light.">${studioEsc(w.style)}</textarea></div>
        <div class="field-group"><label>Reference title</label><input value="${studioEsc(w.refTitle)}" oninput="studioWizardSet('refTitle', this.value)"></div>
        <div class="field-group"><label>Reference file</label><input value="${studioEsc(w.refPath)}" oninput="studioWizardSet('refPath', this.value)"></div>
        <label class="wizard-check">
          <input type="checkbox" ${w.refApproved ? "checked" : ""} onchange="studioWizardSet('refApproved', this.checked)">
          I approve this reference as the visual anchor (style-only; never a texture or geometry source).
        </label>
        <div class="field-group"><label>Approved by</label><input value="${studioEsc(w.approvedBy)}" oninput="studioWizardSet('approvedBy', this.value)" placeholder="Your name"></div>
        <p class="studio-hint">Nothing is approved silently. Without approval, the audit will fail AUD-004 and stay red.</p>
      </div>
      <div>
        <h3>Palette</h3>
        ${w.palette.map((p, i) => `
          <div class="wizard-row">
            <div class="field-group"><label>Name</label><input value="${studioEsc(p.name)}" oninput="studioWizardPaletteSet(${i}, 'name', this.value)"></div>
            <div class="field-group"><label>Hex</label><input value="${studioEsc(p.hex)}" oninput="studioWizardPaletteSet(${i}, 'hex', this.value)"></div>
            <div class="palette-swatch" style="background:${studioEsc(p.hex)}"></div>
          </div>`).join("")}
        <h3>Direction notes</h3>
        <p class="studio-meta">Reference images are style-only. Generated concepts must be approved before they count as a visual anchor.</p>
        <div class="studio-empty compact"><p>Concept generation and alternative directions arrive with the provider vault. This step records the chosen anchor now.</p></div>
      </div>
    </div>
  `;
}

// ---------------------------------------------------------------------------
// Step 3 - Casting
// ---------------------------------------------------------------------------

function studioAssetType(category) {
  return ({
    "3d": "model", "texture": "texture", "audio": "audio", "sfx": "audio",
    "music": "music", "interface": "ui", "animation": "animation",
    "2d": "texture", "fx": "vfx", "rigging": "animation"
  })[category] || "other";
}

function studioWizardCastingHtml(w) {
  const results = (w.searchResults || []).map((a) => {
    const id = "dex-" + a.id;
    const already = w.selected.some((s) => s.key === id);
    return `<div class="cast-row">
      <div class="cast-main">
        <strong>${studioEsc(a.file_name || a.rel_path)}</strong>
        <span class="studio-meta">${studioEsc(a.pack_name || a.source || "DEX")} · ${studioEsc(a.category || "other")} · ${studioEsc(a.license || "licence unset")}</span>
      </div>
      <button class="btn small ${already ? "secondary" : ""}" ${already ? "disabled" : ""} onclick="studioWizardAddAsset(${a.id})">${already ? "Added" : "Add"}</button>
    </div>`;
  }).join("");

  const selected = w.selected.length ? w.selected.map((a) => `
    <div class="cast-row selected">
      <div class="cast-main"><strong>${studioEsc(a.name)}</strong><span class="studio-meta">${studioEsc(a.type)} · ${studioEsc(a.licence_id)}</span></div>
      <button class="btn small secondary" onclick="studioWizardRemoveAsset('${studioEsc(a.key)}')">Remove</button>
    </div>`).join("") : `<p class="studio-meta">No assets selected yet. Cast at least one DEX asset or add a custom authored asset.</p>`;

  const gaps = w.gaps.length ? w.gaps.map((g) => `
    <div class="cast-row gap">
      <div class="cast-main"><strong>${studioEsc(g.id)}</strong><span class="studio-meta">${studioEsc(g.description)} · ${studioEsc(g.resolution)}</span></div>
      <button class="btn small secondary" onclick="studioWizardRemoveGap('${studioEsc(g.id)}')">Remove</button>
    </div>`).join("") : `<p class="studio-meta">No gaps recorded.</p>`;

  return `
    <div class="wizard-two">
      <div>
        <h3>Cast from DEX</h3>
        <div class="wizard-search">
          <input id="wizAssetSearch" value="${studioEsc(w.searchQuery)}" placeholder="Search models, textures, audio…" onkeydown="if(event.key==='Enter'){studioWizardSearchAssets();}">
          <button class="btn small" onclick="studioWizardSearchAssets()">Search</button>
        </div>
        <div class="cast-results">${results || `<p class="studio-meta">Search the catalog to add assets.</p>`}</div>

        <h3>Custom authored asset</h3>
        <div class="wizard-row">
          <div class="field-group"><label>Name</label><input id="wizCustomName" placeholder="Outpost crate"></div>
          <div class="field-group"><label>Type</label><select id="wizCustomType">
            ${["model", "texture", "material", "audio", "music", "ui", "vfx", "animation", "font", "data", "other"].map((t) => `<option>${t}</option>`).join("")}
          </select></div>
        </div>
        <div class="field-group"><label>Path</label><input id="wizCustomPath" placeholder="Assets/MyGame/crate.fbx"></div>
        <button class="btn secondary small" onclick="studioWizardAddCustomAsset()">Add authored asset</button>
      </div>

      <div>
        <h3>Selected (${w.selected.length})</h3>
        ${selected}
        <h3>Gaps</h3>
        ${gaps}
        <div class="wizard-search">
          <input id="wizGapDesc" placeholder="Missing asset or decision…">
          <button class="btn secondary small" onclick="studioWizardAddGap()">Add gap</button>
        </div>
        <p class="studio-hint">Selected assets are not approved automatically. Approval happens in the generated-asset review queue in a later slice.</p>
      </div>
    </div>
  `;
}

async function studioWizardSearchAssets() {
  const input = document.getElementById("wizAssetSearch");
  const q = input ? input.value.trim() : "";
  studioState.wizard.searchQuery = q;
  try {
    const data = await studioFetch(`/api/assets?search=${encodeURIComponent(q)}&limit=24`);
    studioState.wizard.searchResults = data.assets || [];
    studioWizardRender();
  } catch (err) {
    toast("Asset search failed: " + err.message);
  }
}

function studioWizardAddAsset(assetId) {
  const w = studioState.wizard;
  const asset = (w.searchResults || []).find((a) => String(a.id) === String(assetId));
  if (!asset) return;
  const key = "dex-" + asset.id;
  if (w.selected.some((s) => s.key === key)) return;
  w.selected.push({
    key,
    id: "AST-dex-" + asset.id,
    name: asset.file_name || asset.rel_path || ("Asset " + asset.id),
    type: studioAssetType(asset.category),
    source: "dex",
    dex: { pack_id: asset.pack_name || asset.source || "DEX", member_path: asset.rel_path || "", asset_id: String(asset.id) },
    licence_id: "LIC-dex",
    licence_name: asset.license || "DEX asset licence",
    path: asset.rel_path || "",
    engine_import: {
      scale: 1, units: "m", forward: "+z", up: "+y", pivot: "base",
      collision: "none", lods: 0, materials: 1, texture_max: 2048,
      compression: "none", import_preset: "unity-default"
    }
  });
  studioWizardRender();
}

function studioWizardRemoveAsset(key) {
  const w = studioState.wizard;
  w.selected = w.selected.filter((a) => a.key !== key);
  studioWizardRender();
}

function studioWizardAddCustomAsset() {
  const nameEl = document.getElementById("wizCustomName");
  const typeEl = document.getElementById("wizCustomType");
  const pathEl = document.getElementById("wizCustomPath");
  const name = nameEl ? nameEl.value.trim() : "";
  if (!name) { toast("Give the custom asset a name"); return; }
  const w = studioState.wizard;
  const n = w.customAssets.length + 1;
  const asset = {
    key: "authored-" + n,
    id: "AST-authored-" + n,
    name,
    type: typeEl ? typeEl.value : "other",
    source: "authored",
    path: pathEl ? pathEl.value.trim() : "",
    licence_id: "LIC-authored",
    licence_name: "Authored asset licence",
    engine_import: {
      scale: 1, units: "m", forward: "+z", up: "+y", pivot: "base",
      collision: "none", lods: 0, materials: 1, texture_max: 2048,
      compression: "none", import_preset: "unity-default"
    }
  };
  w.customAssets.push(asset);
  w.selected.push(asset);
  studioWizardRender();
}

function studioWizardAddGap() {
  const el = document.getElementById("wizGapDesc");
  const description = el ? el.value.trim() : "";
  if (!description) { toast("Describe the gap first"); return; }
  const w = studioState.wizard;
  w.gaps.push({ id: "GAP-" + String(w.gaps.length + 1).padStart(3, "0"), description, resolution: "search" });
  studioWizardRender();
}

function studioWizardRemoveGap(id) {
  const w = studioState.wizard;
  w.gaps = w.gaps.filter((g) => g.id !== id);
  studioWizardRender();
}

// ---------------------------------------------------------------------------
// Step 4 - Plan
// ---------------------------------------------------------------------------

function studioWizardPlanHtml(w) {
  const features = w.features.map((f, i) => `
    <div class="plan-row">
      <div class="plan-id">${studioEsc(f.id)}</div>
      <div class="field-group"><label>Name</label><input value="${studioEsc(f.name)}" oninput="studioWizardFeatureSet(${i}, 'name', this.value)"></div>
      <div class="field-group"><label>Owner</label><input value="${studioEsc(f.owner)}" oninput="studioWizardFeatureSet(${i}, 'owner', this.value)"></div>
      <div class="field-group"><label>Priority</label><select onchange="studioWizardFeatureSet(${i}, 'priority', this.value)">
        ${["must", "should", "could"].map((p) => `<option ${f.priority === p ? "selected" : ""}>${p}</option>`).join("")}
      </select></div>
      <button class="btn small secondary" onclick="studioWizardRemoveFeature(${i})">Remove</button>
    </div>`).join("");

  const milestones = w.milestones.map((m, i) => `
    <div class="plan-row">
      <div class="plan-id">${studioEsc(m.id)}</div>
      <div class="field-group"><label>Name</label><input value="${studioEsc(m.name)}" oninput="studioWizardMilestoneSet(${i}, 'name', this.value)"></div>
      <div class="field-group"><label>Objective</label><input value="${studioEsc(m.objective)}" oninput="studioWizardMilestoneSet(${i}, 'objective', this.value)"></div>
      <button class="btn small secondary" onclick="studioWizardRemoveMilestone(${i})">Remove</button>
    </div>`).join("");

  const tests = w.tests.map((t, i) => `
    <div class="plan-row">
      <div class="plan-id">${studioEsc(t.id)}</div>
      <div class="field-group"><label>Name</label><input value="${studioEsc(t.name)}" oninput="studioWizardTestSet(${i}, 'name', this.value)"></div>
      <div class="field-group"><label>Type</label><select onchange="studioWizardTestSet(${i}, 'type', this.value)">
        ${["play", "unit", "integration", "visual", "build", "release_gate", "manual"].map((x) => `<option ${t.type === x ? "selected" : ""}>${x}</option>`).join("")}
      </select></div>
      <div class="field-group"><label>Expected</label><input value="${studioEsc(t.expected)}" oninput="studioWizardTestSet(${i}, 'expected', this.value)"></div>
      <button class="btn small secondary" onclick="studioWizardRemoveTest(${i})">Remove</button>
    </div>`).join("");

  return `
    <div class="wizard-two">
      <div>
        <h3>Features</h3>
        ${features}
        <button class="btn secondary small" onclick="studioWizardAddFeature()">+ Add feature</button>
        <h3>Milestones</h3>
        ${milestones}
        <button class="btn secondary small" onclick="studioWizardAddMilestone()">+ Add milestone</button>
      </div>
      <div>
        <h3>Acceptance tests</h3>
        ${tests}
        <button class="btn secondary small" onclick="studioWizardAddTest()">+ Add test</button>

        <h3>Budget</h3>
        <div class="wizard-row">
          <div class="field-group"><label>Soft cap (USD)</label><input type="number" min="0" value="${studioEsc(w.budgetSoft)}" oninput="studioWizardSet('budgetSoft', Number(this.value))"></div>
          <div class="field-group"><label>Hard cap (USD)</label><input type="number" min="0" value="${studioEsc(w.budgetHard)}" oninput="studioWizardSet('budgetHard', Number(this.value))"></div>
        </div>
        <label class="wizard-check"><input type="checkbox" ${w.paidJobs ? "checked" : ""} onchange="studioWizardSet('paidJobs', this.checked)"> Allow paid provider jobs (hard cap must be greater than zero)</label>

        <h3>Providers</h3>
        <p class="studio-meta">NVIDIA free preview + local audio. Paid routes stay disabled unless you set caps and enable paid jobs.</p>
        <div class="provider-list">${Object.keys(STUDIO_PROVIDER_ROLES).map((r) => `<span>${studioEsc(r)}</span>`).join("")}</div>

        <h3>Validation</h3>
        <p class="studio-meta">Creating the project validates all three layers and runs the completeness audit. A red audit keeps generation blocked.</p>
      </div>
    </div>
  `;
}

function studioWizardTestSet(index, key, value) {
  const t = studioState.wizard && studioState.wizard.tests[index];
  if (t) t[key] = value;
}

function studioWizardAddFeature() {
  const w = studioState.wizard;
  const n = w.features.length + 1;
  w.features.push({
    id: "F-" + String(n).padStart(3, "0"),
    name: "New feature",
    description: "Describe the player-facing behaviour.",
    design_note: "Add implementation notes and acceptance criteria.",
    owner: "Gameplay",
    priority: "should",
    asset_ids: [],
    reference_ids: ["REF-001"],
    level_ids: ["LVL-main"]
  });
  studioWizardRender();
}

function studioWizardRemoveFeature(index) {
  const w = studioState.wizard;
  if (w.features.length <= 1) { toast("Keep at least one feature"); return; }
  w.features.splice(index, 1);
  studioWizardRender();
}

function studioWizardAddMilestone() {
  const w = studioState.wizard;
  const n = w.milestones.length + 1;
  w.milestones.push({ id: "M-" + String(n).padStart(2, "0"), name: "New milestone", objective: "", order: n, target_render: w.targetRender });
  studioWizardRender();
}

function studioWizardRemoveMilestone(index) {
  const w = studioState.wizard;
  if (w.milestones.length <= 1) { toast("Keep at least one milestone"); return; }
  w.milestones.splice(index, 1);
  studioWizardRender();
}

function studioWizardAddTest() {
  const w = studioState.wizard;
  const n = w.tests.length + 1;
  w.tests.push({ id: "T-" + String(n).padStart(3, "0"), name: "New acceptance test", type: "play", expected: "Describe the observable result.", status: "planned" });
  studioWizardRender();
}

function studioWizardRemoveTest(index) {
  const w = studioState.wizard;
  if (w.tests.length <= 1) { toast("Keep at least one test"); return; }
  w.tests.splice(index, 1);
  studioWizardRender();
}

// ---------------------------------------------------------------------------
// Step 5 - Audit
// ---------------------------------------------------------------------------

function studioWizardAuditHtml(w) {
  const audit = w.audit;
  if (!audit) {
    return `<div class="studio-empty"><h3>No audit yet</h3><p>Go back to Plan and create the project to run the completeness audit.</p></div>`;
  }
  const checks = (audit.checks || []).map((c) => `
    <div class="check-row check-${studioEsc(c.status)}">
      <span class="check-id">${studioEsc(c.id)}</span>
      <span class="check-title">${studioEsc(c.title)}</span>
      <span class="check-status">${studioEsc(c.status)}</span>
      ${c.message ? `<span class="check-message">${studioEsc(c.message)}</span>` : ""}
      ${c.remediation ? `<span class="check-remediation">${studioEsc(c.remediation)}</span>` : ""}
    </div>`).join("");
  const gapRows = (audit.accepted_gaps || []).map((g) => `
    <div class="cast-row gap"><div class="cast-main"><strong>${studioEsc(g.id)}</strong><span class="studio-meta">${studioEsc(g.description)} · review ${studioEsc(g.review_date)}</span></div></div>`).join("");
  const can = ["green", "amber"].includes(audit.status) && audit.gate && audit.gate.can_generate;
  return `
    <div class="studio-stats">
      <div><strong>${studioEsc(audit.summary.passed)}</strong><span>pass</span></div>
      <div><strong>${studioEsc(audit.summary.failed)}</strong><span>fail</span></div>
      <div><strong>${studioEsc(audit.summary.accepted)}</strong><span>accepted</span></div>
      <div><strong>${studioEsc(audit.summary.not_applicable)}</strong><span>n/a</span></div>
    </div>
    ${audit.status === "red" ? `<div class="studio-error">Red audit: generation is blocked. Fix the failing checks, or return to Plan and re-run after changes. Accepted gaps are not available in this slice.</div>` : ""}
    ${audit.status === "amber" ? `<div class="studio-warn">Amber audit: approved with named accepted gaps.</div>` : ""}
    ${gapRows}
    <div class="check-list">${checks}</div>
    ${can ? `
      <h3 class="studio-section-title">Approval contract</h3>
      <div class="field-group"><label>Approved by</label><input value="${studioEsc(w.approvedBy)}" oninput="studioWizardSet('approvedBy', this.value)"></div>
      <p class="studio-meta">Approving makes revision ${studioEsc(w.revision)} immutable and starts the build contract.</p>`
    : `<p class="studio-hint">Return to Plan, fix the findings, and create a new revision to audit again.</p>`}
  `;
}

async function studioWizardCreate() {
  const w = studioState.wizard;
  studioState.error = "";
  studioState.report = null;
  try {
    const blueprint = studioBuildBlueprint();
    let project;
    if (w.projectId) {
      project = await studioFetch(`/api/projects/${encodeURIComponent(w.projectId)}/revisions`, {
        method: "POST", body: JSON.stringify({ blueprint })
      });
      w.revision = project.revision;
    } else {
      project = await studioFetch("/api/projects", {
        method: "POST", body: JSON.stringify({ name: w.name.trim() || "Untitled game", blueprint })
      });
      w.projectId = project.id;
      w.revision = project.revision;
    }
    const audit = await studioFetch(`/api/projects/${encodeURIComponent(w.projectId)}/revisions/${w.revision}/audits`, {
      method: "POST", body: JSON.stringify({})
    });
    w.audit = audit;
    studioState.step = 5;
    studioState.maxStep = Math.max(studioState.maxStep, 5);
    studioWizardRender();
  } catch (err) {
    studioState.error = err.message || "Could not create the project.";
    if (err.data && err.data.detail && err.data.detail.report) {
      studioState.report = err.data.detail.report;
    }
    studioWizardRender();
  }
}

async function studioWizardApprove() {
  const w = studioState.wizard;
  if (!w.projectId || !w.revision) return;
  if (!w.approvedBy || !w.approvedBy.trim()) { toast("Enter the approver's name"); return; }
  try {
    await studioFetch(`/api/projects/${encodeURIComponent(w.projectId)}/revisions/${w.revision}/approve`, {
      method: "POST", body: JSON.stringify({ approved_by: w.approvedBy.trim() })
    });
    studioState.step = 6;
    studioState.maxStep = Math.max(studioState.maxStep, 6);
    studioWizardRender();
  } catch (err) {
    studioState.error = err.message || "Approval failed.";
    studioWizardRender();
  }
}

// ---------------------------------------------------------------------------
// Step 6 - Done
// ---------------------------------------------------------------------------

function studioWizardDoneHtml(w) {
  return `
    <div class="studio-done">
      <div class="done-mark">✓</div>
      <h3>${studioEsc(w.name)} is approved</h3>
      <p>Revision ${studioEsc(w.revision)} is now the build contract. The next slice installs the harness and starts the first milestone.</p>
      <div class="studio-stats">
        <div><strong>${studioEsc((w.features || []).length)}</strong><span>features</span></div>
        <div><strong>${studioEsc((w.selected || []).length)}</strong><span>cast assets</span></div>
        <div><strong>${studioEsc((w.tests || []).length)}</strong><span>tests</span></div>
        <div><strong>${studioEsc(w.audit ? w.audit.status : "—")}</strong><span>audit</span></div>
      </div>
      <div class="studio-actions">
        <button class="btn" onclick="studioShowProject('${studioEsc(w.projectId)}')">Open project HQ</button>
        <button class="btn secondary" onclick="studioStartWizard()">Create another project</button>
      </div>
    </div>
  `;
}

// ---------------------------------------------------------------------------
// Wizard navigation + blueprint builder
// ---------------------------------------------------------------------------

function studioWizardNext() {
  const w = studioState.wizard;
  studioState.error = "";
  if (studioState.step === 1) {
    if (!w.name.trim() || !w.logline.trim() || !w.setting.trim()) {
      studioState.error = "Project name, logline, and setting are required.";
      studioWizardRender(); return;
    }
    if (!w.engineVersion.trim()) {
      studioState.error = "Pin an exact engine version; 'latest' is not a version.";
      studioWizardRender(); return;
    }
    if (!w.genres.split(",").map((g) => g.trim()).filter(Boolean).length) {
      studioState.error = "Add at least one genre.";
      studioWizardRender(); return;
    }
    if (!w.features[0].name.trim()) {
      studioState.error = "Give the first feature a name.";
      studioWizardRender(); return;
    }
    if (!w.milestones[0].name.trim()) {
      studioState.error = "Give the first milestone a name.";
      studioWizardRender(); return;
    }
  }
  if (studioState.step === 2) {
    if (!w.style.trim()) {
      studioState.error = "Describe the art direction before continuing.";
      studioWizardRender(); return;
    }
    if (!w.refPath.trim()) {
      studioState.error = "Add a reference file path (it may be a planned path).";
      studioWizardRender(); return;
    }
  }
  if (studioState.step === 3 && !w.selected.length) {
    studioState.error = "Cast at least one DEX asset or add a custom authored asset.";
    studioWizardRender(); return;
  }
  studioState.step += 1;
  studioState.maxStep = Math.max(studioState.maxStep, studioState.step);
  studioWizardRender();
}

function studioWizardPrev() {
  if (studioState.step > 1) {
    studioState.step -= 1;
    studioState.error = "";
    studioState.report = null;
    studioWizardRender();
  }
}

function studioBuildBlueprint() {
  const w = studioState.wizard;
  if (!w) throw new Error("No wizard draft. Start a session first.");
  const now = studioIsoNow();
  // Guided-create drafts may not have every wizard field; provide sane
  // defaults so building a blueprint never throws on a partial draft.
  w.features = w.features || [{
    id: "F-001", name: (w.name || "Untitled game") + " core feature",
    description: "", design_note: "", owner: "Gameplay", priority: "must",
    asset_ids: [], reference_ids: ["REF-001"], level_ids: ["LVL-main"]
  }];
  w.selected = w.selected || [];
  w.milestones = w.milestones || [{
    id: "M-01", name: "", objective: "", order: 1,
    target_render: w.targetRender || "docs/concepts/ART-001-target.png"
  }];
  w.tests = w.tests || [
    { id: "T-001", name: "Core acceptance", type: "play", expected: "Core loop works", status: "planned" },
    { id: "T-002", name: "Release gate", type: "release_gate", expected: "No raw AI geometry, untextured primitives, or placeholders", status: "planned" }
  ];
  w.gaps = w.gaps || [];
  w.name = w.name || "";
  w.studio = w.studio || "Studio Owner";
  w.logline = w.logline || "";
  w.pitch = w.pitch || "";
  w.engine = w.engine || "unity";
  w.engineVersion = w.engineVersion || "6000.0.32f1";
  w.targetRender = w.targetRender || "docs/concepts/ART-001-target.png";
  w.refApproved = w.refApproved || false;
  w.approvedBy = w.approvedBy || "Studio Owner";
  w.paidJobs = w.paidJobs || false;
  w.budgetHard = w.budgetHard || 0;
  w.budgetSoft = w.budgetSoft || 0;
  const featureIds = w.features.map((f) => f.id);
  const selectedIds = w.selected.map((a) => a.id);
  const refId = "REF-001";
  const primaryMilestoneId = (w.milestones[0] && w.milestones[0].id) || "M-01";
  const primaryTest = (w.tests.find((t) => t.type !== "release_gate") || w.tests[0] || { id: "T-001" }).id;

  const features = w.features.map((f, i) => ({
    id: f.id,
    name: f.name.trim(),
    description: f.description.trim() || f.name.trim(),
    design_note: f.design_note.trim() || f.description.trim() || f.name.trim(),
    owner: f.owner.trim() || "Gameplay",
    priority: f.priority || "must",
    status: "planned",
    milestone_id: primaryMilestoneId,
    acceptance_test_ids: [primaryTest],
    asset_ids: i === 0 ? selectedIds : [],
    reference_ids: [refId],
    level_ids: ["LVL-main"]
  }));

  let gapSeq = 1;
  const nextGapId = () => "GAP-" + String(gapSeq++).padStart(3, "0");
  const autoGaps = [];
  features.forEach((f, i) => {
    if (i > 0 && !f.asset_ids.length) {
      autoGaps.push({
        id: nextGapId(),
        description: "Cast assets for " + f.name,
        feature_id: f.id,
        level_id: "LVL-main",
        resolution: "search"
      });
    }
  });

  const manualGaps = w.gaps.map((g) => ({
    id: nextGapId(),
    description: g.description,
    feature_id: features[0].id,
    level_id: "LVL-main",
    resolution: g.resolution || "search"
  }));

  const licencesMap = {
    "LIC-dex": {
      id: "LIC-dex", name: "DEX asset licence", redistribution: true,
      commercial_use: true, attribution_required: true,
      notes: "Recorded from the DEX catalog; confirm per asset before release."
    },
    "LIC-authored": {
      id: "LIC-authored", name: "Authored asset licence", redistribution: true,
      commercial_use: true, attribution_required: false
    },
    "LIC-generated": {
      id: "LIC-generated", name: "Generated asset licence", redistribution: true,
      commercial_use: true, attribution_required: false,
      notes: "Wizard default. Confirm provider terms before release."
    },
    "LIC-nvidia-preview": {
      id: "LIC-nvidia-preview", name: "NVIDIA preview model terms (example)",
      redistribution: true, commercial_use: true, attribution_required: false,
      notes: "Example only. Re-check provider terms at generation time."
    }
  };

  const selected = w.selected.map((a) => {
    const base = {
      id: a.id,
      name: a.name,
      type: a.type,
      source: a.source,
      licence_id: a.licence_id,
      engine_import: a.engine_import,
      status: "selected",
      placeholder: false,
      milestone_id: primaryMilestoneId,
      feature_ids: [features[0].id],
      preview_path: ""
    };
    if (a.source === "dex") base.dex = a.dex;
    if (a.source !== "dex") base.path = a.path || "";
    return base;
  });

  const routes = studioState.providerRoutes || {};
  const roleSources = Object.keys(routes).length ? routes : STUDIO_PROVIDER_ROLES;
  const providers = {};
  Object.keys(roleSources).forEach((role) => {
    if (!STUDIO_BLUEPRINT_PROVIDER_ROLES.includes(role)) return;
    const spec = roleSources[role] || {};
    if (!spec.provider) return;
    // A paid route is only usable when the project allows paid jobs; the
    // blueprint audit rejects paid routes on unpaid projects.
    const mode = spec.mode === "paid" && w.paidJobs ? "paid" : "free_preview";
    providers[role] = {
      provider: spec.provider, model: spec.model || "", mode,
      approved: true, capabilities: spec.capabilities || []
    };
  });

  const hard = Number(w.budgetHard) || 0;
  const soft = Number(w.budgetSoft) || 0;
  const categoryCaps = {};
  ["text", "image", "model3d", "audio", "code"].forEach((name) => {
    categoryCaps[name] = { soft_cap: w.paidJobs ? soft : 0, hard_cap: w.paidJobs ? hard : 0 };
  });

  const milestone = (m, i) => ({
    id: m.id,
    name: m.name.trim() || "Milestone " + (i + 1),
    order: i + 1,
    objective: m.objective.trim() || "Deliver " + (m.name.trim() || "the milestone") + ".",
    status: "planned",
    target_render: m.target_render || w.targetRender,
    definition_of_done: [
      "Core loop implemented and verified",
      "Target-versus-current report captured",
      "Acceptance tests pass or gaps are recorded"
    ],
    feature_ids: featureIds,
    acceptance_test_ids: w.tests.map((t) => t.id),
    report_path: `reports/milestones/${m.id}/REPORT.html`
  });

  const approvedConcepts = w.refApproved ? [{
    reference_id: refId,
    approved_by: w.approvedBy || "Studio Owner",
    approved_at: now
  }] : [];

  return {
    schema: "cinti-dex.game-blueprint/1",
    revision: 1,
    parent_revision: null,
    status: "draft",
    created_at: now,
    updated_at: now,
    approved_at: null,
    approved_by: null,
    ownership: {
      identity: w.studio || "Studio Owner",
      engine: "Technical Director",
      game: "Game Designer",
      art: "Art Director",
      assets: "Technical Artist",
      production: "Producer",
      custom: "Studio Owner",
      generated_assets: "Technical Artist",
      releases: "Producer",
      reports: "Producer"
    },
    identity: {
      name: w.name.trim(),
      studio: w.studio.trim(),
      logline: w.logline.trim(),
      pitch: w.pitch.trim(),
      pillars: [
        { id: "P-01", title: "Readable core loop", description: "The first playable proves the loop without hiding behind placeholders." },
        { id: "P-02", title: "Authored world", description: "No raw AI geometry or untextured primitives in a release build." },
        { id: "P-03", title: "Honest production", description: "Target, current build, placeholders, spend, and gaps stay visible." }
      ]
    },
    engine: {
      name: w.engine,
      version: w.engineVersion.trim(),
      render_pipeline: ({ unity: "URP", godot: "GL Compatibility", unreal: "Deferred", bevy: "PBR" })[w.engine] || "default",
      language: ({ unity: "C#", unreal: "C++", godot: "GDScript", bevy: "Rust" })[w.engine] || "unknown",
      server_stack: w.playersMode === "mmo" ? "spacetimedb" : "none",
      adapter_version: "0.1.0",
      toolchain: Object.assign(
        { blender: "4.3.2", python: "3.12.7" },
        w.engine === "unity" ? { unity: w.engineVersion.trim(), dotnet: "8.0.404" } : {},
        w.engine === "unreal" ? { unreal: w.engineVersion.trim() } : {},
        w.engine === "godot" ? { godot: w.engineVersion.trim() } : {},
        w.engine === "bevy" ? { rust: w.engineVersion.trim(), cargo: w.engineVersion.trim() } : {}
      )
    },
    game: {
      genres: w.genres.split(",").map((g) => g.trim()).filter(Boolean),
      perspective: w.perspective,
      players: { mode: w.playersMode, scale: "1 player", min_players: 1, max_players: 1 },
      loops: [{ id: "L-01", name: "Core loop", description: w.features[0].description.trim() || "Prove the first playable loop.", core: true }],
      features,
      content_matrix: [{ area: w.setting.trim(), content_type: "First playable", target_count: 1, notes: "One narrow slice that exercises the whole chain." }],
      world: {
        setting: w.setting.trim(),
        tone: w.tone.trim(),
        biomes: [],
        levels: [{
          id: "LVL-main",
          name: w.setting.trim() || "Main level",
          kind: "outdoor",
          brief: "The first playable space. Keep it small and readable; every asset must be cast or explicitly gapped.",
          feature_ids: featureIds,
          asset_ids: selectedIds,
          milestone_id: primaryMilestoneId,
          target_render: w.targetRender
        }]
      },
      economy: { currencies: [], sinks: [], sources: [], progression: "No economy in the first playable." },
      ui: { screens: [], hud: [], style_target_ref: refId },
      audio: { music: [], sfx: [], vo: [], mix_notes: "" }
    },
    art: {
      style: w.style.trim(),
      targets: [],
      palette: w.palette.filter((p) => /^#[0-9A-Fa-f]{6}$/.test(p.hex)).map((p) => ({ name: p.name, hex: p.hex })),
      references: [{
        id: refId,
        title: w.refTitle.trim() || "Style board",
        path: w.refPath.trim(),
        kind: "concept",
        source: "Wizard intake",
        rights_note: "Style-only reference; never used as a texture or geometry source.",
        usage: "style_only",
        used_for: "Art direction"
      }],
      approved_concepts: approvedConcepts
    },
    assets: {
      selected,
      generated: [],
      gaps: autoGaps.concat(manualGaps),
      licences: Object.values(licencesMap)
    },
    production: {
      milestones: w.milestones.map(milestone),
      budget: {
        currency: "USD",
        paid_jobs_enabled: !!w.paidJobs,
        project: { soft_cap: soft, hard_cap: hard },
        categories: categoryCaps,
        alert_threshold_pct: 80,
        ledger_path: "COSTS.md",
        notes: "Free preview by default. Paid jobs require positive hard caps."
      },
      providers: { roles: providers },
      risks: [{
        id: "R-001",
        title: "Preview model availability",
        likelihood: "medium",
        impact: "medium",
        mitigation: "Local fallbacks and a re-test when a preview model changes.",
        owner: "Technical Director",
        status: "open"
      }],
      decisions: [{
        id: "DEC-001",
        title: "Engine choice",
        decision: `${w.engine} ${w.engineVersion}`,
        rationale: "Chosen in the vision intake.",
        status: "decided",
        date: new Date().toISOString().slice(0, 10),
        owner: w.studio || "Studio Owner"
      }],
      tests: w.tests.map((t) => ({
        id: t.id,
        name: t.name,
        type: t.type,
        expected: t.expected,
        status: "planned"
      })),
      completeness: { audit_id: null, status: "not_run", accepted_gap_ids: [] }
    },
    custom: {
      tools: [],
      user_requirements: [{
        requirement: "Blender is the mandatory normalisation hub for generated or imported 3D assets.",
        captured_from: "Wizard intake",
        decision_id: "DEC-001",
        status: "captured"
      }],
      pipeline_notes: [
        "Generated assets start as source-only and never enter a release directly.",
        "Reference images are style-only; they are never textures or geometry."
      ]
    }
  };
}

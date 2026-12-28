/*
 * Cinti DEX - Studio guided create: the create choice, guided chat,
 * decisions, capability overrides, plan/build/checkpoint actions, and the
 * hand-off to the classic wizard.
 *
 * Loaded after studio.js; function declarations only, like the other
 * Studio panel scripts.
 */

// ---------------------------------------------------------------------------
// ---------------------------------------------------------------------------
// Guided create
// ---------------------------------------------------------------------------

function studioShowCreateChoice() {
  studioState.mode = "create-choice";
  studioCreateChoiceRender();
}

function studioCreateChoiceRender() {
  const root = studioRoot();
  if (!root) return;
  root.innerHTML = `
    <div class="studio-head">
      <div>
        <button class="btn secondary small" onclick="studioLoadProjects()">← All games</button>
        <h2>New project by hand</h2>
        <p class="studio-sub">The chat does all of this for you. These are the old screens, for people who want to fill in every field themselves.</p>
      </div>
    </div>
    <div class="studio-grid">
      <article class="studio-card">
        <h3>Fill in the form</h3>
        <p class="studio-meta">Seven pages with every field of a project, one after the other.</p>
        <div class="studio-actions"><button class="btn secondary" onclick="studioStartWizard()">Open the form</button></div>
      </article>
      <article class="studio-card">
        <h3>The old chat</h3>
        <p class="studio-meta">The first version of the chat, with its technical panels next to it.</p>
        <div class="studio-actions"><button class="btn secondary" onclick="studioStartGuided()">Open the old chat</button></div>
      </article>
    </div>`;
}

async function studioStartGuided() {
  studioState.mode = "guided";
  const root = studioRoot();
  if (root) root.innerHTML = `<div class="studio-loading">Starting guided session…</div>`;
  try {
    const [data, models] = await Promise.all([
      studioFetch("/api/guided/sessions", { method: "POST", body: JSON.stringify({}) }),
      studioFetch("/api/guided/models").catch(() => ({ models: [] }))
    ]);
    studioState.guided = data.session;
    studioState.guidedSummary = data.summary;
    studioState.guidedModels = models.models || [];
    studioState.guidedProject = null;
    studioGuidedRender();
  } catch (err) {
    studioState.mode = "list";
    studioLoadProjects();
    toast("Could not start guided create: " + err.message);
  }
}

function studioGuidedDecisionButtons(message, index, messages) {
  if (!message.options || !message.options.length) return "";
  if (studioState.guided && studioState.guided.status === "created") return "";
  const answered = messages.slice(index + 1).some((item) => item.role === "user");
  if (answered) return "";
  const decision = message.decision_id || "choice";
  if (decision === "shelf") return "";
  return `<div class="guided-options">${message.options.map((option) =>
    `<button class="btn secondary small" onclick="studioGuidedDecision('${studioEsc(decision)}','${studioEsc(option)}')">${studioEsc(option)}</button>`).join("")}</div>`;
}

function studioGuidedRender() {
  const root = studioRoot();
  const session = studioState.guided;
  if (!root) return;
  if (!session) { studioStartGuided(); return; }
  const summary = studioState.guidedSummary || {};
  const messages = session.messages || [];
  const messageHtml = messages.map((message, index) => {
    const cls = message.role === "user" ? "user" :
      (message.kind === "result" ? "result" :
       (message.kind === "notice" ? "notice" :
        (message.kind === "plan" ? "plan" :
         (message.kind === "build" ? "build" :
          (message.kind === "shelf" ? "shelf" : "assistant")))));
    const payload = message.payload || {};
    const meta = payload.usage
      ? `<div class="guided-msg-meta">${studioEsc(payload.provider || "")} / ${studioEsc(payload.model || "")} · ${studioEsc(payload.usage.total_tokens || 0)} tokens · $${studioEsc(Number(payload.cost_usd || 0).toFixed(4))}${payload.repair_attempted ? " · repaired" : ""}</div>`
      : "";
    if (message.kind === "shelf") {
      return `<div class="guided-msg ${cls}">${studioEsc(message.text)}${studioGuidedShelfCard(session, message, index, messages)}</div>`;
    }
    return `<div class="guided-msg ${cls}">${studioEsc(message.text)}${meta}${studioGuidedDecisionButtons(message, index, messages)}</div>`;
  }).join("");
  const draft = session.draft || {};
  const features = (draft.features || []).map((feature) =>
    `<div class="guided-feature">${studioEsc(feature.name || "Untitled feature")}</div>`).join("");
  const created = session.status === "created" && session.project_id;
  const audit = messages.slice().reverse().find((message) =>
    message.kind === "result" && message.payload)?.payload || null;
  const missing = created
    ? `<p class="studio-meta">Project created; the audit result is in the chat.</p>`
    : ((summary.missing || []).length
      ? `<p class="guided-missing">Still needed: ${studioEsc((summary.missing || []).join(", "))}</p>`
      : `<p class="studio-meta">Draft is ready for the audit path.</p>`);
  const blockers = (summary.blockers || []).length
    ? `<p class="guided-missing">Blockers: ${studioEsc((summary.blockers || []).join("; "))}</p>`
    : "";
  const usage = summary.usage || {};
  const usageText = `${studioEsc(usage.total_tokens || 0)} tokens · $${studioEsc(Number(summary.cost_usd || 0).toFixed(4))}` +
    (summary.fallback_count ? ` · ${studioEsc(summary.fallback_count)} fallback(s)` : "");
  const plan = session.plan || null;
  const planCaps = (plan && plan.capability_plan && plan.capability_plan.capabilities) || [];
  const planGapRows = (plan && plan.gaps) || [];
  const capOverride = studioGuidedCapOverride(session);
  const capChecked = (id) => capOverride == null
    ? (planCaps.some((row) => row.id === id) || planGapRows.some((gap) => gap.capability_id === id))
    : capOverride.includes(id);
  const capBox = (id) => `<label class="guided-cap-check"><input type="checkbox" ${capChecked(id) ? "checked" : ""} onchange="studioGuidedToggleCapability('${studioEsc(id)}', this.checked)"></label>`;
  const planRows = planCaps.map((row) => `<div class="guided-feature">
    ${capBox(row.id)} <strong>${studioEsc(row.id)}</strong> ${studioBadge(row.status)}
    <span class="studio-meta">${studioEsc(row.build_from || row.module_name || "no module")}${row.licence ? " · " + studioEsc(row.licence) : ""}</span>
  </div>`).join("");
  const planGaps = planGapRows.map((gap) => `<div class="guided-feature">
    ${capBox(gap.capability_id)} <strong>${studioEsc(gap.capability_id)}</strong> <span class="guided-missing">${studioEsc(gap.reason)}</span>
    <br><span class="studio-meta">${studioEsc(gap.remediation || "")}</span>
  </div>`).join("");
  const routeRows = ((plan && plan.route_log) || []).map((entry) =>
    `<div class="guided-feature"><strong>${studioEsc(entry.role)}</strong> · ${studioEsc(entry.provider || "—")} / ${studioEsc(entry.model || "—")} · ${studioEsc(entry.status || "")}</div>`).join("");
  const budget = (plan && plan.budget_proposal) || null;
  const planPanel = plan ? `
    <section class="guided-panel">
      <h3>Plan Room</h3>
      <p class="studio-meta">${studioEsc(plan.id)} · ${studioEsc((plan.engine_recommendation || {}).engine || "—")} ${studioEsc((plan.engine_recommendation || {}).version || "")} · ${studioEsc(planCaps.length)} capabilities · ${studioEsc(((plan.capability_plan || {}).selected_modules || []).length)} modules · <strong>${studioEsc(((plan.gaps || []).length))} gap(s)</strong></p>
      <p class="studio-meta">Assembly: ${studioBadge((plan.capability_plan || {}).status)} · budget: ${studioEsc((budget || {}).status || "unset")}</p>
      <p class="studio-meta">Approval: ${summary.plan_approved ? "approved" : "not approved"}${(plan.gaps || []).length ? " · resolve gaps first" : ""}</p>
      <p class="studio-meta">Capabilities: ${capOverride == null ? "auto-selected from genre; untick to skip" : "manual selection"}.</p>
      <div class="studio-actions">
        ${(plan.capability_plan || {}).status === "ready" && !(plan.gaps || []).length && !summary.plan_approved
          ? `<button class="btn secondary small" onclick="studioGuidedApprovePlan()">Approve plan</button>` : ""}
        ${capOverride != null ? `<button class="btn secondary small" onclick="studioGuidedAutoCapabilities()">Reset to auto</button>` : ""}
      </div>
      <div class="guided-plan-scroll">
        ${planRows || `<p class="studio-meta">No capabilities selected.</p>`}
        ${planGaps ? `<p class="studio-section-title" style="font-size:0.82rem;margin:0.6rem 0 0.2rem;">Gaps</p>${planGaps}` : ""}
      </div>
      <details class="studio-panel" style="margin-top:0.6rem;"><summary>Route log</summary>${routeRows || `<p class="studio-meta">No routes.</p>`}</details>
      <details class="studio-panel" style="margin-top:0.4rem;"><summary>Budget proposal</summary>
        <p class="studio-meta">Current: $${studioEsc((budget || {}).current ? (budget.current.hard_cap_usd || 0) : 0)} hard, paid ${studioEsc(((budget || {}).current || {}).paid_jobs_enabled ? "on" : "off")}. Suggested: $${studioEsc((budget || {}).suggested ? (budget.suggested.project_hard_cap_usd || 0) : 0)} hard. ${studioEsc(((budget || {}).suggested || {}).note || "")}</p>
      </details>
    </section>` : `
    <section class="guided-panel">
      <h3>Plan Room</h3>
      <p class="studio-meta">Resolve gameplay capabilities and engine module gaps from the draft. No project or spend is created.</p>
    </section>`;
  const buildRows = ((session && session.build_actions) || []).map((entry) => {
    const result = entry.result || {};
    const hash = result.sha256 || result.artifact_sha256 || "";
    const bytes = result.bytes || result.artifact_bytes || "";
    const path = result.artifact_path || result.path || result.screenshot_path || "";
    return `<div class="guided-feature">
    <strong>${studioEsc(entry.action)}</strong> ${studioBadge(entry.status)}
    <span class="studio-meta">${studioEsc(entry.target || "")}${hash ? " · " + studioEsc(String(hash).slice(0, 16)) : ""}${bytes ? " · " + studioEsc(bytes) + " B" : ""}${entry.error ? " · " + studioEsc(entry.error) : ""}</span>
    ${path ? `<br><span class="studio-meta">${studioEsc(path)}</span>` : ""}
  </div>`;
  }).join("");
  const buildPanel = session.mode === "build" ? `
    <section class="guided-panel">
      <h3>Build mode</h3>
      <p class="studio-meta">${session.project_id ? studioEsc(session.project_id) : "No project yet"} · ${plan ? studioEsc((plan.engine_recommendation || {}).engine || "") : "no plan"} · plan ${summary.plan_approved ? "approved" : "not approved"}</p>
      ${!session.project_id ? `<p class="guided-missing">Create the project in Plan mode first.</p>` :
        !plan ? `<p class="guided-missing">Resolve the Plan Room plan first.</p>` :
        !summary.plan_approved ? `<p class="guided-missing">Approve the plan before building.</p>` :
        !summary.build_ready ? `<p class="guided-missing">The plan has blocking gaps; resolve them before building.</p>` :
        `<div class="studio-actions"><button class="btn small" onclick="studioGuidedPrepareBuild()">Prepare build cards</button></div>
         <p class="studio-hint">Each action appears as its own approval card in the chat. Building is $0.00 on the local toolchain.</p>
         ${studioGuidedCoderBox(session, plan)}`}
      <div class="guided-plan-scroll">${buildRows || `<p class="studio-meta">No build actions yet.</p>`}</div>
    </section>` : "";
  const checkpoints = (session && session.checkpoints) || [];
  const historyRows = checkpoints.slice().reverse().slice(0, 8).map((checkpoint) => `<div class="guided-feature">
    <strong>#${studioEsc(checkpoint.seq)} ${studioEsc(checkpoint.label || "checkpoint")}</strong> ${studioBadge(checkpoint.status || "draft")}
    <span class="studio-meta">${studioEsc(String(checkpoint.at || "").replace("T", " ").slice(0, 19))} · step ${studioEsc(checkpoint.step || "—")} · ${studioEsc(String(checkpoint.draft_sha256 || "").slice(0, 8))}</span>
    <div class="guided-options">
      ${session.status !== "created" ? `<button class="btn secondary small" onclick="studioGuidedRewind('${studioEsc(checkpoint.id)}')">Rewind</button>` : ""}
      <button class="btn secondary small" onclick="studioGuidedFork('${studioEsc(checkpoint.id)}')">Fork</button>
    </div>
  </div>`).join("");
  const historyPanel = `<section class="guided-panel">
    <h3>History</h3>
    <p class="studio-meta">${studioEsc(checkpoints.length)} checkpoint(s). Rewind restores the draft and state; the transcript stays append-only.</p>
    <div class="studio-actions"><button class="btn secondary small" onclick="studioGuidedCheckpoint()">Save checkpoint</button></div>
    <div class="guided-plan-scroll">${historyRows || `<p class="studio-meta">No checkpoints yet.</p>`}</div>
  </section>`;
  const modelOptions = (studioState.guidedModels || []).map((model) => {
    const value = `${model.provider}|${model.id}`;
    const selected = model.provider === session.provider && model.id === session.model ? "selected" : "";
    return `<option value="${studioEsc(value)}" ${selected}>${studioEsc(model.label || model.id)}</option>`;
  }).join("");
  const createButton = created
    ? `<button class="btn" onclick="studioShowProject('${studioEsc(session.project_id)}')">Open project</button>`
    : `<button class="btn ${summary.ready ? "" : "secondary"}" onclick="studioGuidedCreate()" ${summary.ready ? "" : "disabled"} title="${summary.ready ? "" : "Still needed: " + studioEsc((summary.missing || []).join(", "))}">Create project and audit</button>`;
  root.innerHTML = `
    <div class="studio-head">
      <div>
        <button class="btn secondary small" onclick="studioLoadProjects()">← Studio</button>
        <h2>AI Guided create</h2>
        <p class="studio-sub">${studioEsc(session.id)} · ${studioEsc(session.status)} · ${studioEsc(session.mode || "plan")} mode${usage.turns ? ` · ${usageText}` : ""}</p>
      </div>
      <div class="studio-actions">
        <div class="guided-mode">
          <button class="btn ${session.mode === "plan" ? "" : "secondary"} small" onclick="studioGuidedMode('plan')">Plan</button>
          <button class="btn ${session.mode === "build" ? "" : "secondary"} small" onclick="studioGuidedMode('build')">Build</button>
        </div>
        <select id="guided-model" onchange="studioGuidedModel()" title="Orchestrator model; deterministic is the fallback">
          ${modelOptions || `<option value="deterministic|guided-g1">Deterministic interviewer (fallback)</option>`}
        </select>
        <button class="btn secondary small" onclick="studioGuidedToClassic()">Open classic wizard</button>
        <button class="btn secondary small" onclick="studioGuidedResume()">Resume last</button>
        <button class="btn secondary small" onclick="studioStartGuided()">New session</button>
      </div>
    </div>
    <div class="guided-grid">
      <section class="guided-chat">
        <div class="guided-messages" id="guided-messages">${messageHtml}</div>
        <div class="guided-compose">
          <textarea id="guided-input" placeholder="Describe the game, answer a question, or ask for a change…" onkeydown="if(event.key==='Enter'&&!event.shiftKey){event.preventDefault();studioGuidedSend();}"></textarea>
          <button class="btn" onclick="studioGuidedSend()">Send</button>
        </div>
      </section>
      <aside class="guided-side">
        <section class="guided-panel">
          <h3>Live blueprint</h3>
          <div class="guided-kv">
            <span>Name</span><span>${studioEsc(draft.name || "—")}</span>
            <span>Engine</span><span>${studioEsc((summary.engine || "—") + (summary.engine_version ? " " + summary.engine_version : ""))}</span>
            <span>Genres</span><span>${studioEsc(summary.genres || "—")}</span>
            <span>Players</span><span>${studioEsc(summary.players || "—")}</span>
            <span>Setting</span><span>${studioEsc(summary.setting || "—")}</span>
            <span>Milestones</span><span>${studioEsc(summary.milestones || 0)}</span>
            <span>Tests</span><span>${studioEsc(summary.tests || 0)}</span>
            <span>Usage</span><span>${usageText}</span>
          </div>
          <p class="studio-section-title" style="font-size:0.85rem;margin:0.8rem 0 0.3rem;">Features</p>
          ${features || `<p class="studio-meta">No features yet.</p>`}
          ${missing}
          ${blockers}
        </section>
        ${studioGuidedShelfPanel(session)}
        <section class="guided-panel">
          <h3>Gate</h3>
          <p class="studio-meta">${created ? "Project created. The audit result is in the chat." : "Creating the project builds the same blueprint as the classic wizard and runs the completeness audit."}</p>
          ${audit ? `<p class="studio-meta">Audit <strong>${studioEsc(audit.audit_id)}</strong>: ${studioEsc(audit.audit_status)}</p>` : ""}
          <div class="studio-actions">${createButton}<button class="btn secondary small" onclick="studioGuidedPlan()" ${summary.ready ? "" : "disabled"}>${plan ? "Refresh plan" : "Resolve plan"}</button></div>
          <p class="studio-hint">Plan mode is side-effect free. Build actions stay approval-gated.</p>
        </section>
        ${planPanel}
        ${buildPanel}
        ${historyPanel}
      </aside>
    </div>`;
  const box = document.getElementById("guided-messages");
  if (box) box.scrollTop = box.scrollHeight;
}

// ---------------------------------------------------------------------------
// Shelf: what the chosen engine has on disk for this pitch
// ---------------------------------------------------------------------------

function studioGuidedShelfStatus(status) {
  return ({
    module: "module on the shelf",
    template: "covered by a template",
    playbook: "build from playbook",
    gap: "gap: no module or playbook"
  })[status] || status;
}

function studioGuidedShelfLive(session, index, messages) {
  // Only the newest shelf card is interactive, and only until the user moves on
  // past it in the deterministic interview or the project exists.
  if (!session || session.status === "created") return false;
  const later = messages.slice(index + 1);
  if (later.some((item) => item.kind === "shelf")) return false;
  if (later.some((item) => item.role === "user" && item.kind === "decision" && /shelf/i.test(item.text || ""))) return false;
  return true;
}

function studioGuidedShelfCard(session, message, index, messages) {
  const pulled = session.shelf || null;
  const live = pulled && studioGuidedShelfLive(session, index, messages);
  if (!live) {
    const counts = (message.payload || {}).counts || {};
    return `<div class="guided-msg-meta">Shelf ${studioEsc((message.payload || {}).engine || "")} · ${studioEsc(counts.systems || 0)} systems · ${studioEsc(counts.engine_modules || 0)} modules · ${studioEsc(counts.assets || 0)} assets</div>`;
  }
  const box = (lane, item, extra = "") => {
    const disabled = lane === "modules" && item.usage === "reference-only";
    const checked = !disabled && item.selected ? "checked" : "";
    return `<input type="checkbox" data-shelf-lane="${lane}" value="${studioEsc(item.id)}" ${checked} ${disabled ? "disabled" : ""} ${extra}>`;
  };
  const systems = (pulled.systems || []).map((item) => `<label class="shelf-row ${item.status === "gap" ? "gap" : ""}">
      ${box("capabilities", item)}
      <span><strong>${studioEsc(item.name)}</strong> ${studioBadge(item.status)}
        <span class="studio-meta">${studioEsc(studioGuidedShelfStatus(item.status))}${item.module_name ? " · " + studioEsc(item.module_name) : ""}${(item.playbooks || []).length ? " · playbook " + studioEsc(item.playbooks.join(", ")) : ""}</span>
        <br><span class="studio-meta">${studioEsc(item.reason || "")}</span></span>
    </label>`).join("") || `<p class="studio-meta">No gameplay systems inferred from the pitch yet.</p>`;
  const extras = (pulled.extras || []).map((item) => `<label class="shelf-row ${item.usage !== "adopt" ? "ref" : ""}" title="${studioEsc(item.description || "")}">
      ${box("modules", item)}
      <span><strong>${studioEsc(item.name)}</strong> <span class="shelf-tag">${studioEsc(item.category_label || item.category)}</span>${item.recommended ? ` <span class="shelf-tag rec">recommended</span>` : ""}${item.usage !== "adopt" ? ` <span class="shelf-tag warn">${studioEsc(item.usage)}</span>` : ""}
        <br><span class="studio-meta">${studioEsc(item.use_as || String(item.description || "").slice(0, 140))}</span>
        <br><span class="studio-meta">${studioEsc(item.licence || "")}${item.usage_note ? " · " + studioEsc(item.usage_note) : ""}</span></span>
    </label>`).join("") || `<p class="studio-meta">No ${studioEsc(pulled.engine)} modules in the registry.</p>`;
  const playbooks = (pulled.playbooks || []).map((item) => `<label class="shelf-row" title="${studioEsc(item.description || "")}">
      ${box("playbooks", item)}
      <span><strong>${studioEsc(item.id)}</strong> <span class="studio-meta">${studioEsc(item.category || "")}</span></span>
    </label>`).join("") || `<p class="studio-meta">No playbooks routed.</p>`;
  const assets = (pulled.assets || []).map((item) => {
    const thumb = /\.zip$/i.test(item.pack_id || "")
      ? `<img class="shelf-thumb" loading="lazy" alt="" src="${vurl(API + "/api/zip/thumbnail?path=" + encodeURIComponent(item.pack_id))}" onerror="this.remove();">`
      : "";
    return `<label class="shelf-asset" title="${studioEsc(item.member_path || "")}">
      ${box("assets", item)}${thumb}
      <span><strong>${studioEsc(item.name)}</strong>${item.character ? ` <span class="shelf-tag rec">character</span>` : ""}
        <br><span class="studio-meta">${studioEsc(item.pack_name || "")} · ${studioEsc(item.ext || "")} · “${studioEsc(item.term || "")}”</span></span>
    </label>`;
  }).join("") || `<p class="studio-meta">No catalogue models matched ${studioEsc((pulled.query_terms || []).join(", ") || "the pitch")}.</p>`;
  return `<div class="shelf-card" id="guided-shelf-card">
    <details open><summary>Systems (${studioEsc((pulled.systems || []).length)})</summary>${systems}</details>
    <details open><summary>${studioEsc(pulled.engine)} modules (${studioEsc((pulled.extras || []).length)})</summary><div class="shelf-scroll">${extras}</div></details>
    <details><summary>Playbooks (${studioEsc((pulled.playbooks || []).length)})</summary>${playbooks}</details>
    <details ${(pulled.assets || []).length ? "open" : ""}><summary>Catalogue assets (${studioEsc((pulled.assets || []).length)})</summary><div class="shelf-assets">${assets}</div>
      <p class="studio-meta">Models import through ${studioEsc(((pulled.assets || [])[0] || {}).route || "the engine importer")}. Character matches are offered as cast.</p></details>
    <div class="guided-options">
      <button class="btn small" onclick="studioGuidedShelfUse(false)">Use selected</button>
      <button class="btn secondary small" onclick="studioGuidedShelfUse(true)">Skip the shelf</button>
    </div>
  </div>`;
}

function studioGuidedShelfPanel(session) {
  const pulled = session.shelf || null;
  const choice = (session.draft || {}).shelf || null;
  const confirmed = (session.state || {}).engine_confirmed;
  if (!pulled && !confirmed) return "";
  const names = (lane, ids) => {
    const items = (pulled && pulled[lane]) || [];
    return (ids || []).map((id) => (items.find((item) => item.id === id) || {}).name || id);
  };
  const body = choice
    ? `<div class="guided-kv">
        <span>Systems</span><span>${studioEsc(names("systems", choice.capabilities).join(", ") || "—")}</span>
        <span>From playbook</span><span>${studioEsc((choice.playbook_capabilities || []).join(", ") || "—")}</span>
        <span>Modules</span><span>${studioEsc(names("extras", choice.modules).join(", ") || "—")}</span>
        <span>Playbooks</span><span>${studioEsc((choice.playbooks || []).join(", ") || "—")}</span>
        <span>Assets</span><span>${studioEsc(names("assets", choice.assets).join(", ") || "—")}</span>
      </div>`
    : `<p class="studio-meta">${pulled ? "Shelf pulled; nothing chosen yet. The Plan Room auto-selects from the genre until you choose." : "No shelf pulled for this engine yet."}</p>`;
  return `<section class="guided-panel">
    <h3>Shelf${pulled ? " · " + studioEsc(pulled.engine) : ""}</h3>
    ${body}
    <div class="studio-actions"><button class="btn secondary small" onclick="studioGuidedShelfRefresh()">Refresh shelf</button></div>
    <p class="studio-hint">Re-pull after you change the pitch or features.</p>
  </section>`;
}

async function studioGuidedShelfUse(skip) {
  const session = studioState.guided;
  if (!session) return;
  const body = { skip: !!skip, capabilities: [], modules: [], playbooks: [], assets: [] };
  if (!skip) {
    document.querySelectorAll("#guided-shelf-card input[data-shelf-lane]").forEach((input) => {
      if (input.checked && !input.disabled) body[input.dataset.shelfLane].push(input.value);
    });
  }
  try {
    const data = await studioFetch(`/api/guided/sessions/${encodeURIComponent(session.id)}/shelf`, {
      method: "POST", body: JSON.stringify(body)
    });
    studioState.guided = data.session;
    studioState.guidedSummary = data.summary;
    studioState.guidedCapOverride = null;
    studioGuidedRender();
  } catch (err) {
    toast("Could not apply the shelf: " + err.message);
  }
}

async function studioGuidedShelfRefresh() {
  const session = studioState.guided;
  if (!session) return;
  busySet("guided-shelf", true, "indeterminate", 0, "Reaching on the shelf.");
  try {
    const data = await studioFetch(`/api/guided/sessions/${encodeURIComponent(session.id)}/shelf/refresh`, {
      method: "POST", body: JSON.stringify({})
    });
    studioState.guided = data.session;
    studioState.guidedSummary = data.summary;
    studioGuidedRender();
  } catch (err) {
    toast("Could not refresh the shelf: " + err.message);
  } finally {
    busySet("guided-shelf", false);
  }
}

async function studioGuidedSend() {
  const session = studioState.guided;
  const input = document.getElementById("guided-input");
  if (!session || !input) return;
  const text = (input.value || "").trim();
  if (!text) return;
  if (session._sending) return; // one message at a time
  session._sending = true;

  // Optimistic user message: appears immediately so the user isn't left
  // wondering whether the send went through.
  session.messages = session.messages || [];
  session.messages.push({ role: "user", text, kind: "text" });
  // Thinking indicator while the AI responds.
  session.messages.push({ role: "assistant", text: "Thinking…", kind: "notice" });

  input.value = "";
  studioGuidedRender();

  try {
    const data = await studioFetch(`/api/guided/sessions/${encodeURIComponent(session.id)}/messages`, {
      method: "POST", body: JSON.stringify({ text })
    });
    studioState.guided = data.session;
    studioState.guidedSummary = data.summary;
    studioGuidedRender();
  } catch (err) {
    // Roll back the optimistic messages on failure.
    session.messages.pop(); // thinking
    session.messages.pop(); // user
    studioGuidedRender();
    toast("Guided message failed: " + err.message);
  } finally {
    session._sending = false;
  }
}

async function studioGuidedDecision(decisionId, value) {
  const session = studioState.guided;
  if (!session) return;
  if (decisionId === "create" && /create|yes/i.test(String(value || ""))) {
    await studioGuidedCreate();
    return;
  }
  if (String(decisionId || "").startsWith("build:")) {
    const action = String(decisionId).slice("build:".length);
    if (/approve/i.test(String(value || ""))) {
      await studioGuidedBuild(action);
    } else {
      toast(`Build action ${action} cancelled.`);
    }
    return;
  }
  try {
    const data = await studioFetch(`/api/guided/sessions/${encodeURIComponent(session.id)}/decision`, {
      method: "POST", body: JSON.stringify({ decision_id: decisionId, value })
    });
    studioState.guided = data.session;
    studioState.guidedSummary = data.summary;
    studioGuidedRender();
  } catch (err) {
    toast("Guided decision failed: " + err.message);
  }
}

async function studioGuidedMode(mode) {
  const session = studioState.guided;
  if (!session || session.mode === mode) return;
  try {
    const data = await studioFetch(`/api/guided/sessions/${encodeURIComponent(session.id)}/mode`, {
      method: "POST", body: JSON.stringify({ mode })
    });
    studioState.guided = data.session;
    studioState.guidedSummary = data.summary;
    studioGuidedRender();
  } catch (err) {
    toast("Could not switch mode: " + err.message);
  }
}

async function studioGuidedModel() {
  const session = studioState.guided;
  const select = document.getElementById("guided-model");
  if (!session || !select) return;
  const [provider, ...modelParts] = String(select.value || "").split("|");
  const model = modelParts.join("|");
  if (!provider || !model) return;
  try {
    const data = await studioFetch(`/api/guided/sessions/${encodeURIComponent(session.id)}/model`, {
      method: "POST", body: JSON.stringify({ provider, model })
    });
    studioState.guided = data.session;
    studioState.guidedSummary = data.summary;
    studioGuidedRender();
    toast(provider === "deterministic"
      ? "Orchestrator: deterministic fallback."
      : `Orchestrator: ${provider} / ${model}.`);
  } catch (err) {
    toast("Could not set the orchestrator model: " + err.message);
  }
}

async function studioGuidedCreate() {
  const session = studioState.guided;
  if (!session) return;
  studioState.wizard = JSON.parse(JSON.stringify(session.draft));
  let blueprint;
  try {
    blueprint = studioBuildBlueprint();
  } catch (err) {
    toast("Could not build the guided blueprint: " + err.message);
    return;
  }
  busySet("guided-create", true, "indeterminate", 0, "Creating the project and running the audit.");
  try {
    const data = await studioFetch(`/api/guided/sessions/${encodeURIComponent(session.id)}/create`, {
      method: "POST",
      body: JSON.stringify({ name: session.draft.name || "Untitled game", blueprint })
    });
    studioState.guided = data.session;
    studioState.guidedSummary = data.summary;
    studioState.guidedProject = data.project;
    toast(`Project ${data.project.id} created. Audit ${data.audit.audit_id} is ${data.audit.status}.`);
    studioGuidedRender();
  } catch (err) {
    toast("Guided create failed: " + err.message);
  } finally {
    busySet("guided-create", false);
  }
}

function studioGuidedCapOverride(session) {
  const override = studioState.guidedCapOverride;
  return (override && override.session === session.id) ? override.ids : null;
}

function studioGuidedPlanBody(session) {
  const ids = studioGuidedCapOverride(session);
  return ids == null ? {} : { capabilities: ids, auto_capabilities: false };
}

function studioGuidedToggleCapability(id, checked) {
  const session = studioState.guided;
  if (!session) return;
  const plan = session.plan || {};
  const rows = (plan.capability_plan || {}).capabilities || [];
  const gaps = plan.gaps || [];
  const autoIds = rows.map((row) => row.id).concat(gaps.map((gap) => gap.capability_id));
  const current = studioGuidedCapOverride(session);
  let ids = current == null ? autoIds.slice() : current.slice();
  if (checked) {
    if (!ids.includes(id)) ids.push(id);
  } else {
    ids = ids.filter((item) => item !== id);
  }
  studioState.guidedCapOverride = { session: session.id, ids };
  studioGuidedPlan();
}

function studioGuidedAutoCapabilities() {
  studioState.guidedCapOverride = null;
  studioGuidedPlan();
}

async function studioGuidedPlan() {
  const session = studioState.guided;
  if (!session) return;
  busySet("guided-plan", true, "indeterminate", 0, "Resolving Plan Room capabilities.");
  try {
    const data = await studioFetch(`/api/guided/sessions/${encodeURIComponent(session.id)}/plan`, {
      method: "POST", body: JSON.stringify(studioGuidedPlanBody(session))
    });
    studioState.guided = data.session;
    studioState.guidedSummary = data.summary;
    studioGuidedRender();
    const plan = data.plan || {};
    toast(`Plan ${plan.id || ""} resolved: ${(plan.gaps || []).length} gap(s).`);
  } catch (err) {
    toast("Could not resolve the plan: " + err.message);
  } finally {
    busySet("guided-plan", false);
  }
}

async function studioGuidedApprovePlan() {
  const session = studioState.guided;
  if (!session) return;
  try {
    const data = await studioFetch(`/api/guided/sessions/${encodeURIComponent(session.id)}/plan/approve`, {
      method: "POST", body: JSON.stringify({ approved_by: "Studio Owner" })
    });
    studioState.guided = data.session;
    studioState.guidedSummary = data.summary;
    studioGuidedRender();
    toast("Plan approved. Build mode can prepare action cards.");
  } catch (err) {
    toast("Could not approve the plan: " + err.message);
  }
}

function studioGuidedCoderBox(session, plan) {
  const engine = String((plan.engine_recommendation || {}).engine || (session.draft || {}).engine || "").toLowerCase();
  if (!/bevy|godot/.test(engine)) {
    return `<p class="studio-meta">Writing game code works for Bevy and Godot projects for now.</p>`;
  }
  return `
    <div class="field-group">
      <label for="guidedCodeTask">Game code</label>
      <textarea id="guidedCodeTask" rows="3" maxlength="4000" placeholder="What should the coder add or change? Leave empty for a first playable version."
        oninput="studioState.guidedCodeTask=this.value">${studioEsc(studioState.guidedCodeTask || "")}</textarea>
      <div class="studio-actions"><button class="btn small" onclick="studioGuidedWriteCode()">Write code</button></div>
      <p class="studio-hint">Run Generate and Import first. DEX then runs the game to check the code, and puts the old code back if it does not work. The coder is chosen in Settings, Model routing.</p>
    </div>`;
}

async function studioGuidedWriteCode() {
  let coder = null;
  try {
    coder = ((await studioFetch("/api/providers")).routes || {}).coder;
  } catch (err) {
    toast("Could not read the coder route: " + err.message);
    return;
  }
  if (!coder) { toast("Choose a coder in Settings, Model routing."); return; }
  const cost = coder.mode === "paid" ? "This is billed per use, inside this project's budget."
    : coder.mode === "subscription" ? "This uses your Claude plan's limits." : "This costs $0.00.";
  if (!confirm(`Let ${coder.model} (${coder.provider}) write game code for this project? ${cost}`)) return;
  await studioGuidedBuild("code");
}

async function studioGuidedPrepareBuild() {
  const session = studioState.guided;
  if (!session) return;
  try {
    const data = await studioFetch(`/api/guided/sessions/${encodeURIComponent(session.id)}/build/prepare`, {
      method: "POST", body: JSON.stringify({ target: session.build_target || "windows" })
    });
    studioState.guided = data.session;
    studioState.guidedSummary = data.summary;
    studioGuidedRender();
    toast("Build approval cards added to the chat.");
  } catch (err) {
    toast("Could not prepare build cards: " + err.message);
  }
}

async function studioGuidedBuild(action) {
  const session = studioState.guided;
  if (!session) return;
  busySet("guided-build", true, "indeterminate", 0, `Running ${action}. This can take several minutes.`);
  try {
    const data = await studioFetch(`/api/guided/sessions/${encodeURIComponent(session.id)}/build`, {
      method: "POST",
      body: JSON.stringify({
        action,
        target: session.build_target || "windows",
        approved: true,
        instructions: action === "code" ? (studioState.guidedCodeTask || "") : ""
      })
    });
    studioState.guided = data.session;
    studioState.guidedSummary = data.summary;
    studioGuidedRender();
    const last = (data.build.actions || []).slice(-1)[0] || {};
    if (action === "code" && last.status === "completed") {
      studioState.guidedCodeTask = "";
      studioGuidedRender();
    }
    toast(`Build action ${action}: ${last.status || "finished"}.`);
  } catch (err) {
    toast(`Build action ${action} failed: ` + err.message);
  } finally {
    busySet("guided-build", false);
  }
}

async function studioGuidedResume() {
  try {
    const list = await studioFetch("/api/guided/sessions?limit=20");
    const sessions = list.sessions || [];
    if (!sessions.length) {
      toast("No saved guided sessions yet.");
      return;
    }
    const data = await studioFetch(`/api/guided/sessions/${encodeURIComponent(sessions[0].id)}`);
    const models = await studioFetch("/api/guided/models").catch(() => ({ models: [] }));
    studioState.mode = "guided";
    studioState.guided = data.session;
    studioState.guidedSummary = data.summary;
    studioState.guidedModels = models.models || [];
    studioGuidedRender();
    toast(`Resumed ${data.session.id}.`);
  } catch (err) {
    toast("Could not resume the guided session: " + err.message);
  }
}

async function studioGuidedCheckpoint() {
  const session = studioState.guided;
  if (!session) return;
  try {
    const data = await studioFetch(`/api/guided/sessions/${encodeURIComponent(session.id)}/checkpoints`, {
      method: "POST", body: JSON.stringify({ label: "Manual checkpoint" })
    });
    studioState.guided = data.session;
    studioState.guidedSummary = data.summary;
    studioGuidedRender();
    toast("Checkpoint saved.");
  } catch (err) {
    toast("Could not save a checkpoint: " + err.message);
  }
}

async function studioGuidedRewind(checkpointId) {
  const session = studioState.guided;
  if (!session) return;
  const checkpoint = (session.checkpoints || []).find((item) => item.id === checkpointId);
  studioConfirmDialog({
    title: "Rewind draft",
    message: `Restore draft #${checkpoint ? checkpoint.seq : "?"} (${checkpoint ? checkpoint.label : checkpointId})? The transcript stays; the project is not created yet.`,
    confirmLabel: "Rewind",
    onConfirm: async () => {
      try {
        const data = await studioFetch(`/api/guided/sessions/${encodeURIComponent(session.id)}/rewind`, {
          method: "POST", body: JSON.stringify({ checkpoint_id: checkpointId })
        });
        studioState.guided = data.session;
        studioState.guidedSummary = data.summary;
        studioGuidedRender();
        toast("Draft rewound.");
      } catch (err) {
        toast("Could not rewind: " + err.message);
      }
    }
  });
}

async function studioGuidedFork(checkpointId) {
  const session = studioState.guided;
  if (!session) return;
  studioConfirmDialog({
    title: "Fork guided session",
    message: "Create a new session from this checkpoint. The source session is unchanged.",
    fields: [{ id: "dialog-fork-label", label: "Fork label", value: "Branch" }],
    confirmLabel: "Fork",
    onConfirm: async (values) => {
      try {
        const data = await studioFetch(`/api/guided/sessions/${encodeURIComponent(session.id)}/fork`, {
          method: "POST",
          body: JSON.stringify({
            checkpoint_id: checkpointId,
            label: values["dialog-fork-label"] || "Branch"
          })
        });
        studioState.guided = data.session;
        studioState.guidedSummary = data.summary;
        studioGuidedRender();
        toast(`Forked to ${data.session.id}.`);
      } catch (err) {
        toast("Could not fork the session: " + err.message);
      }
    }
  });
}

function studioGuidedToClassic() {
  const session = studioState.guided;
  if (!session) return;
  studioState.wizard = JSON.parse(JSON.stringify(session.draft));
  studioState.mode = "wizard";
  studioState.step = 1;
  studioState.maxStep = 1;
  studioState.error = "";
  studioState.report = null;
  studioWizardRender();
}


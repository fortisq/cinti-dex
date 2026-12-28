/*
 * Cinti DEX - Studio settings: provider vault, routing, provider tests,
 * project budgets, and spend.
 *
 * Loaded after studio.js; function declarations only.
 */

// ---------------------------------------------------------------------------
// Studio settings - providers, routing, and project budgets
// ---------------------------------------------------------------------------

function studioSettingsState() {
  if (!studioState.settings) {
    studioState.settings = {
      providers: [], routes: {}, encryption: "", projects: [],
      projectId: null, budget: null, spend: null, revision: null,
      error: "", issues: [], result: {},
      draft: {}, catalogs: {}, modelSettings: {}, showAll: {},
      providerModes: {}, roleKinds: {}
    };
  }
  return studioState.settings;
}

async function studioShowSettings() {
  studioState.mode = "settings";
  const root = studioRoot();
  if (root) root.innerHTML = `<div class="studio-loading">Loading settings…</div>`;
  const s = studioSettingsState();
  s.error = "";
  s.issues = [];
  try {
    const [providers, projects] = await Promise.all([
      studioFetch("/api/providers"),
      studioFetch("/api/projects")
    ]);
    s.providers = providers.providers || [];
    s.routes = providers.routes || {};
    s.encryption = providers.encryption || "";
    s.providerModes = providers.provider_modes || {};
    s.roleKinds = providers.role_kinds || {};
    s.draft = JSON.parse(JSON.stringify(s.routes));
    s.catalogs = {};
    s.modelSettings = {};
    s.showAll = {};
    s.projects = projects.projects || [];
    if (!s.projectId || !s.projects.some((p) => p.id === s.projectId)) {
      s.projectId = s.projects.length ? s.projects[0].id : null;
    }
    if (s.projectId) await studioLoadBudget(s.projectId, false);
    studioRenderSettings();
    studioRouteLoadCatalogs();
  } catch (err) {
    if (root) root.innerHTML = `<div class="studio-error">Could not load settings: ${studioEsc(err.message)}</div>`;
  }
}

async function studioLoadBudget(projectId, rerender = true) {
  const s = studioSettingsState();
  try {
    const [budget, spend] = await Promise.all([
      studioFetch(`/api/projects/${encodeURIComponent(projectId)}/budget`),
      studioFetch(`/api/projects/${encodeURIComponent(projectId)}/spend`)
    ]);
    s.projectId = projectId;
    s.budget = budget.budget;
    s.revision = budget.revision;
    s.spend = spend.summary;
    s.error = "";
  } catch (err) {
    s.error = err.message;
  }
  if (rerender) studioRenderSettings();
}

function studioMoney(value, currency) {
  const n = Number(value || 0);
  return (currency || "USD") + " " + n.toFixed(2);
}

function studioRenderSettings() {
  const root = studioRoot();
  const s = studioSettingsState();
  if (!root) return;

  const providers = (s.providers || []).map((p) => p.auth === "cli" ? `
    <div class="settings-row" id="provider-row-${studioEsc(p.provider)}">
      <div class="settings-main">
        <strong>${studioEsc(p.label)}</strong>
        <span class="studio-meta">${studioEsc(p.provider)} · runs the claude program on the DEX PC · no key</span>
        <span class="status-badge ${p.configured ? "status-green" : "status-amber"}">${p.configured ? "found" : "not ready"}</span>
      </div>
      <div class="settings-inputs"><span class="studio-meta">${studioEsc(p.message || "")}. Uses your Claude plan's limits instead of paying per use. Press Test to check that the sign-in still works.</span></div>
      <div class="settings-actions">
        <button class="btn secondary small" onclick="studioTestProvider('${studioEsc(p.provider)}')">Test</button>
        <span class="settings-result" id="provResult-${studioEsc(p.provider)}"></span>
      </div>
    </div>` : `
    <div class="settings-row" id="provider-row-${studioEsc(p.provider)}">
      <div class="settings-main">
        <strong>${studioEsc(p.label)}</strong>
        <span class="studio-meta">${studioEsc(p.provider)} · ${studioEsc(p.base_url)} · ${p.requires_key ? "key required" : "no key"}</span>
        <span class="status-badge ${p.configured ? "status-green" : "status-amber"}">${p.configured ? "configured" : "not configured"}</span>
      </div>
      <div class="settings-inputs">
        <input id="provKey-${studioEsc(p.provider)}" type="password" autocomplete="off" placeholder="${p.configured ? "configured — enter a new key to replace" : "API key"}">
        <input id="provUrl-${studioEsc(p.provider)}" value="${studioEsc(p.base_url)}" placeholder="Base URL">
      </div>
      <div class="settings-actions">
        <button class="btn small" onclick="studioSaveProvider('${studioEsc(p.provider)}')">Save</button>
        <button class="btn secondary small" onclick="studioTestProvider('${studioEsc(p.provider)}')">Test</button>
        <button class="btn secondary small" onclick="studioRemoveProvider('${studioEsc(p.provider)}')" ${p.configured ? "" : "disabled"}>Remove</button>
        <span class="settings-result" id="provResult-${studioEsc(p.provider)}"></span>
      </div>
    </div>`).join("");

  const routes = Object.keys(s.draft || {}).map((role) =>
    `<div class="settings-route" id="route-row-${studioEsc(role)}">${studioRouteRow(role)}</div>`
  ).join("");

  const budget = s.budget;
  const currency = budget ? budget.currency : "USD";
  const budgetHtml = budget ? `
    <div class="settings-budget">
      <div class="wizard-row">
        <div class="field-group"><label>Project soft cap</label><input id="budgetSoft" type="number" min="0" value="${studioEsc((budget.project || {}).soft_cap)}"></div>
        <div class="field-group"><label>Project hard cap</label><input id="budgetHard" type="number" min="0" value="${studioEsc((budget.project || {}).hard_cap)}"></div>
      </div>
      <label class="wizard-check"><input type="checkbox" id="budgetPaid" ${budget.paid_jobs_enabled ? "checked" : ""}> Allow paid provider jobs (hard caps must be greater than zero)</label>
      <div class="settings-categories">
        ${["text", "image", "model3d", "audio", "code"].map((name) => {
          const caps = (budget.categories || {})[name] || {};
          return `<div class="settings-category">
            <strong>${name}</strong>
            <label>Soft <input id="budgetCat-${name}-soft" type="number" min="0" value="${studioEsc(caps.soft_cap)}"></label>
            <label>Hard <input id="budgetCat-${name}-hard" type="number" min="0" value="${studioEsc(caps.hard_cap)}"></label>
          </div>`;
        }).join("")}
      </div>
      <div class="studio-actions">
        <button class="btn" onclick="studioSaveBudget()">Save budget as new revision</button>
        <span class="studio-meta">Current spend: ${studioMoney((s.spend || {}).total, currency)} · revision ${studioEsc(s.revision == null ? "—" : s.revision)}</span>
      </div>
      ${s.spend ? `<p class="studio-meta">By category: ${Object.keys(s.spend.by_category || {}).map((k) => `${studioEsc(k)} ${studioMoney(s.spend.by_category[k], currency)}`).join(" · ") || "none"}</p>` : ""}
    </div>` : `<div class="studio-empty compact"><p>No project selected. Create a project to set a budget.</p></div>`;

  const projectOptions = (s.projects || []).map((p) =>
    `<option value="${studioEsc(p.id)}" ${p.id === s.projectId ? "selected" : ""}>${studioEsc(p.name)} (rev ${studioEsc(p.revision == null ? "—" : p.revision)})</option>`
  ).join("");

  const issues = (s.issues || []).length
    ? `<div class="studio-issues"><h4>Validation issues</h4><ul>${s.issues.slice(0, 10).map((i) =>
        `<li><code>${studioEsc(i.rule)}</code> ${studioEsc(i.path)} — ${studioEsc(i.message)}</li>`).join("")}</ul></div>`
    : "";

  root.innerHTML = `
    <div class="studio-head">
      <div>
        <button class="btn secondary small" onclick="studioLoadProjects()">← Projects</button>
        <h2>Studio settings</h2>
        <p class="studio-sub">Encrypted provider keys, model routing, and server-enforced budgets. Key encryption: ${studioEsc(s.encryption || "unknown")}.</p>
      </div>
      <div class="studio-actions">
        <button class="btn secondary small" onclick="studioShowSettings()">Refresh</button>
      </div>
    </div>
    ${s.error ? `<div class="studio-error">${studioEsc(s.error)}</div>` : ""}
    ${issues}

    <h3 class="studio-section-title">Providers</h3>
    <p class="studio-hint">Keys are stored server-side and never returned. Saving replaces the key; remove clears it but keeps the route.</p>
    <div class="settings-list">${providers}</div>

    <h3 class="studio-section-title">Model routing</h3>
    <p class="studio-hint">Pick a provider, then a model. The lists and settings come live from each provider, so new models show up on their own. Paid routes need a project budget with paid jobs enabled; Claude CLI uses your Claude plan instead.</p>
    <div class="settings-list">${routes || `<div class="studio-empty compact"><p>No routes.</p></div>`}</div>
    <div class="studio-actions">
      <button class="btn" onclick="studioSaveRoutes()">Save routing</button>
      <button class="btn secondary" onclick="studioSmokeProviders()">Smoke text routes</button>
      <label class="wizard-check compact" title="Sends one tiny request to each paid text route"><input type="checkbox" id="smokePaid"> include paid (small charge)</label>
      <span class="settings-result" id="provider-smoke-result"></span>
    </div>
    <div id="provider-smoke-panel" class="studio-panel"></div>

    <h3 class="studio-section-title">Project budget</h3>
    <div class="field-group"><label>Project</label>
      <select onchange="studioLoadBudget(this.value)">${projectOptions || `<option value="">No projects</option>`}</select>
    </div>
    ${budgetHtml}
    <p class="studio-hint">Saving a budget creates a new draft blueprint revision; the approved revision is never edited in place.</p>
  `;
}

async function studioSaveProvider(provider) {
  const keyEl = document.getElementById("provKey-" + provider);
  const urlEl = document.getElementById("provUrl-" + provider);
  const result = document.getElementById("provResult-" + provider);
  try {
    await studioFetch(`/api/providers/${encodeURIComponent(provider)}`, {
      method: "PUT",
      body: JSON.stringify({ api_key: keyEl ? keyEl.value : "", base_url: urlEl ? urlEl.value : null })
    });
    toast("Provider saved");
    await studioShowSettings();
  } catch (err) {
    if (result) result.textContent = err.message;
  }
}

async function studioTestProvider(provider) {
  const result = document.getElementById("provResult-" + provider);
  if (result) result.textContent = "testing…";
  try {
    const test = await studioFetch(`/api/providers/${encodeURIComponent(provider)}/test`, {
      method: "POST", body: "{}"
    });
    if (result) result.textContent = (test.ok ? "OK · " : "Failed · ") + String(test.message)
      .replace(/\|(\d{10})\b/, (_all, at) => ". Your plan is back on " + new Date(at * 1000).toLocaleString());
  } catch (err) {
    if (result) result.textContent = "Failed · " + err.message;
  }
}

async function studioRemoveProvider(provider) {
  if (!confirm(`Remove the stored key for ${provider}? Routes stay configured.`)) return;
  try {
    await studioFetch(`/api/providers/${encodeURIComponent(provider)}`, { method: "DELETE" });
    toast("Provider key removed");
    await studioShowSettings();
  } catch (err) {
    toast("Remove failed: " + err.message);
  }
}

async function studioSmokeProviders() {
  const result = document.getElementById("provider-smoke-result");
  const panel = document.getElementById("provider-smoke-panel");
  if (result) result.textContent = "running smoke test.";
  if (panel) panel.innerHTML = `<p class="studio-meta">Testing planner, designer, vision critic, and coder with tiny text calls. Image/3D/audio are skipped.</p>`;
  try {
    const smoke = await studioFetch("/api/providers/smoke", {
      method: "POST",
      body: JSON.stringify({
        roles: ["planner", "designer", "vision_critic", "coder",
                "image_generator", "model_3d", "audio"],
        include_paid: !!(document.getElementById("smokePaid") || {}).checked
      })
    });
    const summary = smoke.summary || {};
    if (result) {
      result.textContent = `${summary.passed || 0} pass · ${summary.failed || 0} fail · ${summary.listed || 0} listed · ${summary.skipped || 0} skip`;
    }
    if (panel) {
      const rows = (smoke.results || []).map((item) => `
        <tr>
          <td>${studioEsc(item.role)}</td>
          <td>${studioEsc(item.provider || "-")}<br><span class="studio-meta">${studioEsc(item.model || "-")}</span></td>
          <td>${studioBadge(item.status)}</td>
          <td>${item.latency_ms == null ? "-" : studioEsc(item.latency_ms) + " ms"}</td>
          <td>${studioEsc(item.reason || "")}</td>
        </tr>`).join("");
      panel.innerHTML = `<table class="studio-table"><thead><tr><th>Role</th><th>Route</th><th>Status</th><th>Latency</th><th>Reason</th></tr></thead><tbody>${rows}</tbody></table>`;
    }
    toast(`Provider smoke: ${summary.passed || 0} pass, ${summary.failed || 0} fail, ${summary.listed || 0} listed, ${summary.skipped || 0} skip`);
  } catch (err) {
    if (result) result.textContent = "failed";
    if (panel) panel.innerHTML = `<div class="studio-error">${studioEsc(err.message)}</div>`;
  }
}

// ---------------------------------------------------------------------------
// Model routing rows - live model lists and per-model settings
// ---------------------------------------------------------------------------

function studioRouteUse(role) {
  return {
    planner: "plans games, picks assets",
    designer: "writes design briefs",
    coder: "writes game code in builds (Bevy, Godot)",
    vision_critic: "selectable in the Guided Create chat",
    image_generator: "makes textures and concept art",
    model_3d: "makes 3D models",
    audio: "makes music",
    sfx_generator: "makes sound effects"
  }[role] || role;
}

function studioRouteKindLabel(kind) {
  return { text: "text", vision: "image-reading", image: "text-to-image",
           "3d": "text-to-3D", music: "music", sfx: "sound-effect" }[kind] || kind;
}

function studioRouteEntry(provider, model) {
  const catalog = studioSettingsState().catalogs[provider];
  return ((catalog && catalog.models) || []).find((m) => m.id === model) || null;
}

function studioRouteSettingsKey(route) {
  return route.provider + "|" + route.model;
}

function studioRouteModelSettings(route) {
  const s = studioSettingsState();
  const entry = studioRouteEntry(route.provider, route.model);
  if (!entry) return { settings: [] };
  if (!entry.schema_url) return { settings: entry.settings || [] };
  return s.modelSettings[studioRouteSettingsKey(route)] || { loading: true, settings: [] };
}

function studioRouteModelField(role, route) {
  const s = studioSettingsState();
  const id = `routeModel-${studioEsc(role)}`;
  const catalog = s.catalogs[route.provider];
  const provider = (s.providers || []).find((p) => p.provider === route.provider) || {};
  const label = provider.label || route.provider;
  if (!catalog || catalog.loading) {
    return { html: `<select id="${id}" aria-label="Model" disabled><option>Loading models…</option></select>`, note: "" };
  }
  if (catalog.error) {
    const why = provider.requires_key && !provider.configured
      ? `Add your ${label} key above to list its models.`
      : `Could not list ${label} models: ${catalog.error}. You can type a model id.`;
    return {
      html: `<input id="${id}" aria-label="Model" value="${studioEsc(route.model)}" placeholder="Model id" onchange="studioRouteSet('${studioEsc(role)}','model',this.value)">`,
      note: why, warn: true
    };
  }
  const kind = s.roleKinds[role] || "text";
  const fitting = catalog.models.filter((m) => (m.kinds || []).includes(kind));
  const shown = s.showAll[role] ? catalog.models : fitting;
  const known = studioRouteEntry(route.provider, route.model);
  let options = "";
  let note = "";
  let warn = false;
  if (!route.model) {
    options += `<option value="" selected disabled>Choose a model…</option>`;
  } else if (!known) {
    options += `<option value="${studioEsc(route.model)}" selected>${studioEsc(route.model)} (not available)</option>`;
    note = `${label} does not offer this model. Choose another.`;
    warn = true;
  } else if (!shown.includes(known)) {
    options += `<option value="${studioEsc(known.id)}" selected>${studioEsc(known.label)}</option>`;
  }
  options += shown.map((m) =>
    `<option value="${studioEsc(m.id)}" ${m.id === route.model ? "selected" : ""}>${studioEsc(m.label)}${m.price ? " · " + studioEsc(m.price) : ""}${m.note ? " (" + studioEsc(m.note) + ")" : ""}</option>`
  ).join("");
  if (!s.showAll[role] && fitting.length < catalog.models.length) {
    options += `<option value="__all__">Show all ${catalog.models.length} ${studioEsc(label)} models…</option>`;
  }
  if (!fitting.length && !warn) {
    note = `${label} lists no ${studioRouteKindLabel(kind)} models. Choose another provider.`;
    warn = true;
  } else if (known && !warn) {
    note = [known.id, known.price, known.note].filter(Boolean).join(" · ");
  }
  return {
    html: `<select id="${id}" aria-label="Model" onchange="studioRouteSet('${studioEsc(role)}','model',this.value)">${options}</select>`,
    note, warn
  };
}

function studioRouteSettingField(role, setting, value) {
  const key = studioEsc(setting.key);
  const call = `studioRouteOption('${studioEsc(role)}','${key}',this.value)`;
  const title = studioEsc(setting.help || "");
  if (setting.type === "number") {
    const range = [setting.min == null ? "" : `min="${studioEsc(setting.min)}"`,
                   setting.max == null ? "" : `max="${studioEsc(setting.max)}"`].join(" ");
    return `<label title="${title}">${studioEsc(setting.label)}
      <input type="number" ${range} step="${setting.integer ? 1 : "any"}" value="${studioEsc(value == null ? "" : value)}"
        placeholder="${setting.default == null ? "default" : "default " + studioEsc(setting.default)}" onchange="${call}"></label>`;
  }
  const choices = setting.type === "boolean"
    ? [{ value: true, label: "On" }, { value: false, label: "Off" }]
    : setting.options || [];
  const byDefault = setting.type === "boolean" && setting.default != null
    ? (setting.default ? "On" : "Off") : setting.default;
  const fallback = setting.default_label
    || (byDefault == null ? "Model default" : `Default (${byDefault})`);
  return `<label title="${title}">${studioEsc(setting.label)}
    <select onchange="${call}"><option value="">${studioEsc(fallback)}</option>${choices.map((c) =>
      `<option value="${studioEsc(c.value)}" ${value != null && String(c.value) === String(value) ? "selected" : ""}>${studioEsc(c.label)}</option>`).join("")}</select></label>`;
}

function studioRouteRow(role) {
  const s = studioSettingsState();
  const route = s.draft[role];
  const safe = studioEsc(role);
  const providers = (s.providers || []).map((p) => {
    const ready = p.configured || !p.requires_key;
    return `<option value="${studioEsc(p.provider)}" ${p.provider === route.provider ? "selected" : ""}>${studioEsc(p.label)}${ready ? "" : " (no key)"}${p.auth === "cli" && !p.configured ? " (not ready)" : ""}</option>`;
  }).join("");
  const model = studioRouteModelField(role, route);
  const modes = route.provider === "openrouter" && /:free$/.test(route.model || "") ? ["free_preview"]
    : s.providerModes[route.provider] || ["free_preview", "paid", "local"];
  if (!modes.includes(route.mode)) route.mode = modes[0];
  const modeSelect = `<select id="routeMode-${safe}" aria-label="Billing" ${modes.length < 2 ? "disabled" : ""} onchange="studioRouteSet('${safe}','mode',this.value)">
    ${modes.map((m) => `<option value="${m}" ${route.mode === m ? "selected" : ""}>${m.replace(/_/g, " ")}</option>`).join("")}</select>`;
  const spec = studioRouteModelSettings(route);
  let settings = (spec.settings || []).map((item) =>
    studioRouteSettingField(role, item, (route.options || {})[item.key])).join("");
  if (spec.loading) settings = `<span class="studio-meta">Loading settings…</span>`;
  if (spec.error) settings = `<span class="studio-meta">Settings unavailable: ${studioEsc(spec.error)}</span>`;
  const changed = JSON.stringify(route) !== JSON.stringify(s.routes[role]);
  return `
    <div class="settings-main"><strong>${studioEsc(role.replace(/_/g, " "))}</strong>
      <span class="studio-meta">${studioEsc(studioRouteUse(role))}</span>
      ${changed ? `<span class="route-unsaved">not saved yet</span>` : ""}</div>
    <div class="settings-inputs">
      <select id="routeProvider-${safe}" aria-label="Provider" onchange="studioRouteSet('${safe}','provider',this.value)">${providers}</select>
      ${model.html}
      ${modeSelect}
      <label class="wizard-check compact"><input type="checkbox" id="routeApproved-${safe}" ${route.approved ? "checked" : ""} onchange="studioRouteSet('${safe}','approved',this.checked)"> approved</label>
      ${model.note ? `<div class="route-note ${model.warn ? "warn" : ""}">${studioEsc(model.note)}</div>` : ""}
      ${settings ? `<div class="route-options">${settings}</div>` : ""}
    </div>`;
}

function studioRouteRender(role) {
  const row = document.getElementById("route-row-" + role);
  if (row) row.innerHTML = studioRouteRow(role);
}

function studioRouteRenderProvider(provider) {
  const s = studioSettingsState();
  Object.keys(s.draft).forEach((role) => {
    if (s.draft[role].provider === provider) studioRouteRender(role);
  });
}

async function studioRouteLoadCatalog(provider) {
  const s = studioSettingsState();
  if (s.catalogs[provider]) return;
  const slot = { loading: true, models: [] };
  s.catalogs[provider] = slot;
  studioRouteRenderProvider(provider);
  try {
    const doc = await studioFetch(`/api/providers/${encodeURIComponent(provider)}/models`);
    slot.models = doc.catalog || [];
  } catch (err) {
    slot.error = err.message;
  }
  slot.loading = false;
  if (s.catalogs[provider] !== slot) return;
  studioRouteRenderProvider(provider);
  Object.keys(s.draft).forEach((role) => {
    if (s.draft[role].provider === provider) studioRouteLoadSettings(role);
  });
}

function studioRouteLoadCatalogs() {
  const s = studioSettingsState();
  new Set(Object.values(s.draft).map((r) => r.provider)).forEach((p) => studioRouteLoadCatalog(p));
}

async function studioRouteLoadSettings(role) {
  const s = studioSettingsState();
  const route = s.draft[role];
  const entry = studioRouteEntry(route.provider, route.model);
  const key = studioRouteSettingsKey(route);
  if (!entry || !entry.schema_url || s.modelSettings[key]) return;
  const slot = { loading: true, settings: [] };
  s.modelSettings[key] = slot;
  try {
    const doc = await studioFetch(`/api/providers/${encodeURIComponent(route.provider)}/model-settings?model=${encodeURIComponent(route.model)}`);
    slot.settings = doc.settings || [];
  } catch (err) {
    slot.error = err.message;
  }
  slot.loading = false;
  studioRouteRenderProvider(route.provider);
}

function studioRouteSet(role, field, value) {
  const s = studioSettingsState();
  const route = s.draft[role];
  if (field === "model" && value === "__all__") {
    s.showAll[role] = true;
    studioRouteRender(role);
    return;
  }
  route[field] = value;
  if (field === "provider") {
    // Returning to the saved provider restores the saved model.
    const saved = s.routes[role];
    const same = saved.provider === value;
    route.model = same ? saved.model : "";
    route.options = same ? JSON.parse(JSON.stringify(saved.options || {})) : {};
    const modes = s.providerModes[value];
    route.mode = same ? saved.mode : (modes ? modes[0] : "paid");
    s.showAll[role] = false;
    studioRouteLoadCatalog(value);
  }
  if (field === "model") {
    // Keep only settings the new model also accepts.
    const accepted = {};
    studioRouteModelSettings(route).settings.forEach((item) => {
      const current = (route.options || {})[item.key];
      if ((item.options || []).some((o) => o.value === current)) accepted[item.key] = current;
    });
    route.options = accepted;
    studioRouteLoadSettings(role);
  }
  studioRouteRender(role);
}

function studioRouteOption(role, key, value) {
  const route = studioSettingsState().draft[role];
  const setting = studioRouteModelSettings(route).settings.find((item) => item.key === key) || {};
  const options = Object.assign({}, route.options || {});
  if (value === "") delete options[key];
  else if (setting.type === "boolean") options[key] = value === "true";
  else if (setting.type === "number") options[key] = Number(value);
  else {
    const match = (setting.options || []).find((o) => String(o.value) === value);
    options[key] = match ? match.value : value;
  }
  route.options = options;
  studioRouteRender(role);
}

async function studioSaveRoutes() {
  const s = studioSettingsState();
  const missing = Object.keys(s.draft).filter((role) => !String(s.draft[role].model || "").trim());
  if (missing.length) {
    toast("Choose a model for: " + missing.map((r) => r.replace(/_/g, " ")).join(", "));
    return;
  }
  try {
    const updated = await studioFetch("/api/providers/routing", {
      method: "PUT", body: JSON.stringify({ roles: s.draft })
    });
    s.routes = updated.roles || s.draft;
    s.draft = JSON.parse(JSON.stringify(s.routes));
    s.error = "";
    studioState.providerRoutes = null;
    toast("Routing saved");
  } catch (err) {
    s.error = err.message;
  }
  studioRenderSettings();
}

async function studioSaveBudget() {
  const s = studioSettingsState();
  if (!s.projectId) { toast("No project selected"); return; }
  const budget = {
    currency: (s.budget && s.budget.currency) || "USD",
    paid_jobs_enabled: !!(document.getElementById("budgetPaid") || {}).checked,
    project: {
      soft_cap: Number((document.getElementById("budgetSoft") || {}).value || 0),
      hard_cap: Number((document.getElementById("budgetHard") || {}).value || 0)
    },
    providers: (s.budget && s.budget.providers) || {},
    categories: {},
    alert_threshold_pct: (s.budget && s.budget.alert_threshold_pct) || 80,
    ledger_path: (s.budget && s.budget.ledger_path) || "COSTS.md",
    notes: (s.budget && s.budget.notes) || ""
  };
  for (const name of ["text", "image", "model3d", "audio", "code"]) {
    budget.categories[name] = {
      soft_cap: Number((document.getElementById(`budgetCat-${name}-soft`) || {}).value || 0),
      hard_cap: Number((document.getElementById(`budgetCat-${name}-hard`) || {}).value || 0)
    };
  }
  try {
    const updated = await studioFetch(`/api/projects/${encodeURIComponent(s.projectId)}/budget`, {
      method: "PUT", body: JSON.stringify({ budget })
    });
    toast("Budget saved as revision " + updated.revision.revision);
    s.error = "";
    s.issues = [];
    await studioLoadBudget(s.projectId, false);
    studioRenderSettings();
  } catch (err) {
    s.error = err.message;
    const report = err.data && err.data.detail && err.data.detail.report;
    s.issues = report ? report.issues || [] : [];
    studioRenderSettings();
  }
}

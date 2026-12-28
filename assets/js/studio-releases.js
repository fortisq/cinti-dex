/*
 * Cinti DEX - Studio completion panels: final reports, releases, skills routing,
 * asset plans, reference boards, design briefs, live tests, and cinematics.
 *
 * Loaded after studio.js so the shared runtime (studioState, studioFetch,
 * toast, busySet, studioRoot) already exists; every entry point here is a
 * plain function declaration and is referenced from studio.js panels, the
 * wizard, and inline handlers only after the page is initialised.
 */

// ---------------------------------------------------------------------------
// Studio final reports and releases
// ---------------------------------------------------------------------------

function studioReleaseState() {
  if (!studioState.releaseState) studioState.releaseState = { items: [], error: "" };
  return studioState.releaseState;
}

async function studioShowReleases() {
  studioState.mode = "releases";
  const root = studioRoot();
  if (root) root.innerHTML = `<div class="studio-loading">Loading releases…</div>`;
  const s = studioReleaseState();
  s.error = "";
  try {
    const data = await studioFetch("/api/releases");
    s.items = data.releases || [];
    studioRenderReleases();
  } catch (err) {
    s.error = err.message;
    studioRenderReleases();
  }
}

function studioReleaseGate(r) {
  return (r.gate && r.gate.status) || r.gate_status || "no gate";
}

function studioRenderReleases() {
  const root = studioRoot();
  const s = studioReleaseState();
  if (!root) return;
  const rows = (s.items || []).map((r) => {
    const pid = r.project_id;
    const version = r.version;
    const report = r.report || {};
    const gate = studioReleaseGate(r);
    const gateOk = gate === "green";
    const canPublish = gateOk && !["published", "archived"].includes(r.status);
    const actions = [];
    actions.push(`<button class="btn secondary small" onclick="studioReleaseAction('${studioEsc(pid)}','${studioEsc(version)}','gate')">Run gate</button>`);
    actions.push(`<button class="btn secondary small" onclick="studioReleaseAction('${studioEsc(pid)}','${studioEsc(version)}','report')">Generate report</button>`);
    if (canPublish) actions.push(`<button class="btn small" onclick="studioPublishRelease('${studioEsc(version)}','${studioEsc(pid)}')">Publish</button>`);
    if (r.status !== "archived") actions.push(`<button class="btn secondary small" onclick="studioArchiveRelease('${studioEsc(version)}','${studioEsc(pid)}')">Archive</button>`);
    const links = [];
    if (report.html_path) links.push(`<a class="btn secondary small" target="_blank" href="/api/projects/${encodeURIComponent(pid)}/releases/${encodeURIComponent(version)}/report/html">Report HTML</a>`);
    if (report.pdf_path) links.push(`<a class="btn secondary small" target="_blank" href="/api/projects/${encodeURIComponent(pid)}/releases/${encodeURIComponent(version)}/report/pdf">PDF</a>`);
    links.push(`<a class="btn secondary small" href="/api/projects/${encodeURIComponent(pid)}/releases/${encodeURIComponent(version)}/checksums">Checksums</a>`);
    const artifacts = (r.artifacts || []).map((a, i) =>
      `<a class="btn secondary small" href="/api/projects/${encodeURIComponent(pid)}/releases/${encodeURIComponent(version)}/artifacts/${i}">${studioEsc(a.platform)}: ${studioEsc(a.filename)}</a>`).join(" ");
    return `<tr>
      <td>${studioEsc(r.project_name || pid)}</td>
      <td>${studioEsc(version)}</td>
      <td>${studioBadge(r.status)}</td>
      <td>${studioBadge(gate)}</td>
      <td>${studioEsc((r.platforms || []).join(", "))}</td>
      <td>${studioEsc((r.published_at || "").replace("T", " ").slice(0, 16))}</td>
      <td class="release-actions">${actions.join(" ")}</td>
      <td class="release-actions">${links.join(" ")} ${artifacts}</td>
    </tr>`;
  }).join("");

  root.innerHTML = `
    <div class="studio-head">
      <div>
        <button class="btn secondary small" onclick="studioLoadProjects()">← Projects</button>
        <h2>Final reports and releases</h2>
        <p class="studio-sub">Packaged builds, SHA-256 checksums, release gates, and HTML/PDF reports.</p>
      </div>
      <div class="studio-actions">
        <button class="btn secondary small" onclick="studioShowReleases()">Refresh</button>
      </div>
    </div>
    ${s.error ? `<div class="studio-error">${studioEsc(s.error)}</div>` : ""}
    ${rows ? `<table class="studio-table release-table">
      <thead><tr><th>Project</th><th>Version</th><th>Status</th><th>Gate</th><th>Platforms</th><th>Published</th><th>Actions</th><th>Downloads</th></tr></thead>
      <tbody>${rows}</tbody></table>`
      : `<div class="studio-empty"><h3>No releases yet</h3><p>Open a project and use <strong>Create release</strong> to package artifacts and generate a gate/report.</p><button class="btn secondary" onclick="studioLoadProjects()">Go to projects</button></div>`}
    <p class="studio-hint">Publishing is blocked until the release gate is green. The gate re-checks the approved revision, audit, passing tests, placeholders, artifact hashes, checksums, and report.</p>
  `;
}

async function studioReleaseAction(projectId, version, action) {
  try {
    const result = await studioFetch(
      `/api/projects/${encodeURIComponent(projectId)}/releases/${encodeURIComponent(version)}/${action}`,
      { method: "POST", body: "{}" }
    );
    if (action === "gate") {
      const failed = (result.checks || []).filter((c) => c.status === "fail").map((c) => c.id);
      toast("Release gate: " + result.status + (failed.length ? " (" + failed.join(", ") + ")" : ""));
    } else {
      toast("Release report generated");
    }
    await studioShowReleases();
  } catch (err) {
    toast("Release action failed: " + err.message);
  }
}

async function studioFocusReleaseForm() {
  const project = studioState.currentProject;
  if (!project) return;
  const form = document.getElementById("studio-release-form");
  if (!form) {
    await studioShowProject(project.id);
  }
  const target = document.getElementById("studio-release-form");
  if (!target) return;
  target.open = true;
  target.scrollIntoView({ behavior: "smooth", block: "start" });
}

function studioParsePairs(text, keyName) {
  return String(text || "")
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean)
    .map((line) => {
      const index = line.indexOf(":");
      if (index < 1) return null;
      const entry = {};
      entry[keyName] = line.slice(0, index).trim();
      entry.path = line.slice(index + 1).trim();
      return entry.path ? entry : null;
    })
    .filter(Boolean);
}

async function studioSubmitRelease() {
  const project = studioState.currentProject;
  if (!project) return;
  const engine = studioEngineOf(project);
  const version = (document.getElementById("release-version") || {}).value?.trim();
  const artifacts = studioParsePairs((document.getElementById("release-artifacts") || {}).value, "platform");
  const media = studioParsePairs((document.getElementById("release-media") || {}).value, "kind");
  const notes = (document.getElementById("release-notes") || {}).value || "";
  const issues = String((document.getElementById("release-issues") || {}).value || "")
    .split("\n").map((line) => line.trim()).filter(Boolean);
  const requirements = (document.getElementById("release-requirements") || {}).value || "";
  if (!version || !/^(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)\.(0|[1-9][0-9]*)/.test(version)) {
    toast("Release version must be semver, for example 0.1.0");
    return;
  }
  if (!artifacts.length) {
    toast("Add at least one artifact line: platform:path");
    return;
  }
  const platforms = Array.from(new Set(artifacts.map((a) => a.platform)));
  busySet("release-create", true, "indeterminate", 0, `Creating release ${version}…`);
  try {
    await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/releases`, {
      method: "POST",
      body: JSON.stringify({
        version,
        platforms,
        artifacts,
        media,
        release_notes: notes,
        known_issues: issues,
        system_requirements: requirements
      })
    });
    const gate = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/releases/${encodeURIComponent(version)}/gate`, {
      method: "POST", body: "{}"
    });
    const checks = gate.checks || [];
    const failed = checks.filter((c) => c.status === "fail").map((c) => c.id);
    toast(`Release ${version} gate ${gate.status} · ${checks.filter((c) => c.status === "pass").length}/${checks.length} pass` +
          (failed.length ? " · failing " + failed.join(", ") : ""));
    await studioShowProject(project.id);
  } catch (err) {
    toast("Release creation failed: " + err.message);
  } finally {
    busySet("release-create", false);
  }
}

function studioCloseDialog() {
  document.removeEventListener("keydown", studioDialogKey);
  const root = document.getElementById("studio-dialog");
  if (root) {
    root.style.display = "none";
    root.innerHTML = "";
  }
}

function studioDialogKey(ev) {
  if (ev.key === "Escape") studioCloseDialog();
}

function studioConfirmDialog({ title, message, fields = [], confirmLabel = "Confirm", onConfirm }) {
  let root = document.getElementById("studio-dialog");
  if (!root) {
    root = document.createElement("div");
    root.id = "studio-dialog";
    root.className = "studio-dialog";
    document.body.appendChild(root);
  }
  root.innerHTML = `
    <div class="studio-dialog-card" role="dialog" aria-modal="true" aria-label="${studioEsc(title)}">
      <h3>${studioEsc(title)}</h3>
      <p class="studio-meta">${studioEsc(message)}</p>
      ${fields.map((f) => `<div class="field-group"><label for="${studioEsc(f.id)}">${studioEsc(f.label)}</label><input id="${studioEsc(f.id)}" value="${studioEsc(f.value || "")}"></div>`).join("")}
      <div class="studio-actions">
        <button class="btn small" data-dialog-confirm>${studioEsc(confirmLabel)}</button>
        <button class="btn secondary small" data-dialog-cancel>Cancel</button>
      </div>
    </div>`;
  root.style.display = "flex";
  root.querySelector("[data-dialog-cancel]").onclick = studioCloseDialog;
  root.querySelector("[data-dialog-confirm]").onclick = async () => {
    const values = {};
    fields.forEach((f) => {
      const el = document.getElementById(f.id);
      values[f.id] = el ? el.value.trim() : "";
    });
    studioCloseDialog();
    await onConfirm(values);
  };
  root.onmousedown = (ev) => {
    if (ev.target === root) studioCloseDialog();
  };
  document.addEventListener("keydown", studioDialogKey);
  setTimeout(() => {
    const first = fields.length
      ? document.getElementById(fields[0].id)
      : root.querySelector("[data-dialog-confirm]");
    if (first) first.focus();
  }, 0);
}

async function studioRefreshReleaseView(project) {
  if (studioState.mode === "releases") {
    await studioShowReleases();
  } else if (studioState.currentProject && studioState.currentProject.id === project.id) {
    await studioShowProject(project.id);
  } else {
    await studioShowReleases();
  }
}

async function studioPublishRelease(version, projectId) {
  const project = projectId ? { id: projectId } : studioState.currentProject;
  if (!project || !project.id) {
    toast("Open a project first");
    return;
  }
  studioConfirmDialog({
    title: `Publish ${version}`,
    message: "The release gate must be green. Publishing locks the manifest and generates the report.",
    fields: [{ id: "dialog-approver", label: "Published by *", value: "Studio Owner" }],
    confirmLabel: "Publish release",
    onConfirm: async (values) => {
      const approver = values["dialog-approver"] || "";
      if (!approver) {
        toast("Published-by name is required");
        return;
      }
      busySet("release-publish", true, "indeterminate", 0, `Publishing ${version}…`);
      try {
        const published = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/releases/${encodeURIComponent(version)}/publish`, {
          method: "POST", body: JSON.stringify({ published_by: approver })
        });
        const report = published.report || {};
        toast(`Release ${version} ${published.status} · report ${report.id || "pending"}`);
        await studioRefreshReleaseView(project);
      } catch (err) {
        toast("Publish failed: " + err.message);
      } finally {
        busySet("release-publish", false);
      }
    }
  });
}

async function studioGodotMacosVerify() {
  const project = studioState.currentProject;
  if (!project || !project.id) {
    toast("Open a project first");
    return;
  }
  if (!confirm("Verify the packaged macOS .app bundle structure?")) return;
  busySet("godot-macos-verify", true, "indeterminate", 0, "Verifying macOS bundle.");
  try {
    const result = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/godot/macos-verify`, {
      method: "POST", body: "{}"
    });
    toast(`macOS bundle ${result.ok ? "verified" : "failed"} · ${result.macho} · universal ${result.universal} · signed ${result.signed} · notarized ${result.notarized}`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("macOS verification failed: " + err.message);
  } finally {
    busySet("godot-macos-verify", false);
  }
}

async function studioVerifyRelease(version, platform) {
  const project = studioState.currentProject;
  if (!project || !project.id) {
    toast("Open a project first");
    return;
  }
  const target = platform || "windows";
  if (!confirm(`Unpack and run the published ${target} artifact for ${version}?`)) return;
  busySet("release-verify", true, "indeterminate", 0, `Verifying ${version} ${target}.`);
  try {
    const result = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/releases/${encodeURIComponent(version)}/verify`, {
      method: "POST", body: JSON.stringify({ platform: target })
    });
    toast(`Shipped ${target} verification ${result.ok ? "passed" : "failed"} · ${result.engine} · ${result.duration_seconds}s`);
    await studioRefreshReleaseView(project);
  } catch (err) {
    toast("Verification failed: " + err.message);
  } finally {
    busySet("release-verify", false);
  }
}

async function studioPlayRelease(version, platform) {
  const project = studioState.currentProject;
  if (!project || !project.id) {
    toast("Open a project first");
    return;
  }
  const target = platform || "linux";
  if (!confirm(`Run the published ${target} artifact and autoplay the quest?`)) return;
  busySet("release-play", true, "indeterminate", 0, `Playing ${version} ${target}.`);
  try {
    const result = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/releases/${encodeURIComponent(version)}/play`, {
      method: "POST", body: JSON.stringify({ platform: target })
    });
    const final = result.final || {};
    toast(`Shipped ${target} live run ${result.ok ? "passed" : "failed"} · quest ${final.quest ?? "?"} · ${result.calls} calls`);
    await studioRefreshReleaseView(project);
  } catch (err) {
    toast("Live verification failed: " + err.message);
  } finally {
    busySet("release-play", false);
  }
}

async function studioArchiveRelease(version, projectId) {
  const project = projectId ? { id: projectId } : studioState.currentProject;
  if (!project || !project.id) {
    toast("Open a project first");
    return;
  }
  studioConfirmDialog({
    title: `Archive ${version}`,
    message: "The release stays downloadable but cannot be published again.",
    confirmLabel: "Archive release",
    onConfirm: async () => {
      try {
        const archived = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/releases/${encodeURIComponent(version)}/archive`, {
          method: "POST", body: "{}"
        });
        toast(`Release ${version} ${archived.status}`);
        await studioRefreshReleaseView(project);
      } catch (err) {
        toast("Archive failed: " + err.message);
      }
    }
  });
}

async function studioRouteSkills() {
  const project = studioState.currentProject;
  if (!project) return;
  const query = ((document.getElementById("skills-query") || {}).value || "").trim();
  const limit = Math.max(1, Math.min(8, Number((document.getElementById("skills-limit") || {}).value || 4)));
  if (!query) {
    toast("Enter a design or implementation request");
    return;
  }
  busySet("skills", true, "indeterminate", 0, "Routing gamedev skills…");
  try {
    const result = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/skills/context?q=${encodeURIComponent(query)}&limit=${limit}`
    );
    studioState.skillsContext = result;
    studioRenderProject();
    toast(`Loaded ${(result.skills || []).length} skill(s) for ${result.engine || "unknown"}`);
  } catch (err) {
    toast("Skill routing failed: " + err.message);
  } finally {
    busySet("skills", false);
  }
}

async function studioSaveSkillPrefs() {
  const project = studioState.currentProject;
  if (!project) return;
  const splitIds = (id) => (((document.getElementById(id) || {}).value || "")
    .split(/[\s,]+/).map((item) => item.trim()).filter(Boolean));
  const pinned = splitIds("skills-pinned");
  const ignored = splitIds("skills-ignored");
  const query = ((document.getElementById("skills-query") || {}).value || "").trim();
  const limit = Math.max(1, Math.min(8, Number((document.getElementById("skills-limit") || {}).value || 4)));
  busySet("skills", true, "indeterminate", 0, "Saving skill preferences…");
  try {
    const saved = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/skills/preferences`,
      { method: "PUT", body: JSON.stringify({ pinned, ignored, updated_by: "Studio" }) }
    );
    studioState.skillPrefs = saved;
    if (query) {
      studioState.skillsContext = await studioFetch(
        `/api/projects/${encodeURIComponent(project.id)}/skills/context?q=${encodeURIComponent(query)}&limit=${limit}`
      );
    }
    studioRenderProject();
    toast(`Skill preferences saved: ${pinned.length} pinned, ${ignored.length} ignored`);
  } catch (err) {
    toast("Could not save skill preferences: " + err.message);
  } finally {
    busySet("skills", false);
  }
}

async function studioCopySkillsContext() {
  const context = (studioState.skillsContext || {}).context || "";
  if (!context) {
    toast("Route a request first");
    return;
  }
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(context);
    } else {
      const area = document.createElement("textarea");
      area.value = context;
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.appendChild(area);
      area.focus();
      area.select();
      const ok = document.execCommand("copy");
      document.body.removeChild(area);
      if (!ok) throw new Error("copy failed");
    }
    toast("Skill context copied");
  } catch (err) {
    toast("Copy failed; select the Prompt context textarea instead");
  }
}

async function studioGenerateAssetPlan(useProvider = true) {
  const project = studioState.currentProject;
  if (!project) return;
  busySet("asset-plan", true, "indeterminate", 0,
    useProvider ? "Searching DEX and ranking candidates." : "Searching DEX for candidates.");
  try {
    const plan = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/asset-plan`,
      { method: "POST", body: JSON.stringify({
          reference_board_id: studioState.referenceBoard ? studioState.referenceBoard.id : null,
          limit: 3,
          use_provider: useProvider === true
      }) }
    );
    studioState.assetPlan = plan;
    studioState.assetPlans = [plan, ...(studioState.assetPlans || [])].slice(0, 10);
    studioRenderProject();
    toast(`Asset plan ${plan.id}: ${plan.summary.dex_matches} DEX matches, ${plan.summary.gaps} gaps`);
  } catch (err) {
    toast("Asset plan failed: " + err.message);
  } finally {
    busySet("asset-plan", false);
  }
}

async function studioSelectAsset(planId, needId, assetId) {
  const project = studioState.currentProject;
  if (!project) return;
  const selectedBy = window.prompt("Selected by", "Art Director");
  if (!selectedBy) return;
  try {
    const plan = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/asset-plan/${encodeURIComponent(planId)}/select`,
      { method: "POST", body: JSON.stringify({
          need_id: needId, asset_id: assetId, selected_by: selectedBy
      }) }
    );
    studioState.assetPlan = plan;
    studioState.assetPlans = (studioState.assetPlans || []).map((item) =>
      item.id === plan.id ? plan : item);
    studioRenderProject();
    toast(`Selected DEX asset ${assetId}`);
  } catch (err) {
    toast("Asset selection failed: " + err.message);
  }
}

async function studioReplaceDex(planId, needId) {
  const project = studioState.currentProject;
  if (!project) return;
  const assetId = window.prompt("DEX catalogue asset ID", "");
  if (!assetId) return;
  const selectedBy = window.prompt("Selected by", "Art Director");
  if (!selectedBy) return;
  const note = window.prompt("Replacement note", "Better semantic match.") || "";
  try {
    const plan = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/asset-plan/${encodeURIComponent(planId)}/needs/${encodeURIComponent(needId)}/replace`,
      { method: "POST", body: JSON.stringify({
          asset_id: assetId, selected_by: selectedBy, note
      }) }
    );
    studioState.assetPlan = plan;
    studioState.assetPlans = (studioState.assetPlans || []).map((item) =>
      item.id === plan.id ? plan : item);
    studioRenderProject();
    toast(`Replaced ${needId} with DEX asset ${assetId}`);
  } catch (err) {
    toast("Asset replacement failed: " + err.message);
  }
}

async function studioRejectDex(planId, needId) {
  const project = studioState.currentProject;
  if (!project) return;
  const rejectedBy = window.prompt("Rejected by", "Art Director");
  if (!rejectedBy) return;
  const reason = window.prompt("Reason for rejecting this match", "Semantic mismatch.");
  if (!reason) return;
  try {
    const plan = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/asset-plan/${encodeURIComponent(planId)}/needs/${encodeURIComponent(needId)}/reject`,
      { method: "POST", body: JSON.stringify({
          rejected_by: rejectedBy, reason
      }) }
    );
    studioState.assetPlan = plan;
    studioState.assetPlans = (studioState.assetPlans || []).map((item) =>
      item.id === plan.id ? plan : item);
    studioRenderProject();
    toast(`${needId} is now a generation gap`);
  } catch (err) {
    toast("Asset rejection failed: " + err.message);
  }
}

async function studioAcceptAssetPlan() {
  const project = studioState.currentProject;
  const plan = studioState.assetPlan;
  if (!project || !plan) return;
  const acceptedBy = window.prompt("Accepted by", "Studio Owner");
  if (!acceptedBy) return;
  try {
    const accepted = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/asset-plan/${encodeURIComponent(plan.id)}/accept`,
      { method: "POST", body: JSON.stringify({
          accepted_by: acceptedBy,
          note: "Provisional acceptance; open questions carried into generation."
      }) }
    );
    studioState.assetPlan = accepted;
    studioState.assetPlans = (studioState.assetPlans || []).map((item) =>
      item.id === accepted.id ? accepted : item);
    studioRenderProject();
    toast(`Plan accepted: ${accepted.accepted_selections} recommendation(s) selected`);
  } catch (err) {
    toast("Plan acceptance failed: " + err.message);
  }
}

async function studioCastDex(planId, needId) {
  const project = studioState.currentProject;
  if (!project) return;
  const castBy = window.prompt("Cast as", "Studio Owner");
  if (!castBy) return;
  busySet("asset-plan", true, "indeterminate", 0, "Casting DEX asset.");
  try {
    const result = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/asset-plan/${encodeURIComponent(planId)}/cast-dex`,
      { method: "POST", body: JSON.stringify({
          need_ids: [needId], cast_by: castBy
      }) }
    );
    if (result.plan) {
      studioState.assetPlan = result.plan;
      studioState.assetPlans = (studioState.assetPlans || []).map((item) =>
        item.id === result.plan.id ? result.plan : item);
    }
    studioRenderProject();
    if (result.cast && result.cast.length) {
      toast(`Cast ${result.cast[0].entry_id} in revision ${result.revision.revision}`);
    } else {
      const why = (result.skipped || []).map((item) => item.reason).join("; ");
      toast("Not cast: " + (why || "already cast"));
    }
  } catch (err) {
    toast("DEX cast failed: " + err.message);
  } finally {
    busySet("asset-plan", false);
  }
}

async function studioGenerateGap(planId, needId) {
  const project = studioState.currentProject;
  if (!project) return;
  const plan = studioState.assetPlan || {};
  const need = (plan.needs || []).find((item) => item.id === needId);
  const category = String((need && need.category) || "").toLowerCase();
  const isTexture = ["texture", "material"].includes(category);
  const is3D = ["3d", "model", "prop"].includes(category);
  const approvedBy = window.prompt("Generate and approve as", "Studio Owner");
  if (!approvedBy) return;
  let body = { approved_by: approvedBy };
  if (isTexture) {
    const costRaw = window.prompt("Estimated cost USD", "0.10");
    if (costRaw === null) return;
    body = {
      ...body,
      estimated_cost: Math.max(0.01, Number(costRaw) || 0.10),
      resolution: "1k",
      seamless: true,
      tile_size: 1024
    };
  } else if (is3D) {
    const costRaw = window.prompt("Estimated cost USD (Meshy 3D generation is $0.672)", "0.672");
    if (costRaw === null) return;
    body = {
      ...body,
      estimated_cost: Math.max(0.01, Number(costRaw) || 0.672),
      mode: "full",
      geometry_resolution: "standard",
      texture_resolution: "2k",
      should_remesh: false,
      target_height: 1.2
    };
  } else {
    const durationRaw = window.prompt("Duration seconds (1-22)", "5");
    if (!durationRaw) return;
    const duration = Math.max(1, Math.min(22, Number(durationRaw) || 5));
    body = {
      ...body,
      duration_seconds: duration,
      estimated_cost: Number((duration * 0.01).toFixed(4))
    };
  }
  busySet("asset-plan", true, "indeterminate", 0,
    isTexture ? "Generating seamless texture."
      : (is3D ? "Generating and normalising 3D model. This can take several minutes."
        : "Generating gap audio."));
  try {
    const result = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/asset-plan/${encodeURIComponent(planId)}/needs/${encodeURIComponent(needId)}/generate`,
      { method: "POST", body: JSON.stringify(body) }
    );
    studioState.assetPlan = result.plan;
    studioState.assetPlans = (studioState.assetPlans || []).map((item) =>
      item.id === result.plan.id ? result.plan : item);
    studioRenderProject();
    toast(`Generated ${result.asset.asset_id} with ${result.model}`);
  } catch (err) {
    toast("Gap generation failed: " + err.message);
  } finally {
    busySet("asset-plan", false);
  }
}

async function studioLoadAssetPlan(planId) {
  const project = studioState.currentProject;
  if (!project || !planId) return;
  try {
    const plan = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/asset-plan/${encodeURIComponent(planId)}`
    );
    studioState.assetPlan = plan;
    studioRenderProject();
    toast(`Loaded ${planId}`);
  } catch (err) {
    toast("Could not load asset plan: " + err.message);
  }
}

async function studioGenerateReferenceBoard() {
  const project = studioState.currentProject;
  if (!project) return;
  const prompt = ((document.getElementById("reference-prompt") || {}).value || "").trim();
  if (!prompt) {
    toast("Describe the visual direction first");
    return;
  }
  const count = Math.max(1, Math.min(4, Number((document.getElementById("reference-count") || {}).value || 3)));
  const aspect = ((document.getElementById("reference-aspect") || {}).value || "16:9");
  const resolution = ((document.getElementById("reference-resolution") || {}).value || "1k");
  busySet("reference-board", true, "indeterminate", 0, "Generating reference images.");
  try {
    const board = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/reference-board`,
      { method: "POST", body: JSON.stringify({
          prompt, count, aspect_ratio: aspect, resolution,
          estimated_cost: Number((count * 0.02).toFixed(4))
      }) }
    );
    studioState.referenceBoard = board;
    studioState.referenceBoards = [board, ...(studioState.referenceBoards || [])].slice(0, 10);
    studioRenderProject();
    toast(`Reference board ${board.id} generated (${board.images.length} image(s))`);
  } catch (err) {
    toast("Reference generation failed: " + err.message);
  } finally {
    busySet("reference-board", false);
  }
}

async function studioApproveReference(boardId, imageId) {
  const project = studioState.currentProject;
  if (!project) return;
  const approvedBy = window.prompt("Approved by", "Studio Owner");
  if (!approvedBy) return;
  busySet("reference-board", true, "indeterminate", 0, "Approving reference.");
  try {
    const board = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/reference-board/${encodeURIComponent(boardId)}/approve`,
      { method: "POST", body: JSON.stringify({ image_id: imageId, approved_by: approvedBy }) }
    );
    studioState.referenceBoard = board;
    studioState.referenceBoards = (studioState.referenceBoards || []).map((item) =>
      item.id === board.id ? board : item);
    studioRenderProject();
    toast(`Reference ${imageId} approved`);
  } catch (err) {
    toast("Reference approval failed: " + err.message);
  } finally {
    busySet("reference-board", false);
  }
}

async function studioLoadReferenceBoard(boardId) {
  const project = studioState.currentProject;
  if (!project || !boardId) return;
  try {
    const board = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/reference-board/${encodeURIComponent(boardId)}`
    );
    studioState.referenceBoard = board;
    studioRenderProject();
    toast(`Loaded ${boardId}`);
  } catch (err) {
    toast("Could not load reference board: " + err.message);
  }
}

async function studioGeneratePlan() {
  const project = studioState.currentProject;
  if (!project) return;
  const intent = ((document.getElementById("plan-intent") || {}).value || "").trim();
  if (!intent) {
    toast("Describe the game intent first");
    return;
  }
  const status = studioState.planRoomStatus || {};
  const targets = ((document.getElementById("plan-targets") || {}).value || "windows")
    .split(",").map((item) => item.trim().toLowerCase()).filter(Boolean);
  const autoCapabilities = ((document.getElementById("plan-capabilities-auto") || {}).checked) !== false;
  const selectedCapabilities = Array.from(document.querySelectorAll(".plan-capability-check:checked"))
    .map((item) => item.value);
  const payload = {
    intent,
    scope: ((document.getElementById("plan-scope") || {}).value || "vertical_slice"),
    target_platforms: targets.length ? targets : ["windows"],
    timeline_weeks: Math.max(1, Number((document.getElementById("plan-weeks") || {}).value || 12)),
    team_size: Math.max(1, Number((document.getElementById("plan-team") || {}).value || 4)),
    engine_preference: ((document.getElementById("plan-engine") || {}).value || "") || null,
    auto_capabilities: autoCapabilities,
    capabilities: autoCapabilities ? null : selectedCapabilities,
    capability_modules: {},
    estimated_cost: Number((document.getElementById("plan-cost") || {}).value || 0),
    use_provider: !!status.configured
  };
  busySet("plan-room", true, "indeterminate", 0, "Generating plan.");
  try {
    const plan = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/plan-room/plans`,
      { method: "POST", body: JSON.stringify(payload) }
    );
    studioState.planRoomLatest = plan;
    studioState.planRoomPlans = [plan, ...(studioState.planRoomPlans || [])].slice(0, 10);
    studioState.planRoomStatus = Object.assign({}, status, {
      plan_count: Number(status.plan_count || 0) + 1
    });
    studioRenderProject();
    toast(`Plan ${plan.id} generated (${plan.source || "local"})`);
  } catch (err) {
    toast("Plan generation failed: " + err.message);
  } finally {
    busySet("plan-room", false);
  }
}

async function studioLoadPlan(planId) {
  const project = studioState.currentProject;
  if (!project || !planId) return;
  try {
    const plan = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/plan-room/plans/${encodeURIComponent(planId)}`
    );
    studioState.planRoomLatest = plan;
    studioRenderProject();
    toast(`Loaded ${planId}`);
  } catch (err) {
    toast("Could not load the plan: " + err.message);
  }
}

async function studioApprovePlan(planId) {
  const project = studioState.currentProject;
  if (!project || !planId) return;
  const approvedBy = ((document.getElementById("plan-approved-by") || {}).value || "").trim();
  if (!approvedBy) {
    toast("Enter who is approving the plan");
    return;
  }
  busySet("plan-room", true, "indeterminate", 0, "Approving plan.");
  try {
    const plan = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/plan-room/plans/${encodeURIComponent(planId)}/approve`,
      { method: "POST", body: JSON.stringify({ approved_by: approvedBy }) }
    );
    studioState.planRoomLatest = plan;
    studioState.planRoomPlans = (studioState.planRoomPlans || []).map((item) =>
      item.id === plan.id ? plan : item);
    studioRenderProject();
    toast(`Plan ${plan.id} approved`);
  } catch (err) {
    toast("Plan approval failed: " + err.message);
  } finally {
    busySet("plan-room", false);
  }
}

async function studioApplyPlan(planId) {
  const project = studioState.currentProject;
  if (!project || !planId) return;
  const appliedBy = ((document.getElementById("plan-applied-by") || {}).value || "").trim();
  if (!appliedBy) {
    toast("Enter who is applying the plan");
    return;
  }
  if (!confirm(`Apply ${planId} to a new draft revision? The current revision stays intact.`)) {
    return;
  }
  busySet("plan-room", true, "indeterminate", 0, "Applying plan to a new revision.");
  try {
    const result = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/plan-room/plans/${encodeURIComponent(planId)}/apply`,
      { method: "POST", body: JSON.stringify({ applied_by: appliedBy }) }
    );
    const auditStatus = (result.audit && result.audit.status) || result.audit_error || "not run";
    toast(`Plan applied to revision ${result.revision.revision}; audit ${auditStatus}`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Plan apply failed: " + err.message);
  } finally {
    busySet("plan-room", false);
  }
}

async function studioUpdatePlanAssembly(planId) {
  const project = studioState.currentProject;
  if (!project || !planId) return;
  const checks = Array.from(document.querySelectorAll(".assembly-cap-check:checked"));
  const capabilities = checks.map((item) => item.dataset.capability).filter(Boolean);
  const selected = new Set(capabilities);
  const modules = {};
  Array.from(document.querySelectorAll(".assembly-module-select")).forEach((item) => {
    const capability = item.dataset.capability;
    if (selected.has(capability) && item.value) modules[capability] = item.value;
  });
  busySet("plan-room", true, "indeterminate", 0, "Updating assembly.");
  try {
    const plan = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/plan-room/plans/${encodeURIComponent(planId)}/assembly`,
      { method: "POST", body: JSON.stringify({ capabilities, modules }) }
    );
    studioState.planRoomLatest = plan;
    studioState.planRoomPlans = (studioState.planRoomPlans || []).map((item) =>
      item.id === plan.id ? plan : item);
    studioRenderProject();
    const assembly = plan.capability_plan || {};
    toast(`Assembly ${assembly.status || "updated"}: ${(assembly.capabilities || []).length} capabilities`);
  } catch (err) {
    toast("Assembly update failed: " + err.message);
  } finally {
    busySet("plan-room", false);
  }
}

async function studioGenerateDesignBrief() {
  const project = studioState.currentProject;
  if (!project) return;
  const query = ((document.getElementById("skills-query") || {}).value || "").trim();
  const limit = Math.max(1, Math.min(8, Number((document.getElementById("skills-limit") || {}).value || 4)));
  const cost = Number((document.getElementById("design-cost") || {}).value || 0);
  const status = studioState.designStatus || {};
  if (!query) {
    toast("Enter a design request first");
    return;
  }
  if (!status.configured) {
    toast("Configure the designer provider key in Settings first");
    return;
  }
  if (status.mode === "paid" && !(cost > 0)) {
    toast("Enter an estimated cost for the paid designer route");
    return;
  }
  busySet("design-brief", true, "indeterminate", 0, "Generating design brief…");
  try {
    const result = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/design-brief`,
      {
        method: "POST",
        body: JSON.stringify({ query, limit, max_tokens: 1400, estimated_cost: cost })
      }
    );
    studioState.designBrief = result;
    studioState.designBriefs = [{
      id: result.id,
      revision: result.revision,
      created_at: result.created_at,
      skill_ids: result.skill_ids || [],
      provider: result.provider,
      model: result.model
    }, ...(studioState.designBriefs || [])].slice(0, 10);
    studioRenderProject();
    toast(`Design brief ${result.id} generated`);
  } catch (err) {
    toast("Design brief failed: " + err.message);
  } finally {
    busySet("design-brief", false);
  }
}

async function studioLoadDesignBrief(briefId) {
  const project = studioState.currentProject;
  if (!project || !briefId) return;
  try {
    const brief = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/design-briefs/${encodeURIComponent(briefId)}`
    );
    studioState.designBrief = brief;
    studioRenderProject();
    toast(`Loaded ${briefId}`);
  } catch (err) {
    toast("Could not load design brief: " + err.message);
  }
}

async function studioRefreshDesignDiff() {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    const diff = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/design-brief-diff`
    );
    studioState.designDiff = diff;
    studioRenderProject();
    const summary = diff.summary || {};
    toast(`Diff refreshed: ${summary.changed || 0} changed, ${summary.missing_brief || 0} missing brief`);
  } catch (err) {
    toast("Could not refresh the brief diff: " + err.message);
  }
}

async function studioSaveDesignBrief() {
  const project = studioState.currentProject;
  const brief = studioState.designBrief;
  if (!project || !brief) {
    toast("Generate or load a design brief first");
    return;
  }
  const featureId = ((document.getElementById("design-feature") || {}).value || "").trim();
  if (!featureId) {
    toast("Choose a feature for the design note");
    return;
  }
  if (!confirm(`Save ${brief.id} as the design note for ${featureId}? This creates a new draft revision.`)) {
    return;
  }
  busySet("design-brief", true, "indeterminate", 0, "Saving the design note…");
  try {
    const saved = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/design-briefs/${encodeURIComponent(brief.id)}/save`,
      { method: "POST", body: JSON.stringify({ feature_id: featureId }) }
    );
    toast(`Design note saved to revision ${saved.revision}; rerun the audit and approve it`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Could not save the design note: " + err.message);
  } finally {
    busySet("design-brief", false);
  }
}

async function studioStartLiveTest() {
  const project = studioState.currentProject;
  if (!project) return;
  const seconds = Number((document.getElementById("live-seconds") || {}).value || 20);
  const policy = (document.getElementById("live-policy") || {}).value || "scripted";
  const headless = Boolean((document.getElementById("live-headless") || {}).checked);
  const record = !headless && Boolean((document.getElementById("live-record") || {}).checked);
  const bridge = ((document.getElementById("live-bridge") || {}).value || "").trim();
  const summary = `${seconds}s live playtest (${policy}${headless ? ", headless" : ""}${record ? ", recorded" : ", not recorded"})`;
  if (!confirm(`Start a ${summary}? ${headless ? "The game runs in batchmode without a window." : "The game window takes over the screen while it runs."}`)) return;
  busySet("live-test", true, "indeterminate", 0, "Running live playtest…");
  try {
    const run = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/live-test`, {
      method: "POST",
      body: JSON.stringify({ seconds, record, policy, bridge_url: bridge || null, headless })
    });
    const video = run.video || {};
    toast(`Live test ${run.run_id} · ${(run.actions || []).length} actions` +
          (video.path ? ` · ${video.duration_seconds}s video` : " · no recording"));
    await studioShowProject(project.id);
  } catch (err) {
    toast("Live test failed: " + err.message);
  } finally {
    busySet("live-test", false);
  }
}

async function studioCreateCinematic() {
  const project = studioState.currentProject;
  if (!project) return;
  const title = ((document.getElementById("cinematic-title") || {}).value || "").trim() || "Outpost Flyover";
  const type = (document.getElementById("cinematic-type") || {}).value || "flyover";
  busySet("cinematic", true, "indeterminate", 0, "Creating cinematic spec and animatic.");
  try {
    const data = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/cinematics`, {
      method: "POST",
      body: JSON.stringify({ title, type, template: type })
    });
    toast(`Cinematic ${data.cinematic.id} created.`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Could not create cinematic: " + err.message);
  } finally {
    busySet("cinematic", false);
  }
}

async function studioImportVoxCinematic() {
  const project = studioState.currentProject;
  if (!project) return;
  const value = (id) => ((document.getElementById(id) || {}).value || "").trim();
  const sourceVideo = value("vox-video");
  const sourceBeats = value("vox-beats");
  if (!sourceVideo || !sourceBeats) {
    toast("Both final.mp4 and beats.json paths are required.");
    return;
  }
  busySet("cinematic", true, "indeterminate", 0, "Importing vox-director explainer.");
  try {
    const data = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/cinematics/import-vox`, {
      method: "POST",
      body: JSON.stringify({
        source_video: sourceVideo,
        source_beats: sourceBeats,
        source_poster: value("vox-poster") || null,
        title: value("vox-title") || null,
        topic: value("vox-topic") || null
      })
    });
    toast(`Imported ${data.cinematic.id}: ${data.cinematic.video_bytes} B.`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Could not import the vox explainer: " + err.message);
  } finally {
    busySet("cinematic", false);
  }
}

async function studioBuildCinematic(cinematicId) {
  const project = studioState.currentProject;
  if (!project) return;
  busySet("cinematic", true, "indeterminate", 0, "Rebuilding animatic and render script.");
  try {
    await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/cinematics/${encodeURIComponent(cinematicId)}/build`, {
      method: "POST",
      body: "{}"
    });
    toast(`Cinematic ${cinematicId} rebuilt.`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Cinematic build failed: " + err.message);
  } finally {
    busySet("cinematic", false);
  }
}

async function studioRenderCinematic(cinematicId) {
  const project = studioState.currentProject;
  if (!project) return;
  if (!confirm(`Render cinematic ${cinematicId} with Blender? This can take several minutes.`)) return;
  busySet("cinematic", true, "indeterminate", 0, "Rendering cinematic with Blender. This can take several minutes.");
  try {
    const data = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/cinematics/${encodeURIComponent(cinematicId)}/render`, {
      method: "POST",
      body: JSON.stringify({})
    });
    const evidence = data.evidence || {};
    const frames = evidence.frames || {};
    const video = evidence.video || {};
    toast(`Cinematic ${cinematicId} rendered ${frames.rendered || "?"}/${frames.expected || "?"} frames` +
          (video.bytes ? ` · ${(video.bytes / (1024 * 1024)).toFixed(1)} MB` : ""));
    await studioShowProject(project.id);
  } catch (err) {
    toast("Cinematic render failed: " + err.message);
  } finally {
    busySet("cinematic", false);
  }
}

async function studioQueueCinematic(cinematicId) {
  const project = studioState.currentProject;
  if (!project) return;
  const select = document.getElementById("cinematic-queue-id");
  const id = cinematicId || (select ? select.value : "");
  if (!id) {
    toast("Choose a cinematic to queue.");
    return;
  }
  const atInput = document.getElementById("cinematic-queue-at");
  const atValue = atInput ? atInput.value : "";
  let scheduledAt = null;
  if (atValue) {
    const moment = new Date(atValue);
    if (Number.isNaN(moment.getTime())) {
      toast("The schedule time is invalid.");
      return;
    }
    scheduledAt = moment.toISOString();
  }
  const voiceBox = document.getElementById("cinematic-queue-voice");
  const musicBox = document.getElementById("cinematic-queue-music");
  const packBox = document.getElementById("cinematic-queue-pack");
  busySet("cinematic", true, "indeterminate", 0, "Queueing the cinematic render.");
  try {
    const data = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/cinematics/${encodeURIComponent(id)}/queue`, {
      method: "POST",
      body: JSON.stringify({
        scheduled_at: scheduledAt,
        voice: voiceBox ? voiceBox.checked : true,
        music: musicBox ? musicBox.checked : true,
        pack: packBox ? packBox.checked : false
      })
    });
    const job = data.job || {};
    toast(`Queued ${job.job_id || id}${job.scheduled_at ? ` for ${String(job.scheduled_at).replace("T", " ").slice(0, 19)}` : ""}.`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Could not queue the cinematic: " + err.message);
  } finally {
    busySet("cinematic", false);
  }
}

async function studioBuildCinematicPack(cinematicId) {
  const project = studioState.currentProject;
  if (!project || !cinematicId) return;
  busySet("cinematic", true, "indeterminate", 0, "Building the local delivery pack.");
  try {
    const data = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/cinematics/${encodeURIComponent(cinematicId)}/packs`, {
      method: "POST", body: "{}"
    });
    const manifest = data.manifest || {};
    toast(`${data.reused ? "Reused" : "Built"} ${manifest.id || "pack"} with ${(manifest.files || []).length} file(s).`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Could not build the delivery pack: " + err.message);
  } finally {
    busySet("cinematic", false);
  }
}

async function studioPublishPack(packId, cinematicId) {
  const details = document.getElementById("studio-cinematic-publish-form");
  const select = document.getElementById("publish-pack");
  if (select && packId) {
    select.value = packId;
    select.dataset.cinematicFallback = cinematicId || "";
  }
  if (details) {
    details.open = true;
    details.scrollIntoView({ block: "center", behavior: "smooth" });
  }
  toast(packId
    ? "Fill in the approver and approval note, then schedule the publish."
    : "Choose an approved pack to publish.");
}

async function studioSchedulePublish() {
  const project = studioState.currentProject;
  if (!project) return;
  const select = document.getElementById("publish-pack");
  const packId = select ? select.value : "";
  const option = select && select.selectedOptions ? select.selectedOptions[0] : null;
  const cinematicId = (option && option.dataset ? option.dataset.cinematic : "")
    || (select && select.dataset ? select.dataset.cinematicFallback : "");
  const platformBox = document.getElementById("publish-platform");
  const accountBox = document.getElementById("publish-account");
  const approverBox = document.getElementById("publish-approver");
  const noteBox = document.getElementById("publish-note");
  const confirmBox = document.getElementById("publish-confirm");
  const atInput = document.getElementById("publish-at");
  const platform = platformBox ? platformBox.value : "local_review";
  const account = ((accountBox || {}).value || "").trim();
  const approvedBy = ((approverBox || {}).value || "").trim();
  const note = ((noteBox || {}).value || "").trim();
  if (!packId || !cinematicId) {
    toast("Choose an approved pack first.");
    return;
  }
  if (!approvedBy) {
    toast("Name the approver before scheduling the publish.");
    return;
  }
  if (note.length < 3) {
    toast("Add an approval note of at least 3 characters.");
    return;
  }
  if (!confirmBox || !confirmBox.checked) {
    toast("Confirm the approval and destination before scheduling.");
    return;
  }
  const atValue = atInput ? atInput.value : "";
  let scheduledAt = null;
  if (atValue) {
    const moment = new Date(atValue);
    if (Number.isNaN(moment.getTime())) {
      toast("The publish schedule time is invalid.");
      return;
    }
    scheduledAt = moment.toISOString();
  }
  busySet("cinematic", true, "indeterminate", 0, "Scheduling the publish.");
  try {
    const data = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/cinematics/${encodeURIComponent(cinematicId)}/packs/${encodeURIComponent(packId)}/publish`, {
      method: "POST",
      body: JSON.stringify({
        confirm: true,
        platform,
        account,
        approved_by: approvedBy,
        approval_note: note,
        scheduled_at: scheduledAt
      })
    });
    const job = data.job || {};
    toast(`Scheduled publish ${job.job_id || packId} (${job.platform || platform}).`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Could not schedule the publish: " + err.message);
  } finally {
    busySet("cinematic", false);
  }
}

async function studioPublishReceipt(jobId) {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    const data = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/cinematic-publishes/${encodeURIComponent(jobId)}`);
    const receipt = data.receipt || data.job || data;
    studioState.cinematicLog = {
      job_id: jobId,
      tail: JSON.stringify(receipt, null, 2)
    };
    studioRenderProject();
    toast(`Receipt for ${jobId} loaded below the queue.`);
  } catch (err) {
    toast("Could not read the publish receipt: " + err.message);
  }
}

async function studioRefreshCinematicQueue() {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    studioState.cinematicQueue = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/cinematic-queue`);
    studioState.cinematicPublishes = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/cinematic-publishes`)
      .catch(() => ({ publishes: [], receipts: [], stats: {} }));
    studioRenderProject();
  } catch (err) {
    toast("Could not refresh the cinematic queue: " + err.message);
  }
}

async function studioCancelCinematicJob(jobId) {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/cinematic-queue/${encodeURIComponent(jobId)}/cancel`, {
      method: "POST", body: "{}"
    });
    toast(`Cancel requested for ${jobId}.`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Could not cancel the job: " + err.message);
  }
}

async function studioRetryCinematicJob(jobId) {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/cinematic-queue/${encodeURIComponent(jobId)}/retry`, {
      method: "POST", body: "{}"
    });
    toast(`Retried ${jobId}.`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Could not retry the job: " + err.message);
  }
}

async function studioCinematicLog(jobId) {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    const data = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/cinematic-queue/${encodeURIComponent(jobId)}`);
    studioState.cinematicLog = { job_id: jobId, tail: data.log_tail || "" };
    studioRenderProject();
  } catch (err) {
    toast("Could not read the job log: " + err.message);
  }
}

async function studioSaveJevKey() {
  const project = studioState.currentProject;
  const input = document.getElementById("jev-key");
  const apiKey = ((input || {}).value || "").trim();
  if (!apiKey) {
    toast("Paste a TypeSafe API key first");
    return;
  }
  busySet("live-test", true, "indeterminate", 0, "Saving the Jev key…");
  try {
    await studioFetch("/api/jev/key", {
      method: "POST",
      body: JSON.stringify({ api_key: apiKey })
    });
    toast("Jev key saved (encrypted, server-side)");
    if (project) await studioShowProject(project.id);
  } catch (err) {
    toast("Could not save the Jev key: " + err.message);
  } finally {
    busySet("live-test", false);
  }
}

async function studioRemoveJevKey() {
  const project = studioState.currentProject;
  if (!confirm("Remove the stored TypeSafe key?")) return;
  try {
    await studioFetch("/api/jev/key", { method: "DELETE" });
    toast("Jev key removed");
    if (project) await studioShowProject(project.id);
  } catch (err) {
    toast("Could not remove the Jev key: " + err.message);
  }
}

async function studioCheckJev() {
  const project = studioState.currentProject;
  busySet("live-test", true, "indeterminate", 0, "Checking the Jev key…");
  try {
    const result = await studioFetch("/api/jev/check", { method: "POST", body: "{}" });
    const models = (result.models || []).join(", ") || "none listed";
    toast(`Jev key OK · ${models}`);
  } catch (err) {
    toast("Jev check failed: " + err.message);
  } finally {
    busySet("live-test", false);
    if (project) await studioShowProject(project.id);
  }
}

async function studioRunReleaseGate(version) {
  const project = studioState.currentProject;
  if (!project) return;
  busySet("release-gate", true, "indeterminate", 0, `Running release gate for ${version}…`);
  try {
    const gate = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/releases/${encodeURIComponent(version)}/gate`, {
      method: "POST", body: "{}"
    });
    const failed = (gate.checks || []).filter((c) => c.status === "fail").map((c) => c.id);
    toast(`Gate ${gate.status} · ${(gate.checks || []).filter((c) => c.status === "pass").length}/${(gate.checks || []).length} pass` +
          (failed.length ? " · failing " + failed.join(", ") : "") +
          ((gate.warnings || []).length ? " · " + gate.warnings.length + " warning(s)" : ""));
    await studioShowProject(project.id);
  } catch (err) {
    toast("Release gate failed: " + err.message);
  } finally {
    busySet("release-gate", false);
  }
}

async function studioCreateRelease(projectId) {
  if (projectId && !studioState.currentProject) {
    await studioShowProject(projectId);
  }
  if (!studioState.currentProject) {
    toast("Open a project to create a release");
    return;
  }
  return studioFocusReleaseForm();
}

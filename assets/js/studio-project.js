/* * Cinti DEX - Studio project detail: studioRenderProject and all
 * project-action functions (generated assets, kits, capabilities, templates,
 * engine/build/harness/queue/visual/semantics).
 *
 * Loaded after studio.js; function declarations only, like the other
 * Studio panel scripts.
 */

function studioRenderProject() {
  const root = studioRoot();
  const project = studioState.currentProject;
  if (!root || !project) return;
  const bp = project.blueprint || {};
  const counts = studioCounts(bp);
  const audit = project.audit;
  const auditStatus = audit ? audit.status : "no audit";
  const canApprove = audit && ["green", "amber"].includes(audit.status) &&
    audit.gate && audit.gate.can_generate && project.revision_status !== "approved";
  const hasVerifiedMilestone = ((bp.production || {}).milestones || []).some((m) => m.status === "verified");
  const canPromote = project.revision_status === "approved" && audit &&
    ["green", "amber"].includes(audit.status) && audit.gate && audit.gate.can_generate &&
    hasVerifiedMilestone;
  const checks = audit && audit.checks ? audit.checks : [];
  const checkRows = checks.map((c) => `
    <div class="check-row check-${studioEsc(c.status)}">
      <span class="check-id">${studioEsc(c.id)}</span>
      <span class="check-title">${studioEsc(c.title)}</span>
      <span class="check-status">${studioEsc(c.status)}</span>
      ${c.message ? `<span class="check-message">${studioEsc(c.message)}</span>` : ""}
      ${c.remediation ? `<span class="check-remediation">${studioEsc(c.remediation)}</span>` : ""}
    </div>`).join("");

  const revisionRows = (studioState.revisions || []).map((r) => `
    <tr>
      <td>rev ${studioEsc(r.revision)}</td>
      <td>${studioEsc(r.parent_revision == null ? "—" : r.parent_revision)}</td>
      <td>${studioBadge(r.status)}</td>
      <td>${studioEsc((r.created_at || "").replace("T", " ").slice(0, 16))}</td>
      <td>${studioEsc(r.approved_by || "—")}</td>
    </tr>`).join("");

  const unity = studioState.unityStatus || {};
  const engine = studioEngineOf(project);
  const engineStatus = studioEngineStatus(engine);
  const engineCleanRecord = studioEngineCleanRecord(engine);
  const harnessRuns = studioState.harnessRuns || [];
  const harnessRows = harnessRuns.map((r) => {
    const progress = r.progress || {};
    const progressText = progress.total
      ? `${progress.completed}/${progress.total} · ${progress.percent}%`
      : "—";
    const canPause = (r.status === "running" || r.status === "queued") && !["external", "queue"].includes(r.dispatch);
    const canResume = r.status === "paused" && !["external", "queue"].includes(r.dispatch);
    const canCancel = ["queued", "running", "paused"].includes(r.status);
    return `
    <tr>
      <td>${studioEsc(r.run_id)}<br><span class="studio-meta">${studioEsc(r.mode || "sync")}${["external", "queue"].includes(r.dispatch) ? " · " + studioEsc(r.dispatch) : ""}</span></td>
      <td>${studioBadge(r.status)}</td>
      <td>${studioEsc(progressText)}</td>
      <td>${studioEsc((r.steps || []).map((s) => s.name + ":" + s.status).join(", "))}</td>
      <td>${studioEsc((r.artifacts || []).join(", ") || "—")}</td>
      <td class="studio-row-actions">
        <a class="btn secondary small" target="_blank" href="/api/projects/${encodeURIComponent(project.id)}/harness/runs/${encodeURIComponent(r.run_id)}/log">Log</a>
        ${canPause ? `<button class="btn secondary small" onclick="studioHarnessPause('${studioEsc(r.run_id)}')">Pause</button>` : ""}
        ${canResume ? `<button class="btn small" onclick="studioHarnessResume('${studioEsc(r.run_id)}')">Resume</button>` : ""}
        ${canCancel ? `<button class="btn secondary small" onclick="studioHarnessCancel('${studioEsc(r.run_id)}')">Cancel</button>` : ""}
      </td>
    </tr>`;
  }).join("");
  const queue = studioState.queueStatus;
  const queueStats = (queue && queue.stats) || null;
  const controller = studioState.queueController || {};
  const controllerHtml = controller.schema
    ? `<p class="studio-meta">Autoscaler ${studioBadge(controller.running ? "running" : "stopped")} · SLO ${studioBadge((controller.slo || {}).status || "idle")} · ticks ${studioEsc(controller.ticks || 0)} · spawned ${studioEsc(controller.spawned_total || 0)} · drained ${studioEsc(controller.drained_total || 0)} · busy ${studioEsc(controller.busy_workers || 0)} · idle ${studioEsc(controller.idle_workers || 0)} · pending ${studioEsc(controller.pending || 0)} · cooldown ${studioEsc(controller.cooldown_remaining || 0)}s · interval ${studioEsc(controller.interval_seconds || "-")}s · max ${studioEsc(controller.max_workers || "-")}</p>
       <p class="studio-meta">Throughput ${studioEsc(((controller.slo || {}).throughput_per_minute) || 0)}/min · latency p50 ${studioEsc(((controller.slo || {}).latency_p50_seconds) || 0)}s · p95 ${studioEsc(((controller.slo || {}).latency_p95_seconds) || 0)}s · failures ${studioEsc(((controller.slo || {}).failure_rate) || 0)} · ${studioEsc((((controller.slo || {}).failures) || []).join("; ") || "within SLO")}</p>`
    : `<p class="studio-meta">No autoscaler controller.</p>`;
  const queueHtml = queueStats
    ? `<p class="studio-meta">Queue jobs: ${studioEsc(queueStats.jobs.queued)} queued · ${studioEsc(queueStats.jobs.leased)} leased · ${studioEsc(queueStats.jobs.completed)} completed · ${studioEsc(queueStats.jobs.failed)} failed · workers ${studioEsc(queueStats.active_workers)} active · depth ${studioEsc(queueStats.queue_depth)} · oldest ${studioEsc(queueStats.oldest_queued_seconds)}s${queueStats.connection ? ` · ${studioEsc(queueStats.connection.mode)}${queueStats.connection.tls ? " TLS" : ""}` : ""}</p>
       ${controllerHtml}
       ${(queue.jobs || []).slice(0, 5).map((job) => `<p class="studio-meta">${studioEsc(job.job_id)} · ${studioEsc(job.run_id)} · ${studioBadge(job.status)} · attempts ${studioEsc(job.attempts)}/${studioEsc(job.max_attempts)} · ${studioEsc(job.lease_owner || "unleased")}</p>`).join("")}`
    : `<p class="studio-meta">No queue status.</p>`;
  const lastBuild = (unity.last_build || {});
  const webglBuild = ((unity.builds || {}).webgl) || null;
  const linuxBuild = ((unity.builds || {}).linux) || null;
  const macBuild = ((unity.builds || {}).macos) || null;
  const composition = studioState.composition || {};
  const compositionDoc = composition.document;
  const compositionIssues = (composition.issues || []);
  const compositionMeta = compositionDoc
    ? `source ${studioEsc(composition.source || "default")} · layout ${studioEsc(compositionDoc.layout || "—")} · ${(compositionDoc.anchors || []).length} anchors`
    : "";
  const compositionPanel = composition.error
    ? `<div class="studio-error">Composition read failed: ${studioEsc(composition.error)}</div>
       <div class="studio-actions"><button class="btn secondary small" onclick="studioResetComposition()">Reset to default</button></div>`
    : `<p class="studio-meta">${compositionMeta}</p>
       ${compositionIssues.length ? `<div class="studio-error">${compositionIssues.map((issue) => studioEsc(issue)).join("<br>")}</div>` : ""}
       <textarea id="composition-editor" class="studio-json" style="width:100%;min-height:18rem;box-sizing:border-box;">${studioEsc(JSON.stringify(compositionDoc, null, 2))}</textarea>
       <div class="studio-actions">
         <button class="btn small" onclick="studioSaveComposition()">Save composition</button>
         <button class="btn secondary small" onclick="studioResetComposition()">Reset to default</button>
       </div>
       <p class="studio-meta">Saved per project and applied on the next ${studioEsc(engine)} generate/build.</p>`;
  const screenshot = (unity.last_screenshot || {});
  const screenshotHtml = screenshot.screenshot_path
    ? `<p class="studio-meta">Last screenshot: ${studioEsc(screenshot.width || "?")}×${studioEsc(screenshot.height || "?")} · ${studioEsc(screenshot.bytes)} bytes${screenshot.capture_mode ? ` - ${studioEsc(screenshot.capture_mode)}${screenshot.includes_ui ? " UI" : ""}` : ""} · <a class="btn secondary small" target="_blank" href="/api/projects/${encodeURIComponent(project.id)}/unity/screenshot/latest">View</a></p>`
    : `<p class="studio-meta">No headless screenshot captured yet.</p>`;
  const visualRef = studioState.visualReference;
  const visualCmp = studioState.visualComparison || {};
  const visualRefHtml = visualRef
    ? `<p class="studio-meta">Approved reference${visualRef.approved_by ? " by " + studioEsc(visualRef.approved_by) : ""}${visualRef.approved_at ? " at " + studioEsc((visualRef.approved_at || "").replace("T", " ").slice(0, 19)) : ""}${visualRef.width ? " · " + studioEsc(visualRef.width) + "×" + studioEsc(visualRef.height) : ""} · ${studioEsc(visualRef.bytes)} bytes · sha ${studioEsc((visualRef.sha256 || "").slice(0, 12))}…</p>`
    : `<p class="studio-meta">No approved visual reference.</p>`;
  const selectedReference = (studioState.visualReferenceSet || {}).selected
    || (visualRef && visualRef.name) || "default";
  const referenceList = (studioState.visualReferenceSet || {}).references || [];
  const referenceRows = referenceList.map((item) => {
    const name = item.name || "default";
    const selected = item.selected || name === selectedReference;
    return `<tr>
      <td><strong>${studioEsc(name)}</strong><br><span class="studio-meta">${studioEsc(item.platform || "-")} / ${studioEsc(item.variant || "-")}</span></td>
      <td>${selected ? studioBadge("selected") : ""}<br><span class="studio-meta">${studioEsc(item.screenshot_prefix || "latest screenshot")}${item.semantics_available ? " / semantics" : ""}</span></td>
      <td>${studioEsc(item.width || "?")}x${studioEsc(item.height || "?")}<br><span class="studio-meta">sha ${studioEsc((item.sha256 || "").slice(0, 12))}</span></td>
      <td class="studio-row-actions">
        ${selected ? "" : `<button class="btn secondary small" onclick="studioSelectVisualReference('${studioEsc(name)}')">Select</button>`}
        ${name === "default" ? "" : `<button class="btn secondary small" onclick="studioDeleteVisualReference('${studioEsc(name)}')">Delete</button>`}
      </td>
    </tr>`;
  }).join("");
  const referenceSetHtml = `<details class="studio-panel" id="studio-visual-reference-set">
      <summary>Per-platform references</summary>
      <p class="studio-meta">Selected: <strong>${studioEsc(selectedReference)}</strong>. A reference can match captures by filename prefix; leave the prefix blank to use the latest desktop screenshot.</p>
      <table class="studio-table" id="studio-visual-reference-table">
        <thead><tr><th>Reference</th><th>Match</th><th>Image</th><th>Actions</th></tr></thead>
        <tbody>${referenceRows || `<tr><td colspan="4">No named references yet.</td></tr>`}</tbody>
      </table>
      <div class="wizard-row">
        <div class="field-group"><label>Name</label><input id="visual-ref-name" placeholder="windows"></div>
        <div class="field-group"><label>Platform</label><input id="visual-ref-platform" placeholder="windows"></div>
        <div class="field-group"><label>Variant</label><input id="visual-ref-variant" placeholder="dx12"></div>
        <div class="field-group"><label>Screenshot prefix</label><input id="visual-ref-prefix" placeholder="windows-"></div>
      </div>
      <div class="studio-actions">
        <button class="btn small" onclick="studioApproveNamedReference()">Approve latest screenshot as named reference</button>
      </div>
    </details>`;
  let visualCmpHtml = "";
  const visualLearned = visualCmp.learned || {};
  const visualSemantics = visualCmp.semantics || {};
  const referenceText = visualCmp.reference_name
    ? ` ref ${studioEsc(visualCmp.reference_name)}` : "";
  const learnedText = visualLearned.enabled
    ? ` learned mask IoU ${studioEsc(visualLearned.mask_iou)} / ${studioEsc(visualLearned.min_mask_iou)}${visualLearned.ok ? "" : " FAIL"}`
    : "";
  const semanticsText = visualSemantics.enabled
    ? ` semantics ${visualSemantics.ok ? "ok" : "FAIL"}${visualSemantics.error ? " " + studioEsc(visualSemantics.error) : ""}`
    : "";
  const visualPerceptual = visualCmp.perceptual || {};
  const perceptualText = visualPerceptual.enabled
    ? ` perceptual ${studioEsc(visualPerceptual.cosine_similarity)} / ${studioEsc(visualPerceptual.min_similarity)}${visualPerceptual.ok ? "" : " FAIL"}`
    : "";
  if (visualCmp.status === "pass" || visualCmp.status === "fail") {
    visualCmpHtml = `<p class="studio-meta" id="studio-visual-comparison">Comparison: ${studioBadge(visualCmp.status)} mean diff ${studioEsc(visualCmp.mean_abs_diff)} · changed ${studioEsc(visualCmp.changed_pixels_pct)}% · SSIM ${studioEsc(visualCmp.ssim)} ≥ ${studioEsc(visualCmp.min_ssim)} · hist ${studioEsc(visualCmp.histogram_distance)} ≤ ${studioEsc(visualCmp.max_histogram_distance)} · dHash ${studioEsc(visualCmp.dhash_distance)} ≤ ${studioEsc(visualCmp.max_dhash_distance)} · objects ${studioEsc((visualCmp.objects || []).filter((o) => o.status === "pass").length)}/${studioEsc((visualCmp.objects || []).length)} · clusters ${studioEsc(visualCmp.changed_object_count || 0)} ≤ ${studioEsc(visualCmp.max_changed_objects)} · largest ${studioEsc(visualCmp.largest_object_pct || 0)}% ≤ ${studioEsc(visualCmp.max_largest_object_pct)}% · auto ${studioEsc(((visualCmp.instances || {}).matches || []).length)}/${studioEsc(((visualCmp.instances || {}).reference || []).length)} · missing ${studioEsc(((visualCmp.instances || {}).missing || []).length)} · new ${studioEsc(((visualCmp.instances || {}).new || []).length)} · provider ${studioEsc((visualCmp.instances || {}).provider || "classical")}${referenceText}${learnedText}${semanticsText}${perceptualText} · limits ${studioEsc(visualCmp.max_mean_diff)} / ${studioEsc(visualCmp.max_pct_diff)}% · <a class="btn secondary small" target="_blank" href="/api/projects/${encodeURIComponent(project.id)}/visual/diff">Diff</a></p>`;
  } else if (visualCmp.status) {
    visualCmpHtml = `<p class="studio-meta">Comparison: ${studioEsc(visualCmp.status)}${visualCmp.error ? " · " + studioEsc(visualCmp.error) : ""}</p>`;
  }
  const semanticInstances = ((visualCmp.instances || {}).reference || []);
  const semanticLabels = ["player", "enemy", "pickup", "hud", "other"];
  const semanticRows = semanticInstances.map((item) => {
    const current = semanticLabels.includes(item.semantic_label)
      ? item.semantic_label : "other";
    const options = semanticLabels.map((label) =>
      `<option value="${label}" ${label === current ? "selected" : ""}>${label}</option>`
    ).join("");
    return `<tr>
      <td><strong>${studioEsc(item.id)}</strong><br><span class="studio-meta">bbox ${studioEsc((item.bbox || []).join(", "))}</span></td>
      <td><select class="semantic-label" data-instance-id="${studioEsc(item.id)}">${options}</select></td>
      <td>${studioEsc(item.semantic_label || "unlabeled")}<br><span class="studio-meta">confidence ${studioEsc(item.semantic_confidence ?? "-")}</span></td>
    </tr>`;
  }).join("");
  const semanticsHtml = semanticInstances.length
    ? `<table class="studio-table" id="studio-semantic-labels" style="margin-top:0.5rem;">
        <thead><tr><th>Reference instance</th><th>Label</th><th>Learned</th></tr></thead>
        <tbody>${semanticRows}</tbody>
      </table>
      <div class="studio-actions">
        <button class="btn small" onclick="studioLearnSemantics()">Learn semantic labels</button>
        <button class="btn secondary small" onclick="studioResetSemantics()">Clear labels</button>
      </div>
      <p class="studio-meta">Labels are learned as nearest-prototype samples from this approved reference. They are not a pretrained semantic network; re-label after changing the reference.</p>`
    : "";
  const visualSequenceSet = studioState.visualSequences || {};
  const sequenceList = visualSequenceSet.sequences || [];
  const latestLiveFrames = visualSequenceSet.latest_live_frames || [];
  const sequenceComparison = studioState.visualSequenceComparison;
  const sequenceRows = sequenceList.map((item) => `<tr>
      <td><strong>${studioEsc(item.name)}</strong><br><span class="studio-meta">${studioEsc(item.platform || "-")} / ${studioEsc(item.variant || "-")}</span></td>
      <td>${studioEsc(item.frame_count)} frame(s)<br><span class="studio-meta">${studioEsc(item.fps ? item.fps + " fps" : "no fps")}</span></td>
      <td>${studioEsc(item.approved_by || "-")}<br><span class="studio-meta">${studioEsc(String(item.approved_at || "").replace("T", " ").slice(0, 19))}</span></td>
      <td class="studio-row-actions">
        <button class="btn small" onclick="studioCompareVisualSequence('${studioEsc(item.name)}')">Compare</button>
        <button class="btn secondary small" onclick="studioDeleteVisualSequence('${studioEsc(item.name)}')">Delete</button>
      </td>
    </tr>`).join("");
  const sequenceComparisonHtml = sequenceComparison
    ? `<p class="studio-meta" id="studio-visual-sequence-comparison">Sequence ${studioBadge(sequenceComparison.status)} ${studioEsc(sequenceComparison.name)}  frames ${studioEsc(sequenceComparison.candidate_count)}/${studioEsc(sequenceComparison.reference_count)}  failures ${studioEsc((sequenceComparison.frame_failures || []).join(", ") || "none")}  motion ${studioEsc((sequenceComparison.motion || {}).delta)} / ${studioEsc((sequenceComparison.motion || {}).max_delta)}  corr ${studioEsc((sequenceComparison.motion || {}).correlation)} / ${studioEsc((sequenceComparison.motion || {}).min_correlation)}</p>`
    : "";
  const sequenceHtml = `<h3 class="studio-section-title" style="font-size:0.95rem;">Motion sequences</h3>
    <p class="studio-meta">${studioEsc(sequenceList.length)} sequence(s). The latest playtest has ${studioEsc(latestLiveFrames.length)} still(s); approve them as a reference, then compare a later run. Per-frame limits come from Visual regression settings; sequence motion uses max delta ${studioEsc(2.0)} and min correlation ${studioEsc(0.8)}.</p>
    <table class="studio-table" id="studio-visual-sequences" style="margin-top:0.5rem;">
      <thead><tr><th>Sequence</th><th>Frames</th><th>Approved</th><th>Actions</th></tr></thead>
      <tbody>${sequenceRows || `<tr><td colspan="4">No motion sequences.</td></tr>`}</tbody>
    </table>
    ${sequenceComparisonHtml}
    <div class="wizard-row">
      <div class="field-group"><label>Name</label><input id="visual-sequence-name" placeholder="dialogue-motion"></div>
      <div class="field-group"><label>Platform</label><input id="visual-sequence-platform" placeholder="windows"></div>
      <div class="field-group"><label>Variant</label><input id="visual-sequence-variant" placeholder="dx12"></div>
      <div class="field-group"><label>FPS</label><input id="visual-sequence-fps" type="number" min="1" max="240" placeholder="4"></div>
    </div>
    <div class="studio-actions">
      <button class="btn small" onclick="studioApproveVisualSequence()">Approve latest playtest stills</button>
      ${(() => {
        const cfg = studioEngineSequenceConfig(engine);
        return cfg.endpoint
          ? `<button class="btn secondary small" onclick="studioCaptureEngineSequence()">Capture ${cfg.count}-frame ${studioEsc(cfg.label)} sequence</button>`
          : "";
      })()}
    </div>`;
  const visualSettings = studioState.visualSettings;
  const visualSettingsDoc = visualSettings && visualSettings.settings;
  const visualSettingsPanel = visualSettingsDoc
    ? `<p class="studio-meta">${studioEsc((visualSettingsDoc.masks || []).length)} region mask(s) · ${studioEsc((visualSettingsDoc.image_masks || []).length)} image mask(s) · ${studioEsc((visualSettingsDoc.objects || []).length)} object(s) · mean ≤ ${studioEsc(visualSettingsDoc.max_mean_diff)} · changed ≤ ${studioEsc(visualSettingsDoc.max_pct_diff)}% · pixel Δ ${studioEsc(visualSettingsDoc.pixel_threshold)} · SSIM ≥ ${studioEsc(visualSettingsDoc.min_ssim)} · hist ≤ ${studioEsc(visualSettingsDoc.max_histogram_distance)} · dHash ≤ ${studioEsc(visualSettingsDoc.max_dhash_distance)} · clusters ≤ ${studioEsc(visualSettingsDoc.max_changed_objects)} · largest ≤ ${studioEsc(visualSettingsDoc.max_largest_object_pct)}% · provider ${studioEsc((visualSettingsDoc.instances || {}).provider || "classical")} · auto instances ${studioEsc((visualSettingsDoc.instances || {}).enabled ? "on" : "off")}  semantics ${studioEsc(((visualSettingsDoc.instances || {}).semantics || {}).enabled ? "on" : "off")} ≤ ${studioEsc((visualSettingsDoc.instances || {}).max_instances)}  perceptual ${studioEsc(((visualSettingsDoc.perceptual || {}).enabled) ? "CLIP " + studioEsc((visualSettingsDoc.perceptual || {}).min_similarity) : "off")}</p>
       <textarea id="visual-settings-editor" class="studio-json" style="width:100%;min-height:12rem;box-sizing:border-box;">${studioEsc(JSON.stringify(visualSettingsDoc, null, 2))}</textarea>
       <div class="studio-actions">
         <button class="btn small" onclick="studioSaveVisualSettings()">Save visual settings</button>
         <button class="btn secondary small" onclick="studioUseLearnedSegmentation()">Use learned segmentation</button>
         <button class="btn secondary small" onclick="studioUseClassicalSegmentation()">Use classical detector</button>
         <button class="btn secondary small" onclick="studioUseClipPerceptual()">Use CLIP perceptual</button>
         <button class="btn secondary small" onclick="studioDisablePerceptual()">Disable CLIP perceptual</button>
         <button class="btn secondary small" onclick="studioResetVisualSettings()">Reset defaults</button>
       </div>`
    : `<p class="studio-meta">Visual settings unavailable.</p>`;
  const webglSmoke = studioState.webglSmoke;
  const smokeInput = (webglSmoke && webglSmoke.input) || {};
  const webglSmokeHtml = webglSmoke
    ? `<p class="studio-meta">WebGL smoke ${studioBadge(webglSmoke.ok ? "pass" : "fail")} · ${studioEsc(webglSmoke.title || "untitled")} · ${studioEsc(webglSmoke.canvas_width)}×${studioEsc(webglSmoke.canvas_height)} · browsers ${studioEsc(webglSmoke.browsers_passed ?? 0)}/${studioEsc(webglSmoke.browsers_required ?? 0)} · moved ${studioEsc(smokeInput.moved_distance ?? "—")} · enemy ${studioEsc(smokeInput.enemy_health_before ?? "—")}→${studioEsc(smokeInput.enemy_health_after ?? "—")} · frame std ${studioEsc((webglSmoke.screenshot || {}).std)} · <a class="btn secondary small" target="_blank" href="/api/projects/${encodeURIComponent(project.id)}/unity/webgl/smoke/screenshot">View</a></p>`
    : `<p class="studio-meta">No WebGL browser smoke result.</p>`;
  const cleanBuild = studioState.cleanBuild;
  const cleanTargets = studioState.cleanTargets || [];
  const cleanBuildHtml = cleanTargets.length
    ? cleanTargets.map((entry) => `<p class="studio-meta">Clean ${studioEsc(entry.target)} ${studioBadge(entry.ok ? "pass" : "fail")} · clean start ${entry.clean_start ? "yes" : "NO"} · ${studioEsc(entry.duration_seconds)}s · ${studioEsc(((entry.artifact || {}).filename) || "")} · <a class="btn secondary small" href="/api/projects/${encodeURIComponent(project.id)}/clean-build/artifact?target=${encodeURIComponent(entry.target)}">Artifact</a></p>`).join("")
    : cleanBuild
      ? `<p class="studio-meta">Clean build ${studioBadge(cleanBuild.ok ? "pass" : "fail")} · ${studioEsc(cleanBuild.target)} · clean start ${cleanBuild.clean_start ? "yes" : "NO"} · ${studioEsc(cleanBuild.duration_seconds)}s · ${studioEsc((cleanBuild.artifact || {}).filename)} · <a class="btn secondary small" href="/api/projects/${encodeURIComponent(project.id)}/clean-build/artifact">Artifact</a></p>`
      : `<p class="studio-meta">No clean-machine build verification.</p>`;
  const artifactSmokeTargets = studioState.artifactSmokeTargets || [];
  const artifactSmokeHtml = artifactSmokeTargets.length
    ? artifactSmokeTargets.map((entry) => `<p class="studio-meta">Smoke ${studioEsc(entry.target)} ${studioBadge(entry.ok ? "pass" : "fail")} · ${studioEsc(entry.execution || "blocked")} · ${studioEsc(entry.duration_seconds)}s · ${studioEsc(entry.error || "")}</p>`).join("")
    : `<p class="studio-meta">No executable smoke evidence.</p>`;
  const wslClean = studioState.wslClean;
  const wslCleanHtml = wslClean
    ? `<p class="studio-meta">WSL clean ${studioBadge(wslClean.ok ? "pass" : "fail")} · ${studioEsc((wslClean.guest || {}).os || "guest")} · initialized ${studioEsc(((wslClean.verification || {}).initialized))} · ldd ${studioEsc(((wslClean.verification || {}).ldd_ok))} · automount off ${studioEsc(((wslClean.verification || {}).automount_disabled))} · ${studioEsc(wslClean.duration_seconds)}s · ${studioEsc(wslClean.error || "")}</p>`
    : `<p class="studio-meta">No WSL clean-machine verification.</p>`;
  const dockerClean = studioState.dockerClean;
  const dockerCleanHtml = dockerClean
    ? `<p class="studio-meta">Docker clean ${studioBadge(dockerClean.ok ? "pass" : "fail")} · ${studioEsc(dockerClean.image_id || "image")} · initialized ${studioEsc(((dockerClean.verification || {}).initialized))} · ldd ${studioEsc(((dockerClean.verification || {}).ldd_ok))} · no host mount ${studioEsc(((dockerClean.verification || {}).no_host_mount))} · network ${studioEsc(((dockerClean.verification || {}).network_interfaces))} · ${studioEsc(dockerClean.duration_seconds)}s · ${studioEsc(dockerClean.error || "")}</p>`
    : `<p class="studio-meta">No Docker clean-machine verification.</p>`;
  const unitySummary = unity.generated
    ? `<p class="studio-meta">Editor ${studioEsc(unity.installed_editor || "—")} · pinned ${studioEsc(unity.pinned_editor || "—")} · match ${unity.version_match ? "yes" : "NO"} · file ${studioEsc(unity.exe_name || "—")}</p>
       ${lastBuild.ok ? `<p class="studio-meta">Last build: ${studioEsc(lastBuild.artifact_path)} · ${studioEsc(lastBuild.artifact_bytes)} bytes · ${studioEsc((lastBuild.artifact_sha256 || "").slice(0, 16))}…</p>` : `<p class="studio-meta">No build yet.</p>`}
       ${webglBuild ? `<p class="studio-meta">WebGL: ${studioEsc(webglBuild.artifact_path)} · ${studioEsc(webglBuild.artifact_bytes)} bytes</p>` : ""}
       ${linuxBuild ? `<p class="studio-meta">Linux: ${studioEsc(linuxBuild.artifact_path)} · ${studioEsc(linuxBuild.artifact_bytes)} bytes</p>` : ""}
       ${macBuild ? `<p class="studio-meta">macOS: ${studioEsc(macBuild.artifact_path)} · ${studioEsc(macBuild.artifact_bytes)} bytes</p>` : ""}
       ${(unity.warnings || []).map((w) => `<p class="studio-warn">${studioEsc(w)}</p>`).join("")}`
    : `<p class="studio-meta">Unity source has not been generated for this project.</p>`;
  const engineSummary = engine === "unity"
    ? unitySummary
    : studioEngineAdapterHtml(engine, project);
  const engineCleanHtml = engine === "unity"
    ? cleanBuildHtml
    : `<p class="studio-meta">${studioEsc(engine)} fresh-workspace clean build ${studioBadge(engineCleanRecord && engineCleanRecord.ok ? "pass" : "not run")} · clean start ${engineCleanRecord && engineCleanRecord.clean_start ? "yes" : "NO"} · ${studioEsc(engineCleanRecord && engineCleanRecord.duration_seconds)}s</p>
       ${engineCleanRecord && engineCleanRecord.artifact && engineCleanRecord.artifact.filename
        ? `<p class="studio-meta">${studioEsc(engineCleanRecord.artifact.filename)} · ${studioEsc(engineCleanRecord.artifact.bytes)} bytes · sha ${studioEsc((engineCleanRecord.artifact.sha256 || "").slice(0, 16))}… · <a class="btn secondary small" href="/api/projects/${encodeURIComponent(project.id)}/${engine}-clean-build/artifact?target=windows">Artifact</a></p>`
        : `<p class="studio-meta">No ${studioEsc(engine)} clean-build record.</p>`}
       ${engine === "bevy" && studioState.bevyCleanLinux ? `<p class="studio-meta">Linux fresh-workspace clean build ${studioBadge(studioState.bevyCleanLinux.ok ? "pass" : "fail")} · clean start ${studioState.bevyCleanLinux.clean_start ? "yes" : "NO"} · ${studioEsc(studioState.bevyCleanLinux.duration_seconds)}s${studioState.bevyCleanLinux.artifact ? ` · ${studioEsc(studioState.bevyCleanLinux.artifact.bytes)} bytes · <a class="btn secondary small" href="/api/projects/${encodeURIComponent(project.id)}/bevy-clean-build/artifact?target=linux">Artifact</a>` : ""}</p>` : ""}
       ${engine === "godot" && studioState.godotCleanLinux ? `<p class="studio-meta">Linux fresh-workspace clean build ${studioBadge(studioState.godotCleanLinux.ok ? "pass" : "fail")} · clean start ${studioState.godotCleanLinux.clean_start ? "yes" : "NO"} · ${studioEsc(studioState.godotCleanLinux.duration_seconds)}s${studioState.godotCleanLinux.artifact ? ` · ${studioEsc(studioState.godotCleanLinux.artifact.bytes)} bytes · <a class="btn secondary small" href="/api/projects/${encodeURIComponent(project.id)}/godot-clean-build/artifact?target=linux">Artifact</a>` : ""}</p>` : ""}`;
  const releases = studioState.releases || [];
  const live = studioState.liveTest || {};
  const jevState = studioState.jevStatus || {};
  const liveVideo = live.video || {};
  const liveStills = (live.stills || []).slice(-3);
  const jevHtml = jevState.configured
    ? `<p class="studio-meta">Jev key configured on the server · model ${studioEsc(jevState.model || "jev-latest")} · $${studioEsc(jevState.price_per_million_input_tokens)} / M input tokens · <button class="btn secondary small" onclick="studioRemoveJevKey()">Remove key</button></p>`
    : `<p class="studio-meta">Jev key missing. Paste a TypeSafe API key here (stored encrypted server-side), or set <code>TYPESAFE_API_KEY</code> in the server environment.</p>
       <div class="wizard-row">
         <div class="field-group"><label>TypeSafe API key</label><input id="jev-key" type="password" autocomplete="off" placeholder="ts_..."></div>
       </div>
       <div class="studio-actions"><button class="btn secondary small" onclick="studioSaveJevKey()">Save Jev key</button></div>
       ${jevState.error ? `<p class="studio-warn">${studioEsc(jevState.error)}</p>` : ""}`;
  const liveHtml = live.run_id
    ? `<p class="studio-meta">Last run ${studioEsc(live.run_id)} · ${studioEsc(live.policy)} · ${studioEsc(live.duration_seconds)}s · ${studioEsc((live.actions || []).length)} actions · ${live.record ? "OBS recorded" : "not recorded"}${live.error ? " · " + studioEsc(live.error) : ""}</p>
       ${liveVideo.path ? `<p class="studio-meta">Video ${studioEsc(liveVideo.duration_seconds ?? "?")}s · ${studioEsc(liveVideo.bytes)} bytes · ${studioEsc(liveVideo.video_tracks || 0)} video / ${studioEsc(liveVideo.audio_tracks || 0)} audio track(s) · <a class="btn secondary small" href="/api/projects/${encodeURIComponent(project.id)}/live-test/recording">Download</a></p>
         <video class="studio-video" controls preload="metadata" ${(live.obs && live.obs.capture && live.obs.capture.rel) || (liveStills[0] && liveStills[0].rel) ? `poster="/api/projects/${encodeURIComponent(project.id)}/live-test/still?path=${encodeURIComponent((live.obs && live.obs.capture && live.obs.capture.rel) || liveStills[0].rel)}"` : ""} src="/api/projects/${encodeURIComponent(project.id)}/live-test/recording?t=${Date.now()}"></video>` : `<p class="studio-meta">No recording for the last run.</p>`}
       ${liveStills.length ? `<div class="studio-stills">${liveStills.map((still) => `<a href="/api/projects/${encodeURIComponent(project.id)}/live-test/still?path=${encodeURIComponent(still.rel || "")}" target="_blank"><img alt="still at ${studioEsc(still.at)}s" src="/api/projects/${encodeURIComponent(project.id)}/live-test/still?path=${encodeURIComponent(still.rel || "")}"></a>`).join("")}</div>` : ""}
       ${live.still_metrics ? `<p class="studio-meta">Frames ${live.still_metrics.moving == null ? "unverified" : live.still_metrics.moving ? "moving" : "STATIC"} · brightest ${studioEsc(live.still_metrics.brightest_mean)} · darkest ${studioEsc(live.still_metrics.darkest_mean)}</p>` : ""}
       ${live.obs && live.obs.capture
        ? (live.obs.capture.error
          ? `<p class="studio-warn">OBS capture check failed: ${studioEsc(live.obs.capture.error)}</p>`
          : `<p class="studio-meta">OBS capture ${live.obs.capture.black || live.obs.capture.flat ? "BLACK/FLAT" : "OK"} · mean ${studioEsc(live.obs.capture.mean)} · std ${studioEsc(live.obs.capture.stddev)} · <a class="btn secondary small" target="_blank" href="/api/projects/${encodeURIComponent(project.id)}/live-test/still?path=${encodeURIComponent(live.obs.capture.rel || "")}">Still</a></p>`)
        : ""}
       ${live.jev ? `<p class="studio-meta">Jev calls ${studioEsc(live.jev.calls)} · spend $${studioEsc(live.jev.cost_usd)}</p>` : ""}
       ${live.bridge ? `<p class="studio-meta">Bridge autoplay ${studioEsc(live.bridge.calls)} calls · ${studioEsc(Object.entries(live.bridge.choices || {}).map(([k, v]) => k + " " + v).join(", "))}${live.bridge.final ? ` · final quest ${studioEsc(live.bridge.final.quest)} · crates ${studioEsc(live.bridge.final.crates_remaining)} · enemy ${studioEsc(live.bridge.final.enemy_dead ? "defeated" : (live.bridge.final.enemy_health + " HP"))}` : ""}</p>` : ""}`
    : `<p class="studio-meta">No live playtest yet.</p>`;
  const cinematicPanel = studioCinematicHtml(studioState.cinematics || [], project,
    studioState.cinematicQueue || { jobs: [], stats: {} },
    studioState.cinematicPacks || { packs: [] },
    studioState.cinematicPublishes || { publishes: [], receipts: [] },
    studioState.cinematicPublishPlatforms || { platforms: [] });
  const skillsState = studioState.skillsContext || {};
  const skillCards = (skillsState.skills || []).map((skill) => `
    <div class="skill-card">
      <div class="skill-card-head"><strong>${studioEsc(skill.id)}</strong><span class="studio-badge">${studioEsc(skill.category_label || skill.category || "")}</span></div>
      <p>${studioEsc(skill.description || "")}</p>
      <a class="btn secondary small" target="_blank" href="/api/skills/${encodeURIComponent(skill.id)}">Open playbook</a>
    </div>`).join("");
  const skillsSource = skillsState.source || {};
  const skillPrefs = studioState.skillPrefs || {};
  const prefPinned = (skillPrefs.pinned || []).join(", ");
  const prefIgnored = (skillPrefs.ignored || []).join(", ");
  const skillsHtml = `
    <p class="studio-meta">${studioEsc(skillsSource.name || "awesome-gamedev-agent-skills")} · ${studioEsc(skillsSource.license || "Apache-2.0")} · ${studioEsc(String(skillsSource.commit || "").slice(0, 12))} · engine ${studioBadge(skillsState.engine || "unknown")} · ${studioEsc((skillsState.skills || []).length)} selected</p>
    ${skillsState.error ? `<div class="studio-error">Skill library unavailable: ${studioEsc(skillsState.error)}</div>` : ""}
    ${skillsState.needs_engine ? `<p class="studio-warn">No engine detected. Add the project's engine or include it in the request.</p>` : ""}
    <div class="wizard-row">
      <div class="field-group" style="flex:2"><label>Design / implementation request</label><input id="skills-query" placeholder="e.g. design the quest loop, enemy AI and HUD" value="${studioEsc(String(skillsState.query || "").slice(0, 300))}"></div>
      <div class="field-group"><label>Max skills</label><input id="skills-limit" type="number" min="1" max="8" value="${studioEsc((skillsState.skills || []).length || 4)}"></div>
    </div>
    <p class="studio-section-title" style="font-size:0.9rem;">Project skill preferences</p>
    <p class="studio-meta">Pinned ${studioEsc(prefPinned || "none")} · Ignored ${studioEsc(prefIgnored || "none")}${skillPrefs.updated_by ? ` · updated by ${studioEsc(skillPrefs.updated_by)}` : ""}</p>
    <div class="wizard-row">
      <div class="field-group" style="flex:2"><label>Pinned skill ids (always routed first)</label><input id="skills-pinned" placeholder="e.g. game-feel, unity-csharp-scripting" value="${studioEsc(prefPinned)}"></div>
      <div class="field-group" style="flex:2"><label>Ignored skill ids (never routed)</label><input id="skills-ignored" placeholder="e.g. rpg" value="${studioEsc(prefIgnored)}"></div>
    </div>
    <div class="studio-actions">
      <button class="btn small" onclick="studioRouteSkills()">Route skills</button>
      <button class="btn secondary small" onclick="studioSaveSkillPrefs()">Save preferences</button>
      <button class="btn secondary small" onclick="studioCopySkillsContext()">Copy AI context</button>
    </div>
    ${skillPrefs.error ? `<div class="studio-error">Skill preferences unavailable: ${studioEsc(skillPrefs.error)}</div>` : ""}
    <div class="skill-grid">${skillCards || `<p class="studio-meta">No skills selected. Route a request to load the matching playbooks.</p>`}</div>
    ${skillsState.context ? `<details class="studio-panel"><summary>Prompt context (${studioEsc(skillsState.context.length)} chars)</summary><textarea class="skill-context" readonly>${studioEsc(skillsState.context)}</textarea></details>` : ""}
  `;
  const diffState = studioState.designDiff || {};
  const diffSummary = diffState.summary || {};
  const diffItems = (diffState.features || []).filter((item) => item.change !== "unchanged" || item.brief_status === "missing");
  const diffRows = diffItems.map((item) => {
    const fields = (item.changed_fields || []).map((field) => field.replace(/^design_/, "")).join(", ");
    const skills = (item.current && item.current.skills) || (item.base && item.base.skills) || [];
    const label = item.brief_status === "missing" ? "missing brief" : item.change;
    return `<tr><td>${studioEsc(item.feature_id)}</td><td>${studioEsc(item.name)}<br><span class="studio-meta">${studioEsc(item.status)}</span></td><td>${studioBadge(label)}</td><td>${studioEsc(fields || "—")}</td><td>${studioEsc(skills.join(", "))}</td></tr>`;
  }).join("");
  const diffHtml = `
    ${diffState.error ? `<div class="studio-error">Diff unavailable: ${studioEsc(diffState.error)}</div>` : ""}
    <p class="studio-meta">Current revision ${studioEsc(diffState.current_revision ?? "?")} vs approved ${studioEsc(diffState.base_revision ?? "none")}${diffState.base_approved_by ? ` by ${studioEsc(diffState.base_approved_by)}` : ""} · ${studioEsc(diffSummary.changed ?? 0)} changed · ${studioEsc(diffSummary.unchanged ?? 0)} unchanged · ${studioEsc(diffSummary.missing_brief ?? 0)} missing brief · ${studioEsc(diffSummary.added ?? 0)} added · ${studioEsc(diffSummary.removed ?? 0)} removed</p>
    ${diffRows ? `<table class="studio-table"><thead><tr><th>Feature</th><th>Name</th><th>Change</th><th>Fields</th><th>Skills</th></tr></thead><tbody>${diffRows}</tbody></table>` : `<p class="studio-meta">No brief changes since the approved baseline.</p>`}
    <div class="studio-actions"><button class="btn secondary small" onclick="studioRefreshDesignDiff()">Refresh diff</button></div>
  `;
  const designState = studioState.designStatus || {};
  const designBrief = studioState.designBrief;
  const briefHistory = studioState.designBriefs || [];
  const features = (((project.blueprint || {}).game || {}).features) || [];
  const featureOptions = features.map((feature) => `<option value="${studioEsc(feature.id)}">${studioEsc(feature.id)} · ${studioEsc(feature.name || "")}</option>`).join("");
  const designHtml = `
    <p class="studio-meta">Designer route ${studioBadge(designState.provider || "unset")} · ${studioEsc(designState.model || "no model")} · ${studioEsc(designState.mode || "unpaid")} · provider ${designState.configured ? "configured" : "MISSING"} · paid jobs ${designState.paid_jobs_enabled ? "enabled" : "disabled"}</p>
    ${designState.configured ? "" : `<p class="studio-warn">Configure the ${studioEsc(designState.provider || "designer")} provider key in Settings before generating a brief.</p>`}
    <div class="studio-actions">
      <button class="btn small" onclick="studioGenerateDesignBrief()" ${designState.configured ? "" : "disabled"}>Generate design brief</button>
      ${designState.mode === "paid" ? `<div class="field-group" style="max-width:180px"><label>Estimated cost (USD)</label><input id="design-cost" type="number" min="0.0001" step="0.01" value="0.05"></div>` : ""}
    </div>
    ${designBrief ? `
      <p class="studio-meta">${studioEsc(designBrief.id)} · revision ${studioEsc(designBrief.revision)} · ${studioEsc(designBrief.provider)}/${studioEsc(designBrief.model)} · $${studioEsc(designBrief.cost_usd)} · skills ${studioEsc((designBrief.skill_ids || []).join(", "))}</p>
      <pre class="design-brief">${studioEsc(designBrief.brief_md)}</pre>
      <div class="studio-actions">
        <div class="field-group" style="min-width:280px"><label>Save brief to feature</label><select id="design-feature">${featureOptions}</select></div>
        <button class="btn small" onclick="studioSaveDesignBrief()" ${featureOptions ? "" : "disabled"}>Save to revision</button>
      </div>
      <p class="studio-meta">Saving creates a new draft revision: the brief becomes the feature design note and its selected skill ids are recorded. Run the audit and approve the new revision afterwards.</p>` : `<p class="studio-meta">No design brief yet.</p>`}
    <p class="studio-section-title" style="font-size:0.9rem;">Brief changes since last approved revision</p>
    ${diffHtml}
    ${briefHistory.length ? `<details class="studio-panel"><summary>Saved design briefs (${briefHistory.length})</summary>
      <div class="design-history">${briefHistory.map((item) => `<button class="btn secondary small" onclick="studioLoadDesignBrief('${studioEsc(item.id)}')">${studioEsc(String(item.created_at || "").slice(0, 19))} · rev ${studioEsc(item.revision)} · ${studioEsc((item.skill_ids || []).length)} skills</button>`).join(" ")}</div>
    </details>` : ""}
  `;
  const planRoomPanel = studioPlanRoomHtml(
    studioState.planRoomStatus, studioState.planRoomLatest,
    studioState.planRoomPlans || []);
  const referenceBoardPanel = studioReferenceBoardHtml(
    project, studioState.referenceBoard, studioState.referenceBoards || []);
  const assetPlanPanel = studioAssetPlanHtml(
    studioState.assetPlan, studioState.assetPlans || []);
  const releaseRows = releases.map((r) => {
    const version = encodeURIComponent(r.version);
    const verification = (studioState.releaseVerification || {})[r.version] || {};
    return `
    <tr>
      <td>${studioEsc(r.version)}<br><span class="studio-meta">${studioEsc(r.release_id)}</span></td>
      <td>${studioBadge(r.status)}</td>
      <td>${studioBadge(r.gate_status || "no gate")}</td>
      <td>${studioEsc((r.published_at || r.updated_at || "").replace("T", " ").slice(0, 19))}${r.published_by ? `<br><span class="studio-meta">by ${studioEsc(r.published_by)}</span>` : ""}</td>
      <td>${(r.platforms || []).map((p) => `${studioEsc(p)}${verification[p] && verification[p].ok ? " ✓" : ""}`).join(", ") || "-"}${verification["linux-live"] && verification["linux-live"].ok ? " · live ✓" : ""}</td>
      <td class="studio-row-actions">
        <a class="btn secondary small" target="_blank" href="/api/projects/${encodeURIComponent(project.id)}/releases/${version}/report/html">Report</a>
        <a class="btn secondary small" target="_blank" href="/api/projects/${encodeURIComponent(project.id)}/releases/${version}/report/pdf">PDF</a>
        <a class="btn secondary small" target="_blank" href="/api/projects/${encodeURIComponent(project.id)}/releases/${version}/checksums">SHA256SUMS</a>
        <a class="btn secondary small" target="_blank" href="/api/projects/${encodeURIComponent(project.id)}/releases/${version}/verification">Verification</a>
        <button class="btn secondary small" onclick="studioVerifyRelease('${studioEsc(r.version)}','${studioEsc((r.platforms || []).includes("windows") ? "windows" : ((r.platforms || [])[0] || "windows"))}')">Verify ${studioEsc((r.platforms || []).includes("windows") ? "Windows" : ((r.platforms || [])[0] || "Windows"))}</button>
        ${(r.platforms || []).includes("linux") ? `<button class="btn secondary small" onclick="studioVerifyRelease('${studioEsc(r.version)}','linux')">Verify Linux</button>` : ""}
        ${(r.platforms || []).includes("linux") ? `<button class="btn secondary small" onclick="studioPlayRelease('${studioEsc(r.version)}','linux')">Play Linux</button>` : ""}
        <button class="btn secondary small" onclick="studioRunReleaseGate('${studioEsc(r.version)}')">Run gate</button>
        ${["published", "archived"].includes(String(r.status)) ? "" : `<button class="btn small" onclick="studioPublishRelease('${studioEsc(r.version)}')">Publish</button>`}
        ${String(r.status) === "archived" ? "" : `<button class="btn secondary small" onclick="studioArchiveRelease('${studioEsc(r.version)}')">Archive</button>`}
      </td>
    </tr>`;
  }).join("");

  root.innerHTML = `
    ${studioChatStripHtml(studioState.projectChat)}
    <div class="studio-head">
      <div>
        <div class="studio-actions">
          <button class="btn secondary small" onclick="studioLoadProjects()">← All games</button>
          ${studioAwayHtml("game", project.id, project.name)}
        </div>
        <h2>${studioEsc(project.name)}</h2>
        <p class="studio-sub">${studioEsc((bp.engine || {}).name || project.engine || "engine unset")} · ${studioEsc((bp.engine || {}).version || "version unset")} · revision ${studioEsc(project.revision == null ? "—" : project.revision)} ${studioBadge(project.revision_status || project.status)}</p>
      </div>
      <div class="studio-actions">
        ${audit ? studioBadge(audit.status) : studioBadge("no audit")}
        <button class="btn secondary small" onclick="studioRunProjectAudit()">Run audit</button>
        <button class="btn small" onclick="studioApproveCurrent()" ${canApprove ? "" : "disabled"}>Approve revision</button>
        <button class="btn secondary small" onclick="studioPromoteTemplate()" ${canPromote ? "" : "disabled"}>Promote to template</button>
        <button class="btn secondary small" onclick="studioCreateRelease()">Create release</button>
        <button class="btn secondary small" onclick="studioDownloadBlueprint()">Download blueprint</button>
      </div>
    </div>

    ${audit && audit.status === "red" ? `<div class="studio-error">Audit is red. Fix the failing checks, or accept named gaps below before approving.</div>` : ""}
    ${audit && audit.status === "amber" ? `<div class="studio-warn">Audit is amber: ${studioEsc((audit.accepted_gaps || []).length)} accepted gap(s). Review them before approving or publishing.</div>` : ""}

    <div class="studio-stats">
      <div><strong>${counts.features}</strong><span>features</span></div>
      <div><strong>${counts.milestones}</strong><span>milestones</span></div>
      <div><strong>${counts.tests}</strong><span>tests</span></div>
      <div><strong>${counts.assets}</strong><span>assets</span></div>
      <div><strong>${studioEsc((bp.production || {}).budget ? ((bp.production.budget.currency || "USD") + " " + (bp.production.budget.project || {}).hard_cap) : "—")}</strong><span>hard cap</span></div>
    </div>

    <h3 class="studio-section-title">Completeness audit</h3>
    ${audit
      ? `<p class="studio-meta">${studioEsc(audit.audit_id)} · ruleset ${studioEsc(audit.ruleset_version)} · ${audit.summary.passed} pass, ${audit.summary.failed} fail, ${audit.summary.accepted} accepted, ${audit.summary.not_applicable} n/a</p>
         <div class="check-list">${checkRows}</div>
         ${studioGapPanelHtml(audit)}
         ${studioAcceptedGapsHtml(audit)}`
      : `<div class="studio-empty compact"><p>No audit yet. Run one to evaluate the 16 completeness checks.</p></div>`}

    <h3 class="studio-section-title">Engine adapter · ${studioEsc(engine)}</h3>
    ${engineSummary}
    <div class="studio-actions">
      ${studioEngineActionsHtml(engine, project)}
    </div>

    <h3 class="studio-section-title">Harness runs</h3>
    <div class="studio-actions">
      <button class="btn secondary small" onclick="studioHarnessLaunch()">Launch harness (${studioEsc(engine)} ${engine === "unity" ? "generate + build" : "generate + import + build"})</button>
      <button class="btn secondary small" onclick="studioHarnessStartBackground()">Start background job</button>
      <button class="btn secondary small" onclick="studioHarnessStartExternal()">Start external job</button>
      <button class="btn secondary small" onclick="studioHarnessStartQueue()">Start queue job</button>
      <button class="btn secondary small" onclick="studioShowProject('${studioEsc(project.id)}')">Refresh runs</button>
    </div>
    <table class="studio-table" style="margin-top:0.7rem;">
      <thead><tr><th>Run</th><th>Status</th><th>Progress</th><th>Steps</th><th>Artifacts</th><th>Actions</th></tr></thead>
      <tbody>${harnessRows || `<tr><td colspan="6">No harness runs yet.</td></tr>`}</tbody>
    </table>

    <h3 class="studio-section-title">Reference Board  visual direction</h3>
    ${referenceBoardPanel}

    <h3 class="studio-section-title">Asset Plan  DEX first</h3>
    ${assetPlanPanel}

    <h3 class="studio-section-title">Plan Room  engine and build plan</h3>
    ${planRoomPanel}

    <h3 class="studio-section-title">AI skills · game design</h3>
    ${skillsHtml}
    <p class="studio-section-title" style="font-size:0.9rem;">Design brief · provider or manual</p>
    ${designHtml}

    <h3 class="studio-section-title">Live playtest</h3>
    ${jevHtml}
    ${liveHtml}
    <details class="studio-panel" id="studio-live-form">
      <summary>New live test</summary>
      <div class="wizard-row">
        <div class="field-group"><label>Seconds</label><input id="live-seconds" type="number" min="3" max="300" value="20"></div>
        <div class="field-group"><label>Policy</label><select id="live-policy"><option value="scripted">Scripted keys (no AI)</option><option value="bridge">Autoplay via game bridge (no AI)</option><option value="selection">RTS selection proof (no AI)</option><option value="save-load">Save-load round-trip (no AI)</option><option value="dialogue">Dialogue module proof (no AI)</option><option value="jev">Jev decisions (needs game bridge + key)</option></select></div>
        <div class="field-group"><label>Game bridge URL (bridge/selection/save-load/dialogue/Jev)</label><input id="live-bridge" placeholder="http://127.0.0.1:8770"></div>
      </div>
      <label class="studio-check"><input type="checkbox" id="live-record" checked> Record with OBS Studio</label>
      <label class="studio-check"><input type="checkbox" id="live-headless"> Headless bridge (batchmode, no window)</label>
      <div class="studio-actions">
        <button class="btn small" onclick="studioStartLiveTest()">Start live test</button>
        <button class="btn secondary small" onclick="studioCheckJev()">Check Jev key</button>
      </div>
      <p class="studio-meta">The game window takes focus while the test runs. Scripted keys use W/A/S/D/Space. The bridge policy plays through the game's local HTTP bridge; the selection policy clicks RTS units; the save-load policy saves, moves, and restores state; the dialogue policy advances a module dialogue and picks a reply. Jev picks its actions from the same bridge with a TypeSafe key (see docs/LIVE_PLAYTEST.md). Headless bridge runs use batchmode + nographics and do not record OBS video.</p>
    </details>

    <h3 class="studio-section-title">Cinematic Lab</h3>
    ${cinematicPanel}

    <h3 class="studio-section-title">Queue dispatcher</h3>
    ${queueHtml}
    <div class="studio-actions">
      <button class="btn secondary small" onclick="studioHarnessStartQueue()">Start queue job</button>
      <button class="btn secondary small" onclick="studioHarnessAutoscale()">Autoscale workers</button>
      <button class="btn secondary small" onclick="studioQueueControllerStart()">Start autoscaler</button>
      <button class="btn secondary small" onclick="studioQueueControllerStop()">Stop autoscaler</button>
      <button class="btn secondary small" onclick="studioShowProject('${studioEsc(project.id)}')">Refresh queue</button>
    </div>

    <h3 class="studio-section-title">Authored composition</h3>
    ${compositionPanel}
    <div class="studio-actions">
      <button class="btn secondary small" onclick="studioEngineScreenshot()">Capture screenshot</button>
    </div>
    ${engine === "unity" ? screenshotHtml : `<p class="studio-meta">Latest ${studioEsc(engine)} screenshot is shown in the adapter panel above.</p>`}

    <h3 class="studio-section-title">Visual regression</h3>
    ${visualRefHtml}
    ${referenceSetHtml}
    ${visualCmpHtml}
    ${semanticsHtml}
    ${sequenceHtml}
    <div class="studio-actions">
      <button class="btn small" onclick="studioApproveVisualReference()">Approve latest screenshot as reference</button>
      <button class="btn secondary small" onclick="studioShowProject('${studioEsc(project.id)}')">Refresh comparison</button>
    </div>

    <h3 class="studio-section-title">Visual regression settings</h3>
    ${visualSettingsPanel}

    ${engine === "unity" ? `<h3 class="studio-section-title">WebGL browser smoke</h3>
    ${webglSmokeHtml}
    <div class="studio-actions">
      <button class="btn secondary small" onclick="studioWebglSmoke()">Run WebGL smoke test</button>
    </div>` : ""}

    <h3 class="studio-section-title">Clean-machine build</h3>
    ${engineCleanHtml}
    <div class="studio-actions">
      <button class="btn secondary small" onclick="studioEngineClean('windows')">Clean Windows</button>
      ${engine === "godot" ? `<button class="btn secondary small" onclick="studioEngineClean('linux')">Clean Linux</button>` : ""}
      ${engine === "unity"
        ? `<button class="btn secondary small" onclick="studioEngineClean('webgl')">Clean WebGL</button>
           <button class="btn secondary small" onclick="studioEngineClean('linux')">Clean Linux</button>
           <button class="btn secondary small" onclick="studioEngineClean('macos')">Clean macOS</button>`
        : ""}
    </div>

    ${engine === "unity" ? `<h3 class="studio-section-title">Executable smoke</h3>
    ${artifactSmokeHtml}
    <div class="studio-actions">
      <button class="btn secondary small" onclick="studioArtifactSmoke('windows')">Smoke Windows</button>
      <button class="btn secondary small" onclick="studioArtifactSmoke('linux')">Smoke Linux</button>
      <button class="btn secondary small" onclick="studioArtifactSmoke('macos')">Smoke macOS</button>
    </div>

    <h3 class="studio-section-title">WSL clean machine</h3>
    ${wslCleanHtml}
    <div class="studio-actions">
      <button class="btn secondary small" onclick="studioWslClean()">Verify Linux in fresh WSL</button>
    </div>

    <h3 class="studio-section-title">Docker clean machine</h3>
    ${dockerCleanHtml}
    <div class="studio-actions">
      <button class="btn secondary small" onclick="studioDockerClean()">Verify Linux in Docker</button>
    </div>` : ""}

    <h3 class="studio-section-title">Releases</h3>
    ${releases.length
      ? `<table class="studio-table">
           <thead><tr><th>Version</th><th>Status</th><th>Gate</th><th>Published</th><th>Platforms</th><th>Evidence</th></tr></thead>
           <tbody>${releaseRows}</tbody>
         </table>`
      : `<p class="studio-meta">No releases yet. Create one to run the 21-check gate and publish.</p>`}
    ${studioReleaseFormHtml(engine, project, engineStatus, releases)}
    <div class="studio-actions">
      <button class="btn secondary small" onclick="studioFocusReleaseForm()">New release</button>
    </div>

    <h3 class="studio-section-title">Revisions</h3>
    <table class="studio-table">
      <thead><tr><th>Revision</th><th>Parent</th><th>Status</th><th>Created</th><th>Approved by</th></tr></thead>
      <tbody>${revisionRows || `<tr><td colspan="5">No revisions.</td></tr>`}</tbody>
    </table>

    <h3 class="studio-section-title">Blueprint snapshot</h3>
    <pre class="studio-json">${studioEsc(JSON.stringify(bp, null, 2))}</pre>
  `;

  if (studioState.harnessTimer) {
    clearTimeout(studioState.harnessTimer);
    studioState.harnessTimer = null;
  }
  if (harnessRuns.some((r) => r.status === "queued" || r.status === "running")) {
    studioState.harnessTimer = setTimeout(() => {
      studioState.harnessTimer = null;
      if (!location.hash.startsWith("#studio/")) return;
      studioShowProject(project.id).catch(() => {});
    }, 4000);
  }
}

function studioDatePlus(days) {
  const d = new Date();
  d.setDate(d.getDate() + Number(days || 0));
  return d.toISOString().slice(0, 10);
}

function studioGapPanelHtml(audit) {
  const failing = (audit.checks || []).filter((c) => c.status === "fail");
  if (!failing.length) return "";
  return `
    <div class="gap-panel">
      <h4>Accept selected gaps</h4>
      <p class="studio-meta">Accepting is an explicit, named exception. It does not fix the finding; it records why the build may proceed and when it must be reviewed. The resulting audit becomes amber.</p>
      <div class="gap-checks">
        ${failing.map((c) => `<label class="gap-check-row">
          <input type="checkbox" class="gap-check" value="${studioEsc(c.id)}">
          <span><code>${studioEsc(c.id)}</code> ${studioEsc(c.title)}</span>
        </label>`).join("")}
      </div>
      <div class="wizard-row">
        <div class="field-group"><label>Accepted by *</label><input id="gapAcceptedBy" value="Studio Owner"></div>
        <div class="field-group"><label>Review date *</label><input id="gapReviewDate" type="date" value="${studioDatePlus(7)}"></div>
      </div>
      <div class="field-group"><label>Rationale *</label><textarea id="gapRationale" rows="2" placeholder="Why can this proceed, and what will close the gap?"></textarea></div>
      <div class="field-group"><label>Description (optional)</label><input id="gapDescription" placeholder="Defaults to the selected check titles"></div>
      <button class="btn" onclick="studioAcceptSelectedGaps()">Accept selected gaps</button>
    </div>
  `;
}

function studioAcceptedGapsHtml(audit) {
  const gaps = audit.accepted_gaps || [];
  if (!gaps.length) return "";
  return `
    <h4 class="gap-title">Accepted gaps</h4>
    <div class="accepted-gaps">
      ${gaps.map((g) => `<div class="accepted-gap">
        <div><strong>${studioEsc(g.id)}</strong> ${studioBadge(g.status)}</div>
        <p>${studioEsc(g.description)}</p>
        <p class="studio-meta">${studioEsc(g.check_ids.join(", "))} · accepted by ${studioEsc(g.accepted_by)} · review ${studioEsc(g.review_date)}</p>
        <p class="studio-meta">${studioEsc(g.rationale)}</p>
      </div>`).join("")}
    </div>
  `;
}

async function studioAcceptSelectedGaps() {
  const project = studioState.currentProject;
  const audit = project && project.audit;
  if (!project || !audit) return;
  const checks = Array.from(document.querySelectorAll(".gap-check:checked")).map((el) => el.value);
  if (!checks.length) { toast("Select at least one failing check"); return; }
  const acceptedBy = (document.getElementById("gapAcceptedBy") || {}).value || "";
  const rationale = (document.getElementById("gapRationale") || {}).value || "";
  const reviewDate = (document.getElementById("gapReviewDate") || {}).value || "";
  const description = (document.getElementById("gapDescription") || {}).value || "";
  if (!acceptedBy.trim() || !rationale.trim() || !reviewDate) {
    toast("Accepted by, rationale, and review date are required");
    return;
  }
  try {
    const result = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/audits/${encodeURIComponent(audit.audit_id)}/accept-gaps`,
      {
        method: "POST",
        body: JSON.stringify({
          check_ids: checks,
          accepted_by: acceptedBy.trim(),
          rationale: rationale.trim(),
          review_date: reviewDate,
          description: description.trim() || null
        })
      }
    );
    toast(result.status === "amber"
      ? "Gaps accepted; audit is amber"
      : "Gaps accepted; audit is still red with " + result.summary.failed + " failing check(s)");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Could not accept gaps: " + err.message);
  }
}

async function studioRunProjectAudit() {
  const project = studioState.currentProject;
  if (!project || project.revision == null) return;
  try {
    await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/revisions/${project.revision}/audits`, {
      method: "POST", body: JSON.stringify({})
    });
    toast("Audit complete");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Audit failed: " + err.message);
  }
}

async function studioApproveCurrent() {
  const project = studioState.currentProject;
  if (!project) return;
  const audit = project.audit;
  if (!audit || !["green", "amber"].includes(audit.status)) {
    toast("Audit must be green or amber before approval");
    return;
  }
  if (audit.status === "amber") {
    const gaps = (audit.accepted_gaps || []).length;
    const publishWarning = audit.gate && audit.gate.can_publish_template === false
      ? "\n\nOne or more accepted gaps are past review or publication is otherwise blocked. Approval will be recorded, but template publication stays blocked."
      : "";
    if (!confirm(`Approve this revision with ${gaps} accepted gap(s)?${publishWarning}`)) return;
  }
  const name = prompt("Approved by (name):", "Studio Owner");
  if (!name) return;
  try {
    await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/revisions/${project.revision}/approve`, {
      method: "POST", body: JSON.stringify({ approved_by: name })
    });
    toast("Revision approved");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Approval failed: " + err.message);
  }
}

function studioDownloadBlueprint() {
  const project = studioState.currentProject;
  if (!project || !project.blueprint) return;
  const blob = new Blob([JSON.stringify(project.blueprint, null, 2)], { type: "application/json" });
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = `${project.id}-rev-${project.revision}.json`;
  document.body.appendChild(a);
  a.click();
  a.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1500);
}

async function studioUnityGenerate() {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    const result = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/unity/generate`, {
      method: "POST", body: "{}"
    });
    toast("Unity source generated · " + (result.installed_editor || "editor not found"));
    await studioShowProject(project.id);
  } catch (err) {
    toast("Unity generation failed: " + err.message);
  }
}

async function studioUnityBuild(target = "windows") {
  const project = studioState.currentProject;
  if (!project) return;
  if (!confirm(`Build the Unity ${target.toUpperCase()} target now? This can take several minutes.`)) return;
  busySet("unity-build", true, "indeterminate", 0, `Building Unity ${target}.`);
  try {
    const result = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/unity/build`, {
      method: "POST", body: JSON.stringify({ target })
    });
    toast(`Unity ${result.target || target} build complete · ` + result.artifact_bytes + " bytes");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Unity build failed: " + err.message);
  } finally {
    busySet("unity-build", false);
  }
}

async function studioEngineGenerate() {
  const project = studioState.currentProject;
  if (!project) return;
  const engine = studioEngineOf(project);
  busySet("engine-adapter", true, "indeterminate", 0, `Generating ${engine} source…`);
  try {
    const result = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/${engine}/generate`, {
      method: "POST", body: "{}"
    });
    const detail = result.module || result.exe_name || "source";
    toast(`${engine} source generated · ${detail}`);
    await studioShowProject(project.id);
  } catch (err) {
    toast(`${engine} generation failed: ` + err.message);
  } finally {
    busySet("engine-adapter", false);
  }
}

async function studioEngineImport() {
  const project = studioState.currentProject;
  if (!project) return;
  const engine = studioEngineOf(project);
  busySet("engine-adapter", true, "indeterminate", 0, `Importing ${engine} assets…`);
  try {
    const result = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/${engine}/import`, {
      method: "POST", body: "{}"
    });
    const counts = result.counts || {};
    toast(`${engine} import ${result.ok ? "complete" : "reported issues"} · models ${counts.models ?? result.models ?? "—"} · textures ${counts.textures ?? result.textures ?? "—"}`);
    await studioShowProject(project.id);
  } catch (err) {
    toast(`${engine} import failed: ` + err.message);
  } finally {
    busySet("engine-adapter", false);
  }
}

async function studioEngineBuild(target = "windows") {
  const project = studioState.currentProject;
  if (!project) return;
  const engine = studioEngineOf(project);
  if (!confirm(`Build the ${engine} ${String(target).toUpperCase()} target now? This can take several minutes.`)) return;
  busySet("engine-adapter", true, "indeterminate", 0, `Building ${engine} ${target}.`);
  try {
    const result = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/${engine}/build`, {
      method: "POST", body: JSON.stringify({ target })
    });
    toast(`${engine} ${result.target || target} build complete · ${result.artifact_bytes} bytes`);
    await studioShowProject(project.id);
  } catch (err) {
    toast(`${engine} build failed: ` + err.message);
  } finally {
    busySet("engine-adapter", false);
  }
}

async function studioEngineSmoke() {
  const project = studioState.currentProject;
  if (!project) return;
  const engine = studioEngineOf(project);
  busySet("engine-adapter", true, "indeterminate", 0, `Running ${engine} packaged smoke…`);
  try {
    const result = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/${engine}/smoke`, {
      method: "POST", body: "{}"
    });
    const report = result.report || {};
    toast(`${engine} smoke ${result.ok ? "passed" : "failed"} · textured ${report.textured_surfaces ?? "—"}/${report.surfaces ?? "—"}`);
    await studioShowProject(project.id);
  } catch (err) {
    toast(`${engine} smoke failed: ` + err.message);
  } finally {
    busySet("engine-adapter", false);
  }
}

async function studioEngineScreenshot() {
  const project = studioState.currentProject;
  if (!project) return;
  const engine = studioEngineOf(project);
  busySet("engine-adapter", true, "indeterminate", 0, `Capturing ${engine} screenshot…`);
  try {
    const shot = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/${engine}/screenshot`, {
      method: "POST", body: "{}"
    });
    toast(`Screenshot ${shot.width}×${shot.height} · ${shot.bytes} bytes`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Screenshot failed: " + err.message);
  } finally {
    busySet("engine-adapter", false);
  }
}

async function studioEngineClean(target = "windows") {
  const project = studioState.currentProject;
  if (!project) return;
  const engine = studioEngineOf(project);
  const verb = engine === "unity" ? "an isolated clean-machine" : "a fresh-workspace clean";
  if (!confirm(`Run ${verb} ${String(target).toUpperCase()} build? This can take several minutes.`)) return;
  busySet("engine-clean", true, "indeterminate", 0, `Running ${engine} clean ${target} build…`);
  try {
    const endpoint = engine === "unity" ? "clean-build" : `${engine}-clean-build`;
    const result = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/${endpoint}`, {
      method: "POST", body: JSON.stringify({ target })
    });
    toast(`Clean build ${result.ok ? "passed" : "failed"} · ${result.target || target} · ${result.duration_seconds}s`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Clean build failed: " + err.message);
  } finally {
    busySet("engine-clean", false);
  }
}

async function studioHarnessLaunch() {
  const project = studioState.currentProject;
  if (!project) return;
  const engine = studioEngineOf(project);
  if (!confirm(`Launch the harness (${engine} generate + import + build)? This can take several minutes.`)) return;
  busySet("harness-run", true, "indeterminate", 0, "Harness running…");
  try {
    const run = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/harness/launch`, {
      method: "POST", body: JSON.stringify({ steps: studioEngineSteps(studioEngineOf(project)) })
    });
    toast("Harness " + run.status + " · " + (run.artifacts || []).length + " artifact(s)");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Harness failed: " + err.message);
  } finally {
    busySet("harness-run", false);
  }
}

async function studioHarnessStartBackground() {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    const run = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/harness/jobs`, {
      method: "POST", body: JSON.stringify({ steps: studioEngineSteps(studioEngineOf(project)) })
    });
    toast("Background job " + run.run_id + " queued. Progress is saved after every step.");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Background job failed to start: " + err.message);
  }
}

async function studioHarnessStartExternal() {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    const run = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/harness/jobs`, {
      method: "POST", body: JSON.stringify({
        steps: studioEngineSteps(studioEngineOf(project)),
        dispatch: "external",
        launch_worker: true
      })
    });
    toast("External job " + run.run_id + " queued. A separate worker will claim it.");
    await studioShowProject(project.id);
  } catch (err) {
    toast("External job failed to start: " + err.message);
  }
}

async function studioHarnessStartQueue() {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    const run = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/harness/jobs`, {
      method: "POST", body: JSON.stringify({
        steps: studioEngineSteps(studioEngineOf(project)),
        dispatch: "queue",
        launch_worker: true
      })
    });
    toast("Queue job " + run.run_id + " enqueued as " + run.queue_job_id + ".");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Queue job failed to start: " + err.message);
  }
}

async function studioHarnessAutoscale() {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    const scaled = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/harness/queue/autoscale`, {
      method: "POST", body: JSON.stringify({ max_workers: 2, min_workers: 0 })
    });
    toast("Queue autoscale: " + scaled.spawned + " worker(s) spawned, " +
          scaled.queued + " queued, " + scaled.active + " active.");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Queue autoscale failed: " + err.message);
  }
}

async function studioQueueControllerStart() {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    const controller = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/harness/queue/controller/start`, {
      method: "POST", body: JSON.stringify({
        interval_seconds: 2, min_workers: 0, max_workers: 2,
        lease_seconds: 300, cooldown_seconds: 10,
        metrics_window_seconds: 60, max_queue_latency_seconds: 120,
        min_throughput_per_minute: 0.5, max_failure_rate: 0.2,
        max_idle_workers: 0
      })
    });
    toast("Queue autoscaler " + (controller.running ? "started" : "not running") +
          " · " + controller.controller_id);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Autoscaler start failed: " + err.message);
  }
}

async function studioQueueControllerStop() {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    const controller = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/harness/queue/controller/stop`, {
      method: "POST"
    });
    toast("Queue autoscaler stopped at " + (controller.last_tick || "no tick yet") + ".");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Autoscaler stop failed: " + err.message);
  }
}

async function studioHarnessCancel(runId) {
  const project = studioState.currentProject;
  if (!project) return;
  if (!confirm("Cancel this harness run? A running step finishes, then the job stops.")) return;
  try {
    const run = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/harness/runs/${encodeURIComponent(runId)}/cancel`, {
      method: "POST", body: JSON.stringify({ cancelled_by: "Studio Owner" })
    });
    toast("Cancel requested; run is " + run.status + ".");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Cancel failed: " + err.message);
  }
}

async function studioHarnessPause(runId) {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    const run = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/harness/runs/${encodeURIComponent(runId)}/pause`, {
      method: "POST"
    });
    toast("Pause requested; run is " + run.status + ".");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Pause failed: " + err.message);
  }
}

async function studioHarnessResume(runId) {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    const run = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/harness/runs/${encodeURIComponent(runId)}/resume`, {
      method: "POST"
    });
    toast("Resumed at " + run.status + ".");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Resume failed: " + err.message);
  }
}

async function studioUnityScreenshot() {
  const project = studioState.currentProject;
  if (!project) return;
  busySet("harness-run", true, "indeterminate", 0, "Capturing screenshot…");
  try {
    const shot = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/unity/screenshot`, { method: "POST" });
    toast("Screenshot " + shot.width + "×" + shot.height + " · " + shot.bytes + " bytes");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Screenshot failed: " + err.message);
  } finally {
    busySet("harness-run", false);
  }
}

async function studioWebglSmoke() {
  const project = studioState.currentProject;
  if (!project) return;
  busySet("harness-run", true, "indeterminate", 0, "Running WebGL browser smoke test…");
  try {
    const result = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/unity/webgl/smoke`, { method: "POST" });
    toast("WebGL smoke " + (result.ok ? "passed" : "failed") + " · " + result.canvas_width + "×" + result.canvas_height);
    await studioShowProject(project.id);
  } catch (err) {
    toast("WebGL smoke failed: " + err.message);
  } finally {
    busySet("harness-run", false);
  }
}

async function studioCleanBuild(target = "windows") {
  const project = studioState.currentProject;
  if (!project) return;
  if (!confirm(`Run an isolated clean-machine ${target.toUpperCase()} build? This can take several minutes and uses a fresh Library.`)) return;
  busySet("harness-run", true, "indeterminate", 0, `Running clean-machine ${target} build…`);
  try {
    const result = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/clean-build`, {
      method: "POST", body: JSON.stringify({ target })
    });
    toast("Clean build " + (result.ok ? "passed" : "failed") + " · " + result.target + " · " + result.duration_seconds + "s");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Clean build failed: " + err.message);
  } finally {
    busySet("harness-run", false);
  }
}

async function studioArtifactSmoke(target = "windows") {
  const project = studioState.currentProject;
  if (!project) return;
  busySet("harness-run", true, "indeterminate", 0, `Running ${target} executable smoke.`);
  try {
    const result = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/artifact-smoke`, {
      method: "POST", body: JSON.stringify({ target })
    });
    const execution = (result.result || {}).execution || "blocked";
    toast("Executable smoke " + (result.ok ? "passed" : "failed") + " · " + target + " · " + execution);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Executable smoke failed: " + err.message);
  } finally {
    busySet("harness-run", false);
  }
}

async function studioWslClean() {
  const project = studioState.currentProject;
  if (!project) return;
  if (!confirm("Import a fresh WSL rootfs, run the Linux artifact, and discard the guest? This can take a few minutes.")) return;
  busySet("harness-run", true, "indeterminate", 0, "Running WSL clean-machine verification.");
  try {
    const result = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/wsl-clean`, {
      method: "POST", body: JSON.stringify({ target: "linux" })
    });
    toast("WSL clean " + (result.ok ? "passed" : "failed") + " · " +
          ((result.verification || {}).initialized ? "initialized" : "no engine") +
          " · " + result.duration_seconds + "s");
    await studioShowProject(project.id);
  } catch (err) {
    toast("WSL clean verification failed: " + err.message);
  } finally {
    busySet("harness-run", false);
  }
}

async function studioDockerClean() {
  const project = studioState.currentProject;
  if (!project) return;
  if (!confirm("Run the Linux artifact in a fresh Docker container with no host mounts or network?")) return;
  busySet("harness-run", true, "indeterminate", 0, "Running Docker clean-machine verification.");
  try {
    const result = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/docker-clean`, {
      method: "POST", body: JSON.stringify({ target: "linux" })
    });
    toast("Docker clean " + (result.ok ? "passed" : "failed") + " · " +
          ((result.verification || {}).initialized ? "initialized" : "no engine") +
          " · " + result.duration_seconds + "s");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Docker clean verification failed: " + err.message);
  } finally {
    busySet("harness-run", false);
  }
}

async function studioSaveComposition() {
  const project = studioState.currentProject;
  const editor = document.getElementById("composition-editor");
  if (!project || !editor) return;
  let documentValue;
  try {
    documentValue = JSON.parse(editor.value);
  } catch (err) {
    toast("Composition JSON is invalid: " + err.message);
    return;
  }
  try {
    await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/composition`, {
      method: "PUT", body: JSON.stringify({ document: documentValue })
    });
    toast("Composition saved. Regenerate Unity to apply it.");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Composition rejected: " + err.message);
  }
}

async function studioResetComposition() {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    const result = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/composition`, {
      method: "DELETE"
    });
    toast(result.removed ? "Project composition reset to the default layout." : "Already using the default layout.");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Reset failed: " + err.message);
  }
}

async function studioApproveVisualReference() {
  const project = studioState.currentProject;
  if (!project) return;
  if (!confirm("Approve the latest screenshot as the visual regression reference? Future captures will be compared against it.")) return;
  try {
    const reference = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/visual/reference`, {
      method: "POST", body: JSON.stringify({ approved_by: "Studio Owner" })
    });
    toast("Reference approved by " + reference.approved_by + " · " + reference.width + "×" + reference.height);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Reference approval failed: " + err.message);
  }
}

async function studioApproveNamedReference() {
  const project = studioState.currentProject;
  if (!project) return;
  const nameBox = document.getElementById("visual-ref-name");
  const platformBox = document.getElementById("visual-ref-platform");
  const variantBox = document.getElementById("visual-ref-variant");
  const prefixBox = document.getElementById("visual-ref-prefix");
  const name = ((nameBox || {}).value || "").trim().toLowerCase();
  if (!name) {
    toast("Name the reference first.");
    return;
  }
  if (!confirm(`Approve the matching latest screenshot as reference ${name}?`)) return;
  try {
    const reference = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/visual/reference`, {
      method: "POST",
      body: JSON.stringify({
        approved_by: "Studio Owner",
        name,
        platform: ((platformBox || {}).value || "").trim(),
        variant: ((variantBox || {}).value || "").trim(),
        screenshot_prefix: ((prefixBox || {}).value || "").trim(),
        select: true
      })
    });
    toast(`Reference ${reference.name} approved (${reference.width}x${reference.height}).`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Named reference approval failed: " + err.message);
  }
}

async function studioSelectVisualReference(name) {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/visual/references/select`, {
      method: "POST", body: JSON.stringify({ name })
    });
    toast(`Selected visual reference ${name}.`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Could not select the reference: " + err.message);
  }
}

async function studioDeleteVisualReference(name) {
  const project = studioState.currentProject;
  if (!project) return;
  if (!confirm(`Delete visual reference ${name}?`)) return;
  try {
    await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/visual/references/${encodeURIComponent(name)}`, {
      method: "DELETE"
    });
    toast(`Deleted visual reference ${name}.`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Could not delete the reference: " + err.message);
  }
}

async function studioApproveVisualSequence() {
  const project = studioState.currentProject;
  if (!project) return;
  const nameBox = document.getElementById("visual-sequence-name");
  const platformBox = document.getElementById("visual-sequence-platform");
  const variantBox = document.getElementById("visual-sequence-variant");
  const fpsBox = document.getElementById("visual-sequence-fps");
  const name = ((nameBox || {}).value || "").trim().toLowerCase();
  if (!name) {
    toast("Name the motion sequence first.");
    return;
  }
  const fpsValue = ((fpsBox || {}).value || "").trim();
  const payload = {
    name,
    approved_by: "Studio Owner",
    platform: ((platformBox || {}).value || "").trim(),
    variant: ((variantBox || {}).value || "").trim()
  };
  if (fpsValue) payload.fps = Number(fpsValue);
  try {
    const data = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/visual/sequences/approve`,
      { method: "POST", body: JSON.stringify(payload) });
    toast(`Approved motion sequence ${data.sequence.name} (${data.sequence.frame_count} frames).`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Motion sequence approval failed: " + err.message);
  }
}

async function studioCaptureEngineSequence() {
  const project = studioState.currentProject;
  if (!project) return;
  const nameBox = document.getElementById("visual-sequence-name");
  const platformBox = document.getElementById("visual-sequence-platform");
  const variantBox = document.getElementById("visual-sequence-variant");
  const fpsBox = document.getElementById("visual-sequence-fps");
  const name = ((nameBox || {}).value || "").trim().toLowerCase();
  if (!name) {
    toast("Name the motion sequence first.");
    return;
  }
  const fpsValue = ((fpsBox || {}).value || "").trim();
  const sequenceConfig = studioEngineSequenceConfig(studioEngineOf(project));
  if (!sequenceConfig.endpoint) {
    toast("This engine has no deterministic sequence capture yet.");
    return;
  }
  const endpoint = sequenceConfig.endpoint;
  const defaultFps = sequenceConfig.fps;
  const fps = fpsValue ? Number(fpsValue) : defaultFps;
  if (!Number.isFinite(fps) || fps < 1 || fps > sequenceConfig.maxFps) {
    toast(`Capture FPS must be between 1 and ${sequenceConfig.maxFps}.`);
    return;
  }
  try {
    const captured = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/${endpoint}`,
      { method: "POST", body: JSON.stringify({ count: sequenceConfig.count, fps: fps || defaultFps }) });
    const frames = (captured.frames || []).map((item) => item.path).filter(Boolean);
    if (!frames.length) throw new Error("no frames were captured");
    const approved = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/visual/sequences/approve`,
      { method: "POST", body: JSON.stringify({
        name,
        frames,
        approved_by: "Studio Owner",
        platform: ((platformBox || {}).value || "").trim(),
        variant: ((variantBox || {}).value || "").trim(),
        fps: fps || defaultFps
      }) });
    toast(`Captured and approved ${approved.sequence.frame_count} frames for ${name}.`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Engine sequence capture failed: " + err.message);
  }
}

async function studioCompareVisualSequence(name) {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    const data = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/visual/sequences/${encodeURIComponent(name)}/compare`,
      { method: "POST", body: "{}" });
    studioState.visualSequenceComparison = data;
    studioRenderProject();
    toast(`Sequence ${name}: ${data.status}.`);
  } catch (err) {
    toast("Motion sequence comparison failed: " + err.message);
  }
}

async function studioDeleteVisualSequence(name) {
  const project = studioState.currentProject;
  if (!project) return;
  if (!confirm(`Delete motion sequence ${name}?`)) return;
  try {
    await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/visual/sequences/${encodeURIComponent(name)}`,
      { method: "DELETE" });
    studioState.visualSequenceComparison = null;
    toast(`Deleted motion sequence ${name}.`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Could not delete the motion sequence: " + err.message);
  }
}

async function studioLearnSemantics() {
  const project = studioState.currentProject;
  if (!project) return;
  const selects = Array.from(
    document.querySelectorAll("#studio-semantic-labels select[data-instance-id]"));
  const labels = {};
  selects.forEach((select) => {
    labels[select.dataset.instanceId] = select.value;
  });
  if (!Object.keys(labels).length) {
    toast("Enable auto instances and run a comparison before labeling.");
    return;
  }
  busySet("visual-settings", true, "indeterminate", 0,
    "Learning semantic labels from the reference.");
  try {
    const data = await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/visual/semantics/learn`,
      { method: "POST", body: JSON.stringify({
        approved_by: "Studio Owner",
        labels
      }) });
    const samples = ((data.semantics || {}).samples || []).length;
    toast(`Learned ${samples} semantic sample(s).`);
    await studioShowProject(project.id);
  } catch (err) {
    toast("Could not learn semantic labels: " + err.message);
  } finally {
    busySet("visual-settings", false);
  }
}

async function studioResetSemantics() {
  const project = studioState.currentProject;
  if (!project) return;
  if (!confirm("Clear the learned semantic labels for this project?")) return;
  busySet("visual-settings", true, "indeterminate", 0,
    "Clearing semantic labels.");
  try {
    await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/visual/semantics`,
      { method: "DELETE" });
    toast("Semantic labels cleared.");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Could not clear semantic labels: " + err.message);
  } finally {
    busySet("visual-settings", false);
  }
}

async function studioSetPerceptual(enabled) {
  const project = studioState.currentProject;
  if (!project) return;
  const current = ((studioState.visualSettings || {}).settings) || {};
  const perceptual = Object.assign({}, current.perceptual || {}, {
    enabled: enabled, provider: "clip", min_similarity: 0.97
  });
  const settings = Object.assign({}, current, { perceptual });
  busySet("visual-settings", true, "indeterminate", 0, "Updating perceptual metric.");
  try {
    await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/visual/settings`,
      { method: "PUT", body: JSON.stringify({ settings }) });
    await studioShowProject(project.id);
    toast(`CLIP perceptual metric ${enabled ? "enabled" : "disabled"}.`);
  } catch (err) {
    toast("Perceptual metric update failed: " + err.message);
  } finally {
    busySet("visual-settings", false);
  }
}

async function studioUseClipPerceptual() {
  return studioSetPerceptual(true);
}

async function studioDisablePerceptual() {
  return studioSetPerceptual(false);
}

async function studioSetSegmentationProvider(provider) {
  const project = studioState.currentProject;
  if (!project) return;
  const current = ((studioState.visualSettings || {}).settings) || {};
  const instances = Object.assign({}, current.instances || {}, {
    enabled: true, provider: provider, threshold: 0.5
  });
  const settings = Object.assign({}, current, { instances: instances });
  busySet("visual-settings", true, "indeterminate", 0, "Updating visual detector.");
  try {
    await studioFetch(
      `/api/projects/${encodeURIComponent(project.id)}/visual/settings`,
      { method: "PUT", body: JSON.stringify({ settings: settings }) }
    );
    await studioShowProject(project.id);
    toast(`Visual detector set to ${provider}`);
  } catch (err) {
    toast("Detector update failed: " + err.message);
  } finally {
    busySet("visual-settings", false);
  }
}

async function studioUseLearnedSegmentation() {
  return studioSetSegmentationProvider("u2netp");
}

async function studioUseClassicalSegmentation() {
  return studioSetSegmentationProvider("classical");
}

async function studioSaveVisualSettings() {
  const project = studioState.currentProject;
  const editor = document.getElementById("visual-settings-editor");
  if (!project || !editor) return;
  let settings;
  try {
    settings = JSON.parse(editor.value);
  } catch (err) {
    toast("Visual settings JSON is invalid: " + err.message);
    return;
  }
  try {
    await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/visual/settings`, {
      method: "PUT", body: JSON.stringify({ settings })
    });
    toast("Visual regression settings saved.");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Visual settings rejected: " + err.message);
  }
}

async function studioResetVisualSettings() {
  const project = studioState.currentProject;
  if (!project) return;
  try {
    await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/visual/settings`, {
      method: "PUT", body: JSON.stringify({ settings: {} })
    });
    toast("Visual regression settings reset to defaults.");
    await studioShowProject(project.id);
  } catch (err) {
    toast("Reset failed: " + err.message);
  }
}

// ---------------------------------------------------------------------------
// Studio generated assets - review queue and approval
// ---------------------------------------------------------------------------

function studioGeneratedState() {
  if (!studioState.generated) {
    studioState.generated = {
      assets: [], projects: [], status: "pending", project: "", category: "",
      selected: null, error: "", formProject: ""
    };
  }
  return studioState.generated;
}

async function studioShowGenerated() {
  studioState.mode = "generated";
  const root = studioRoot();
  if (root) root.innerHTML = `<div class="studio-loading">Loading generated assets…</div>`;
  const s = studioGeneratedState();
  s.error = "";
  s.selected = null;
  await studioReloadGenerated();
}

async function studioReloadGenerated() {
  const s = studioGeneratedState();
  try {
    const [assets, projects] = await Promise.all([
      studioFetch("/api/generated"),
      studioFetch("/api/projects")
    ]);
    s.assets = assets.assets || [];
    s.projects = projects.projects || [];
    if (!s.formProject || !s.projects.some((p) => p.id === s.formProject)) {
      s.formProject = s.projects.length ? s.projects[0].id : "";
    }
    if (s.selected) {
      try {
        s.selected = await studioFetch(
          `/api/projects/${encodeURIComponent(s.selected.project_id)}/generated/${encodeURIComponent(s.selected.asset_id)}`
        );
      } catch (e) {
        s.selected = null;
      }
    }
    studioGeneratedRender();
  } catch (err) {
    s.error = err.message;
    studioGeneratedRender();
  }
}

function studioGeneratedFiltered(s) {
  return (s.assets || []).filter((a) => {
    if (s.status !== "all" && a.status !== s.status) return false;
    if (s.project && a.project_id !== s.project) return false;
    if (s.category && a.category !== s.category) return false;
    return true;
  });
}

function studioGeneratedPreviewUrl(record) {
  return `/api/projects/${encodeURIComponent(record.project_id)}/generated/${encodeURIComponent(record.asset_id)}/preview?v=${encodeURIComponent(record.version)}`;
}

function studioGeneratedRender() {
  const root = studioRoot();
  const s = studioGeneratedState();
  if (!root) return;

  const categories = Array.from(new Set((s.assets || []).map((a) => a.category))).sort();
  const filtered = studioGeneratedFiltered(s);
  const projectOptions = (s.projects || []).map((p) =>
    `<option value="${studioEsc(p.id)}" ${p.id === s.project ? "selected" : ""}>${studioEsc(p.name)}</option>`
  ).join("");
  const formProjectOptions = (s.projects || []).map((p) =>
    `<option value="${studioEsc(p.id)}" ${p.id === s.formProject ? "selected" : ""}>${studioEsc(p.name)}</option>`
  ).join("");

  const rows = filtered.length ? filtered.map((a) => {
    const thumb = a.preview_path
      ? `<img src="${studioEsc(studioGeneratedPreviewUrl(a))}" alt="" loading="lazy">`
      : `<span class="generated-icon">${studioEsc((a.category || "?").slice(0, 2).toUpperCase())}</span>`;
    const selected = s.selected && s.selected.project_id === a.project_id && s.selected.asset_id === a.asset_id;
    return `<button class="generated-row ${selected ? "selected" : ""}" onclick="studioGeneratedSelect('${studioEsc(a.project_id)}','${studioEsc(a.asset_id)}')">
      <span class="generated-thumb">${thumb}</span>
      <span class="generated-main">
        <strong>${studioEsc(a.name)}</strong>
        <span class="studio-meta">${studioEsc(a.project_name || a.project_id)} · ${studioEsc(a.category)} · v${studioEsc(a.version)}</span>
        <span class="studio-meta">${studioEsc(a.provider || "—")} / ${studioEsc(a.model || "—")}</span>
      </span>
      ${studioBadge(a.status)}
    </button>`;
  }).join("") : `<div class="studio-empty compact"><p>No generated assets match this filter.</p></div>`;

  let detail = `<div class="studio-empty compact"><p>Select an asset to review provenance, validation, and approval actions.</p></div>`;
  if (s.selected) {
    const a = s.selected;
    const versions = (a.versions || []).map((v) => `
      <div class="generated-version">
        <span>v${studioEsc(v.version)}</span>
        ${studioBadge(v.status)}
        <span class="studio-meta">${studioEsc((v.created_at || "").replace("T", " ").slice(0, 16))}</span>
        <span class="studio-meta">${studioEsc(v.approved_by || v.rejected_by || "—")}</span>
      </div>`).join("");
    const pending = a.status === "pending";
    const preview = a.preview_path
      ? `<img class="generated-preview" src="${studioEsc(studioGeneratedPreviewUrl(a))}" alt="${studioEsc(a.name)} preview">`
      : `<div class="generated-preview empty">No preview</div>`;
    detail = `
      <div class="generated-detail">
        ${preview}
        <div class="generated-detail-head">
          <div><h3>${studioEsc(a.name)}</h3><p class="studio-meta">${studioEsc(a.project_name || a.project_id)} · ${studioEsc(a.category)} · v${studioEsc(a.version)}</p></div>
          ${studioBadge(a.status)}
        </div>
        ${a.raw ? `<div class="studio-warn">Raw AI/procedural source. Approval requires a normalised file and normalisation metadata.</div>` : ""}
        ${a.duplicate_of ? `<div class="studio-warn">Duplicate hash of ${studioEsc(a.duplicate_of.asset_id)} v${studioEsc(a.duplicate_of.version)} (${studioEsc(a.duplicate_of.status)}).</div>` : ""}
        <dl class="generated-meta">
          <dt>Provenance</dt><dd>${studioEsc(a.provider || "—")} / ${studioEsc(a.model || "—")}</dd>
          <dt>Skills</dt><dd>${studioEsc((a.skills || []).join(", ") || "—")}</dd>
          <dt>Prompt</dt><dd>${studioEsc(a.prompt || "—")}</dd>
          <dt>Pipeline</dt><dd>${studioEsc(a.pipeline || "—")} ${a.tool ? "· " + studioEsc(a.tool) : ""}</dd>
          <dt>Licence</dt><dd>${studioEsc(a.licence_id)}</dd>
          <dt>Rights</dt><dd>${studioEsc(a.rights_note || "—")}</dd>
          <dt>Hash</dt><dd class="generated-path">${studioEsc(a.hash)}</dd>
          <dt>Source</dt><dd class="generated-path">${studioEsc(a.source_path)}</dd>
          <dt>Final</dt><dd class="generated-path">${studioEsc(a.final_path || "—")}</dd>
          <dt>Catalog</dt><dd class="generated-path">${studioEsc(a.catalog_path || "—")}</dd>
          <dt>Metadata</dt><dd class="generated-path">${studioEsc(a.metadata_path || "—")}</dd>
          <dt>Engine import</dt><dd>${studioEsc(JSON.stringify(a.engine_import || {}))}</dd>
          <dt>Normalisation</dt><dd>${studioEsc(JSON.stringify(a.normalisation || {}))}</dd>
        </dl>
        <h4>Versions</h4>
        <div class="generated-versions">${versions}</div>
        ${pending ? `<div class="studio-actions">
          <button class="btn" onclick="studioGeneratedApprove()">Approve and catalogue</button>
          <button class="btn secondary" onclick="studioGeneratedReject()">Reject</button>
          <button class="btn secondary" onclick="studioGeneratedSourceOnly()">Mark source-only</button>
        </div>` : ""}
        ${a.status === "approved" ? `<div class="studio-actions">
          <button class="btn" onclick="studioGeneratedCast()">Cast into blueprint</button>
        </div>` : ""}
        ${a.catalog_path ? `<p class="studio-hint">Catalogued at ${studioEsc(a.catalog_path)}. Run a DEX scan to surface it in Browse.</p>` : ""}
      </div>`;
  }

  root.innerHTML = `
    <div class="studio-head">
      <div>
        <button class="btn secondary small" onclick="studioLoadProjects()">← Projects</button>
        <h2>Generated assets</h2>
        <p class="studio-sub">Review generated output before it can be catalogued or used in a build. Nothing is auto-approved.</p>
      </div>
      <div class="studio-actions">
        <button class="btn secondary small" onclick="studioReloadGenerated()">Refresh</button>
        <button class="btn secondary small" onclick="studioShowSettings()">Settings</button>
      </div>
    </div>
    ${s.error ? `<div class="studio-error">${studioEsc(s.error)}</div>` : ""}

    <div class="generated-filters">
      <label>Status <select onchange="studioGeneratedSetFilter('status', this.value)">
        ${["pending", "approved", "rejected", "source_only", "archived", "all"].map((v) => `<option value="${v}" ${s.status === v ? "selected" : ""}>${v.replace(/_/g, " ")}</option>`).join("")}
      </select></label>
      <label>Project <select onchange="studioGeneratedSetFilter('project', this.value)">
        <option value="">All projects</option>${projectOptions}
      </select></label>
      <label>Category <select onchange="studioGeneratedSetFilter('category', this.value)">
        <option value="">All</option>${categories.map((c) => `<option value="${c}" ${s.category === c ? "selected" : ""}>${c}</option>`).join("")}
      </select></label>
      <span class="studio-meta">${filtered.length} asset(s)</span>
    </div>

    <div class="generated-layout">
      <div class="generated-list">${rows}</div>
      ${detail}
    </div>

    <h3 class="studio-section-title">Register generated output</h3>
    <div class="generated-form">
      <div class="wizard-row">
        <div class="field-group"><label>Project</label><select id="genProject">${formProjectOptions || `<option value="">No projects</option>`}</select></div>
        <div class="field-group"><label>Name *</label><input id="genName" placeholder="Weathered outpost sign"></div>
      </div>
      <div class="field-group"><label>Source file * (relative to project or absolute under DEX)</label><input id="genSource" placeholder="projects/outpost-7/output/sign.glb"></div>
      <div class="wizard-row">
        <div class="field-group"><label>Category</label><select id="genCategory">
          ${["model", "texture", "material", "audio", "music", "sfx", "ui", "vfx", "animation", "image", "other"].map((c) => `<option>${c}</option>`).join("")}
        </select></div>
        <div class="field-group"><label>Licence *</label><input id="genLicence" value="LIC-generated"></div>
      </div>
      <div class="wizard-row">
        <div class="field-group"><label>Provider</label><input id="genProvider" value="nvidia"></div>
        <div class="field-group"><label>Model</label><input id="genModel" value="microsoft/trellis"></div>
      </div>
      <div class="field-group"><label>Prompt / generation note</label><textarea id="genPrompt" rows="2"></textarea></div>
      <div class="field-group"><label>Skill ids (optional, comma-separated)</label><input id="genSkills" placeholder="game-feel, unity-csharp-scripting"></div>
      <div class="wizard-row">
        <div class="field-group"><label>Preview file (optional)</label><input id="genPreview"></div>
        <div class="field-group"><label>Normalised file (raw sources only)</label><input id="genNormalised"></div>
      </div>
      <label class="wizard-check"><input type="checkbox" id="genRaw"> Raw AI/procedural source (requires normalisation before approval)</label>
      <div class="wizard-row">
        <div class="field-group"><label>Normalisation tool</label><input id="genNormTool" value="blender"></div>
        <div class="field-group"><label>Normalisation pipeline</label><input id="genNormPipeline" placeholder="retopo + uv + export"></div>
      </div>
      <button class="btn" onclick="studioGeneratedRegister()">Register generated asset</button>
    </div>
  `;
}

function studioGeneratedSetFilter(key, value) {
  const s = studioGeneratedState();
  s[key] = value;
  studioGeneratedRender();
}

async function studioGeneratedSelect(projectId, assetId) {
  const s = studioGeneratedState();
  try {
    s.selected = await studioFetch(
      `/api/projects/${encodeURIComponent(projectId)}/generated/${encodeURIComponent(assetId)}`
    );
    s.error = "";
  } catch (err) {
    s.error = err.message;
  }
  studioGeneratedRender();
}

async function studioGeneratedRegister() {
  const s = studioGeneratedState();
  const value = (id) => {
    const el = document.getElementById(id);
    return el ? el.value.trim() : "";
  };
  const projectId = value("genProject");
  const name = value("genName");
  const sourcePath = value("genSource");
  if (!projectId || !name || !sourcePath) {
    s.error = "Project, name, and source file are required.";
    studioGeneratedRender();
    return;
  }
  const normalisation = {};
  if (value("genNormTool")) normalisation.tool = value("genNormTool");
  if (value("genNormPipeline")) normalisation.pipeline = value("genNormPipeline");
  const payload = {
    name,
    source_path: sourcePath,
    category: value("genCategory") || "other",
    licence_id: value("genLicence") || "LIC-generated",
    provider: value("genProvider"),
    model: value("genModel"),
    prompt: value("genPrompt"),
    skill_ids: value("genSkills").split(/[\s,]+/).filter(Boolean),
    raw: !!(document.getElementById("genRaw") || {}).checked,
    preview_path: value("genPreview") || null,
    normalised_path: value("genNormalised") || null,
    normalisation,
    engine_import: Object.assign({}, STUDIO_DEFAULT_IMPORT),
    tags: ["generated"]
  };
  try {
    const created = await studioFetch(`/api/projects/${encodeURIComponent(projectId)}/generated`, {
      method: "POST", body: JSON.stringify(payload)
    });
    toast("Generated asset registered: " + created.asset_id);
    s.error = "";
    s.selected = created;
    await studioReloadGenerated();
    await studioGeneratedSelect(projectId, created.asset_id);
  } catch (err) {
    s.error = err.message;
    studioGeneratedRender();
  }
}

async function studioGeneratedAction(action, body) {
  const s = studioGeneratedState();
  if (!s.selected) return;
  try {
    const result = await studioFetch(
      `/api/projects/${encodeURIComponent(s.selected.project_id)}/generated/${encodeURIComponent(s.selected.asset_id)}/${action}`,
      { method: "POST", body: JSON.stringify(body) }
    );
    s.error = "";
    if (action === "approve") {
      toast("Approved and copied to " + (result.catalog_path || "the catalog"));
    } else {
      toast("Asset " + result.status);
    }
    await studioReloadGenerated();
  } catch (err) {
    s.error = err.message;
    studioGeneratedRender();
  }
}

function studioGeneratedApprove() {
  const name = prompt("Approved by (name):", "Technical Artist");
  if (!name) return;
  studioGeneratedAction("approve", { approved_by: name });
}

function studioGeneratedReject() {
  const name = prompt("Rejected by (name):", "Reviewer");
  if (!name) return;
  const reason = prompt("Reason for rejection:");
  if (!reason) return;
  studioGeneratedAction("reject", { rejected_by: name, reason });
}

function studioGeneratedSourceOnly() {
  const name = prompt("Marked source-only by (name):", "Technical Artist");
  if (!name) return;
  if (!confirm("Mark this asset source-only? It will never be catalogued or released.")) return;
  studioGeneratedAction("source-only", { marked_by: name, note: "quarantined raw source" });
}

async function studioGeneratedCast() {
  const s = studioGeneratedState();
  if (!s.selected) return;
  const feature = prompt("Feature ID to attach (optional):", s.selected.feature_id || "");
  const milestone = prompt("Milestone ID (optional):", s.selected.milestone_id || "");
  const level = prompt("Level ID (optional; blank uses the only level):", "");
  const payload = { asset_ids: [s.selected.asset_id] };
  if (feature) payload.feature_id = feature.trim();
  if (milestone) payload.milestone_id = milestone.trim();
  if (level) payload.level_id = level.trim();
  try {
    const result = await studioFetch(
      `/api/projects/${encodeURIComponent(s.selected.project_id)}/generated/cast`,
      { method: "POST", body: JSON.stringify(payload) }
    );
    s.error = "";
    if (result.already_cast) {
      toast("Already cast in revision " + result.revision);
    } else {
      toast("Cast into revision " + result.revision.revision + " · audit " + result.audit.status);
    }
    await studioShowProject(s.selected.project_id);
  } catch (err) {
    s.error = err.message;
    const detail = err.data && err.data.detail;
    if (detail && detail.missing_licences && detail.missing_licences.length) {
      s.error += " — add the licence to the blueprint first: " + detail.missing_licences.map((m) => m.licence_id).join(", ");
    }
    if (detail && detail.missing_import && detail.missing_import.length) {
      s.error += " — add engine import settings to the generated asset.";
    }
    studioGeneratedRender();
  }
}
// ---------------------------------------------------------------------------
// Studio kits and gameplay modules
// ---------------------------------------------------------------------------

async function studioShowKits(filter) {
  studioState.mode = "kits";
  studioState.kitFilter = filter || studioState.kitFilter || "all";
  const root = studioRoot();
  if (root) root.innerHTML = `<div class="studio-loading">Loading kits and modules.</div>`;
  try {
    const [data, refresh] = await Promise.all([
      studioFetch("/api/kits"),
      studioFetch("/api/dex/refresh/status").catch(() => null)
    ]);
    studioState.kits = data;
    studioState.dexRefreshStatus = refresh;
    studioRenderKits();
  } catch (err) {
    if (root) root.innerHTML = `<div class="studio-error">Could not load kits: ${studioEsc(err.message)}</div>`;
  }
}

async function studioRefreshDex() {
  try {
    const result = await studioFetch("/api/dex/refresh", {
      method: "POST",
      body: JSON.stringify({ generate: true, scan: true })
    });
    const delta = (result.delta || {}).counts || {};
    const created = ((result.manifests || {}).created || []).length;
    studioState.dexRefreshStatus = await studioFetch("/api/dex/refresh/status");
    toast(`DEX refresh: ${created} manifest(s), kits ${delta.kits > 0 ? "+" : ""}${delta.kits || 0}, modules ${delta.modules > 0 ? "+" : ""}${delta.modules || 0}, capabilities ${delta.capabilities > 0 ? "+" : ""}${delta.capabilities || 0}`);
    await studioShowKits(studioState.kitFilter || "all");
  } catch (err) {
    toast("DEX refresh failed: " + err.message);
  }
}

function studioRenderKits(filter) {
  const root = studioRoot();
  if (!root) return;
  if (filter) studioState.kitFilter = filter;
  const data = studioState.kits || { items: [], counts: {} };
  const all = data.items || [];
  const selected = studioState.kitFilter || "all";
  const items = selected === "all" ? all : all.filter((item) => item.kind === selected);
  const cards = items.length ? items.map((item) => {
    const kit = item.kind === "kit";
    const size = item.size || {};
    const sha = (item.sha256 || {}).value || "";
    return `<article class="studio-card">
      <div class="studio-card-head">
        <h3>${studioEsc(item.name)}</h3>
        ${studioBadge(kit ? "kit" : "module")}
      </div>
      <p class="studio-meta">${studioEsc(item.capability || "uncategorised")}  ${studioEsc(item.engine || "engine unknown")}${item.engine_version ? " " + studioEsc(item.engine_version) : ""}</p>
      <p class="studio-meta">${kit ? studioEsc((size.gb != null ? size.gb + " GB / " : "") + (size.files != null ? size.files + " files" : "size unknown")) : studioEsc("licence " + (item.licence || "unknown") + (item.stars ? "  " + item.stars + " stars" : ""))}</p>
      ${kit && item.linked_module_id ? `<p class="studio-meta">Linked module: ${studioEsc(item.linked_module_id)}</p>` : ""}
      ${!kit && item.linked_kit_id ? `<p class="studio-meta">Linked kit: ${studioEsc(item.linked_kit_id)}</p>` : ""}
      <p class="studio-meta">${studioEsc(item.source_url || (item.source && item.source.url) || item.root || "")}</p>
      ${sha ? `<p class="studio-meta">SHA-256 ${studioEsc(String(sha).slice(0, 16))}</p>` : ""}
      ${kit && (item.licence_files || []).length ? `<p class="studio-meta">Licence: ${studioEsc(item.licence_files[0])}</p>` : ""}
      ${!kit && item.licence_path ? `<p class="studio-meta">Licence file: ${studioEsc(item.licence_path)}</p>` : ""}
    </article>`;
  }).join("") : `<div class="studio-empty"><h3>No ${studioEsc(selected === "all" ? "kits or modules" : selected + "s")}</h3><p>Run a scan after adding manifests or CAPABILITY.txt files.</p></div>`;

  const refresh = studioState.dexRefreshStatus || {};
  const refreshCounts = refresh.counts || {};
  const lastRefresh = refresh.last_refresh || {};
  const refreshDelta = (lastRefresh.delta || {}).counts || {};
  const manifestsCreated = ((lastRefresh.manifests || {}).created || []).length;
  const scan = lastRefresh.scan || {};
  const lastScan = refresh.last_scan || {};
  const deltaText = ["kits", "modules", "capabilities", "asset_files"]
    .map((key) => `${key} ${refreshDelta[key] > 0 ? "+" : ""}${refreshDelta[key] || 0}`)
    .join("  ");
  const refreshPanel = `<div class="studio-panel">
    <div class="studio-actions" style="justify-content:space-between;align-items:center;">
      <p class="studio-section-title" style="font-size:0.9rem;margin:0;">DEX refresh</p>
      <span class="studio-meta">${studioEsc(refreshCounts.kits || 0)} kits  ${studioEsc(refreshCounts.modules || 0)} modules  ${studioEsc(refreshCounts.capabilities || 0)} capabilities  ${studioEsc(refreshCounts.asset_files || 0)} watched files</span>
    </div>
    <p class="studio-meta">${lastRefresh.finished_at ? `Last run ${studioEsc(String(lastRefresh.finished_at).slice(0, 19))}  ${studioEsc(lastRefresh.trigger || "")}  ${studioEsc(lastRefresh.duration_seconds || 0)}s  ${studioEsc(deltaText)}` : "No refresh recorded yet."}</p>
    <p class="studio-meta">${manifestsCreated ? `${manifestsCreated} manifest(s) created. ` : ""}${scan.started ? "Asset scan requested." : "No scan requested."} ${(refresh.watcher || {}).running ? "Watcher running." : "Watcher idle."}</p>
    <p class="studio-meta">${lastScan.scan_date ? `Last scan ${studioEsc(String(lastScan.scan_date).slice(0, 19))}  ${studioEsc(lastScan.files_found || 0)} files  ${studioEsc(lastScan.files_new || 0)} new  ${studioEsc(lastScan.files_removed || 0)} removed  ${studioEsc(lastScan.status || "")}` : "No scan recorded yet."}</p>
    <div class="studio-actions">
      <button class="btn small" onclick="studioRefreshDex()">Refresh DEX now</button>
      <button class="btn secondary small" onclick="studioShowKits('${studioEsc(selected)}')">Reload</button>
    </div>
  </div>`;
  root.innerHTML = `
    <div class="studio-head">
      <div>
        <h2>Kits &amp; gameplay modules</h2>
        <p class="studio-sub">Whole projects and permissive code systems, kept separate from the asset catalogue.</p>
      </div>
      <div class="studio-actions">
        <button class="btn secondary small" onclick="studioRenderKits('all')">All</button>
        <button class="btn secondary small" onclick="studioRenderKits('kit')">Kits (${studioEsc((data.counts || {}).kits || 0)})</button>
        <button class="btn secondary small" onclick="studioRenderKits('module')">Modules (${studioEsc((data.counts || {}).modules || 0)})</button>
        <button class="btn secondary small" onclick="studioShowCapabilities()">Capabilities</button>
        <button class="btn secondary small" onclick="studioShowKits('${studioEsc(selected)}')">Refresh</button>
        <button class="btn secondary small" onclick="studioLoadProjects()">Projects</button>
      </div>
    </div>
    ${refreshPanel}
    <div class="studio-grid">${cards}</div>
    <p class="studio-hint">Kits are reference projects; modules are code capabilities. Neither is copied into the asset catalogue.</p>
  `;
}

// ---------------------------------------------------------------------------
// Gameplay capability catalogue
// ---------------------------------------------------------------------------

async function studioShowCapabilities(engine) {
  studioState.mode = "capabilities";
  studioState.capabilityEngine = engine || studioState.capabilityEngine || "";
  const root = studioRoot();
  if (root) root.innerHTML = `<div class="studio-loading">Loading capabilities.</div>`;
  try {
    const suffix = studioState.capabilityEngine
      ? `?engine=${encodeURIComponent(studioState.capabilityEngine)}` : "";
    const data = await studioFetch(`/api/capabilities${suffix}`);
    studioState.capabilities = data;
    studioRenderCapabilities();
  } catch (err) {
    if (root) root.innerHTML = `<div class="studio-error">Could not load capabilities: ${studioEsc(err.message)}</div>`;
  }
}

function studioRenderCapabilities(engine) {
  const root = studioRoot();
  if (!root) return;
  if (engine !== undefined) studioState.capabilityEngine = engine;
  const data = studioState.capabilities || { capabilities: [], counts: {} };
  const selected = studioState.capabilityEngine || "";
  const items = data.capabilities || [];
  const cards = items.length ? items.map((cap) => {
    const modules = cap.modules || [];
    const moduleRows = modules.length ? modules.map((m) =>
      `<li><strong>${studioEsc(m.name)}</strong> <span class="studio-meta">${studioEsc(m.engine)}  ${studioEsc(m.licence)}${m.stars ? "  " + studioEsc(m.stars) + " stars" : ""}</span></li>`
    ).join("") : `<li class="studio-meta">No module yet — this is an assembly gap.</li>`;
    return `<article class="studio-card">
      <div class="studio-card-head">
        <h3>${studioEsc(cap.name)}</h3>
        ${studioBadge(cap.status)}
      </div>
      <p class="studio-meta">${studioEsc(cap.description)}</p>
      <p class="studio-meta">${studioEsc((cap.engines || []).join(", ") || "unassigned")}  ${studioEsc(cap.module_count || 0)} module(s)</p>
      <ul class="studio-list">${moduleRows}</ul>
    </article>`;
  }).join("") : `<div class="studio-empty"><h3>No capabilities</h3><p>Run the kit rollout and refresh the registry.</p></div>`;

  root.innerHTML = `
    <div class="studio-head">
      <div>
        <h2>Gameplay capabilities</h2>
        <p class="studio-sub">Engine-neutral contracts and the modules that currently satisfy them.</p>
      </div>
      <div class="studio-actions">
        <button class="btn secondary small" onclick="studioShowCapabilities('')">All</button>
        <button class="btn secondary small" onclick="studioShowCapabilities('Unity')">Unity</button>
        <button class="btn secondary small" onclick="studioShowCapabilities('Unreal')">Unreal</button>
        <button class="btn secondary small" onclick="studioShowCapabilities('Godot')">Godot</button>
        <button class="btn secondary small" onclick="studioShowCapabilities('Bevy')">Bevy</button>
        <button class="btn secondary small" onclick="studioShowKits()">Kits &amp; modules</button>
      </div>
    </div>
    <div class="studio-grid">${cards}</div>
    <p class="studio-hint">Capabilities with no module are explicit gaps; they are not filled with invented code.</p>
  `;
}

// ---------------------------------------------------------------------------
// Studio templates - promotion gallery and lifecycle
// ---------------------------------------------------------------------------

function studioTemplatePreviewUrl(templateId, version) {
  return `/api/templates/${encodeURIComponent(templateId)}/versions/${encodeURIComponent(version)}/preview`;
}

async function studioShowTemplates() {
  studioState.mode = "templates";
  const root = studioRoot();
  if (root) root.innerHTML = `<div class="studio-loading">Loading templates…</div>`;
  try {
    const data = await studioFetch("/api/templates");
    studioState.templates = data.templates || [];
    studioRenderTemplates();
  } catch (err) {
    if (root) root.innerHTML = `<div class="studio-error">Could not load templates: ${studioEsc(err.message)}</div>`;
  }
}

function studioRenderTemplates() {
  const root = studioRoot();
  if (!root) return;
  const items = studioState.templates || [];
  // Nobody can start a game from a retired template, so it stays out of the way.
  const retired = items.filter((t) => t.status === "deprecated"), current = items.filter((t) => t.status !== "deprecated");
  const cards = (list) => list.map((t) => {
    const version = t.current_version || "";
    const cover = version
      ? `<img src="${studioEsc(studioTemplatePreviewUrl(t.id, version))}" alt="">`
      : `<span class="template-initials">${studioEsc((t.name || "T").slice(0, 2).toUpperCase())}</span>`;
    return `<article class="template-card">
      <div class="template-cover">${cover}</div>
      <div class="studio-card-head"><h3>${studioEsc(t.name)}</h3>${studioBadge(t.status)}</div>
      <p class="studio-meta">${studioEsc(t.engine || "engine")} · ${studioEsc(t.genre || "genre")} · v${studioEsc(version || "—")}</p>
      <p class="studio-meta">${studioEsc(t.summary || "")}</p>
      <div class="studio-actions">
        <button class="btn small" onclick="studioShowTemplate('${studioEsc(t.id)}')">Open template</button>
        ${version ? `<a class="btn secondary small" href="/api/templates/${encodeURIComponent(t.id)}/versions/${encodeURIComponent(version)}/kit">Download kit</a>` : ""}
      </div>
    </article>`;
  }).join("");
  const none = `<div class="studio-empty">
      <h3>No templates yet</h3>
      <p>Approve a project revision, then use <strong>Promote to template</strong> in Project HQ.</p>
      <button class="btn secondary" onclick="studioLoadProjects()">Go to projects</button>
    </div>`;

  root.innerHTML = `
    <div class="studio-head">
      <div>
        <button class="btn secondary small" onclick="studioLoadProjects()">← Projects</button>
        <h2>Templates</h2>
        <p class="studio-sub">Approved, versioned production kits. Published versions are immutable.</p>
      </div>
      <div class="studio-actions">
        <button class="btn secondary small" onclick="studioShowTemplates()">Refresh</button>
      </div>
    </div>
    <div class="template-grid">${current.length ? cards(current) : none}</div>
    ${retired.length ? `<details class="dsc-advanced"><summary>Retired templates (${retired.length})</summary>
      <div class="template-grid">${cards(retired)}</div></details>` : ""}
  `;
}

async function studioShowTemplate(templateId) {
  studioState.mode = "template";
  const root = studioRoot();
  if (root) root.innerHTML = `<div class="studio-loading">Loading template…</div>`;
  try {
    const data = await studioFetch(`/api/templates/${encodeURIComponent(templateId)}`);
    studioState.currentTemplate = data;
    studioRenderTemplate();
  } catch (err) {
    studioState.mode = "templates";
    studioShowTemplates();
    toast("Could not open template: " + err.message);
  }
}

function studioRenderTemplate() {
  const root = studioRoot();
  const t = studioState.currentTemplate;
  if (!root || !t) return;
  const manifest = t.manifest || {};
  const version = t.current_version || (t.versions && t.versions[0] && t.versions[0].version) || "";
  const cover = version
    ? `<img class="template-hero" src="${studioEsc(studioTemplatePreviewUrl(t.id, version))}" alt="">`
    : `<div class="template-hero empty">No preview</div>`;
  const requirements = manifest.requirements || {};
  const providers = (requirements.providers || []).map((p) =>
    `<li>${studioEsc(p.role)} → ${studioEsc(p.provider)} / ${studioEsc(p.model)} (${studioEsc(p.mode)})</li>`).join("");
  const tools = (requirements.local_tools || []).map((x) =>
    `<li>${studioEsc(x.name)} ${studioEsc(x.version || "")} ${x.required ? "(required)" : "(optional)"}</li>`).join("");
  const licences = (requirements.licences || []).map((l) => `<li>${studioEsc(l)}</li>`).join("");
  const limitations = (manifest.known_limitations || []).map((l) => `<li>${studioEsc(l)}</li>`).join("");
  const versions = (t.versions || []).map((v) => {
    const actions = [];
    if (v.status === "candidate") actions.push(`<button class="btn small" onclick="studioTemplateApprove('${studioEsc(t.id)}','${studioEsc(v.version)}')">Approve</button>`);
    if (v.status === "approved") actions.push(`<button class="btn small" onclick="studioTemplatePublish('${studioEsc(t.id)}','${studioEsc(v.version)}')">Publish</button>`);
    if (v.status === "published") actions.push(`<button class="btn secondary small" onclick="studioTemplateDeprecate('${studioEsc(t.id)}','${studioEsc(v.version)}')">Deprecate</button>`);
    if (["approved", "published"].includes(v.status)) actions.push(`<button class="btn small" onclick="studioCreateProjectFromTemplate('${studioEsc(t.id)}','${studioEsc(v.version)}')">Create project</button>`);
    return `<tr>
      <td>${studioEsc(v.version)}</td>
      <td>${studioBadge(v.status)}</td>
      <td>${studioEsc((v.created_at || "").replace("T", " ").slice(0, 16))}</td>
      <td>${studioEsc(v.approved_by || v.published_by || "—")}</td>
      <td class="template-actions">
        ${actions.join(" ")}
        <a class="btn secondary small" href="/api/templates/${encodeURIComponent(t.id)}/versions/${encodeURIComponent(v.version)}/kit">Kit</a>
      </td>
    </tr>`;
  }).join("");

  root.innerHTML = `
    <div class="studio-head">
      <div>
        <button class="btn secondary small" onclick="studioShowTemplates()">← Templates</button>
        <h2>${studioEsc(t.name)}</h2>
        <p class="studio-sub">${studioEsc(t.engine || "engine")} · ${studioEsc(t.genre || "genre")} · ${studioEsc(t.owner || "owner")} · ${studioBadge(t.status)}</p>
      </div>
      <div class="studio-actions">
        ${version ? `<a class="btn" href="/api/templates/${encodeURIComponent(t.id)}/versions/${encodeURIComponent(version)}/kit">Download kit</a>` : ""}
        <button class="btn secondary small" onclick="studioShowTemplate('${studioEsc(t.id)}')">Refresh</button>
      </div>
    </div>
    ${cover}
    <p class="template-summary">${studioEsc(t.summary || "")}</p>
    <div class="template-columns">
      <div>
        <h3 class="studio-section-title">Requirements</h3>
        <h4>Providers</h4><ul class="template-list">${providers || "<li>None recorded.</li>"}</ul>
        <h4>Local tools</h4><ul class="template-list">${tools || "<li>None recorded.</li>"}</ul>
        <h4>Licences</h4><ul class="template-list">${licences || "<li>None recorded.</li>"}</ul>
      </div>
      <div>
        <h3 class="studio-section-title">Known limitations</h3>
        <ul class="template-list">${limitations || "<li>None recorded.</li>"}</ul>
        <h3 class="studio-section-title">Manifest</h3>
        <p class="studio-meta">Schema ${studioEsc(manifest.schema || "—")} · revision ${studioEsc((manifest.blueprint || {}).revision || "—")} · gate ${studioEsc((manifest.release_gate || {}).ruleset_version || "—")}</p>
        <p class="studio-meta">Kit ${studioEsc(((manifest.kit || {}).bytes || 0))} bytes · ${studioEsc((manifest.kit || {}).sha256 || "")}</p>
      </div>
    </div>
    <h3 class="studio-section-title">Versions</h3>
    <table class="studio-table">
      <thead><tr><th>Version</th><th>Status</th><th>Created</th><th>Approved / published by</th><th>Actions</th></tr></thead>
      <tbody>${versions || `<tr><td colspan="5">No versions.</td></tr>`}</tbody>
    </table>
    <p class="studio-hint">Published manifests are immutable. A new version starts as a candidate from an approved project revision.</p>
  `;
}

async function studioPromoteTemplate() {
  const project = studioState.currentProject;
  if (!project || !project.blueprint) return;
  const bp = project.blueprint;
  const name = prompt("Template name:", project.name + " Template");
  if (!name) return;
  const version = prompt("Version (semver):", "0.1.0");
  if (!version) return;
  const genre = prompt("Genre:", ((bp.game || {}).genres || [])[0] || "");
  const style = prompt("Style:", ((bp.art || {}).style) || "");
  const summary = prompt("Summary:", ((bp.identity || {}).logline) || "");
  const image = prompt("Preview image path (optional; relative to project or absolute under DEX):", "");
  const video = prompt("Preview video path (optional; required to publish):", "");
  const previews = [];
  if (image) previews.push({ kind: "image", path: image });
  if (video) previews.push({ kind: "video", path: video });
  try {
    const created = await studioFetch(`/api/projects/${encodeURIComponent(project.id)}/templates`, {
      method: "POST",
      body: JSON.stringify({ name, version, genre, style, summary, previews })
    });
    toast("Template candidate created: " + created.id);
    await studioShowTemplate(created.id);
  } catch (err) {
    toast("Promotion failed: " + err.message);
  }
}

async function studioTemplateAction(templateId, version, action, body) {
  try {
    const result = await studioFetch(
      `/api/templates/${encodeURIComponent(templateId)}/versions/${encodeURIComponent(version)}/${action}`,
      { method: "POST", body: JSON.stringify(body || {}) }
    );
    toast("Template " + action + ": " + result.status);
    await studioShowTemplate(templateId);
  } catch (err) {
    toast("Template " + action + " failed: " + err.message);
  }
}

function studioTemplateApprove(templateId, version) {
  const name = prompt("Approved by (name):", "Studio Owner");
  if (!name) return;
  studioTemplateAction(templateId, version, "approve", { approved_by: name });
}

function studioTemplatePublish(templateId, version) {
  const name = prompt("Published by (name):", "Studio Owner");
  if (!name) return;
  if (!confirm("Publish this version? Its manifest becomes immutable.")) return;
  studioTemplateAction(templateId, version, "publish", { published_by: name });
}

function studioTemplateDeprecate(templateId, version) {
  if (!confirm("Deprecate this template version? Published files stay intact for existing projects.")) return;
  studioTemplateAction(templateId, version, "deprecate", {});
}

async function studioCreateProjectFromTemplate(templateId, version) {
  const template = studioState.currentTemplate;
  const defaultName = template ? template.name + " Project" : "New Project";
  const name = prompt("New project name:", defaultName);
  if (!name) return;
  try {
    const result = await studioFetch(
      `/api/templates/${encodeURIComponent(templateId)}/versions/${encodeURIComponent(version)}/create-project`,
      { method: "POST", body: JSON.stringify({ name }) }
    );
    toast("Project created: " + result.project.id + " (" + result.extracted_files + " kit files extracted)");
    await studioShowProject(result.project.id);
  } catch (err) {
    toast("Create project failed: " + err.message);
  }
}

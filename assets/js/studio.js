/* * Cinti DEX - Studio shell: project list, HQ, and the studioShowProject entry.
 *
 * Loaded first; studio-project.js loads next and owns studioRenderProject
 * plus all project-detail action functions.
 */

/*
 * Cinti DEX - Studio: project list, project HQ, and the Create Game Template wizard.
 * Loaded before app.js so buildStudioView() exists when init() runs.
 *
 * Phase 1 scope: vision, direction, casting, plan, audit, and approval.
 * Provider vaults, generated-asset review, templates, and reports follow.
 */

const STUDIO_STEPS = ["Vision", "Direction", "Casting", "Plan", "Audit", "Approve", "Done"];

const STUDIO_DEFAULT_IMPORT = {
  scale: 1, units: "m", forward: "+z", up: "+y", pivot: "base",
  collision: "none", lods: 0, materials: 1, texture_max: 2048,
  compression: "none", import_preset: "unity-default"
};

const STUDIO_PROVIDER_ROLES = {
  planner: { provider: "nvidia", model: "nvidia/nemotron-3-ultra-550b-a55b", mode: "free_preview", capabilities: ["text", "reasoning"] },
  designer: { provider: "nvidia", model: "nvidia/nemotron-3-ultra-550b-a55b", mode: "free_preview", capabilities: ["text", "reasoning"] },
  vision_critic: { provider: "nvidia", model: "nvidia/nemotron-3.5-super-vl-120b-a12b", mode: "free_preview", capabilities: ["vision", "text"] },
  coder: { provider: "nvidia", model: "poolside/laguna-xs-2.1", mode: "free_preview", capabilities: ["code", "text"] },
  image_generator: { provider: "atlascloud", model: "black-forest-labs/flux-3/text-to-image", mode: "paid", capabilities: ["image"] },
  model_3d: { provider: "nvidia", model: "microsoft/trellis", mode: "free_preview", capabilities: ["model3d"] },
  audio: { provider: "atlascloud", model: "elevenlabs/music-v2.5/text-to-music", mode: "paid", capabilities: ["audio"] }
};
const STUDIO_BLUEPRINT_PROVIDER_ROLES = [
  "planner", "designer", "vision_critic", "coder",
  "image_generator", "model_3d", "audio"
];

let studioState = {
  mode: "list",
  projects: [],
  currentProject: null,
  revisions: [],
  wizard: null,
  step: 1,
  maxStep: 1,
  error: "",
  report: null,
  skillsContext: null,
  designStatus: null,
  designBriefs: [],
  designBrief: null,
  designDiff: null,
  skillPrefs: null,
  planRoomStatus: null,
  planRoomLatest: null,
  planRoomPlans: [],
  capabilityCatalogue: null,
  dexRefreshStatus: null,
  referenceBoard: null,
  referenceBoards: [],
  assetPlan: null,
  assetPlans: [],
  cinematics: [],
  cinematicQueue: null,
  cinematicPacks: [],
  cinematicPublishes: { publishes: [], receipts: [], stats: {} },
  cinematicPublishPlatforms: [],
  cinematicLog: null,
  guided: null,
  guidedSummary: null,
  guidedModels: [],
  guidedProject: null,
  chat: null,
  chatList: null,
  advancedOpen: false,
  listTurn: 0,
  folds: { older: null, archive: null },   // opened or folded by hand, null as long as nobody did
  question: null,
  said: null,
  fresh: [],
  several: null,
  archive: { list: null, jobs: [], watched: null, stopping: [], leaving: [], fails: 0, timer: null },
  projectChat: null,
  releaseVerification: {}
};

// ---------------------------------------------------------------------------
// Helpers
// ---------------------------------------------------------------------------

function studioEsc(value) {
  return String(value == null ? "" : value).replace(/[&<>"']/g, (ch) => ({
    "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;"
  }[ch]));
}

async function studioFetch(path, opts = {}) {
  const options = Object.assign({}, opts);
  options.headers = Object.assign({ "Content-Type": "application/json" }, options.headers || {});
  const res = await fetch(path, options);
  const text = await res.text();
  let data = null;
  try { data = text ? JSON.parse(text) : null; } catch (e) { data = { detail: text }; }
  if (!res.ok) {
    const detail = data && data.detail;
    const message = (detail && (detail.error || detail.message || (typeof detail === "string" ? detail : null)))
      || ("API " + res.status);
    const err = new Error(message);
    err.status = res.status;
    err.data = data;
    throw err;
  }
  return data;
}

// The server is older than this page and doesn't have this address yet. (What is only gone is said in a sentence.)
function studioIsOld(err) {
  return (err.status === 404 || err.status === 405) && /^(Not Found|Method Not Allowed|API \d+)$/.test(err.message);
}

// The connection is gone, maybe only for a moment.
function studioIsGap(err) {
  return !err.status || [502, 503, 504].includes(err.status);
}

function studioRoot() {
  return document.getElementById("studioRoot");
}

function studioBadge(status) {
  const label = status || "none";
  const cls = String(label).toLowerCase().replace(/[^a-z0-9_-]+/g, "-");
  return `<span class="status-badge status-${cls}">${studioEsc(label)}</span>`;
}

function studioCounts(bp) {
  if (!bp) return { features: 0, milestones: 0, tests: 0, assets: 0 };
  const game = bp.game || {};
  const prod = bp.production || {};
  const assets = bp.assets || {};
  return {
    features: (game.features || []).length,
    milestones: (prod.milestones || []).length,
    tests: (prod.tests || []).length,
    assets: (assets.selected || []).length + (bp.generated_assets || []).length
  };
}

function studioIsoNow() {
  return new Date().toISOString().replace(/\.\d{3}Z$/, "Z");
}

// ---------------------------------------------------------------------------
// Shell
// ---------------------------------------------------------------------------

function buildStudioView() {
  const el = document.createElement("div");
  el.id = "studio";
  el.className = "view";
  el.innerHTML = `<div class="studio-shell"><div id="studioRoot"></div></div>`;
  return el;
}

function loadStudio() {
  if (studioState.mode === "chat") { studioChatRender(); return; }
  if (studioState.mode === "wizard") { studioWizardRender(); return; }
  if (studioState.mode === "create-choice") { studioCreateChoiceRender(); return; }
  if (studioState.mode === "guided") { studioGuidedRender(); return; }
  if (studioState.mode === "settings") { studioShowSettings(); return; }
  if (studioState.mode === "generated") { studioShowGenerated(); return; }
  if (studioState.mode === "templates") { studioShowTemplates(); return; }
  if (studioState.mode === "kits") { studioShowKits(); return; }
  if (studioState.mode === "capabilities") { studioShowCapabilities(); return; }
  if (studioState.mode === "releases") { studioShowReleases(); return; }
  if (studioState.mode === "template" && studioState.currentTemplate) {
    studioShowTemplate(studioState.currentTemplate.id);
    return;
  }
  if (studioState.mode === "project" && studioState.currentProject) {
    studioShowProject(studioState.currentProject.id);
    return;
  }
  studioState.mode = "list";
  studioLoadProjects();
}

// ---------------------------------------------------------------------------
// Project list
// ---------------------------------------------------------------------------

// quiet: the list is on the screen already and only its games are new, so nothing flickers and nothing folds up.
async function studioLoadProjects(opts = {}) {
  const root = studioRoot();
  if (!root) return;
  if (studioState.chat) studioChatLeave();
  const quiet = !!opts.quiet && studioState.mode === "list" && !!document.getElementById("studio-projects");
  const turn = studioState.listTurn += 1;
  studioState.mode = "list";
  if (typeof location !== "undefined" && typeof history !== "undefined" &&
      location.hash && location.hash !== "#studio") {
    history.replaceState(null, "", "#studio");
  }
  if (!quiet) {
    root.innerHTML = `<div class="studio-loading">Loading your games…</div>`;
    studioState.several = null;
    if ((studioState.said || {}).shown) studioState.said = null;
  }
  const loading = studioFetch("/api/projects").catch(() => ({ failed: true }));
  const archive = studioArchiveLoad();
  const list = await studioChatList();
  if (quiet) await archive;
  if (studioState.mode !== "list" || turn !== studioState.listTurn) return;   // something else was opened meanwhile
  studioState.chatList = quiet && list.problem ? { ...studioState.chatList, problem: list.problem } : list;
  studioListKeep(() => studioRenderProjects(quiet));
  studioRemoveLeft();
  const data = await loading;                // slower, and tucked away under "advanced"
  if (studioState.mode !== "list" || turn !== studioState.listTurn) return;
  if (!quiet || !data.failed) studioState.projects = data.projects || [];
  studioListKeep(() => studioFillProjects(data.failed));
  await archive;
  studioListPaint();
}

// Deep links: #chat=<id> opens that chat, #studio/<project-id> opens Project
// HQ. Without an address the chat that was open last time comes back.
function studioApplyHash() {
  const hash = String(location.hash || "").replace(/^#/, "");
  if (studioChatApplyHash(hash)) return true;
  const match = hash.match(/^studio(?:\/(.+))?$/);
  if (!match) return false;
  if (typeof showView === "function") {
    showView("studio");
    document.querySelectorAll(".nav-btn").forEach((b) => {
      b.classList.toggle("active", b.textContent.trim() === "Studio");
    });
  }
  if (match[1]) studioShowProject(decodeURIComponent(match[1]));
  return true;

}

if (typeof window !== "undefined" && typeof window.addEventListener === "function") {
  window.addEventListener("hashchange", () => {
    const hash = String(location.hash || "").replace(/^#/, "");
    if (hash === "studio" && studioState.mode !== "list") { studioLoadProjects(); return; }
    if (hash.startsWith("studio") || hash.startsWith("chat=")) studioApplyHash();
  });
}

function studioProjectCardsHtml(failed) {
  const projects = studioState.projects || [];
  return projects.length
    ? projects.map((p) => `
      <article class="studio-card" data-thing="game:${studioEsc(p.id)}">
        <div class="studio-card-head">
          <h3>${studioEsc(p.name)}</h3>
          ${studioBadge(p.audit_status || "no audit")}
        </div>
        <p class="studio-meta">${studioEsc(p.engine || "engine unset")} · rev ${studioEsc(p.revision == null ? "—" : p.revision)} · ${studioEsc(p.revision_status || p.status)}</p>
        <p class="studio-meta">Updated ${studioEsc((p.updated_at || "").replace("T", " ").slice(0, 16))}</p>
        <div class="studio-actions dsc-card-foot">
          <button class="btn small" onclick="studioShowProject('${studioEsc(p.id)}')">Open project</button>
          ${studioAwayHtml("game", p.id, p.name)}
        </div>
        ${studioTickHtml("game", p.id, p.name)}
      </article>`).join("")
    : `<div class="studio-empty">${failed
         ? "<p>The project list didn't load. Press Refresh to try again.</p>"
         : "<h3>No projects yet</h3><p>Every game you build in the chat also shows up here, with all its technical details.</p>"}
       </div>`;
}

function studioFillProjects(failed) {
  const grid = document.getElementById("studio-projects"), several = document.getElementById("studio-several");
  if (grid) grid.innerHTML = studioProjectCardsHtml(failed);
  if (several) several.hidden = studioState.projects.length < 2;
}

function studioRenderProjects(quiet) {
  const root = studioRoot();
  if (!root) return;
  const chats = studioState.chatList || {};
  root.innerHTML = `
    ${studioChatHomeHtml(chats)}
    <details class="dsc-advanced" ${chats.outdated || studioState.advancedOpen ? "open" : ""} ontoggle="studioState.advancedOpen = this.open">
    <summary>All projects and tools (advanced)</summary>
    <div class="studio-head">
      <p class="studio-sub">Everything the chat takes care of for you, by hand. You don't need any of this to make a game.</p>
      <div class="studio-actions">
        <button class="btn secondary small" onclick="studioShowCreateChoice()">New project by hand</button>
        <button class="btn secondary small" onclick="studioShowTemplates()">Templates</button>
        <button class="btn secondary small" onclick="studioShowKits()">Kits &amp; modules</button>
        <button class="btn secondary small" onclick="studioShowReleases()">Final reports</button>
        <button class="btn secondary small" onclick="studioShowGenerated()">Generated assets</button>
        <button class="btn secondary small" onclick="studioShowSettings()">Settings</button>
        <button class="btn secondary small" id="studio-several" onclick="studioSeveral(true)" hidden>Choose several</button>
        <button class="btn secondary small" onclick="studioLoadProjects()">Refresh</button>
      </div>
    </div>
    <div class="studio-grid" id="studio-projects"><p class="studio-meta">Loading the projects…</p></div>
    </details>
    <div class="dsc-said" id="dsc-said" role="group" aria-label="What just happened" tabindex="-1" hidden></div>
    <p class="dsc-hidden" id="dsc-said-aloud" role="status"></p>
  `;
  if (quiet) studioFillProjects();
  studioListPaint();
}

// ---------------------------------------------------------------------------
// Project HQ
// ---------------------------------------------------------------------------

async function studioShowProject(projectId) {
  if (studioState.chat) studioChatLeave();
  studioState.mode = "project";
  studioState.cinematicLog = null;
  studioState.visualSequenceComparison = null;
  if (typeof location !== "undefined" && typeof history !== "undefined" &&
      location.hash !== `#studio/${projectId}`) {
    history.replaceState(null, "", `#studio/${projectId}`);
  }
  const root = studioRoot();
  if (root) root.innerHTML = `<div class="studio-loading">Loading project…</div>`;
  try {
    const base = `/api/projects/${encodeURIComponent(projectId)}`;
    const [project, revisions, harnessRuns, compositionInfo, visualReference, visualComparison, visualSettings, queueStatus, queueController, projectReleases, liveLatest, jevStatus, skillsContext, skillsPrefs, designStatus, designBriefs, latestBrief, designDiff, planRoomStatus, planRoomLatest, planRoomPlans, referenceBoardLatest, referenceBoardHistory, assetPlanLatest, assetPlanHistory, capabilityCatalogue] = await Promise.all([
      studioFetch(base),
      studioFetch(`${base}/revisions`).catch(() => ({ revisions: [] })),
      studioFetch(`${base}/harness/runs`).catch(() => ({ runs: [] })),
      studioFetch(`${base}/composition`).catch((err) => ({ error: err.message })),
      studioFetch(`${base}/visual/reference`).catch(() => null),
      studioFetch(`${base}/visual/comparison`).catch((err) => ({ status: "error", error: err.message })),
      studioFetch(`${base}/visual/settings`).catch(() => null),
      studioFetch(`${base}/harness/queue`).catch(() => null),
      studioFetch(`${base}/harness/queue/controller`).catch(() => null),
      studioFetch(`${base}/releases`).catch(() => ({ releases: [] })),
      studioFetch(`${base}/live-test/latest`).catch(() => null),
      studioFetch(`/api/jev/status`).catch(() => null),
      studioFetch(`${base}/skills/context?limit=4`).catch((err) => ({ error: err.message })),
      studioFetch(`${base}/skills/preferences`).catch((err) => ({ error: err.message })),
      studioFetch(`/api/design-brief/status?project_id=${encodeURIComponent(projectId)}`).catch(() => null),
      studioFetch(`${base}/design-briefs?limit=10`).catch(() => ({ briefs: [] })),
      studioFetch(`${base}/design-briefs/latest`).catch(() => null),
      studioFetch(`${base}/design-brief-diff`).catch((err) => ({ error: err.message })),
      studioFetch(`/api/plan-room/status?project_id=${encodeURIComponent(projectId)}`).catch(() => null),
      studioFetch(`${base}/plan-room/plans/latest`).catch(() => ({ plan: null })),
      studioFetch(`${base}/plan-room/plans?limit=10`).catch(() => ({ plans: [] })),
      studioFetch(`${base}/reference-board/latest`).catch(() => ({ board: null })),
      studioFetch(`${base}/reference-board?limit=10`).catch(() => ({ boards: [] })),
      studioFetch(`${base}/asset-plan/latest`).catch(() => ({ plan: null })),
      studioFetch(`${base}/asset-plan?limit=10`).catch(() => ({ plans: [] })),
      studioFetch(`/api/capabilities`).catch(() => null)
    ]);
    const engine = studioEngineOf(project);
    const cleanEndpoint = engine === "unity" ? "clean-build" : `${engine}-clean-build`;
    const cleanFetch = studioFetch(`${base}/${cleanEndpoint}/latest`).catch(() => null);
    const [engineStatus, engineClean, engineCleanLinux, cleanTargets, artifactSmoke, webglSmoke, wslClean, dockerClean] = await Promise.all([
      studioFetch(`${base}/${engine}/status`).catch(() => null),
      cleanFetch,
      engine === "bevy" ? studioFetch(`${base}/bevy-clean-build/latest?target=linux`).catch(() => null)
      : engine === "godot" ? studioFetch(`${base}/godot-clean-build/latest?target=linux`).catch(() => null)
      : Promise.resolve(null),
      engine === "unity" ? studioFetch(`${base}/clean-build/targets`).catch(() => ({ targets: [] })) : Promise.resolve({ targets: [] }),
      engine === "unity" ? studioFetch(`${base}/artifact-smoke/targets`).catch(() => ({ targets: [] })) : Promise.resolve({ targets: [] }),
      engine === "unity" ? studioFetch(`${base}/unity/webgl/smoke`).catch(() => null) : Promise.resolve(null),
      engine === "unity" ? studioFetch(`${base}/wsl-clean/latest`).catch(() => null) : Promise.resolve(null),
      engine === "unity" ? studioFetch(`${base}/docker-clean/latest`).catch(() => null) : Promise.resolve(null)
    ]);
    const visualReferenceSet = await studioFetch(
      `${base}/visual/references`).catch(() => ({ references: [], selected: "" }));
    const visualSequences = await studioFetch(
      `${base}/visual/sequences`).catch(() => ({ sequences: [], latest_live_frames: [] }));
    studioState.currentProject = project;
    studioState.revisions = revisions.revisions || [];
    studioState.harnessRuns = harnessRuns.runs || [];
    studioState.unityStatus = engine === "unity" ? engineStatus : null;
    studioState.godotStatus = engine === "godot" ? engineStatus : null;
    studioState.unrealStatus = engine === "unreal" ? engineStatus : null;
    studioState.bevyStatus = engine === "bevy" ? engineStatus : null;
    studioState.bevyClean = engine === "bevy" ? engineClean : null;
    studioState.bevyCleanLinux = engine === "bevy" ? engineCleanLinux : null;
    studioState.godotCleanLinux = engine === "godot" ? engineCleanLinux : null;
    studioState.composition = compositionInfo;
    studioState.visualReference = visualReference;
    studioState.visualReferenceSet = visualReferenceSet;
    studioState.visualSequences = visualSequences;
    studioState.visualComparison = visualComparison;
    studioState.visualSettings = visualSettings;
    studioState.webglSmoke = webglSmoke;
    studioState.cleanBuild = engine === "unity" ? engineClean : null;
    studioState.godotClean = engine === "godot" ? engineClean : null;
    studioState.unrealClean = engine === "unreal" ? engineClean : null;
    studioState.cleanTargets = cleanTargets.targets || [];
    studioState.artifactSmokeTargets = artifactSmoke.targets || [];
    studioState.queueStatus = queueStatus;
    studioState.queueController = queueController;
    studioState.wslClean = wslClean;
    studioState.dockerClean = dockerClean;
    studioState.releases = (projectReleases && projectReleases.releases) || [];
    const verificationPairs = await Promise.all(studioState.releases.map(async (release) => {
      try {
        const data = await studioFetch(`${base}/releases/${encodeURIComponent(release.version)}/verification`);
        return [release.version, (data && data.verification) || {}];
      } catch (err) {
        return [release.version, {}];
      }
    }));
    studioState.releaseVerification = Object.fromEntries(verificationPairs);
    studioState.liveTest = liveLatest;
    studioState.jevStatus = jevStatus;
    studioState.skillsContext = skillsContext;
    studioState.skillPrefs = skillsPrefs;
    studioState.designStatus = designStatus;
    studioState.designBriefs = (designBriefs && designBriefs.briefs) || [];
    studioState.designBrief = (latestBrief && latestBrief.brief) || null;
    studioState.planRoomStatus = planRoomStatus;
    studioState.planRoomLatest = (planRoomLatest && planRoomLatest.plan) || null;
    studioState.planRoomPlans = (planRoomPlans && planRoomPlans.plans) || [];
    studioState.capabilityCatalogue = capabilityCatalogue;
    studioState.referenceBoard = (referenceBoardLatest && referenceBoardLatest.board) || null;
    studioState.referenceBoards = (referenceBoardHistory && referenceBoardHistory.boards) || [];
    studioState.assetPlan = (assetPlanLatest && assetPlanLatest.plan) || null;
    studioState.assetPlans = (assetPlanHistory && assetPlanHistory.plans) || [];
    const cinematicList = await studioFetch(`${base}/cinematics`).catch(() => ({ cinematics: [] }));
    studioState.cinematics = cinematicList.cinematics || [];
    studioState.cinematicQueue = await studioFetch(`${base}/cinematic-queue`)
      .catch(() => ({ jobs: [], stats: {} }));
    studioState.cinematicPacks = await studioFetch(`${base}/cinematic-packs`)
      .catch(() => ({ packs: [] }));
    studioState.cinematicPublishPlatforms = await studioFetch(
      `${base}/cinematic-publish/platforms`)
      .catch(() => ({ platforms: [] }));
    studioState.cinematicPublishes = await studioFetch(
      `${base}/cinematic-publishes`)
      .catch(() => ({ publishes: [], receipts: [], stats: {} }));
    studioState.designDiff = designDiff;
    studioState.projectChat = await studioFetch(
      `/api/studio-chat/by-project/${encodeURIComponent(projectId)}`).catch(() => null);
    if (studioState.mode !== "project") return;   // something else was opened meanwhile
    studioRenderProject();
  } catch (err) {
    if (studioState.mode !== "project") return;
    studioLoadProjects();
    toast("Could not open project: " + err.message);
  }
}

function studioEngineOf(project) {
  const engine = ((project || {}).blueprint || {}).engine || {};
  const name = String(engine.name || (project || {}).engine || "unity").toLowerCase();
  return ["unity", "godot", "unreal", "bevy"].includes(name) ? name : "unity";
}

function studioEngineSequenceConfig(engine) {
  const base = { count: 6, maxFps: 30 };
  if (engine === "unity") {
    return { ...base, endpoint: "unity/sequence", label: "Unity", fps: 4 };
  }
  if (engine === "bevy") {
    return { ...base, endpoint: "bevy/sequence", label: "Bevy", fps: 4 };
  }
  if (engine === "godot") {
    return { ...base, endpoint: "godot/sequence", label: "Godot", fps: 6 };
  }
  return { ...base, endpoint: null, label: "Engine", fps: 4 };
}

function studioEngineStatus(engine) {
  if (engine === "godot") return studioState.godotStatus || {};
  if (engine === "unreal") return studioState.unrealStatus || {};
  if (engine === "bevy") return studioState.bevyStatus || {};
  return studioState.unityStatus || {};
}

function studioEngineCleanRecord(engine) {
  if (engine === "godot") return studioState.godotClean || null;
  if (engine === "unreal") return studioState.unrealClean || null;
  if (engine === "bevy") return studioState.bevyClean || null;
  return studioState.cleanBuild || null;
}

function studioEngineSteps(engine) {
  if (engine === "godot") {
    return ["godot.generate", "godot.import", "godot.build.windows"];
  }
  if (engine === "unreal") {
    return ["unreal.generate", "unreal.import", "unreal.build.windows"];
  }
  if (engine === "bevy") {
    return ["bevy.generate", "bevy.import", "bevy.build.windows"];
  }
  return ["unity.generate", "unity.build"];
}

function studioNextVersion(releases) {
  const versions = (releases || []).map((r) => String(r.version || ""));
  if (!versions.length) return "0.1.0";
  const latest = versions.sort((a, b) => {
    const pa = a.split(".").map((n) => parseInt(n, 10) || 0);
    const pb = b.split(".").map((n) => parseInt(n, 10) || 0);
    for (let i = 0; i < 3; i += 1) {
      if ((pa[i] || 0) !== (pb[i] || 0)) return (pa[i] || 0) - (pb[i] || 0);
    }
    return 0;
  }).pop();
  const match = /^(\d+)\.(\d+)\.(\d+)/.exec(latest || "");
  if (!match) return "0.2.0";
  return `${match[1]}.${match[2]}.${Number(match[3]) + 1}`;
}

function studioReleaseDefaults(engine, project, status, releases) {
  const buildMap = (status || {}).builds || {};
  const platforms = ["windows", "webgl", "linux", "macos"];
  const artifactLines = platforms
    .map((platform) => (buildMap[platform] && buildMap[platform].artifact_path
      ? `${platform}:${buildMap[platform].artifact_path}` : null))
    .filter(Boolean);
  if (!artifactLines.length && (status || {}).last_build && status.last_build.artifact_path) {
    artifactLines.push(`windows:${status.last_build.artifact_path}`);
  }
  const directory = project.directory || "";
  const screenshot = ((status || {}).last_screenshot || {}).screenshot_path || "";
  const mediaLines = [];
  if (screenshot) mediaLines.push(`screenshot:${screenshot}`);
  if (engine !== "unity" && directory) {
    mediaLines.push(`evidence:${directory}\\${engine}-adapter.json`);
    mediaLines.push(`evidence:${directory}\\clean-builds\\${engine}\\latest-windows.json`);
  }
  const requirements = engine === "unreal"
    ? "Windows 10/11 64-bit; DirectX 12 capable GPU"
    : engine === "godot"
      ? "Windows 10 64-bit; OpenGL 3.3 compatible GPU"
      : engine === "bevy"
        ? "Windows 10 64-bit; Vulkan 1.0 GPU"
        : "Windows 10 64-bit; DirectX 11 compatible GPU";
  const version = studioNextVersion(releases);
  return {
    version,
    artifacts: artifactLines.join("\n"),
    media: mediaLines.join("\n"),
    notes: `${project.name} ${version} built with the ${engine} adapter.`,
    issues: "",
    requirements
  };
}

function studioReleaseFormHtml(engine, project, status, releases) {
  const defaults = studioReleaseDefaults(engine, project, status, releases);
  return `
    <details class="studio-panel" id="studio-release-form" ${releases.length ? "" : "open"}>
      <summary>New release</summary>
      <div class="wizard-row">
        <div class="field-group"><label>Version *</label><input id="release-version" value="${studioEsc(defaults.version)}"></div>
        <div class="field-group"><label>System requirements</label><input id="release-requirements" value="${studioEsc(defaults.requirements)}"></div>
      </div>
      <div class="field-group"><label>Artifacts (platform:path, one per line) *</label>
        <textarea id="release-artifacts" class="studio-json" rows="3" style="min-height:6rem;">${studioEsc(defaults.artifacts)}</textarea>
      </div>
      <div class="field-group"><label>Media (kind:path, one per line)</label>
        <textarea id="release-media" class="studio-json" rows="3" style="min-height:6rem;">${studioEsc(defaults.media)}</textarea>
      </div>
      <div class="field-group"><label>Release notes</label>
        <textarea id="release-notes" rows="3">${studioEsc(defaults.notes)}</textarea>
      </div>
      <div class="field-group"><label>Known issues (one per line)</label>
        <textarea id="release-issues" rows="2">${studioEsc(defaults.issues)}</textarea>
      </div>
      <div class="studio-actions">
        <button class="btn small" onclick="studioSubmitRelease()">Create release and run gate</button>
        <button class="btn secondary small" onclick="studioFocusReleaseForm()">Reset defaults</button>
      </div>
    </details>`;
}

function studioEngineAdapterHtml(engine, project) {
  const status = studioEngineStatus(engine);
  const version = status.installed_full_version || status.installed_version ||
    status.installed_editor || "—";
  const pinned = status.pinned_version || status.pinned_editor || "—";
  const match = status.version_match == null ? "n/a" : (status.version_match ? "yes" : "NO");
  const build = status.last_build || {};
  const smoke = status.last_smoke || {};
  const report = smoke.report || {};
  const shot = status.last_screenshot || {};
  const generated = Boolean(status.generated);
  const buildLine = build.ok
    ? `${studioEsc(build.artifact_path || "")} · ${studioEsc(build.artifact_bytes)} bytes · sha ${studioEsc((build.artifact_sha256 || "").slice(0, 16))}… · ${studioEsc(build.duration_seconds)}s`
    : "No build yet.";
  const smokeLine = smoke.ok
    ? `${studioBadge("pass")} surfaces ${studioEsc(report.textured_surfaces)}/${studioEsc(report.surfaces)} · missing ${studioEsc(report.missing_texture_surfaces)} · clips ${studioEsc(report.animation_clips)} · rigs ${studioEsc(report.animated_rigs)}${engine === "unreal" ? ` · retargeted ${studioEsc(report.retargeted_animations ?? 0)} · IK rigs ${studioEsc(report.ik_rigs ?? 0)}/${studioEsc(report.ik_retargeters ?? 0)}` : ""}`
    : "No packaged smoke result.";
  const modelLabel = engine === "unreal" ? "module" : "file";
  const modelValue = engine === "unreal" ? (status.module || "—") : (status.exe_name || "—");
  const shots = (engine === "unreal" ? "unreal" : "godot");
  const screenshotUrl = `/api/projects/${encodeURIComponent(project.id)}/${engine}/screenshot/latest`;
  return `
    <p class="studio-meta">Engine ${studioEsc(engine)} · installed ${studioEsc(version)} · pinned ${studioEsc(pinned)} · match ${studioEsc(match)} · ${modelLabel} ${studioEsc(modelValue)}</p>
    ${generated
      ? `<p class="studio-meta">Imported models ${studioEsc(status.imported_models ?? "—")} · textures ${studioEsc(status.imported_textures ?? "—")} · animations ${studioEsc(status.imported_animations ?? "—")} · audio ${studioEsc(status.imported_audio ?? "—")}${engine === "unreal" ? ` · retargeted ${studioEsc(status.retargeted_animations ?? 0)} · IK ${studioEsc(status.ik_rigs ?? 0)} rigs / ${studioEsc(status.ik_retargeters ?? 0)} retargeters` : ""}</p>
         <p class="studio-meta">Last build: ${buildLine}</p>
         <p class="studio-meta">Packaged smoke: ${smokeLine}</p>
         ${shot.screenshot_path ? `<p class="studio-meta">Screenshot ${studioEsc(shot.width || "?")}×${studioEsc(shot.height || "?")} · ${studioEsc(shot.bytes)} bytes</p>
           <div class="studio-shot"><img alt="${studioEsc(engine)} screenshot" src="${screenshotUrl}?t=${Date.now()}"></div>` : `<p class="studio-meta">No ${studioEsc(shots)} screenshot captured yet.</p>`}
         ${status.macos_verification ? `<p class="studio-meta">macOS bundle: ${studioEsc(status.macos_verification.macho)} · universal ${status.macos_verification.universal ? "yes" : "no"} · signed ${status.macos_verification.signed ? "yes" : "no"} · notarized ${status.macos_verification.notarized ? "yes" : "no"}</p>` : ""}
         ${(status.warnings || []).map((w) => `<p class="studio-warn">${studioEsc(w)}</p>`).join("")}`
      : `<p class="studio-meta">${studioEsc(engine)} source has not been generated for this project.</p>`}`;
}

function studioEngineActionsHtml(engine, project) {
  const id = studioEsc(project.id);
  const call = (fn, label, extra = "", style = "secondary") =>
    `<button class="btn ${style} small" onclick="${fn}('${id}'${extra})">${label}</button>`;
  return `
    <button class="btn secondary small" onclick="studioEngineGenerate()">Generate ${studioEsc(engine)} source</button>
    ${engine === "unity" ? "" : `<button class="btn secondary small" onclick="studioEngineImport()">Import ${studioEsc(engine)} assets</button>`}
    <button class="btn small" onclick="studioEngineBuild('windows')">Build Windows</button>
    ${engine === "godot" ? `<button class="btn secondary small" onclick="studioEngineBuild('linux')">Build Linux</button>
      <button class="btn secondary small" onclick="studioEngineBuild('macos')">Build macOS (unsigned)</button>
      <button class="btn secondary small" onclick="studioGodotMacosVerify()">Verify macOS bundle</button>` : ""}
    ${engine === "unity" ? `<button class="btn secondary small" onclick="studioEngineBuild('webgl')">Build WebGL</button>
      <button class="btn secondary small" onclick="studioEngineBuild('linux')">Build Linux</button>
      <button class="btn secondary small" onclick="studioEngineBuild('macos')">Build macOS</button>
      <button class="btn secondary small" onclick="studioWebglSmoke()">WebGL smoke test</button>`
    : `<button class="btn secondary small" onclick="studioEngineSmoke()">Packaged smoke test</button>`}
    <button class="btn secondary small" onclick="studioEngineScreenshot()">Capture screenshot</button>
    ${engine === "bevy" ? `<button class="btn secondary small" onclick="studioEngineBuild('linux')">Build Linux</button>
      <button class="btn secondary small" onclick="studioEngineClean('windows')">Clean Windows</button>
      <button class="btn secondary small" onclick="studioEngineClean('linux')">Clean Linux</button>` : ""}
  `;
}

function studioReferenceBoardHtml(project, board, history) {
  const budget = (((project.blueprint || {}).production || {}).budget) || {};
  const imageCaps = ((budget.categories || {}).image) || {};
  const projectCaps = budget.project || {};
  const canDraw = budget.paid_jobs_enabled === true && Number(imageCaps.hard_cap || 0) > 0;
  const images = (board && board.images) || [];
  const imageUrl = (image) => board
    ? `/api/projects/${encodeURIComponent(project.id)}/reference-board/${encodeURIComponent(board.id)}/images/${encodeURIComponent(image.id)}`
    : "";
  const cards = images.map((image) => `
    <div class="reference-card">
      <img src="${imageUrl(image)}" alt="${studioEsc(board.prompt || "reference")}" loading="lazy">
      <div class="studio-actions">
        <span class="studio-meta">${studioEsc(image.id)} · ${studioEsc(image.width)}x${studioEsc(image.height)} · ${studioEsc(image.bytes)} B</span>
        ${image.status === "approved"
          ? studioBadge("approved")
          : `<button class="btn small" onclick="studioApproveReference('${studioEsc(board.id)}','${studioEsc(image.id)}')">Approve this direction</button>`}
      </div>
    </div>`).join("");
  const historyHtml = (history || []).length
    ? `<details class="studio-panel"><summary>Reference history (${history.length})</summary><div class="design-history">${history.map((item) => `<button class="btn secondary small" onclick="studioLoadReferenceBoard('${studioEsc(item.id)}')">${studioEsc(String(item.created_at || "").slice(0, 19))} · ${studioEsc(item.status)} · ${studioEsc((item.images || []).length)} image(s)</button>`).join(" ")}</div></details>`
    : "";
  return `
    <p class="studio-meta">Visual direction before final assets. Uses the configured image route; DEX casting comes after approval.</p>
    ${canDraw
      ? `<p class="studio-meta">A picture costs about 2 cents. This project may spend up to $${studioEsc(imageCaps.hard_cap)} on pictures and $${studioEsc(projectCaps.hard_cap ?? 0)} in total.</p>`
      : `<p class="studio-warn">${studioState.projectChat
          ? "Pictures for this game are drawn in the chat. Go back to the chat and say what you want to see. I ask before I spend anything."
          : "This project isn't allowed to spend money, so I can't draw pictures here. A picture costs about 2 cents. To allow it, open Settings from the Studio page, choose this project and set how much it may spend on pictures."}</p>`}
    <div class="field-group"><label>Reference prompt</label><textarea id="reference-prompt" rows="3" placeholder="Describe the look, tone, composition, and player fantasy. No text or UI unless requested."></textarea></div>
    <div class="wizard-row">
      <div class="field-group"><label>Images</label><select id="reference-count"><option value="1">1</option><option value="2">2</option><option value="3" selected>3</option><option value="4">4</option></select></div>
      <div class="field-group"><label>Aspect</label><select id="reference-aspect">${["16:9","1:1","4:3","3:2","9:16"].map((x) => `<option ${x === "16:9" ? "selected" : ""}>${x}</option>`).join("")}</select></div>
      <div class="field-group"><label>Resolution</label><select id="reference-resolution">${["768sq","1k","2k"].map((x) => `<option ${x === "1k" ? "selected" : ""}>${x}</option>`).join("")}</select></div>
    </div>
    <div class="studio-actions"><button class="btn small" onclick="studioGenerateReferenceBoard()" ${canDraw ? "" : "disabled"}>Generate reference board</button></div>
    ${board ? `
      <p class="studio-meta">${studioEsc(board.id)} · ${studioBadge(board.status)} · ${studioEsc(board.provider || "?")}/${studioEsc(board.model || "?")} · $${studioEsc(board.cost_usd)} · ${studioEsc(String(board.created_at || "").slice(0, 19))}</p>
      <p>${studioEsc(board.prompt)}</p>
      <div class="reference-grid">${cards || `<p class="studio-meta">No images saved.</p>`}</div>
      ${board.approved_by ? `<p class="studio-meta">Approved by ${studioEsc(board.approved_by)} at ${studioEsc(String(board.approved_at || "").slice(0, 19))}.</p>` : `<p class="studio-meta">Approve one direction to unblock DEX casting.</p>`}
    ` : `<p class="studio-meta">No reference board yet.</p>`}
    ${historyHtml}
  `;
}

function studioCinematicHtml(items, project, queue, packs, publishes, platforms) {
  const projectId = encodeURIComponent(project.id);
  const rows = (items || []).map((item) => {
    const id = encodeURIComponent(item.id);
    const frames = item.frames || {};
    const video = item.video || {};
    const size = item.video_bytes == null ? "—" :
      `${(item.video_bytes / (1024 * 1024)).toFixed(1)} MB`;
    const frameText = frames.rendered != null
      ? `${frames.rendered}/${frames.expected || "?"}`
      : (item.format && item.format.duration_target ? `${item.format.duration_target}s` : "—");
    const isSocial = String(item.type || "").toLowerCase().replace("-", "_") === "pr_short";
    const isImported = String(item.type || "").toLowerCase() === "vox_explainer";
    const actions = [
      !isSocial && !isImported && item.has_animatic ? `<a class="btn secondary small" target="_blank" href="/api/projects/${projectId}/cinematics/${id}/animatic">Animatic</a>` : "",
      item.has_video ? `<a class="btn secondary small" target="_blank" href="/api/projects/${projectId}/cinematics/${id}/video">Video</a>` : "",
      item.has_video ? `<a class="btn secondary small" target="_blank" href="/api/projects/${projectId}/cinematics/${id}/poster">Poster</a>` : "",
      !isSocial && !isImported ? `<button class="btn secondary small" onclick="studioBuildCinematic('${studioEsc(item.id)}')">Build</button>` : "",
      isImported ? "" : `<button class="btn small" onclick="studioRenderCinematic('${studioEsc(item.id)}')">${isSocial ? "Render social" : "Render"}</button>`,
      isImported ? "" : `<button class="btn secondary small" onclick="studioQueueCinematic('${studioEsc(item.id)}')">Queue</button>`,
      item.has_video ? `<button class="btn secondary small" onclick="studioBuildCinematicPack('${studioEsc(item.id)}')">Pack</button>` : "",
      item.has_video ? `<a class="btn secondary small" target="_blank" href="/api/projects/${projectId}/cinematics/${id}/evidence">Evidence</a>` : ""
    ].filter(Boolean).join(" ");
    return `<tr>
      <td><strong>${studioEsc(item.title)}</strong><br><span class="studio-meta">${studioEsc(item.id)}</span></td>
      <td>${studioEsc(item.type)}<br><span class="studio-meta">${studioEsc((item.format || {}).aspect || "—")}</span></td>
      <td>${studioBadge(item.status)}${item.evidence_ok ? `<br><span class="studio-meta">${studioEsc(video.duration_seconds ?? "?")}s · ${studioEsc(video.video_tracks ?? 0)}v/${studioEsc(video.audio_tracks ?? 0)}a</span>` : ""}</td>
      <td>${studioEsc(frameText)}<br><span class="studio-meta">${studioEsc(size)}</span></td>
      <td class="studio-row-actions">${actions}</td>
    </tr>`;
  }).join("");

  const jobs = (queue && queue.jobs) || [];
  const stats = (queue && queue.stats) || {};
  const queueRows = jobs.map((job) => {
    const percent = Math.max(0, Math.min(100, Number(job.progress || 0)));
    const when = String(job.scheduled_at || "").replace("T", " ").slice(0, 19);
    const size = job.video_bytes == null ? "" :
      `${(job.video_bytes / (1024 * 1024)).toFixed(1)} MB`;
    const frameText = job.frames_expected
      ? `${job.frames_rendered || 0}/${job.frames_expected}`
      : "—";
    const actionList = [
      job.status === "queued" ? `<button class="btn secondary small" onclick="studioCancelCinematicJob('${studioEsc(job.job_id)}')">Cancel</button>` : "",
      job.status === "running" ? `<button class="btn secondary small" onclick="studioCancelCinematicJob('${studioEsc(job.job_id)}')">Cancel</button>` : "",
      ["failed", "cancelled", "completed"].includes(job.status) ? `<button class="btn secondary small" onclick="studioRetryCinematicJob('${studioEsc(job.job_id)}')">Retry</button>` : "",
      job.kind === "publish" && job.receipt_path ? `<button class="btn secondary small" onclick="studioPublishReceipt('${studioEsc(job.job_id)}')">Receipt</button>` : "",
      `<button class="btn secondary small" onclick="studioCinematicLog('${studioEsc(job.job_id)}')">Log</button>`
    ].filter(Boolean).join(" ");
    const target = job.kind === "publish"
      ? (job.pack_id || job.cinematic_id) : job.cinematic_id;
    return `<tr>
      <td><strong>${studioEsc(target)}</strong><br><span class="studio-meta">${studioEsc(job.kind === "publish" ? `${job.platform || ""} / ${job.job_id}` : job.job_id)}</span></td>
      <td>${studioBadge(job.status)}<br><span class="studio-meta">${studioEsc(percent.toFixed(0))}% ${studioEsc(job.stage || "")}</span>${job.kind === "publish" ? `<br><span class="studio-meta">${studioEsc(job.approved_by || "")}</span>` : ""}${job.pack ? `<br><span class="studio-meta">pack ${studioEsc(job.pack_status || "pending")}${job.pack_path ? ` ${studioEsc(job.pack_path.split(/[\\\\/]/).pop())}` : ""}</span>` : ""}<div class="queue-progress"><div class="queue-bar" style="width:${percent}%"></div></div></td>
      <td>${studioEsc(when || "-")}<br><span class="studio-meta">${studioEsc(job.worker_id || "")}</span></td>
      <td>${studioEsc(frameText)}<br><span class="studio-meta">${studioEsc(size)}</span></td>
      <td class="studio-row-actions">${actionList}</td>
    </tr>`;
  }).join("");
  const log = studioState.cinematicLog;
  const logHtml = log
    ? `<pre class="queue-log">${studioEsc(log.tail || "(no log yet)")}</pre>`
    : "";
  const packList = (packs && packs.packs) || [];
  const packRows = packList.map((pack) => {
    const packId = encodeURIComponent(pack.id);
    const video = pack.video || {};
    const size = video.bytes == null ? "-" :
      `${(video.bytes / (1024 * 1024)).toFixed(1)} MB`;
    const names = pack.file_names || [];
    const link = (name, label) => names.includes(name)
      ? `<a class="btn secondary small" target="_blank" href="/api/projects/${projectId}/cinematic-packs/${packId}/file?name=${encodeURIComponent(name)}">${label}</a>`
      : "";
    const actions = [
      link("final.mp4", "Video"), link("poster.png", "Poster"),
      link("captions.srt", "Captions"), link("contact-sheet.png", "Contact sheet"),
      `<a class="btn secondary small" target="_blank" href="/api/projects/${projectId}/cinematic-packs/${packId}">Manifest</a>`,
      `<button class="btn small" onclick="studioPublishPack('${studioEsc(pack.id)}','${studioEsc(pack.cinematic_id)}')">Publish</button>`
    ].filter(Boolean).join(" ");
    return `<tr>
      <td><strong>${studioEsc(pack.id)}</strong><br><span class="studio-meta">${studioEsc(pack.cinematic_id)}</span></td>
      <td>${studioEsc(pack.title)}<br><span class="studio-meta">${studioEsc(pack.type || "-")}</span></td>
      <td>${studioEsc(names.length)} file(s)<br><span class="studio-meta">${studioEsc(size)}  ${studioEsc(String(video.sha256 || "").slice(0, 12))}</span></td>
      <td>${studioEsc(String(pack.created_at || "").replace("T", " ").slice(0, 19))}<br><span class="studio-meta">${studioEsc((pack.publishing || {}).status || "not_published")}</span></td>
      <td class="studio-row-actions">${actions}</td>
    </tr>`;
  }).join("");
  const receiptList = (publishes && publishes.receipts) || [];
  const receiptRows = receiptList.map((receipt) => {
    const receiptId = encodeURIComponent(receipt.id || "");
    const approval = receipt.approval || {};
    const files = (receipt.files || []).length;
    return `<tr>
      <td><strong>${studioEsc(receipt.id)}</strong><br><span class="studio-meta">${studioEsc(receipt.pack_id)}</span></td>
      <td>${studioEsc(receipt.platform_label || receipt.platform)}<br><span class="studio-meta">${studioEsc(receipt.account || "local")}</span></td>
      <td>${studioEsc(approval.approved_by || "-")}<br><span class="studio-meta">${studioEsc(approval.note || "")}</span></td>
      <td>${studioEsc(files)} file(s)<br><span class="studio-meta">${studioEsc(String(receipt.created_at || "").replace("T", " ").slice(0, 19))}</span></td>
      <td class="studio-row-actions"><a class="btn secondary small" target="_blank" href="/api/projects/${projectId}/cinematic-receipts/${receiptId}">Receipt</a></td>
    </tr>`;
  }).join("");
  const publishPackOptions = packList.map((pack) =>
    `<option value="${studioEsc(pack.id)}" data-cinematic="${studioEsc(pack.cinematic_id)}">${studioEsc(pack.id)}</option>`
  ).join("");
  const platformList = (platforms && platforms.platforms) || [];
  const platformOptions = (platformList.length ? platformList : [{
    id: "local_review", label: "Local review", enabled: true
  }]).map((platform) =>
    `<option value="${studioEsc(platform.id)}" ${platform.enabled ? "" : "disabled"}>${studioEsc(platform.label)}${platform.enabled ? "" : " (blocked)"}</option>`
  ).join("");
  const options = (items || []).map((item) =>
    `<option value="${studioEsc(item.id)}">${studioEsc(item.title)}</option>`).join("");
  const queueHtml = `
    <h3 class="studio-section-title" style="font-size:0.95rem;">Local render queue</h3>
    <p class="studio-meta">${studioEsc(stats.total || 0)} job(s) · ${studioEsc((stats.counts || {}).running || 0)} running · ${studioEsc((stats.counts || {}).queued || 0)} queued. Renders serialize on this workstation; no NAS or external worker.</p>
    <table class="studio-table" id="studio-cinematic-queue-table" style="margin-top:0.5rem;">
      <thead><tr><th>Cinematic / job</th><th>Status / progress</th><th>Scheduled</th><th>Frames / size</th><th>Actions</th></tr></thead>
      <tbody>${queueRows || `<tr><td colspan="5">No queued renders.</td></tr>`}</tbody>
    </table>
    ${logHtml}
    <details class="studio-panel" id="studio-cinematic-queue-form">
      <summary>Schedule a local render</summary>
      <div class="wizard-row">
        <div class="field-group" style="flex:2"><label>Cinematic</label><select id="cinematic-queue-id">${options || `<option value="">No cinematics</option>`}</select></div>
        <div class="field-group"><label>When (blank = now)</label><input id="cinematic-queue-at" type="datetime-local"></div>
      </div>
      <label class="studio-check"><input type="checkbox" id="cinematic-queue-voice" checked> Voice</label>
      <label class="studio-check"><input type="checkbox" id="cinematic-queue-music" checked> Music</label>
      <label class="studio-check" style="white-space:nowrap"><input type="checkbox" id="cinematic-queue-pack"> Delivery pack</label>
      <div class="studio-actions">
        <button class="btn small" onclick="studioQueueCinematic()">Queue render</button>
        <button class="btn secondary small" onclick="studioRefreshCinematicQueue()">Refresh queue</button>
      </div>
      <p class="studio-meta">The timer entry is <code>python cinematic_queue.py run-due</code>; the portal also runs one background worker. A queued social render reserves TTS/music budget before it starts.</p>
    </details>
  `;
  const deliveryHtml = `
    <h3 class="studio-section-title" style="font-size:0.95rem;">Local delivery packs</h3>
    <p class="studio-meta">${studioEsc(packList.length)} pack(s). A pack is a hash-manifested copy under <code>delivery/cinematics</code> with video, captions, poster, contact sheet, evidence, and spec. Builds are idempotent; publishing is a separate approval-gated step.</p>
    <table class="studio-table" id="studio-cinematic-packs-table" style="margin-top:0.5rem;">
      <thead><tr><th>Pack</th><th>Cinematic</th><th>Files</th><th>Created</th><th>Actions</th></tr></thead>
      <tbody>${packRows || `<tr><td colspan="5">No delivery packs yet. Render a cinematic, then press Pack.</td></tr>`}</tbody>
    </table>
    <details class="studio-panel" id="studio-cinematic-publish-form">
      <summary>Publish an approved pack</summary>
      <div class="wizard-row">
        <div class="field-group" style="flex:2"><label>Approved pack</label><select id="publish-pack">${publishPackOptions || `<option value="">No packs</option>`}</select></div>
        <div class="field-group"><label>Platform</label><select id="publish-platform">${platformOptions}</select></div>
      </div>
      <div class="wizard-row">
        <div class="field-group"><label>Account / channel</label><input id="publish-account" placeholder="studio"></div>
        <div class="field-group"><label>Approved by</label><input id="publish-approver" placeholder="Studio Owner"></div>
      </div>
      <div class="field-group"><label>Approval note</label><input id="publish-note" placeholder="Reviewed the pack and captions."></div>
      <div class="wizard-row">
        <div class="field-group"><label>When (blank = now)</label><input id="publish-at" type="datetime-local"></div>
      </div>
      <label class="studio-check" style="white-space:nowrap"><input type="checkbox" id="publish-confirm"> I confirm this approval and destination</label>
      <div class="studio-actions">
        <button class="btn small" onclick="studioSchedulePublish()">Schedule publish</button>
      </div>
      <p class="studio-meta">Local review copies the approved pack into <code>delivery/published</code> with a receipt. YouTube/TikTok remain blocked until credentials and an upload adapter are configured; no NAS.</p>
    </details>
    <h3 class="studio-section-title" style="font-size:0.95rem;">Publish receipts</h3>
    <p class="studio-meta">${studioEsc(receiptList.length)} approved publish(es). A receipt records the pack hash, approver, note, platform, account, and copied files.</p>
    <table class="studio-table" id="studio-cinematic-publish-receipts" style="margin-top:0.5rem;">
      <thead><tr><th>Receipt</th><th>Platform</th><th>Approval</th><th>Files / created</th><th>Actions</th></tr></thead>
      <tbody>${receiptRows || `<tr><td colspan="5">No publish receipts yet.</td></tr>`}</tbody>
    </table>
  `;
  return `
    <p class="studio-meta">${studioEsc((items || []).length)} cinematic(s) · P1 renderer: Blender EEVEE, generated animatic + bpy script. A render is synchronous and can take several minutes; use Queue to serialize it locally.</p>
    <table class="studio-table" style="margin-top:0.7rem;">
      <thead><tr><th>Cinematic</th><th>Type</th><th>Status</th><th>Frames / size</th><th>Actions</th></tr></thead>
      <tbody>${rows || `<tr><td colspan="5">No cinematics yet.</td></tr>`}</tbody>
    </table>
    ${queueHtml}
    ${deliveryHtml}
    <details class="studio-panel" id="studio-cinematic-form">
      <summary>New cinematic</summary>
      <div class="wizard-row">
        <div class="field-group" style="flex:2"><label>Title</label><input id="cinematic-title" value="Outpost Flyover"></div>
        <div class="field-group"><label>Type</label><select id="cinematic-type"><option value="flyover">Flyover (16:9)</option><option value="pr_short">PR short (9:16, voice + captions)</option></select></div>
      </div>
      <div class="studio-actions"><button class="btn small" onclick="studioCreateCinematic()">Create flyover spec</button></div>
      <p class="studio-meta">Creates from <code>docs/examples/cinematic-outpost-flyover.json</code> and resolves the project's Godot outpost manifest. The spec is editable as JSON in the project folder.</p>
    </details>
    <details class="studio-panel" id="studio-cinematic-vox-form">
      <summary>Import vox-director explainer</summary>
      <div class="wizard-row">
        <div class="field-group" style="flex:2"><label>Source final.mp4</label><input id="vox-video" placeholder="G:\\OpenSource\\vox-director\\assets\\showcase-money.mp4"></div>
        <div class="field-group" style="flex:2"><label>beats.json</label><input id="vox-beats" placeholder="G:\\OpenSource\\vox-director\\examples\\money-15s.beats.json"></div>
      </div>
      <div class="wizard-row">
        <div class="field-group" style="flex:2"><label>Title</label><input id="vox-title" placeholder="Money is trust"></div>
        <div class="field-group"><label>Poster (optional)</label><input id="vox-poster" placeholder="optional poster.png"></div>
      </div>
      <div class="field-group"><label>Topic / attribution note</label><input id="vox-topic" placeholder="Money is trust (15s teaser)"></div>
      <div class="studio-actions"><button class="btn small" onclick="studioImportVoxCinematic()">Import explainer</button></div>
      <p class="studio-meta">Imports a local vox-director output, records MIT attribution, source hashes, cost, and the original beats. No NAS or remote worker is used.</p>
    </details>
  `;
}

function studioAssetPlanHtml(plan, history) {
  const needs = (plan && plan.needs) || [];
  const rows = needs.map((need) => {
    const rec = need.recommended;
    const alts = need.alternatives || [];
    const card = (item) => item ? `<div class="asset-candidate"><strong>${studioEsc(item.name)}</strong><br><span class="studio-meta">${studioEsc(item.source)} / ${studioEsc(item.pack_name)} · ${studioEsc(item.category)} · score ${studioEsc(item.score)}${item.engine_compatible === false ? " · incompatible engine" : ""}</span><br><span class="studio-meta">${studioEsc(item.rel_path)}</span><button class="btn secondary small" onclick="studioSelectAsset('${studioEsc(plan.id)}','${studioEsc(need.id)}','${studioEsc(item.asset_id)}')">Use this</button></div>` : "";
    const gapCategory = String(need.category || "").toLowerCase();
    const gapLabel = ["texture", "material"].includes(gapCategory) ? "texture" : (["3d", "model", "prop"].includes(gapCategory) ? "3D" : "audio");
    const canGenerateGap = !rec && plan && plan.status === "accepted" &&
      need.status !== "generated" && !need.generated_asset &&
      ["audio", "sfx", "music", "texture", "material", "3d", "model", "prop"].includes(gapCategory);
    const generated = need.generated_asset;
    return `<div class="asset-need">
      <div class="studio-actions"><strong>${studioEsc(need.id)} · ${studioEsc(need.description)}</strong>${studioBadge(need.status)}${need.selection === "provisional" ? studioBadge("provisional") : ""}</div>
      <p class="studio-meta">${studioEsc(need.category)} · searched: ${studioEsc((need.search_terms || []).join(", "))} · ${studioEsc(need.candidate_count || 0)} candidate(s)</p>
      ${rec ? `<p class="studio-section-title" style="font-size:0.85rem;">Recommended DEX asset</p>${card(rec)}` : (generated ? `<p class="studio-meta">A generated asset now fills this gap.</p>` : `<p class="studio-warn">No DEX match. This is a generation gap.</p>`)}
      ${canGenerateGap
        ? `<button class="btn small" onclick="studioGenerateGap('${studioEsc(plan.id)}','${studioEsc(need.id)}')">Generate this ${gapLabel} gap</button>`
        : (!rec && !generated
          ? (plan && plan.status === "accepted"
            ? `<p class="studio-meta">This gap category has no generator yet.</p>`
            : `<p class="studio-meta">Accept the plan to generate this gap.</p>`)
          : "")}
      ${generated ? `<p class="studio-meta">Generated ${studioEsc(generated.asset_id)} · ${studioEsc(generated.model)} · ${generated.width ? `${studioEsc(generated.width)}x${studioEsc(generated.height)}` : (generated.poly_count ? `${studioEsc(generated.poly_count)} polys` : `${studioEsc(generated.duration)}s`)} · $${studioEsc(generated.cost_usd)}</p>
        ${["texture", "material"].includes(String(generated.category || need.category || "").toLowerCase())
          ? `<img alt="generated texture" style="max-width:220px;border-radius:4px" src="/api/projects/${encodeURIComponent((studioState.currentProject || {}).id || "")}/generated/${encodeURIComponent(generated.asset_id)}/preview">`
          : ["3d", "model", "prop"].includes(String(generated.category || need.category || "").toLowerCase())
            ? (generated.preview_path
              ? `<img alt="generated model preview" style="max-width:220px;border-radius:4px" src="/api/projects/${encodeURIComponent((studioState.currentProject || {}).id || "")}/generated/${encodeURIComponent(generated.asset_id)}/preview">`
              : `<p class="studio-meta">3D model generated${generated.poly_count ? ` (${studioEsc(generated.poly_count)} polys)` : ""}. <a href="/api/projects/${encodeURIComponent((studioState.currentProject || {}).id || "")}/generated/${encodeURIComponent(generated.asset_id)}/file" download>Download GLB</a></p>`)
            : ["audio", "sfx", "music"].includes(String(generated.category || need.category || "").toLowerCase())
              ? `<audio controls preload="none" src="/api/projects/${encodeURIComponent((studioState.currentProject || {}).id || "")}/generated/${encodeURIComponent(generated.asset_id)}/file"></audio>`
              : ""}` : ""}
      ${need.ai_reason ? `<p class="studio-meta">AI rerank: ${studioEsc(need.ai_reason)}</p>` : ""}
      ${alts.length ? `<details><summary>Alternatives (${alts.length})</summary>${alts.map(card).join("")}</details>` : ""}
      ${need.selected ? `<p class="studio-meta">Selected ${studioEsc(need.selected.name)} by ${studioEsc(need.selected_by)}${need.selection === "provisional" ? " (provisional)" : ""}</p>` : ""}
      ${need.selected && !need.cast && plan && plan.status === "accepted" ? `<button class="btn secondary small" onclick="studioCastDex('${studioEsc(plan.id)}','${studioEsc(need.id)}')">Cast selected DEX asset</button> <button class="btn secondary small" onclick="studioReplaceDex('${studioEsc(plan.id)}','${studioEsc(need.id)}')">Replace with DEX ID</button> <button class="btn secondary small" onclick="studioRejectDex('${studioEsc(plan.id)}','${studioEsc(need.id)}')">Reject as gap</button>` : ""}
      ${need.cast ? `<p class="studio-meta">Cast ${studioEsc(need.cast.entry_id)} in revision ${studioEsc(need.cast.revision)} by ${studioEsc(need.cast.cast_by)}</p>` : ""}
    </div>`;
  }).join("");
  const historyHtml = (history || []).length ? `<details class="studio-panel"><summary>Asset plan history (${history.length})</summary><div class="design-history">${history.map((item) => `<button class="btn secondary small" onclick="studioLoadAssetPlan('${studioEsc(item.id)}')">${studioEsc(String(item.created_at || "").slice(0, 19))} · ${studioEsc(item.summary ? item.summary.dex_matches : 0)} matches · ${studioEsc(item.summary ? item.summary.gaps : 0)} gaps</button>`).join(" ")}</div></details>` : "";
  const rerank = (plan && plan.rerank) || {};
  const rerankText = !plan ? "" : rerank.used
    ? `AI rerank: ${studioEsc(rerank.status)} · ${studioEsc(rerank.provider || "?")}/${studioEsc(rerank.model || "?")} · ${studioEsc(rerank.applied || 0)} pick(s)${rerank.reason ? ` · ${studioEsc(rerank.reason)}` : ""}`
    : `AI rerank: ${studioEsc(rerank.status || "off")}${rerank.reason ? ` · ${studioEsc(rerank.reason)}` : ""}`;
  const questions = (plan && plan.questions) || [];
  const questionsHtml = questions.length
    ? `<div class="studio-warn"><strong>Questions before generating gaps</strong><ul>${questions.map((q) => `<li>${studioEsc(q)}</li>`).join("")}</ul></div>`
    : "";
  const accepted = plan && plan.status === "accepted";
  const acceptedHtml = accepted
    ? `<p class="studio-meta">Accepted ${plan.provisional ? "provisionally " : ""}by ${studioEsc(plan.accepted_by)} at ${studioEsc(String(plan.accepted_at || "").slice(0, 19))} · ${studioEsc(plan.accepted_selections || 0)} recommendation(s) selected${(plan.accepted_questions || []).length ? ` · ${studioEsc(plan.accepted_questions.length)} question(s) accepted provisionally` : ""}.</p>`
    : "";
  return `
    <p class="studio-meta">DEX-first: search the indexed catalog before generating anything. Engine: ${studioEsc(plan && plan.engine ? plan.engine : "unknown")}. Approved reference: ${studioEsc(plan && plan.reference_board ? plan.reference_board.id || "none" : "none")}.</p>
    <div class="studio-actions">
      <button class="btn small" onclick="studioGenerateAssetPlan(true)">Build DEX asset plan</button>
      <button class="btn secondary small" onclick="studioGenerateAssetPlan(false)">Build without AI rerank</button>
      ${plan && !accepted ? `<button class="btn small" onclick="studioAcceptAssetPlan()">Accept provisional choices</button>` : ""}
    </div>
    ${plan ? `<p class="studio-meta">${studioEsc(plan.id)} · ${studioBadge(plan.status)} · ${studioEsc(plan.summary.needs)} needs · ${studioEsc(plan.summary.dex_matches)} DEX matches · ${studioEsc(plan.summary.gaps)} gaps</p>
      ${acceptedHtml}
      <p class="studio-meta">${rerankText}</p>
      ${questionsHtml}
      <div class="asset-needs">${rows || `<p class="studio-meta">No needs.</p>`}</div>` : `<p class="studio-meta">No asset plan yet. Build one after approving a reference.</p>`}
    ${historyHtml}
  `;
}

function studioCapabilityPickerHtml() {
  const catalogue = studioState.capabilityCatalogue || {};
  const items = catalogue.capabilities || [];
  if (!items.length) {
    return `<p class="studio-meta">Capability catalogue unavailable; the planner will use its stored selection.</p>`;
  }
  const moduleTotal = items.reduce((total, item) => total + Number(item.module_count || 0), 0);
  return `<details class="studio-panel" style="margin-top:0.6rem;">
    <summary>Capabilities (${items.length})  ${moduleTotal} module(s)</summary>
    <label class="studio-check"><input type="checkbox" id="plan-capabilities-auto" checked onchange="studioPlanCapabilityMode()"> Auto-select capabilities for the engine and genre</label>
    <p class="studio-meta">Leave auto-select on to let the planner propose by genre. Uncheck it to choose capabilities manually. A required capability with no module for the recommended engine blocks the build.</p>
    <div id="plan-capability-list" class="capability-picker" style="display:none;">
      ${items.map((item) => `<label class="studio-check"><input type="checkbox" class="plan-capability-check" value="${studioEsc(item.id)}"> <strong>${studioEsc(item.id)}</strong> ${studioEsc(item.name)} <span class="studio-meta">${studioEsc(item.module_count || 0)} module(s)  ${(item.engines || []).map(studioEsc).join(", ")}</span></label>`).join("")}
    </div>
  </details>`;
}

function studioPlanCapabilityMode() {
  const auto = document.getElementById("plan-capabilities-auto");
  const list = document.getElementById("plan-capability-list");
  if (list) list.style.display = auto && auto.checked ? "none" : "grid";
}

function studioAssemblyHtml(plan) {
  const capabilityPlan = (plan && plan.capability_plan) || null;
  if (!capabilityPlan) {
    return `<p class="studio-meta">No capability assembly is attached to this plan.</p>`;
  }
  const draft = plan.status === "draft";
  const catalogue = studioState.capabilityCatalogue || {};
  const catalogueItems = catalogue.capabilities || [];
  const current = capabilityPlan.capabilities || [];
  const currentById = new Map(current.map((item) => [item.id, item]));
  const blockers = capabilityPlan.blockers || [];
  const licences = capabilityPlan.licences || [];
  const dependencies = capabilityPlan.dependencies || [];
  const tests = capabilityPlan.required_tests || [];
  const skipped = capabilityPlan.skipped || [];
  const selectedModules = capabilityPlan.selected_modules || [];

  const editable = draft && catalogueItems.length;
  const rows = editable
    ? catalogueItems.map((item) => {
        const chosen = currentById.get(item.id);
        const modules = (chosen && (chosen.alternatives || []).length)
          ? chosen.alternatives
          : (item.modules || []);
        return `<div class="assembly-cap">
          <div class="assembly-head">
            <label class="studio-check"><input type="checkbox" class="assembly-cap-check" data-capability="${studioEsc(item.id)}" ${chosen ? "checked" : ""}> <span class="assembly-name"><strong>${studioEsc(item.name)}</strong><br><span class="studio-meta">${studioEsc(item.id)}</span></span></label>
            ${chosen ? studioBadge(chosen.status) : `<span class="studio-meta">not selected</span>`}
          </div>
          <p class="studio-meta">${studioEsc(chosen ? chosen.reason : "not in the assembly")}  ${chosen ? studioEsc(chosen.source || "") : ""}</p>
          <div class="field-group"><label>Module</label><select class="assembly-module-select" data-capability="${studioEsc(item.id)}">
            <option value="">Auto (best available)</option>
            ${modules.map((module) => `<option value="${studioEsc(module.id)}" ${chosen && chosen.module_id === module.id ? "selected" : ""}>${studioEsc(module.name)}  ${studioEsc(module.engine || "")}  ${studioEsc(module.licence || "licence missing")}</option>`).join("")}
          </select></div>
        </div>`;
      }).join("")
    : current.map((item) => `<div class="assembly-cap">
        <div class="assembly-head"><strong>${studioEsc(item.name)}</strong> <span class="studio-meta">${studioEsc(item.id)}</span> ${studioBadge(item.status)}</div>
        <p class="studio-meta">${studioEsc(item.reason)}</p>
        <p>${item.module_name ? `${studioEsc(item.module_name)}  <span class="studio-meta">${studioEsc(item.module_engine || "")}  ${studioEsc(item.licence || "no licence")}</span>` : `<span class="studio-warn">No ${studioEsc(capabilityPlan.engine)} module.</span>`}</p>
      </div>`).join("");

  return `<div class="studio-panel">
    <div class="studio-actions" style="justify-content:space-between;align-items:center;">
      <p class="studio-section-title" style="font-size:0.9rem;margin:0;">Capability assembly</p>
      ${studioBadge(capabilityPlan.status)} ${studioBadge(capabilityPlan.engine)} ${studioBadge(capabilityPlan.selection_mode)}
    </div>
    <p class="studio-meta">${current.length} capabilities  ${selectedModules.length} module(s)  ${blockers.length} blocker(s)  ${licences.length} licence record(s)</p>
    ${blockers.length ? `<div class="studio-warn"><strong>Build and release blockers</strong><ul>${blockers.map((blocker) => `<li><strong>${studioEsc(blocker.capability_id)}</strong>: ${studioEsc(blocker.reason)} ${studioEsc(blocker.remediation || "")}</li>`).join("")}</ul></div>` : `<p class="studio-meta">Every required capability resolves to a module for ${studioEsc(capabilityPlan.engine)}.</p>`}
    ${skipped.length ? `<details><summary>Skipped in auto-selection (${skipped.length})</summary><ul>${skipped.map((item) => `<li>${studioEsc(item.capability_id)}: ${studioEsc(item.reason)}</li>`).join("")}</ul></details>` : ""}
    ${editable ? `<details class="studio-panel"><summary>Edit draft assembly (${catalogueItems.length} capabilities)</summary><div class="assembly-grid">${rows}</div><div class="studio-actions"><button class="btn small" onclick="studioUpdatePlanAssembly('${studioEsc(plan.id)}')">Update assembly</button></div></details>` : `<div class="assembly-grid">${rows}</div>`}
    ${dependencies.length ? `<p class="studio-meta">Dependencies: ${dependencies.map((item) => `${studioEsc(item.from)} -> ${studioEsc(item.to)}`).join(", ")}</p>` : ""}
    ${(capabilityPlan.conflicts || []).length ? `<p class="studio-warn">Conflicts: ${(capabilityPlan.conflicts || []).map((item) => `${(item.capabilities || []).map(studioEsc).join(" / ")} (${studioEsc(item.severity)}) ${studioEsc(item.reason)}`).join("; ")}</p>` : ""}
    ${licences.length ? `<details><summary>Module licences (${licences.length})</summary><ul>${licences.map((item) => `<li><strong>${studioEsc(item.module_id)}</strong>  ${studioEsc(item.licence || "missing")}  ${studioEsc(item.capability)}</li>`).join("")}</ul></details>` : ""}
    ${tests.length ? `<details><summary>Required capability tests (${tests.length})</summary><ul>${tests.map((item) => `<li><strong>${studioEsc(item.id)}</strong>  ${studioEsc(item.name)}</li>`).join("")}</ul></details>` : ""}
    ${(capabilityPlan.warnings || []).length ? `<p class="studio-meta">${(capabilityPlan.warnings || []).map(studioEsc).join(" ")}</p>` : ""}
  </div>`;
}

function studioPlanRoomHtml(planStatus, latestPlan, history) {
  const s = planStatus || {};
  const p = latestPlan || null;
  const rec = (p && p.engine_recommendation) || {};
  const tpl = (p && p.template) || {};
  const constraints = (p && p.constraints) || {};
  const targets = (constraints.target_platforms || ["windows"]).join(", ");
  const risks = (p && p.risks) || [];
  const assumptions = (p && p.assumptions) || [];
  const questions = (p && p.blocking_questions) || [];
  const providerText = p
    ? `${studioEsc(p.source || "local")}  ${studioEsc((p.provider || {}).provider || "local")}/${studioEsc((p.provider || {}).model || "deterministic")}`
    : "no plan yet";
  const historyHtml = (history || []).length ? `<details class="studio-panel"><summary>Plan history (${history.length})</summary>
    <div class="design-history">${history.map((item) => `<button class="btn secondary small" onclick="studioLoadPlan('${studioEsc(item.id)}')">${studioEsc(String(item.created_at || "").slice(0, 19))}  ${studioEsc(item.engine || "?")}  ${studioEsc(item.status)}</button>`).join(" ")}</div>
  </details>` : "";
  const planHtml = p ? `
    <p class="studio-meta">${studioEsc(p.id)}  revision ${studioEsc(p.revision)}  ${studioBadge(p.status)}  ${providerText}  ${studioEsc(String(p.created_at || "").slice(0, 19))}</p>
    <p>${studioEsc(p.summary || "")}</p>
    <div class="wizard-two">
      <div class="studio-panel">
        <p class="studio-section-title" style="font-size:0.9rem;">Engine recommendation</p>
        <p><strong>${studioEsc(rec.engine || "?")}</strong> ${studioEsc(rec.version || "")}  confidence ${studioEsc(rec.confidence ?? "?")}</p>
        <p class="studio-meta">Current blueprint: ${studioEsc(rec.current_engine || "none")}  ${rec.change_required ? "engine change required" : "keeps current engine"}</p>
        <ul>${(rec.reasons || []).map((reason) => `<li>${studioEsc(reason)}</li>`).join("")}</ul>
        ${(rec.alternatives || []).length ? `<details><summary>Alternatives</summary><ul>${rec.alternatives.map((alt) => `<li><strong>${studioEsc(alt.engine)}</strong> (${studioEsc(alt.score)})  ${studioEsc(alt.why)}</li>`).join("")}</ul></details>` : ""}
      </div>
      <div class="studio-panel">
        <p class="studio-section-title" style="font-size:0.9rem;">Template and build</p>
        <p><strong>${studioEsc(tpl.name || tpl.id || "?")}</strong></p>
        <p class="studio-meta">${studioEsc((tpl.features || []).length)} features  ${studioEsc((tpl.milestones || []).length)} milestones  ${studioEsc((tpl.tests || []).length)} tests</p>
        <p class="studio-meta">Targets: ${(tpl.build_targets || []).map(studioEsc).join(", ") || "-"}</p>
        ${(tpl.unsupported_targets || []).length ? `<p class="studio-warn">Unsupported targets: ${(tpl.unsupported_targets || []).map(studioEsc).join(", ")}</p>` : ""}
        <ol>${(tpl.steps || []).map((step) => `<li>${studioEsc(step)}</li>`).join("")}</ol>
      </div>
    </div>
    <div class="wizard-two">
      <div class="studio-panel"><p class="studio-section-title" style="font-size:0.9rem;">Risks</p>${risks.length ? `<ul>${risks.map((risk) => `<li>${studioEsc(risk)}</li>`).join("")}</ul>` : `<p class="studio-meta">No blocking risks recorded.</p>`}</div>
      <div class="studio-panel"><p class="studio-section-title" style="font-size:0.9rem;">Assumptions</p><ul>${assumptions.map((item) => `<li>${studioEsc(item)}</li>`).join("")}</ul></div>
    </div>
    ${studioAssemblyHtml(p)}
    ${questions.length ? `<p class="studio-warn">Blocking questions: ${questions.map(studioEsc).join(" | ")}</p>` : `<p class="studio-meta">${(p.capability_plan && (p.capability_plan.blockers || []).length) ? "No blocking questions. Resolve the assembly blockers before build." : "No blocking questions. Approval is the only gate before build."}</p>`}
    ${p.status === "draft" ? `<div class="studio-actions"><div class="field-group" style="max-width:240px"><label>Approved by</label><input id="plan-approved-by" value="Studio Owner"></div><button class="btn small" onclick="studioApprovePlan('${studioEsc(p.id)}')">Approve plan</button></div>` : `
      <p class="studio-meta">Approved by ${studioEsc(p.approved_by || "?")} at ${studioEsc(String(p.approved_at || "").slice(0, 19))}.</p>
      ${p.applied_revision ? `<p class="studio-meta">Applied to revision ${studioEsc(p.applied_revision)} by ${studioEsc(p.applied_by || "?")} at ${studioEsc(String(p.applied_at || "").slice(0, 19))}.</p>` : `<div class="studio-actions"><div class="field-group" style="max-width:240px"><label>Applied by</label><input id="plan-applied-by" value="Studio Owner"></div><button class="btn small" onclick="studioApplyPlan('${studioEsc(p.id)}')">Apply to new revision</button></div>`}
    `}
  ` : `<p class="studio-meta">No Plan Room plan yet. Describe the game, generate a plan, and approve it before building.</p>`;
  return `
    <p class="studio-meta">Planner route ${studioBadge(s.provider || "unset")}  ${studioEsc(s.model || "no model")}  ${studioEsc(s.mode || "local")}  provider ${s.configured ? "configured" : "MISSING"}  ${studioEsc(s.plan_count || 0)} saved plan(s)</p>
    ${s.configured ? "" : `<p class="studio-warn">Planner key is missing. Generate will use the deterministic local plan; add a planner key in Settings for AI refinement.</p>`}
    <div class="field-group"><label>Game intent</label><textarea id="plan-intent" rows="4" placeholder="Describe the game, target platform, scope, and what should be true when it is done."></textarea></div>
    <div class="wizard-row">
      <div class="field-group"><label>Scope</label><select id="plan-scope"><option value="prototype">Prototype</option><option value="vertical_slice" selected>Vertical slice</option><option value="full_game">Full game</option></select></div>
      <div class="field-group"><label>Targets</label><input id="plan-targets" value="${studioEsc(targets)}" placeholder="windows, linux"></div>
      <div class="field-group"><label>Timeline (weeks)</label><input id="plan-weeks" type="number" min="1" value="${studioEsc(constraints.timeline_weeks || 12)}"></div>
      <div class="field-group"><label>Team size</label><input id="plan-team" type="number" min="1" value="${studioEsc(constraints.team_size || 4)}"></div>
      <div class="field-group"><label>Engine preference</label><select id="plan-engine"><option value="">Let the planner decide</option>${["unity","unreal","godot","bevy"].map((engine) => `<option value="${engine}" ${constraints.engine_preference === engine ? "selected" : ""}>${engine}</option>`).join("")}</select></div>
      ${s.mode === "paid" ? `<div class="field-group" style="max-width:180px"><label>Estimated cost (USD)</label><input id="plan-cost" type="number" min="0.0001" step="0.01" value="0.05"></div>` : ""}
    </div>
    ${studioCapabilityPickerHtml()}
    <div class="studio-actions"><button class="btn small" onclick="studioGeneratePlan()">Generate plan</button></div>
    ${planHtml}
    ${historyHtml}
  `;
}


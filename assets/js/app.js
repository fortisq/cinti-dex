const API = "";
// bump when thumbnail extraction changes, so browsers don't reuse old placeholders
const THUMB_V = "7";
function vurl(u) { return u + (u.indexOf("?") >= 0 ? "&" : "?") + "v=" + THUMB_V; }
let currentView = "browse";
let currentPack = null;

function toast(msg) {
  const t = document.createElement("div");
  t.className = "toast";
  t.textContent = msg;
  document.body.appendChild(t);
  requestAnimationFrame(() => t.classList.add("show"));
  setTimeout(() => { t.classList.remove("show"); setTimeout(() => t.remove(), 300); }, 3000);
}

function showView(name) {
  currentView = name;
  clearSelection();
  document.querySelectorAll(".nav-btn").forEach(b => b.classList.remove("active"));
  const navEvent = typeof event !== "undefined" ? event : null;
  if (navEvent && navEvent.target && navEvent.target.classList) {
    navEvent.target.classList.add("active");
  }
  document.querySelectorAll(".view").forEach(v => v.classList.remove("active"));
  const view = document.getElementById(name);
  if (view) view.classList.add("active");
  if (name === "browse") loadBrowse();
  if (name === "scan") { loadScanStatus(); loadIndexStatus(); }
  if (name === "ai") loadAiInfo();
  if (name === "studio") loadStudio();
}

async function api(path, opts = {}) {
  const res = await fetch(API + path, opts);
  if (!res.ok) throw new Error(`API ${res.status}`);
  return res.json();
}

// ---------- Loading indicators ----------
// Multiple things can be in flight at once (asset page + member search), so
// keep a small task map rather than toggling the bar from each caller.
const busyTasks = new Map();
let thumbToken = 0;

function renderBusy() {
  const bar = document.getElementById("busyBar");
  const fill = document.getElementById("busyBarFill");
  const status = document.getElementById("loadStatus");
  if (!bar || !fill) return;
  const tasks = Array.from(busyTasks.values());
  if (!tasks.length) {
    bar.classList.remove("active", "indeterminate");
    fill.style.width = "0%";
    if (status) { status.style.display = "none"; status.textContent = ""; }
    return;
  }
  const ind = tasks.find(t => t.mode === "indeterminate");
  bar.classList.add("active");
  if (ind) {
    bar.classList.add("indeterminate");
    fill.style.width = "";
    if (status) { status.style.display = "block"; status.textContent = ind.text || "Loading…"; }
  } else {
    const t = tasks[0];
    bar.classList.remove("indeterminate");
    fill.style.width = Math.max(0, Math.min(100, t.pct)) + "%";
    if (status) { status.style.display = "block"; status.textContent = t.text || "Loading…"; }
  }
}

function busySet(id, active, mode = "indeterminate", pct = 0, text = "") {
  if (active) busyTasks.set(id, { mode, pct, text });
  else busyTasks.delete(id);
  renderBusy();
}

function beginPageLoad(text) {
  thumbToken++; // cancel the previous grid's thumbnail tracker
  busySet("thumbs", false);
  busySet("browse", true, "indeterminate", 0, text || "Loading…");
  const container = document.getElementById("bResults");
  if (container) {
    container.setAttribute("aria-busy", "true");
    container.innerHTML = `<div class="grid-loading"><span>${escapeHtml(text || "Loading…")}</span></div>`;
  }
  const pag = document.getElementById("bPagination");
  if (pag) pag.classList.add("is-loading");
}

function finishPageLoad() {
  busySet("browse", false);
  const container = document.getElementById("bResults");
  if (container) container.removeAttribute("aria-busy");
  const pag = document.getElementById("bPagination");
  if (pag) pag.classList.remove("is-loading");
}

// Count the thumbnails of a freshly rendered grid and report progress. The
// result-grid images are eager-loaded, so this always settles.
function trackThumbnails(container) {
  if (!container) return;
  const imgs = Array.from(container.querySelectorAll("img"));
  if (!imgs.length) return;
  const token = ++thumbToken;
  const total = imgs.length;
  let done = 0;
  let settled = false;
  const finish = () => {
    if (settled) return;
    settled = true;
    if (token === thumbToken) busySet("thumbs", false);
  };
  const bump = (img) => {
    if (settled || token !== thumbToken) return;
    done++;
    if (img && img.complete && img.naturalWidth) img.classList.add("is-loaded");
    busySet("thumbs", true, "progress", Math.round((done / total) * 100),
      `Loading thumbnails ${done} / ${total}`);
    if (done >= total) finish();
  };
  imgs.forEach(img => {
    if (img.complete) {
      if (img.naturalWidth) img.classList.add("is-loaded");
      done++;
      return;
    }
    img.addEventListener("load", () => bump(img), { once: true });
    img.addEventListener("error", () => bump(img), { once: true });
  });
  if (done >= total) { finish(); return; }
  busySet("thumbs", true, "progress", Math.round((done / total) * 100),
    `Loading thumbnails ${done} / ${total}`);
  setTimeout(finish, 20000);
}

// Fade thumbnails in only after their image has actually decoded.
document.addEventListener("load", (e) => {
  const img = e.target;
  if (img && img.tagName === "IMG") img.classList.add("is-loaded");
}, true);

// ---------- Browse View ----------

function buildBrowseView() {
  const el = document.createElement("div");
  el.id = "browse";
  el.className = "view active";
  el.innerHTML = `
    <div class="card">
      <div class="pack-header" id="packHeader" style="display:none;">
        <button class="btn secondary small" onclick="showAllAssets()">&larr; All Assets</button>
        <h2 id="packTitle">Pack</h2>
      </div>
      <div class="card-body" id="cardBody">
        <div class="browse-toolbar">
          <div class="mode-toggle">
            <button class="mode-btn active" id="modePacks" onclick="setBrowseMode('packs')">Packs</button>
            <button class="mode-btn" id="modeFiles" onclick="setBrowseMode('files')">All Files</button>
          </div>
          <h2 id="browseTitle">Asset Packs</h2>
          <span id="bCount" class="result-count"></span>
        </div>

        <div class="toolbar-row">
          <div class="search-wrap">
            <input type="text" id="bSearch" placeholder="Search packs…" class="search-input" autocomplete="off">
            <button type="button" id="bSearchClear" class="search-clear" aria-label="Clear search" title="Clear search" hidden>×</button>
          </div>
          <button class="btn secondary filter-toggle" onclick="toggleFilterPanel()">
            <span id="filterToggleLabel">Filters</span> ▾
          </button>
          <select id="bSort" class="compact-select" title="Sort by">
            <option value="pack_name">Pack name</option>
            <option value="source">Source</option>
            <option value="file_count">File count</option>
          </select>
          <button class="btn secondary" id="bSortDirBtn" onclick="toggleSortDir()" title="Toggle sort direction">Asc ↑</button>
        </div>

        <div id="loadStatus" class="load-status" role="status" aria-live="polite" style="display:none;"></div>

        <div id="filterPanel" class="filter-panel" style="display:none;">
          <div class="filter-cols">
            <div class="filter-col">
              <div class="filter-col-title">Categories</div>
              <div id="catChecks" class="check-list"></div>
            </div>
            <div class="filter-col">
              <div class="filter-col-title">Sources</div>
              <div id="srcChecks" class="check-list"></div>
            </div>
          </div>
          <div class="filter-actions">
            <button class="btn small" onclick="applyFilters()">Apply</button>
            <button class="btn secondary small" onclick="clearFilters()">Clear all</button>
            <label class="inline-check">
              <input type="checkbox" id="bHideNonAssets" checked> Hide non-game-asset files
            </label>
          </div>
        </div>

        <div id="memberSection" class="member-section" style="display:none;">
          <div class="member-head">
            <h3>Inside packs <span id="memberCount" class="result-count"></span></h3>
            <span id="memberHint" class="member-hint"></span>
            <button class="btn small secondary" id="memberIndexBtn" onclick="startArchiveIndex()">Index pack contents</button>
          </div>
          <div id="memberResults" class="asset-grid"></div>
          <div id="memberPagination" class="member-pagination"></div>
        </div>

        <div id="bResults" class="asset-grid"></div>
        <div id="bPagination" style="margin-top:1rem; display:flex; justify-content:center; align-items:center; gap:0.5rem;"></div>
      </div>
    </div>
  `;
  return el;
}

let sortDirState = "asc";
function toggleSortDir() {
  sortDirState = sortDirState === "asc" ? "desc" : "asc";
  const btn = document.getElementById("bSortDirBtn");
  if (btn) btn.textContent = sortDirState === "asc" ? "Asc ↑" : "Desc ↓";
  loadBrowse();
}

function toggleFilterPanel() {
  const panel = document.getElementById("filterPanel");
  if (!panel) return;
  const open = panel.style.display === "none" || panel.style.display === "";
  panel.style.display = open ? "block" : "none";
}

// Load full category + source lists from the catalog API (NOT current page)
async function loadFilterOptions() {
  try {
    const [cats, srcs] = await Promise.all([api("/api/categories"), api("/api/sources")]);
    const catBox = document.getElementById("catChecks");
    const srcBox = document.getElementById("srcChecks");
    if (!catBox || !srcBox) return;
    catBox.innerHTML = (cats.categories || []).map(c =>
      `<label class="check-item"><input type="checkbox" class="cat-filter" value="${escapeHtml(c)}"> ${escapeHtml(c)}</label>`
    ).join("") || '<span class="no-opts">none</span>';
    srcBox.innerHTML = (srcs.sources || []).map(s =>
      `<label class="check-item"><input type="checkbox" class="src-filter" value="${escapeHtml(s)}"> ${escapeHtml(s)}</label>`
    ).join("") || '<span class="no-opts">none</span>';
  } catch (e) {
    toast("Could not load filter options");
  }
}

function getChecked(cls) {
  return Array.from(document.querySelectorAll("." + cls + ":checked")).map(x => x.value);
}

function applyFilters() {
  currentPage = 0;
  loadBrowse();
  if (browseMode === "files") loadMembers();
  const panel = document.getElementById("filterPanel");
  if (panel) panel.style.display = "none";
  updateFilterLabel();
}

function clearFilters() {
  document.querySelectorAll(".cat-filter, .src-filter").forEach(x => x.checked = false);
  currentPage = 0;
  loadBrowse();
  if (browseMode === "files") loadMembers();
  updateFilterLabel();
}

function updateFilterLabel() {
  const n = getChecked("cat-filter").length + getChecked("src-filter").length;
  const label = document.getElementById("filterToggleLabel");
  if (label) label.textContent = n > 0 ? `Filters (${n})` : "Filters";
}

// ---------- Browse mode: Packs (default) vs All Files ----------
let browseMode = "packs";

function setBrowseMode(mode) {
  browseMode = mode;
  currentPage = 0;
  memberPage = 0;
  clearSelection();
  const ms = document.getElementById("memberSection");
  if (ms) ms.style.display = "none";
  document.getElementById("modePacks")?.classList.toggle("active", mode === "packs");
  document.getElementById("modeFiles")?.classList.toggle("active", mode === "files");
  const title = document.getElementById("browseTitle");
  const search = document.getElementById("bSearch");
  const sortSel = document.getElementById("bSort");
  if (title) title.textContent = mode === "packs" ? "Asset Packs" : "All Files";
  if (search) search.placeholder = mode === "packs" ? "Search packs…" : "Search files and pack contents…";
  if (sortSel) {
    sortSel.innerHTML = mode === "packs"
      ? `<option value="pack_name">Pack name</option><option value="source">Source</option><option value="file_count">File count</option>`
      : `<option value="file_name">Name</option><option value="category">Category</option><option value="source">Source</option><option value="pack_name">Pack</option><option value="file_size">Size</option><option value="date_added">Date added</option>`;
  }
  loadBrowse();
  if (mode === "files") loadMembers();
}

function loadBrowse() {
  if (browseMode === "packs") loadPacks();
  else loadAssets();
}

let browseSeq = 0;

async function loadPacks() {
  const seq = ++browseSeq;
  const srcs = getChecked("src-filter");
  const cats = getChecked("cat-filter");
  const q = document.getElementById("bSearch")?.value || "";
  const sortBy = document.getElementById("bSort")?.value || "pack_name";
  const params = new URLSearchParams();
  if (srcs.length) params.set("source", srcs.join(","));
  if (cats.length) params.set("category", cats.join(","));
  if (q) params.set("search", q);
  params.set("sort_by", sortBy);
  params.set("sort_dir", sortDirState);
  params.set("limit", PAGE_SIZE);
  params.set("offset", currentPage * PAGE_SIZE);
  beginPageLoad("Loading packs…");
  try {
    const data = await api("/api/packs?" + params.toString());
    if (seq !== browseSeq) return;
    renderPacks(data.packs);
    renderPagination(data.total, data.limit, data.offset);
    renderCount(data.total, "packs");
    finishPageLoad();
    trackThumbnails(document.getElementById("bResults"));
  } catch (e) {
    if (seq !== browseSeq) return;
    finishPageLoad();
    const container = document.getElementById("bResults");
    if (container) container.innerHTML =
      `<div class="empty-state"><h2>Could not load packs</h2><p>Is the API server running?</p></div>`;
    toast("Could not load packs. Is the API server running?");
  }
}

function packHue(name) {
  let h = 0;
  for (const c of String(name || "")) h = (h * 31 + c.charCodeAt(0)) % 360;
  return h;
}
function packInitials(name) {
  const words = String(name || "?").replace(/[_\-]+/g, " ").split(/\s+/).filter(Boolean);
  if (words.length === 1) return words[0].slice(0, 3).toUpperCase();
  return words.slice(0, 2).map(w => w[0]).join("").toUpperCase();
}

function packHeroUrl(p) {
  if (p.hero) return API + "/api/file/" + encodeURIComponent(p.hero);
  if (p.hero_zip) return vurl(API + "/api/zip/thumbnail?path=" + encodeURIComponent(p.hero_zip));
  if (p.hero_rar) return vurl(API + "/api/rar/thumbnail?path=" + encodeURIComponent(p.hero_rar));
  if (p.hero_unity) return vurl(API + "/api/unitypackage/thumbnail?path=" + encodeURIComponent(p.hero_unity));
  if (p.hero_audio) return vurl(API + "/api/audio/waveform?path=" + encodeURIComponent(p.hero_audio));
  return "";
}

function renderPacks(packs) {
  const container = document.getElementById("bResults");
  container.innerHTML = "";
  if (!packs || packs.length === 0) {
    container.innerHTML = `<div class="empty-state"><h2>No packs found</h2><p>Try adjusting your search or filters.</p></div>`;
    return;
  }
  for (const p of packs) {
    const card = document.createElement("div");
    const selKey = (p.source || "") + "|" + p.pack_name;
    const isSelected = selectionContext === "packs" && selectedPacks.has(selKey);
    card.className = "pack-tile" + (isSelected ? " selected" : "");
    const heroUrl = packHeroUrl(p);
    const catSummary = Object.entries(p.categories || {})
      .sort((a, b) => b[1] - a[1])
      .slice(0, 3)
      .map(([c, n]) => `${n} ${c}`)
      .join(" • ");
    card.innerHTML = `
      <div class="pack-tile-thumb">
        <div class="thumb-fallback pack-initials" style="background:linear-gradient(135deg,hsl(${packHue(p.pack_name)},35%,24%),hsl(${(packHue(p.pack_name) + 40) % 360},35%,14%))"><span>${escapeHtml(packInitials(p.pack_name))}</span></div>
        ${heroUrl ? `<img class="thumb-img" loading="eager" src="${heroUrl}" alt="${escapeHtml(p.pack_name)}" onerror="this.style.display='none';">` : ""}
        <label class="sel-box" onclick="event.stopPropagation()" title="Select pack">
          <input type="checkbox" class="sel-pack" data-source="${escapeHtml(p.source || "")}" data-pack="${escapeHtml(p.pack_name)}" data-size="${p.total_size || 0}" data-label="${escapeHtml(p.pack_name)}" ${isSelected ? "checked" : ""}>
        </label>
        <span class="format-badge">${p.file_count} files</span>
      </div>
      <div class="pack-tile-body">
        <div class="asset-name">${escapeHtml(p.pack_name || "(no pack)")}</div>
        <div class="asset-meta">${escapeHtml(p.source || "-")} &bull; ${escapeHtml(p.category || "")}</div>
        <div class="asset-info">${catSummary ? `<span>${escapeHtml(catSummary)}</span>` : ""}</div>
      </div>
      <div class="pack-tile-actions">
        <button class="btn small" onclick="event.stopPropagation();openPack('${escapeHtml(p.pack_name).replace(/'/g,"&#39;")}')">Open pack</button>
      </div>
    `;
    card.onclick = () => openPack(p.pack_name);
    container.appendChild(card);
  }
}

function showAllAssets() {
  currentPack = null;
  document.getElementById("packHeader").style.display = "none";
  document.getElementById("browseTitle").textContent = "Asset Packs";
  document.getElementById("bSearch").value = "";
  updateSearchClear();
  loadBrowse();
}

let currentPage = 0;
const PAGE_SIZE = 24;

async function loadAssets() {
  const seq = ++browseSeq;
  const cats = getChecked("cat-filter");
  const srcs = getChecked("src-filter");
  const q = document.getElementById("bSearch")?.value || "";
  const hideNonAssets = document.getElementById("bHideNonAssets")?.checked || false;
  const sortBy = document.getElementById("bSort")?.value || "file_name";
  const params = new URLSearchParams();
  if (cats.length) params.set("category", cats.join(","));
  if (srcs.length) params.set("source", srcs.join(","));
  if (q) params.set("search", q);
  if (currentPack) params.set("pack", currentPack);
  params.set("sort_by", sortBy);
  params.set("sort_dir", sortDirState);
  params.set("limit", PAGE_SIZE);
  params.set("offset", currentPage * PAGE_SIZE);
  beginPageLoad("Loading assets…");
  try {
    const data = await api("/api/assets?" + params.toString());
    if (seq !== browseSeq) return;
    let assets = data.assets;
    if (hideNonAssets) {
      assets = assets.filter(a => a.category !== "other");
    }
    renderAssets(assets);
    renderPagination(data.total, data.limit, data.offset);
    renderCount(data.total);
    finishPageLoad();
    trackThumbnails(document.getElementById("bResults"));
  } catch (e) {
    if (seq !== browseSeq) return;
    finishPageLoad();
    const container = document.getElementById("bResults");
    if (container) container.innerHTML =
      `<div class="empty-state"><h2>Could not load assets</h2><p>Is the API server running?</p></div>`;
    toast("Could not load assets. Is the API server running?");
  }
}

function renderPagination(total, limit, offset) {
  const container = document.getElementById("bPagination");
  if (!container) return;
  const totalPages = Math.ceil(total / limit) || 1;
  const pageNow = Math.floor(offset / limit);
  container.innerHTML = "";

  if (totalPages <= 1) return;

  const prevBtn = document.createElement("button");
  prevBtn.className = "btn secondary small";
  prevBtn.textContent = "← Prev";
  prevBtn.disabled = pageNow === 0;
  prevBtn.onclick = () => { currentPage = Math.max(0, pageNow - 1); loadBrowse(); };
  container.appendChild(prevBtn);

  const pageInfo = document.createElement("span");
  pageInfo.style.fontSize = "0.85rem";
  pageInfo.style.color = "#94a3b8";
  pageInfo.textContent = `Page ${pageNow + 1} of ${totalPages}`;
  container.appendChild(pageInfo);

  const nextBtn = document.createElement("button");
  nextBtn.className = "btn secondary small";
  nextBtn.textContent = "Next →";
  nextBtn.disabled = pageNow >= totalPages - 1;
  nextBtn.onclick = () => { currentPage = Math.min(totalPages - 1, pageNow + 1); loadBrowse(); };
  container.appendChild(nextBtn);
}

function renderCount(total, kind) {
  const el = document.getElementById("bCount");
  if (el) {
    if (kind === "packs") el.textContent = `Showing ${total} packs`;
    else el.textContent = `Showing ${total} total files`;
  }
}

async function loadPack(packName) {
  // pack drill-down handled by the modal now; this filters the Files view
  setBrowseMode("files");
  currentPack = packName;
  document.getElementById("packHeader").style.display = "block";
  document.getElementById("packTitle").textContent = packName;
  document.getElementById("bSearch").value = "";
  updateSearchClear();
  loadAssets();
}

const IMAGE_EXTS = [".png", ".jpg", ".jpeg", ".tga", ".bmp", ".psd", ".tif", ".tiff", ".exr", ".hdr", ".webp", ".gif"];
const AUDIO_EXTS = [".wav", ".mp3", ".ogg", ".flac", ".aiff", ".m4a", ".wma"];
const MODEL_EXTS = [".fbx", ".obj", ".gltf", ".glb"];
const UE_EXTS = [".uasset", ".umap"];
const TEXT_EXTS = [".txt", ".json", ".xml", ".cs", ".shader", ".mat", ".prefab", ".controller",
                   ".anim", ".asset", ".unity", ".meta", ".yaml", ".yml", ".ini", ".csv", ".log", ".php", ".html", ".htm", ".css", ".js"];

function friendly_name(fileName) {
  if (!fileName) return fileName;
  let name = fileName;
  if (name.indexOf(".") !== -1) name = name.substring(0, name.lastIndexOf("."));
  const low = name.toLowerCase();
  const prefixes = ["animation_", "polygon_", "interface_", "texture_", "audio_", "sfx_", "music_", "rigging_", "model_"];
  for (const prefix of prefixes) {
    if (low.startsWith(prefix)) { name = name.substring(prefix.length); break; }
  }
  const suffixes = ["_icon", "_sourcefiles", "_sourcefiles_v3"];
  for (const suffix of suffixes) {
    if (low.endsWith(suffix)) { name = name.substring(0, name.length - suffix.length); break; }
  }
  name = name.replace(/_/g, " ").replace(/-/g, " ").replace(/\s+/g, " ").trim();
  return name || fileName;
}

function escapeHtml(s) {
  return String(s ?? "").replace(/[&<>"']/g, c => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);
}

function renderAssets(assets) {
  const container = document.getElementById("bResults");
  container.innerHTML = "";
  if (!autoRunning) {
    autoModels = 0;
    autoAttempts = 0;
    autoQueue = [];
  }
  if (!assets || assets.length === 0) {
    container.innerHTML = `<div class="empty-state"><h2>No assets found</h2><p>Try adjusting your search or filters.</p></div>`;
    return;
  }
  for (const a of assets) {
    const card = document.createElement("div");
    const isSel = selectionContext === "files" && selectedFiles.has(a.rel_path);
    card.className = "asset-card" + (isSel ? " selected" : "");
    card.onclick = (e) => { if (e.target.tagName === "BUTTON" || e.target.closest(".sel-box")) return; openAsset(a.id); };
    const missing = a.is_missing ? " <span class='missing'>[MISSING]</span>" : "";
    const displayName = a.friendly_name || a.file_name;
    const ext = (a.file_ext || "").toLowerCase();
    const isImage = IMAGE_EXTS.includes(ext);
    const isAudio = AUDIO_EXTS.includes(ext);
    const isModel = MODEL_EXTS.includes(ext);
    const isZip = ext === ".zip";
    const isUnity = ext === ".unitypackage";
    const fmt = ext ? ext.replace(".", "").toUpperCase() : "FILE";
    const is3dZip = isZip && ["3d", "animation", "fx"].includes(a.category);
    // Vegetation gets a textured render instead of the broken opaque-clay leaf
    // cards, and no clay hover preview.
    const veg3d = is3dZip && isVegetation(a.file_name || a.rel_path);
    const can3d = is3dZip;
    const canHover = is3dZip && !veg3d;
    const posterKey = "zipcard::" + a.rel_path;
    if (can3d) {
      card.dataset.zip3d = a.rel_path;
      if (canHover) card.classList.add("has-hover");
    }

    // Fallback icon layer (always present, sits behind the image)
    let icon = "📄";
    if (isImage) icon = "🖼";
    else if (isAudio) icon = "🔊";
    else if (isModel) icon = "🧊";
    else if (isZip) icon = "📦";
    else if (isUnity) icon = "📦";
    else if (a.category === "animation") icon = "🎞";
    else if (a.category === "interface") icon = "🖥";
    else if (a.category === "3d") icon = "🧊";

    // What image to show on top: dig into the asset when we can.
    let imgSrc = "";
    const aExt = (a.file_ext || "").toLowerCase();
    if (isImage) {
      imgSrc = API + "/api/file/" + encodeURIComponent(a.rel_path);
    } else if (aExt === ".zip") {
      imgSrc = vurl(API + "/api/zip/thumbnail?path=" + encodeURIComponent(a.rel_path));
    } else if (aExt === ".rar") {
      imgSrc = vurl(API + "/api/rar/thumbnail?path=" + encodeURIComponent(a.rel_path));
    } else if (aExt === ".unitypackage") {
      imgSrc = vurl(API + "/api/unitypackage/thumbnail?path=" + encodeURIComponent(a.rel_path));
    } else if (AUDIO_EXTS.includes(aExt)) {
      imgSrc = vurl(API + "/api/audio/waveform?path=" + encodeURIComponent(a.rel_path));
    } else if (a.preview_path) {
      imgSrc = API + "/api/file/" + encodeURIComponent(a.preview_path);
    }

    // Build thumb markup WITHOUT injecting HTML through onerror (avoids stray text)
    const thumbHtml = `
      <div class="thumb-fallback"><span>${icon}</span></div>
      ${imgSrc ? `<img class="thumb-img" loading="eager" src="${imgSrc}" alt="${escapeHtml(displayName)}" onerror="this.style.display='none';">` : ""}
      ${can3d ? posterHtml(posterKey) + (canHover ? '<span class="hover-hint">▶ 3D</span>' : "") : ""}
      <span class="format-badge">${fmt}</span>
    `;

    const packLink = a.pack_name
      ? `<span class="pack-link" onclick="event.stopPropagation();loadPack('${escapeHtml(a.pack_name)}')">${escapeHtml(a.pack_name)}</span>`
      : escapeHtml(a.pack_name || "-");

    card.title = a.file_name;
    card.innerHTML = `
      <div class="asset-thumb">
        ${thumbHtml}
        <label class="sel-box" onclick="event.stopPropagation()" title="Select file">
          <input type="checkbox" class="sel-file" data-rel="${escapeHtml(a.rel_path)}" data-size="${a.file_size || 0}" data-name="${escapeHtml(a.file_name)}" ${isSel ? "checked" : ""}>
        </label>
      </div>
      <div class="asset-body">
        <div class="asset-name">${escapeHtml(displayName)}${missing}</div>
        <div class="asset-meta">
          <span class="fmt-chip">${fmt}</span> ${escapeHtml(a.category)} &bull; ${escapeHtml(a.source || "-")}
        </div>
        <div class="asset-info">
          <span>${formatBytes(a.file_size)}</span>
          <span title="${escapeHtml(a.pack_name || "")}">${escapeHtml(a.pack_name || "-")}</span>
        </div>
      </div>
      <div class="asset-actions">
        <button class="btn small" onclick="event.stopPropagation();openAsset(${a.id})">Open</button>
        <button class="btn small secondary" onclick="event.stopPropagation();copyPrompt(${a.id})">Prompt</button>
      </div>
    `;
    container.appendChild(card);
  }
  autoRenderZipThumbs();
}

function debounce(fn, ms) {
  let t;
  return (...args) => { clearTimeout(t); t = setTimeout(() => fn(...args), ms); };
}

// ---------- Deep search inside packs ----------
let memberPage = 0;
const MEMBER_PAGE_SIZE = 48;
let memberQuery = "";
let memberIndexTimer = null;
let memberSeq = 0;
const memberCache = new Map();
let indexInfo = { indexed_members: 0, indexed_archives: 0, available_archives: 0, running: false, done: 0, total: 0, members: 0 };

const MEMBER_CAT_MAP = {
  "3d": ["3d", "animation", "unreal"],
  "animation": ["animation", "3d"],
  "texture": ["texture"],
  "fx": ["fx"],
  "audio": ["audio"],
  "sfx": ["audio"],
  "music": ["audio"],
  "interface": ["texture", "text"],
  "rigging": ["3d", "animation"],
  "document": ["text"],
  "archive": ["archive"],
  "other": ["other"],
};

function memberCategoryFilter() {
  const out = new Set();
  for (const c of getChecked("cat-filter")) {
    for (const v of (MEMBER_CAT_MAP[c] || [])) out.add(v);
  }
  return Array.from(out);
}

function memberIcon(ext) {
  if (IMAGE_EXTS.includes(ext)) return "🖼";
  if (AUDIO_EXTS.includes(ext)) return "🔊";
  if (MODEL_EXTS.includes(ext)) return "🧊";
  if (UE_EXTS.includes(ext)) return "🎮";
  if (ext === ".unitypackage") return "🧩";
  if (ext === ".tsx" || ext === ".tmx") return "🗺";
  if (ext === ".zip" || ext === ".rar") return "📦";
  return "📄";
}

async function loadMembers() {
  const section = document.getElementById("memberSection");
  if (!section) return;
  const q = (document.getElementById("bSearch")?.value || "").trim();
  if (browseMode !== "files" || q.length < 2) {
    section.style.display = "none";
    busySet("members", false);
    if (memberIndexTimer) { clearTimeout(memberIndexTimer); memberIndexTimer = null; }
    return;
  }
  const seq = ++memberSeq;
  section.style.display = "block";
  busySet("members", true, "indeterminate", 0, "Searching inside packs…");
  const memberPag = document.getElementById("memberPagination");
  if (memberPag) memberPag.classList.add("is-loading");
  if (q !== memberQuery) {
    memberQuery = q;
    memberPage = 0;
  }
  const res = document.getElementById("memberResults");
  const countEl = document.getElementById("memberCount");
  const hint = document.getElementById("memberHint");
  const btn = document.getElementById("memberIndexBtn");
  res.innerHTML = `<div class="member-loading">Searching inside packs…</div>`;
  countEl.textContent = "";
  try {
    const params = new URLSearchParams();
    params.set("search", q);
    const srcs = getChecked("src-filter");
    if (srcs.length) params.set("source", srcs.join(","));
    const cats = memberCategoryFilter();
    if (cats.length) params.set("category", cats.join(","));
    params.set("limit", MEMBER_PAGE_SIZE);
    params.set("offset", memberPage * MEMBER_PAGE_SIZE);
    const [data, status] = await Promise.all([
      api("/api/members?" + params.toString()),
      api("/api/index/status").catch(() => null),
    ]);
    if (seq !== memberSeq) return;
    if (status) indexInfo = status;
    if (indexInfo.running) {
      hint.textContent = `Indexing… ${indexInfo.done.toLocaleString()} / ${indexInfo.total.toLocaleString()} packs`;
      btn.style.display = "none";
    } else if (!indexInfo.indexed_members) {
      hint.textContent = "Pack contents aren't indexed yet.";
      btn.style.display = "inline-block";
    } else {
      hint.textContent = `${indexInfo.indexed_members.toLocaleString()} files indexed from ${indexInfo.indexed_archives.toLocaleString()} packs`;
      btn.style.display = "none";
    }
    countEl.textContent = `${(data.total || 0).toLocaleString()} matches`;
    if (!data.members || !data.members.length) {
      res.innerHTML = indexInfo.indexed_members
        ? `<div class="member-loading">No matches inside packs.</div>`
        : `<div class="member-loading">Pack contents aren't indexed yet. Use “Index pack contents” to search for trees, cars, characters, etc.</div>`;
    } else {
      renderMembers(data.members);
    }
    renderMemberPagination(data.total || 0, data.limit || MEMBER_PAGE_SIZE, data.offset || 0);
    busySet("members", false);
    if (memberPag) memberPag.classList.remove("is-loading");
    if (memberIndexTimer) { clearTimeout(memberIndexTimer); memberIndexTimer = null; }
    if (indexInfo.running) memberIndexTimer = setTimeout(loadMembers, 5000);
  } catch (e) {
    res.innerHTML = `<div class="member-loading">Could not search inside packs.</div>`;
    busySet("members", false);
    if (memberPag) memberPag.classList.remove("is-loading");
    console.error(e);
  }
}

function renderMembers(members) {
  const container = document.getElementById("memberResults");
  if (!container) return;
  memberCache.clear();
  container.innerHTML = "";
  for (const m of members) {
    memberCache.set(m.id, m);
    const ext = (m.member_ext || "").toLowerCase();
    const base = (m.member_name || "").split("/").pop();
    const display = m.friendly_name || friendly_name(base);
    const kind = fileKindLabel(base, ext);
    const fmt = ext ? ext.replace(".", "").toUpperCase() : "FILE";
    const isImage = IMAGE_EXTS.includes(ext);
    const isAudio = AUDIO_EXTS.includes(ext);
    const isModel = MODEL_EXTS.includes(ext);
    const isUE = UE_EXTS.includes(ext);
    const isTsx = ext === ".tsx" || ext === ".tmx";
    const isRar = (m.archive_kind || "zip") === "rar";
    const fileBase = isRar ? "/api/rar/member" : "/api/zip/file";
    const memberUrl = API + fileBase + "?path=" + encodeURIComponent(m.archive_rel) +
      "&member=" + encodeURIComponent(m.member_name);
    const posterKey = "member::" + m.id;
    let thumb = "";
    if (isImage && !isRar) {
      const src = vurl(memberUrl + "&thumb=1");
      thumb = `<img class="thumb-img" loading="lazy" src="${src}" alt="${escapeHtml(display)}" onerror="this.remove();">`;
    } else if (isAudio && !isRar) {
      const src = vurl(memberUrl + "&wave=1");
      thumb = `<img class="thumb-img" loading="lazy" src="${src}" alt="" onerror="this.remove();">`;
    } else if (isTsx && !isRar) {
      const src = vurl(memberUrl + "&thumb=1");
      thumb = `<img class="thumb-img" loading="lazy" src="${src}" alt="${escapeHtml(display)}" onerror="this.remove();">`;
    } else if (isUE) {
      thumb = `<img class="thumb-img uasset-img" alt="" style="display:none">`;
    }
    const hover = isModel && !isVegetation(m.member_name);
    const dataAttrs = isUE
      ? ` data-uasset="1" data-archive-kind="${escapeHtml(m.archive_kind || "zip")}" data-zip="${escapeHtml(m.archive_rel)}" data-member="${escapeHtml(m.member_name)}"`
      : "";
    const hoverAttrs = hover
      ? ` data-model-url="${escapeHtml(memberUrl)}" data-poster-key="${escapeHtml(posterKey)}" data-ext="${ext}" data-name="${escapeHtml(base)}" data-model-size="${m.member_size || 0}"`
      : "";
    const selected = selectionContext === "members" && selectedMembers.has(m.id);
    const card = document.createElement("div");
    card.className = "asset-card member-card" + (selected ? " selected" : "") + (hover ? " has-hover" : "");
    card.dataset.memberId = m.id;
    if (dataAttrs) {
      card.setAttribute("data-uasset", "1");
      card.setAttribute("data-archive-kind", m.archive_kind || "zip");
      card.setAttribute("data-zip", m.archive_rel);
      card.setAttribute("data-member", m.member_name);
    }
    if (hover) {
      card.setAttribute("data-model-url", memberUrl);
      card.setAttribute("data-poster-key", posterKey);
      card.setAttribute("data-ext", ext);
      card.setAttribute("data-name", base);
      card.setAttribute("data-model-size", String(m.member_size || 0));
    }
    card.title = m.member_name;
    card.onclick = () => previewMemberById(m.id);
    card.innerHTML = `
      <div class="asset-thumb">
        <div class="thumb-fallback"><span>${memberIcon(ext)}</span></div>
        ${thumb}
        ${hover ? posterHtml(posterKey) + '<span class="hover-hint">▶ hover</span>' : ""}
        <label class="sel-box" onclick="event.stopPropagation()" title="Select file">
          <input type="checkbox" class="sel-member" data-id="${m.id}" data-kind="${escapeHtml(m.archive_kind || "zip")}" data-archive="${escapeHtml(m.archive_rel)}" data-member="${escapeHtml(m.member_name)}" data-size="${m.member_size || 0}" data-name="${escapeHtml(display)}" ${selected ? "checked" : ""}>
        </label>
        <span class="format-badge">${fmt}</span>
      </div>
      <div class="asset-body">
        <div class="asset-name">${escapeHtml(display)}</div>
        <div class="asset-meta"><span class="fmt-chip">${fmt}</span> ${escapeHtml(kind)}</div>
        <div class="asset-info">
          <span>${formatBytes(m.member_size)}</span>
          <span title="${escapeHtml(m.pack_name || "")}">${escapeHtml(m.pack_name || "-")}</span>
        </div>
        <div class="asset-info member-archive" title="${escapeHtml(m.archive_rel)}">${escapeHtml((m.archive_rel || "").split("/").pop())}</div>
      </div>
      <div class="asset-actions">
        <button class="btn small" onclick="event.stopPropagation();previewMemberById(${m.id})">Open</button>
        ${m.pack_name ? `<button class="btn small secondary" onclick="event.stopPropagation();openMemberPack(${m.id})">Pack</button>` : ""}
      </div>
    `;
    container.appendChild(card);
  }
  observeUAssetThumbs();
}

function renderMemberPagination(total, limit, offset) {
  const container = document.getElementById("memberPagination");
  if (!container) return;
  container.innerHTML = "";
  const pages = Math.ceil(total / limit) || 1;
  const now = Math.floor(offset / limit);
  if (pages <= 1) return;
  const prev = document.createElement("button");
  prev.className = "btn secondary small";
  prev.textContent = "← Prev";
  prev.disabled = now === 0;
  prev.onclick = () => { memberPage = Math.max(0, now - 1); loadMembers(); };
  container.appendChild(prev);
  const info = document.createElement("span");
  info.className = "member-page-info";
  info.textContent = `Page ${now + 1} of ${pages}`;
  container.appendChild(info);
  const next = document.createElement("button");
  next.className = "btn secondary small";
  next.textContent = "Next →";
  next.disabled = now >= pages - 1;
  next.onclick = () => { memberPage = Math.min(pages - 1, now + 1); loadMembers(); };
  container.appendChild(next);
}

function previewMemberById(id) {
  const m = memberCache.get(id);
  if (!m) return;
  document.getElementById("assetModal").style.display = "block";
  resetModalBack();
  currentPackName = m.pack_name || null;
  if (m.pack_name) pushModalBack(() => openPack(m.pack_name, true), "Pack");
  openArchiveFile(m.member_name, encodeURIComponent(m.archive_rel), m.member_ext || "", m.archive_kind || "zip");
}

function openMemberPack(id) {
  const m = memberCache.get(id);
  if (m && m.pack_name) openPack(m.pack_name);
}

async function loadIndexStatus() {
  try {
    const s = await api("/api/index/status");
    indexInfo = s;
    updateIndexUI(s);
    if (s.running) pollIndexStatus();
  } catch (e) { /* ignore */ }
}

async function startArchiveIndex() {
  try {
    const r = await api("/api/index/archives", { method: "POST" });
    indexInfo = r.status || indexInfo;
    toast(r.started ? "Indexing pack contents… this can take a few minutes." : "Pack indexing is already running.");
    updateIndexUI(indexInfo);
    pollIndexStatus();
  } catch (e) {
    toast("Could not start pack indexing");
    console.error(e);
  }
}

async function pollIndexStatus() {
  try {
    const s = await api("/api/index/status");
    indexInfo = s;
    updateIndexUI(s);
    if (s.running) {
      setTimeout(pollIndexStatus, 2500);
    } else {
      toast(`Pack index complete: ${s.indexed_members.toLocaleString()} files from ${s.indexed_archives.toLocaleString()} packs`);
      loadMembers();
    }
  } catch (e) { /* ignore */ }
}

function updateIndexUI(s) {
  const prog = document.getElementById("indexProgress");
  const bar = document.getElementById("indexBar");
  const status = document.getElementById("indexStatus");
  if (prog) prog.style.display = (s.running || (s.total || 0) > 0) ? "block" : "none";
  const pct = s.total ? Math.round((s.done / s.total) * 100) : 0;
  if (bar) bar.style.width = pct + "%";
  if (status) {
    status.textContent = s.running
      ? `Indexing ${s.done.toLocaleString()} / ${s.total.toLocaleString()} packs · ${s.members.toLocaleString()} files found`
      : `Indexed ${(s.indexed_members || 0).toLocaleString()} files from ${(s.indexed_archives || 0).toLocaleString()} packs`;
  }
}
function updateSearchClear() {
  const s = document.getElementById("bSearch");
  const b = document.getElementById("bSearchClear");
  if (b) b.hidden = !s || !s.value;
}

function clearSearchInput() {
  const s = document.getElementById("bSearch");
  if (!s) return;
  s.value = "";
  updateSearchClear();
  s.focus();
  currentPage = 0;
  loadBrowse();
  loadMembers();
}

document.addEventListener("DOMContentLoaded", () => {
  const s = document.getElementById("bSearch");
  const clear = document.getElementById("bSearchClear");
  if (s) {
    const doSearch = debounce(() => { currentPage = 0; loadBrowse(); loadMembers(); }, 300);
    s.addEventListener("input", () => { updateSearchClear(); doSearch(); });
    s.addEventListener("keydown", (e) => {
      if (e.key === "Escape" && s.value) { e.preventDefault(); clearSearchInput(); }
    });
    updateSearchClear();
  }
  if (clear) clear.addEventListener("click", clearSearchInput);
  const so = document.getElementById("bSort");
  if (so) so.addEventListener("change", () => { currentPage = 0; loadBrowse(); loadMembers(); });
});

// ---------- Scan View ----------

function buildScanView() {
  const el = document.createElement("div");
  el.id = "scan";
  el.className = "view";
  el.innerHTML = `
    <div class="card">
      <h2>DEX Scan</h2>
      <p>Scans the USB assets folder and indexes all files. Re-scans only write changed files. Safe to run anytime.</p>
      <button class="btn" onclick="runScan()">DEX Scan</button>
      <div id="scanProgress" style="margin-top:1rem; display:none;">
        <div style="background:#1e293b;height:8px;border-radius:4px;overflow:hidden;">
          <div id="scanBar" style="background:var(--accent);height:100%;width:0%"></div>
        </div>
        <div id="scanStatus" style="color:var(--muted);font-size:0.85rem;margin-top:0.5rem;">Ready.</div>
      </div>
      <div id="scanResult" class="scan-result" style="display:none;"></div>
    </div>

    <div class="card" style="margin-top:1rem;">
      <h2>Pack Contents Index</h2>
      <p>Index the file names inside every pack so searches like “tree”, “car” or “character” find the actual assets inside them.</p>
      <button class="btn" onclick="startArchiveIndex()">Index pack contents</button>
      <div id="indexProgress" style="margin-top:1rem; display:none;">
        <div style="background:#1e293b;height:8px;border-radius:4px;overflow:hidden;">
          <div id="indexBar" style="background:var(--accent);height:100%;width:0%"></div>
        </div>
        <div id="indexStatus" style="color:var(--muted);font-size:0.85rem;margin-top:0.5rem;">—</div>
      </div>
    </div>
  `;
  return el;
}

let scanPollTimer = null;

function scanSetIndeterminate(on) {
  const bar = document.getElementById("scanBar");
  if (!bar) return;
  bar.classList.toggle("scan-bar-indeterminate", Boolean(on));
  if (on) bar.style.width = "30%";
}

function scanRenderResults(result) {
  const res = document.getElementById("scanResult");
  if (!res || !result) return;
  res.innerHTML = `
    <h3 style="margin-top:0">Scan Results</h3>
    <div class="scan-stats">
      <div class="stat">Files found: <b>${result.files_found}</b></div>
      <div class="stat">New: <b>${result.files_new}</b></div>
      <div class="stat">Updated: <b>${result.files_updated}</b></div>
      <div class="stat">Recategorized: <b>${result.files_recategorized || 0}</b></div>
      <div class="stat">Removed: <b>${result.files_removed}</b></div>
      <div class="stat">Status: <b>${result.status}</b></div>
    </div>
  `;
  res.style.display = "block";
}

function scanRenderProgress(progress) {
  const bar = document.getElementById("scanBar");
  const status = document.getElementById("scanStatus");
  if (!bar || !status) return;
  const phase = progress.phase || "idle";
  const seen = Number(progress.files_seen || 0);
  const processed = Number(progress.processed || 0);
  const total = Number(progress.total || 0);
  const elapsed = Number(progress.elapsed_seconds || 0);
  if (progress.running) {
    if (phase === "walking" || phase === "starting" || !total) {
      scanSetIndeterminate(true);
      status.textContent = `Scanning the USB tree… ${seen.toLocaleString()} files seen · ${elapsed}s`;
      return;
    }
    scanSetIndeterminate(false);
    const pct = total ? Math.min(99, Math.max(1, Math.round((processed / total) * 100))) : 50;
    bar.style.width = pct + "%";
    const verb = phase === "writing" ? "Writing index" :
      phase === "reading-index" ? "Reading index" : "Indexing";
    status.textContent =
      `${verb}… ${processed.toLocaleString()}/${total.toLocaleString()} files · ` +
      `${Number(progress.files_new || 0).toLocaleString()} new · ` +
      `${Number(progress.files_updated || 0).toLocaleString()} updated · ` +
      `${Number(progress.files_recategorized || 0).toLocaleString()} recategorized · ${elapsed}s`;
    return;
  }
  scanSetIndeterminate(false);
  if (phase === "done" && progress.result) {
    bar.style.width = "100%";
    status.textContent = `Scan complete in ${elapsed}s · ${Number(progress.result.files_found).toLocaleString()} files indexed`;
    scanRenderResults(progress.result);
    toast("DEX scan complete");
    loadFilterOptions();
  } else if (phase === "error") {
    bar.style.width = "0%";
    status.textContent = "Scan failed: " + (progress.error || "unknown error");
    toast("Scan error: " + (progress.error || "unknown error"));
  }
}

async function pollScanProgress() {
  if (scanPollTimer) {
    clearTimeout(scanPollTimer);
    scanPollTimer = null;
  }
  try {
    const data = await api("/api/scan/progress");
    const progress = data.progress || {};
    scanRenderProgress(progress);
    if (progress.running) {
      scanPollTimer = setTimeout(pollScanProgress, 600);
    }
  } catch (e) {
    const status = document.getElementById("scanStatus");
    if (status) status.textContent = "Scan status unavailable: " + e.message;
    scanPollTimer = setTimeout(pollScanProgress, 2000);
  }
}

async function runScan() {
  const prog = document.getElementById("scanProgress");
  const res = document.getElementById("scanResult");
  const bar = document.getElementById("scanBar");
  const status = document.getElementById("scanStatus");
  prog.style.display = "block";
  res.style.display = "none";
  bar.style.width = "0%";
  status.textContent = "Starting scan…";
  try {
    await api("/api/scan/start", { method: "POST" });
  } catch (e) {
    if (!String(e.message).includes("409")) {
      status.textContent = "Scan failed: " + e.message;
      toast("Scan error: " + e.message);
      return;
    }
    // 409: another scan is already running; attach to its progress.
  }
  pollScanProgress();
}

async function loadScanStatus() {
  try {
    const data = await api("/api/scan/progress");
    const progress = data.progress || {};
    const res = document.getElementById("scanResult");
    const prog = document.getElementById("scanProgress");
    if (progress.running) {
      prog.style.display = "block";
      scanRenderProgress(progress);
      pollScanProgress();
      return;
    }
    prog.style.display = "none";
    const last = data.last_scan;
    if (last) {
      res.innerHTML = `
        <h3 style="margin-top:0">Last Scan</h3>
        <div class="scan-stats">
          <div class="stat">Date: <b>${last.scan_date}</b></div>
          <div class="stat">Found: <b>${last.files_found}</b></div>
          <div class="stat">New: <b>${last.files_new}</b></div>
          <div class="stat">Updated: <b>${last.files_updated}</b></div>
          <div class="stat">Removed: <b>${last.files_removed}</b></div>
        </div>
      `;
      res.style.display = "block";
    }
  } catch (e) {}
}

// ---------- Add Asset View ----------

function buildAddView() {
  const el = document.createElement("div");
  el.id = "add";
  el.className = "view";
  el.innerHTML = `
    <div class="card">
      <h2>Add Asset Manually</h2>
      <p>Add an asset that already exists on this USB. Fields marked * are required.</p>
      <form id="addForm">
        <div class="field-group">
          <label>Relative path on USB *</label>
          <input type="text" id="aRelPath" placeholder="e.g. Assets/Synty/MyPack/models/door.fbx" required>
        </div>
        <div class="field-group">
          <label>Category</label>
          <select id="aCategory"><option value="">Auto-detect</option></select>
        </div>
        <div class="field-group">
          <label>Source</label>
          <input type="text" id="aSource" placeholder="e.g. Synty">
        </div>
        <div class="field-group">
          <label>Pack name</label>
          <input type="text" id="aPack" placeholder="e.g. POLYGON - Dungeon Pack">
        </div>
        <div class="field-group">
          <label>License</label>
          <input type="text" id="aLicense">
        </div>
        <div class="field-group">
          <label>Tags (comma-separated)</label>
          <input type="text" id="aTags">
        </div>
        <div class="field-group">
          <label>Engine</label>
          <input type="text" id="aEngine" placeholder="e.g. Unity">
        </div>
        <div class="field-group">
          <label>Notes</label>
          <textarea id="aNotes" rows="3"></textarea>
        </div>
        <div class="field-group">
          <label>Custom Fields</label>
          <div id="aCustomFields"></div>
          <button type="button" class="btn secondary small" onclick="addCustomField()">+ Add Field</button>
        </div>
        <button type="button" class="btn" onclick="submitAdd()" style="margin-top:1rem;">Add Asset</button>
      </form>
      <div id="addResult" style="margin-top:1rem;"></div>
    </div>
  `;
  return el;
}

let customFieldCount = 0;
function addCustomField() {
  const container = document.getElementById("aCustomFields");
  const div = document.createElement("div");
  div.className = "field-group";
  div.style.display = "flex";
  div.style.gap = "0.5rem";
  div.innerHTML = `
    <input type="text" placeholder="Field name" style="flex:1">
    <input type="text" placeholder="Value" style="flex:1">
    <button type="button" class="btn danger small" onclick="this.closest('.field-group').remove()">-</button>
  `;
  container.appendChild(div);
}

async function submitAdd() {
  const rel = document.getElementById("aRelPath").value.trim();
  const custom = {};
  document.querySelectorAll("#aCustomFields .field-group").forEach(d => {
    const inputs = d.querySelectorAll("input");
    if (inputs[0].value.trim()) custom[inputs[0].value.trim()] = inputs[1].value.trim();
  });
  const payload = {
    rel_path: rel,
    category: document.getElementById("aCategory").value,
    source: document.getElementById("aSource").value,
    pack_name: document.getElementById("aPack").value,
    license: document.getElementById("aLicense").value,
    tags: document.getElementById("aTags").value,
    notes: document.getElementById("aNotes").value,
    engine: document.getElementById("aEngine").value,
    custom_fields: custom,
  };
  try {
    const data = await api("/api/assets/manual", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify(payload),
    });
    document.getElementById("addResult").innerHTML = `<p style='color:var(--accent)'>Added asset id ${data.id}: ${data.asset.file_name}</p>`;
    toast("Asset added");
  } catch (e) {
    document.getElementById("addResult").innerHTML = `<p style='color:var(--danger)'>Error: ${e.message}</p>`;
  }
}

// ---------- AI Toolkit View ----------

function buildAiView() {
  const el = document.createElement("div");
  el.id = "ai";
  el.className = "view";
  el.innerHTML = `
    <div class="card">
      <h2>AI Toolkit</h2>
      <p>Connect your AI assistant to the DEX via REST API, CLI, or MCP.</p>

      <div class="ai-section">
        <h3>Connection</h3>
        <div class="ai-base-row">
          <label for="aiBaseSelect">Base URL</label>
          <select id="aiBaseSelect" class="compact-select"></select>
          <button class="btn small" onclick="testAiConnection()">Test connection</button>
          <span id="aiTestResult" class="ai-test"></span>
        </div>
        <div id="aiHostHint" class="ai-hint"></div>
      </div>

      <div class="ai-section">
        <h3>REST API</h3>
        <div class="code-block" id="aiRest1"></div>
        <div class="code-block" id="aiRest2"></div>
        <div class="code-block" id="aiRest3"></div>
        <div class="code-block" id="aiRest4"></div>
        <div class="ai-actions">
          <button class="btn small" onclick="copyAiBase()">Copy Base URL</button>
          <button class="btn small secondary" onclick="copyElement('aiInstructions')">Copy AI Instructions</button>
        </div>
        <pre id="aiInstructions" class="ai-instructions"></pre>
      </div>

      <div class="ai-section">
        <h3>CLI</h3>
        <p class="ai-hint">On the DEX PC, from the USB root:</p>
        <div class="code-block" id="aiCliLocal"></div>
        <p class="ai-hint">From another PC (download the remote CLI and set <code>DEX_API_URL</code>):</p>
        <div class="code-block" id="aiCliRemote"></div>
        <a class="btn small secondary" href="/api/ai/cli.py">Download remote CLI</a>
      </div>

      <div class="ai-section">
        <h3>MCP Server</h3>
        <p class="ai-hint">This DEX is already an MCP server. Remote AI clients connect to the URL below — no Python install or downloaded script on the AI PC.</p>
        <div class="code-block" id="aiMcpUrl"></div>
        <div id="aiMcpHint" class="ai-hint"></div>
        <div class="ai-actions">
          <button class="btn small" onclick="copyElement('aiMcpUrl')">Copy MCP URL</button>
          <button class="btn small" onclick="showMcpConfig()">Show client configs</button>
          <a class="btn small secondary" href="/api/ai/mcp_server.py">Download stdio fallback</a>
        </div>
        <div class="code-block">Tools: dex_search, dex_search_members, dex_get_asset, dex_download_url, dex_list_categories, dex_list_sources, dex_scan, dex_generate_prompt</div>
        <div id="mcpConfig" style="display:none;margin-top:0.5rem;"></div>
      </div>

      <div class="ai-section">
        <h3>Click to Prompt</h3>
        <p>Select an asset below to generate a placement prompt for your AI.</p>
        <input type="text" id="aiAssetId" placeholder="Asset ID">
        <select id="aiProject"><option value="unity">Unity</option><option value="unreal">Unreal</option><option value="godot">Godot</option></select>
        <button class="btn" onclick="generatePrompt()">Generate Prompt</button>
        <div id="aiPrompt" class="prompt-output"></div>
        <button class="btn small" onclick="copyPromptText()" style="margin-top:0.5rem;">Copy Prompt</button>
      </div>
    </div>
  `;
  return el;
}

let aiBase = "";
let aiNet = null;

async function loadAiInfo() {
  try {
    const net = await api("/api/network");
    aiNet = net;
    const isLoopback = ["localhost", "127.0.0.1", "::1"].includes(location.hostname);
    const candidates = [];
    const add = (label, url) => {
      if (url && !candidates.some(c => c.url === url)) candidates.push({ label, url });
    };
    if (location.protocol === "http:" || location.protocol === "https:") {
      add(isLoopback ? "This PC (localhost)" : "This page", location.origin);
    }
    for (const u of (net.network_urls || [])) {
      const isHost = net.hostname && u.includes(net.hostname);
      add(isHost ? "Hostname" : "Network (IP)", u);
    }
    if (net.hostname_url) add("Hostname", net.hostname_url);
    add("Localhost (DEX PC only)", net.local_url);

    // If the page is opened on localhost, default AI clients to the LAN address,
    // otherwise they would try to reach their own machine.
    const preferred = (!isLoopback && (location.protocol === "http:" || location.protocol === "https:"))
      ? location.origin
      : ((net.lan_ips || [])[0]
        ? `http://${net.lan_ips[0]}:${net.port}`
        : (((net.network_urls || [])[0]) || net.local_url));
    aiBase = (candidates.find(c => c.url === preferred) || candidates[0] || {}).url || "http://127.0.0.1:8765";

    const sel = document.getElementById("aiBaseSelect");
    if (sel) {
      sel.innerHTML = candidates.map(c =>
        `<option value="${escapeHtml(c.url)}" ${c.url === aiBase ? "selected" : ""}>${escapeHtml(c.label)} — ${escapeHtml(c.url)}</option>`
      ).join("");
      sel.onchange = () => { aiBase = sel.value; renderAiExamples(); };
    }
    const hint = document.getElementById("aiHostHint");
    if (hint) {
      hint.textContent = `Host: ${net.hostname || "unknown"} · LAN: ${(net.lan_ips || []).join(", ") || "not detected"} · Port ${net.port}` +
        (isLoopback ? " · Viewing on localhost; AI clients should use the selected LAN URL." : "");
    }
    renderAiExamples();
  } catch (e) {
    aiNet = null;
    aiBase = (location.protocol === "http:" || location.protocol === "https:")
      ? location.origin : "http://127.0.0.1:8765";
    renderAiExamples();
  }
}

function buildAiInstructions(base) {
  const b = base.replace(/\/+$/, "");
  return `You are connected to Cinti DEX at ${b}.
Use plain HTTP requests (no authentication). Useful endpoints:

  GET  ${b}/api/assets?search=<term>&category=<category>&source=<source>&limit=50
  GET  ${b}/api/members?search=<term>&limit=50      # files INSIDE packs (trees, cars, characters)
  GET  ${b}/api/assets/<id>
  GET  ${b}/api/categories
  GET  ${b}/api/sources
  GET  ${b}/api/prompt/<id>?project_type=unity
  POST ${b}/api/scan
  GET  ${b}/api/file/<rel_path>

All rel_path values are relative to the USB asset root.
Do NOT use 127.0.0.1 unless you are running on the DEX host itself.

Examples:
  "Find all tree assets"  -> GET ${b}/api/members?search=tree&limit=100
  "Find sci-fi textures"  -> GET ${b}/api/assets?search=sci-fi&category=texture&limit=50
  "Place asset #42"       -> GET ${b}/api/prompt/42?project_type=unity`;
}

function renderAiExamples() {
  const b = (aiBase || "http://127.0.0.1:8765").replace(/\/+$/, "");
  const usb = (aiNet && aiNet.usb_root) || "G:\\";
  const set = (id, text) => { const e = document.getElementById(id); if (e) e.textContent = text; };
  set("aiMcpUrl", `${b}/mcp`);
  const mcpHint = document.getElementById("aiMcpHint");
  if (mcpHint) {
    mcpHint.textContent = (aiNet && aiNet.mcp_remote === false)
      ? "MCP HTTP is unavailable on the DEX host. Install the mcp package on the DEX PC, then reload this page."
      : "Streamable HTTP MCP endpoint. Use this URL in OpenCode, Cursor, Claude, or any client that supports remote MCP servers.";
  }
  set("aiRest1", `GET  ${b}/api/assets?search=tree&limit=50`);
  set("aiRest2", `GET  ${b}/api/members?search=tree&limit=50   # files INSIDE packs`);
  set("aiRest3", `GET  ${b}/api/assets/42`);
  set("aiRest4", `POST ${b}/api/scan`);
  set("aiCliLocal", `# Run from ${usb}\npython DEX/server/cli.py list --search tree\npython DEX/server/cli.py members --search tree\npython DEX/server/cli.py prompt 42 --project unity`);
  set("aiCliRemote", `# PowerShell\n$env:DEX_API_URL="${b}"\npython cli.py list --search tree\npython cli.py members --search tree\n\n# Windows CMD\nset DEX_API_URL=${b}\npython cli.py list --search tree`);
  set("aiInstructions", buildAiInstructions(b));
}

async function testAiConnection() {
  const el = document.getElementById("aiTestResult");
  if (!el) return;
  el.textContent = "Testing…";
  el.className = "ai-test";
  const base = (aiBase || "").replace(/\/+$/, "");
  try {
    const t = performance.now();
    const r = await fetch(base + "/health", { cache: "no-store" });
    if (!r.ok) throw new Error("HTTP " + r.status);
    const j = await r.json();
    el.textContent = `✓ Connected in ${Math.round(performance.now() - t)} ms · USB ${j.usb_root}`;
    el.classList.add("ok");
  } catch (e) {
    el.textContent = `✗ Could not reach ${base}`;
    el.classList.add("bad");
  }
}

function copyAiBase() {
  copyToClipboard(aiBase).then(ok => toast(ok ? "Base URL copied" : "Could not copy URL"));
}

function copyElement(id) {
  const el = document.getElementById(id);
  const text = el ? el.textContent : "";
  copyToClipboard(text).then(ok => toast(ok ? "Copied" : "Could not copy"));
}

function showMcpConfig() {
  const div = document.getElementById("mcpConfig");
  if (!div) return;
  div.style.display = "block";
  const b = (aiBase || "http://127.0.0.1:8765").replace(/\/+$/, "");
  const mcpUrl = b + "/mcp";
  const localPath = (aiNet && aiNet.mcp_path) || "C:\\DEX\\server\\mcp_server.py";
  const usb = (aiNet && aiNet.usb_root) || "G:\\";
  const opencodeCfg = JSON.stringify({
    "$schema": "https://opencode.ai/config.json",
    mcp: {
      servers: {
        "cinti-dex": { type: "remote", url: mcpUrl, oauth: false },
      },
    },
  }, null, 2);
  const claudeRemoteCfg = JSON.stringify({
    mcpServers: {
      "cinti-dex": { url: mcpUrl, oauth: false },
    },
  }, null, 2);
  const localCfg = JSON.stringify({
    mcpServers: {
      "cinti-dex": { command: "python", args: [localPath], cwd: usb },
    },
  }, null, 2);
  const stdioFallbackCfg = JSON.stringify({
    mcpServers: {
      "cinti-dex": {
        command: "python",
        args: ["C:\\path\\to\\mcp_server.py"],
        env: { DEX_API_URL: b },
      },
    },
  }, null, 2);
  div.innerHTML = `
    <p class="ai-hint"><strong>Recommended:</strong> no install on the AI PC. The DEX server is the MCP server, and this URL uses Streamable HTTP:</p>
    <pre id="mcpUrlCfg" class="code-block">${escapeHtml(mcpUrl)}</pre>
    <button class="btn small" onclick="copyElement('mcpUrlCfg')">Copy URL</button>

    <p class="ai-hint" style="margin-top:0.8rem;"><strong>OpenCode</strong> — add to <code>opencode.jsonc</code> (global: <code>~/.config/opencode/opencode.jsonc</code>), or run the CLI command:</p>
    <pre id="mcpOpencodeCfg" class="code-block">${escapeHtml(opencodeCfg)}</pre>
    <pre id="mcpOpencodeCli" class="code-block">opencode mcp add cinti-dex --url ${escapeHtml(mcpUrl)}</pre>
    <div class="ai-actions">
      <button class="btn small" onclick="copyElement('mcpOpencodeCfg')">Copy OpenCode config</button>
      <button class="btn small" onclick="copyElement('mcpOpencodeCli')">Copy OpenCode CLI</button>
    </div>
    <p class="ai-hint">If OpenCode prompts for authentication, add <code>"oauth": false</code> as shown above. Check with <code>opencode mcp list</code>.</p>

    <p class="ai-hint" style="margin-top:0.8rem;"><strong>Other remote-MCP clients</strong> (Claude, Cursor, etc.) — use the same URL:</p>
    <pre id="mcpClaudeCfg" class="code-block">${escapeHtml(claudeRemoteCfg)}</pre>
    <button class="btn small" onclick="copyElement('mcpClaudeCfg')">Copy client config</button>

    <details style="margin-top:0.9rem;">
      <summary class="ai-hint">Fallbacks for stdio-only clients</summary>
      <p class="ai-hint">On the DEX PC, the original stdio MCP server can run directly against the USB database:</p>
      <pre id="mcpLocalCfg" class="code-block">${escapeHtml(localCfg)}</pre>
      <button class="btn small" onclick="copyElement('mcpLocalCfg')">Copy local config</button>
      <p class="ai-hint">Only if your client cannot connect to a URL: download the stdio bridge above, run <code>pip install mcp</code> on the client PC, and set <code>DEX_API_URL=${escapeHtml(b)}</code>:</p>
      <pre id="mcpRemoteCfg" class="code-block">${escapeHtml(stdioFallbackCfg)}</pre>
      <button class="btn small" onclick="copyElement('mcpRemoteCfg')">Copy stdio fallback config</button>
      <p class="ai-hint">Replace <code>C:\\path\\to\\mcp_server.py</code> with where you saved the downloaded script. This bridge exists only for clients without remote MCP support.</p>
    </details>
  `;
}

async function generatePrompt() {
  const id = document.getElementById("aiAssetId").value.trim();
  const project = document.getElementById("aiProject").value;
  if (!id) { toast("Enter an asset ID"); return; }
  try {
    const data = await api(`/api/prompt/${id}?project_type=${project}`);
    document.getElementById("aiPrompt").textContent = data.prompt;
  } catch (e) {
    toast("Error generating prompt");
  }
}

function copyPromptText() {
  const el = document.getElementById("aiPrompt");
  copyToClipboard(el.textContent).then(ok => toast(ok ? "Prompt copied" : "Failed to copy prompt"));
}

async function copyPrompt(id) {
  try {
    const data = await api(`/api/prompt/${id}?project_type=unity`);
    const ok = await copyToClipboard(data.prompt);
    toast(ok ? "Prompt copied to clipboard" : "Could not copy prompt");
  } catch (e) {
    toast("Could not copy prompt");
  }
}

// ---------- Asset Detail Modal ----------

let currentAsset = null;
let threeRenderer = null;
let threeScene = null;
let threeCamera = null;
let threeControls = null;
let threeMixer = null;
let threeClipActions = [];
let threeClock = null;
let isAnimating = false;

function buildPreviewHtml(a) {
  const ext = (a.file_ext || "").toLowerCase();
  const fileUrl = API + "/api/file/" + encodeURIComponent(a.rel_path);
  const isImage = IMAGE_EXTS.includes(ext);
  const isAudio = AUDIO_EXTS.includes(ext);
  const isModel = MODEL_EXTS.includes(ext);
  const isZip = ext === ".zip";

  if (isImage) {
    return `<img src="${fileUrl}" alt="${escapeHtml(a.friendly_name || a.file_name)}" onerror="this.style.display='none';">`;
  }
  if (isAudio) {
    return `<audio controls style="width:100%"><source src="${fileUrl}" type="audio/${ext.slice(1)}">Your browser does not support the audio element.</audio>`;
  }
  if (isModel) {
    return `
      <div style="display:flex;flex-direction:column;width:100%;height:100%">
        <canvas id="modal3d" style="width:100%;height:340px;display:block"></canvas>
        <div id="modal3dControls" style="padding:0.6rem;background:#0b1220;border-top:1px solid var(--border);display:flex;gap:0.5rem;align-items:center;flex-wrap:wrap">
          <span id="modal3dLoading" style="color:var(--muted);font-size:0.8rem">Loading model…</span>
          <div id="modal3dAnimControls" style="margin-left:auto;display:none;gap:0.4rem;align-items:center;flex-wrap:wrap">
            <button class="btn small" id="btn3dPlay">⏸ Pause</button>
            <button class="btn small secondary" id="btn3dPrev">⏮ Prev</button>
            <button class="btn small secondary" id="btn3dNext">Next ⏭</button>
            <label style="font-size:0.75rem;color:var(--muted);margin:0">Speed</label>
            <input type="range" id="btn3dSpeed" min="0" max="2" step="0.1" value="1" style="width:90px;padding:0;margin:0">
          </div>
        </div>
      </div>`;
  }
  if (isZip) {
    return `<div class="zip-list" id="modalZipList">Reading zip…</div>`;
  }
  if (ext === ".rar") {
    return `<div class="zip-list" id="modalRarList">Reading RAR…</div>`;
  }
  if (ext === ".unitypackage") {
    return `<div class="zip-list" id="modalUnityList">Reading Unity package…</div>`;
  }
  if (UE_EXTS.includes(ext)) {
    return `<div class="no-preview">Inspecting Unreal package…</div>`;
  }
  if (TEXT_EXTS.includes(ext)) {
    return `<div class="no-preview">Loading text…</div>`;
  }
  return `<div class="no-preview">[${ext.toUpperCase() || 'FILE'} preview not available]</div>`;
}

function initThree() {
  if (threeRenderer) return;
  const canvas = document.getElementById("modal3d");
  if (!canvas) return;
  threeRenderer = new window.DEX.THREE.WebGLRenderer({ canvas, antialias: true });
  threeRenderer.setSize(canvas.clientWidth, canvas.clientHeight);
  threeRenderer.setClearColor(0x0f172a, 1);
  threeScene = new window.DEX.THREE.Scene();
  threeScene.add(new window.DEX.THREE.AmbientLight(0xffffff, 0.6));
  const dirLight = new window.DEX.THREE.DirectionalLight(0xffffff, 0.8);
  dirLight.position.set(5, 10, 7);
  threeScene.add(dirLight);
  threeCamera = new window.DEX.THREE.PerspectiveCamera(45, canvas.clientWidth / canvas.clientHeight, 0.1, 1000);
  threeCamera.position.set(3, 3, 5);
  threeControls = new window.DEX.OrbitControls(threeCamera, canvas);
  threeControls.enableDamping = true;
}

function loadModelFromPath(relPath) {
  const fileUrl = API + "/api/file/" + encodeURIComponent(relPath);
  const ext = relPath.toLowerCase().substring(relPath.lastIndexOf("."));
  load3D(fileUrl, ext);
}

// Unified, robust 3D/animation loader.
// Handles mesh models AND animation-only skeletons (Synty anim FBX).
function load3D(url, ext) {
  const loadingEl = document.getElementById("modal3dLoading");
  const animControls = document.getElementById("modal3dAnimControls");
  if (!threeRenderer || !threeScene || !threeCamera) return;

  // reset scene
  while (threeScene.children.length > 0) {
    threeScene.remove(threeScene.children[0]);
  }
  // Bright, even lighting so models are never black
  const hemi = new window.DEX.THREE.HemisphereLight(0xffffff, 0x445566, 1.1);
  threeScene.add(hemi);
  const amb = new window.DEX.THREE.AmbientLight(0xffffff, 0.9);
  threeScene.add(amb);
  const dir = new window.DEX.THREE.DirectionalLight(0xffffff, 1.1);
  dir.position.set(5, 10, 7);
  threeScene.add(dir);
  const dir2 = new window.DEX.THREE.DirectionalLight(0xffffff, 0.7);
  dir2.position.set(-6, 4, 6);
  threeScene.add(dir2);
  const fill = new window.DEX.THREE.DirectionalLight(0xffffff, 0.5);
  fill.position.set(0, -4, -6);
  threeScene.add(fill);
  // subtle ground grid so scale is visible
  const grid = new window.DEX.THREE.GridHelper(4, 12, 0x334155, 0x1e293b);
  grid.position.y = -1.1;
  threeScene.add(grid);

  if (threeMixer) { threeMixer.stopAllAction(); threeMixer = null; }
  threeClipActions = [];
  isAnimating = false;
  if (animControls) {
    // remove old per-clip buttons (keep controls container's fixed children)
    animControls.style.display = "none";
    animControls.querySelectorAll(".clip-btn").forEach(b => b.remove());
  }
  const playBtn = document.getElementById("btn3dPlay");
  if (playBtn) playBtn.textContent = "⏸ Pause";

  const loader = ext === ".fbx" ? new window.DEX.FBXLoader()
    : ext === ".obj" ? new window.DEX.OBJLoader()
    : new window.DEX.GLTFLoader();

  if (loadingEl) { loadingEl.style.display = "block"; loadingEl.textContent = "Loading 3D model…"; }

  loader.load(url,
    (object) => {
      let mesh = object;
      if (object.scene) mesh = object.scene; // glTF
      mesh.traverse(o => { if (o.isMesh) o.frustumCulled = false; });

      // FBX models often reference textures that aren't in the zip, so materials
      // come through invisible/black. Use bright, always-lit clay materials so
      // the character is clearly visible and animated.
      const fallbackMat = new window.DEX.THREE.MeshStandardMaterial({
        color: 0xcfd8e6, roughness: 0.9, metalness: 0.0,
        emissive: 0x24303f, emissiveIntensity: 0.6
      });
      const accentMat = new window.DEX.THREE.MeshStandardMaterial({
        color: 0x7dd3fc, roughness: 0.75, metalness: 0.05,
        emissive: 0x102a3a, emissiveIntensity: 0.5
      });
      mesh.traverse(o => {
        if (o.isMesh || o.isSkinnedMesh) {
          const m = o.material;
          const hasMap = m && (Array.isArray(m) ? m.some(x => x && x.map) : m.map);
          if (!hasMap) {
            o.material = (o.isSkinnedMesh) ? fallbackMat : accentMat;
          }
          if (o.isSkinnedMesh && o.material) o.material.skinning = true;
        }
      });

      threeScene.add(mesh);

      // Detect animation-only (bones but no visible mesh geometry)
      let hasGeometry = false;
      mesh.traverse(o => {
        if ((o.isMesh || o.isSkinnedMesh) && o.geometry && o.geometry.attributes &&
            o.geometry.attributes.position && o.geometry.attributes.position.count > 2) {
          hasGeometry = true;
        }
      });

      // If truly no mesh, show skeleton so motion is visible
      if (!hasGeometry) {
        const helper = new window.DEX.THREE.SkeletonHelper(mesh);
        helper.material.linewidth = 3;
        helper.material.color = new window.DEX.THREE.Color(0x38bdf8);
        helper.material.depthTest = false;
        threeScene.add(helper);
      }

      // Frame the camera. For skeleton-only files, frame on the BONES (a raw FBX
      // bounding box is often huge/empty because bones sit at rest far apart).
      mesh.updateMatrixWorld(true);
      const box = new window.DEX.THREE.Box3();
      if (!hasGeometry) {
        // accumulate bone world positions
        const bonePositions = [];
        mesh.traverse(o => {
          if (o.isBone) {
            const p = new window.DEX.THREE.Vector3();
            o.getWorldPosition(p);
            bonePositions.push(p);
          }
        });
        if (bonePositions.length) {
          bonePositions.forEach(p => box.expandByPoint(p));
        } else {
          box.setFromObject(mesh);
        }
      } else {
        box.setFromObject(mesh);
      }
      const size = box.getSize(new window.DEX.THREE.Vector3());
      const center = box.getCenter(new window.DEX.THREE.Vector3());
      let maxDim = Math.max(size.x, size.y, size.z);
      if (!isFinite(maxDim) || maxDim <= 0) maxDim = 2;
      const dist = maxDim * 1.7;
      threeCamera.position.set(center.x + dist * 0.5, center.y, center.z + dist);
      threeCamera.near = Math.max(0.001, maxDim / 1000);
      threeCamera.far = maxDim * 100;
      threeCamera.updateProjectionMatrix();
      threeControls.target.copy(center);
      threeControls.update();
      if (loadingEl) loadingEl.style.display = "none";

      // animations
      const anims = object.animations || [];
      if (anims.length > 0) {
        threeMixer = new window.DEX.THREE.AnimationMixer(mesh);
        threeClock = new window.DEX.THREE.Clock();
        if (animControls) animControls.style.display = "flex";

        anims.forEach((clip, i) => {
          const action = threeMixer.clipAction(clip);
          action.setEffectiveTimeScale(1);
          threeClipActions.push(action);
          if (animControls) {
            const b = document.createElement("button");
            b.className = "btn small secondary clip-btn";
            b.textContent = clip.name || `Anim ${i + 1}`;
            b.onclick = () => playClip(i);
            animControls.appendChild(b);
          }
        });
        // auto-play the first clip
        playClip(0);
        wireAnimControls();
      } else {
        if (loadingEl) { loadingEl.style.display = "block"; loadingEl.textContent = "Model loaded (no animation clips)."; }
      }

      animateThree();
    },
    undefined,
    (err) => {
      if (loadingEl) { loadingEl.style.display = "block"; loadingEl.textContent = "Failed to load 3D model."; }
      console.error(err);
    }
  );
}

function playClip(index) {
  if (!threeMixer || !threeClipActions[index]) return;
  threeClipActions.forEach((a, i) => { if (i === index) { a.reset().play(); } else { a.stop(); } });
  isAnimating = true;
  const playBtn = document.getElementById("btn3dPlay");
  if (playBtn) playBtn.textContent = "⏸ Pause";
}

let animControlsWired = false;
function wireAnimControls() {
  if (animControlsWired) return;
  animControlsWired = true;
  const playBtn = document.getElementById("btn3dPlay");
  const prevBtn = document.getElementById("btn3dPrev");
  const nextBtn = document.getElementById("btn3dNext");
  const speed = document.getElementById("btn3dSpeed");
  if (playBtn) playBtn.onclick = () => {
    if (isAnimating) {
      threeClipActions.forEach(a => a.paused = true);
      isAnimating = false;
      playBtn.textContent = "▶ Play";
    } else {
      threeClipActions.forEach(a => a.paused = false);
      isAnimating = true;
      playBtn.textContent = "⏸ Pause";
    }
  };
  if (prevBtn) prevBtn.onclick = () => {
    const a = threeClipActions.find(ac => ac.isRunning());
    if (a) { a.paused = true; a.time = Math.max(0, a.time - 0.25); a.paused = false; }
  };
  if (nextBtn) nextBtn.onclick = () => {
    const a = threeClipActions.find(ac => ac.isRunning());
    if (a) { a.paused = true; a.time = Math.min(a._clip.duration, a.time + 0.25); a.paused = false; }
  };
  if (speed) speed.oninput = () => {
    threeClipActions.forEach(a => a.setEffectiveTimeScale(parseFloat(speed.value)));
  };
}

function animateThree() {
  if (!threeRenderer || !threeScene || !threeCamera) return;
  const dt = threeClock ? threeClock.getDelta() : 0;
  if (threeMixer && isAnimating) {
    threeMixer.update(dt);
  }
  threeControls.update();
  threeRenderer.render(threeScene, threeCamera);
  requestAnimationFrame(animateThree);
}

function buildPackCard(pack) {
  const hero = pack.hero;
  const heroUrl = hero ? API + "/api/file/" + encodeURIComponent(hero.rel_path) : "";
  const heroExt = hero ? (hero.file_ext || "").toLowerCase() : "";
  const isHeroImage = hero && IMAGE_EXTS.includes(heroExt);
  // fallback hero: an image from inside the pack's zip
  const packZip = !hero ? pack.assets.find(a => (a.file_ext || "").toLowerCase() === ".zip") : null;

  let thumbInner;
  if (isHeroImage) {
    thumbInner = `<img src="${heroUrl}" alt="${escapeHtml(hero.friendly_name || hero.file_name)}" onerror="this.style.display='none';" style="width:100%;height:100%;object-fit:contain">`;
  } else if (packZip) {
    thumbInner = `<img src="${vurl(API + "/api/zip/thumbnail?path=" + encodeURIComponent(packZip.rel_path))}" alt="pack preview" onerror="this.remove();" style="width:100%;height:100%;object-fit:contain">`;
  } else {
    thumbInner = `<span style="font-size:2rem">📦</span>`;
  }

  // categorize files for a summary + per-item labels
  const counts = { model: 0, audio: 0, image: 0, other: 0 };
  const filesHtml = pack.assets.map(a => {
    const ext = (a.file_ext || "").toLowerCase();
    const isModel = MODEL_EXTS.includes(ext);
    const isAudio = AUDIO_EXTS.includes(ext);
    const isImage = IMAGE_EXTS.includes(ext);
    if (isModel) counts.model++; else if (isAudio) counts.audio++; else if (isImage) counts.image++; else counts.other++;
    const icon = isModel ? "🧊" : isAudio ? "🔊" : isImage ? "🖼"
      : ext === ".zip" ? "📦" : ext === ".unitypackage" ? "🧩"
      : UE_EXTS.includes(ext) ? "🎮" : "📄";
    const label = fileKindLabel(a.file_name, ext);
    const fmt = ext ? ext.replace(".", "").toUpperCase() : "FILE";
    const sizeStr = formatBytes(a.file_size);
    let thumb = "";
    if (isImage) {
      thumb = `<img class="pack-item-img" loading="lazy" src="${API}/api/file/${encodeURIComponent(a.rel_path)}" alt="" onerror="this.remove();">`;
    } else if (ext === ".zip") {
      thumb = `<img class="pack-item-img" loading="lazy" src="${vurl(API + "/api/zip/thumbnail?path=" + encodeURIComponent(a.rel_path))}" alt="" onerror="this.remove();">`;
    } else if (ext === ".rar") {
      thumb = `<img class="pack-item-img" loading="lazy" src="${vurl(API + "/api/rar/thumbnail?path=" + encodeURIComponent(a.rel_path))}" alt="" onerror="this.remove();">`;
    } else if (ext === ".unitypackage") {
      thumb = `<img class="pack-item-img" loading="lazy" src="${vurl(API + "/api/unitypackage/thumbnail?path=" + encodeURIComponent(a.rel_path))}" alt="" onerror="this.remove();">`;
    } else if (isAudio) {
      thumb = `<img class="pack-item-img" loading="lazy" src="${vurl(API + "/api/audio/waveform?path=" + encodeURIComponent(a.rel_path))}" alt="" onerror="this.remove();">`;
    }
    const isSel = selectionContext === "files" && selectedFiles.has(a.rel_path);
    return `<div class="pack-card-item${isSel ? " selected" : ""}" title="${escapeHtml(a.file_name)}" onclick="event.stopPropagation();openFileFromPack('${escapeHtml(a.file_name).replace(/'/g,"&#39;")}','${escapeHtml(a.rel_path)}','${ext}')">
      <label class="sel-box inline" onclick="event.stopPropagation()" title="Select file">
        <input type="checkbox" class="sel-file" data-rel="${escapeHtml(a.rel_path)}" data-size="${a.file_size || 0}" data-name="${escapeHtml(a.file_name)}" ${isSel ? "checked" : ""}>
      </label>
      <div class="pack-card-item-thumb"><span class="pack-item-icon">${icon}</span>${thumb}</div>
      <div class="pack-card-item-body">
        <div class="pack-card-item-name">${escapeHtml(a.friendly_name || a.file_name)}</div>
        <div class="pack-card-item-meta"><span class="kind-chip">${label}</span> ${fmt} • ${sizeStr}</div>
      </div>
    </div>`;
  }).join("");

  return `
    <div class="pack-card">
      <div class="pack-card-head">
        <div class="pack-card-thumb">${thumbInner}</div>
        <div class="pack-card-headinfo">
          <h3 class="pack-card-title">${escapeHtml(pack.pack_name)}</h3>
          <p class="pack-card-sub">${pack.assets.length} files • ${escapeHtml(pack.assets[0]?.source || "Unknown source")}</p>
          <p class="pack-card-summary">${counts.model} 3D • ${counts.audio} audio • ${counts.image} images • ${counts.other} other</p>
          <label class="select-all" onclick="event.stopPropagation()">
            <input type="checkbox" id="packSelectAll"> Select all files
          </label>
        </div>
      </div>
      <div class="pack-card-body">
        <div class="pack-card-grid">${filesHtml}</div>
      </div>
    </div>
  `;
}

// Human-readable label for a file based on name patterns (Synty/Mixamo/UE conventions)
function fileKindLabel(fileName, ext) {
  const n = (fileName || "").toLowerCase();
  const e = (ext || "").toLowerCase();
  if (UE_EXTS.includes(e)) return ueClassLabel(guessUEClass(fileName));
  if (MODEL_EXTS.includes(e)) {
    if (n.includes("/anim") || n.startsWith("a_") || n.includes("_anim")) return "Animation";
    if (n.startsWith("sk_") || n.includes("character") || n.includes("skinned")) return "Rigged char";
    if (n.startsWith("sm_") || n.includes("static")) return "Static mesh";
    if (n.startsWith("ac_") || n.includes("controller")) return "Rig/Animator";
    return "3D model";
  }
  if (AUDIO_EXTS.includes(e)) return "Audio";
  if (IMAGE_EXTS.includes(e)) return "Image";
  if (e === ".zip") return "Zip";
  if (e === ".unitypackage") return "Unity pkg";
  if (e === ".tsx") return "Tiled tileset";
  if (e === ".tmx") return "Tiled map";
  if (e === ".prefab") return "Unity prefab";
  if (e === ".mat") return "Unity material";
  if (e === ".controller") return "Unity animator";
  if (e === ".anim") return "Unity anim";
  if (e === ".cs") return "C# script";
  if (e === ".shader") return "Shader";
  if (e === ".asset") return "Unity asset";
  if (e === ".unity") return "Unity scene";
  if (e === ".meta") return "Unity meta";
  if (e === ".fbx") return "FBX";
  return e ? e.replace(".", "").toUpperCase() : "File";
}

// Unreal asset class from the filename prefix (cheap, no server call)
function guessUEClass(fileName) {
  const s = (fileName || "").split("/").pop().toUpperCase();
  if (s.endsWith(".UMAP")) return "Level";
  if (s.startsWith("WBP_")) return "WidgetBlueprint";
  if (s.startsWith("ABP_")) return "AnimBlueprint";
  if (s.startsWith("BP_")) return "Blueprint";
  if (s.startsWith("MI_")) return "MaterialInstanceConstant";
  if (s.startsWith("M_")) return "Material";
  if (s.startsWith("T_")) return "Texture2D";
  if (s.startsWith("SM_")) return "StaticMesh";
  if (s.startsWith("SKM_") || s.startsWith("SK_")) return "SkeletalMesh";
  if (s.startsWith("A_")) return "AnimSequence";
  if (s.startsWith("NS_")) return "NiagaraSystem";
  if (s.startsWith("P_")) return "ParticleSystem";
  if (s.startsWith("DT_")) return "DataTable";
  if (s.startsWith("PHYS_")) return "PhysicsAsset";
  if (s.startsWith("S_")) return "Skeleton";
  return "Asset";
}

function ueClassLabel(cls) {
  const map = {
    Texture2D: "UE texture", StaticMesh: "UE static mesh", SkeletalMesh: "UE skeletal mesh",
    Material: "UE material", MaterialInstanceConstant: "UE material inst.",
    Blueprint: "UE blueprint", WidgetBlueprint: "UE widget", AnimBlueprint: "UE anim BP",
    AnimSequence: "UE animation", NiagraSystem: "UE Niagara", NiagaraSystem: "UE Niagara",
    ParticleSystem: "UE particles", SoundWave: "UE sound", SoundCue: "UE sound cue",
    DataTable: "UE data table", Skeleton: "UE skeleton", PhysicsAsset: "UE physics",
    Level: "UE level", World: "UE world", Asset: "UE asset",
  };
  return map[cls] || ("UE " + (cls || "asset"));
}

function formatBytes(bytes) {
  if (!bytes || bytes <= 0) return "—";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let i = 0, n = bytes;
  while (n >= 1024 && i < units.length - 1) { n /= 1024; i++; }
  return `${n.toFixed(n >= 10 || i === 0 ? 0 : 1)} ${units[i]}`;
}

// ---- Selection + download manager ----
let selectionContext = null; // "packs" | "files" | "archive" | "members"
const selectedPacks = new Map();
const selectedFiles = new Map();
const selectedArchive = new Map();
const selectedMembers = new Map();
let selectedArchiveInfo = null;
let currentArchiveInfo = null;

function selectionTotal() {
  const map = selectionContext === "packs" ? selectedPacks
    : selectionContext === "archive" ? selectedArchive
    : selectionContext === "members" ? selectedMembers
    : selectedFiles;
  let size = 0;
  for (const v of map.values()) size += v.size || 0;
  return { n: map.size, size };
}

function updateSelBar() {
  const bar = document.getElementById("selBar");
  if (!bar) return;
  const total = selectedPacks.size + selectedFiles.size + selectedArchive.size + selectedMembers.size;
  if (!selectionContext || total === 0) {
    bar.style.display = "none";
    return;
  }
  bar.style.display = "flex";
  const { n, size } = selectionTotal();
  const noun = selectionContext === "packs"
    ? (n === 1 ? "pack" : "packs")
    : (n === 1 ? "file" : "files");
  const info = document.getElementById("selInfo");
  if (info) info.textContent = `${n} ${noun} selected · ${formatBytes(size)}`;
  const btn = document.getElementById("selDownload");
  if (btn) btn.textContent = selectionContext === "packs" ? "Download packs" : "Download ZIP";
}

function clearSelection() {
  selectionContext = null;
  selectedPacks.clear();
  selectedFiles.clear();
  selectedArchive.clear();
  selectedMembers.clear();
  selectedArchiveInfo = null;
  document.querySelectorAll(".sel-pack, .sel-file, .sel-archive-member, .sel-member").forEach(b => { b.checked = false; });
  document.querySelectorAll(".selected").forEach(el => el.classList.remove("selected"));
  const all = document.getElementById("packSelectAll");
  if (all) all.checked = false;
  updateSelBar();
}

function switchSelectionContext(ctx, keepEl) {
  if (selectionContext === ctx) return;
  selectedPacks.clear();
  selectedFiles.clear();
  selectedArchive.clear();
  selectedMembers.clear();
  selectedArchiveInfo = null;
  document.querySelectorAll(".sel-pack, .sel-file, .sel-archive-member, .sel-member").forEach(b => {
    if (b !== keepEl) {
      b.checked = false;
      b.closest(".pack-tile,.asset-card,.pack-card-item,.zip-card")?.classList.remove("selected");
    }
  });
  selectionContext = ctx;
}

function onSelectPack(box) {
  switchSelectionContext("packs", box);
  const key = (box.dataset.source || "") + "|" + box.dataset.pack;
  if (box.checked) {
    selectedPacks.set(key, {
      source: box.dataset.source || "",
      pack_name: box.dataset.pack,
      size: +box.dataset.size || 0,
      label: box.dataset.label || box.dataset.pack,
    });
  } else {
    selectedPacks.delete(key);
  }
  box.closest(".pack-tile")?.classList.toggle("selected", box.checked);
  updateSelBar();
}

function onSelectFile(box) {
  switchSelectionContext("files", box);
  const rel = box.dataset.rel;
  if (box.checked) {
    selectedFiles.set(rel, { rel, size: +box.dataset.size || 0, name: box.dataset.name || rel });
  } else {
    selectedFiles.delete(rel);
  }
  box.closest(".asset-card,.pack-card-item")?.classList.toggle("selected", box.checked);
  updateSelBar();
}

function onSelectArchiveMember(box) {
  switchSelectionContext("archive", box);
  selectedArchiveInfo = currentArchiveInfo;
  const name = box.dataset.member;
  if (box.checked) {
    selectedArchive.set(name, { name, size: +box.dataset.size || 0 });
  } else {
    selectedArchive.delete(name);
  }
  box.closest(".zip-card")?.classList.toggle("selected", box.checked);
  updateSelBar();
}

function onSelectMember(box) {
  switchSelectionContext("members", box);
  const id = +box.dataset.id;
  if (box.checked) {
    selectedMembers.set(id, {
      id,
      kind: box.dataset.kind || "zip",
      archive: box.dataset.archive,
      member: box.dataset.member,
      size: +box.dataset.size || 0,
      name: box.dataset.name || box.dataset.member,
    });
  } else {
    selectedMembers.delete(id);
  }
  box.closest(".asset-card")?.classList.toggle("selected", box.checked);
  updateSelBar();
}

function togglePackSelectAll(checked) {
  clearSelection();
  selectionContext = "files";
  document.querySelectorAll("#modalPreview .sel-file").forEach(b => {
    b.checked = checked;
    if (checked) {
      selectedFiles.set(b.dataset.rel, { rel: b.dataset.rel, size: +b.dataset.size || 0, name: b.dataset.name });
    }
    b.closest(".pack-card-item")?.classList.toggle("selected", checked);
  });
  const all = document.getElementById("packSelectAll");
  if (all) all.checked = checked;
  updateSelBar();
}

function triggerDownload(url, filename) {
  const a = document.createElement("a");
  a.href = url;
  if (filename) a.download = filename;
  a.style.display = "none";
  document.body.appendChild(a);
  a.click();
  a.remove();
}

function formDownload(action, payload) {
  let frame = document.getElementById("dlFrame");
  if (!frame) {
    frame = document.createElement("iframe");
    frame.id = "dlFrame";
    frame.name = "dlFrame";
    frame.style.display = "none";
    document.body.appendChild(frame);
  }
  const form = document.createElement("form");
  form.method = "POST";
  form.action = API + action;
  form.target = "dlFrame";
  form.style.display = "none";
  const input = document.createElement("input");
  input.type = "hidden";
  input.name = "payload";
  input.value = JSON.stringify(payload);
  form.appendChild(input);
  document.body.appendChild(form);
  form.submit();
  form.remove();
}

function downloadSelection() {
  if (!selectionContext) return;
  const { size } = selectionTotal();
  if (size > 25 * 1024 ** 3 && !confirm(`This download is ${formatBytes(size)}. Continue?`)) return;
  if (selectionContext === "packs") {
    const packs = Array.from(selectedPacks.values()).map(p => ({ source: p.source, pack_name: p.pack_name }));
    if (!packs.length) return;
    formDownload("/api/download/selection", { packs });
    toast(`Preparing ${packs.length} pack${packs.length === 1 ? "" : "s"} (${formatBytes(size)})…`);
  } else if (selectionContext === "files") {
    const files = Array.from(selectedFiles.keys());
    if (!files.length) return;
    if (files.length === 1) {
      const f = selectedFiles.get(files[0]);
      triggerDownload(API + "/api/file/" + encodeURIComponent(files[0]), f?.name);
      toast(`Downloading ${f?.name || "file"}…`);
      clearSelection();
      return;
    }
    formDownload("/api/download/selection", { files });
    toast(`Preparing ${files.length} files (${formatBytes(size)})…`);
  } else if (selectionContext === "archive") {
    const members = Array.from(selectedArchive.keys());
    if (!members.length || !selectedArchiveInfo) return;
    if (members.length === 1) {
      const base = selectedArchiveInfo.kind === "rar" ? "/api/rar/member" : "/api/zip/file";
      const url = API + base + "?path=" + encodeURIComponent(selectedArchiveInfo.rel) +
        "&member=" + encodeURIComponent(members[0]);
      triggerDownload(url, members[0].split("/").pop());
      toast("Downloading file…");
      clearSelection();
      return;
    }
    formDownload("/api/archive/selection", {
      kind: selectedArchiveInfo.kind,
      archive: selectedArchiveInfo.rel,
      members,
    });
    toast(`Preparing ${members.length} files (${formatBytes(size)})…`);
  } else if (selectionContext === "members") {
    const list = Array.from(selectedMembers.values());
    if (!list.length) return;
    if (list.length === 1) {
      const m = list[0];
      const base = m.kind === "rar" ? "/api/rar/member" : "/api/zip/file";
      const url = API + base + "?path=" + encodeURIComponent(m.archive) +
        "&member=" + encodeURIComponent(m.member);
      triggerDownload(url, (m.name || m.member).split("/").pop());
      toast("Downloading file…");
      clearSelection();
      return;
    }
    formDownload("/api/download/selection", {
      members: list.map(m => ({ kind: m.kind, archive: m.archive, member: m.member })),
    });
    toast(`Preparing ${list.length} files (${formatBytes(size)})…`);
  }
  clearSelection();
}

document.addEventListener("change", (e) => {
  const t = e.target;
  if (!t || !t.classList) return;
  if (t.classList.contains("sel-pack")) onSelectPack(t);
  else if (t.classList.contains("sel-file")) onSelectFile(t);
  else if (t.classList.contains("sel-archive-member")) onSelectArchiveMember(t);
  else if (t.classList.contains("sel-member")) onSelectMember(t);
  else if (t.id === "packSelectAll") togglePackSelectAll(t.checked);
});

document.addEventListener("click", (e) => {
  if (e.target && e.target.id === "selDownload") { e.preventDefault(); downloadSelection(); }
  if (e.target && e.target.id === "selClear") { e.preventDefault(); clearSelection(); }
});

// ---- Modal back-navigation stack ----
let modalBackStack = [];
let currentPackName = null;

function pushModalBack(fn, label) {
  modalBackStack.push({ fn, label });
  updateBackButton();
}
function updateBackButton() {
  const btn = document.getElementById("modalBack");
  if (!btn) return;
  const top = modalBackStack[modalBackStack.length - 1];
  if (top) { btn.style.display = "inline-block"; btn.textContent = "← " + (top.label || "Back"); }
  else { btn.style.display = "none"; }
}
function modalGoBack() {
  const item = modalBackStack.pop();
  updateBackButton();
  if (item && typeof item.fn === "function") item.fn();
}
function resetModalBack() { modalBackStack = []; updateBackButton(); }

async function openPack(packName, fromBack) {
  if (!fromBack) { /* caller controls stack */ }
  clearSelection();
  currentPackName = packName;
  currentAsset = null;
  currentPackAssets = null;
  document.getElementById("assetModal").style.display = "block";
  document.getElementById("modalTitle").textContent = "Loading pack…";
  document.getElementById("modalPreview").innerHTML = '<div style="color:var(--muted)">Loading pack…</div>';
  document.getElementById("modalMeta").innerHTML = "";

  try {
    const pack = await api(`/api/assets/pack/${encodeURIComponent(packName)}`);
    currentPackAssets = pack.assets;
    document.getElementById("modalTitle").textContent = pack.pack_name;
    document.getElementById("modalPreview").innerHTML = buildPackCard(pack);
    document.getElementById("modalMeta").innerHTML = `
      <p><b>Pack:</b> ${escapeHtml(pack.pack_name)}</p>
      <p><b>Files:</b> ${pack.assets.length}</p>
      <p><b>USB Path prefix:</b> ${escapeHtml(pack.assets[0]?.rel_path?.split("/").slice(0, -1).join("/") || "")}</p>
    `;
  } catch (e) {
    document.getElementById("modalTitle").textContent = "Error";
    document.getElementById("modalPreview").innerHTML = '<div style="color:var(--danger)">Failed to load pack.</div>';
  }
}

async function openFileFromPack(fileName, relPath, ext) {
  // Back returns to the pack listing
  if (currentPackName) pushModalBack(() => openPack(currentPackName, true), "Pack");
  currentAsset = { file_name: fileName, rel_path: relPath, file_ext: ext, friendly_name: friendly_name(fileName) };
  document.getElementById("modalTitle").textContent = friendly_name(fileName);
  document.getElementById("modalPreview").innerHTML = buildPreviewHtml(currentAsset);
  document.getElementById("modalMeta").innerHTML = `
    <p><b>File:</b> ${escapeHtml(fileName)}</p>
    <p><b>Type:</b> ${ext.toUpperCase()}</p>
    <p><b>USB Path:</b> ${escapeHtml(relPath)}</p>
    <p style="margin-top:0.5rem"><button class="btn small" onclick="copyPath()">Copy USB Path</button> <button class="btn small secondary" onclick="generatePromptFromCurrent()">Copy AI Prompt</button></p>
  `;

  const extLower = ext.toLowerCase();
  if (MODEL_EXTS.includes(extLower)) {
    initThree();
    loadModelFromPath(relPath);
  } else if (extLower === ".zip") {
    loadZipFromPack(relPath);
  } else if (extLower === ".rar") {
    loadRarFromPack(relPath);
  } else if (extLower === ".unitypackage") {
    loadUnityPackage({ relPath });
  } else if (UE_EXTS.includes(extLower)) {
    inspectUAssetFromDisk(relPath, fileName);
  } else if (TEXT_EXTS.includes(extLower)) {
    showTextPreview(API + "/api/file/" + encodeURIComponent(relPath), fileName, relPath, null);
  }
}

const ARCHIVES = {
  zip: { label: "zip", list: "/api/zip/list", file: "/api/zip/file", uasset: "/api/zip/uasset" },
  rar: { label: "RAR", list: "/api/rar/list", file: "/api/rar/member", uasset: "/api/rar/uasset" },
};

async function loadZipFromPack(relPath) { return loadArchive(relPath, "zip"); }
async function loadRarFromPack(relPath) { return loadArchive(relPath, "rar"); }

async function loadArchive(relPath, kind) {
  hideHoverPreview();
  clearSelection();
  currentArchiveInfo = { kind, rel: relPath };
  const ep = ARCHIVES[kind] || ARCHIVES.zip;
  const preview = document.getElementById("modalPreview");
  const arcBase = relPath.split("/").pop();
  document.getElementById("modalTitle").textContent = friendly_name(arcBase) + " — contents";
  preview.innerHTML = `<div style="color:var(--muted);padding:1rem">Reading ${ep.label} contents…</div>`;
  try {
    // Server-side listing (works for huge archives)
    const data = await api(ep.list + "?path=" + encodeURIComponent(relPath));
    const entries = data.files || [];
    if (entries.length === 0) {
      preview.innerHTML = `<div class="no-preview">Archive is empty.</div>`;
      return;
    }
    const sizeMap = {};
    const files = entries.map(e => { sizeMap[e.name] = e.size; return e.name; });

    const extOf = f => f.toLowerCase().substring(f.lastIndexOf("."));
    const ueFiles = files.filter(f => UE_EXTS.includes(extOf(f)));
    const modelFiles = files.filter(f => MODEL_EXTS.includes(extOf(f)));
    const imageFiles = files.filter(f => IMAGE_EXTS.includes(extOf(f)));
    const audioFiles = files.filter(f => AUDIO_EXTS.includes(extOf(f)));
    const unityPkgFiles = files.filter(f => extOf(f) === ".unitypackage");
    const unityFiles = files.filter(f => {
      const e = extOf(f);
      return e !== ".unitypackage" && !UE_EXTS.includes(e) && !MODEL_EXTS.includes(e) && !IMAGE_EXTS.includes(e) &&
             !AUDIO_EXTS.includes(e) && TEXT_EXTS.includes(e);
    });
    const otherFiles = files.filter(f => {
      const e = extOf(f);
      return e !== ".unitypackage" && !UE_EXTS.includes(e) && !MODEL_EXTS.includes(e) && !IMAGE_EXTS.includes(e) &&
             !AUDIO_EXTS.includes(e) && !TEXT_EXTS.includes(e);
    });

    const WEB_IMG = [".png", ".jpg", ".jpeg", ".webp", ".bmp", ".gif", ".tga", ".tif", ".tiff", ".psd", ".dds"];

    function card(f, cardKind) {
      const ext = extOf(f);
      const base = f.split("/").pop();
      const show = friendly_name(base);
      const icon = cardKind === "model" ? "🧊" : cardKind === "image" ? "🖼" : cardKind === "audio" ? "🔊"
        : cardKind === "ue" ? "🎮" : cardKind === "unity" ? "🧩" : cardKind === "unitypkg" ? "🧩" : "📄";
      const kindLabel = cardKind === "ue" ? ueClassLabel(guessUEClass(base))
        : cardKind === "unitypkg" ? "Unity package" : fileKindLabel(base, ext);
      const sizeStr = formatBytes(sizeMap[f] || 0);
      let thumbImg = "";
      let dataAttrs = "";
      if (cardKind === "image" && WEB_IMG.includes(ext) && kind === "zip") {
        const src = vurl(API + ep.file + "?path=" + encodeURIComponent(relPath) + "&member=" + encodeURIComponent(f) + "&thumb=1");
        thumbImg = `<img class="zip-card-img" loading="lazy" src="${src}" alt="${escapeHtml(show)}" onerror="this.remove();">`;
      } else if (cardKind === "audio" && kind === "zip") {
        const src = vurl(API + ep.file + "?path=" + encodeURIComponent(relPath) + "&member=" + encodeURIComponent(f) + "&wave=1");
        thumbImg = `<img class="zip-card-img" loading="lazy" src="${src}" alt="${escapeHtml(show)}" onerror="this.remove();">`;
      } else if (cardKind === "ue") {
        // lazy embedded thumbnails are cheap for zips, but RAR requires a
        // fresh extraction per member — inspect those on click instead
        if (kind === "zip") {
          dataAttrs = ` data-uasset="1" data-archive-kind="${kind}" data-zip="${escapeHtml(relPath)}" data-member="${escapeHtml(f)}"`;
          thumbImg = `<img class="zip-card-img uasset-img" alt="" style="display:none">`;
        }
      }
      const hover = (cardKind === "model") && !isVegetation(f);
      const modelUrl = API + ep.file + "?path=" + encodeURIComponent(relPath) + "&member=" + encodeURIComponent(f);
      const posterKey = kind + "::" + relPath + "::" + f;
      const isSel = selectionContext === "archive" && selectedArchive.has(f);
      return `<div class="zip-card${hover ? " has-hover" : ""}${isSel ? " selected" : ""}"${dataAttrs} ${hover ? `data-model="1" data-model-url="${escapeHtml(modelUrl)}" data-poster-key="${escapeHtml(posterKey)}" data-ext="${ext}" data-name="${escapeHtml(base)}" data-model-size="${sizeMap[f] || 0}"` : ""} onclick="event.stopPropagation();openArchiveFile('${escapeHtml(f).replace(/'/g,"&#39;")}','${encodeURIComponent(relPath)}','${ext}','${kind}')" title="${escapeHtml(f)}">
        <div class="zip-card-thumb">
          <label class="sel-box" onclick="event.stopPropagation()" title="Select file">
            <input type="checkbox" class="sel-archive-member" data-member="${escapeHtml(f)}" data-size="${sizeMap[f] || 0}" ${isSel ? "checked" : ""}>
          </label>
          <span class="zip-card-icon">${icon}</span>${thumbImg}${hover ? posterHtml(posterKey) + '<span class="hover-hint">▶ hover</span>' : ""}
        </div>
        <div class="zip-card-name">${escapeHtml(show)}</div>
        <div class="zip-card-kind"><span class="kind-chip">${kindLabel}</span>${ext.replace(".","").toUpperCase()} • ${sizeStr}</div>
      </div>`;
    }

    let html = "";
    if (ueFiles.length) html += `<div class="zip-section-title">🎮 Unreal Engine Assets (${ueFiles.length}) — click to inspect</div><div class="zip-card-grid">${ueFiles.map(f => card(f, "ue")).join("")}</div>`;
    if (modelFiles.length) html += `<div class="zip-section-title">🧊 3D / Animations (${modelFiles.length})</div><div class="zip-card-grid">${modelFiles.map(f => card(f, "model")).join("")}</div>`;
    if (imageFiles.length) html += `<div class="zip-section-title">🖼 Images (${imageFiles.length})</div><div class="zip-card-grid">${imageFiles.map(f => card(f, "image")).join("")}</div>`;
    if (audioFiles.length) html += `<div class="zip-section-title">🔊 Audio (${audioFiles.length})</div><div class="zip-card-grid">${audioFiles.map(f => card(f, "audio")).join("")}</div>`;
    if (unityPkgFiles.length) html += `<div class="zip-section-title">🧩 Unity Packages (${unityPkgFiles.length}) — click to inspect</div><div class="zip-card-grid">${unityPkgFiles.map(f => card(f, "unitypkg")).join("")}</div>`;
    if (unityFiles.length) html += `<div class="zip-section-title">🧩 Unity Project Files (${unityFiles.length})</div><div class="zip-card-grid">${unityFiles.map(f => card(f, "unity")).join("")}</div>`;
    if (otherFiles.length) html += `<div class="zip-section-title">📄 Other (${otherFiles.length})</div><div class="zip-card-grid">${otherFiles.map(f => card(f, "other")).join("")}</div>`;

    preview.innerHTML = `<div class="zip-card-list">${html || '<div class="no-preview">Archive is empty.</div>'}</div>`;
    observeUAssetThumbs();
  } catch (e) {
    preview.textContent = `Could not read ${ep.label} contents.`;
    console.error(e);
  }
}

function loadModelFromBlob(blobUrl, ext, fileName) {
  load3D(blobUrl, ext);
}

async function openArchiveFile(fileName, archiveRelEncoded, ext, kind) {
  hideHoverPreview();
  const archiveRel = decodeURIComponent(archiveRelEncoded);
  const ep = ARCHIVES[kind] || ARCHIVES.zip;
  const preview = document.getElementById("modalPreview");
  const extLower = ext.toLowerCase();
  pushModalBack(() => loadArchive(archiveRel, kind), kind === "rar" ? "RAR list" : "Zip list");

  const memberUrl = API + ep.file + "?path=" + encodeURIComponent(archiveRel) + "&member=" + encodeURIComponent(fileName);

  if ((extLower === ".tsx" || extLower === ".tmx") && kind === "zip") {
    hideHoverPreview();
    currentAsset = { file_name: fileName, rel_path: archiveRel + "::" + fileName, file_ext: ext, friendly_name: friendly_name(fileName) };
    document.getElementById("modalTitle").textContent = friendly_name(fileName);
    document.getElementById("modalPreview").innerHTML = `
      <div style="width:100%;text-align:center">
        <img src="${vurl(memberUrl + "&thumb=1")}" alt="${escapeHtml(fileName)}" 
             style="max-width:100%;max-height:52vh;object-fit:contain;display:block;margin:0 auto"
             onerror="this.style.display='none';">
      </div>`;
    document.getElementById("modalMeta").innerHTML = `
      <p><b>File:</b> ${escapeHtml(fileName)}</p>
      <p><b>Type:</b> ${extLower === ".tsx" ? "Tiled tileset" : "Tiled map"} (XML)</p>
      <p><b>Inside:</b> ${escapeHtml(archiveRel)}</p>
      <p style="margin-top:0.5rem"><button class="btn small" onclick="copyPath()">Copy Path</button></p>
    `;
    return;
  }

  if (UE_EXTS.includes(extLower)) {
    inspectUAssetFromArchive(archiveRel, kind, fileName);
    return;
  }
  if (extLower === ".unitypackage") {
    loadUnityPackage({ archive: archiveRel, member: fileName });
    return;
  }
  if (TEXT_EXTS.includes(extLower)) {
    showTextPreview(memberUrl, fileName, archiveRel + "::" + fileName, archiveRel);
    return;
  }

  try {
    preview.innerHTML = `<div style="color:var(--muted);padding:1rem">Extracting ${escapeHtml(fileName)}…</div>`;
    const resp = await fetch(memberUrl);
    if (!resp.ok) throw new Error("archive member " + resp.status);
    const fileBlob = await resp.blob();
    const blobUrl = URL.createObjectURL(fileBlob);

    currentAsset = { file_name: fileName, rel_path: archiveRel + "::" + fileName, file_ext: ext, friendly_name: friendly_name(fileName) };
    document.getElementById("modalTitle").textContent = friendly_name(fileName);

    if (MODEL_EXTS.includes(extLower)) {
      preview.innerHTML = buildPreviewHtml({ file_ext: ext, file_name: fileName, friendly_name: friendly_name(fileName), rel_path: "" });
      initThree();
      loadModelFromBlob(blobUrl, extLower, fileName);
    } else if (IMAGE_EXTS.includes(extLower)) {
      preview.innerHTML = `<img src="${blobUrl}" alt="${escapeHtml(fileName)}" style="max-width:100%;max-height:50vh;object-fit:contain;display:block">`;
    } else if (AUDIO_EXTS.includes(extLower)) {
      preview.innerHTML = `<audio controls style="width:100%"><source src="${blobUrl}" type="audio/${ext.slice(1)}"></audio>`;
    } else {
      preview.innerHTML = `<div class="no-preview">[${ext.toUpperCase()}] — no inline preview</div>`;
    }

    document.getElementById("modalMeta").innerHTML = `
      <p><b>File:</b> ${escapeHtml(fileName)}</p>
      <p><b>Type:</b> ${ext.toUpperCase()}</p>
      <p><b>Inside:</b> ${escapeHtml(archiveRel)}</p>
      <p style="margin-top:0.5rem"><button class="btn small" onclick="copyPath()">Copy Path</button></p>
    `;
  } catch (e) {
    preview.textContent = "Could not extract file.";
    console.error(e);
  }
}

// Back-compat wrappers (inline handlers / hover preview)
function openZipFileFromPack(fileName, zipRelPathEncoded, ext) {
  return openArchiveFile(fileName, zipRelPathEncoded, ext, "zip");
}

// ---------- Unreal Engine asset inspection ----------

async function inspectUAssetFromZip(zipRel, member) {
  return inspectUAssetFromArchive(zipRel, "zip", member);
}

async function inspectUAssetFromArchive(archiveRel, kind, member) {
  const ep = ARCHIVES[kind] || ARCHIVES.zip;
  const preview = document.getElementById("modalPreview");
  const base = member.split("/").pop();
  document.getElementById("modalTitle").textContent = friendly_name(base);
  preview.innerHTML = `<div style="color:var(--muted);padding:1rem">Inspecting Unreal asset…</div>`;
  currentAsset = { file_name: base, rel_path: archiveRel + "::" + member, file_ext: ".uasset", friendly_name: friendly_name(base) };
  try {
    const info = await api(ep.uasset + "?path=" + encodeURIComponent(archiveRel) + "&member=" + encodeURIComponent(member));
    renderUAssetInfo(info, {
      fileName: base,
      inZip: archiveRel,
      downloadUrl: API + ep.file + "?path=" + encodeURIComponent(archiveRel) + "&member=" + encodeURIComponent(member),
    });
  } catch (e) {
    preview.innerHTML = `<div class="no-preview">Could not inspect this Unreal asset.</div>`;
    console.error(e);
  }
}

async function inspectUAssetFromDisk(relPath, fileName) {
  const preview = document.getElementById("modalPreview");
  document.getElementById("modalTitle").textContent = friendly_name(fileName);
  preview.innerHTML = `<div style="color:var(--muted);padding:1rem">Inspecting Unreal asset…</div>`;
  currentAsset = { file_name: fileName, rel_path: relPath, file_ext: ".uasset", friendly_name: friendly_name(fileName) };
  try {
    const info = await api("/api/uasset/info?path=" + encodeURIComponent(relPath));
    renderUAssetInfo(info, {
      fileName,
      relPath,
      downloadUrl: API + "/api/file/" + encodeURIComponent(relPath),
    });
  } catch (e) {
    preview.innerHTML = `<div class="no-preview">Could not inspect this Unreal asset.</div>`;
    console.error(e);
  }
}

function renderUAssetInfo(info, ctx) {
  const preview = document.getElementById("modalPreview");
  const meta = document.getElementById("modalMeta");
  const label = ueClassLabel(info.class);
  const thumb = info.thumbnail
    ? `<img class="uasset-preview" src="${info.thumbnail}" alt="Unreal thumbnail">`
    : `<div class="uasset-noimg"><span>🎮</span><p>No embedded thumbnail</p></div>`;
  const names = (info.names || []).slice(0, 60);
  preview.innerHTML = `
    <div class="uasset-wrap">
      <div class="uasset-inspector">
        <div class="uasset-thumb-wrap">${thumb}</div>
        <div class="uasset-body">
          <div style="margin-bottom:.5rem"><span class="kind-chip">${escapeHtml(label)}</span></div>
          <p><b>Package:</b> ${escapeHtml(info.package_name || "")}</p>
          <p><b>Class:</b> ${escapeHtml(info.class || "Asset")}</p>
          ${info.ue5 ? `<p><b>UE file version:</b> ${info.ue5}${info.ue4 ? " / UE4 " + info.ue4 : ""}</p>` : ""}
          <p><b>Size:</b> ${formatBytes(info.size || 0)}</p>
          ${ctx.inZip ? `<p><b>Inside:</b> ${escapeHtml(ctx.inZip)}</p>` : ""}
          <p><b>Name table:</b> ${info.name_count || 0} entries</p>
          <p style="margin-top:.6rem"><a class="btn small" href="${ctx.downloadUrl}" target="_blank" rel="noopener">Download</a></p>
        </div>
      </div>
      ${names.length ? `<details class="uasset-names"><summary>Name table (${names.length} shown)</summary><div class="name-list">${names.map(n => `<span>${escapeHtml(n)}</span>`).join("")}</div></details>` : ""}
    </div>
  `;
  meta.innerHTML = `
    <p><b>File:</b> ${escapeHtml(ctx.fileName || "")}</p>
    <p><b>Type:</b> ${escapeHtml(info.class || "Unreal asset")}</p>
    ${ctx.inZip ? `<p><b>Inside:</b> ${escapeHtml(ctx.inZip)}</p>` : `<p><b>USB Path:</b> ${escapeHtml(ctx.relPath || "")}</p>`}
    <p style="margin-top:.5rem"><button class="btn small" onclick="copyPath()">Copy Path</button></p>
  `;
}

// Lazy-load Unreal thumbnails for the cards currently visible in the grid.
let uassetQueue = [];
let uassetActive = 0;

function observeUAssetThumbs() {
  const cards = document.querySelectorAll("[data-uasset]");
  if (!cards.length || !("IntersectionObserver" in window)) return;
  const root = cards[0].closest(".zip-card-list");
  const io = new IntersectionObserver((entries) => {
    for (const en of entries) {
      if (!en.isIntersecting) continue;
      io.unobserve(en.target);
      uassetQueue.push(en.target);
      pumpUAssetQueue();
    }
  }, { root: root || null, rootMargin: "300px" });
  cards.forEach(c => io.observe(c));
}

function pumpUAssetQueue() {
  while (uassetActive < 3 && uassetQueue.length) {
    const card = uassetQueue.shift();
    uassetActive++;
    loadUAssetThumb(card).finally(() => { uassetActive--; pumpUAssetQueue(); });
  }
}

async function loadUAssetThumb(card) {
  if (card.dataset.thumbLoaded) return;
  card.dataset.thumbLoaded = "1";
  const archive = card.getAttribute("data-zip");
  const member = card.getAttribute("data-member");
  const kind = card.getAttribute("data-archive-kind") || "zip";
  const ep = ARCHIVES[kind] || ARCHIVES.zip;
  try {
    const info = await api(ep.uasset + "?path=" + encodeURIComponent(archive) + "&member=" + encodeURIComponent(member));
    if (info.thumbnail) {
      const img = card.querySelector(".uasset-img");
      if (img) { img.src = info.thumbnail; img.style.display = "block"; }
    }
    const chip = card.querySelector(".kind-chip");
    if (chip && info.class) chip.textContent = ueClassLabel(info.class);
  } catch (e) { /* keep the class icon */ }
}

// ---------- Unity package (.unitypackage) viewer ----------

let currentUnity = null;

function unityQuery(src) {
  return src.archive
    ? "archive=" + encodeURIComponent(src.archive) + "&member=" + encodeURIComponent(src.member)
    : "path=" + encodeURIComponent(src.relPath);
}

function unitySourceLabel(src) {
  return src.archive ? (src.archive + "::" + src.member) : src.relPath;
}

async function loadUnityPackage(src) {
  if (typeof src === "string") src = { relPath: src };
  clearSelection();
  currentArchiveInfo = null;
  const preview = document.getElementById("modalPreview");
  const meta = document.getElementById("modalMeta");
  const base = (src.relPath || src.member || "package").split("/").pop();
  document.getElementById("modalTitle").textContent = friendly_name(base) + " — Unity package";
  preview.innerHTML = `<div style="color:var(--muted);padding:1rem">Reading Unity package…<br>
    <span style="font-size:0.75rem">First open streams the package to build an index; multi-GB packages can take a minute.</span></div>`;
  meta.innerHTML = "";
  currentAsset = { file_name: base, rel_path: unitySourceLabel(src), file_ext: ".unitypackage", friendly_name: friendly_name(base) };
  try {
    const data = await api("/api/unitypackage/list?" + unityQuery(src));
    renderUnityPackage(src, data);
  } catch (e) {
    preview.innerHTML = `<div class="no-preview">Could not read this Unity package.</div>`;
    console.error(e);
  }
}

function renderUnityPackage(src, data) {
  const preview = document.getElementById("modalPreview");
  const assets = data.assets || [];
  currentUnity = { src, byGuid: {} };
  for (const a of assets) currentUnity.byGuid[a.guid] = a;

  const isImg = e => [".png", ".jpg", ".jpeg", ".tga", ".psd", ".exr"].includes(e);
  const groups = [
    ["🧊 Models", a => a.ext === ".fbx" || a.ext === ".obj"],
    ["🖼 Textures", a => isImg(a.ext)],
    ["🎨 Materials", a => a.ext === ".mat"],
    ["📦 Prefabs", a => a.ext === ".prefab"],
    ["🎞 Animations", a => a.ext === ".anim" || a.ext === ".controller"],
    ["📜 Scripts", a => a.ext === ".cs" || a.ext === ".shader" || a.ext === ".dll"],
    ["🌄 Scenes", a => a.ext === ".unity"],
    ["📄 Other", a => !([".fbx", ".obj", ".mat", ".prefab", ".anim", ".controller", ".cs", ".shader", ".dll", ".unity"].includes(a.ext)) && !isImg(a.ext)],
  ];

  function iconFor(a) {
    if (a.ext === ".fbx" || a.ext === ".obj") return "🧊";
    if (isImg(a.ext)) return "🖼";
    if (a.ext === ".mat") return "🎨";
    if (a.ext === ".prefab") return "📦";
    if (a.ext === ".cs" || a.ext === ".shader") return "📜";
    return "📄";
  }

  const q = unityQuery(src);
  let html = `<div class="zip-card-list"><div class="unity-summary">${assets.length} assets in this package — click any to preview or download.</div>`;
  for (const [title, pred] of groups) {
    const list = assets.filter(pred);
    if (!list.length) continue;
    const cards = list.map(a => {
      const thumbUrl = vurl(API + "/api/unitypackage/preview?" + q + "&guid=" + a.guid);
      const showThumb = a.has_preview || isImg(a.ext);
      const thumb = showThumb
        ? `<img class="zip-card-img" loading="lazy" src="${thumbUrl}" alt="" onerror="this.remove();">`
        : "";
      const isModel = (a.ext === ".fbx" || a.ext === ".obj") && !isVegetation(a.name);
      const modelUrl = API + "/api/unitypackage/file?" + q + "&guid=" + a.guid;
      const posterKey = "unity::" + unitySourceLabel(src) + "::" + a.guid;
      return `<div class="zip-card${isModel ? " has-hover" : ""}" data-guid="${a.guid}" ${isModel ? `data-model-url="${escapeHtml(modelUrl)}" data-poster-key="${escapeHtml(posterKey)}" data-ext="${a.ext}" data-name="${escapeHtml(a.name)}"` : ""} onclick="openUnityAsset('${a.guid}')" title="${escapeHtml(a.path)}">
        <div class="zip-card-thumb"><span class="zip-card-icon">${iconFor(a)}</span>${thumb}${isModel ? posterHtml(posterKey) + '<span class="hover-hint">▶ hover</span>' : ""}</div>
        <div class="zip-card-name">${escapeHtml(a.name)}</div>
        <div class="zip-card-kind"><span class="kind-chip">${escapeHtml(a.kind)}</span>${(a.ext || "").replace(".", "").toUpperCase()} • ${formatBytes(a.size)}</div>
      </div>`;
    }).join("");
    html += `<div class="zip-section-title">${title} (${list.length})</div><div class="zip-card-grid">${cards}</div>`;
  }
  html += `</div>`;
  preview.innerHTML = html;
}

async function openUnityAsset(guid) {
  if (!currentUnity) return;
  const u = currentUnity;
  const a = u.byGuid[guid];
  if (!a) return;
  pushModalBack(() => loadUnityPackage(u.src), "Package");

  const preview = document.getElementById("modalPreview");
  const meta = document.getElementById("modalMeta");
  document.getElementById("modalTitle").textContent = friendly_name(a.name);
  currentAsset = { file_name: a.name, rel_path: unitySourceLabel(u.src) + "::" + a.path, file_ext: a.ext, friendly_name: friendly_name(a.name) };

  const q = unityQuery(u.src);
  const fileUrl = API + "/api/unitypackage/file?" + q + "&guid=" + guid;
  const prevUrl = vurl(API + "/api/unitypackage/preview?" + q + "&guid=" + guid);
  const isImg = [".png", ".jpg", ".jpeg", ".tga", ".psd", ".exr"].includes(a.ext);

  meta.innerHTML = `
    <p><b>Asset:</b> ${escapeHtml(a.path)}</p>
    <p><b>Type:</b> ${escapeHtml(a.kind)} (${escapeHtml(a.ext || "")})</p>
    <p><b>Size:</b> ${formatBytes(a.size)}</p>
    <p><b>GUID:</b> ${escapeHtml(a.guid)}</p>
    <p style="margin-top:.5rem"><a class="btn small" href="${fileUrl}&download=1">Download</a>
      <button class="btn small secondary" onclick="copyPath()">Copy Path</button></p>
  `;

  if (a.ext === ".fbx" || a.ext === ".obj") {
    preview.innerHTML = buildPreviewHtml({ file_ext: a.ext, file_name: a.name, friendly_name: friendly_name(a.name), rel_path: "" });
    initThree();
    load3D(fileUrl, a.ext);
  } else if (isImg) {
    preview.innerHTML = `<img src="${prevUrl}" alt="${escapeHtml(a.name)}" style="max-width:100%;max-height:52vh;object-fit:contain;display:block">`;
  } else if (TEXT_EXTS.includes(a.ext)) {
    showUnityText(u.src, guid, a);
  } else {
    preview.innerHTML = `<div class="no-preview">[${(a.ext || "").toUpperCase()}] — use Download to inspect this asset</div>`;
  }
}

async function showUnityText(src, guid, a) {
  const preview = document.getElementById("modalPreview");
  preview.innerHTML = `<div style="color:var(--muted);padding:1rem">Loading…</div>`;
  try {
    const resp = await fetch(API + "/api/unitypackage/file?" + unityQuery(src) + "&guid=" + guid);
    if (!resp.ok) throw new Error(resp.status);
    let text = await resp.text();
    if (text.length > 400000) text = text.slice(0, 400000) + "\n\n… (truncated)";
    preview.innerHTML = `<pre class="text-preview">${escapeHtml(text)}</pre>`;
  } catch (e) {
    preview.innerHTML = `<div class="no-preview">Could not load this asset as text.</div>`;
  }
}

// ---------- Plain text preview (Unity YAML, scripts, etc.) ----------

async function showTextPreview(url, fileName, assetPath, insideZip) {
  const preview = document.getElementById("modalPreview");
  const meta = document.getElementById("modalMeta");
  document.getElementById("modalTitle").textContent = friendly_name(fileName);
  preview.innerHTML = `<div style="color:var(--muted);padding:1rem">Loading text…</div>`;
  try {
    const resp = await fetch(url);
    if (!resp.ok) throw new Error(resp.status);
    let text = await resp.text();
    if (text.length > 400000) text = text.slice(0, 400000) + "\n\n… (truncated)";
    preview.innerHTML = `<pre class="text-preview">${escapeHtml(text)}</pre>`;
    if (assetPath) {
      currentAsset = { file_name: fileName, rel_path: assetPath, file_ext: fileName.substring(fileName.lastIndexOf(".")), friendly_name: friendly_name(fileName) };
    }
    meta.innerHTML = `
      <p><b>File:</b> ${escapeHtml(fileName)}</p>
      ${insideZip ? `<p><b>Inside:</b> ${escapeHtml(insideZip)}</p>` : ""}
      <p style="margin-top:.5rem"><button class="btn small" onclick="copyPath()">Copy Path</button></p>
    `;
  } catch (e) {
    preview.innerHTML = `<div class="no-preview">Could not load text file.</div>`;
    console.error(e);
  }
}

// ---------- Hover animation preview for model/animation cards ----------
// Loads the FBX straight out of the zip on hover and plays its first clip,
// so you can see what an animation does without opening it.
let hoverRenderer = null, hoverScene = null, hoverCamera = null, hoverMixer = null;
let hoverRAF = null, hoverTimer = null, hoverPanel = null, hoverLoadedKey = null;
let hoverClock = null;

// Rendered posters from actual models (generated on hover, kept for the session)
const posterCache = new Map();

function posterHtml(key) {
  const p = posterCache.get(key);
  return p ? `<img class="zip-card-img poster-img" src="${p}" alt="">` : "";
}

function applyCardPoster(card, dataUrl) {
  const thumb = card.querySelector(".zip-card-thumb, .asset-thumb");
  if (!thumb) return;
  let img = thumb.querySelector(".poster-img");
  if (!img) {
    img = document.createElement("img");
    img.className = "zip-card-img poster-img";
    img.alt = "";
    thumb.appendChild(img);
  }
  img.src = dataUrl;
}

function getHoverPanel() {
  if (hoverPanel && document.body.contains(hoverPanel)) return hoverPanel;
  hoverPanel = document.createElement("div");
  hoverPanel.id = "hoverPreview";
  hoverPanel.innerHTML = `<div class="hover-preview-head" id="hoverPreviewLabel"></div><canvas id="hoverCanvas" width="256" height="256"></canvas>`;
  document.body.appendChild(hoverPanel);
  return hoverPanel;
}

function hideHoverPreview() {
  if (hoverTimer) { clearTimeout(hoverTimer); hoverTimer = null; }
  if (hoverMixer) hoverMixer.stopAllAction();
  hoverLoadedKey = null;
  if (hoverPanel) hoverPanel.classList.remove("show");
}

function disposeHoverPreview() {
  hideHoverPreview();
  if (hoverRAF) { cancelAnimationFrame(hoverRAF); hoverRAF = null; }
  if (hoverMixer) { hoverMixer.stopAllAction(); hoverMixer = null; }
  if (hoverRenderer) { hoverRenderer.dispose(); hoverRenderer = null; }
  hoverScene = null; hoverCamera = null; hoverClock = null;
}

function showHoverPreview(card) {
  if (hoverLoadedKey) return; // already previewing something
  const url = card.getAttribute("data-model-url");
  const key = card.getAttribute("data-poster-key") || url;
  if (!url) return;
  // Avoid pulling a 30MB+ mesh just because the pointer crossed a card.
  const size = Number(card.dataset.modelSize || card.getAttribute("data-model-size") || 0);
  if (size > HOVER_3D_MAX_BYTES) {
    if (!card.dataset.bigModelHint) {
      card.dataset.bigModelHint = "1";
      toast("Large 3D model — open the asset to inspect it.");
    }
    return;
  }
  const name = card.getAttribute("data-name") || card.getAttribute("title") || "Preview";
  const panel = getHoverPanel();
  const rect = card.getBoundingClientRect();
  let left = rect.right + 12;
  if (left + 268 > window.innerWidth) left = Math.max(8, rect.left - 268);
  let top = Math.min(window.innerHeight - 300, Math.max(8, rect.top));
  panel.style.left = left + "px";
  panel.style.top = top + "px";
  panel.querySelector("#hoverPreviewLabel").textContent = friendly_name(String(name).split("/").pop());
  panel.classList.add("show");

  if (hoverTimer) clearTimeout(hoverTimer);
  hoverTimer = setTimeout(() => loadHoverModel(url, card.getAttribute("data-ext") || ".fbx", key, card), 350);
}

function loadHoverModel(url, ext, key, card) {
  if (hoverLoadedKey === key) return;
  hoverLoadedKey = key;
  if (!window.DEX || !window.DEX.THREE) return;
  const THREE = window.DEX.THREE;
  const panel = getHoverPanel();
  const canvas = panel.querySelector("#hoverCanvas");
  if (!canvas) return;

  if (!hoverRenderer) {
    hoverRenderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
    hoverRenderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    hoverRenderer.setSize(256, 256, false);
    hoverRenderer.setClearColor(0x1e293b, 1);
    if (THREE.ACESFilmicToneMapping !== undefined) {
      hoverRenderer.toneMapping = THREE.ACESFilmicToneMapping;
      hoverRenderer.toneMappingExposure = 1.1;
    }
  }
  hoverScene = new THREE.Scene();
  softenLights(THREE, hoverScene);
  hoverCamera = new THREE.PerspectiveCamera(45, 1, 0.1, 1000);
  hoverCamera.position.set(3, 2, 5);

  const loader = ext === ".fbx" ? new window.DEX.FBXLoader()
    : ext === ".obj" ? new window.DEX.OBJLoader()
    : new window.DEX.GLTFLoader();

  loader.load(url, (object) => {
    if (hoverLoadedKey !== key) return; // user moved on
    let mesh = object.scene || object;
    mesh.traverse(o => { if (o.isMesh) o.frustumCulled = false; });

    const hint = card ? (card.getAttribute("data-name") || card.dataset.zip3d ||
      card.getAttribute("data-zip") || "") : "";
    const fallbackMat = clayMaterial(THREE, hint);
    // Always use the clay material for previews: FBX textures often aren't
    // embedded and would render black/transparent.
    mesh.traverse(o => {
      if (o.isMesh || o.isSkinnedMesh) {
        o.material = fallbackMat;
      }
    });
    hoverScene.add(mesh);

    // frame camera on geometry or bones
    mesh.updateMatrixWorld(true);
    const box = new THREE.Box3();
    let hasGeo = false;
    mesh.traverse(o => { if ((o.isMesh || o.isSkinnedMesh) && o.geometry && o.geometry.attributes && o.geometry.attributes.position && o.geometry.attributes.position.count > 2) hasGeo = true; });
    if (!hasGeo) {
      const helper = new THREE.SkeletonHelper(mesh);
      helper.material.linewidth = 2;
      helper.material.color = new THREE.Color(0x38bdf8);
      helper.material.depthTest = false;
      hoverScene.add(helper);
    }
    if (hasGeo) {
      box.setFromObject(mesh);
    } else {
      const pts = [];
      mesh.traverse(o => { if (o.isBone) { const p = new THREE.Vector3(); o.getWorldPosition(p); pts.push(p); } });
      if (pts.length) pts.forEach(p => box.expandByPoint(p)); else box.setFromObject(mesh);
    }
    const size = box.getSize(new THREE.Vector3());
    const center = box.getCenter(new THREE.Vector3());
    let maxDim = Math.max(size.x, size.y, size.z);
    if (!isFinite(maxDim) || maxDim <= 0) maxDim = 2;
    const dist = maxDim * 1.45;
    const up = (size.y >= size.z && size.y >= size.x) ? "y" : (size.z >= size.x ? "z" : "x");
    if (up === "z") {
      hoverCamera.up.set(0, 0, 1);
      hoverCamera.position.set(center.x + dist * 0.72, center.y + dist * 0.55, center.z + dist * 0.15);
    } else if (up === "x") {
      hoverCamera.up.set(1, 0, 0);
      hoverCamera.position.set(center.x + dist * 0.15, center.y + dist * 0.55, center.z + dist * 0.72);
    } else {
      hoverCamera.position.set(center.x + dist * 0.35, center.y + dist * 0.12, center.z + dist);
    }
    hoverCamera.near = Math.max(0.001, maxDim / 1000);
    hoverCamera.far = maxDim * 100;
    hoverCamera.updateProjectionMatrix();
    hoverCamera.lookAt(center);

    const anims = object.animations || [];
    if (anims.length) {
      hoverMixer = new THREE.AnimationMixer(mesh);
      hoverClock = new THREE.Clock();
      hoverMixer.clipAction(anims[0]).play();
    }

    // Capture a real poster frame immediately (used as this card's thumbnail)
    if (card && !posterCache.has(key)) {
      try {
        hoverRenderer.render(hoverScene, hoverCamera);
        const dataUrl = hoverRenderer.domElement.toDataURL("image/png");
        posterCache.set(key, dataUrl);
        applyCardPoster(card, dataUrl);
      } catch (e) { /* ignore capture errors */ }
    }

    const tick = () => {
      if (hoverLoadedKey !== key || !hoverPanel.classList.contains("show")) { hoverRAF = null; return; }
      if (hoverMixer && hoverClock) hoverMixer.update(hoverClock.getDelta());
      hoverRenderer.render(hoverScene, hoverCamera);
      hoverRAF = requestAnimationFrame(tick);
    };
    if (hoverRAF) cancelAnimationFrame(hoverRAF);
    hoverRAF = requestAnimationFrame(tick);
  }, undefined, () => { /* silently ignore load errors */ });
}

async function ensureZipModel(card) {
  if (card.dataset.modelUrl) return true;
  if (card.dataset.zip3dNone || card.dataset.modelLoading) return false;
  card.dataset.modelLoading = "1";
  const zip = card.dataset.zip3d;
  try {
    const info = await api("/api/zip/model?path=" + encodeURIComponent(zip));
    if (info && info.member) {
      card.dataset.modelUrl = API + "/api/zip/file?path=" + encodeURIComponent(zip) +
        "&member=" + encodeURIComponent(info.member);
      card.dataset.posterKey = "zipcard::" + zip;
      card.dataset.ext = info.ext || ".fbx";
      card.dataset.name = info.member.split("/").pop();
      card.dataset.modelSize = String(info.size || 0);
      card.dataset.modelGroup = isVegetation(info.member || zip)
        ? modelFamilyKey(zip) : modelGroupKey(zip);
    } else {
      card.dataset.zip3dNone = "1";
      card.classList.remove("has-hover");
      const hint = card.querySelector(".hover-hint");
      if (hint) hint.remove();
    }
  } catch (e) {
    card.dataset.zip3dNone = "1";
    card.classList.remove("has-hover");
    const hint = card.querySelector(".hover-hint");
    if (hint) hint.remove();
  }
  delete card.dataset.modelLoading;
  return !!card.dataset.modelUrl;
}

// ---------- Background 3D posters for visible zip cards ----------
let posterRenderer = null;
let autoQueue = [];
let autoRunning = false;
let autoModels = 0;
let autoAttempts = 0;
// Auto-poster rendering is deliberately conservative: some FBX files are 30MB+
// and parsing them on the main thread makes the grid unresponsive. Cards whose
// model is too large keep their server-rendered 3D cover (mesh/sibling preview)
// and still get the interactive 3D preview on hover.
const AUTO_3D_LIMIT = 8;
const AUTO_3D_ATTEMPTS = 40;
const AUTO_3D_MAX_BYTES = 12 * 1024 * 1024;
const HOVER_3D_MAX_BYTES = 24 * 1024 * 1024;
const posterGroupCache = new Map();

// builtin/hdrp/urp (and high/low/medium/nanite) of one asset share a model;
// render it once and reuse the poster for the sibling cards.
function modelGroupKey(zip) {
  const path = String(zip || "").replace(/\.(zip|rar)$/i, "");
  const stripped = path.replace(/[_\-. ](builtin|hdrp|urp|high|low|medium|nanite|standard|mobile|ue\d*|unity\d*)+$/i, "");
  return "grp::" + (stripped || path).toLowerCase();
}

// Cross-platform family key: Unity and Unreal versions of one asset share a
// textured render, so an Unreal-only zip can use its Unity sibling's poster.
function modelFamilyKey(zip) {
  let path = String(zip || "").replace(/\.(zip|rar)$/i, "");
  path = path.replace(/[\\/](unity|unreal)[\\/]/i, "/");
  path = path.replace(/[_\-. ](builtin|hdrp|urp|high|low|medium|nanite|standard|mobile|ue\d*|unity\d*)+$/i, "");
  return "fam::" + path.toLowerCase();
}

function nextIdle() {
  return new Promise(resolve => {
    if (window.requestIdleCallback) window.requestIdleCallback(() => resolve(), { timeout: 1200 });
    else setTimeout(resolve, 150);
  });
}

function isVegetation(hint) {
  return /(tree|leaf|leav|foliage|plant|bush|shrub|grass|fern|pine|birch|maple|palm|conifer|forest|ivy|vine|canopy|needle)/i.test(String(hint || ""));
}

function clayMaterial(THREE, hint) {
  const veg = isVegetation(hint);
  return new THREE.MeshStandardMaterial({
    color: veg ? 0xa3bf8c : 0xb9c4d3,
    roughness: 0.92, metalness: 0.0,
    emissive: veg ? 0x2a3a25 : 0x223044,
    emissiveIntensity: 0.18,
  });
}

function softenLights(THREE, scene) {
  // Old settings summed to ~3.0 ambient/hemisphere light and clipped pale
  // geometry to flat white. Keep the form readable instead.
  scene.add(new THREE.HemisphereLight(0xffffff, 0x334155, 1.0));
  scene.add(new THREE.AmbientLight(0xffffff, 0.5));
  const d1 = new THREE.DirectionalLight(0xffffff, 1.35); d1.position.set(5, 10, 7); scene.add(d1);
  const d2 = new THREE.DirectionalLight(0xffffff, 0.6); d2.position.set(-6, 4, 6); scene.add(d2);
}

function ensurePosterRenderer(THREE) {
  if (posterRenderer) return;
  const canvas = document.createElement("canvas");
  canvas.width = 256;
  canvas.height = 256;
  canvas.style.display = "none";
  document.body.appendChild(canvas);
  posterRenderer = new THREE.WebGLRenderer({ canvas, antialias: true, preserveDrawingBuffer: true });
  posterRenderer.setPixelRatio(1);
  posterRenderer.setSize(256, 256, false);
  posterRenderer.setClearColor(0x1e293b, 1);
  if (THREE.ACESFilmicToneMapping !== undefined) {
    posterRenderer.toneMapping = THREE.ACESFilmicToneMapping;
    posterRenderer.toneMappingExposure = 1.1;
  }
}

function loadModelObject(THREE, url, ext) {
  return new Promise((resolve) => {
    const loader = ext === ".fbx" ? new window.DEX.FBXLoader()
      : ext === ".obj" ? new window.DEX.OBJLoader()
      : new window.DEX.GLTFLoader();
    let done = false;
    const timer = setTimeout(() => finish(null), 20000);
    function finish(val) {
      if (done) return;
      done = true;
      clearTimeout(timer);
      resolve(val);
    }
    loader.load(url, (object) => finish(object), undefined, () => finish(null));
  });
}

function loadTexture(THREE, url) {
  return new Promise((resolve) => {
    new THREE.TextureLoader().load(url, (tex) => resolve(tex), undefined, () => resolve(null));
  });
}

function captureObject(THREE, object) {
  const scene = new THREE.Scene();
  softenLights(THREE, scene);
  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 1000);
  const mesh = object.scene || object;
  mesh.traverse(o => { if (o.isMesh) o.frustumCulled = false; });
  scene.add(mesh);
  mesh.updateMatrixWorld(true);
  const box = new THREE.Box3();
  let hasGeo = false;
  mesh.traverse(o => {
    if ((o.isMesh || o.isSkinnedMesh) && o.geometry && o.geometry.attributes &&
        o.geometry.attributes.position && o.geometry.attributes.position.count > 2) hasGeo = true;
  });
  if (hasGeo) {
    box.setFromObject(mesh);
  } else {
    const pts = [];
    mesh.traverse(o => { if (o.isBone) { const p = new THREE.Vector3(); o.getWorldPosition(p); pts.push(p); } });
    if (pts.length) pts.forEach(p => box.expandByPoint(p)); else box.setFromObject(mesh);
    const helper = new THREE.SkeletonHelper(mesh);
    helper.material.linewidth = 2;
    helper.material.color = new THREE.Color(0x38bdf8);
    scene.add(helper);
  }
  const size = box.getSize(new THREE.Vector3());
  const center = box.getCenter(new THREE.Vector3());
  let maxDim = Math.max(size.x, size.y, size.z);
  if (!isFinite(maxDim) || maxDim <= 0) maxDim = 2;
  const dist = maxDim * 1.45;
  // Unity tree FBX files are Z-up; looking along Z shows the canopy from above.
  // Pick the tallest axis as "up" so the trunk is vertical in the poster.
  const up = (size.y >= size.z && size.y >= size.x) ? "y" : (size.z >= size.x ? "z" : "x");
  if (up === "z") {
    camera.up.set(0, 0, 1);
    camera.position.set(center.x + dist * 0.72, center.y + dist * 0.55, center.z + dist * 0.15);
  } else if (up === "x") {
    camera.up.set(1, 0, 0);
    camera.position.set(center.x + dist * 0.15, center.y + dist * 0.55, center.z + dist * 0.72);
  } else {
    camera.position.set(center.x + dist * 0.35, center.y + dist * 0.12, center.z + dist);
  }
  camera.near = Math.max(0.001, maxDim / 1000);
  camera.far = maxDim * 100;
  camera.updateProjectionMatrix();
  camera.lookAt(center);
  posterRenderer.render(scene, camera);
  let data = null;
  try { data = posterRenderer.domElement.toDataURL("image/png"); } catch (e) { data = null; }
  scene.traverse(o => {
    if (o.geometry) o.geometry.dispose();
    if (o.material) {
      const mats = Array.isArray(o.material) ? o.material : [o.material];
      mats.forEach(m => {
        if (m.map) m.map.dispose();
        m.dispose();
      });
    }
  });
  return data;
}

async function renderModelPoster(url, ext, hint) {
  if (!window.DEX || !window.DEX.THREE) return null;
  const THREE = window.DEX.THREE;
  ensurePosterRenderer(THREE);
  const object = await loadModelObject(THREE, url, ext);
  if (!object) return null;
  const clay = clayMaterial(THREE, hint);
  object.traverse(o => { if (o.isMesh || o.isSkinnedMesh) o.material = clay; });
  return captureObject(THREE, object);
}

// Vegetation FBX files use alpha-mapped leaf cards. Clay material turns those
// cards into opaque green shards, so use the pack's real base-colour textures
// (with alpha cut-out) instead. If the textures can't be found, keep the
// server-rendered cover rather than showing a broken clay render.
async function renderVegetationPoster(url, ext, zip) {
  if (!window.DEX || !window.DEX.THREE) return null;
  const THREE = window.DEX.THREE;
  ensurePosterRenderer(THREE);
  const base = API + "/api/zip/texture?path=" + encodeURIComponent(zip);
  const [leaf, bark, object] = await Promise.all([
    loadTexture(THREE, base + "&kind=leaf"),
    loadTexture(THREE, base + "&kind=bark"),
    loadModelObject(THREE, url, ext),
  ]);
  if (!object || !leaf) return null;
  const leafMat = new THREE.MeshStandardMaterial({
    map: leaf, roughness: 0.9, metalness: 0.0,
    side: THREE.DoubleSide, alphaTest: 0.35, transparent: false,
  });
  const barkMat = new THREE.MeshStandardMaterial({
    map: bark || null, color: bark ? 0xffffff : 0x8a6f55,
    roughness: 0.95, metalness: 0.0,
  });
  const isLeafMat = (m) => /(leav|leaf|foliage|needle|canopy)/i.test((m && m.name) || "");
  for (const tex of [leaf, bark]) {
    if (!tex) continue;
    if (THREE.SRGBColorSpace !== undefined) tex.colorSpace = THREE.SRGBColorSpace;
    else if (THREE.sRGBEncoding !== undefined) tex.encoding = THREE.sRGBEncoding;
  }
  object.traverse(o => {
    if (!(o.isMesh || o.isSkinnedMesh)) return;
    if (Array.isArray(o.material)) o.material = o.material.map(m => isLeafMat(m) ? leafMat : barkMat);
    else o.material = isLeafMat(o.material) ? leafMat : barkMat;
  });
  return captureObject(THREE, object);
}

function applyFamilyPoster(famKey, data) {
  if (!famKey) return;
  document.querySelectorAll("#bResults .asset-card[data-zip3d]").forEach(c => {
    if (modelFamilyKey(c.dataset.zip3d) !== famKey) return;
    const key = "zipcard::" + c.dataset.zip3d;
    c.dataset.posterKey = key;
    posterCache.set(key, data);
    applyCardPoster(c, data);
  });
}

async function pumpAutoPosters() {
  if (autoRunning) return;
  autoRunning = true;
  while (autoQueue.length) {
    const card = autoQueue.shift();
    if (!card || !card.isConnected) continue;
    delete card.dataset.autoQueued;
    if (autoModels >= AUTO_3D_LIMIT || autoAttempts >= AUTO_3D_ATTEMPTS) continue;
    try {
      const key0 = card.dataset.posterKey;
      if (key0 && posterCache.has(key0)) continue;
      const veg = isVegetation(card.dataset.name || card.dataset.zip3d || "");
      const famKey = veg ? modelFamilyKey(card.dataset.zip3d) : null;
      // An Unreal-only zip can reuse the textured render from its Unity sibling.
      if (famKey && posterGroupCache.has(famKey)) {
        const cached = posterGroupCache.get(famKey);
        card.dataset.posterKey = "zipcard::" + card.dataset.zip3d;
        posterCache.set(card.dataset.posterKey, cached);
        applyCardPoster(card, cached);
        continue;
      }
      autoAttempts++;
      const ok = await ensureZipModel(card);
      if (!ok) continue;
      const key = card.dataset.posterKey;
      if (posterCache.has(key)) continue;

      // Never auto-download a huge FBX in the background. The static cover is
      // already a 3D preview; hover can still load the interactive model.
      if (Number(card.dataset.modelSize || 0) > AUTO_3D_MAX_BYTES) continue;

      const group = card.dataset.modelGroup;
      if (group && posterGroupCache.has(group)) {
        const cached = posterGroupCache.get(group);
        posterCache.set(key, cached);
        applyCardPoster(card, cached);
        continue;
      }

      await nextIdle();
      if (!card.isConnected) continue;
      const data = veg
        ? await renderVegetationPoster(card.dataset.modelUrl, card.dataset.ext || ".fbx", card.dataset.zip3d)
        : await renderModelPoster(card.dataset.modelUrl, card.dataset.ext || ".fbx",
          card.dataset.name || card.dataset.zip3d || "");
      if (data) {
        // Only successful renders count toward the cap, so a few unloadable
        // models cannot starve the rest of the grid.
        autoModels++;
        posterCache.set(key, data);
        if (group) posterGroupCache.set(group, data);
        applyCardPoster(card, data);
        if (veg) applyFamilyPoster(group || famKey, data);
      }
    } catch (e) { /* ignore */ }
  }
  autoRunning = false;
}

function queueAutoCard(card) {
  if (!card || card.dataset.autoQueued) return;
  const key = card.dataset.posterKey;
  if (key && posterCache.has(key)) return;
  card.dataset.autoQueued = "1";
  autoQueue.push(card);
}

function autoRenderZipThumbs() {
  if (autoModels >= AUTO_3D_LIMIT || autoAttempts >= AUTO_3D_ATTEMPTS) return;
  const cards = Array.from(document.querySelectorAll("#bResults .asset-card[data-zip3d]"));
  if (!cards.length) return;
  // Only queue cards that are actually on screen. Off-screen cards are handled
  // by the intersection observer when the user scrolls, so a search never
  // starts downloading a whole page of large models at once.
  const vh = window.innerHeight || 800;
  const visible = [];
  cards.forEach(card => {
    const r = card.getBoundingClientRect();
    if (r.bottom > -100 && r.top < vh + 100) visible.push(card);
  });
  visible.forEach(queueAutoCard);
  pumpAutoPosters();

  if (!("IntersectionObserver" in window)) return;
  const io = new IntersectionObserver((entries) => {
    for (const en of entries) {
      if (!en.isIntersecting) continue;
      io.unobserve(en.target);
      queueAutoCard(en.target);
    }
    pumpAutoPosters();
  }, { rootMargin: "240px" });
  cards.forEach(c => {
    if (!(c.dataset.posterKey && posterCache.has(c.dataset.posterKey))) io.observe(c);
  });
}

// Event delegation: hover any model/animation card
document.addEventListener("mouseover", (e) => {
  const card = e.target.closest && e.target.closest(".zip-card.has-hover, .asset-card.has-hover");
  if (!card || (e.relatedTarget && card.contains(e.relatedTarget))) return;
  if (card.dataset.zip3d && !card.dataset.modelUrl) {
    if (card.dataset.zip3dNone) return;
    ensureZipModel(card).then(ok => {
      if (ok && card.matches(":hover")) showHoverPreview(card);
    });
  } else {
    showHoverPreview(card);
  }
});
document.addEventListener("mouseout", (e) => {
  const card = e.target.closest && e.target.closest(".zip-card.has-hover, .asset-card.has-hover");
  if (card && (!e.relatedTarget || !card.contains(e.relatedTarget))) hideHoverPreview();
});

function closeModal() {
  document.getElementById("assetModal").style.display = "none";
  document.getElementById("modalPreview").innerHTML = "";
  document.getElementById("modalMeta").innerHTML = "";
  currentAsset = null;
  currentPackAssets = null;
  const audio = document.querySelector("#modalPreview audio");
  if (audio) { audio.pause(); audio.src = ""; }
  if (threeMixer) {
    threeMixer.stopAllAction();
    threeMixer = null;
  }
  isAnimating = false;
  if (threeRenderer) {
    threeRenderer.dispose();
    threeRenderer = null;
  }
  threeScene = null;
  threeCamera = null;
  threeControls = null;
  threeClock = null;
  threeClipActions = [];
  animControlsWired = false;  // reset so controls rewire on next open
  disposeHoverPreview();
  resetModalBack();
}

async function copyPath() {
  if (!currentAsset) return;
  const ok = await copyToClipboard(currentAsset.rel_path);
  toast(ok ? "Path copied: " + currentAsset.rel_path : "Failed to copy path");
}

async function generatePromptFromCurrent() {
  if (!currentAsset) return;
  try {
    const d = await api(`/api/prompt/${currentAsset.id || 0}?project_type=unity`);
    const ok = await copyToClipboard(d.prompt);
    toast(ok ? "AI prompt copied" : "Could not copy prompt");
  } catch (e) {
    toast("Could not copy prompt");
  }
}

// Close modal when clicking outside
window.onclick = function(event) {
  const modal = document.getElementById("assetModal");
  if (event.target === modal) closeModal();
};

// ---------- Asset card click: open pack info card ----------

async function openAsset(id) {
  try {
    const a = await api(`/api/assets/${id}`);
    currentAsset = a;
    resetModalBack();
    await openPack(a.pack_name);
  } catch (e) {
    document.getElementById("modalTitle").textContent = "Error";
    document.getElementById("modalPreview").innerHTML = '<div style="color:var(--danger)">Failed to load asset.</div>';
  }
}

// ---------- Init ----------

function init() {
  const app = document.getElementById("app");
  app.appendChild(buildBrowseView());
  app.appendChild(buildScanView());
  app.appendChild(buildAddView());
  app.appendChild(buildAiView());
  app.appendChild(buildStudioView());
  showView("browse");
  detectUsb();
  loadFilterOptions();  // populate category/source checkboxes from full catalog
  if (typeof studioApplyHash === "function" && !studioApplyHash()) {
    // no deep link: stay on Browse
  }
}

function detectUsb() {
  const label = document.getElementById("usbLabel");
  fetch(API + "/health").then(r => r.json()).then(d => {
    label.textContent = "USB: " + d.usb_root;
  }).catch(() => {
    label.textContent = "USB: API not running";
  });
}

// Robust clipboard copy
async function copyToClipboard(text) {
  if (!text) return false;
  try {
    if (navigator.clipboard && window.isSecureContext) {
      await navigator.clipboard.writeText(text);
      return true;
    }
  } catch (e) {}
  try {
    const ta = document.createElement("textarea");
    ta.value = text;
    ta.setAttribute("readonly", "");
    ta.style.position = "absolute";
    ta.style.left = "-9999px";
    document.body.appendChild(ta);
    ta.select();
    ta.setSelectionRange(0, ta.value.length);
    const ok = document.execCommand("copy");
    document.body.removeChild(ta);
    return ok;
  } catch (e) {
    return false;
  }
}

async function copyText(text) {
  const ok = await copyToClipboard(text);
  toast(ok ? "Copied to clipboard" : "Failed to copy");
}

init();


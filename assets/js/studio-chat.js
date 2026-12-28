/*
 * Cinti DEX - Studio chat: talk a game through with the AI, check the
 * template it fills in, let it build, play the result. One screen, no page
 * changes, at most one main button.
 *
 * Loaded after studio.js; function declarations only, like the other Studio
 * panel scripts. State lives in studioState.chat; the server owns everything
 * that matters (GET /api/studio-chat/{id} returns the whole view).
 *
 * The page skeleton is written once per chat. After that every update patches
 * only the part that changed, so the text box, the scroll position, open
 * sections and playing videos are never touched by polling.
 */

// ---------------------------------------------------------------------------
// Small helpers
// ---------------------------------------------------------------------------

function studioChatIcon(name) {
  const paths = {
    check: `<path d="M5 12.5l4.5 4.5L19 7.5"/>`,
    heart: `<path d="M12 20.5C7 16.6 3 13.200 3 9A4.700 4.700 0 0 1 12 7a4.700 4.700 0 0 1 9 2c0 4.200-4 7.600-9 11.500z"/>`,
    expand: `<path d="M4 10V4h6M20 14v6h-6M4 4l6.500 6.500M20 20l-6.500-6.500"/>`,
    send: `<path d="M12 19V5M5.500 11.500L12 5l6.500 6.500"/>`,
    back: `<path d="M14.500 5.500L8 12l6.500 6.500"/>`,
    down: `<path d="M12 5v14M5.500 12.500L12 19l6.500-6.500"/>`,
    open: `<path d="M6 9.500l6 6 6-6"/>`,
    close: `<path d="M6 6l12 12M18 6L6 18"/>`,
    clip: `<path d="M20 11.500l-8.300 8.300a5.300 5.300 0 0 1-7.500-7.500l8.600-8.600a3.500 3.500 0 0 1 5 5l-8.500 8.500a1.700 1.700 0 0 1-2.500-2.500l7.700-7.700"/>`,
    paper: `<path d="M14 3H6v18h12V7zM14 3v4h4M9 12h6M9 16h6"/>`,
    warn: `<path d="M12 8v5.500M12 16.600v.400M12 3.500L2.500 20h19z"/>`,
    box: `<path d="M3.500 4.500h17v4h-17zM5 8.500V20h14V8.500M10 12.500h4"/>`,
    bin: `<path d="M4 6.500h16M9 6.500V4h6v2.500M6.500 6.500L7.500 20h9l1-13.500M10.500 10.500v5.500M13.500 10.500v5.500"/>`,
    clock: `<circle cx="12" cy="12" r="9"/><path d="M12 7v5.200l3.400 2"/>`
  };
  return `<svg class="dsc-icon" viewBox="0 0 24 24" aria-hidden="true">${paths[name] || ""}</svg>`;
}

// Escaped text with the little formatting an AI reply uses: paragraphs,
// lists, headings and **bold**. Everything else stays plain text.
function studioChatText(text) {
  const inline = (line) => studioEsc(line).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  const out = [];
  let list = null;
  let para = [];
  const flush = () => {
    if (para.length) out.push(`<p>${para.join("<br>")}</p>`);
    if (list) out.push(`<${list.tag}>${list.items.map((item) => `<li>${item}</li>`).join("")}</${list.tag}>`);
    para = [];
    list = null;
  };
  String(text == null ? "" : text).split(/\r?\n/).forEach((raw) => {
    const line = raw.trim();
    const item = line.match(/^(?:([-*•])|(\d+)[.)])\s+(.*)$/);
    const heading = line.match(/^(#{1,4})\s+(.*)$/);
    if (!line) {
      flush();
    } else if (heading) {
      flush();
      out.push(`<h4>${inline(heading[2])}</h4>`);
    } else if (item) {
      const tag = item[1] ? "ul" : "ol";
      if (!list || list.tag !== tag) { flush(); list = { tag, items: [] }; }
      list.items.push(inline(item[3]));
    } else {
      if (list) flush();
      para.push(inline(line));
    }
  });
  flush();
  return out.join("");
}

function studioChatAgo(iso) {
  const then = Date.parse(iso || "");
  if (!then) return "";
  const minutes = Math.round((Date.now() - then) / 60000);
  if (minutes < 1) return "just now";
  if (minutes < 60) return minutes === 1 ? "a minute ago" : `${minutes} minutes ago`;
  const hours = Math.round(minutes / 60);
  if (hours < 24) return hours === 1 ? "an hour ago" : `${hours} hours ago`;
  const days = Math.round(hours / 24);
  if (days < 14) return days === 1 ? "yesterday" : `${days} days ago`;
  return "on " + new Date(then).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
}

function studioChatMoney(value) {
  const amount = Number(value || 0);
  if (amount > 0 && amount < 0.01) return "less than 1 cent";
  return "$" + (Number.isInteger(amount) ? amount : amount.toFixed(2));
}

// On a small screen the same sum as in the long line: what the build has cost, once there is one.
function studioChatSum(view) {
  const run = view.run || {};
  return ["building", "done"].includes(view.stage) && run.cost_usd != null ? run.cost_usd : (view.money || {}).spent_usd;
}

// The same words for money everywhere: under the text box and next to the build.
function studioChatSpent(value, limit) {
  return `Spent on building: ${studioChatMoney(value)}${limit ? ` of ${studioChatMoney(limit)}` : ""}`;
}

// What went wrong, in words the person can use. Server messages are already
// written for people; anything that is not gets a plain sentence instead.
function studioChatProblem(err) {
  const message = String((err || {}).message || "");
  const technical = !message || /^API \d+|Traceback|Internal Server Error|^Not Found$|[{}<>]|Error:/.test(message);
  if (!err || !err.status || (technical && [502, 503, 504].includes(err.status))) {
    return "I can't reach DEX right now. Check that DEX is still running, then try again.";
  }
  if (!technical) return message;

  if (err.status === 404) return "I can't find that any more. Reload the page and try again.";
  return "Something went wrong on my side. Nothing is lost. Please try that again.";
}

// A problem in words. When the way out is a command, it stands on its own line
// with a button that copies it.
function studioChatHelpHtml(text) {
  const command = "claude auth login";
  const [before, ...rest] = String(text || "").split(command);
  if (!rest.length) return `<div class="dsc-text">${studioChatText(text)}</div>`;
  const after = rest.join(command).replace(/^[\s.`"']+/, "");
  return `<div class="dsc-text">${studioChatText(before.replace(/[\s`"']+$/, ""))}
    <div class="dsc-command"><code>${command}</code><button type="button" data-do="copy" data-value="${command}">Copy</button></div>
    ${studioChatText(after)}</div>`;
}

// Files come as a full address or as a bare file name of this chat.
function studioChatFileUrl(view, value) {
  const text = String(value || "");
  if (!text) return "";
  if (/^(https?:\/\/|\/(?!\/))/.test(text)) return text;
  const name = text.split(/[\\/]/).pop();
  return `/api/studio-chat/${encodeURIComponent(view.id)}/files/${encodeURIComponent(name)}`;
}

// Write html into el only when it differs from what was written last time.
function studioChatFill(el, html) {
  if (!el || el._dscHtml === html) return false;
  el._dscHtml = html;
  el.innerHTML = html;
  return true;
}

function studioChatEl(id) {
  return document.getElementById(id);
}

// Read (one argument), write, or with an empty value remove. Storage can be
// blocked by the browser; the chat works without it.
function studioChatStored(key, value) {
  try {
    if (value === undefined) return localStorage.getItem(key) || "";
    if (value) localStorage.setItem(key, value);
    else localStorage.removeItem(key);
  } catch (err) { /* private window */ }
  return "";
}

// The page's own words in the language of the talk. The server sends them along; what it does not know stays English.
function studioChatWord(text, number) {
  const words = ((studioState.chat || {}).view || {}).words || {};
  return String(words[text] || text).replace("{0}", number);
}

// Like studioChatFill, for a part people open and work in: what was opened stays open, the keyboard stays where it was.
function studioChatRefill(el, html) {
  if (!el || el._dscHtml === html) return false;
  const at = document.activeElement;
  const place = at && el.contains(at) ? (at.tagName === "SUMMARY" ? { key: at.parentElement.dataset.key } : { does: at.dataset.do, value: at.dataset.value }) : null;
  const menus = !!el.querySelector(".dsc-menus[open]");
  studioChatFill(el, html);
  const open = (studioState.chat || {}).open || {};
  el.querySelectorAll("details").forEach((part) => { part.open = part.dataset.key ? !!open[part.dataset.key] : menus; });
  if (place) {
    const found = Array.from(el.querySelectorAll(place.key ? "summary" : "[data-do]")).find((other) =>
      place.key ? other.parentElement.dataset.key === place.key : other.dataset.do === place.does && other.dataset.value === place.value);
    if (found) found.focus({ preventScroll: true });
  }
  return true;
}

function studioChatIsTouch() {
  return typeof matchMedia === "function" && matchMedia("(pointer: coarse)").matches;
}

// A phone or tablet: the finished game cannot run there. (An iPad says it is a Mac, but it has touch.)
function studioChatIsPhone() {
  const device = typeof navigator === "object" ? navigator : {};
  const name = String(device.userAgent || "");
  return /Android|iPhone|iPad|iPod|Mobile/i.test(name) || (/Macintosh/.test(name) && device.maxTouchPoints > 1);
}

// ---------------------------------------------------------------------------
// Studio home
// ---------------------------------------------------------------------------

// The chat list for the home screen: {chats}, {outdated} when the server is
// older than this page, or {problem}.
async function studioChatList() {
  try {
    const data = await studioFetch("/api/studio-chat?limit=200");
    return { chats: (data && data.chats) || [] };
  } catch (err) {
    if (err.status === 404 || err.status === 405) return { outdated: true };
    return { problem: studioChatProblem(err) };
  }
}

function studioChatOutdatedHtml() {
  return `<div class="dsc-notice" role="alert">
    <h2>DEX was updated</h2>
    <p>DEX was updated. Restart DEX to use the new Studio.</p>
    <p class="dsc-muted">Close DEX, start it again, then come back to this page. Your games are safe.</p>
    <button class="dsc-quiet" type="button" onclick="studioChatHome()">Check again</button>
  </div>`;
}

function studioChatStageStep(stage) {
  return ({ talk: 1, template: 2, building: 3, done: 4 })[stage] || 1;
}

function studioChatHomeHtml(list) {
  const data = list || {};
  if (data.outdated) return `<div class="dsc-home">${studioChatOutdatedHtml()}</div>`;
  const chats = data.chats || [];
  const cards = (list) => list.map((chat) => {
    const name = studioEsc(chat.name || "New game");
    const step = studioChatStageStep(chat.stage);
    // The name stands on the picture; a game without pictures yet has a plain cover.
    const picture = chat.picture_url
      ? `<img src="${studioEsc(chat.picture_url)}" alt="" loading="lazy" onerror="this.remove()">` : "";
    const go = chat.stage === "done" ? "Open" : "Continue";
    const what = [chat.project_id ? "game" : "chat", chat.project_id || chat.id, chat.name || "New game"];
    return `<article class="dsc-card" data-thing="${what[0]}:${studioEsc(what[1])}">
      <div class="dsc-card-pic">${picture}<h3>${name}</h3></div>
      <div class="dsc-card-body">
        <p class="dsc-card-step">${studioEsc(chat.step_label || "Talk it through")} <span class="dsc-muted">${studioEsc(studioChatAgo(chat.updated_at))}</span></p>
        <div class="dsc-pips" role="img" aria-label="Step ${step} of 4">${[1, 2, 3, 4].map((n) =>
          `<i class="${n < step ? "done" : (n === step ? "now" : "")}"></i>`).join("")}</div>
        <div class="dsc-card-foot">
          <button class="dsc-quiet" type="button" data-chat="${studioEsc(chat.id)}" onclick="studioChatOpen(this.dataset.chat)" aria-label="${go} ${name}">${go}</button>
          ${studioAwayHtml(...what)}
        </div>
      </div>
      ${studioTickHtml(...what)}
    </article>`;
  }).join("");
  // Talks from before the new Studio that never became a game stay out of the way.
  const old = chats.filter((chat) => chat.older), games = chats.filter((chat) => !chat.older);
  const folds = studioState.folds, oldOpen = folds.older == null ? !games.length : folds.older;
  const several = chats.length > 1 ? `<button class="dsc-link dsc-choose-several" type="button" onclick="studioSeveral(true)">Choose several</button>` : "";
  // Whoever has games already knows how this works, and wants to see them.
  const about = chats.length
    ? "Tell me your idea and we work it out together. When you say it's right, I build it on my own."
    : "Tell me your idea and we work it out together. I draw how it could look and write down everything the game needs. When you say it's right, I build it on my own, play it to find problems, and come back with the finished game, a fly-through and a trailer.";
  return `<div class="dsc-home">
    <section class="dsc-hero${chats.length ? " short" : ""}">
      <h2>What game do you want to make?</h2>
      <p>${about}</p>
      <button class="dsc-go" id="dsc-start" type="button" onclick="studioChatStart()">Make a game</button>
      <p class="dsc-home-problem" id="dsc-home-problem" role="alert">${studioEsc(data.problem || "")}</p>
    </section>
    <div id="dsc-left"></div>
    ${games.length ? `<section class="dsc-games"><div class="dsc-games-head"><h2>Your games</h2>${several}</div><div class="dsc-cards">${cards(games)}</div></section>`
      : (several ? `<div class="dsc-games-head">${several}</div>` : "")}
    ${old.length ? `<details class="dsc-fold dsc-games" id="dsc-older"${oldOpen ? " open" : ""} ontoggle="studioState.folds.older = this.open"><summary>Older chats (${old.length})</summary><div class="dsc-cards">${cards(old)}</div></details>` : ""}
    <div id="dsc-archive"></div>
  </div>`;
}

// The strip on top of the old project page when the game was made in a chat.
function studioChatStripHtml(chat) {
  if (!chat || !chat.id) return "";
  return `<div class="dsc-strip">
    <p>This is the technical page. You don't need it.</p>
    <button class="dsc-go small" type="button" data-chat="${studioEsc(chat.id)}" onclick="studioChatOpen(this.dataset.chat)">Back to the chat</button>
  </div>`;
}

async function studioChatStart() {
  const button = studioChatEl("dsc-start");
  if (button && button.disabled) return;
  if (button) { button.disabled = true; button.textContent = "Starting…"; }
  try {
    const view = await studioFetch("/api/studio-chat", { method: "POST", body: JSON.stringify({}) });
    studioChatOpen(view.id, { view });
  } catch (err) {
    if (button) { button.disabled = false; button.textContent = "Make a game"; }
    const note = studioChatEl("dsc-home-problem");
    if (note) note.textContent = studioChatProblem(err);
  }
}

// ---------------------------------------------------------------------------
// Open, leave, address
// ---------------------------------------------------------------------------

function studioChatBlank(id) {
  return {
    id, view: null, seq: 0, applied: 0, timer: null, fails: 0,
    busy: "",        // the button that is waiting for the server
    pending: "",     // a message on its way
    carried: [],     // the files that go along with it
    queue: [],       // messages written while another one was on its way
    adding: [],      // files on their way to DEX
    refused: [],     // files DEX can't use, and why
    after: false,    // Send was pressed while a file was still on its way
    problem: "",     // the last thing that didn't work, in plain words
    cap: "",         // the spending limit as typed
    rest: false,     // "Build the rest" was pressed: ask for the limit first
    checked: false,  // the AI that writes the game was just checked again
    open: {},        // the parts of the template they opened: key -> true
    begun: "",       // "Change this: ..." as the page wrote it into the text box
    end: null,       // where the chat ends when the person is there, null while reading further up
    top: 0,          // the last scroll position
    held: null,      // the first line of a long message that the page went to, until they scroll on
    arrived: false,
    size: "",        // the last size of the chat window
    tab: "chat",     // phone only: "chat" or "side"
    count: -1,       // messages already on screen; -1 = nothing painted yet
    missing: ""      // "gone" or "outdated" when the chat can't be opened
  };
}

// Called with the part of the address after #. True when it was a chat
// address, or when DEX was reopened and the person was in a chat last time.
function studioChatApplyHash(hash) {
  const match = String(hash || "").match(/^chat=(.+)$/);
  const id = match ? decodeURIComponent(match[1]) : (hash ? "" : studioChatStored("dex-last-chat"));
  if (!id) return false;
  if (studioState.mode === "chat" && studioState.chat && studioState.chat.id === id) return true;
  studioChatOpen(id, { replace: true });
  return true;
}

function studioChatOpen(id, opts = {}) {
  if (!id) return;
  studioChatStopTimer();
  const chat = studioChatBlank(String(id));
  if (opts.view) chat.view = opts.view;
  studioState.chat = chat;
  studioState.mode = "chat";
  studioChatStored("dex-last-chat", chat.id);
  const hash = "#chat=" + encodeURIComponent(chat.id);
  if (location.hash !== hash) {
    if (opts.replace) history.replaceState(null, "", hash);
    else history.pushState(null, "", hash);
  }
  const studio = document.getElementById("studio");
  if (studio && !studio.classList.contains("active") && typeof showView === "function") {
    showView("studio");           // ends in loadStudio(), which renders this chat
  } else {
    studioChatRender();
  }
  document.querySelectorAll(".nav-btn").forEach((button) => {
    button.classList.toggle("active", button.textContent.trim() === "Studio");
  });
  if (chat.view) studioChatSchedule();
  else studioChatRefresh();
}

function studioChatStopTimer() {
  const chat = studioState.chat;
  if (chat && chat.timer) { clearTimeout(chat.timer); chat.timer = null; }
}

// Back to the rest of DEX. The chat itself lives on the server.
function studioChatLeave() {
  studioChatStopTimer();
  studioState.chat = null;
  studioChatStored("dex-last-chat", null);
  if (document.body.classList.contains("dsc-open")) {
    document.body.classList.remove("dsc-open");
    document.title = document.body.dataset.title || document.title;
  }
}

function studioChatHome() {
  studioChatLeave();
  studioLoadProjects();
}

function studioChatDetails() {
  const view = (studioState.chat || {}).view;
  if (!view || !view.project_id) return;
  studioShowProject(view.project_id);
}

// ---------------------------------------------------------------------------
// Talking to the server
// ---------------------------------------------------------------------------

async function studioChatRequest(path, body) {
  const chat = studioState.chat;
  const seq = ++chat.seq;
  let opts = body === undefined ? {} : { method: "POST", body: JSON.stringify(body) };
  if (typeof Blob === "function" && body instanceof Blob) {
    opts = { method: "POST", body, headers: { "Content-Type": "application/octet-stream", "X-File-Name": encodeURIComponent(body.name || "") } };
  }
  const view = await studioFetch(`/api/studio-chat/${encodeURIComponent(chat.id)}${path}`, opts);
  if (studioState.chat !== chat) return null;         // the person moved on
  chat.fails = 0;
  if (seq > chat.applied && view && view.messages) {  // never paint an older answer over a newer one
    chat.applied = seq;
    chat.view = view;
  }
  return view;
}

function studioChatIsBuilding(view) {
  return view.stage === "building" && !["stopped", "failed", "done"].includes((view.run || {}).status);
}

// The build takes a break by itself and goes on by itself.
function studioChatIsWaiting(view) {
  return view.stage === "building" && (view.run || {}).status === "waiting";
}

function studioChatSchedule() {
  const chat = studioState.chat;
  studioChatStopTimer();
  if (!chat || !chat.view) return;
  const view = chat.view;
  const screen = view.screen || {};
  const live = view.working || studioChatIsBuilding(view) || chat.fails > 0 || screen.busy || screen.status === "drawing" ||
    (view.pictures || []).some((picture) => picture.status === "drawing");
  const calm = chat.fails > 1 || (studioChatIsWaiting(view) && !view.working);
  if (live) chat.timer = setTimeout(studioChatRefresh, calm ? 4000 : 1500);
}

async function studioChatRefresh() {
  const chat = studioState.chat;
  if (!chat) return;
  chat.timer = null;
  if (chat.busy || chat.pending) return;              // that request schedules the next look
  try {
    await studioChatRequest("");
  } catch (err) {
    if (studioState.chat !== chat) return;
    if (err.status === 404) {
      const list = await studioChatList();
      if (studioState.chat !== chat) return;
      chat.view = null;
      chat.missing = list.outdated ? "outdated" : "gone";
      studioChatPaint();
      return;
    }
    chat.fails += 1;
  }
  if (studioState.chat !== chat) return;
  studioChatPaint();
  studioChatSchedule();
  studioChatSendQueued();
}

// One button press: shows the button as busy, then takes the new view or says
// what went wrong right where the person is looking.
async function studioChatAct(name, path, body) {
  const chat = studioState.chat;
  if (!chat || !chat.view || chat.busy) return null;
  chat.busy = name;
  chat.problem = "";
  studioChatPaint();
  let view = null;
  try {
    view = await studioChatRequest(path, body || {});
  } catch (err) {
    chat.problem = studioChatProblem(err);
  }
  chat.busy = "";
  if (studioState.chat !== chat) return null;
  studioChatPaint({ follow: name === "main" || !!chat.problem });
  // The pressed button is often gone now; the keyboard goes on in the text box.
  if (document.activeElement === document.body && !studioChatIsTouch()) studioChatEl("dsc-input").focus({ preventScroll: true });
  studioChatSchedule();

  studioChatSendQueued();
  return view;
}

// ---------------------------------------------------------------------------
// Writing
// ---------------------------------------------------------------------------

function studioChatSubmit(event) {
  if (event) event.preventDefault();
  const input = studioChatEl("dsc-input");
  const chat = studioState.chat;
  if (!input || !(chat || {}).view) return;
  const files = studioChatWaiting(chat);
  const text = input.value.trim() || (files.length || chat.adding.length ? "Have a look at this." : "");
  if (!text) { input.focus(); return; }
  chat.after = chat.adding.length > 0;                // goes out by itself as soon as the last file is there
  if (chat.after) { studioChatPaint(); return; }
  input.value = "";
  studioChatGrow(input);
  chat.refused = [];
  studioChatSay(text, files);
  if (!studioChatIsTouch()) input.focus();
}

async function studioChatSay(text, files = []) {
  const chat = studioState.chat;
  if (!chat || !chat.view) return;
  chat.problem = "";
  chat.tab = "chat";
  studioChatStored("dex-draft-" + chat.id, null);
  // One request at a time. The AI may still be thinking: the server takes the
  // message and answers it next.
  chat.carried = chat.carried.concat(files);
  if (chat.pending || chat.busy) {
    chat.queue.push(text);
    studioChatPaint({ follow: true });
    return;
  }
  const along = chat.carried;
  chat.pending = text;
  studioChatPaint({ follow: true });
  try {
    await studioChatRequest("/say", { text, brought: along.map((item) => item.id) });
    chat.carried = chat.carried.filter((item) => !along.includes(item));
  } catch (err) {
    if (studioState.chat !== chat) return;
    chat.problem = studioChatProblem(err);
    studioChatGiveBack([text].concat(chat.queue));
    chat.queue = [];
    chat.carried = [];                                 // they stand beside the text box again
  }
  chat.pending = "";
  if (studioState.chat !== chat) return;
  studioChatPaint({ follow: true });
  studioChatSchedule();
  studioChatSendQueued();
}

function studioChatSendQueued() {
  const chat = studioState.chat;
  if (!chat || !chat.view || chat.pending || chat.busy || !chat.queue.length) return;
  const text = chat.queue.join("\n");
  chat.queue = [];
  studioChatSay(text);
}

// A message that did not go through returns to the text box, in front of
// anything typed since.
function studioChatGiveBack(texts) {
  const input = studioChatEl("dsc-input");
  if (!input) return;
  const typed = input.value.trim();
  input.value = texts.concat(typed ? [typed] : []).join("\n");
  studioChatGrow(input);
}

function studioChatGrow(input) {
  input.style.height = "auto";
  input.style.height = Math.min(input.scrollHeight + 2, 200) + "px";
}

function studioChatTyped(event) {
  const chat = studioState.chat;
  studioChatGrow(event.target);
  if (chat) studioChatStored("dex-draft-" + chat.id, event.target.value.trim() ? event.target.value : null);
}

function studioChatKey(event) {
  if (event.key !== "Enter" || event.shiftKey || event.isComposing) return;
  event.preventDefault();
  studioChatSubmit();
}

// ---------------------------------------------------------------------------
// Pictures and documents of their own
// ---------------------------------------------------------------------------
// Each file goes to DEX at once and waits beside the text box, on the server too, until a message takes it along.

// What stands beside the text box: everything that is there and not already on its way with a message.
function studioChatWaiting(chat) {
  return ((chat.view || {}).brought || []).filter((item) => !chat.carried.some((other) => other.id === item.id));
}

async function studioChatBring(files, folders = []) {
  const chat = studioState.chat;
  const list = Array.from(files || []);
  if (!chat || !chat.view || !list.length) return;
  chat.tab = "chat";
  chat.refused = [];
  const rows = list.map((file) => ({ file, name: file.name || "Your picture", folder: folders.includes(file.name),
    picture: /^image\/(png|jpeg|webp)$/.test(file.type) ? URL.createObjectURL(file) : "" }));
  chat.adding = chat.adding.concat(rows);
  studioChatPaint();
  for (const row of rows) {                            // one after the other, so they keep their order
    if (studioState.chat !== chat) return;
    try {
      if (row.folder) throw Object.assign(new Error("This is a folder. Open it and drag in the files you want."), { status: 400 });
      if (row.file.size > 25 * 1024 * 1024) throw Object.assign(new Error("This file is too big. Up to 25 MB works."), { status: 400 });
      const view = await studioChatRequest("/brought", row.file);
      if (view && chat.view !== view) await studioChatRequest("");      // a look at the chat was faster and did not have it yet
    } catch (err) {
      let why = studioChatProblem(err);
      const text = row.file.pasted ? await row.file.text() : "";
      if (text && text.length <= 12000 && studioState.chat === chat) {     // as long as a message may be
        studioChatGiveBack([text]);
        why += " Your text is in the box now, so you can send it as a message.";
      }
      chat.refused.push({ name: row.name, why });
    }
    chat.adding = chat.adding.filter((item) => item !== row);
    if (row.picture) URL.revokeObjectURL(row.picture);
    if (studioState.chat === chat) studioChatPaint();
  }
  if (studioState.chat !== chat || chat.adding.length) return;
  const send = chat.after && !chat.refused.length;     // with a file missing they decide again themselves
  chat.after = false;
  if (send) studioChatSubmit();
  else studioChatPaint();
  studioChatSchedule();
}

function studioChatTakeBack(id) {
  const chat = studioState.chat;
  if (!chat || !chat.view) return;
  chat.view.brought = (chat.view.brought || []).filter((item) => item.id !== id);   // gone at once, the server follows
  chat.problem = "";                                  // it may have been about this very file
  studioChatPaint();
  studioChatRequest(`/brought/${encodeURIComponent(id)}/remove`, {}).catch((err) => { chat.problem = studioChatProblem(err); })
    .then(() => { if (studioState.chat === chat) studioChatPaint(); });
  studioChatEl("dsc-input").focus({ preventScroll: true });
}

function studioChatPasted(event) {
  const data = event.clipboardData;
  if (!data || event.target.id === "dsc-cap") return;
  const text = data.getData("text/plain") || "";
  const files = text.trim() ? [] : Array.from(data.files || []);       // copied words can come with a picture of themselves
  // From about a page on it is a document and not a message: notes, or a part of another chat.
  if (text.length >= 1500) files.push(Object.assign(new File([text], "Pasted text.txt", { type: "text/plain" }), { pasted: true }));
  if (!files.length) return;
  event.preventDefault();
  studioChatBring(files);
}

// Dragging files over the chat: the whole screen takes them.
function studioChatDragged(event) {
  if (!Array.from((event.dataTransfer || {}).types || []).includes("Files")) return;
  event.preventDefault();
  const shell = event.currentTarget;
  const leaving = event.type === "dragleave" && !shell.contains(event.relatedTarget);
  shell.toggleAttribute("data-drop", event.type !== "drop" && !leaving && !!(studioState.chat || {}).view);
  if (event.type !== "drop") return;
  const folders = Array.from(event.dataTransfer.items || []).map((item) => item.webkitGetAsEntry && item.webkitGetAsEntry())
    .filter((entry) => entry && entry.isDirectory).map((entry) => entry.name);
  studioChatBring(event.dataTransfer.files, folders);
}

function studioChatPaperHtml(item, extra) {
  return `<button class="dsc-paper" type="button" data-do="paper" data-value="${studioEsc(item.id)}" aria-label="See what I read: ${studioEsc(item.title)}">${studioChatIcon("paper")}
    <span><strong>${studioEsc(item.title)}</strong>${item.note ? `<small>${studioEsc(item.note)}</small>` : ""}</span></button>${extra || ""}`;
}

function studioChatTrayHtml(chat) {
  const cross = (item) => `<button class="dsc-cross" type="button" data-do="take-back" data-value="${studioEsc(item.id)}" aria-label="Remove ${studioEsc(item.title)}">${studioChatIcon("close")}</button>`;
  const there = studioChatWaiting(chat).map((item) => item.kind === "picture"
    ? `<div class="dsc-thumb"><img src="${studioEsc(item.url)}" alt="${studioEsc(item.title)}">${cross(item)}</div>`
    : `<div class="dsc-sheetlet">${studioChatPaperHtml(item, cross(item))}</div>`);
  const coming = chat.adding.map((row) => row.picture
    ? `<div class="dsc-thumb coming" role="status" aria-label="Adding ${studioEsc(row.name)}"><img src="${studioEsc(row.picture)}" alt=""><i class="dsc-spin"></i></div>`
    : `<div class="dsc-sheetlet coming" role="status"><i class="dsc-spin"></i><span>Reading ${studioEsc(row.name)}…</span></div>`);
  const refused = Array.from(new Set(chat.refused.map((item) => item.why))).map((why) => {      // each reason once
    const names = chat.refused.filter((item) => item.why === why).map((item) => item.name);
    const more = names.length > 3 ? ` and ${names.length - 2} more` : "";
    return `<p class="dsc-refused" role="alert"><strong>${studioEsc((more ? names.slice(0, 2) : names).join(", ") + more)}:</strong> ${studioEsc(why)}</p>`;
  });
  return (there.length + coming.length ? `<div class="dsc-tray">${there.concat(coming).join("")}</div>` : "") + refused.join("");
}

function studioChatPaintBrought(chat) {
  studioChatFill(studioChatEl("dsc-brought"), studioChatTrayHtml(chat));
  studioChatEl("dsc-box").toggleAttribute("data-ready", studioChatWaiting(chat).length > 0);
  studioChatEl("dsc-box").toggleAttribute("data-wait", chat.after);
}

// The files of a message in the talk. A picture is a tile like every other, so it can be liked and looked at.
function studioChatBroughtHtml(view, items) {
  const known = view.pictures || [];
  const pictures = items.filter((item) => item.kind === "picture" && known.some((other) => other.id === item.id));
  const papers = items.filter((item) => item.kind === "text");
  return (pictures.length ? `<div class="dsc-mine">${pictures.map((item) =>
    `<div class="dsc-pic" data-pic="${studioEsc(item.id)}" data-part="mine"></div>`).join("")}</div>` : "") +
    papers.map((item) => studioChatPaperHtml(item)).join("");
}

// ---------------------------------------------------------------------------
// Buttons
// ---------------------------------------------------------------------------

// Every button inside the chat screen carries data-do; one listener serves
// them all, so patched parts never need new handlers.
function studioChatClick(event) {
  const target = event.target.closest("[data-do]");
  if (!event.target.closest("#dsc-more")) studioChatMore(false);
  if (!target || target.disabled) return;
  const value = target.dataset.value || "";
  switch (target.dataset.do) {
    case "home": studioChatHome(); break;
    case "details": studioChatDetails(); break;
    case "more": studioChatMore(target.getAttribute("aria-expanded") !== "true"); break;
    case "archive": studioChatAway(studioArchiveAsk); break;
    case "delete": studioChatAway(studioRemoveAsk); break;
    case "tab": studioChatTab(value); break;
    case "main": studioChatPress(value); break;
    case "no-pictures": studioChatAct("main", "/pictures/allow", { allow: false }); break;
    case "drop-change": studioChatAct("main", "/change/drop"); break;
    case "rest": studioChatRest(true); break;
    case "not-now": studioChatRest(false); break;
    case "copy": studioChatCopy(target); break;
    case "writer": studioChatWriter(); break;
    case "writer-pick": studioChatWriterPick(value); break;
    case "more-pictures": studioChatAct("more-pictures", "/pictures/more", { text: "" }); break;
    case "back": studioChatAct("back", "/back"); break;
    case "stop": studioChatAct("stop", "/stop"); break;
    case "retry": studioChatAct("main", "/retry"); break;
    case "reload": studioChatRefresh(); break;
    case "option": studioChatPick(value); break;
    case "change": studioChatBegin(value); break;
    case "part": studioChatOpenPart(value); break;
    case "all-parts": studioChatOpenAll(); break;
    case "like": studioChatLike(value); break;
    case "look": studioChatLook(value); break;
    case "screen": studioChatLookScreen(value); break;
    case "report": studioChatReport(value); break;
    case "bring": studioChatEl("dsc-files").click(); break;
    case "take-back": studioChatTakeBack(value); break;
    case "paper": studioChatReport(`/api/studio-chat/${encodeURIComponent(studioState.chat.id)}/brought/${encodeURIComponent(value)}`, "What I read"); break;
    case "ai": studioChatAi(); break;
    case "ai-pick": studioChatAiPick(value); break;
    case "close": studioChatCloseSheet(); break;
    case "bottom": studioChatScrollDown(); break;
    default: break;
  }
}

// The small menu in the head: archive or delete this very game.
function studioChatMore(open) {
  const button = studioChatEl("dsc-more-button"), menu = studioChatEl("dsc-more-menu");
  if (!menu || menu.hidden === !open) return;
  menu.hidden = !open;
  button.setAttribute("aria-expanded", String(open));
  if (open) menu.querySelector("button").focus();
  else if (menu.contains(document.activeElement) || document.activeElement === document.body) button.focus();
}

function studioChatAway(ask) {
  const view = studioState.chat.view;
  studioChatMore(false);
  studioChatEl("dsc-more-button").focus();              // where the keyboard goes on when they keep it
  // Without a name of its own the server knows a better one than this.
  const name = view.name === "Your new game" ? "" : view.name;
  ask([view.project_id ? { kind: "game", id: view.project_id, name } : { kind: "chat", id: view.id, name }]);
}

function studioChatPress(action) {
  if (action === "build") {
    if (studioChatWaiting(studioState.chat).length || studioState.chat.adding.length) {
      studioState.chat.problem = "You added files I haven't seen yet. Send them first, or remove them.";
      studioChatPaint({ follow: true });
      return;
    }
    const amount = studioChatCap();
    if (amount == null) {
      studioState.chat.problem = "Please type the most I may spend as a number, for example 10. Type 0 if I may not spend anything.";
      studioChatPaint({ follow: true });
      studioChatEl("dsc-cap").focus();
      return;
    }
    const chat = studioState.chat;
    studioChatAct("main", "/build", { cap_usd: amount, seen: ((chat.view || {}).template || {}).mark || "" }).then((view) => {
      if (view) chat.rest = false;
      if (view && view.stage === "building") chat.cap = "";
    });
    return;
  }
  if (action === "check_writer") studioState.chat.checked = true;
  const calls = {
    allow_pictures: ["/pictures/allow", { allow: true, cap_usd: ((studioState.chat.view || {}).main || {}).cap_usd || 2 }],
    review: ["/review", {}],
    keep_building: ["/continue", {}],
    use_free_ai: ["/use-free-ai", {}],
    check_writer: ["/writer/check", {}],
    retry: ["/retry", {}]
  };
  const call = calls[action];
  if (call) studioChatAct("main", call[0], call[1]);
}

// The typed spending limit in dollars, or null when it isn't an amount.
function studioChatCap() {
  const field = studioChatEl("dsc-cap");
  if (!field) return null;
  const text = field.value.trim().replace(/^\$\s*/, "").replace(/,(\d{1,2})$/, ".$1");
  return /^\d+(\.\d+)?$/.test(text) ? Math.round(Number(text) * 100) / 100 : null;
}

// "Build the rest" first shows what it may cost; only the button after that spends.
function studioChatRest(open) {
  const chat = studioState.chat;
  if (!chat || chat.busy) return;
  Object.assign(chat, { rest: open, cap: "", problem: "" });
  studioChatPaint();
  const field = studioChatEl("dsc-cap");
  if (field && studioChatIsTouch()) return;                 // no keyboard on the screen before they ask for it
  (field || document.querySelector("#dsc-main .dsc-go")).focus({ preventScroll: true });
  if (field) field.select();
}

async function studioChatCopy(button) {
  button.textContent = await copyToClipboard(button.dataset.value) ? "Copied" : "Please copy it by hand";
  setTimeout(() => { button.textContent = "Copy"; }, 2500);
}

function studioChatPick(value) {
  studioChatSay(value, studioChatWaiting(studioState.chat));
  const input = studioChatEl("dsc-input");
  if (input && !studioChatIsTouch()) input.focus();
}

// "Change" beside a decision: the talk stays the way things are changed, so this only writes the beginning of a message.
function studioChatBegin(about) {
  const chat = studioState.chat, input = studioChatEl("dsc-input");
  if (!chat || !input) return;
  const typed = input.value.trim();
  const begun = `${studioChatWord("Change this:")} ${about}${/[?!.:]$/.test(about) ? "" : ":"} `;
  // A beginning they did not go on with makes way for the next one; anything they wrote themselves stays.
  input.value = (typed && typed !== chat.begun.trim() ? typed + "\n" : "") + begun;
  chat.begun = begun;
  input.focus();
  input.setSelectionRange(input.value.length, input.value.length);
  studioChatTyped({ target: input });
}

// The closed lines of the short page. What they open is remembered, so it stays open whatever is painted again.
function studioChatToggled(event) {
  const chat = studioState.chat, key = (event.target.dataset || {}).key;
  if (!chat || !key) return;
  chat.open[key] = event.target.open;
  studioChatPaintSwitch();
}

function studioChatParts() {
  return Array.from(document.querySelectorAll("#dsc-parts > section > details[data-key]"));
}

function studioChatOpenAll() {
  const parts = studioChatParts();
  const open = parts.some((part) => !part.open);
  parts.forEach((part) => { part.open = open; studioState.chat.open[part.dataset.key] = open; });
  studioChatPaintSwitch();
}

function studioChatOpenPart(key) {
  const part = studioChatParts().find((item) => item.dataset.key === key);
  if (!part) return;
  part.open = studioState.chat.open[key] = true;
  studioChatPaintSwitch();
  part.scrollIntoView({ block: "start", behavior: "smooth" });
}

function studioChatPaintSwitch() {
  const button = studioChatEl("dsc-all-parts");
  if (!button) return;
  const words = studioChatWord(studioChatParts().some((part) => !part.open) ? "Open all parts" : "Close all parts");
  if (button.textContent !== words) button.textContent = words;
}

async function studioChatLike(pictureId) {
  const chat = studioState.chat;
  const picture = ((chat && chat.view && chat.view.pictures) || []).find((item) => item.id === pictureId);
  if (!picture || picture.status !== "ready") return;
  const before = picture.liked;
  const liked = before === true ? null : true;
  picture.liked = liked;                              // show it at once, the server follows
  studioChatPaintPictures(chat.view);
  try {
    await studioChatRequest(`/pictures/${encodeURIComponent(pictureId)}`, { liked });
  } catch (err) {
    picture.liked = before;
    chat.problem = studioChatProblem(err);
  }
  if (studioState.chat !== chat) return;
  studioChatPaint({ follow: !!chat.problem });
  studioChatSchedule();
}

function studioChatTab(tab) {
  const chat = studioState.chat;
  if (!chat) return;
  chat.tab = tab;
  studioChatPaint({ jump: tab === "chat" });
}

// ---------------------------------------------------------------------------
// Sheets: a picture up close, the report, which AI is talking
// ---------------------------------------------------------------------------

function studioChatSheet(label, html, wide) {
  const sheet = studioChatEl("dsc-sheet");
  if (!sheet) return;
  sheet.className = "dsc-sheet" + (wide ? " wide" : "");
  sheet.setAttribute("aria-label", label);
  sheet.innerHTML = `<button class="dsc-close" type="button" data-do="close" aria-label="Close">${studioChatIcon("close")}</button>${html}`;
  if (!sheet.open) sheet.showModal();
}

function studioChatCloseSheet() {
  const sheet = studioChatEl("dsc-sheet");
  if (sheet && sheet.open) sheet.close();
}

function studioChatLook(pictureId) {
  const view = (studioState.chat || {}).view || {};
  const picture = (view.pictures || []).find((item) => item.id === pictureId);
  if (!picture || !picture.url) return;
  const title = studioEsc(picture.title || "Picture of your game");
  studioChatSheet(picture.title || "Picture of your game", `
    <img class="dsc-look" src="${studioEsc(picture.url)}" alt="${title}">
    <div class="dsc-look-foot" data-pic="${studioEsc(picture.id)}" data-part="foot">
      <p>${title}</p>
      ${studioChatCanLike(view) ? `<button class="dsc-quiet dsc-like" type="button" data-do="like" data-value="${studioEsc(picture.id)}" aria-pressed="${picture.liked === true}">${studioChatIcon("heart")}<span class="on">You like this</span><span class="off">I like this</span></button>` : ""}
    </div>`, true);
}

// The screen of the game, large. value = "version/name"; the other pictures of that version are one tap away.
function studioChatLookScreen(value) {
  const view = (studioState.chat || {}).view || {};
  const [version, name] = String(value).split("/");
  const screen = [view.screen].concat((view.messages || []).map((message) => message.screen))
    .find((item) => item && item.url && String(item.version) === version);
  if (!screen) return;
  const all = [{ name: "play", title: "While playing", url: screen.url }].concat(screen.menus || []);
  const now = all.find((item) => item.name === name) || all[0];
  studioChatSheet(screen.title, `
    <div class="dsc-look-foot views">${all.map((item) =>
      `<button type="button" data-do="screen" data-value="${studioEsc(version)}/${studioEsc(item.name)}" aria-pressed="${item === now}">${studioEsc(item.title)}</button>`).join("")}
    </div>
    <div class="dsc-look-pan" tabindex="0" role="region" aria-label="${studioEsc(now.title)}"><img class="dsc-look" src="${studioEsc(now.url)}" alt="${studioEsc(screen.title)}: ${studioEsc(now.title)}"></div>`, true);
  const pressed = document.querySelector(`#dsc-sheet .views [aria-pressed="true"]`);
  if (pressed) {
    pressed.focus({ preventScroll: true });
    pressed.scrollIntoView({ block: "nearest", inline: "center" });     // on a phone the row can be swiped
  }
  const picture = document.querySelector("#dsc-sheet .dsc-look-pan img");
  if (!picture || now.name === "play" || now.name === "main_menu") return;
  // Wider than a phone, and these menus stand in the middle.
  const middle = () => { picture.parentElement.scrollLeft = (picture.parentElement.scrollWidth - picture.parentElement.clientWidth) / 2; };
  if (picture.complete) middle();
  else picture.addEventListener("load", middle, { once: true });
}

async function studioChatReport(url, title = "Report") {
  studioChatSheet(title, `<div class="dsc-report"><p class="dsc-muted">Opening…</p></div>`);
  let html = "";
  try {
    const response = await fetch(url);
    if (!response.ok) throw new Error(String(response.status));
    html = `<div class="dsc-text">${studioChatText(await response.text())}</div>`;
  } catch (err) {
    html = "<p>I couldn't open this. Close it and try again in a moment.</p>";
  }
  const box = document.querySelector("#dsc-sheet .dsc-report");
  if (box) box.innerHTML = html;
}

// The list of AIs in a sheet; data-do says what picking one does.
function studioChatChoicesHtml(choices, current, action) {
  return `<div class="dsc-ai-list">${choices.map((choice) => {
    const on = choice.value === current;
    // In the list only what is wrong; how to solve it comes after picking it.
    const problem = String(choice.problem || "").match(/^[^.!?]*[.!?]?/)[0];
    return `<button type="button" data-do="${action}" data-value="${studioEsc(choice.value)}" aria-pressed="${on}">
        <span class="dsc-tick">${on ? studioChatIcon("check") : ""}</span>
        <span><strong>${studioEsc(choice.label || choice.value)}</strong><small>${studioEsc(choice.cost || "")}</small>${problem ? `<small class="warn">${studioEsc(problem)}</small>` : ""}</span>
      </button>`;
  }).join("")}</div>`;
}

function studioChatWriter() {
  const writer = ((studioState.chat || {}).view || {}).writer;
  if (!writer) return;
  studioChatSheet("Who writes the game?", `<div class="dsc-ai"><h2>Who writes the game?</h2>
    <p class="dsc-muted">This AI writes the game itself. It is the biggest part of the work, so it decides most of what a game costs.</p>
    ${studioChatChoicesHtml(writer.choices || [], writer.value, "writer-pick")}</div>`);
}

async function studioChatWriterPick(value) {
  const chat = studioState.chat;
  studioChatCloseSheet();
  if (!chat || !chat.view || value === (chat.view.writer || {}).value) return;
  chat.checked = false;
  await studioChatAct("writer", "/writer", { value });
}

async function studioChatAi() {
  const chat = studioState.chat;
  if (!chat) return;
  const title = "<h2>Which AI should I use?</h2>";
  studioChatSheet("Which AI should I use?", `<div class="dsc-ai">${title}<p class="dsc-muted">Looking up what you have…</p></div>`);
  let html = "";
  try {
    const data = await studioFetch(`/api/studio-chat/${encodeURIComponent(chat.id)}/ai`);
    const choices = (data && data.choices) || [];
    html = choices.length
      ? `${title}<p class="dsc-muted">You can change this at any time. I keep everything we have talked about.</p>${studioChatChoicesHtml(choices, data.current, "ai-pick")}`
      : `${title}<p>No AI is set up yet. Go to All games, open the advanced part and choose Settings to add one.</p>`;
  } catch (err) {
    html = `${title}<p>${studioEsc(studioChatProblem(err))}</p>`;
  }
  const box = document.querySelector("#dsc-sheet .dsc-ai");
  if (box) box.innerHTML = html;
}

async function studioChatAiPick(value) {
  studioChatCloseSheet();
  const answer = await studioChatAct("ai", "/ai", { value });
  if (answer && !answer.messages) studioChatRefresh();
}

// ---------------------------------------------------------------------------
// Rendering: the skeleton, written once
// ---------------------------------------------------------------------------

function studioChatRender() {
  const root = studioRoot();
  const chat = studioState.chat;
  if (!root) return;
  if (!chat) { studioChatHome(); return; }
  if (!document.body.classList.contains("dsc-open")) {
    document.body.dataset.title = document.title;
    document.body.classList.add("dsc-open");
  }
  const shell = studioChatEl("dsc");
  if (!shell || shell.dataset.id !== chat.id) {
    root.innerHTML = `
      <div class="dsc" id="dsc" data-id="${studioEsc(chat.id)}" data-tab="chat" data-stage="">
        <div class="dsc-top">
          <button class="dsc-back" type="button" data-do="home">${studioChatIcon("back")}<span data-word="All games">All games</span></button>
          <h1 class="dsc-name" id="dsc-name"></h1>
          <ol class="dsc-steps" id="dsc-steps" aria-label="Steps"></ol>
          <div class="dsc-more" id="dsc-more" hidden>
            <button class="dsc-back" id="dsc-more-button" type="button" data-do="more" aria-expanded="false" aria-controls="dsc-more-menu"><span data-word="More">More</span>${studioChatIcon("open")}</button>
            <div class="dsc-more-menu" id="dsc-more-menu" hidden>
              <button type="button" data-do="archive">${studioChatIcon("box")}<span data-word="Archive this game">Archive this game</span></button>
              <button type="button" data-do="delete">${studioChatIcon("bin")}<span data-word="Delete this game">Delete this game</span></button>
            </div>
          </div>
        </div>
        <div class="dsc-tabs" role="tablist" aria-label="Show">
          <button type="button" role="tab" id="dsc-tab-chat" aria-controls="dsc-talk" data-do="tab" data-value="chat">Chat</button>
          <button type="button" role="tab" id="dsc-tab-side" aria-controls="dsc-side" data-do="tab" data-value="side"></button>
        </div>
        <div class="dsc-talk" id="dsc-talk">
          <div class="dsc-scroll" id="dsc-scroll" tabindex="0" role="region" aria-label="Conversation">
            <div class="dsc-column">
              <div class="dsc-log" id="dsc-log" role="log" aria-live="polite"></div>
              <div id="dsc-sent"></div>
              <div class="dsc-working" id="dsc-working" role="status" hidden><span class="dsc-dots"><i></i><i></i><i></i></span>${studioChatIcon("clock")}<span id="dsc-working-text"></span></div>
              <div id="dsc-trouble" role="alert"></div>
              <div id="dsc-options"></div>
            </div>
          </div>
          <button class="dsc-newer" id="dsc-newer" type="button" data-do="bottom" hidden>${studioChatIcon("down")}<span data-word="New message">New message</span></button>
        </div>
        <div class="dsc-side" id="dsc-side" tabindex="0" role="region" aria-label="Your game template"></div>
        <div class="dsc-dock" id="dsc-dock">
          <div id="dsc-main"></div>
          <div id="dsc-brought"></div>
          <form class="dsc-box" id="dsc-box">
            <button class="dsc-clip" type="button" data-do="bring" aria-label="Add pictures or documents" title="Add pictures or documents">${studioChatIcon("clip")}</button>
            <input type="file" id="dsc-files" multiple hidden accept="image/png,image/jpeg,image/webp,.txt,.md,.pdf,.docx">
            <textarea id="dsc-input" rows="1" aria-label="Write to DEX" placeholder="Write anything…" autocomplete="off"></textarea>
            <button class="dsc-send" type="submit" aria-label="Send">${studioChatIcon("send")}</button>
          </form>
          <div class="dsc-foot" id="dsc-foot"></div>
        </div>
        <div class="dsc-drop" aria-hidden="true"><p>${studioChatIcon("clip")}Drop your pictures and documents here</p></div>
        <dialog class="dsc-sheet" id="dsc-sheet"></dialog>
      </div>`;
    studioChatEl("dsc").addEventListener("click", studioChatClick);
    studioChatEl("dsc").addEventListener("paste", studioChatPasted);
    studioChatEl("dsc").addEventListener("toggle", studioChatToggled, true);          // it does not bubble
    studioChatEl("dsc-more").addEventListener("keydown", (event) => { if (event.key === "Escape") studioChatMore(false); });
    ["dragenter", "dragover", "dragleave", "drop"].forEach((name) => studioChatEl("dsc").addEventListener(name, studioChatDragged));
    studioChatEl("dsc-files").addEventListener("change", (event) => {
      studioChatBring(event.target.files);
      event.target.value = "";                                        // the same file can be picked again
      if (!studioChatIsTouch()) studioChatEl("dsc-input").focus();
    });
    studioChatEl("dsc-box").addEventListener("submit", studioChatSubmit);
    studioChatEl("dsc-scroll").addEventListener("scroll", studioChatScrolled, { passive: true });
    new ResizeObserver(studioChatResized).observe(studioChatEl("dsc-scroll"));
    studioChatEl("dsc-sheet").addEventListener("click", (event) => {
      if (event.target.id === "dsc-sheet") studioChatCloseSheet();   // a tap outside the sheet
    });
    const input = studioChatEl("dsc-input");
    input.addEventListener("input", studioChatTyped);
    input.addEventListener("keydown", studioChatKey);
    input.value = studioChatStored("dex-draft-" + chat.id);
    studioChatGrow(input);
    chat.count = -1;
  }
  studioChatPaint();
}

// ---------------------------------------------------------------------------
// Rendering: patch what changed
// ---------------------------------------------------------------------------

// opts.follow: scroll to the newest message whatever the scroll position;
// opts.jump: the same without the animation.
function studioChatPaint(opts = {}) {
  const chat = studioState.chat;
  const shell = studioChatEl("dsc");
  if (!chat || !shell || shell.dataset.id !== chat.id) return;
  if (!chat.view) { studioChatPaintEmpty(chat); return; }
  if (chat.problem && opts.follow) chat.tab = "chat";   // on a phone the reason stands there
  const view = chat.view;
  const box = studioChatEl("dsc-scroll");
  const first = chat.count < 0;
  const atBottom = studioChatAtBottom(box);
  const stageChanged = shell.dataset.stage !== view.stage;
  if (stageChanged) {
    shell.dataset.stage = view.stage;
    // On a phone the template is what step 2 is about, so show it.
    if (view.stage === "template") chat.tab = "side";
    else if (!first) chat.tab = "chat";
  }
  shell.toggleAttribute("data-new", !chat.pending && !(view.messages || []).some((message) => message.role === "user"));
  studioChatPaintTop(chat, view);
  const fresh = studioChatPaintLog(chat, view);
  studioChatPaintTail(chat, view);
  studioChatPaintDock(chat, view);
  studioChatPaintBrought(chat);
  studioChatPaintSide(view, stageChanged);
  studioChatPaintPictures(view);
  if (fresh && chat.tab === "side") shell.dataset.unread = "yes";
  if (chat.tab === "chat") delete shell.dataset.unread;
  shell.dataset.tab = chat.tab;
  // At the first line of a long message the end is near too: without anything new to read, stay there.
  if (first || opts.jump || opts.follow || atBottom && (fresh || chat.held == null)) {
    studioChatFollow(box, fresh, first || opts.jump || stageChanged);
  } else if (fresh) {
    studioChatEl("dsc-newer").hidden = false;
  }
  if (first && !studioChatIsTouch()) studioChatEl("dsc-input").focus({ preventScroll: true });
}

function studioChatAtBottom(box) {
  return box.scrollHeight - box.scrollTop - box.clientHeight < 90;
}

// Go to the end, or to the first line of the newest message when that
// message is taller than the screen.
function studioChatFollow(box, fresh, instant) {
  const node = fresh || (instant ? studioChatEl("dsc-log").lastElementChild : null);
  const end = box.scrollHeight - box.clientHeight;
  const top = Math.min(end, node ? node.offsetTop - 16 : end);
  const chat = studioState.chat;
  chat.end = top >= end - 1 ? end : null;
  chat.held = chat.end == null ? top : null;
  chat.arrived = Math.abs(top - box.scrollTop) <= 1;
  if (!chat.arrived) box.scrollTo({ top, behavior: instant ? "instant" : "smooth" });
  studioChatEl("dsc-newer").hidden = true;
}

function studioChatScrollDown() {
  const box = studioChatEl("dsc-scroll");
  box.scrollTo({ top: box.scrollHeight, behavior: "smooth" });
}

function studioChatSize(box) {
  return `${box.clientWidth}x${box.clientHeight}`;
}

// Keeps in mind whether the person is at the end of the chat. Only moving up
// leaves it, so a scroll that is still on its way down counts as there.
function studioChatScrolled(event) {
  const box = event.currentTarget;
  const chat = studioState.chat;
  if (!chat || chat.size !== studioChatSize(box)) return;   // the window changed: studioChatResized
  if (chat.held != null) {
    const there = Math.abs(box.scrollTop - chat.held) < 3;
    if (!there && chat.arrived) chat.held = null;           // they moved on themselves
    chat.arrived = chat.arrived || there;
  }
  if (chat.held != null) {
    chat.end = null;
  } else if (studioChatAtBottom(box)) {
    chat.end = box.scrollHeight - box.clientHeight;
    studioChatEl("dsc-newer").hidden = true;
  } else if (box.scrollTop < chat.top) {
    chat.end = null;
  }
  chat.top = box.scrollTop;
}

// Another window size, a turned phone, the keyboard on the screen or a taller
// text box: whoever was at the end of the chat stays there.
function studioChatResized() {
  const box = studioChatEl("dsc-scroll");
  const chat = studioState.chat;
  if (!box || !chat || !box.clientHeight) return;           // hidden behind the other tab
  if (parseInt(chat.size, 10) !== box.clientWidth) studioChatGrow(studioChatEl("dsc-input"));   // its lines break elsewhere now
  chat.size = studioChatSize(box);
  const end = box.scrollHeight - box.clientHeight;
  if (chat.end != null && Math.abs(end - chat.end) > 1) {
    chat.end = end;
    box.scrollTo({ top: end, behavior: "instant" });
  }
  chat.top = box.scrollTop;
}

// Nothing loaded yet: a quiet loading state, or why it could not load.
function studioChatPaintEmpty(chat) {
  let html = `<div class="dsc-loading" role="status"><span class="dsc-dots"><i></i><i></i><i></i></span>Opening your game…</div>`;
  if (chat.missing === "outdated") {
    html = studioChatOutdatedHtml();
  } else if (chat.missing) {
    html = `<div class="dsc-notice"><h2>I can't find this game</h2><p>It may be in the archive, or deleted. Your other games are still there.</p>
      <button class="dsc-go" type="button" data-do="home">Show all games</button></div>`;
  } else if (chat.fails) {
    html = `<div class="dsc-notice"><h2>I can't reach DEX</h2><p>DEX doesn't answer at the moment. Check that it is still running, then try again.</p>
      <button class="dsc-go" type="button" data-do="reload">Try again</button></div>`;
  }
  chat.count = -1;
  studioChatEl("dsc").dataset.stage = "";
  studioChatFill(studioChatEl("dsc-log"), html);
}

function studioChatPaintTop(chat, view) {
  const name = view.name || "New game";
  const label = studioChatEl("dsc-name");
  if (label.textContent !== name) { label.textContent = name; label.title = name; }
  document.title = (view.stage === "done" ? "Ready: " : "") + name;
  (studioChatEl("dsc").querySelectorAll ? studioChatEl("dsc").querySelectorAll("[data-word]") : []).forEach((el) => { if (el.textContent !== studioChatWord(el.dataset.word)) el.textContent = studioChatWord(el.dataset.word); });
  studioChatEl("dsc-more").hidden = !view.project_id && !(view.messages || []).some((message) => message.role === "user");
  const words = { done: "done", now: "you are here" };
  studioChatFill(studioChatEl("dsc-steps"), (view.steps || []).map((step) => `
    <li class="${studioEsc(step.state)}"${step.state === "now" ? ` aria-current="step"` : ""}>
      <span class="dsc-step-n" aria-hidden="true">${step.state === "done" ? studioChatIcon("check") : studioEsc(step.n)}</span>
      <span class="dsc-step-label"><span class="dsc-step-of">Step ${studioEsc(step.n)} of ${view.steps.length}: </span>${studioEsc(step.label)}</span>${words[step.state] ? `<span class="dsc-hidden">, ${words[step.state]}</span>` : ""}
    </li>`).join(""));
  const building = view.stage === "building";
  const parts = building ? ((view.run || {}).steps || []).map((step) => studioChatRunState(step.state) === "done")
    : ((view.template || {}).sections || []).map((section) => !!section.done);
  const count = parts.length ? ` <span class="dsc-tab-count">${parts.filter(Boolean).length} of ${parts.length}</span>` : "";
  studioChatFill(studioChatEl("dsc-tab-side"), studioEsc(studioChatWord(building ? "Progress" : "Your game template")) + (((view.template || {}).short) ? "" : count));
  studioChatEl("dsc-tab-chat").setAttribute("aria-selected", String(chat.tab === "chat"));
  studioChatEl("dsc-tab-side").setAttribute("aria-selected", String(chat.tab === "side"));
}

// ---------------------------------------------------------------------------
// Rendering: the conversation
// ---------------------------------------------------------------------------

// Returns the first message from the AI that was added, or null.
function studioChatPaintLog(chat, view) {
  const log = studioChatEl("dsc-log");
  if (chat.count < 0) { log._dscHtml = null; log.innerHTML = ""; }
  const messages = view.messages || [];
  // The films and the lists belong to the newest finished game; the lines
  // that announced them step back once that card is there.
  const card = messages.map((message) => message.kind).lastIndexOf("finished");
  let fresh = null;
  messages.forEach((message, index) => {
    // An answer can land in front of something typed in the meantime, so
    // messages are matched by id, not by position.
    const key = String(message.id || index);
    let isNew = false;
    let node = log.children[index];
    if (!node || node.dataset.key !== key) {
      node = Array.from(log.children).slice(index).find((item) => item.dataset.key === key);
      if (!node) {
        node = document.createElement("div");
        node.dataset.key = key;
        isNew = true;
      }
      log.insertBefore(node, log.children[index] || null);
    }
    const old = index < card && (message.kind === "video" || message.kind === "finished");
    const html = old ? (message.kind === "finished" ? `<div class="dsc-text">${studioChatText(message.text)}</div>` : "")
      : studioChatMessageHtml(view, message);
    if (studioChatFill(node, html)) {
      const kind = String(message.kind || "text").replace(/[^a-z]/g, "");
      node.className = `dsc-msg ${message.role === "user" ? "me" : "ai"} kind-${kind}`;
    }
    const drawn = node.dataset.drawing === "yes" && !message.drawing;     // the picture they waited for, with a sentence above it
    node.dataset.drawing = message.drawing ? "yes" : "";
    // Where to scroll: the first new thing to read, or the finished game.
    if ((isNew || drawn) && html && chat.count >= 0 && message.role !== "user" && (!fresh || index === card)) fresh = node;
  });
  while (log.children.length > messages.length) log.lastElementChild.remove();
  chat.count = messages.length;
  return fresh;
}

function studioChatMessageHtml(view, message) {

  const kind = message.kind || "text";
  const text = message.text ? `<div class="dsc-text">${studioChatText(message.text)}</div>` : "";
  if (message.role === "user") return studioChatBroughtHtml(view, message.brought || []) + text;
  if (kind === "pictures") {
    const known = view.pictures || [];
    const list = (message.picture_ids || []).filter((id) => known.some((item) => item.id === id));
    return `${text}<div class="dsc-pics n${Math.min(list.length, 4)}">${list.map((id) =>
      `<div class="dsc-pic" data-pic="${studioEsc(id)}" data-part="chat"></div>`).join("")}</div>`;
  }
  if (kind === "screen") {
    return text + (message.drawing ? studioChatScreenWaitHtml(view) : studioChatScreenHtml(message.screen));
  }
  if (kind === "progress") {
    // What is going on right now stands under the conversation; these lines are what happened.
    const state = studioChatRunState(message.status) === "failed" ? "failed" : "done";
    return `<div class="dsc-line ${state}"><span class="dsc-tick">${studioChatRunIcon(state)}</span>${text}</div>`;
  }
  if (kind === "image" || kind === "video") {
    const caption = message.caption || message.text || "";
    const media = kind === "video"
      ? studioChatVideoHtml(view, message.url, message.poster, caption || "Video of your game")
      : `<img src="${studioEsc(studioChatFileUrl(view, message.url))}" alt="${studioEsc(caption || "Screenshot of your game")}" width="1280" height="720" loading="lazy">`;
    return `<figure class="dsc-shot">${media}${caption ? `<figcaption>${studioEsc(caption)}</figcaption>` : ""}</figure>`;
  }
  if (kind === "finished") return text + studioChatFinishedHtml(view, message);
  if (kind === "problem") return `<div class="dsc-problem">${studioChatIcon("warn")}${studioChatHelpHtml(message.text)}</div>`;
  const ask = message.ask ? (message.ask.text || message.ask) : "";
  return text + (ask ? `<div class="dsc-text dsc-ask">${studioChatText(ask)}</div>` : "");
}

// The screen of the game: what the player sees while playing, and the menus folded away below it.
function studioChatScreenHtml(screen) {
  if (!screen || !screen.url) return "";
  const open = (name) => `type="button" data-do="screen" data-value="${studioEsc(screen.version)}/${studioEsc(name)}"`;
  const menus = screen.menus || [];
  // Nothing lies on the picture: its corners are part of what they are looking at.
  return `<div class="dsc-screen">
    <div class="dsc-pic"><button class="dsc-pic-main" ${open("play")} aria-label="Look closer: ${studioEsc(screen.title)}"><img src="${studioEsc(screen.small || screen.url)}" alt="${studioEsc(screen.title)}" loading="lazy"></button></div>
    <button class="dsc-screen-look" ${open("play")}>${studioChatIcon("expand")}<span>Look closer</span></button>
    ${menus.length ? `<details class="dsc-menus"><summary>The menus</summary><div class="dsc-menus-grid">${menus.map((menu) =>
      `<button ${open(menu.name)}><span class="dsc-pic"><img src="${studioEsc(menu.url)}" alt="" loading="lazy"></span><span>${studioEsc(menu.title)}</span></button>`).join("")}</div></details>` : ""}
  </div>`;
}

function studioChatScreenWaitHtml(view) {
  const label = studioEsc((view.screen || {}).label || "I'm drawing the screen of your game");
  return `<div class="dsc-screen"><div class="dsc-pic"><div class="dsc-pic-wait"><span class="dsc-dots"><i></i><i></i><i></i></span><span>${label}</span></div></div></div>`;
}

// The same in the template, next to the words about it.
function studioChatScreenPartHtml(view) {
  const screen = view.screen;
  if (!screen) return "";
  if (screen.url) return studioChatScreenHtml(screen);
  return screen.status === "drawing" ? studioChatScreenWaitHtml(view)
    : screen.note ? `<p class="dsc-muted dsc-screen-note">${studioEsc(screen.note)}</p>` : "";
}

function studioChatVideoHtml(view, url, poster, label) {
  return `<video controls playsinline preload="metadata" aria-label="${studioEsc(label)}"${poster
    ? ` poster="${studioEsc(studioChatFileUrl(view, poster))}"` : ""} src="${studioEsc(studioChatFileUrl(view, url))}"></video>`;
}

// Every promise of the template and whether it was seen in the game, folded away.
function studioChatAskedHtml(asked) {
  if (!asked.length) return "";
  const looks = { yes: "good", partly: "bad", no: "bad" };
  const counts = ["yes", "partly", "no", "not checked"].map((state) => [asked.filter((item) => item.state === state).length, state]);
  return `<details class="dsc-fold dsc-asked"><summary>What you asked for: ${counts.filter(([count]) => count).map((pair) => pair.join(" ")).join(", ")}</summary>
    <table><thead><tr><th>What you asked for</th><th>In the game</th></tr></thead><tbody>${asked.map((item) =>
      `<tr><td>${studioEsc(item.what)}${item.why ? `<small>${studioEsc(item.why)}</small>` : ""}</td><td class="${looks[item.state] || ""}">${studioEsc(item.state)}</td></tr>`).join("")}</tbody></table></details>`;
}

// The finished game: the two films, what works, what does not, the report.
function studioChatFinishedHtml(view, message) {
  const run = Object.assign({}, view.run || {}, message.run || {});
  const files = Object.assign({}, run.results || {}, message.results || {});
  const posters = files.posters || {};
  const poster = (key) => (Array.isArray(posters)
    ? posters.find((item) => String(item).includes(key)) : posters[key]) || "";
  const films = [["The trailer", "trailer"], ["The fly-through", "flythrough"]].map(([title, key]) => files[key]
    ? `<figure><figcaption>${title}</figcaption>${studioChatVideoHtml(view, files[key], poster(key), title)}</figure>` : "").join("");
  const line = (item) => studioEsc(typeof item === "string" ? item : (item.what || item.text || item.name || ""));
  const list = (title, items, icon, cls) => items.length
    ? `<div class="${cls}"><h3>${title}</h3><ul>${items.map((item) =>
      `<li>${studioChatIcon(icon)}<span>${line(item)}</span></li>`).join("")}</ul></div>` : "";
  const honest = list("What works", message.works || run.works || [], "check", "good") +
    list("Not right yet", message.problems || run.problems || [], "warn", "bad");
  const links = [
    files.game_zip ? `<a href="${studioEsc(studioChatFileUrl(view, files.game_zip))}" download>Download the game</a>` : "",
    files.report ? `<button type="button" data-do="report" data-value="${studioEsc(studioChatFileUrl(view, files.report))}">Read the full report</button>` : ""
  ].join("");
  return `<div class="dsc-finished${files.trailer && files.flythrough && honest ? " films2" : ""}">
    ${films ? `<div class="dsc-films">${films}</div>` : ""}
    ${honest ? `<div class="dsc-honest">${honest}</div>` : ""}
    ${studioChatAskedHtml(message.asked || [])}
    ${links ? `<div class="dsc-links">${links}</div>` : ""}
  </div>`;
}

// Is there a question about the game waiting for an answer? The first one
// ("what is your idea?") is the one thing only the person can answer.
function studioChatIsAsking(view) {
  const messages = view.messages || [];
  if (view.stage !== "talk" || view.error || (view.main || {}).action) return false;
  const answered = messages.map((message) => message.role).lastIndexOf("user");
  return answered >= 0 && messages.slice(answered + 1).some((message) => message.ask);
}

// Everything after the last message: what is on its way, what the AI is
// doing, what went wrong, and the choices for the newest question.
function studioChatPaintTail(chat, view) {
  const carried = chat.carried.map((item) => item.kind === "picture"
    ? `<div class="dsc-pic"><div class="dsc-pic-main"><img src="${studioEsc(item.url)}" alt="${studioEsc(item.title)}"></div></div>` : "").join("");
  const papers = chat.carried.map((item) => item.kind === "picture" ? "" : studioChatPaperHtml(item)).join("");
  studioChatFill(studioChatEl("dsc-sent"), (chat.pending ? [chat.pending] : []).concat(chat.queue)
    .map((text, index) => `<div class="dsc-msg me">${index ? "" : (carried ? `<div class="dsc-mine">${carried}</div>` : "") + papers}<div class="dsc-text">${studioChatText(text)}</div></div>`).join(""));

  const building = studioChatIsBuilding(view);
  const working = view.working || (chat.pending ? { label: "Thinking" } : null) ||
    (building ? { label: (view.run || {}).now || "Building your game" } : null);
  const row = studioChatEl("dsc-working");
  const waiting = studioChatIsWaiting(view) && !view.working && !chat.pending;
  row.hidden = !working;
  row.classList.toggle("waiting", waiting);
  if (working) {
    const since = Date.parse(working.since || "") || Date.now();
    const slow = !building && Date.now() - since > 25000;
    const text = waiting ? (view.run.now || "The build takes a short break and goes on by itself.")
      : String(working.label || "Thinking").replace(/[.…]+$/, "") + "…" + (slow ? " This one takes a little longer." : "");
    const span = studioChatEl("dsc-working-text");
    if (span.textContent !== text) span.textContent = text;
  }

  let trouble = "";
  if (chat.fails > 1) {
    trouble = "I can't reach DEX at the moment. Nothing is lost. I keep trying, and we go on as soon as it answers.";
  } else if (chat.problem) {
    trouble = chat.problem;
  } else if (view.error && !working) {
    trouble = view.error.text;
  }
  const retry = trouble && !chat.fails && !chat.problem && view.error.retry && (view.main || {}).action !== "retry";
  studioChatFill(studioChatEl("dsc-trouble"), trouble
    ? `<div class="dsc-problem">${studioChatIcon("warn")}${studioChatHelpHtml(trouble)}
        ${retry ? `<button class="dsc-quiet" type="button" data-do="retry">Try again</button>` : ""}</div>` : "");

  const options = working ? [] : (view.options || []).filter(Boolean);
  // Whoever has no opinion can always hand the question back.
  const youPick = view.you_pick || "You decide this one";
  const isYouPick = (option) => option === youPick || /^you (pick|decide)/i.test(option);
  if (!working && studioChatIsAsking(view) && !options.some(isYouPick)) options.push(youPick);
  studioChatFill(studioChatEl("dsc-options"), options.length
    ? `<div class="dsc-options" role="group" aria-label="Quick answers">${options.map((option) =>
      `<button type="button"${isYouPick(option) ? ` class="soft"` : ""} data-do="option" data-value="${studioEsc(option)}">${studioEsc(option)}</button>`).join("")}</div>` : "");
}

// ---------------------------------------------------------------------------
// Rendering: the main button, the line under the text box
// ---------------------------------------------------------------------------

// The words next to the main button, as html.
function studioChatMainNote(main, writer) {
  if (main.action === "play") {
    if (studioChatIsPhone()) return "The game runs on a Windows PC. Open DEX there and press Play it. Here you can watch the films.";
    return studioEsc(main.note || "This downloads the game to your computer. Unpack the file, then double-click the game inside.") +
      `<span class="more"> Windows may show a blue warning, because your game is new. Choose More info, then Run anyway.</span>`;
  }
  // Who writes the game and what a paid AI costs already stands in the line above.
  const note = String(main.note || "").replace(writer ? /^(Writing the|The AI that writes the) [^.!?]*[.!?]\s+/ : /^$/, "");
  // On a phone only the first sentence shows, so the template keeps its room. What can cost money always shows.
  if (main.cost) return studioEsc(note);
  const [, first, more] = note.match(/^([\s\S]*?[.!?])(\s[\s\S]+)?$/) || [null, note, ""];
  return studioEsc(first) + (more ? `<span class="more">${studioEsc(more)}</span>` : "");
}

// Who writes the game and what that costs, with a way to choose another AI.
function studioChatWriterHtml(writer) {
  if (!writer) return "";
  const chosen = !!writer.value && !writer.value.endsWith("|");
  const words = chosen ? `${studioEsc(studioChatWord("Written by"))} <strong>${studioEsc(writer.label)}</strong>${writer.cost ? `, ${studioEsc(writer.cost)}` : ""}`
    : studioEsc(studioChatWord("Nobody writes the game yet"));
  const change = !chosen || (writer.choices || []).length > 1
    ? `<button class="dsc-link" type="button" data-do="writer" aria-label="${studioEsc(studioChatWord("Change who writes the game"))}">${studioEsc(studioChatWord(chosen ? "Choose another AI" : "Choose an AI"))}</button>` : "";
  return `<p class="dsc-writer"><span>${words}</span>${change}</p>`;
}

// The rare cases of the price wait behind a small question.
function studioChatCostHtml(main) {
  return main.cost ? `<details class="dsc-cost" data-key="cost"><summary>${studioEsc(studioChatWord("What does this cost?"))}</summary><p>${studioEsc(main.cost)}</p></details>` : "";
}

// The button while the server is busy with something: it says with what.
function studioChatWaitLabel(chat, view) {
  if (chat.busy === "main") return studioChatWord("One moment…");
  return view.working ? String(view.working.label || "Thinking").replace(/[.…]+$/, "") + "…" : "";
}

// The chosen AI can't write the game yet: what to do about it, and a button to look again.
function studioChatWriterProblemHtml(chat, view) {
  const wait = studioChatWaitLabel(chat, view);
  const problem = view.writer.problem || "I can't use this AI right now. Check again in a moment, or choose another one.";
  // A change that is waiting can always be taken back.
  const leave = view.stage === "done" ? studioChatLeaveHtml({}, !!wait) : "";
  return `<div class="dsc-main blocked">
      <div class="dsc-blocked">${studioChatIcon("warn")}${studioChatHelpHtml((chat.checked && !wait ? "I looked again, and it isn't working yet.\n\n" : "") + problem)}</div>
      ${studioChatWriterHtml(Object.assign({}, view.writer, { cost: "" }))}
      <div class="dsc-main-row"><button class="dsc-go" type="button" data-do="main" data-value="check_writer"${wait ? " disabled" : ""}>${studioEsc(wait || studioChatWord("Check again"))}</button>${leave}</div></div>`;
}

function studioChatLeaveHtml(other, busy) {
  return `<button class="dsc-quiet" type="button" data-do="drop-change"${busy ? " disabled" : ""}>${studioEsc(other.label || "Leave it as it is")}</button>`;
}

function studioChatPaintDock(chat, view) {
  let main = view.main || {};
  const other = main.secondary || {};
  if (other.action !== "build") chat.rest = false;
  if (chat.rest) main = Object.assign({ note: "I go on with the parts that are still missing. I never spend more than this amount." }, other);
  const writer = ["build", "keep_building"].includes(main.action) || !main.action ? view.writer : null;
  let html = "";
  if (writer && view.stage !== "building" && (writer.problem || writer.ready === false)) {
    html = studioChatWriterProblemHtml(chat, view);
  } else if (writer && view.stage === "template" && view.working) {
    // On a phone the chat is behind the template, so this button says what goes on.
    html = `<div class="dsc-main"><div class="dsc-say">${studioChatWriterHtml(writer)}</div>
      <div class="dsc-main-row"><button class="dsc-go" type="button" disabled>${studioEsc(studioChatWaitLabel(chat, view))}</button></div></div>`;
  } else if (main.action) {
    chat.checked = false;
    const busy = chat.busy === "main";
    const label = studioEsc(busy ? studioChatWord("One moment…") : main.label);
    const zip = ((view.run || {}).results || {}).game_zip || "game.zip";
    const button = main.action === "play"
      ? `<a class="${studioChatIsPhone() ? "dsc-quiet" : "dsc-go"}" href="${studioEsc(studioChatFileUrl(view, zip))}" download>${studioChatIsPhone() ? "Download it anyway" : label}</a>`
      : `<button class="dsc-go" type="button" data-do="main" data-value="${studioEsc(main.action)}"${busy ? " disabled" : ""}>${label}</button>`;
    const limit = main.action === "build" ? `<div class="dsc-limit"><label for="dsc-cap">${studioEsc(studioChatWord("Spend at most"))}</label>
        <span class="dsc-money"><span aria-hidden="true">$</span><input id="dsc-cap" inputmode="decimal" autocomplete="off" aria-label="${studioEsc(studioChatWord("The most I may spend, in dollars"))}" value="${studioEsc(main.cap_usd == null ? 10 : main.cap_usd)}"></span></div>` : "";
    const [press, words] = chat.rest ? ["not-now", "Not now"]
      : main.action === "allow_pictures" ? ["no-pictures", other.label || "No pictures"]
        : other.action === "build" ? ["rest", other.label || "Build the rest"] : [];
    const second = other.action === "drop_change" ? studioChatLeaveHtml(other, busy)
      : press ? `<button class="dsc-quiet" type="button" data-do="${press}"${busy ? " disabled" : ""}>${studioEsc(words)}</button>` : "";
    const note = studioChatMainNote(main, writer);
    const by = studioChatWriterHtml(writer);
    html = `<div class="dsc-main${note || by ? "" : " bare"}${main.action === "play" ? " play" : ""}">
      ${note || by ? `<div class="dsc-say">${by}${note ? `<p class="dsc-note">${note}</p>` : ""}${studioChatCostHtml(main)}</div>` : ""}
      <div class="dsc-main-row">${limit}${button}${second}</div></div>`;
  }
  if (studioChatRefill(studioChatEl("dsc-main"), html)) {
    const field = studioChatEl("dsc-cap");
    if (field) {
      if (chat.cap) field.value = chat.cap;
      field.addEventListener("input", () => { chat.cap = field.value; });
      field.addEventListener("keydown", (event) => {
        // Enter confirms the amount; spending starts only with the button.
        if (event.key === "Enter") { event.preventDefault(); document.querySelector("#dsc-main .dsc-go").focus(); }
      });
    }
  }
  const parts = [
    (view.ai || {}).label ? `<span>${studioEsc(studioChatWord("Talking with"))} <button type="button" data-do="ai" title="${studioEsc(studioChatWord("Choose another AI"))}">${studioEsc(view.ai.label)}</button></span>` : "",
    (view.money || {}).note ? `<span class="long">${studioEsc(view.money.note)}</span><span class="short">${studioEsc(studioChatWord("Spent"))} ${studioEsc(studioChatMoney(studioChatSum(view)))}</span>` : "",
    // The old project page is for a finished game; while it is being built there is nothing to do there.
    view.details_available !== false && view.project_id && view.stage === "done" ? `<button type="button" data-do="details">Details</button>` : ""
  ];
  studioChatFill(studioChatEl("dsc-foot"), parts.join(""));
  const hint = studioChatEl("dsc").hasAttribute("data-new") ? "Tell me your idea…"
    : ({ template: "Tell me what to change…", building: "Ask me anything while I build…", done: "Tell me what to change…" })[view.stage] || "Write anything…";
  const input = studioChatEl("dsc-input");
  if (input.placeholder !== studioChatWord(hint)) input.placeholder = studioChatWord(hint);
}

// ---------------------------------------------------------------------------
// Rendering: the side - the template, or the build steps
// ---------------------------------------------------------------------------

function studioChatPaintSide(view, stageChanged) {
  const side = studioChatEl("dsc-side");
  const sections = (view.template || {}).sections || [];
  const page = view.stage === "template";
  const short = page && (view.template || {}).short;            // an older server sends none: then the whole template stands there
  const list = `<div class="dsc-parts" id="dsc-parts"></div><div id="dsc-gallery"></div>`;
  let layout = "";
  if (short) {
    layout = `<div class="dsc-page short">
      <h2 id="dsc-page-name"></h2>
      <p class="dsc-lead">${studioEsc(studioChatWord("I build all of this, the closed parts too, and ask nothing more after your yes."))}</p>
      <div id="dsc-short"></div>
      <div class="dsc-all"><h3>${studioEsc(studioChatWord("The full template"))}</h3><button class="dsc-link" type="button" id="dsc-all-parts" data-do="all-parts"></button></div>
      <div class="dsc-parts" id="dsc-parts"></div>
    </div>`;
  } else if (page) {
    layout = `<div class="dsc-page">
      <p class="dsc-kicker">Your game template</p>
      <h2 id="dsc-page-name"></h2>
      <p class="dsc-lead">Read it through. I build exactly what it says here and won't need to ask you anything after this. If something isn't right, just write it in the chat.</p>
      <div id="dsc-gallery"></div>
      <div class="dsc-parts" id="dsc-parts"></div>
    </div>`;
  } else if (view.stage === "building") {
    layout = `<div id="dsc-run"></div><details class="dsc-fold"><summary>Your game template</summary>${list}</details>`;
  } else {
    layout = `<h2>Your game template</h2>
      <p class="dsc-muted" id="dsc-parts-text"></p>
      <div class="dsc-bar" aria-hidden="true"><i id="dsc-parts-bar"></i></div>${list}
      ${view.stage === "done" && view.run ? `<details class="dsc-fold"><summary>How it was built</summary><div id="dsc-run"></div></details>` : ""}`;
  }
  const hold = short && !stageChanged ? studioChatHold(side) : null;
  studioChatFill(side, layout);
  if (stageChanged) side.scrollTop = 0;

  const text = studioChatEl("dsc-parts-text");
  if (text) {
    const done = sections.filter((section) => section.done).length;
    let words = "It fills in while we talk, until I have everything I need to build the game on my own.";
    if (view.stage === "done") words = "This is what I built from. Tell me in the chat what you want to change.";
    else if ((view.template || {}).ready) words = "Everything I need is here.";
    else if (done) words = `${done} of ${sections.length} parts ${done === 1 ? "is" : "are"} ready. It fills in while we talk.`;
    if (text.textContent !== words) text.textContent = words;
    studioChatEl("dsc-parts-bar").style.width = `${sections.length ? Math.round((done / sections.length) * 100) : 0}%`;
  }
  const pageName = studioChatEl("dsc-page-name");
  if (pageName && pageName.textContent !== (view.name || "")) pageName.textContent = view.name || "";
  if (short) {
    studioChatPaintKeyed(studioChatEl("dsc-short"), studioChatShortBlocks(view, short), "dsc-block");
    studioChatPaintKeyed(studioChatEl("dsc-parts"), sections.map((section) => ({ key: section.key, html: studioChatPartHtml(section, short, studioChatScreenPartHtml(view)) })), "dsc-line");
    studioChatPaintSwitch();
    if (hold) hold();
  } else {
    studioChatPaintParts(studioChatEl("dsc-parts"), sections, page, studioChatScreenPartHtml(view));
  }
  studioChatPaintGallery(studioChatEl("dsc-gallery"), view, page);
  studioChatPaintRun(studioChatEl("dsc-run"), view);
}

// Where somebody reads: when something above it gets longer or shorter, the line they look at stays where it is, also inside
// an open part, whose lines are new ones after every paint.
function studioChatHold(side) {
  const edge = side.getBoundingClientRect().top, below = (node) => node.getBoundingClientRect().bottom > edge + 1;
  const row = side.scrollTop > 0 && Array.from(side.querySelectorAll(".dsc-block, .dsc-line")).find(below);
  if (!row) return null;
  const lines = Array.from(row.querySelectorAll("li")), at = row.getBoundingClientRect().top < edge ? lines.findIndex((node) => node.getBoundingClientRect().height && below(node)) : -1;
  const words = at >= 0 ? lines[at].textContent : "", was = (lines[at] || row).getBoundingClientRect().top;
  return () => {
    if (!row.isConnected) return;
    const now = at >= 0 ? Array.from(row.querySelectorAll("li")) : [];
    side.scrollTop += (now.find((node) => node.textContent === words) || now[at] || row).getBoundingClientRect().top - was;
  };
}

// Sections that keep their place by their key, so a part that comes or goes does not close or move the others.
function studioChatPaintKeyed(host, rows, kind) {
  if (!host) return;
  const there = {};
  Array.from(host.children).forEach((node) => { there[node.dataset.key] = node; });
  rows.forEach((row, index) => {
    let node = there[row.key];
    if (!node) {
      node = document.createElement("section");
      node.dataset.key = row.key;
      node.className = `${kind} ${kind}-${row.key}`;
    }
    delete there[row.key];
    if (host.children[index] !== node) host.insertBefore(node, host.children[index] || null);
    studioChatRefill(node, row.html);
  });
  Object.values(there).forEach((node) => node.remove());
}

function studioChatNewMark(is) {
  return is ? ` <span class="dsc-new">${studioEsc(studioChatWord("Changed"))}</span>` : "";
}

// The pictures the build follows: the ones they like, or all of them while they like none.
function studioChatGoodPictures(view) {
  const pictures = (view.pictures || []).filter((picture) => picture.status !== "failed");
  const liked = pictures.filter((picture) => picture.liked === true);
  return liked.length ? liked : pictures;
}

// What one reads in a minute before the yes: [{key, html}], only what there is something to say about.
function studioChatShortBlocks(view, short) {
  const fresh = short.new || {}, isNew = (key, index) => (fresh[key] || []).includes(index), any = (...keys) => keys.some((key) => (fresh[key] || []).length > 0);
  const head = (words, changed) => `<h3>${studioEsc(studioChatWord(words))}${studioChatNewMark(changed)}</h3>`;
  const row = (is, html) => `<li${is ? ` class="new"` : ""}>${html}</li>`;
  const told = (item) => `<strong>${studioEsc(item.asked)}:</strong> ${studioEsc(item.now)}`;
  const change = (about) => `<button class="dsc-link" type="button" data-do="change" data-value="${studioEsc(about)}" aria-label="${studioEsc(studioChatWord("Change"))}: ${studioEsc(about)}">${studioEsc(studioChatWord("Change"))}</button>`;
  const fold = (key, words, items) => items.length ? `<details data-key="${key}"><summary><span>${studioEsc(words)}</span>${studioChatNewMark(any(key))}</summary><ul>${items.map((item, index) => row(isNew(key, index), `<span>${told(item)}</span>`)).join("")}</ul></details>` : "";
  const blocks = [];

  if ((short.idea || []).length) blocks.push({ key: "idea", html: `<p>${studioEsc(short.idea.join(" "))}${studioChatNewMark(any("idea"))}</p>` });

  const goal = short.goal ? `<p class="dsc-goal"><strong>${studioEsc(short.goal.label)}:</strong> ${studioEsc(short.goal.text)}</p>` : "";
  const good = (short.good || []).length ? `<p class="dsc-goal"><strong>${studioEsc(studioChatWord("Good to know"))}:</strong> ${studioEsc(short.good.join(" "))}</p>` : "";
  if ((short.steps || []).length || goal || good) {
    blocks.push({ key: "do", html: `${head("What you do", any("steps", "goal", "good"))}<ol>${(short.steps || []).map((step, index) => row(isNew("steps", index), studioEsc(step))).join("")}</ol>${goal}${good}` });
  }

  const screen = view.screen || {};
  const drawn = screen.url ? `<button class="dsc-short-screen" type="button" data-do="screen" data-value="${studioEsc(screen.version)}/play" aria-label="${studioEsc(studioChatWord("Look closer"))}: ${studioEsc(screen.title)}"><img src="${studioEsc(screen.small || screen.url)}" alt="${studioEsc(screen.title)}"></button>`
    : screen.status === "drawing" ? `<div class="dsc-short-screen dsc-pic-wait" role="img" aria-label="${studioEsc(screen.label || "")}"><span class="dsc-dots"><i></i><i></i><i></i></span></div>` : "";
  // Five small ones beside "What you do". All of them stand in "The look".
  const pictures = studioChatGoodPictures(view).slice(0, 5).map((picture) => `<div class="dsc-pic" data-pic="${studioEsc(picture.id)}" data-part="short"></div>`).join("");
  const colours = (short.colours || []).map((colour) => `<span><i style="background:${studioEsc(colour.hex)}"></i>${studioEsc(colour.name || colour.hex)}</span>`).join("");
  if (drawn || pictures) blocks.push({ key: "looks", html: `${head("How it looks")}<div class="dsc-short-pics">${drawn}${pictures}</div>` });
  else if (colours || short.look) blocks.push({ key: "looks", html: `${head("How it looks")}${colours ? `<p class="dsc-colours">${colours}</p>` : `<p>${studioEsc(short.look)}</p>`}` });

  const smaller = short.smaller || [], also = short.also || [], missing = short.missing || [];
  if (smaller.length || missing.length) {
    const names = (short.names || []).join(" \u00b7 ");      // a wish that waits behind a closed line is still named on it
    blocks.push({ key: "smaller", html: (smaller.length ? `${head("Different from what you asked", any("smaller"))}<ul>${smaller.map((item, index) => row(isNew("smaller", index), `<span>${told(item)}</span>${change(item.asked)}`)).join("")}</ul>` : "") +
      fold("also", studioChatWord("And {0} more", also.length) + (names ? `: ${names}` : ""), also) +
      fold("missing", missing.map((item) => item.title || `${item.asked}: ${item.now}`).join(" "), missing) });
  }

  const decided = short.decided || [];
  if (decided.length || short.left) {
    blocks.push({ key: "decided", html: `${head("What I decided alone", any("decided"))}<ul>${decided.map((item, index) => row(isNew("decided", index),
      `<span>${item.question ? `<strong>${studioEsc(item.question)}${/[?!.:]$/.test(item.question) ? "" : ":"}</strong> ` : ""}${studioEsc(item.answer)}</span>${change(item.about)}`)).join("")}</ul>${short.left ? `<button class="dsc-link" type="button" data-do="part" data-value="choices">${studioEsc(studioChatWord(decided.length ? "And {0} more" : "{0} things", short.left))}</button>` : ""}` });
  }
  return blocks;
}

// One part of the full template: a line that opens to everything in it.
function studioChatPartHtml(section, short, screen) {
  const lines = section.lines || [], fresh = section.new || [];
  const inside = (section.key === "screen" ? screen || "" : section.key === "look" ? `<div id="dsc-gallery"></div>` : "") +
    (lines.length ? `<ul>${lines.map((line, index) => `<li${fresh.includes(index) ? ` class="new"` : ""}>${studioChatLineHtml(line, section.colours)}</li>`).join("")}</ul>` : `<p class="dsc-muted">Nothing special here.</p>`);
  return `<details data-key="${studioEsc(section.key)}"><summary><h3>${studioEsc(section.title)}</h3><span class="dsc-few">${studioEsc((short.parts || {})[section.key] || "")}</span>${studioChatNewMark(section.changed)}</summary><div class="dsc-line-body dsc-part">${inside}</div></details>`;
}

// One line of the template. The first words stand out ("Tank: heavy and
// slow"), a decision shows its question and who made it, steps keep their
// number, and colours are shown as colours.
function studioChatLineHtml(line, colours) {
  const text = String(line);
  const choice = text.match(/^(You|DEX) decided:\s+(?:([^?:]+[?:])\s+)?([\s\S]+)$/);
  if (choice) {
    return `${choice[2] ? `<strong>${studioEsc(choice[2])}</strong> ` : ""}${studioEsc(choice[3])} <small>${choice[1] === "You" ? "Your choice" : "DEX chose this"}</small>`;
  }
  const step = text.match(/^(\d{1,2})\.\s+([\s\S]+)$/);
  if (step) return `<b class="dsc-n">${step[1]}</b>${studioEsc(step[2])}`;
  const match = text.match(/^([^:.!?]{1,48}):\s+([\s\S]+)$/);
  if (!match) return studioEsc(text);
  const rest = (colours || []).length && /^colou?rs?$/i.test(match[1])
    ? `<span class="dsc-colours">${colours.map((colour) =>
      `<span><i style="background:${studioEsc(colour.hex)}"></i>${studioEsc(colour.name || colour.hex)}</span>`).join("")}</span>`
    : studioEsc(match[2]).replace(/ ((?:Your goal|Looks like): [\s\S]*)$/, ` <span class="dsc-extra">$1</span>`);
  return `<strong>${studioEsc(match[1])}:</strong> ${rest}`;
}

function studioChatPaintParts(host, sections, page, screen) {
  if (!host) return;
  const first = !host.children.length;
  sections.forEach((section, index) => {
    const lines = section.lines || [];
    const picture = section.key === "screen" ? screen || "" : "";
    const body = `${picture}<ul>${lines.map((line) => `<li>${studioChatLineHtml(line, section.colours)}</li>`).join("")}</ul>`;
    const tick = `<span class="dsc-tick">${section.done ? studioChatIcon("check") : ""}</span>`;
    const title = `<span class="dsc-part-title">${studioEsc(section.title)}</span>`;
    let html = `<div class="dsc-part-empty">${tick}${title}</div>`;
    if (page) {
      html = `<h3>${studioEsc(section.title)}</h3>${lines.length ? body : `<p class="dsc-muted">Nothing special here.</p>`}`;
    } else if (lines.length) {
      html = `<details><summary>${tick}${title}<span class="dsc-part-peek">${studioChatLineHtml(lines[0])}</span></summary>${body}</details>`;
    }
    let node = host.children[index];
    if (!node) {
      node = document.createElement("section");
      host.appendChild(node);
    }
    const before = node.querySelector("details");
    const wasOpen = !!(before && before.open);
    const menus = !!node.querySelector(".dsc-menus[open]");
    const hadFocus = node.contains(document.activeElement);
    if (studioChatFill(node, html)) {
      const after = node.querySelector("details");
      if (after && wasOpen) after.open = true;
      if (menus && node.querySelector(".dsc-menus")) node.querySelector(".dsc-menus").open = true;
      if (after && hadFocus) after.querySelector("summary").focus();
      node.className = "dsc-part" + (section.done ? " ready" : (lines.length ? " started" : "")) + (first || page ? "" : " fresh");
    }
  });
  while (host.children.length > sections.length) host.lastElementChild.remove();
}

function studioChatPaintGallery(host, view, page) {
  if (!host) return;
  const pictures = page ? studioChatGoodPictures(view) : (view.pictures || []).filter((picture) => picture.status !== "failed");
  const busy = (studioState.chat || {}).busy === "more-pictures";
  const more = view.stage === "talk" && !view.working && pictures.some((picture) => picture.status === "ready")
    ? `<button class="dsc-link" type="button" data-do="more-pictures"${busy ? " disabled" : ""}>Draw more pictures</button>` : "";
  studioChatFill(host, pictures.length ? `<div class="dsc-gallery${page ? " page" : ""}">
      ${page ? "" : "<h3>Pictures</h3>"}
      <div class="dsc-gallery-grid">${pictures.map((picture) =>
        `<div class="dsc-pic" data-pic="${studioEsc(picture.id)}" data-part="${page ? "page" : "side"}"></div>`).join("")}</div>${more}
    </div>` : "");
}

function studioChatCanLike(view) {
  return view.stage === "talk" || view.stage === "template";
}

// Fill every picture tile on screen. A tile is rebuilt only when its picture
// changes state; liking only flips an attribute.
function studioChatPaintPictures(view) {
  const canLike = studioChatCanLike(view);
  (view.pictures || []).forEach((picture) => {
    document.querySelectorAll(`#dsc [data-pic="${CSS.escape(String(picture.id))}"]`).forEach((tile) => {
      if (tile.dataset.part !== "foot") {
        // On the short page a small picture only opens; liking waits in the large view.
        studioChatFill(tile, studioChatPictureHtml(picture, canLike && tile.dataset.part !== "short", ["side", "mine", "short"].includes(tile.dataset.part)));
      }
      tile.classList.toggle("liked", picture.liked === true);
      const button = tile.querySelector(`[data-do="like"]`);
      if (button) button.setAttribute("aria-pressed", String(picture.liked === true));
    });
  });
}

function studioChatPictureHtml(picture, canLike, small) {
  const title = studioEsc(picture.title || "Picture of your game");
  const id = studioEsc(picture.id);
  if (picture.status === "drawing") {
    return `<div class="dsc-pic-wait" role="img" aria-label="Drawing: ${title}"><span class="dsc-dots"><i></i><i></i><i></i></span>${small ? "" : `<span>${title}</span>`}</div>`;
  }
  if (picture.status === "failed" || !picture.url) {
    return `<div class="dsc-pic-wait failed"><span>${studioEsc(picture.error || "This picture didn't work out.")}</span></div>`;
  }
  const image = `<img src="${studioEsc(picture.url)}" alt="${title}">`;
  const caption = small ? "" : `<span class="dsc-pic-title">${title}</span>`;
  if (!canLike) {
    return `<button class="dsc-pic-main" type="button" data-do="look" data-value="${id}" aria-label="Look closer: ${title}">${image}${caption}</button>`;
  }
  return `<button class="dsc-pic-main" type="button" data-do="like" data-value="${id}" aria-pressed="false" aria-label="I like this: ${title}">${image}
      <span class="dsc-heart">${studioChatIcon("heart")}<span>You like this</span></span>${caption}</button>
    <button class="dsc-pic-look" type="button" data-do="look" data-value="${id}" aria-label="Look closer: ${title}">${studioChatIcon("expand")}</button>`;
}

function studioChatRunState(state) {
  const text = String(state || "").toLowerCase();
  if (/^(done|ok|complete|finished|success)/.test(text)) return "done";
  if (/^(run|now|active|working|started)/.test(text)) return "now";
  if (/^(fail|error|problem|warn)/.test(text)) return "failed";
  if (/^skip/.test(text)) return "skipped";
  return "later";
}

function studioChatRunIcon(state, waiting) {
  if (state === "done") return studioChatIcon("check");
  if (state === "failed" || state === "skipped") return studioChatIcon("warn");
  if (state !== "now") return "";
  return waiting ? studioChatIcon("clock") : `<i class="dsc-spin"></i>`;
}

function studioChatPaintRun(host, view) {
  if (!host) return;
  const run = view.run || {};
  const live = studioChatIsBuilding(view);
  const waiting = studioChatIsWaiting(view);
  const heading = waiting ? "The build is taking a break" : live ? "Building your game"
    : ({ stopped: "The build is paused", failed: "The build stopped" })[run.status] || "Finished";
  const percent = Math.max(0, Math.min(100, Math.round(Number(run.percent || 0))));
  const steps = (run.steps || []).map((step) => {
    let state = studioChatRunState(step.state);
    if (state === "now" && !live) state = "later";
    return `<li class="${state}"${state === "now" ? ` aria-current="step"` : ""}><span class="dsc-tick">${studioChatRunIcon(state, waiting)}</span>
      <span><span class="dsc-run-label">${studioEsc(step.label)}</span>${step.note ? `<span class="dsc-run-note">${studioEsc(step.note)}</span>` : ""}</span></li>`;
  }).join("");
  const facts = [];
  if (run.started_at && live) facts.push(`Started ${studioChatAgo(run.started_at)}.`);
  if (run.cost_usd != null) facts.push(`${studioChatSpent(run.cost_usd, run.limit_usd || 0)}.`);
  const stopping = (studioState.chat || {}).busy === "stop";
  studioChatFill(host, `${view.stage === "building" ? `<h2>${heading}</h2>` : ""}
    ${live ? `<p class="dsc-muted">${waiting ? "It goes on by itself." : "You don't have to do anything."} You can close this page and come back later.</p>
    <div class="dsc-bar" role="progressbar" aria-label="Build progress" aria-valuemin="0" aria-valuemax="100" aria-valuenow="${percent}"><i style="width:${percent}%"></i></div>` : ""}
    <ol class="dsc-run">${steps}</ol>
    ${facts.length ? `<p class="dsc-muted">${studioEsc(facts.join(" "))}</p>` : ""}
    ${live ? `<button class="dsc-link" type="button" data-do="stop"${stopping ? " disabled" : ""}>${stopping ? "Stopping…" : "Stop the build"}</button>` : ""}`);
}

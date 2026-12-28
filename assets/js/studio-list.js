/* ===== Cinti DEX - Studio: what goes with the list of all games ===== */
// The two quiet buttons of every entry, the line that says what has just happened, the mark on a card that is new, and
// choosing several at once.
// The list is written anew after every change (studioRenderProjects), so all of it lives in studioState and is painted again.

function studioSize(bytes) {
  let size = Number(bytes) || 0, unit = 0;
  while (size >= 1000 && unit < 3) { size /= 1000; unit += 1; }
  return `${size.toFixed(unit === 3 || (unit && size < 10) ? 1 : 0)} ${["bytes", "KB", "MB", "GB"][unit]}`;
}

// Each game and each chat once, with nothing but [{kind: "game" or "chat", id, name}].
function studioThings(things) {
  const seen = new Map();
  Array.from(things).forEach(({ kind, id, name }) => { if (!seen.has(`${kind}:${id}`)) seen.set(`${kind}:${id}`, { kind, id, name: name || "" }); });
  return [...seen.values()];
}

// "4 games", "2 chats", "5 games and chats"
function studioCountOf(things) {
  const games = things.filter((item) => item.kind === "game").length;
  const [one, many] = games === things.length ? ["game", "games"] : (games ? ["", "games and chats"] : ["chat", "chats"]);
  return `${things.length} ${things.length === 1 ? one : many}`;
}

// The two quiet buttons of a game or a chat: see studio-archive.js and studio-remove.js.
function studioAwayHtml(kind, id, name) {
  const what = `data-kind="${kind}" data-id="${studioEsc(id)}" data-name="${studioEsc(name)}"`;
  return `<span class="dsc-away">
      <button type="button" ${what} onclick="studioArchiveAsk([this.dataset])" aria-label="Archive ${studioEsc(name)}">${studioChatIcon("box")}Archive</button>
      <button type="button" ${what} onclick="studioRemoveAsk([this.dataset])" aria-label="Delete ${studioEsc(name)}">${studioChatIcon("bin")}Delete</button>
    </span>`;
}

// Its tick box while several are chosen.
function studioTickHtml(kind, id, name) {
  return `<label class="dsc-choose"><input type="checkbox" data-kind="${kind}" data-id="${studioEsc(id)}" data-name="${studioEsc(name)}" onchange="studioSeveralTick(this)" aria-label="Choose ${studioEsc(name)}"></label>`;
}

function studioListPaint() {
  if (studioState.mode !== "list") return;
  studioArchivePaint();
  studioFreshPaint();
  studioSaidPaint();
  studioSeveralPaint();
}

// The list as it is now. Whoever still has the question open over a chat or a project page comes to the list with it;
// whoever has gone on to something else stays there.
async function studioListShow(state) {
  if (studioState.mode === "list") await studioLoadProjects({ quiet: true });
  else if (state && studioState.question === state) await studioLoadProjects();
}

// After the window: the list is read again when something was done, or when it showed what is not so any more (stale).
function studioListAfter(state) {
  if (studioState.mode !== "list") { if (state.done) studioLoadProjects(); }
  else if (state.done || state.stale) studioLoadProjects({ quiet: true });
}

// ---------------------------------------------------------------------------
// Where the keyboard is
// ---------------------------------------------------------------------------

// Every button of the list that is written exactly like this one. A game can stand in both lists.
function studioListSame(html) {
  return html ? Array.from(studioRoot().querySelectorAll("button, input, summary")).filter((el) => el.outerHTML === html) : [];
}

// Write the list anew, and give the keyboard its button back, if that is still there.
function studioListKeep(write) {
  const here = document.activeElement, html = here && here.outerHTML, at = studioListSame(html).indexOf(here);
  write();
  if (at >= 0) studioListFocus(html, at);
}

// The window is gone, or a message is closed, and the button they pressed may be gone too. Then the keyboard goes on at the line
// that says what happened, or at the games. A button in the folded part takes no keyboard, so each is tried.
function studioListFocus(html, at = 0) {
  const here = document.activeElement;
  if (studioState.mode !== "list" || (here && here !== document.body)) return;
  const same = studioListSame(html);
  const next = [same[at], ...same, studioState.said && document.getElementById("dsc-said"),
    ...[".dsc-games button", ".dsc-hero button"].map((where) => studioRoot().querySelector(where))];
  for (const el of next.filter(Boolean)) {
    el.focus({ preventScroll: true });
    if (document.activeElement === el) return;
  }
}

// ---------------------------------------------------------------------------
// The line that says what has just happened
// ---------------------------------------------------------------------------

// said: {text, more: [text], buttons: [[words, what it does]], trouble}, or null when it is over. It waits until the list is on
// the screen. What did not work stays above what comes after it ("before") until they close it.
function studioSay(said) {
  const open = studioSaid().filter((item) => item.trouble);
  studioState.said = said;
  if (said && open.length) said.before = open;
  if (studioState.mode === "list") studioSaidPaint();
}

function studioSaid() {
  const said = studioState.said;
  return said ? [...(said.before || []), said] : [];
}

function studioSaidClose(at) {
  const left = studioSaid().filter((_item, index) => index !== at), said = left.pop() || null;
  if (said) said.before = left;
  studioState.said = said;
  studioSaidPaint();
  studioListFocus("");
}

function studioSaidPaint() {
  const place = document.getElementById("dsc-said"), said = studioState.said;
  if (!place) return;
  place.hidden = !said;
  place.innerHTML = studioSaid().map((item, index) => `<div class="dsc-said-one">
    <div><p>${studioEsc(item.text)}</p>${(item.more || []).map((text) => `<p class="dsc-muted">${studioEsc(text)}</p>`).join("")}</div>
    <div class="dsc-said-buttons">${(item.buttons || []).map(([words], at) =>
      `<button class="dsc-quiet" type="button" onclick="studioSaid()[${index}].buttons[${at}][1]()">${studioEsc(words)}</button>`).join("")}
    <button class="dsc-said-close" type="button" onclick="studioSaidClose(${index})" aria-label="Close this message">${studioChatIcon("close")}</button></div></div>`).join("");
  if (!said) return;
  if (said.shown) return;
  said.shown = true;
  const aloud = document.getElementById("dsc-said-aloud");      // read out once, however often the list is written anew
  setTimeout(() => { aloud.textContent = [said.text, ...(said.more || [])].join(" "); }, 150);
}

// ---------------------------------------------------------------------------
// The mark on a card that is new
// ---------------------------------------------------------------------------

// keys: "game:ID", "chat:ID" or "file:NAME", as in data-thing of a card
function studioFresh(keys) {
  studioState.fresh = keys;
  studioFreshPaint();
  clearTimeout(studioState.freshWait);
  studioState.freshWait = setTimeout(() => { studioState.fresh = []; studioFreshPaint(); }, 6000);
}

function studioCards(key) {
  return Array.from(studioRoot().querySelectorAll("[data-thing]")).filter((card) => !key || card.dataset.thing === key);
}

function studioFreshPaint() {
  studioCards().forEach((card) => card.classList.toggle("dsc-fresh-card", studioState.fresh.includes(card.dataset.thing)));
}

// ---------------------------------------------------------------------------
// Several at once: tick boxes and a bar
// ---------------------------------------------------------------------------

function studioSeveral(on) {
  if (!on && !studioState.several) return;
  studioState.several = on ? [] : null;
  if (on) studioSay(null);
  studioSeveralPaint();
  const first = studioRoot().querySelector(on ? ".dsc-choose input" : ".dsc-choose-several");
  if (first) first.focus({ preventScroll: true });
}

function studioSeveralTick(box) {
  const { kind, id, name } = box.dataset;
  const others = (studioState.several || []).filter((item) => item.kind !== kind || item.id !== id);
  studioState.several = box.checked ? [...others, { kind, id, name }] : others;
  studioSeveralPaint();
}

// What is ticked and can still be archived or deleted: not what has gone meanwhile.
function studioSeveralChosen() {
  return (studioState.several || []).filter((item) => studioCards(`${item.kind}:${item.id}`).some((card) => !card.classList.contains("dsc-busy")));
}

function studioSeveralPaint() {
  const root = studioRoot(), on = !!studioState.several;
  root.classList.toggle("dsc-ticking", on);
  root.querySelectorAll(".dsc-choose input").forEach((box) => {      // a game can stand in both lists
    box.checked = on && studioState.several.some((item) => item.kind === box.dataset.kind && item.id === box.dataset.id);
  });
  let bar = document.getElementById("dsc-several-bar");
  if (!on) { if (bar) bar.remove(); return; }
  if (!bar) {
    root.insertAdjacentHTML("beforeend", `<div class="dsc-several-bar" id="dsc-several-bar" role="region" aria-label="Several at once">
      <p id="dsc-several-count" role="status"></p>
      <button class="dsc-quiet" type="button" onclick="studioSeveral(false)">Cancel</button>
      <button class="dsc-quiet dsc-danger" id="dsc-several-delete" type="button" onclick="studioRemoveAsk(studioSeveralChosen())">Delete…</button>
      <button class="dsc-go small" id="dsc-several-archive" type="button" onclick="studioArchiveAsk(studioSeveralChosen())">Archive…</button>
    </div>`);
  }
  const chosen = studioSeveralChosen(), words = chosen.length ? `${chosen.length} chosen` : "Tick the games you mean.";
  const count = document.getElementById("dsc-several-count");
  if (count.textContent !== words) count.textContent = words;
  ["archive", "delete"].forEach((name) => { document.getElementById("dsc-several-" + name).disabled = !chosen.length; });
}

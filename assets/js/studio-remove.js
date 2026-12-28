/* ===== Cinti DEX - Studio: delete games and chats ===== */
// "Delete" of every entry (studioAwayHtml in studio-list.js) opens one question, for one game or for many. The server says what
// would be lost, and deletes only what it has shown: /api/studio-remove. The window is in studio-question.js.

// things: [{kind: "game" or "chat", id, name}]. Without any it only finishes what an earlier time left behind.
async function studioRemoveAsk(things) {
  const state = { things: studioThings(things), plan: null, busy: false, done: false };
  state.closed = () => studioListAfter(state);
  if (!state.things.length) return;
  studioQuestionOpen(state);
  const one = state.things.length === 1;
  studioQuestionDraw(state, studioRemoveTitle(state.things), studioQuestionWaitHtml(`Looking what is in ${one ? "it" : "them"}…`), { keep: studioRemoveKeep(state) });
  const query = state.things.map((item) => `${item.kind}=${encodeURIComponent(item.id)}`);
  try {
    studioRemoveQuestion(state, await studioFetchAgain("/api/studio-remove?" + query.join("&")));
  } catch (err) {
    studioQuestionDraw(state, studioRemoveTitle(state.things), studioQuestionWhyHtml(studioRemoveProblem(err)), { keep: "Close" });
  }
}

function studioRemoveTitle(things) {
  const [first] = things;
  return `Delete ${things.length > 1 ? studioCountOf(things) : (first.name ? `“${first.name}”` : "this")}?`;
}

function studioRemoveKeep(state) {
  return state.things.length === 1 ? "Keep it" : "Keep them";
}

function studioRemoveProblem(err) {
  return studioIsOld(err) ? "DEX was updated. Restart DEX, then you can delete games here." : studioChatProblem(err);
}

function studioRemoveQuestion(state, plan, problem) {
  state.plan = plan;
  state.shown = "";
  state.stale = plan.items.some((item) => item.refused);        // the list offered something that can't be done
  const goes = plan.items.filter((item) => !item.refused), one = state.things.length === 1;
  if (one) state.things[0].name = state.things[0].name || plan.items[0].name;
  const title = goes.length ? studioRemoveTitle(goes)
    : (one ? `“${state.things[0].name}” can't be deleted now` : "None of these can be deleted now");
  studioQuestionDraw(state, title, studioQuestionWhyHtml(problem) + studioRemovePlanHtml(plan), goes.length
    ? { keep: studioRemoveKeep(state), other: ["Archive instead", () => studioArchiveAsk(state.things)], go: ["Delete for good", studioRemoveGo], danger: true }
    : { keep: "Close" });
}

// What is lost, in the words the server has for it.
function studioRemoveLost(item) {
  const size = `${item.whole ? "" : "at least "}${studioSize(item.bytes)}`;
  const all = item.kind === "game" && item.folder ? [`the game with all its files (${size})`] : [];
  const lost = all.concat(item.lost || []);
  return lost.length ? lost : ["only its entry in this list"];
}

function studioRemovePlanHtml(plan) {
  const goes = plan.items.filter((item) => !item.refused), stays = plan.items.filter((item) => item.refused);
  let html = "";
  if (goes.length === 1) {
    html += `<p>${plan.items.length > 1 ? `“${studioEsc(goes[0].name)}”: lost` : "Lost"} for good, and nobody can bring it back:</p>
      <ul class="dsc-question-holds">${studioRemoveLost(goes[0]).map((text) => `<li>${studioEsc(text)}</li>`).join("")}</ul>
      ${goes[0].notes.map((note) => `<p class="dsc-muted">${studioEsc(note)}</p>`).join("")}`;
  } else if (goes.length) {
    html += `<p>All of this is lost for good, ${studioSize(plan.bytes)} together, and nobody can bring it back:</p>`
      + studioQuestionListHtml(goes.map((item) => ({ name: item.name, text: studioRemoveLost(item).join(", "), small: item.notes })), "What is lost");
  }
  if (stays.length) {
    html += (goes.length ? `<p>${stays.length === 1 ? "This one stays" : "These stay"}:</p>` : "")
      + studioQuestionListHtml(stays.map((item) => ({ name: plan.items.length > 1 ? item.name : "", text: item.refused })), "What stays");
  }
  return html;
}

// ---------------------------------------------------------------------------
// Doing it
// ---------------------------------------------------------------------------

async function studioRemoveGo() {
  const state = studioState.question;
  if (!state || state.busy || !state.plan) return;
  const ids = (kind) => state.things.filter((item) => item.kind === kind).map((item) => item.id);
  state.busy = state.done = true;     // from here on the list has to be read again
  studioSeveral(false);
  const order = { method: "POST", body: JSON.stringify({ games: ids("game"), chats: ids("chat"), confirm: state.plan.confirm }) };
  let job = { items: [] }, fails = 0, twice = false;
  try {
    while (!job.done) {
      studioRemoveProgress(state, job, fails);
      if (job.id || fails) await new Promise((resolve) => setTimeout(resolve, 1000));
      try {
        job = await (job.id ? studioFetch("/api/studio-remove/jobs/" + encodeURIComponent(job.id)) : studioFetch("/api/studio-remove", order));
        fails = 0;
      } catch (err) {
        fails += 1;
        if (!studioIsGap(err) || fails > 30) throw err;    // a short gap in the connection is nothing to worry about
        twice = twice || !job.id;        // DEX may have it already, and only the answer got lost
      }
    }
    if (twice && (job.changed || job.problem)) { await studioRemoveSee(state); return; }
    state.busy = false;
    if (!job.changed) await studioRemoveEnd(state, job);
    else if (studioState.question === state) studioRemoveQuestion(state, job.changed, job.problem);
    else studioSay({ text: job.problem, trouble: true });
  } catch (err) {
    let why = err;
    if (job.id && err.status === 404) {        // DEX was started again meanwhile
      try { await studioRemoveSee(state); return; } catch (other) { why = other; }
    }
    state.busy = false;
    const title = "I can't see whether all is deleted";
    if (studioState.question === state) studioQuestionDraw(state, title, studioQuestionWhyHtml(studioChatProblem(why)), { keep: "Close" });
    else studioSay({ text: `${title}.`, more: [studioChatProblem(why)], trouble: true });
  }
}

// Nobody can say any more what became of it, so the lists are asked: what they still have was not deleted.
async function studioRemoveSee(state) {
  const [{ projects }, { chats }, { unfinished = [] }] = await Promise.all(
    ["/api/projects", "/api/studio-chat?limit=200", "/api/studio-remove"].map((at) => studioFetchAgain(at)));
  const there = new Set([...projects.map((game) => `game:${game.id}`), ...chats.map((chat) => (chat.project_id ? `game:${chat.project_id}` : `chat:${chat.id}`))]);
  const half = unfinished.map(({ name, why }) => ({ name, why, state: "partly" }));
  const items = state.plan.items.filter((item) => !item.refused && !half.some((left) => left.name === item.name)).map((item) => (
    there.has(`${item.kind}:${item.id}`) ? { ...item, state: "kept", why: "It is still there, as it was." } : { ...item, state: "removed", freed: item.bytes }));
  state.busy = false;
  await studioRemoveEnd(state, { items: [...items, ...half], problem: "" });
}

function studioRemoveProgress(state, job, fails) {
  const ready = job.items.filter((item) => !["waiting", "now"].includes(item.state)).length;
  const now = job.items.find((item) => item.state === "now");
  const words = fails > 3 ? "I can't reach DEX right now. I keep trying." : now ? now.name + (job.items.length > 1 ? ` (${ready + 1} of ${job.items.length})` : "") : "One moment";
  const key = `deleting ${words}`;
  if (state.shown === key) return;
  state.shown = key;
  studioQuestionDraw(state, "Deleting…", `${studioQuestionWaitHtml(words)}
    <p class="dsc-muted">A big game needs a few minutes. You can close this, it goes on by itself.</p>`, { keep: "Close" });
}

// All gone: the window closes, and a line on the list says so. Anything else stays in the window, with the reason.
async function studioRemoveEnd(state, job) {
  const known = new Set(state.plan.items.filter((item) => item.refused).map((item) => item.id));
  const freed = job.items.reduce((sum, item) => sum + (item.freed || 0), 0);
  const gone = job.items.filter((item) => item.state === "removed");
  const trouble = job.items.filter((item) => item.state !== "removed" && !(item.state === "kept" && known.has(item.id)));
  const text = gone.length ? `${gone.length === 1 ? `“${gone[0].name}” is` : `${studioCountOf(gone)} are`} deleted.${freed ? ` ${studioSize(freed)} are free again.` : ""}` : "";
  // Next time it asks only for what is still there; what is half deleted is finished by any call.
  const kept = trouble.filter((item) => item.state === "kept").map(({ kind, id, name }) => ({ kind, id, name }));
  const again = ["Try again", () => (kept.length ? studioRemoveAsk(kept) : studioRemoveFinish())];
  await studioListShow(state);
  state.done = false;
  if (!trouble.length && !job.problem) {
    if (studioState.question === state) studioQuestionClose();
    studioSay({ text: text || "There was nothing left to delete." });
  } else if (studioState.question === state) {
    studioQuestionDraw(state, "Not all is deleted", studioQuestionWhyHtml(job.problem) + (text ? `<p>${studioEsc(text)}</p>` : "")
      + (trouble.length ? studioQuestionListHtml(trouble.map((item) => ({ name: item.name, text: item.why })), "What is still there") : ""),
      { keep: "Close", go: trouble.length ? again : null });
  } else {
    studioSay({ text: [text, "Not all is deleted."].join(" ").trim(), more: [job.problem, ...trouble.map((item) => `“${item.name}”: ${item.why}`)].filter(Boolean),
      buttons: trouble.length ? [again] : [], trouble: true });
  }
}

// Nothing new is deleted here, so there is nothing to ask.
async function studioRemoveFinish() {
  const state = { things: [], plan: null, busy: false, done: false };
  state.closed = () => studioListAfter(state);
  studioQuestionOpen(state);
  studioRemoveProgress(state, { items: [] });
  try {
    state.plan = await studioFetch("/api/studio-remove");
  } catch (err) {
    studioQuestionDraw(state, "Not all is deleted", studioQuestionWhyHtml(studioRemoveProblem(err)), { keep: "Close" });
    return;
  }
  if (studioState.question === state) await studioRemoveGo();
}

// A line on the home page when something is only half deleted.
async function studioRemoveLeft() {
  let left = [];
  try { left = (await studioFetch("/api/studio-remove")).unfinished || []; } catch (err) { return; }
  const place = document.getElementById("dsc-left");
  if (!place || !left.length) return;
  place.innerHTML = `<div class="dsc-notice"><h2>Not all is deleted</h2>
    ${left.map((item) => `<p><strong>${studioEsc(item.name)}</strong>: ${studioEsc(item.why)}</p>`).join("")}
    <button class="dsc-quiet" type="button" onclick="studioRemoveFinish()">Finish deleting</button></div>`;
}

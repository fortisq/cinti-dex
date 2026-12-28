/* ===== Cinti DEX - Studio: put games into the archive and bring them back ===== */
// The questions and the archive below the games. What the server is doing with a game, and how it ended, is in
// studio-archive-jobs.js. The server knows everything and has the words for it: /api/studio-archive.

function studioArchiveOrder(body) {
  return body ? { method: "POST", body: JSON.stringify(body) } : {};
}

function studioArchiveFetch(path, body) {
  return studioFetchAgain("/api/studio-archive" + path, studioArchiveOrder(body));
}

// Begin a job. Its answer can get lost on the way, and a small game is packed before anybody asks again. So the jobs are looked at
// first: is it there already? mine: which job is meant. The answer is the job, or {taken} as the server says it.
async function studioArchiveBegin(path, body, mine) {
  const known = new Set(studioState.archive.jobs.map((job) => job.id));
  for (let turn = 0; ; turn += 1) {
    try {
      const { jobs } = turn ? await studioFetch("/api/studio-archive/jobs") : { jobs: [] };
      const begun = jobs.filter((job) => mine(job) && !known.has(job.id)).pop();
      if (begun) return begun;
      const answer = await studioFetch("/api/studio-archive" + path, studioArchiveOrder(body));
      return answer.job || answer;
    } catch (err) {
      if (!studioIsGap(err) || turn >= 7) throw err;
      await new Promise((resolve) => setTimeout(resolve, 1000));
    }
  }
}

function studioArchiveProblem(err, then) {
  return studioIsOld(err) ? `DEX was updated. Restart DEX, then ${then}.` : studioChatProblem(err);
}

// ---------------------------------------------------------------------------
// Into the archive
// ---------------------------------------------------------------------------

// things: [{kind: "game" or "chat", id, name}]
async function studioArchiveAsk(things) {
  const state = { things: studioThings(things), looks: [], busy: false, done: false };
  state.closed = () => studioListAfter(state);
  if (!state.things.length) return;
  studioQuestionOpen(state);
  const many = state.things.length > 1;
  for (const [at, thing] of state.things.entries()) {
    studioQuestionDraw(state, studioArchiveTitle(state.things),
      studioQuestionWaitHtml(many ? `Looking what is in them, ${at + 1} of ${state.things.length}…` : "Looking what is in it…"), { keep: "Not now" });
    try {
      const look = await studioArchiveFetch(`/look?${thing.kind}=${encodeURIComponent(thing.id)}`);
      thing.name = thing.name || look.name || "";
      state.looks.push({ ...thing, ...look, name: look.name || thing.name });
    } catch (err) {
      const why = studioArchiveProblem(err, "you can put games into the archive here");
      if (studioIsOld(err) || studioIsGap(err) || !many) {
        studioQuestionDraw(state, studioArchiveTitle(state.things), studioQuestionWhyHtml(why), { keep: "Close" });
        return;
      }
      state.looks.push({ ...thing, refused: why });
    }
    if (studioState.question !== state) return;
  }
  studioArchiveQuestion(state);
}

function studioArchiveTitle(things) {
  const [first] = things;
  return `Put ${things.length > 1 ? studioCountOf(things) : (first.name ? `“${first.name}”` : "this")} into the archive?`;
}

function studioArchiveQuestion(state) {
  const goes = state.looks.filter((look) => !look.refused && look.fits);
  const stays = state.looks.filter((look) => look.refused || !look.fits);
  const one = state.things.length === 1;
  state.stale = stays.some((look) => look.refused);        // the list offered something that can't be done
  if (!goes.length) {
    studioQuestionDraw(state, one ? `“${stays[0].name}” can't go into the archive now` : "None of these can go into the archive now",
      one ? studioQuestionWhyHtml(studioArchiveWhyNot(stays[0])) : studioArchiveStaysHtml(stays), { keep: "Close" });
    return;
  }
  studioQuestionDraw(state, studioArchiveTitle(goes), one ? studioArchiveOneHtml(goes[0]) : studioArchiveManyHtml(goes, stays),
    { keep: "Not now", go: ["Archive", studioArchiveGo] });
}

function studioArchiveWhyNot(look) {
  if (look.refused) return look.refused;
  return `There is not enough room on the disk for it: ${studioSize(look.missing)} are missing. Make some room, then try again.`;
}

function studioArchiveStaysHtml(stays) {
  return studioQuestionListHtml(stays.map((look) => ({ name: look.name, text: studioArchiveWhyNot(look) })), "What stays");
}

// What is in it, in the words the server has for it.
function studioArchiveHolds(look) {
  const holds = (look.kind !== "game" ? [] : look.own_files ? ["the game with all its files"] : ["what DEX knows of the game, but not its files"]).concat(look.holds || []);
  return holds.length ? holds : ["its entry in this list"];
}

function studioArchiveLinks(look) {
  const count = (look.links || []).length;
  return count ? [`${count === 1 ? "A link" : `${count} links`} to other places on this computer can't go along. What is there stays as it is.`] : [];
}

function studioArchiveOneHtml(look) {
  const left = (look.left_out || []).reduce((sum, item) => sum + item.bytes, 0);
  return `<p>Everything in it, ${studioSize(look.bytes)} now, goes into one file:</p>
    <ul class="dsc-question-holds">${studioArchiveHolds(look).map((text) => `<li>${studioEsc(text)}</li>`).join("")}</ul>
    <p>It leaves this list, and you can bring it back at any time.</p>
    ${left ? `<p class="dsc-muted">${studioSize(left)} of files that DEX can make again are left out. ${studioEsc(look.left_out_means)}</p>` : ""}
    ${[...look.notes, ...studioArchiveLinks(look)].map((note) => `<p class="dsc-muted">${studioEsc(note)}</p>`).join("")}
    <p class="dsc-muted">The file goes into the folder ${studioEsc(look.folder)}</p>`;
}

function studioArchiveManyHtml(goes, stays) {
  const sum = (key) => goes.reduce((all, look) => all + look[key], 0);
  const left = [...new Set(goes.filter((look) => (look.left_out || []).length).map((look) => look.left_out_means))];
  return `<p>Each goes into a file of its own, ${studioSize(sum("bytes"))} together. They leave this list, and you can bring them back at any time.</p>
    ${studioQuestionListHtml(goes.map((look) => ({ name: look.name, text: `${studioSize(look.bytes)}: ${studioArchiveHolds(look).join(", ")}`,
      small: [...look.notes, ...studioArchiveLinks(look)] })), "What goes into the archive")}
    ${stays.length ? `<p>${stays.length === 1 ? "This one stays" : "These stay"}:</p>${studioArchiveStaysHtml(stays)}` : ""}
    ${sum("packs") + goes[0].keeps > goes[0].free ? `<p class="dsc-muted">The disk may get full on the way. What doesn't fit stays where it is.</p>` : ""}
    ${left.length ? `<p class="dsc-muted">Left out is what DEX can make again. ${studioEsc(left.sort((a, b) => b.length - a.length)[0])}</p>` : ""}
    <p class="dsc-muted">The files go into the folder ${studioEsc(goes[0].folder)}</p>`;
}

async function studioArchiveGo() {
  const state = studioState.question;
  if (!state || state.busy || !state.looks) return;
  const goes = state.looks.filter((look) => !look.refused && look.fits), started = [], refused = [];
  state.busy = state.done = true;      // from here on the list has to be read again
  studioSeveral(false);
  studioQuestionDraw(state, studioArchiveTitle(goes), studioQuestionWaitHtml("One moment"), { keep: "Close" });
  let away = "";
  for (const look of goes) {
    try {
      if (!away) started.push(await studioArchiveBegin("", { [look.kind]: look.id }, (job) => job.kind === "archive" && job[look.kind] === look.id));
      else refused.push({ kind: look.kind, id: look.id, name: look.name, why: away });
    } catch (err) {
      const why = studioArchiveProblem(err, "you can put games into the archive here");
      if (studioIsGap(err)) away = why;           // no need to try it with each of them
      refused.push({ kind: look.kind, id: look.id, name: look.name, why });
    }
  }
  studioArchiveWatch(state, started, refused);
}

// ---------------------------------------------------------------------------
// Back from the archive
// ---------------------------------------------------------------------------

async function studioArchiveBring(file, name) {
  const state = { file, name, keep: false, busy: false, done: false };
  state.closed = () => studioListAfter(state);
  studioQuestionOpen(state);
  const title = `Bring “${name}” back?`;
  studioQuestionDraw(state, title, studioQuestionWaitHtml("One moment"), { keep: "Not now" });
  try {
    state.entry = await studioArchiveFetch(`/files/${encodeURIComponent(file)}`);
    studioArchiveBringQuestion(state, state.entry.taken);
  } catch (err) {
    state.done = err.status === 404;         // the list is not right any more
    studioQuestionDraw(state, title, studioQuestionWhyHtml(studioArchiveProblem(err, "you can bring games back here")), { keep: "Close" });
  }
}

// A name has 80 letters at most, and the number at its end counts too.
function studioArchiveShort(name) {
  const letters = [...name], [number] = name.match(/ \d+$/) || [""];
  return letters.length > 80 ? letters.slice(0, 80 - number.length).join("").trim() + number : name;
}

// taken: {why, suggestion} when something else has its place now. typed: the name they gave it.
function studioArchiveBringQuestion(state, taken, typed) {
  const entry = state.entry;
  state.taken = taken;
  studioQuestionDraw(state, `Bring “${state.name}” back?`, `${taken
      ? `${studioQuestionWhyHtml(taken.why)}
        <label class="dsc-question-name" for="dsc-question-name">It can come back under another name:</label>
        <input id="dsc-question-name" type="text" maxlength="80" autocomplete="off" value="${studioEsc(typed == null ? studioArchiveShort(taken.suggestion) : typed)}"
          onkeydown="if (event.key === 'Enter') { event.preventDefault(); studioQuestionPress('go'); }">`
      : `<p>It comes back into your list exactly as it was${entry.size_before ? `, ${studioSize(entry.size_before)}` : ""}.</p>`}
    <p>Its file in the archive goes away once everything is back.</p>
    <label class="dsc-question-tick"><input id="dsc-question-tick" type="checkbox"${state.keep ? " checked" : ""}> Keep the file in the archive too</label>
    ${entry.left_out_means ? `<p class="dsc-muted">Files that DEX can make again are not in it. ${studioEsc(entry.left_out_means)}</p>` : ""}`,
    { keep: "Not now", go: ["Bring back", studioArchiveBringGo] });
  const field = document.getElementById("dsc-question-name");
  if (taken && field && typed != null) field.focus();
}

async function studioArchiveBringGo() {
  const state = studioState.question;
  if (!state || state.busy || !state.entry) return;
  const field = state.taken ? document.getElementById("dsc-question-name") : null, name = field ? field.value.trim() : "";
  state.keep = document.getElementById("dsc-question-tick").checked;
  if (field && !name) { studioArchiveBringQuestion(state, { ...state.taken, why: "Please give it a name." }, ""); return; }
  state.busy = true;
  studioQuestionDraw(state, `Bring “${state.name}” back?`, studioQuestionWaitHtml("One moment"), { keep: "Close" });
  try {
    const answer = await studioArchiveBegin(`/files/${encodeURIComponent(state.file)}/bring-back`,
      { ...(name ? { name } : {}), then_delete: !state.keep }, (job) => job.kind === "bring-back" && job.file === state.file);
    state.busy = false;
    if (answer.taken) { studioArchiveBringQuestion(state, answer.taken); return; }
    state.done = true;
    studioArchiveWatch(state, [{ ...answer, means: state.entry.left_out_means, keep: state.keep }], []);
  } catch (err) {
    state.busy = false;
    const why = studioArchiveProblem(err, "you can bring games back here");
    if (name && err.status === 400) { studioArchiveBringQuestion(state, { ...state.taken, why }, name); return; }
    state.done = err.status === 404;
    if (studioState.question === state) studioQuestionDraw(state, `“${state.name}” is not back`, studioQuestionWhyHtml(why), { keep: "Close" });
    else studioSay({ text: `“${state.name}” is not back.`, more: [why], trouble: true });
  }
}

// ---------------------------------------------------------------------------
// Delete a file of the archive for good
// ---------------------------------------------------------------------------

async function studioArchiveDrop(file, name) {
  const state = { file, name, busy: false, done: false };
  state.closed = () => studioListAfter(state);
  studioQuestionOpen(state);
  studioQuestionDraw(state, `Delete “${name}” for good?`, studioQuestionWaitHtml("One moment"), { keep: "Keep it" });
  try {
    studioArchiveDropQuestion(state, await studioArchiveFetch(`/files/${encodeURIComponent(file)}/delete`));
  } catch (err) {
    studioArchiveDropProblem(state, err);
  }
}

function studioArchiveDropQuestion(state, entry, problem) {
  state.entry = entry;
  state.busy = false;
  const chat = entry.chats ? [`${entry.chats === 1 ? "the chat" : `${entry.chats} chats`} with ${entry.messages} ${entry.messages === 1 ? "message" : "messages"}`] : [];
  const holds = studioArchiveHolds({ ...entry, holds: chat });
  studioQuestionDraw(state, `Delete “${state.name}” for good?`, `${studioQuestionWhyHtml(problem)}
    <p>Its file in the archive (${studioSize(entry.bytes)}) is lost for good, and nobody can bring it back:</p>
    <ul class="dsc-question-holds">${holds.map((text) => `<li>${studioEsc(text)}</li>`).join("")}</ul>`,
    { keep: "Keep it", go: ["Delete for good", studioArchiveDropGo], danger: true });
}

async function studioArchiveDropGo() {
  const state = studioState.question;
  if (!state || state.busy || !state.entry) return;
  state.busy = state.done = true;
  studioQuestionDraw(state, "Deleting…", studioQuestionWaitHtml(state.name), { keep: "Close" });
  try {
    const answer = await studioArchiveFetch(`/files/${encodeURIComponent(state.file)}/delete`, { confirm: state.entry.confirm });
    if (answer.changed) studioArchiveDropQuestion(state, answer.changed, answer.why);
    else await studioArchiveDropped(state);
  } catch (err) {
    // Not there any more: it is deleted, and only the answer that said so got lost on the way.
    if (err.status === 404 && !studioIsOld(err)) await studioArchiveDropped(state);
    else studioArchiveDropProblem(state, err);
  }
}

async function studioArchiveDropped(state) {
  await studioListShow(state);
  state.done = false;
  if (studioState.question === state) studioQuestionClose();
  studioSay({ text: `“${state.name}” is deleted from the archive. ${studioSize(state.entry.bytes)} are free again.` });
}

function studioArchiveDropProblem(state, err) {
  const gone = err.status === 404 && !studioIsOld(err);
  state.done = gone;
  const title = gone ? `“${state.name}” is not in the archive any more` : `“${state.name}” is not deleted`;
  const why = gone ? "" : studioArchiveProblem(err, "you can delete it here");
  if (studioState.question === state) studioQuestionDraw(state, title, studioQuestionWhyHtml(why), { keep: "Close" });
  else studioSay({ text: `${title}.`, more: why ? [why] : [], trouble: !gone });
}

// ---------------------------------------------------------------------------
// The archive below the games
// ---------------------------------------------------------------------------

function studioArchiveHtml(list) {
  if (!list || !(list.files.length + list.others.length)) return "";
  const cards = list.files.map((entry) => {
    const name = studioEsc(entry.name), what = `data-file="${studioEsc(entry.file)}" data-name="${name}"`;
    const cover = entry.cover ? `<img src="${studioEsc(entry.cover)}?v=${studioEsc(encodeURIComponent(entry.archived_at || ""))}" alt="" loading="lazy" onerror="this.remove()">` : "";
    return `<article class="dsc-card dsc-put-away" data-thing="file:${studioEsc(entry.file)}">
      <div class="dsc-card-pic">${cover}</div>
      <div class="dsc-card-body">
        <h3>${name}</h3>
        <p class="dsc-muted"><span>Archived on ${studioEsc(studioArchiveDay(entry.archived_at))},</span> <span>${studioSize(entry.bytes)}</span></p>
        <div class="dsc-card-foot">
          <button class="dsc-quiet" type="button" ${what} onclick="studioArchiveBring(this.dataset.file, this.dataset.name)" aria-label="Bring ${name} back">Bring back</button>
          <span class="dsc-away"><button type="button" ${what} onclick="studioArchiveDrop(this.dataset.file, this.dataset.name)" aria-label="Delete ${name} for good">Delete for good</button></span>
        </div>
      </div>
    </article>`;
  }).join("");
  const others = list.others.map((item) => `<li><strong>${studioEsc(item.file)}</strong>, ${studioSize(item.bytes)}: ${studioEsc(item.why)}</li>`).join("");
  return `<details class="dsc-fold dsc-games" id="dsc-archive-fold" ontoggle="studioState.folds.archive = this.open">
    <summary>Archive${list.files.length ? ` (${list.files.length}), ${studioSize(list.bytes)}` : ""}</summary>
    <div class="dsc-cards">${cards}</div>
    ${others ? `<p class="dsc-archive-others">DEX can't use these files in the folder of the archive:</p><ul class="dsc-archive-others">${others}</ul>` : ""}
    <p class="dsc-muted dsc-archive-where">The files lie in the folder ${studioEsc(list.folder)}</p>
  </details>`;
}

function studioArchiveDay(iso) {
  const then = Date.parse(iso || "");
  return then ? new Date(then).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" }) : "an unknown day";
}

// Folded as long as there are games, unless they opened it or DEX is just bringing something back.
function studioArchivePaint() {
  const back = studioState.archive.jobs.some((job) => job.kind === "bring-back" && studioArchiveIsOpen(job));
  const list = studioState.archive.list, games = ((studioState.chatList || {}).chats || []).some((chat) => !chat.older);
  if (studioChatFill(document.getElementById("dsc-archive"), studioArchiveHtml(list))) {
    const fold = document.getElementById("dsc-archive-fold");
    if (fold) fold.open = studioState.folds.archive == null ? !games || back : studioState.folds.archive;
  }
  studioArchivePaintJobs();
}

// Read what is in the archive and what the server is doing. Trouble is told by the list itself; an older server has no archive.
async function studioArchiveLoad() {
  try {
    const { jobs, ...list } = await studioFetch("/api/studio-archive");
    studioState.archive.list = list;
    studioArchiveJobs(jobs);
  } catch (err) {
    if (studioIsOld(err)) studioState.archive.list = null;
    studioArchiveSchedule();
  }
}

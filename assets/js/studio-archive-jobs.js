/* ===== Cinti DEX - Studio: how far the archive is with a game, and how it ended ===== */
// Packing and bringing back take minutes and go on in the server, whatever happens to this page. studioState.archive.watched
// holds what the page still has to tell the end of: groups [{id, jobs, refused}], one for each time somebody pressed the button.
// It is kept in the browser too, so it can be told after a reload, and after DEX itself was started again.

function studioArchiveIsOpen(job) {
  return job.state === "waiting" || job.state === "working";
}

function studioArchiveWatched() {
  const archive = studioState.archive;
  if (!archive.watched) {
    try { archive.watched = JSON.parse(studioChatStored("dex-archive-jobs")); } catch (err) { /* nothing, or not readable */ }
    if (!Array.isArray(archive.watched)) archive.watched = [];
  }
  return archive.watched;
}

function studioArchiveKeep(watched) {
  studioState.archive.watched = watched;
  studioChatStored("dex-archive-jobs", watched.length ? JSON.stringify(watched) : null);
}

function studioArchiveGroup(jobs, refused) {
  return { id: jobs.length ? jobs[0].id : "", refused, ended: false,
    jobs: jobs.map(({ id, kind, name, game, chat, file, at, means, keep }) => ({ id, kind, name, game, chat, file, at, means, keep, missing: 0, ended: null })) };
}

// What was just begun belongs together: shown in the window of the question, and told as one.
function studioArchiveWatch(state, jobs, refused) {
  const archive = studioState.archive, ids = jobs.map((job) => job.id), group = studioArchiveGroup(jobs, refused);
  const others = studioArchiveWatched().map((other) => ({ ...other, jobs: other.jobs.filter((entry) => !ids.includes(entry.id)) }));
  state.group = group.id;
  if (!jobs.length) { studioArchiveTell(group); return; }
  archive.jobs = archive.jobs.filter((job) => !ids.includes(job.id)).concat(jobs);
  studioArchiveKeep(others.filter((other) => other.jobs.length).concat(group));
  studioArchivePaintJobs();
  studioArchiveSchedule();
}

// ---------------------------------------------------------------------------
// Looking again and again
// ---------------------------------------------------------------------------

function studioArchiveSchedule() {
  const archive = studioState.archive;
  clearTimeout(archive.timer);
  if (!studioArchiveWatched().length) return;
  const calm = document.hidden || archive.fails > 3 || (studioState.mode !== "list" && !studioState.question);
  archive.timer = setTimeout(studioArchiveLook, calm ? 4000 : 1000);
}

async function studioArchiveLook() {
  const archive = studioState.archive;
  clearTimeout(archive.timer);
  try {
    studioArchiveJobs((await studioFetch("/api/studio-archive/jobs", { signal: AbortSignal.timeout(15000) })).jobs);
  } catch (err) {
    if (studioIsOld(err)) { studioArchiveJobs([]); return; }
    archive.fails += 1;               // a gap in the connection says nothing about the game
    studioArchivePaintJobs();
    studioArchiveSchedule();
  }
}

// After a restart DEX goes on with the same game under another number, or says how it ended.
function studioArchiveGoesOn(entry, jobs, known) {
  return jobs.filter((job) => !known.has(job.id) && job.kind === entry.kind && job.at >= entry.at
    && (entry.kind === "archive" ? job.game === entry.game && job.chat === entry.chat : job.file === entry.file)).pop();
}

function studioArchiveJobs(jobs) {
  const archive = studioState.archive, watched = studioArchiveWatched();
  const known = new Set(watched.flatMap((group) => group.jobs.map((entry) => entry.id)));
  const ended = [];
  archive.jobs = jobs;
  archive.fails = 0;
  watched.forEach((group) => group.jobs.filter((entry) => !entry.ended).forEach((entry) => {
    const job = jobs.find((item) => item.id === entry.id) || studioArchiveGoesOn(entry, jobs, known);
    if (job) {
      known.add(entry.id = job.id);
      entry.missing = 0;
      if (!studioArchiveIsOpen(job)) entry.ended = job;
    } else if ((entry.missing += 1) >= 5) {     // DEX was started again. It gets a moment to say what became of it
      entry.ended = { ...entry, state: "lost" };
    }
    if (entry.ended) ended.push(entry.id);
  }));
  // What another page has begun is shown here too.
  const others = jobs.filter((job) => studioArchiveIsOpen(job) && job.kind !== "check" && !known.has(job.id));
  const over = watched.filter((group) => group.jobs.every((entry) => entry.ended));
  studioArchiveKeep(watched.filter((group) => !over.includes(group)).concat(others.map((job) => studioArchiveGroup([job], []))));
  archive.leaving = archive.leaving.concat(ended);
  studioArchivePaintJobs();
  studioArchiveSchedule();
  if (ended.length) studioArchiveEnded(over, ended);
}

async function studioArchiveEnded(groups, ids) {
  const state = studioState.question, waited = groups.filter((group) => state && group.id === state.group);
  await studioListShow(waited.length ? state : null);
  studioState.archive.leaving = studioState.archive.leaving.filter((id) => !ids.includes(id));
  studioArchivePaintJobs();
  // What ended while nobody looked, before a reload for example, is told in one line, or only the last one would be read.
  const others = groups.filter((group) => !waited.includes(group)), packed = others.filter((group) => !studioArchiveIsBack(group));
  const packedAll = { id: null, jobs: packed.flatMap((group) => group.jobs), refused: packed.flatMap((group) => group.refused) };
  others.filter(studioArchiveIsBack).concat(packed.length ? packedAll : [], waited).forEach(studioArchiveTell);
}

function studioArchiveIsBack(group) {
  return group.jobs.some((entry) => entry.kind === "bring-back");
}

async function studioArchiveStop(ids) {
  const archive = studioState.archive;
  archive.stopping = archive.stopping.concat(ids);
  studioArchivePaintJobs();
  for (const id of [...ids].reverse()) {        // first those that have not begun
    try { await studioArchiveFetch(`/jobs/${encodeURIComponent(id)}/stop`, {}); }
    catch (err) { archive.stopping = archive.stopping.filter((other) => other !== id); }
  }
  studioArchiveLook();
}

// ---------------------------------------------------------------------------
// On the cards and in the window
// ---------------------------------------------------------------------------

function studioProgressHtml(label) {
  return `<div class="dsc-progress" aria-live="off"><p></p><div class="dsc-bar" role="progressbar" aria-label="${studioEsc(label)}" aria-valuemin="0" aria-valuemax="100"><i></i></div></div>`;
}

function studioProgressFill(place, job) {
  const box = place.querySelector(".dsc-progress");
  if (!box) return;
  const words = studioState.archive.fails > 3 ? "I can't reach DEX right now. I keep trying." : job.now;
  if (box.firstElementChild.textContent !== words) box.firstElementChild.textContent = words;
  box.lastElementChild.setAttribute("aria-valuenow", job.percent);
  box.lastElementChild.firstElementChild.style.width = `${job.percent}%`;
}

function studioArchiveCanStop(job) {
  return studioArchiveIsOpen(job) && job.can_stop && !studioState.archive.stopping.includes(job.id);
}

// In place of the buttons of a card stands how far it is. One that is just done stays like that until the list is new.
function studioArchivePaintJobs() {
  const archive = studioState.archive;
  const busy = archive.jobs.filter((job) => studioArchiveIsOpen(job) || archive.leaving.includes(job.id));
  if (studioState.mode === "list" && studioRoot()) {
    studioCards().forEach((card) => {
      const job = busy.find((item) => card.dataset.thing === (item.kind === "archive" ? (item.game ? `game:${item.game}` : `chat:${item.chat}`) : `file:${item.file}`));
      let now = card.querySelector(".dsc-card-now");
      card.classList.toggle("dsc-busy", !!job);
      if (!job) { if (now) now.remove(); return; }
      if (!now) {
        card.querySelector(".dsc-card-foot").insertAdjacentHTML("afterend", `<div class="dsc-card-now">${studioProgressHtml(job.name)}
          <button class="dsc-link" type="button" onclick="studioArchiveStop([this.dataset.job])" aria-label="Stop with ${studioEsc(job.name)}">Stop</button></div>`);
        now = card.querySelector(".dsc-card-now");
      }
      const stop = now.querySelector("button");
      stop.dataset.job = job.id;
      stop.hidden = !studioArchiveCanStop(job);
      studioProgressFill(now, job);
    });
  }
  studioArchivePaintWindow();
}

function studioArchivePaintWindow() {
  const state = studioState.question, archive = studioState.archive;
  const group = state && state.group && studioArchiveWatched().find((item) => item.id === state.group);
  if (!group) return;
  const jobs = group.jobs.map((entry) => archive.jobs.find((job) => job.id === entry.id)).filter((job) => job && studioArchiveIsOpen(job));
  const job = jobs.find((item) => item.state === "working") || jobs[0];
  if (!job) return;
  const count = group.jobs.length, at = group.jobs.findIndex((entry) => entry.id === job.id) + 1, stop = jobs.filter(studioArchiveCanStop);
  const shown = `${job.id} ${!!stop.length}`;
  if (state.shown !== shown) {
    state.shown = shown;
    const title = job.kind === "bring-back" ? `Bringing “${job.name}” back`
      : `Putting ${count === 1 ? `“${job.name}”` : studioCountOf(group.jobs.map((entry) => ({ kind: entry.game ? "game" : "chat" })))} into the archive`;
    studioQuestionDraw(state, title, `${count > 1 ? `<p>${at} of ${count}: <strong>${studioEsc(job.name)}</strong></p>` : ""}${studioProgressHtml(job.name)}
      <p class="dsc-muted">A big game needs a few minutes. You can close this, it goes on by itself, and the list shows how far it is.</p>`,
      { keep: "Close", other: stop.length ? ["Stop", () => studioArchiveStop(stop.map((item) => item.id))] : null });
  }
  studioProgressFill(document.getElementById("dsc-question-body"), job);
  // For whoever listens: what it does now, without the numbers that change every second.
  const aloud = document.getElementById("dsc-question-aloud"), phase = `${job.name}: ${job.now.replace(/[\s,]*\d+\s?%.*$/, "")}`;
  if (aloud.textContent !== phase) aloud.textContent = phase;
}

// ---------------------------------------------------------------------------
// How it ended
// ---------------------------------------------------------------------------

// One job of a group: {ok, stopped, name, why, result, kind, id} with kind and id of the game or chat it was about. stopped:
// by the person at this page.
function studioArchiveHow(entry) {
  const job = entry.ended, thing = { kind: entry.game ? "game" : "chat", id: entry.game || entry.chat, name: entry.name, file: entry.file };
  if (job.state !== "lost") return { ...thing, ok: job.state === "done", stopped: job.state === "stopped" && studioState.archive.stopping.includes(job.id), why: job.why, result: job.result || {}, file: job.file || entry.file, means: entry.means, keep: entry.keep };
  const file = entry.kind === "archive" && ((studioState.archive.list || {}).files || []).find((item) => item.id === thing.id && item.archived_at >= entry.at);
  if (file) return { ...thing, ok: true, why: "", result: { file: file.file, bytes: file.bytes } };
  const still = entry.kind === "archive" && studioCards(`${thing.kind}:${thing.id}`).length;
  return { ...thing, ok: false, result: {}, why: `DEX was started again while it worked on this. ${still ? "It is still in your list, as it was." : "The list shows how things are now."}` };
}

function studioArchiveTell(group) {
  const back = studioArchiveIsBack(group);
  const ended = group.jobs.map(studioArchiveHow);
  const good = ended.filter((item) => item.ok), bad = ended.filter((item) => !item.ok).concat(group.refused);
  const state = studioState.question && group.id === studioState.question.group ? studioState.question : null;
  if (state) state.done = false;          // the list is new already
  const said = { ...(back ? studioArchiveBackSaid(good, bad) : studioArchiveAwaySaid(good, bad)), trouble: bad.some((item) => !item.stopped) };
  if (good.length) studioArchiveShow(good, back, !!state);
  if (state && bad.some((item) => !item.stopped)) {       // whoever pressed Stop needs no window that says so
    studioQuestionDraw(state, bad.length === 1 && !good.length ? said.text.replace(/\.$/, "") : "Not all are in the archive",
      (good.length ? `<p>${studioEsc(said.text)}</p>` : "")
        + (bad.length === 1 && !good.length ? studioQuestionWhyHtml(bad[0].why)
          : studioQuestionListHtml(bad.map((item) => ({ name: item.name, text: item.why })), "What did not work")),
      { keep: "Close", go: said.buttons[0] });
    return;
  }
  if (state) studioQuestionClose();
  studioSay(said);
  if (!state && bad.some((item) => item.stopped)) studioListFocus("");      // the button they pressed on the card has gone
}

function studioArchiveAwaySaid(good, bad) {
  const size = studioSize(good.reduce((sum, item) => sum + (item.result.bytes || 0), 0));
  const again = bad.some((item) => !item.stopped) ? [["Try again", () => studioArchiveAsk(bad)]] : [];
  if (!good.length && bad.length === 1) return { text: `${bad[0].stopped ? "Stopped. " : ""}“${bad[0].name}” is not in the archive.`, more: [bad[0].why], buttons: again };
  const text = good.length === 1 ? `“${good[0].name}” is in the archive, ${size}.`
    : (good.length ? `${studioCountOf(good)} are in the archive, ${size} together.` : "None of them is in the archive.");
  return { text: text + (good.length && bad.length ? ` ${bad.length} ${bad.length === 1 ? "is" : "are"} not.` : ""),
    more: good.map((item) => item.result.left).filter(Boolean).concat(bad.map((item) => `“${item.name}”: ${item.why}`)),
    buttons: bad.length ? again : (good.length === 1 ? [["Bring back", () => studioArchiveBring(good[0].result.file, good[0].name)]] : []) };
}

function studioArchiveBackSaid([good], [bad]) {
  if (bad) return { text: `${bad.stopped ? "Stopped. " : ""}“${bad.name}” is not back.`, more: [bad.why],
    buttons: bad.stopped ? [] : [["Try again", () => studioArchiveBring(bad.file, bad.name)]] };
  const { game, chats = [], notes = [], file_deleted: gone } = good.result;
  const seen = studioCards(chats.length && !game ? `chat:${chats[0]}` : `game:${game}`).some((card) => card.classList.contains("dsc-card"));
  return { text: seen ? `“${good.name}” is back in your list.` : `“${good.name}” is back. It is in the list under “All projects and tools”.`,
    // The question has told what was left out, and when the file stays though it should go, the server says why.
    more: notes.filter((note) => note !== good.means).concat(gone || good.keep === false ? [] : ["Its file is still in the archive too."]),
    buttons: [chats.length ? ["Open", () => studioChatOpen(chats[0])] : ["Open project", () => studioShowProject(game)]] };
}

// The new card is marked for a moment, and what it is folded into is opened. Whoever waited in the window for a game to come
// back is brought to it.
function studioArchiveShow(good, back, waited) {
  const keys = good.map(({ result }) => (back ? (result.game ? `game:${result.game}` : `chat:${(result.chats || [])[0]}`) : `file:${result.file}`));
  studioFresh(keys);
  const [card] = studioState.mode === "list" ? keys.flatMap(studioCards) : [];
  if (!back) studioState.folds.archive = true;
  if (!card) return;
  const fold = card.closest("details");
  if (fold) fold.open = true;
  if (back && waited) card.scrollIntoView({ block: "center" });
}

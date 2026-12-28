/* ===== Cinti DEX - Studio: the window that asks ===== */
// One window for every question about a game: delete it (studio-remove.js), archive it, bring it back (studio-archive.js).
// Whoever asks hands over a state, an object of its own. studioState.question is the one that is on the screen, so an answer
// that comes late for an older question changes nothing. "closed" of a state is called when its window goes.

function studioQuestionOpen(state) {
  if (document.getElementById("dsc-question")) state.from = (studioState.question || {}).from;     // one question leads to the other
  else state.from = (document.activeElement || {}).outerHTML;
  studioState.question = state;
  studioSay(null);
  if (document.getElementById("dsc-question")) return;
  document.body.insertAdjacentHTML("beforeend", `<dialog class="dsc-sheet dsc-question" id="dsc-question" aria-labelledby="dsc-question-title">
    <h2 id="dsc-question-title"></h2>
    <div class="dsc-question-body" id="dsc-question-body" aria-live="polite"></div>
    <p class="dsc-hidden" id="dsc-question-aloud" role="status"></p>
    <div class="dsc-question-buttons">
      <button class="dsc-quiet" id="dsc-question-keep" type="button" onclick="studioQuestionClose()" autofocus></button>
      <button class="dsc-quiet" id="dsc-question-other" type="button" onclick="studioQuestionPress('other')" hidden></button>
      <button class="dsc-quiet" id="dsc-question-go" type="button" onclick="studioQuestionPress('go')" hidden></button>
    </div></dialog>`);
  const dialog = document.getElementById("dsc-question");
  dialog.addEventListener("close", () => {
    const last = studioState.question || {};
    studioState.question = null;
    dialog.remove();
    studioListFocus(last.from);
    if (last.closed) last.closed();
  });
  dialog.showModal();
}

function studioQuestionClose() {
  const dialog = document.getElementById("dsc-question");
  if (dialog) dialog.close();
}

function studioQuestionPress(which) {
  const button = document.getElementById("dsc-question-" + which), state = studioState.question;
  if (state && state.press && state.press[which] && !button.disabled) state.press[which]();
}

// buttons: keep, the words of the button that closes; other and go, each [words, what it does]; danger when go loses something.
// The loud button is the harmless one: "go", or "keep" when go is a danger.
function studioQuestionDraw(state, title, html, buttons) {
  const [keep, other, go] = ["keep", "other", "go"].map((name) => document.getElementById("dsc-question-" + name));
  if (!keep || studioState.question !== state) return;
  document.getElementById("dsc-question-title").textContent = title;
  const body = document.getElementById("dsc-question-body"), aloud = document.getElementById("dsc-question-aloud");
  if (aloud.textContent) aloud.textContent = "";      // it was about what went on before
  if (body.dataset.shown !== html) { body.dataset.shown = html; body.innerHTML = html; }   // read out once, not every second
  keep.textContent = buttons.keep;
  keep.className = buttons.go && !buttons.danger ? "dsc-quiet" : "dsc-go small";
  // Never on a button that means something else now, and never on "Delete for good" by itself.
  if (document.activeElement !== keep) keep.focus();
  state.press = {};
  for (const [button, what] of [[other, buttons.other], [go, buttons.go]]) {
    button.textContent = what ? what[0] : "";
    button.hidden = !what;
    if (what) state.press[button === go ? "go" : "other"] = what[1];
    // The second half of a double click must not answer a question nobody has read.
    button.disabled = true;
  }
  go.className = buttons.danger ? "dsc-quiet dsc-danger" : "dsc-go small";
  clearTimeout(studioState.questionWait);
  studioState.questionWait = setTimeout(() => { other.disabled = go.disabled = false; }, 700);
}

// A short gap in the connection is nothing to worry about. Only for what does no harm when it arrives twice.
async function studioFetchAgain(path, opts) {
  for (let turn = 0; ; turn += 1) {
    try {
      return await studioFetch(path, opts);
    } catch (err) {
      if (!studioIsGap(err) || turn >= 7) throw err;
      await new Promise((resolve) => setTimeout(resolve, 1000));
    }
  }
}

function studioQuestionWaitHtml(text) {
  return `<p class="dsc-question-wait"><span class="dsc-dots"><i></i><i></i><i></i></span> ${studioEsc(text)}</p>`;
}

function studioQuestionWhyHtml(text) {
  return text ? `<p class="dsc-question-why">${studioEsc(text)}</p>` : "";
}

// rows: [{name, text, small: [text]}]
function studioQuestionListHtml(rows, label) {
  return `<ul class="dsc-question-list" tabindex="0" aria-label="${studioEsc(label)}">${rows.map((row) => `<li>${row.name ? `<strong>${studioEsc(row.name)}</strong>` : ""}
    <span>${studioEsc(row.text)}</span>${(row.small || []).map((text) => `<small>${studioEsc(text)}</small>`).join("")}</li>`).join("")}</ul>`;
}

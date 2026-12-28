# The HUD step

DEX makes the screen of a game from its game template: what the player reads while playing, and every menu. The look comes from
the Synty INTERFACE packs of the owner. The same Rust code draws the picture in DEX and the HUD in the finished game, so what
you see is what the game gets.

## How it works

    game template
      -> hud_plan.plan(template)         a whole HUD without any AI: hud.json (what, where, colours, menus, sample values)
      -> hud_designer.design(...)        one AI call improves it, one looks at the picture. Without an AI the plan stays
      -> hud_art.install(look, spec, d)  signs, frames, letters and theme.json into <game>/assets/hud
      -> hud_preview.render(...)         a real picture with the engine, and a list of where everything is
      -> hud_designer.check(...)         a ruler: overlaps, edges, letter size, contrast, cut words, missing signs
      -> hud_designer.code_brief(...)    tells the writer of the game code every id and the call that fills it

| file in `server/` | what it holds |
|---|---|
| `hud_rules.py` | the numbers (safe edge, smallest letters, contrast, how many things) and the short rules the AI reads |
| `hud_plan.py` | reads the template and makes the plan: kinds of game, words, colours, menus, sample values |
| `hud_wishes.py` | reads the sentences of the owner, English and German: which KIND of thing each wish is, and where it stands |
| `hud_german.py` | turns a German sentence ("Unten rechts sieht man die Äpfel") into the form that `hud_wishes.py` reads |
| `hud_pages.py` | what the owner wants ON a page: things with a price and steps, buttons, how strong the computer is, the rules, and which of them are not there |
| `hud_answers.py` | puts what an AI wrote where the host has a place for it, and keeps which wish it answered |
| `hud_guard.py` | the guard for nonsense: which visible words may not be there, in the plan, in hud.json, in the code and in the running game |
| `hud_kinds.py` | what the screen of a board game, a card game, a casino, a story and a building game has instead of health, bag and map |
| `hud_designer.py` | the AI loop, `check`, `clean` (whatever an AI wrote can be drawn afterwards), wishes in plain words, the brief |
| `hud_data.py` | tables only: PACKS, FONTS, THEMES (the looks), ICONS, DRAWN |
| `hud_art.py` | finds, cuts and writes the art |
| `game_title.py` | draws the name of the game as lettering in the manner of its look, and the picture behind the loading, into `assets/title` |
| `hud_preview.py` | builds the small drawing program once, then draws in seconds |
| `bevy_templates/hud*.rs.tmpl` | what every game gets: `hud` (calls for game code), `hud_spec` (reads hud.json), `hud_paint` (play screen), `hud_menu` (menus, mouse, keys, gamepad), `hud_skin` (letters, art, shapes), `hud_title` (the page of the loading, the name and how the title arrives), `hud_draw` (puts it into Bevy), `hud_ground` (rings on the ground, only in games), `hud_preview` (the drawing program); `words` (every word of the host itself, English and German) |

The exact shape of hud.json and all calls: `HUD_API.md`.

Good to know:
- A game without `assets/hud/hud.json` stays as it was.
- Every line that the owner wrote about the screen or the menus is looked for in the result (`hud_plan.not_shown`). What is missing goes to the AI
  by name, and what stays missing is told in `report["trouble"]`.
- The plan by words is the start for the AI, and all there is when no AI answers. `hud_wishes.py` decides for every wish what KIND of thing it is: a line of text
  without a name, a number, a bar, marks in a row, a ring that fills, places for carried things, the keys that work now, a message, a talk, a sign in the world, an
  arrow at the edge, a map, a list. What the host has anyway (menu, pause, first steps) is left out. What it cannot place for certain it does NOT draw: `not_shown` gives it back with
  `"sure": False`, and `hud_plan.open_wishes` hands it to the AI. It never makes a name out of a piece of a sentence. Three right things are better than nine wrong ones.
- A page is only done when what the owner named is on it: a garage without tyres is told like a missing page (`hud_pages.missing`, the row has `"page": True`).
- The host has one place for short messages, one for keys and one for talks. What somebody SAYS is a `dialog` with a name above it, never a second message
  (`hud_answers.one_place`). Whatever could not stay is told to the AI and struck from its list of what it did (`lost`, `true_words`).
- The AI says which wish it answered with what: `"placed": {"1": ["chips"], "2": "world"}`. That stands in the design as `spec["placed"]`, only for ids that are
  really there, and `not_shown` believes it. It is not handed to the game.
- An AI may move, shorten and draw anew, but not take away what the owner asked for: a piece of its answer that would leave a wish without an answer is not taken
  (`hud_answers.keeping`), and it hears why. Numbers side by side with one and the same picture keep their names (`told_apart`).
- One bad word costs the word, never the design: `design` takes it off and tells the AI why. "Left" and "Right" side by side are names, alone they are none.
- When a plan by words has nothing for the play screen, a finished design still stays (`hud_step._same_game`), and a build with a bare screen says so once.
- German wishes are read as they are, and the names on the screen of a German game are German (`page_words.py`). Nothing has to be translated in the talk.
- The guard (`hud_guard.look`) knows a name that is a piece of a sentence, a number of seconds, a text about the text ("Example E", "One short line") and a cut
  word. `hud_plan.plan` and `hud_designer.design` never give such a name away (`tidy`), and `check` tells the AI about one ("no sense: ...").
- A wish is done by reading its words where that is possible (move, larger, smaller, away, one number more). What was done is measured in the result;
  the parts that need the AI are told when there is none. Something that is there already is answered with its place.
- An AI answer is only taken when the ruler finds it no worse than before (one more wish on the screen is worth one small fault), and never when it could not be drawn but the one before could. Its colours are made readable by `clean`.
- Jobs without a picture (`hud_preview.render_many` without "png") only measure: no graphics card, well under a second. `"everything": true`
  measures hidden things too.
- After a change in a `hud*.rs.tmpl` the drawing program is built again by itself at the next picture (one to two minutes, the first time longer).
- Art of the packs goes only into the games on this computer. The licence texts of the packs hold order numbers: they are never copied.

## In the chat

`server/hud_step.py`, part 1, and "The screen of the game" in `server/studio_chat.py`. Nothing here is ever waited for: it is a job of its own
beside the talk (`session["screen"]`), and every button stays.

- As soon as controls, cast, look and screen are in the template (`_screen_known`), at the latest when step 2 opens, `hud_step.make` plans, designs,
  draws and keeps the screen in `<chat folder>/screen/vN`. The play screen is shown first, the menus follow. From step 2 on the newest picture
  the owner likes stands behind it.
- A wish ("make the map bigger", "no clock") comes from the director as `screen_wishes`. It is remembered in `template["screen"]["wishes"]` (up to 24), done by
  its words where that is enough, otherwise by the AI of the talk, and answered under the sentence it belongs to. When the director does not answer,
  the words alone decide (`hud_step.is_about`), and the answer says so. A lone wish is never lost silently, it ends as one of these:
  - done: the sentence names it. What it made larger does not shrink again when a later wish needs room (`_Work.wish`, `larger`).
  - `cannot`: no screen can do it. It is said and forgotten.
  - `failed`: an AI tried and it did not work out. It is said, and it stays `open`: a build does not try it again.
  - `untried`: no AI answered. It is tried with the next picture, at the latest by `prepare` at the start of the build.
- "Undo that" brings back the whole screen of the version before, and the wishes and lines of that time. Twice goes two versions back.
- The talk may change the template while a picture is drawn: only the lines a wish made untrue are touched (`with_lines`), the rest is drawn in the next round.
- A change of the template draws again only when the screen is really another one (`renewed`: a merge of the old plan, the new plan and the screen
  with its wishes). Another kind of game is planned from the beginning.
- `take` is the hand-over: from then on the chat draws, but changes nothing. No engine, no packs, no AI or a full disk only make the
  picture poorer or leave it out; `NO_PICTURE` is the one sentence about it.
- The AI calls are booked in the chat like every other call. The second look at the picture is only asked for on the Claude plan.

## In the build

`server/hud_step.py`, part 2. Everything is made from the `assets/hud/hud.json` of the game itself, so it is right for every job, repair and change.

| when | what happens |
|---|---|
| before the first code job | `prepare`: the approved screen goes into `<project>/Bevy/assets/hud`. When there is none that an AI has designed (approved too early, the drawing failed, an old talk) it is designed first, exactly as in the talk, with its pictures kept in the chat; a screen the chat is still at work on is waited for. At most 12 minutes (`SECONDS_TO_DESIGN`), then the plan by words. Only when the result differs from what the owner saw he hears one sentence. The brief and the parts of the work are made after that. Wishes that no AI could try in the chat are tried here (`ask`); what comes of them, and a missing art drive, is told once |
| the plan of the work | `for_architect`: all ids, and that nobody designs or draws a screen |
| every job, try and repair | `for_coder`: every id with its call, what DEX does itself, and the ids that the code does not name yet. `coder_prompts` takes the rules and the example (`coder_examples/bevy-screen`, or `bevy-flow` when the host turns the pages) for a drawn screen |
| every draft | `drawn_by_hand`: interface nodes, own buttons and egui are sent back |
| at every build of a game that has a screen | `mend`: names that mean nothing are taken out of its hud.json, without an AI. What its code sends to that place stays, as a line without a name |
| every test | `faults`: examples of the screen that the code sends as if they were true, or that were read on the running screen; what the code never names, what the running game reports as empty, and cards that no code ever opens become repairs with the exact calls. What stays is told to the owner. Sliders and switches that only show the example are told to the judge and the next job, no more. Each has a fixed `kind` and the `ids` it speaks of. `by` is `[["screen"]]`, see `docs/QUALITY_STEP.md` |
| the judge | `for_reviewer` and `picture`: the approved picture and how to compare |
| a change of a finished game | `change`: "make the map bigger" is done in the file, without a job for the coder, then tested and filmed as always. "Try to fix it" is no such wish: it is a round of repairs, which goes to the screen first and to the coder with the rest. When the plan of a change needs something new on the screen it says so (`"screen"` in its answer), and DEX makes it before the coder starts. What it cannot make is said to the owner, in the chat and at the end, and to the coder in his job. What is no work for a screen file at all, because it happens while you play (how long a line stays, when it comes, what a button does), comes back under `code` and goes into the job of the coder without a word to the owner (`hud_answers.loss_or_work`, `owner_notes.into_the_job`). What is refused decides, and in doubt it counts as missing and is told. Work for the code needs a place: a short message always has one, everything else has to be on the screen or be named by its id, or the wish counts as missing. Because the owner hears nothing of this work, the test does: the judge gets the list (`owner_notes.for_the_judge`), and a new short message that no code says is a fault with its call (`unsaid_lines`) |

- **Repairs** (`hud_mend.py`). What a test finds on the screen (a leftover word, two keys that say the same, a missing row in a menu, a cut text) is mended in the file before the coder is asked.
  First the ruler: with the real words of the game in it, a plate that cuts them is made wider and measured again, without any AI. Then one answer of the designer AI for all the rest,
  at most eight faults. It reads the lines of code that send words to those ids. The second look reads the same task and what was measured, and puts the first answer right;
  only the end has to be in order, else the old screen stays. What the code hears comes only from answers that were taken. A repair adds, renames, moves and widens; it never
  takes away an id the code uses, nor the plate it stands in, never touches theme, colours or marks, makes nothing smaller that no fault speaks of, and puts back a key that was
  only not said again (`_kept`). A dead button goes when nothing listens to it, neither the code nor DEX, and the owner never asked for it (`dead_buttons`); one he asked for stays, and the code makes
  it work. Whether something is done is looked up in the file (`still_there`), not believed: a wrong word must be gone, something cut or in the way must stand or measure differently, and what
  does nothing must be gone. The owner hears only the sentences that this bears out. An example of the picture is no order for the code and
  no news for the owner: in a real round the designer's own example ("Five cards") had become the text of the game. A choice, cards or slots never stand
  in the start menu itself: the host lays such a page over the whole title picture, so `hud_designer.check` measures it and they get a page of their own behind a button. The coder then hears only of what is
  new (`for_code`, `left_for_code`). `hud_step.keep` and `put_back` hold the screen from before, for the game and for the chat.
- A game that calls `play_rounds` leaves the way through its pages to the host (`flow.rs`, see `HOST_API.md`, part 2). `host_flow.py` reads from the host files
  which buttons and pages those are, so the brief does not name them, `faults` does not ask for them, and the example is `coder_examples/bevy-flow`. What
  the code then still has to say is how a round ends; one that never does is the fault "the way through the game". A game with `takeover` hears what it always heard.
- What the host does anyway gets no second button, whatever the owner calls it: "go on", "start this battle again", "leave the game", "sound volume" and "keys" become
  Resume, Restart, Quit, Settings and the list of keys (`hud_plan.the_host_does`). "Play on" after a win becomes `play_on`. The page of a result has the numbers the owner
  asked for, and only numbers.
- A line that only asks for the first steps of a new player gets no widget: the host shows them.
- The page of the levels too (`"layout": "levels"`): hud.json has the first twelve cards for the design and the pictures, the last one with `"more"` for the rest,
  and the running game lays the page out from its own list. A design can change titles, lines and the frame, never lose a level (`hud_designer.clean`).
- The page of settings is then the host's as well. The plan writes the few lines every game has, whether the mouse turns a view and whether the owner wanted
  blood (`hud_settings.py`), and always a credits page; the host lays the lines out in groups when the page is opened. Only a line of the game's own is the coder's.
- The plan always puts a button "continue" on the title. The words under it (`"under"`) are the example for the pictures; the running game writes its own and hides the
  button from who has nothing to go on with. Without `"under"` the plan knows nothing this game could go on with, and the brief does not speak of it.
- The moment after a round and the ending of the whole game are drawn by the host (`hud_moment.rs`, `hud_ending.rs`) in the look of the game; hud.json knows neither. For a
  picture without a game `hud_preview.render_many` takes the screens "moment/victory", "moment/defeat" (with `sign`), "the_end/words", "the_end/names" and "the_end/thanks" (with
  `lines`); `endings.of(template)` has both. On the page of the result the host marks the one right button, whatever the design has marked.
- A game at the finished table has the plates that the table fills by itself (`table_game.screen`): `table_turn`, `table_points`, `table_moves`, `table_buttons`, and the choice
  `strength` on a page of its own, "opponents". `filled` names them, so the brief, `faults` and the lists of what is missing leave them out.
- The first steps of a new player are drawn by the host too (`hud_steps.rs`), from the template and not from hud.json. `first_steps.py` reads which keys they need and
  who sees that they are done; the brief names only the calls `did("..")` that the game owes, and one that is missing is the fault "first steps".
- A Bevy game from before (code, but no hud.json) keeps the screen it has, and nobody who works on it hears of any of this.
- The keys that work at this moment: `hud.keys(&[("H", "One more card"), ("S", "Stay")])` every frame, at most five. They stand beside each other where the prompt stands,
  under each other when there is no room, and go by themselves when the call stops. A counter with `"wide": true` is a line of text without a name: `hud.text("turn", "Your turn")`.
- There is one list of messages and one of keys for the whole game, so a screen has one place for each (`hud_designer.clean`): a second place would show the same again.
- The pages are read as strictly as the screen: a shop sells what the player buys, a level keeps the part of its name that tells it apart, and the page of a lost round
  says a whole thought of the owner or nothing (`hud_plan._why_lost`).
- Names in hud.json are drawn as they are and no code can change them, so only DEX can mend one. The words of `"sample"` are never seen in a running game.
- Other engines get the approved picture and the words as the wished look; their coder draws the screen by hand.
- Only files that talk to the screen count (`crate::hud`, `Hud`, `hud.x(`): "scan" in the file with the sounds fills no slot. A menu counts as opened when its name
  stands in a file that calls `hud.screen(`. A list of ids with `_` in the name may stand anywhere.
- What a key calls or sends ("Space: call a backup drone", "T: request a supply drop") gets a slot with that key (`hud_plan._called`), so its waiting time and what is left
  have a place. `hud.key` adds a key to the list behind H, `hud.cover` darkens or tints the whole picture; code never makes a sheet of its own.
- After every map the same victory line stands there, so with several maps it names none ("The whole map is yours") until the code says `hud.note("victory", ...)`.
- What game code never filled is not drawn: no empty plate, no invented number. A `stat` in a menu shows "-" until it is filled.
- The state for testers has `"empty": [ids]`: what should have been filled by now (after 5 seconds of play, and the numbers of menus that were open).
  Hidden things, messages, the prompt, the crosshair, talks and the log are left out. When a round was played, this list is right and
  the reading of the code is not asked: a button that did something, and a part that is filled, are no fault (`hud_step.faults`, `works`, `told`). A log and a dialog are never reported as empty, so there the code still counts.
- A text that is too long for its place ends with three dots. The count of the running game (`census.rs`, `hud.cut`) names each one.
- `quit` (also exit, quit_game, exit_game, quit_to_desktop) and `full_screen` are done by the host. A tester never gets to press them.
- The example compiles: `DEX_TEST_COMPILER=1 python -m unittest tests.test_hud_step_build`.

## What the kit does by itself

Code sends the truth: names as they are, places of the world. It never turns, shortens or pushes aside anything.

**The map** turns with the camera: forward in the view is up. While the camera shakes it rests, it follows a real turn, and close to a quarter turn
it stands straight. `"up": "north"` on the minimap in hud.json keeps north up, `"turn": true` (older) turns it with the heading of the player. A game that
turns its map itself is noticed (`MapView::follow` in `hud.rs`: the place of `map.me` lies nearer to what the camera looks at after turning it) and is
not turned twice. That alone counts only in the first two seconds; later the two must also move the same way, because a free camera also flies over the
place opposite to the own base. In the exact middle of the map nobody can tell; there the last answer stays. All of it goes by seconds, not by pictures.

**Words** get, one after the other: the free room beside them, tighter spacing, a smaller letter (never under 13 real pixels), a second line where
there is room (goal, names of goals, slots, units and cards, questions, buttons, settings, numbers of a result; messages and the text of a card: three),
the next line in the middle of a word that is longer than a line (`Letters::parting`, "Zuckerrübenver-" "suchsfeld"), the short form
(`hud.short("Old Control Tower", "Tower")` in code or `"short": {long: short}` in hud.json), and only then "...". Answers of a talk that do not fit
beside each other stand below each other, and while they stand there the question ("E Open") waits. Orders of a unit are whole or a number ("+2").
The letters remember how words were made to fit (`Letters::fit`): without that, a screen full of long names took 6 ms of every picture. What is still cut is in `hud.cut_words()`, in the
state for testers (`"cut"`) and in the count of `census.rs` (`cut_text`): it was 0 for every cut name before, because nothing hangs over an edge there.
The designer step measures the screen once more with the longest names of the template (`hud_plan.longest`: goals of every map, units, orders with a
place); a layout with `"longest": true` is only asked whether they have room.

**Names in the world**: at most 8 at once, `.important()` first, then the nearest to the player's own figure; who has a name keeps it until another is clearly
nearer. The same name, sign and colour close together is one ("Backup x3"). A name keeps off the player's figure (the
place of `map.me`, or `hud.figure(position, metres)`), all plates and the other names, and off the middle of the picture when there is such a figure or a
sight (on a board the middle is a place like any other); it slides instead of jumping, and gets a thin line when it stands away from its place. What has no room is a faint sign. At most 6 wait at the edge.

**Rings on the ground**: `hud.ring(key, Ring::new(position, metres).tone("good"))` every frame, `.part(0.6)` for how far something is, `.dashed()` for a plan
or a reach. `position` is where the thing stands, not its middle: more than 15 cm above the ground the ring lies at that height (a board, a bed, a
bridge). One to two pixels at every distance, soft inside, on slopes, behind what stands on the ground; all of them are one draw.
Gizmo circles and tori in a finished game look like an editor.

## Add a pack

1. Put the pack into `<drive>/Synty/<folder>` like the others (the zip stays a zip).
2. `hud_data.PACKS`: one line, `"short": (folder, title, "ICON_NewPack_{}_Clean")`. The last part is what stands around the short name of its signs.
3. New letters: one line in `FONTS`. Only open fonts, with their licence file.
4. A new look: one entry in `THEMES`. Copy the look that is nearest, then change
   - `packs` (whose signs come first), `fonts`, `style` (shape of the slots, bars, capitals), `colors` (eight),
   - the parts `panel`, `slot`, `button`, `ability` (back and frame must be cut the same way; `scale` = design pixels for one pixel of the file),
   - `words`: what games it is for. This decides when DEX chooses it.
5. Add the new signs to `ICONS` (below).
6. `python -m unittest tests.test_hud_art`, then draw a play screen and a menu and look at them on a bright and on a dark picture.

## Add a sign

- The signs of the pages the host makes itself (settings, controls, pause, question) stand in `hud_data.HOST_SIGNS` and come into every game.
- `hud_data.ICONS`, one line: `plain name | white signs, best first | painted pictures, for things in a bag | other words for the same`.
  `mil:Map_Tank_01` is a file of the pack `mil`. The packs of a look are asked first, so give every pack its own sign when it has one.
- No pack has it: draw it in `DRAWN` with a few shapes on a field of 100 x 100 (`P` area, `C` circle, `L` line, `-` cuts out) and name it `own:<name>`.
- A name that nobody knows is looked up by its nearest meaning. What is still not found is told in `missing`, and the check reports it.

## Add a widget

1. `hud_spec.rs.tmpl`: a new `Kind` and its word.
2. `hud_paint.rs.tmpl`: how large it is (`measure`) and how it is drawn. Use what is there (`plate`, `measured_bar`, `icon`, `write`, `tag` for words on the
   world), then it fits every look. A thing in a menu goes into `hud_menu.rs.tmpl`; with `places()` in `hud_spec` keys and gamepad find it.
3. `hud.rs.tmpl`: a call for the game code if no old one fits, and its sample in `fill_with_samples`.
4. `hud_plan.py`: the words of a template that ask for it (`_WHOLE`; bars and numbers: `_BARS`, `_NUMBERS`), its usual place, `box()` = its size
   without the engine, and `_DRAWN_AS`, so that `not_shown` knows it.
5. `hud_designer.py`: `WIDGETS` or `ITEMS`, one line in `_FORMAT` for the AI, one in `code_brief` for the code.
6. `HUD_API.md`, and a test in Rust and in `tests/test_hud_designer.py`.

## Tests

    python -m unittest tests.test_hud_wishes tests.test_hud_judged tests.test_hud_art tests.test_hud_designer tests.test_hud_host tests.test_bevy_adapter
    cargo test --release        in <DEX_CARGO_CACHE>/hud-preview/project, after one picture was drawn

`tests/fixtures/hud_templates.json` holds 15 games, three of them (zombies, pirates, noodles) in the words of players who know nothing about HUDs.

`tests/test_hud_wishes.py` has every line about the screen of eleven real talks (two of them German) with what must and must not come out of it. A line that is read wrongly in a
new talk belongs there first. `DEX_DRAW=off` keeps a program from drawing (`hud_step.can_draw`): the tests of whole builds use it.

`tests/test_hud_judged.py` has six games that were judged by hand (`tests/fixtures/judged_games.json`): what was wrong with their screens, and the AI answers that had been refused.

No test needs the network or a model. Some tests of `test_hud_art` look at the real packs and are left out where there are none.

## How much of the picture the plates may cover

At most 15% (`MOST_COVER` in `hud_rules.py`; the rules text and the check read the same number). When a plan covers more, other plates
shrink before the map goes under 196. When the owner asks for something larger, it stays as large as asked: other plates make room, and the
report names them. If it is still too much, the report says so under `problems`. The wish is not undone.

Drawing a preview uses the graphics card. On this PC other projects use the same card, so ask first whether it is free.

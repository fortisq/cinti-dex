//! The table and the host of a game of DEX: models, sounds, screen, saving, the end of a round, the test player.
//!
//! A crate cannot see the game it is part of, so this is a macro: it is written out in the game, where `crate::` is the host.
//! The names of the screen's parts are in DESIGN.md, "Names both sides use".

/// Makes the whole game out of its rules. In the main file of the game:
///
/// ```ignore
/// pub fn plugin(app: &mut App) {
///     dex_table::play_at_table!(app, Rules, |level| Start::against(&["Pip", "Nell"]));
/// }
/// ```
///
/// The last part says who plays; `level` is `flow.level()` of the host. Seed, strength, language and the line of the level
/// are filled in here. A round that was left goes on, and the host gets the end with its last sentence.
#[macro_export]
macro_rules! play_at_table {
    ($app:expr, $rules:ty, $start:expr) => {
        $crate::play_at_table!($app, $rules, $start, $crate::TablePlugin::<$rules>::new())
    };
    ($app:expr, $rules:ty, $start:expr, $plugin:expr) => {{
        use bevy::prelude::*;
        use $crate::{Host, Look, Place, Pointing, Start, Strength, Table, TableCamera, TableNews, TableOrder, TableScreen, TableSeen, TableSet, Who};

        /// What the round is kept under, how long it took so far, and how many are over.
        const KEPT: &str = "table_round";
        const TIME: &str = "table_time";
        const ROUNDS: &str = "table_rounds";
        const STRONG: &str = "table_strength";
        const LARGE: &str = "table_card_size";
        /// The button on the page between two deals.
        const ON: [&str; 4] = ["next_round", "next_deal", "next_hand", "deal_again"];

        /// Two people at this PC, for a game without a level of their own.
        #[derive(Resource, Default)]
        struct DexTableTwo(bool);

        #[allow(clippy::too_many_arguments)]
        fn dex_table_begin(mut commands: Commands, mut table: ResMut<Table<$rules>>, mut look: ResMut<Look>, mut flow: ResMut<crate::DexFlow>, mut dice: ResMut<crate::DexDice>,
                           mut hud: ResMut<crate::hud::Hud>, film: Res<crate::DexFilm>, mut host: ResMut<Host>, mut two: ResMut<DexTableTwo>, mut own: Local<Option<bool>>, mut land: Local<Option<(&'static str, Entity)>>) {
            // The place of this round: its ground, its light, and whether there is a roof over it.
            let map = flow.map();
            // The host may have cleared the old one away.
            if land.as_ref().is_none_or(|land| land.0 != map || commands.get_entity(land.1).is_err()) {
                let (around, light) = crate::places::MAPS.iter().find(|one| one.name == map).map_or(("indoors", ""), |one| (one.around, one.weather));
                (host.indoors, host.day) = (around == "indoors", $crate::by_day(light));
                if let Some(mut old) = land.take().and_then(|land| commands.get_entity(land.1).ok()) {
                    old.despawn();
                }
                *land = Some((map, if map.is_empty() { commands.spawn_empty().id() } else { crate::spawn_map(&mut commands, map, if host.indoors { 6.0 } else { 60.0 }) }));
                if look.room.unwrap_or(host.indoors) {
                    // Four walls and a ceiling: the lamp above the table is the light, or the sun in the window.
                    commands.insert_resource(if host.day { crate::DexSky::day() } else { crate::DexSky::night() });
                }
            }
            // The page with the rules: its lines are called rule_1, rule_2... Where the plan has written several pages of them, those count.
            let pages = hud.has("open_rules_2");
            for (number, rule) in <$rules as $crate::Game>::RULES.iter().enumerate() {
                let line = format!("rule_{}", number + 1);
                if !pages && hud.has(&line) {
                    hud.text(&line, rule);
                }
            }
            (look.alone, look.steady) = (film.filming, film.filming);
            // Who sits there: whom the game has written into `Look::people`, else the people of its cast.
            let own = *own.get_or_insert(look.people != Look::default().people);
            if flow.continued() {
                if let Some(saved) = crate::recall(KEPT).and_then(|value| value.as_str().map(str::to_string)) {
                    match table.go_on(&saved) {
                        Ok(()) => {
                            two.0 = table.round().is_some_and(|round| round.start().persons() > 1);
                            if !own {
                                dex_table_cast(&mut look, table.round().map_or(1, |round| round.start().seats() - 1), two.0);
                            }
                            return;
                        }
                        Err(line) => flow.hint(line),
                    }
                }
            }
            // Whatever else the game keeps, the look of the room or a favourite colour: without a round there is nothing to go on with.
            if crate::recall(KEPT).is_none() {
                flow.saved_at("");
            }
            let level = flow.level();
            let who: fn(&crate::DexLevel) -> Start = $start;
            let mut start = who(&level).seed(dice.whole(1, 1_000_000) as u64);
            if start.level.is_empty() {
                start = start.level(level.data);
            }
            let chosen = if hud.has("strength") { hud.chosen("strength") } else { String::new() }.to_lowercase();
            let says = |words: &[&str]| words.iter().any(|word| chosen.contains(word));
            if says(&["easy", "weak", "leicht", "schwach", "beginner"]) {
                start = start.strength(Strength::Easy);
            } else if says(&["strong", "hard", "stark", "schwer", "expert", "master", "meister"]) {
                start = start.strength(Strength::Strong);
            }
            if crate::words::word("back") == "Zurück" {
                start = start.lang($crate::Lang::De);
            }
            let others = start.seats().saturating_sub(start.persons()).max(1);
            if two.0 {
                start = start.for_two();
            }
            if !own {
                dex_table_cast(&mut look, others, start.persons() > 1);
            }
            table.begin(start.after(crate::recall(ROUNDS).and_then(|value| value.as_u64()).unwrap_or(0) as usize));
        }

        /// The people of the game in the order of its cast sit down at the seats 1, 2 and so on: Walter, who is called so, and not once more the man
        /// one plays oneself. He comes last, and sits at seat 0 while somebody else at this PC looks. `others`: how many the computer plays;
        /// whoever comes after them in the cast is the second person at this PC.
        fn dex_table_cast(look: &mut Look, others: usize, two: bool) {
            let mut cast: Vec<&'static str> = Vec::new();
            for model in crate::scene::MODELS.iter().filter(|model| model.kind == "character" && model.used.is_empty() && model.role == model.look_of && model.role != "player") {
                // A cat and a horse sit at no table.
                if !cast.contains(&model.role) && dex_table_size(model.role).is_some_and(|size| (0.85..2.4).contains(&size.y) && size.z < size.y) {
                    cast.push(model.role);
                }
            }
            if cast.is_empty() {
                return;
            }
            if two {
                let second = cast.iter().position(|role| ["second", "wife", "husband", "friend", "guest", "partner"].iter().any(|word| role.contains(word)));
                let second = cast.remove(second.unwrap_or(if others < cast.len() { others } else { 0 }));
                cast.insert(0, second);
            }
            look.people = std::iter::once("").chain(cast).chain(["player"]).collect();
        }

        /// The host has one camera, and the table has it now. A click on a plate of the screen is none on the table.
        fn dex_table_view(mut commands: Commands, hud: Res<crate::hud::Hud>, mut pointing: ResMut<Pointing>, cameras: Query<Entity, (With<crate::DexCamera>, Without<TableCamera>)>) {
            cameras.iter().for_each(|camera| { commands.entity(camera).insert(TableCamera); });
            pointing.blocked = hud.over_ui();
        }

        fn dex_table_screen(mut hud: ResMut<crate::hud::Hud>, screen: Res<TableScreen>, place: Res<Place>, mut news: MessageReader<TableNews>, mut said: Local<String>) {
            for one in news.read() {
                match one {
                    TableNews::Moved { who, text, .. } if hud.has("table_moves") => hud.log("table_moves", who, text),
                    TableNews::TookBack if hud.has("table_moves") => hud.log("table_moves", &screen.seats.iter().find(|seat| seat.turn).map_or(String::new(), |seat| seat.name.clone()), $crate::word("took_back", dex_table_lang())),
                    TableNews::Refused(why) => hud.say_as(why, "warn"),
                    _ => {}
                }
            }
            let plate = hud.has("table_turn");
            // A round button of its own for taking back, when the designer of the screen made one.
            let slot = hud.has("take_back");
            if slot && screen.can_take_back { hud.ready("take_back") } else if slot { hud.locked("take_back") }
            if plate {
                // While two people change places the words stand in the middle, once.
                hud.show("table_turn", !screen.hand_over);
                hud.title("table_turn", &screen.headline);
                let back = (screen.can_take_back && !slot).then(|| crate::hud::Row::new(format!("Z  {}", $crate::word("take_back", dex_table_lang()))).tone("muted"));
                hud.rows("table_turn", (!screen.task.is_empty()).then(|| crate::hud::Row::new(&screen.task)).into_iter().chain(back));
            } else if *said != screen.headline && screen.ended.is_none() && place.eyes.and_then(|seat| screen.seats.get(seat)).is_some_and(|seat| seat.turn) {
                hud.say(&screen.headline);
            }
            said.clone_from(&screen.headline);
            if hud.has("table_points") {
                // In chess nobody has points: a plate with two names and nothing beside them says nothing.
                hud.show("table_points", screen.seats.iter().any(|seat| seat.points.is_some()));
                hud.rows("table_points", screen.seats.iter().map(|seat| {
                    let line = crate::hud::Row::new(&seat.name).tone(if seat.turn { "accent" } else { "text" });
                    if let Some(points) = seat.points { line.state(points) } else { line }
                }));
            }
            // Who is who, above their heads.
            for (seat, line) in screen.seats.iter().enumerate().filter(|(seat, _)| place.eyes != Some(*seat) && !screen.hand_over) {
                let points = line.points.filter(|_| !hud.has("table_points")).map(|points| points.to_string());
                let cards = line.cards.map(|cards| if cards == 1 { $crate::word("card", dex_table_lang()).to_string() } else { $crate::word("cards", dex_table_lang()).replace("{}", &cards.to_string()) });
                let points = points.into_iter().chain(cards).collect::<Vec<_>>().join(", ");
                hud.mark(format!("seat_{seat}"), crate::hud::Mark::new(line.at).name(&line.name).note(points).tone(if line.turn { "accent" } else { "text" }).inside_only());
            }
            // How strong the others play, and that one can hurry them: where the screen has a place for it.
            if hud.has("strength_now") {
                let strong = if screen.seats.len() < 2 || screen.persons > 1 || !hud.has("strength") { String::new() } else { hud.chosen("strength") };
                hud.text("strength_now", strong);
            }
            let waits = screen.ended.is_none() && !screen.hand_over && place.eyes.and_then(|seat| screen.seats.get(seat)).is_some_and(|seat| !seat.turn);
            hud.others_turn = waits;
            if let Some(line) = hud.spec.as_ref().filter(|_| waits).and_then(|spec| spec.play.iter().find(|plate| plate.kind == crate::hud_spec::Kind::Prompt && ["hurry", "skip", "faster"].iter().any(|word| plate.id.contains(word)))).map(|plate| plate.sample["text"].as_str().unwrap_or($crate::word("skip", dex_table_lang())).to_string()) {
                hud.prompt("Space", line);
            }
            // The number keys press the buttons, and Z takes back.
            let page = screen.dealt.is_some() && dex_table_between(&hud).is_some();
            let words = if screen.hand_over { vec![$crate::word("ready", dex_table_lang()).to_string()] } else if page { Vec::new() } else { screen.buttons.clone() };
            if screen.hand_over {
                // Nobody sees the cards of the other one while they change places.
                hud.cover("dark", 0.985, &screen.headline);
            }
            let plates = hud.has("table_buttons");
            if plates && words.is_empty() {
                hud.end_dialog("table_buttons");
            } else if plates {
                // What to do stands in the other plate already; here it would only cover the own cards.
                let says = if plate || screen.hand_over { "" } else { &screen.task };
                hud.dialog("table_buttons", "", says, &words);
            }
            let mut keys: Vec<(String, String)> = words.iter().take(if plates { 0 } else { 4 }).enumerate().map(|(n, word)| ((n + 1).to_string(), word.clone())).collect();
            if screen.can_take_back && !plate && !slot {
                keys.push(("Z".into(), $crate::word("take_back", dex_table_lang()).to_string()));
            }
            hud.keys(&keys);
        }

        /// Between two deals of one round: the page the designer of the screen made for it, with who got how many points, and its button deals the
        /// next one. Without such a page the button stands beside the table as every other one.
        #[allow(clippy::too_many_arguments)]
        fn dex_table_dealt(time: Res<Time>, mut hud: ResMut<crate::hud::Hud>, mut flow: ResMut<crate::DexFlow>, screen: Res<TableScreen>, mut clicks: MessageReader<crate::hud::HudClick>,
                           mut orders: MessageWriter<TableOrder>, mut since: Local<f32>, mut page: Local<Option<Option<(String, String)>>>) {
            if page.is_none() && hud.present() {
                *page = Some(dex_table_between(&hud));
            }
            let clicked: Vec<String> = clicks.read().map(|click| click.id.clone()).collect();
            let Some((name, button)) = page.clone().flatten() else { return };
            flow.leave_to_the_game(&button);
            let Some(dealt) = screen.dealt.as_ref().filter(|_| flow.stage == crate::flow::Stage::Playing) else {
                *since = 0.0;
                if hud.open() == Some(name.as_str()) {
                    hud.close();
                }
                return;
            };
            *since += time.delta_secs();
            // First one sees the last card lie there.
            if *since < 1.2 {
                return;
            }
            if clicked.contains(&button) {
                if let Some(words) = screen.buttons.first() {
                    orders.write(TableOrder::Button(words.clone()));
                }
                hud.close();
                *since = 0.0;
                return;
            }
            if hud.open().is_none() {
                hud.screen(&name);
            }
            let ids: Vec<String> = hud.spec.as_ref().and_then(|spec| spec.screens.get(&name)).map(|page| page.items.iter().map(|item| item.id.clone()).collect()).unwrap_or_default();
            let nobody = if dex_table_lang() == $crate::Lang::De { "Niemand" } else { "Nobody" };
            for id in ids {
                let value = match id.rsplit('_').next().unwrap_or_default() {
                    "winner" | "who" => if dealt.winner.is_empty() { nobody.to_string() } else { dealt.winner.clone() },
                    "points" | "score" => format!("+{}", dealt.points),
                    "cards" if dealt.cards > 0 => dealt.cards.to_string(),
                    _ => continue,
                };
                hud.text(&id, value);
            }
        }

        /// The page between two deals and its button. A button of that name on the page of a victory leads to the next level.
        fn dex_table_between(hud: &crate::hud::Hud) -> Option<(String, String)> {
            let own = hud.spec.as_ref()?.screens.iter().filter(|(name, _)| !["victory", "won", "defeat", "lost", "draw", "result", "over", "game_over", "main_menu", "pause"].contains(&name.as_str()));
            own.into_iter().find_map(|(name, page)| page.items.iter().find(|item| ON.contains(&item.id.as_str())).map(|item| (name.clone(), item.id.clone())))
        }

        fn dex_table_lang() -> $crate::Lang {
            if crate::words::word("back") == "Zurück" { $crate::Lang::De } else { $crate::Lang::En }
        }

        fn dex_table_keys(keys: Res<ButtonInput<KeyCode>>, hud: Res<crate::hud::Hud>, mut clicks: MessageReader<crate::hud::HudClick>, screen: Res<TableScreen>, mut orders: MessageWriter<TableOrder>) {
            let digit = [KeyCode::Digit1, KeyCode::Digit2, KeyCode::Digit3, KeyCode::Digit4].iter().position(|key| keys.just_pressed(*key)).filter(|_| !hud.has("table_buttons"));
            let clicks: Vec<crate::hud::HudClick> = clicks.read().cloned().collect();
            let button = clicks.iter().filter(|click| click.id == "table_buttons").last().map(|click| click.value.clone())
                .or_else(|| digit.and_then(|number| screen.buttons.get(number).cloned()));
            if screen.hand_over && (digit == Some(0) || button.is_some()) {
                orders.write(TableOrder::Ready);
            } else if let Some(words) = button {
                orders.write(TableOrder::Button(words));
            }
            if keys.just_pressed(KeyCode::KeyZ) || keys.just_pressed(KeyCode::Backspace) || clicks.iter().any(|click| click.id == "take_back") {
                orders.write(TableOrder::TakeBack);
            }
            // Pressed once or held: as long as it is down the others are quick.
            if keys.pressed(KeyCode::Space) {
                orders.write(TableOrder::Skip);
            }
        }

        /// The button for two people at this PC. It leads to the level for two; a game that has none seats a second person in place of
        /// the first opponent. Whoever is back at the title plays against the computer again.
        fn dex_table_people(mut clicks: MessageReader<crate::hud::HudClick>, hud: Res<crate::hud::Hud>, mut flow: ResMut<crate::DexFlow>, mut two: ResMut<DexTableTwo>, film: Res<crate::DexFilm>,
                            mut table: ResMut<Table<$rules>>) {
            // Behind the title time stands still: everything lies there already, and is laid out once more when the round begins.
            if flow.stage == crate::flow::Stage::Title && !film.filming && table.busy() {
                table.lie_there();
            }
            let asked = clicks.read().filter(|click| click.id == "two_people").count() > 0;
            if !hud.has("two_people") || flow.stage != crate::flow::Stage::Title {
                return;
            }
            let who: fn(&crate::DexLevel) -> Start = $start;
            let level = |wanted: bool| (0..flow.levels.count()).find(|number| flow.levels.get(*number).is_some_and(|level| (who(level).persons() > 1) == wanted));
            let (pair, alone) = (level(true), level(false));
            let now = flow.levels.get(flow.chosen).is_some_and(|level| who(level).persons() > 1);
            if asked {
                two.0 = true;
                let number = pair.unwrap_or(flow.chosen);
                flow.begin(number);
            } else {
                two.0 = false;
                if let Some(number) = alone.filter(|_| now) {
                    flow.chosen = number;
                }
            }
        }

        /// How strong they play stays as it was chosen last, tomorrow too. Kept by its place in the row: the words may be in another language then.
        fn dex_table_strength(mut hud: ResMut<crate::hud::Hud>, mut known: Local<Option<usize>>) {
            let Some(all) = hud.entry("strength").map(|entry| entry.options()) else { return };
            if known.is_none() {
                if let Some(option) = crate::recall(STRONG).and_then(|value| value.as_u64()).and_then(|number| all.get(number as usize)) {
                    hud.choose("strength", &option.name);
                }
            }
            let now = hud.chosen("strength");
            let Some(now) = all.iter().position(|option| option.name == now) else { return };
            if known.is_some_and(|known| known != now) {
                crate::remember(STRONG, now as u64);
            }
            *known = Some(now);
        }

        /// How large the own cards are: a slider "card_size" of the settings, half way is the usual size. It stays as it was put, tomorrow too.
        fn dex_table_card_size(mut hud: ResMut<crate::hud::Hud>, mut look: ResMut<Look>, mut place: ResMut<Place>, mut known: Local<String>) {
            if hud.has("card_size") {
                if known.is_empty() {
                    if let Some(kept) = crate::recall(LARGE).and_then(|value| value.as_str().map(str::to_string)) {
                        hud.choose("card_size", kept);
                    }
                }
                let now = hud.chosen("card_size");
                if *known != now {
                    if !known.is_empty() {
                        crate::remember(LARGE, now.clone());
                    }
                    look.hand = 0.7 + 0.6 * now.parse::<f32>().unwrap_or(0.5).clamp(0.0, 1.0);
                    *known = now;
                }
            }
            if place.hand != look.hand {
                place.hand = look.hand;
            }
        }

        /// The first steps of a new player, those the host cannot see: a move is made, one is taken back, somebody is hurried. One after the other.
        fn dex_table_steps(mut news: MessageReader<TableNews>, keys: Res<ButtonInput<KeyCode>>, flow: Res<crate::DexFlow>, table: Res<Table<$rules>>) {
            let done = |name: &str| flow.steps["done"].as_array().is_some_and(|done| done.iter().any(|one| one == name));
            let next = |key: &str| crate::places::STEPS.iter().filter(|step| step.seen == "game" && !done(step.name)).find(|step| {
                let known = |name: &str| step.keys.contains(&name);
                if key.is_empty() { !known("Z") && !known("Space") } else { known(key) }
            });
            let person = |seat: usize| table.round().and_then(|round| round.start().players.get(seat)).is_some_and(|player| player.who == Who::Person);
            let mut said: Vec<&str> = news.read().filter_map(|one| match one {
                TableNews::Moved { seat, .. } if person(*seat) => Some(""),
                TableNews::TookBack => Some("Z"),
                _ => None,
            }).collect();
            if keys.just_pressed(KeyCode::Space) {
                said.push("Space");
            }
            for step in said.into_iter().filter_map(next) {
                crate::did(step.name);
            }
        }

        /// What the page of the end says about the round, whatever the designer of the screen wanted to know.
        fn dex_table_told(hud: &mut crate::hud::Hud, screen: &TableScreen, line: &str, seconds: f32) {
            let points = screen.seats.iter().filter_map(|seat| seat.points).next().map(|points| points.to_string());
            let facts = [("why", Some(line.to_string())), ("moves", Some(screen.lines.to_string())), ("points", points.clone()), ("score", points),
                         ("time", Some(format!("{}:{:02}", seconds as u32 / 60, seconds as u32 % 60)))];
            for page in ["victory", "won", "defeat", "lost", "game_over", "result", "over", "draw"] {
                for (what, value) in &facts {
                    let id = format!("{page}_{what}");
                    if let Some(value) = value.as_ref().filter(|_| hud.has(&id)) {
                        hud.text(&id, value);
                    }
                }
            }
        }

        /// Keeps the round after every move, and says how it ended.
        #[allow(clippy::too_many_arguments)]
        fn dex_table_keep(time: Res<Time>, table: Res<Table<$rules>>, screen: Res<TableScreen>, place: Res<Place>, mut hud: ResMut<crate::hud::Hud>, mut flow: ResMut<crate::DexFlow>,
                          mut kept: Local<usize>, mut quiet: Local<f32>, mut played: Local<f32>) {
            *played += time.delta_secs();
            if screen.moves == 0 {
                (*played, *kept) = (0.0, 0);
            }
            if let Some(ended) = &screen.ended {
                crate::forget(KEPT);
                if *kept > 0 {
                    crate::remember(ROUNDS, crate::recall(ROUNDS).and_then(|value| value.as_u64()).unwrap_or(0) + 1);
                }
                dex_table_told(&mut hud, &screen, &ended.line, *played);
                flow.saved_at("");
                // Whoever sits looks 0.8 m above the place he is told: there a person would stand, here the lamp hangs.
                flow.look_at(place.top - Vec3::Y * 0.70);
                match ended.won {
                    // Under "You won" it need not stand once more.
                    Some(true) if [$crate::Lang::En, $crate::Lang::De].iter().any(|lang| ended.line == $crate::word("you_win", *lang)) => flow.won(""),
                    Some(true) => flow.won(&ended.line),
                    Some(false) => flow.lost(&ended.line),
                    // The same on a page of its own that is called "A draw".
                    None if ended.draw && hud.spec.as_ref().is_some_and(|spec| spec.screens.iter().any(|(name, _)| name == "draw"))
                        && [$crate::Lang::En, $crate::Lang::De].iter().any(|lang| ended.line == $crate::word("draw", *lang)) => flow.over(""),
                    // Two people at this PC: one of them has won.
                    None if !ended.draw => flow.won(&ended.line),
                    None => flow.over(&ended.line),
                }
                *kept = 0;
            } else if let Some(line) = table.unsaved(*kept) {
                // At once, while the card still flies: whoever closes the window now has made his move.
                if *kept == 0 && flow.continued() {
                    *played = crate::recall(TIME).and_then(|value| value.as_f64()).unwrap_or(0.0) as f32;
                }
                *kept = table.round().map_or(0, |round| round.count());
                crate::remember(KEPT, line);
                crate::remember(TIME, *played);
                flow.saved_at(table.round().map_or(String::new(), |round| round.headline()));
                *quiet = 0.0;
            } else if *kept > 0 || screen.moves == 0 {
                // However long one thinks about a move, the first one too: nothing is lost, so nobody is asked when leaving.
                *quiet += time.delta_secs();
                if *quiet > 5.0 {
                    *quiet = 0.0;
                    flow.saved();
                }
            }
        }

        /// The test player sees the table and plays by the numbers of the legal moves.
        fn dex_table_test(mut test: ResMut<crate::DexPlaytest>, mut table: ResMut<Table<$rules>>, screen: Res<TableScreen>, flow: Res<crate::DexFlow>,
                          hands: Res<$crate::Hands>, hud: Res<crate::hud::Hud>, mut orders: MessageWriter<TableOrder>, mut told: Local<usize>) {
            if !flow.playing() {
                test.inbox.clear();
            }
            for wanted in std::mem::take(&mut test.inbox) {
                match wanted.as_str() {
                    "good_move" if screen.dealt.is_none() || !dex_table_between(&hud).is_some() => {
                        if let Some(number) = table.round().filter(|_| !table.busy()).map(|round| round.thinker().think()) {
                            table.play(number);
                        }
                    }
                    "take_back" => { orders.write(TableOrder::TakeBack); }
                    "ready" => { orders.write(TableOrder::Ready); }
                    other => {
                        if let Some(number) = other.strip_prefix("move_").and_then(|number| number.parse().ok()).filter(|_| !table.busy()) {
                            table.play(number);
                        }
                    }
                }
            }
            let Some(round) = table.round() else { return };
            // Between two deals its own page comes in a moment: a person presses the button there, and so does he.
            let page = screen.dealt.is_some() && dex_table_between(&hud).is_some();
            let mine = matches!(round.next(), $crate::Next::Person(_)) && !table.busy() && flow.playing() && !page;
            test.state = serde_json::json!({
                "turn": screen.headline, "do": screen.task, "moves": screen.moves, "busy": table.busy(), "over": round.end().is_some(),
                "strength": if hud.has("strength") { hud.chosen("strength") } else { String::new() }, "persons": screen.persons,
                "hands": if flow.playing() { serde_json::json!({ "reach": hands.reach, "picked": hands.picked, "took_back": hands.took_back, "hurried": hands.hurried, "can_take_back": screen.can_take_back,
                                                                "moves": round.count(), "busy": table.busy() }) } else { serde_json::Value::Null },
                "players": screen.seats.iter().map(|seat| serde_json::json!([seat.name, seat.points])).collect::<Vec<_>>(),
                "last": round.log().iter().rev().take(4).map(|line| format!("{} {}", round.names().of(line.seat), line.text)).collect::<Vec<_>>(),
            }).to_string();
            test.actions = if mine {
                let moves = round.moves().iter().take(12).enumerate().map(|(number, mv)| (format!("move_{number}"), format!("{mv:?}")));
                std::iter::once(("good_move".to_string(), "a sensible move".to_string())).chain(moves).collect()
            } else {
                Vec::new()
            };
            if round.count() != *told && std::env::var_os("DEX_BRIDGE_PORT").is_some() {
                *told = round.count();
                info!("DEX_USED table moves={} people={}", *told, round.start().players.iter().filter(|player| player.who == Who::Person).count());
            }
        }

        /// How large something of the game is. Whose bones are in another unit than the body (he would walk faster than a car)
        /// falls apart as soon as he sits down: nobody to invite.
        fn dex_table_size(role: &str) -> Option<Vec3> {
            let model = crate::model(role)?;
            let whole = model.kind != "character" || model.clips.as_ref().is_none_or(|clips| clips.every.iter().all(|clip| clip.3 < 30.0));
            whole.then(|| Vec3::new(model.width, model.height, model.length))
        }

        /// Whoever sits there stays the same: the host would show another look of the same role after a restart.
        fn dex_table_model(commands: &mut Commands, role: &str, at: Transform) -> Option<Entity> {
            let Some(index) = crate::scene::MODELS.iter().position(|model| model.role == role && model.kind == "character") else {
                return crate::spawn_model(commands, role, at);
            };
            let person = crate::actors::place_model(commands, index, at);
            commands.entity(person).insert(crate::scene::DexActor { role: role.into(), name: crate::scene::MODELS[index].name.into() });
            Some(person)
        }

        fn dex_table_act(commands: &mut Commands, person: Entity, act: &str) {
            let act = match act {
                "sit" => crate::DexAct::Sit,
                "talk" => crate::DexAct::Talk,
                "cheer" => crate::DexAct::Cheer,
                _ => crate::DexAct::Look,
            };
            commands.entity(person).insert(act);
        }

        /// Whether the game looks realistic: only such a game has the module `houses` at its root. Where it is missing, the one
        /// written here answers.
        #[allow(unused_imports)]
        fn dex_table_real() -> bool {
            mod houses {
                #[allow(dead_code)]
                pub fn plugin(_none: u8) {}
            }
            let name = {
                use crate::*;
                std::any::type_name_of_val(&houses::plugin)
            };
            !name.contains("dex_table_real")
        }

        let app: &mut App = $app;
        $crate::prove_if_asked::<$rules>(|| {
            let who: fn(&crate::DexLevel) -> Start = $start;
            let level = app.world().resource::<crate::DexFlow>().level();
            let start = who(&level);
            if start.level.is_empty() { start.level(level.data) } else { start }
        });
        app.add_plugins($plugin);
        app.init_resource::<DexTableTwo>();
        app.insert_resource(Host {
            model: dex_table_model,
            size: dex_table_size,
            sound: crate::play_at,
            act: dex_table_act,
            things: || crate::scene::MODELS.iter().filter(|model| model.used.is_empty() && matches!(model.kind, "prop" | "building" | "nature") && model.role == model.look_of).map(|model| model.role).collect(),
            // Longer than high: a cat. Who is higher than long sits at the table.
            animals: || crate::scene::MODELS.iter().filter(|model| model.kind == "character" && model.role == model.look_of && model.length >= model.height).map(|model| model.role).collect(),
            real: dex_table_real(),
            indoors: true,
            day: false,
        });
        app.configure_sets(Update, TableSet.run_if(crate::playing));
        app.add_systems(Update, (
            // The tester is told about the title too: without a word from the game he would see no menu and never begin.
            (dex_table_keys.run_if(crate::playing), dex_table_test).chain().before(TableSet),
            dex_table_view.before(TableSet),
            (dex_table_strength, dex_table_people, dex_table_card_size).chain(),
            dex_table_dealt.after(TableSeen),
            (dex_table_screen, dex_table_steps, dex_table_keep).chain().after(TableSeen).run_if(crate::playing),
        ));
        crate::play_rounds(app, dex_table_begin);
    }};
}

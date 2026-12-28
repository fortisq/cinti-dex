//! Thousands of quick rounds without a picture, and what is wrong with the rules, in plain words.
use crate::{solve, End, Game, Id, Luck, Next, Pace, Round, Seat, Spot, Start, Step, Strength, Things, Touch, What, Who};
use std::collections::{HashMap, HashSet};
use std::fmt;
use std::sync::atomic::{AtomicUsize, Ordering};
use std::time::{Duration, Instant};

/// How thoroughly.
#[derive(Clone, Debug)]
pub struct Proof {
    /// Rounds in which everybody plays by chance.
    pub rounds: usize,
    /// Rounds between a strong and a weak player. Fewer than a hundred say little: the luck of the cards hides it. 0 for a
    /// game that is meant to be only luck.
    pub duels: usize,
    /// A round with more moves than this counts as endless.
    pub most_moves: usize,
    /// Longer than this is a fault, in minutes; 0 asks for nothing.
    pub most_minutes: f32,
    /// After so many seconds no new round begins, and the report says how many there were. 0: all of them, however long it takes.
    pub most_seconds: f32,
    pub pace: Pace,
}

impl Default for Proof {
    fn default() -> Self {
        Proof { rounds: 1000, duels: 100, most_moves: 2000, most_minutes: 0.0, most_seconds: 60.0, pace: Pace::default() }
    }
}

/// What came out. `faults` is empty when the rules hold.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Report {
    /// Rounds played by chance, and rounds between a strong and a weak player.
    pub rounds: usize,
    pub duels: usize,
    pub endless: usize,
    /// The same among rounds in which everybody thinks: good players may dance around each other where chance falls over its own feet.
    pub endless_duels: usize,
    /// Moves of a round: the shortest, the usual, the longest; with opponents from rounds in which they think.
    pub moves: [usize; 3],
    /// Minutes of a round with people at the table: the usual, and nineteen of twenty are shorter than the second.
    pub minutes: [f32; 2],
    /// How often each seat has won, 0 to 1, a draw counts half. Seat 0 begins.
    pub wins: Vec<f32>,
    pub draws: f32,
    /// How often the strong one beats the weak one; `None`: there are not two who play against each other.
    pub strong_wins: Option<f32>,
    /// By how much that number may be wrong, because only so many rounds were played.
    pub give_or_take: f32,
    /// Moves of the shortest way through a puzzle.
    pub solved_in: Option<usize>,
    /// Sentences for whoever wrote the rules.
    pub faults: Vec<String>,
}

impl Report {
    pub fn fine(&self) -> bool {
        self.faults.is_empty()
    }
    /// For DEX: one JSON object in one line.
    pub fn json(&self) -> String {
        let text = |text: &str| format!("\"{}\"", text.chars().map(|letter| match letter {
            '"' => "\\\"".to_string(),
            '\\' => "\\\\".to_string(),
            letter if letter.is_control() => " ".to_string(),
            letter => letter.to_string(),
        }).collect::<String>());
        let list = |list: Vec<String>| format!("[{}]", list.join(","));
        let or_null = |one: Option<String>| one.unwrap_or("null".into());
        let parts = [
            ("schema", "\"dex-table-proof/1\"".into()), ("fine", self.fine().to_string()), ("rounds", self.rounds.to_string()), ("duels", self.duels.to_string()),
            ("endless", self.endless.to_string()), ("endless_duels", self.endless_duels.to_string()), ("moves", list(self.moves.iter().map(usize::to_string).collect())),
            ("minutes", list(self.minutes.iter().map(|one| format!("{one:.1}")).collect())),
            ("wins", list(self.wins.iter().map(|one| format!("{one:.3}")).collect())), ("draws", format!("{:.3}", self.draws)),
            ("strong_wins", or_null(self.strong_wins.map(|one| format!("{one:.3}")))), ("give_or_take", format!("{:.3}", self.give_or_take)),
            ("solved_in", or_null(self.solved_in.map(|moves| moves.to_string()))), ("faults", list(self.faults.iter().map(|one| text(one)).collect())),
        ];
        format!("{{{}}}", parts.map(|(name, value)| format!("\"{name}\":{value}")).join(","))
    }
}

impl fmt::Display for Report {
    fn fmt(&self, out: &mut fmt::Formatter<'_>) -> fmt::Result {
        if let Some(moves) = self.solved_in {
            writeln!(out, "The puzzle can be solved in {moves} moves.")?;
        } else {
            writeln!(out, "{} rounds, {} to {} moves, usually {}, about {:.0} minutes ({:.0} at most in nineteen of twenty).",
                self.rounds, self.moves[0], self.moves[2], self.moves[1], self.minutes[0], self.minutes[1])?;
        }
        if let Some(strong) = self.strong_wins {
            writeln!(out, "The strong opponent beats the weak one in {:.0} of 100 rounds, give or take {:.0}.", strong * 100.0, self.give_or_take * 100.0)?;
        }
        self.faults.iter().try_for_each(|fault| writeln!(out, "FAULT: {fault}"))
    }
}

/// What one round has shown.
#[derive(Default)]
struct Shown {
    moves: usize,
    minutes: f32,
    end: Option<End>,
    /// How hidden cards lay at the beginning that were never shuffled, and whether chance had anything to do with it.
    laid: u64,
    chance: bool,
    faults: Vec<(&'static str, String)>,
}

impl Shown {
    /// Once is enough of each kind.
    fn fault(&mut self, found: Option<(&'static str, String)>) {
        let new = found.filter(|found| !self.faults.iter().any(|one| one.0 == found.0));
        self.faults.extend(new);
    }
}

/// Plays the rules and looks for what a player would curse. `start` says who plays and which level.
pub fn prove<G: Game>(start: &Start, proof: &Proof) -> Report {
    let seats = start.seats();
    let players: Vec<Seat> = (0..seats).filter(|seat| start.players[*seat].who != Who::House).collect();
    let alone = seats == 1;
    let until = |part: f32| (proof.most_seconds > 0.0).then(|| Instant::now() + Duration::from_secs_f32(proof.most_seconds * part));
    let mut report = Report { wins: vec![0.0; seats], ..Report::default() };
    let mut told = HashSet::new();
    let mut fault = |report: &mut Report, kind: &'static str, text: String| if told.insert(kind) { report.faults.push(text) };

    // ---- rounds by chance: whatever a player might do ----
    let rounds = many(proof.rounds, until(0.3), |number| by_chance::<G>(start, proof, number));
    report.rounds = rounds.len();
    let count = rounds.len().max(1) as f32;
    for round in &rounds {
        round.faults.iter().for_each(|(kind, text)| fault(&mut report, kind, text.clone()));
        if let Some(end) = round.end {
            (0..seats).for_each(|seat| report.wins[seat] += end.result(seat) / count);
            report.draws += (end == End::Draw) as u8 as f32 / count;
        }
    }
    let stopped = rounds.iter().any(|round| round.faults.iter().any(|(kind, _)| *kind == "stopped"));
    report.endless = rounds.iter().filter(|round| round.end.is_none() && round.moves >= proof.most_moves).count();
    if report.endless > 0 && !alone {
        let text = format!("{} of {} rounds had no end after {} moves. The rules need a limit in `end`: after so many moves whoever stands best has won.",
            report.endless, report.rounds, proof.most_moves);
        fault(&mut report, "endless", text);
    }
    if rounds.len() > 4 && rounds.iter().all(|round| round.laid != 0 && round.laid == rounds[0].laid) {
        fault(&mut report, "shuffle", "The hidden cards lie the same in every round. Shuffle them in `begin`: `things.shuffle(Spot::Pile(0), luck)`.".into());
    }
    let mut lengths: Vec<(usize, f32)> = rounds.iter().filter(|round| round.end.is_some()).map(|round| (round.moves, round.minutes)).collect();

    // ---- a puzzle: there has to be a way ----
    if alone && !stopped && rounds.first().is_some_and(|round| !round.chance) {
        report.solved_in = solve::<G>(start, 200_000).map(|way| way.len());
        match report.solved_in {
            Some(moves) => lengths = vec![(moves, moves as f32 * (proof.pace.person + proof.pace.go) / 60.0)],
            None if rounds.iter().any(|round| round.end.is_some_and(|end| end.result(0) > 0.5)) => fault(&mut report, "solve", "The puzzle can be won, but `solve` finds no way, so the hint knows none either: something that counts stands in a field of the struct and not in `things`, a key that was taken. Put it on the table (`go(key, Spot::Side(0))`), or let `task` say it.".into()),
            None => fault(&mut report, "solve", "No way to win was found among 200000 positions. Make the level smaller, or look at `end` and `moves`.".into()),
        }
    }

    // ---- a strong player among weak ones ----
    let mut last = &rounds;
    let duels;
    if players.len() > 1 && proof.duels > 0 && !stopped && rounds.iter().any(|round| round.end.is_some()) {
        let team = |seat: Seat| -> Vec<Seat> { players.iter().copied().filter(|other| *other == seat || partners(&rounds, seat, *other)).collect() };
        let teams: Vec<Vec<Seat>> = players.iter().map(|seat| team(*seat)).collect();
        duels = many(proof.duels, until(0.7), |number| duel::<G>(start, &players, &teams[number % players.len()], proof, number));
        let better: Vec<f32> = duels.iter().enumerate().map(|(number, round)| {
            let end = round.end.unwrap_or(End::Draw);
            let mine = &teams[number % players.len()];
            let others: Vec<f32> = players.iter().filter(|seat| !mine.contains(seat)).map(|seat| end.result(*seat)).collect();
            0.5 + 0.5 * (end.result(mine[0]) - others.iter().sum::<f32>() / others.len().max(1) as f32)
        }).collect();
        // And a few in which all are strong.
        let evens = many(proof.duels.min(8), until(0.85), |number| duel::<G>(start, &players, &players, proof, number + 4000));
        let thinking = || duels.iter().chain(&evens);
        report.endless_duels = thinking().filter(|round| round.end.is_none() && round.moves >= proof.most_moves).count();
        if report.endless_duels > 0 {
            let text = format!("{} of {} rounds between players who think had no end after {} moves: nothing makes them go on. The rules need a limit in `end`: after so many moves, or so many without a gain, whoever stands best has won, or it is a draw.",
                report.endless_duels, thinking().count(), proof.most_moves);
            fault(&mut report, "endless", text);
        }
        let count = better.len().max(1) as f32;
        let strong = better.iter().sum::<f32>() / count;
        let spread = better.iter().map(|one| (one - strong).powi(2)).sum::<f32>() / count;
        (report.duels, report.strong_wins, report.give_or_take) = (duels.len(), Some(strong), (spread / count).sqrt());
        // Nobody clicks by chance: how long a round takes is seen where somebody thinks.
        lengths = duels.iter().map(|round| (round.moves, round.minutes)).collect();
        last = &duels;
        for round in thinking() {
            round.faults.iter().for_each(|(kind, text)| fault(&mut report, kind, text.clone()));
        }
        // Sure enough, and not only bad luck in these rounds. Little, but surely better, is what a game with a lot of luck gives.
        if strong + report.give_or_take < 0.55 && strong - 2.0 * report.give_or_take <= 0.5 {
            fault(&mut report, "strength", format!("The strong opponent wins only {:.0} of 100 rounds against the weak one. `worth` helps it, or the game is only luck.", strong * 100.0));
        }
    }

    // ---- is it fair, and how long does it take ----
    if players.len() > 1 && last.len() >= 40 {
        let results = |seat: Seat| last.iter().filter_map(|round| round.end).map(|end| end.result(seat)).sum::<f32>();
        if let Some(seat) = players.iter().find(|seat| results(**seat) == 0.0) {
            fault(&mut report, "never", format!("In {} rounds {} has never won. Does it get cards, does its turn come, and does `end` know it?", last.len(), seat_name(*seat)));
        }
        let first = report.wins[0] * players.len() as f32 / report.wins.iter().sum::<f32>().max(0.01);
        if report.rounds >= 200 && !(0.6..1.6).contains(&first) {
            let text = format!("Whoever begins wins {:.0} of 100 rounds played by chance. Let the beginner change, or give the others something for it.", report.wins[0] * 100.0);
            fault(&mut report, "first", text);
        }
    }
    if !lengths.is_empty() {
        let last = (lengths.len() - 1) as f32;
        let at = |part: f32| (last * part) as usize;
        lengths.sort_by_key(|one| one.0);
        report.moves = [0.0, 0.5, 1.0].map(|part| lengths[at(part)].0);
        let mut minutes: Vec<f32> = lengths.iter().map(|one| one.1).collect();
        minutes.sort_by(f32::total_cmp);
        report.minutes = [0.5, 0.95].map(|part| minutes[at(part)]);
    }
    if proof.most_minutes > 0.0 && report.minutes[1] > proof.most_minutes {
        let text = format!("A round can take {:.0} minutes, and {:.0} were meant. Shorten it: fewer cards, or an end after so many moves.", report.minutes[1], proof.most_minutes);
        fault(&mut report, "long", text);
    }
    report
}

/// Many rounds, a few at the same time. Which one plays which round changes nothing.
fn many<T: Send>(count: usize, until: Option<Instant>, play: impl Fn(usize) -> T + Sync) -> Vec<T> {
    let hands = std::thread::available_parallelism().map_or(1, |cores| cores.get()).min(4);
    let next = AtomicUsize::new(0);
    let hand = || {
        let mut played = Vec::new();
        loop {
            let number = next.fetch_add(1, Ordering::Relaxed);
            if number >= count || number >= 8 && until.is_some_and(|until| Instant::now() > until) {
                return played;
            }
            played.push((number, play(number)));
        }
    };
    let mut all: Vec<(usize, T)> = std::thread::scope(|scope| {
        let hands: Vec<_> = (0..hands).map(|_| scope.spawn(hand)).collect();
        hands.into_iter().flat_map(|hand| hand.join().unwrap_or_default()).collect()
    });
    all.sort_by_key(|one| one.0);
    all.into_iter().map(|one| one.1).collect()
}

/// Rules that stop in the middle are a fault like the others, with the round in which it happened.
fn or_stopped(seed: u64, play: impl FnOnce(&mut Shown)) -> Shown {
    let mut shown = Shown::default();
    let went = std::panic::catch_unwind(std::panic::AssertUnwindSafe(|| play(&mut shown)));
    if let Err(why) = went {
        let why = why.downcast_ref::<String>().cloned().or_else(|| why.downcast_ref::<&str>().map(|why| why.to_string())).unwrap_or_default();
        shown.end = None;
        shown.faults.push(("stopped", format!("With `.seed({seed})` the rules stopped after {} moves: {why}", shown.moves)));
    }
    shown
}

fn by_chance<G: Game>(start: &Start, proof: &Proof, number: usize) -> Shown {
    let seed = start.seed.wrapping_add(number as u64);
    or_stopped(seed, |shown| {
        let mut round = Round::<G>::new(Start { first: 0, ..start.clone() }.seed(seed));
        let mut luck = Luck::new(number as u64 + 7);
        (shown.laid, shown.chance) = (if hidden(round.game().things(), start.seats()) { round.game().things().key() | 1 } else { 0 }, round.chance() > 0);
        let mut seconds = proof.pace.all(&round.take_steps());
        let things = round.game().things().len();
        shown.fault(misplaced(&round));
        while round.count() < proof.most_moves {
            match round.next() {
                Next::Over => break,
                Next::HandOver(_) => {
                    round.ready();
                    continue;
                }
                _ => {}
            }
            if round.moves().is_empty() {
                if start.seats() > 1 || start.take_back != crate::TakeBack::Free {
                    shown.faults.push(("stuck", format!("After {} moves {} has no legal move and the round is not over. Give a move for passing, or let `end` say who has won.",
                        round.count(), seat_name(round.turn()))));
                }
                break;
            }
            let mv = luck.below(round.moves().len());
            // The slow questions only for some of the rounds: what is wrong with the rules shows in every one.
            if number < 200 && round.count() < 100 {
                shown.fault(clicks(&round));
            }
            if number < 60 && round.count() < 60 {
                shown.fault(secret(&round, mv, &mut luck));
            }
            let looks = number < 12 && round.count() < 200;
            if looks {
                shown.fault(peeks(&round, &mut luck));
            }
            let before = looks.then(|| (round.game().clone(), round.moves()[mv].clone()));
            seconds += waits(&round, start, &proof.pace);
            round.play(mv);
            shown.moves = round.count();
            let steps = round.take_steps();
            seconds += proof.pace.all(&steps);
            if steps.iter().any(|step| matches!(step, Step::Shuffle { .. })) {
                shown.laid = 0;
            }
            if let Some((before, mv)) = before.filter(|_| !steps.iter().any(|step| matches!(step, Step::Shuffle { .. } | Step::Change { .. }))) {
                shown.fault(tells(&before, &mv, &round, &mut luck));
            }
            if number < 200 {
                shown.fault(misplaced(&round));
            }
            if round.game().things().len() != things {
                shown.fault(Some(("things", "A thing came onto the table after the beginning. Put everything out in `begin`; what is not in play yet lies at `Spot::Away`.".into())));
            }
        }
        (shown.end, shown.minutes) = (round.end(), seconds / 60.0);
        if number < 20 && Round::<G>::load(&round.save()).map(|again| again.game().things() == round.game().things()) != Ok(true) {
            shown.faults.push(("saving", "A saved round does not come out the same. All chance has to come from `luck`, and `moves` must always give the same order.".into()));
        }
    })
}

/// One strong player, or a strong pair, among weak ones. Every deal is played with the strong one at each seat, so good cards help nobody.
fn duel<G: Game>(start: &Start, players: &[Seat], strong: &[Seat], proof: &Proof, number: usize) -> Shown {
    let seed = start.seed.wrapping_add(5000 + (number / players.len()) as u64);
    or_stopped(seed, |shown| {
        let mut with = start.clone().seed(seed);
        for seat in players {
            with.players[*seat].who = Who::Computer(if strong.contains(seat) { Strength::Strong } else { Strength::Easy });
        }
        let mut round = Round::<G>::new(with);
        let mut seconds = proof.pace.all(&round.take_steps());
        while round.count() < proof.most_moves && round.end().is_none() && !round.moves().is_empty() {
            seconds += waits(&round, start, &proof.pace);
            let mv = round.thinker().quick().think();
            round.play(mv);
            shown.moves = round.count();
            seconds += proof.pace.all(&round.take_steps());
        }
        (shown.end, shown.minutes) = (round.end(), seconds / 60.0);
    })
}

/// Somebody cannot see what lies here, and the dealing should have been left to chance. Where everybody holds the same (stone, paper and
/// scissors for each), nothing has to be shuffled.
fn hidden(things: &Things, seats: usize) -> bool {
    let all: Vec<Id> = things.ids().filter(|id| !matches!(things.what(*id), What::Die(_)))
        .filter(|id| (0..seats).any(|seat| !things.knows(seat, *id) && things.hides(Some(seat), *id))).collect();
    let hand = |seat: Seat| -> Vec<u8> {
        let mut hand: Vec<u8> = things.at(Spot::Hand(seat)).into_iter().map(|id| match things.what(id) { What::Card(card) => card.rank, What::Piece(piece) => piece.kind, What::Die(_) => 0 }).collect();
        hand.sort_unstable();
        hand
    };
    let the_same = || all.iter().all(|id| matches!(things.spot(*id), Spot::Hand(_))) && (1..seats).all(|seat| hand(seat) == hand(0));
    !all.is_empty() && !the_same()
}

/// Somebody has chosen, nothing at the table or in the words tells what, and yet the round goes on differently: the choice stands in a field of
/// the struct. There the opponents see it, because only `things` is mixed for them.
fn secret<G: Game>(round: &Round<G>, one: usize, luck: &mut Luck) -> Option<(&'static str, String)> {
    let (moves, seat, names) = (round.moves(), round.turn(), round.names());
    if moves.len() < 2 || round.start().seats() < 2 {
        return None;
    }
    let other = (one + 1 + luck.below(moves.len() - 1)) % moves.len();
    let chance = Luck::new(luck.next());
    let mut both = [one, other].map(|number| (round.game().clone(), chance.clone(), number));
    let mut said = [String::new(), String::new()];
    for ((game, luck, number), said) in both.iter_mut().zip(&mut said) {
        let before = game.clone();
        game.play(&moves[*number], luck);
        *said = before.say(&moves[*number], game, names);
        // "Confirm" belongs to the choice.
        for _ in 0..3 {
            let next = game.moves();
            if game.end().is_some() || game.turn() != seat || next.len() != 1 {
                break;
            }
            game.play(&next[0], luck);
        }
    }
    let seats = 0..round.start().seats();
    // Card for card: a pair that has changed places is no choice in secret.
    let open = |game: &G| (game.turn(), game.end(), game.things().clone(), game.task(names), seats.clone().map(|seat| game.points(seat)).collect::<Vec<_>>());
    let [(a, luck_a, _), (b, luck_b, _)] = &both;
    if a.turn() == seat || a.end().is_some() || said[0] != said[1] || luck_a.used() != luck_b.used() || open(a) != open(b) {
        return None;
    }
    let differs = (0..6).any(|_| {
        let (mut a, mut b, mut luck_a, mut luck_b) = (a.clone(), b.clone(), luck_a.clone(), luck_b.clone());
        for _ in 0..40 {
            let next = a.moves();
            if next != b.moves() {
                return true;
            }
            if a.end().is_some() || next.is_empty() {
                return false;
            }
            let mv = &next[luck.below(next.len())];
            a.play(mv, &mut luck_a);
            b.play(mv, &mut luck_b);
            if open(&a) != open(&b) {
                return true;
            }
        }
        false
    });
    differs.then(|| ("secret", format!("{:?} and {:?} look the same to everybody, but the round goes on differently: the choice stands in a field of the struct, and there the opponents see it. \
Whoever chooses in secret lays a card or a tile down with `go_as(id, Spot::Front(seat, 0), Seen::Nobody)`, and all are turned up with `open` when everybody has chosen. When all may know it, let `say` tell it.", moves[one], moves[other])))
}

/// They have always won and lost together.
fn partners(rounds: &[Shown], one: Seat, other: Seat) -> bool {
    let ends = || rounds.iter().filter_map(|round| round.end).filter(|end| *end != End::Draw);
    ends().count() >= 8 && ends().all(|end| end.result(one) == end.result(other)) && ends().any(|end| end.result(one) > 0.5)
}

/// Whether a person could make every one of these moves.
fn clicks<G: Game>(round: &Round<G>) -> Option<(&'static str, String)> {
    let gestures = round.gestures();
    let things = round.game().things();
    let mut known: HashMap<u64, usize> = HashMap::with_capacity(gestures.len());
    for (number, gesture) in gestures.iter().enumerate() {
        let mv = &round.moves()[number];
        if gesture.happens_by_itself() && gestures.len() > 1 {
            return Some(("clicks", format!("{mv:?} happens by itself, but there are other moves beside it. Give it a button.")));
        }
        for touch in &gesture.touches {
            let nowhere = match touch {
                Touch::Thing(id) => things.spot(*id) == Spot::Away,
                Touch::Spot(spot) => !is_there::<G>(*spot, round.start().seats()),
                Touch::Button(words) => words.is_empty(),
            };
            if nowhere {
                return Some(("nowhere", format!("For {mv:?} one has to touch {touch:?}, and that is not on the table.")));
            }
        }
        let key = |touch: &Touch| {
            use std::hash::{DefaultHasher, Hash, Hasher};
            let mut sum = DefaultHasher::new();
            touch.hash(&mut sum);
            sum.finish()
        };
        let touches = gesture.touches.iter().fold(0u64, |sum, touch| if gesture.any_order { sum.wrapping_add(key(touch)) } else { crate::luck::mix(sum ^ key(touch)) });
        if let Some(other) = known.insert(touches, number) {
            return Some(("clicks", format!("{:?} and {mv:?} are made with the same clicks, so a player can never choose.", round.moves()[other])));
        }
    }
    None
}

fn is_there<G: Game>(spot: Spot, seats: usize) -> bool {
    match spot {
        Spot::Field(field) => field < G::board().len(),
        Spot::Away => false,
        other => other.owner().is_none_or(|seat| seat < seats),
    }
}
/// Something lies where the picture has no place for it.
fn misplaced<G: Game>(round: &Round<G>) -> Option<(&'static str, String)> {
    let things = round.game().things();
    let id = things.ids().find(|id| things.spot(*id) != Spot::Away && !is_there::<G>(things.spot(*id), round.start().seats()))?;
    Some(("misplaced", format!("After {} moves something lies at {:?}. The board has {} fields and the table {} seats.",
        round.count(), things.spot(id), G::board().len(), round.start().seats())))
}
/// What somebody may do tells him something about a card he cannot see.
fn peeks<G: Game>(round: &Round<G>, luck: &mut Luck) -> Option<(&'static str, String)> {
    let seat = round.turn();
    if round.moves().len() < 2 || round.start().players.get(seat).is_none_or(|player| player.who == Who::House) {
        return None;
    }
    let mut other = round.game().clone();
    other.things_mut().guess(seat, luck);
    (other.could_be(seat) && other.moves() != round.moves()).then(|| ("peeks",
        format!("After {} moves {} may do other things when a card it cannot see is another one. So it learns what it should not know. Let `moves` ask only for what the seat sees.", round.count(), seat_name(seat))))
}
/// The list of moves tells what somebody at the table cannot know.
fn tells<G: Game>(before: &G, mv: &G::Move, after: &Round<G>, luck: &mut Luck) -> Option<(&'static str, String)> {
    let said = before.say(mv, after.game(), after.names());
    let other = (0..after.start().seats()).filter(|seat| *seat != before.turn()).find(|seat| {
        let (mut now, mut then) = (after.game().clone(), before.clone());
        now.things_mut().guess(*seat, luck);
        then.things_mut().take_after(now.things());
        then.say(mv, &now, after.names()) != said
    })?;
    Some(("tells", format!("The list of moves says \"{said}\", and {} cannot know that. Everybody reads it: leave out what is hidden.", seat_name(other))))
}

/// How long one waits for this decision when `start` says who plays.
fn waits<G: Game>(round: &Round<G>, start: &Start, pace: &Pace) -> f32 {
    match (round.next(), start.players.get(round.turn()).map(|player| player.who)) {
        (Next::Itself, _) => pace.look,
        // Only a click on the die.
        (_, Some(Who::Person)) if round.moves().len() == 1 => pace.person * 0.3,
        (_, Some(Who::Person)) => pace.person,
        _ => pace.think,
    }
}

fn seat_name(seat: usize) -> String {
    format!("the player at seat {seat}")
}

//! The proof itself: each kind of mistake a writer can make is found and named, and what comes out is one line DEX can read.
extern crate table_core as dex_table;
use table_core::*;

#[path = "games/old_maid.rs"]
mod old_maid;

/// A small honest game with one mistake at a time: four cards each, lay one after the other, the highest sum of what lies
/// before you wins.
#[derive(Clone, Copy, Debug, PartialEq)]
enum Wrong { Nothing, NoShuffle, SameClicks, Nowhere, Beside, Tells, Peeks, OwnChance, Stops, NobodyWins, Stuck, MoreThings }

#[derive(Clone)]
struct Small<const W: u8> { things: Things, turns: Turns<()> }

const ALL: [Wrong; 12] = [Wrong::Nothing, Wrong::NoShuffle, Wrong::SameClicks, Wrong::Nowhere, Wrong::Beside, Wrong::Tells, Wrong::Peeks, Wrong::OwnChance,
    Wrong::Stops, Wrong::NobodyWins, Wrong::Stuck, Wrong::MoreThings];

impl<const W: u8> Small<W> {
    const IS: Wrong = ALL[W as usize];
    fn sum(&self, seat: Seat) -> i32 { self.things.cards(Spot::Front(seat, 0)).iter().map(|card| card.rank as i32).sum() }
}

impl<const W: u8> Game for Small<W> {
    type Move = Id;
    const RULES: &'static [&'static str] = &["Lay down three of your four cards. The highest sum wins."];
    fn board() -> Board { Board::Grid(Grid::new(2, 2)) }
    fn begin(start: &Start, luck: &mut Luck) -> Self {
        let mut things = Things::new();
        things.add_cards(Card::deck(), Spot::Pile(0));
        if Self::IS != Wrong::NoShuffle { things.shuffle(Spot::Pile(0), luck) }
        things.deal_hands(Spot::Pile(0), start.seats(), start.first, 4);
        Small { things, turns: Turns::new(start.seats(), start.first, ()) }
    }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { self.turns.now() }
    fn moves(&self) -> Vec<Id> {
        let mut hand = self.things.at(Spot::Hand(self.turn()));
        let laid = self.things.count(Spot::Front(self.turn(), 0));
        match Self::IS {
            Wrong::Peeks => {
                // Only cards that are higher than one the other player holds.
                let least = self.things.cards(Spot::Hand(self.turns.left_of(self.turn()))).iter().map(|card| card.rank).min().unwrap_or(0);
                let high: Vec<Id> = hand.iter().copied().filter(|id| self.things.card(*id).rank > least).collect();
                if !high.is_empty() { hand = high }
            }
            Wrong::Stuck if laid == 2 => hand.clear(),
            _ => {}
        }
        hand
    }
    fn play(&mut self, mv: &Id, luck: &mut Luck) {
        let me = self.turn();
        let to = if Self::IS == Wrong::Beside && self.things.count(Spot::Front(me, 0)) == 1 { Spot::Field(7) } else { Spot::Front(me, 0) };
        self.things.go(*mv, to);
        match Self::IS {
            Wrong::OwnChance => {
                static COUNT: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(1);
                let mut own = Luck::new(COUNT.fetch_add(1, std::sync::atomic::Ordering::Relaxed));
                self.things.shuffle(Spot::Hand(me), &mut own);
            }
            Wrong::Stops if luck.chance(0.1) => { let none: Vec<u8> = Vec::new(); let _ = none[self.things.count(Spot::Pile(0))]; }
            Wrong::MoreThings => { self.things.add(What::Die(1), Spot::Pile(1)); }
            _ => {}
        }
        self.turns.next(());
    }
    fn end(&self) -> Option<End> {
        let done = (0..self.turns.seats()).all(|seat| self.things.count(Spot::Hand(seat)) == 1);
        let best = (0..self.turns.seats()).map(|seat| self.sum(seat)).max()?;
        let first = if Self::IS == Wrong::NobodyWins { 1 } else { 0 };
        done.then(|| End::won((first..self.turns.seats()).filter(|seat| first == 1 || self.sum(*seat) == best)))
    }
    fn gesture(&self, mv: &Id) -> Gesture {
        match Self::IS {
            Wrong::SameClicks => Gesture::click_spot(Spot::Hand(self.turn())),
            Wrong::Nowhere => Gesture::drag(*mv, Spot::Field(9)),
            _ => Gesture::click(*mv),
        }
    }
    fn say(&self, mv: &Id, _after: &Self, who: &Names) -> String {
        let card = |id: Id| self.things.card(id).name(who.lang);
        match (Self::IS, self.things.at(Spot::Hand(self.turn())).into_iter().find(|id| id != mv)) {
            (Wrong::Tells, Some(kept)) => format!("laid down the {} and kept the {}", card(*mv), card(kept)),
            _ => format!("laid down the {}", card(*mv)),
        }
    }
    fn task(&self, _who: &Names) -> String { "Lay down a card".into() }
    fn worth(&self, seat: Seat) -> f32 { (self.sum(seat) - self.sum(1 - seat.min(1))) as f32 / 40.0 }
}

fn faults<const W: u8>() -> Vec<String> {
    let report = prove::<Small<W>>(&Start::against(&["Pip"]), &Proof { rounds: 300, duels: 60, most_seconds: 0.0, ..Proof::default() });
    println!("{:?}: {report}", ALL[W as usize]);
    report.faults
}

#[test]
fn every_mistake_is_named() {
    assert_eq!(faults::<0>(), Vec::<String>::new());
    let named = |faults: Vec<String>, words: &str| assert!(faults.iter().any(|fault| fault.contains(words)), "\"{words}\" is missing in {faults:?}");
    named(faults::<1>(), "lie the same in every round");
    named(faults::<2>(), "same clicks");
    named(faults::<3>(), "that is not on the table");
    named(faults::<4>(), "something lies at Field(7)");
    named(faults::<5>(), "cannot know that");
    named(faults::<6>(), "learns what it should not know");
    named(faults::<7>(), "All chance has to come from `luck`");
    named(faults::<8>(), "the rules stopped after");
    named(faults::<9>(), "the player at seat 0 has never won");
    named(faults::<10>(), "has no legal move");
    named(faults::<11>(), "Put everything out in `begin`");
    let long = prove::<old_maid::Rules>(&Start::against(&["Pip", "Nell"]), &Proof { rounds: 100, duels: 0, most_minutes: 0.5, ..Proof::default() });
    named(long.faults, "Shorten it");
}

#[test]
fn it_is_quick_and_always_the_same() {
    // Thousands of whole rounds; how fast this PC is just now decides nothing here, only that none of them is left out.
    let proof = Proof { rounds: 5000, duels: 0, most_seconds: 0.0, ..Proof::default() };
    let begin = std::time::Instant::now();
    let start = Start::against(&["Pip", "Nell"]);
    let report = prove::<old_maid::Rules>(&start, &proof);
    println!("5000 rounds in {:.1} seconds", begin.elapsed().as_secs_f32());
    assert_eq!((report.rounds, report.endless), (5000, 0));
    assert!(report == prove::<old_maid::Rules>(&start, &proof), "the same rounds, the same numbers");
    // Somebody has to lose, and it is not always the same one.
    assert!((report.wins.iter().sum::<f32>() - 2.0).abs() < 0.01 && report.wins.iter().all(|wins| *wins > 0.4), "{:?}", report.wins);
}

#[test]
fn one_line_that_can_be_read() {
    let mut report = prove::<Small<0>>(&Start::against(&["Pip"]), &Proof { rounds: 50, duels: 20, ..Proof::default() });
    report.faults = vec!["`say` says \"7\"\nand C:\\x".into()];
    let line = report.json();
    println!("{line}");
    assert!(!line.contains('\n') && line.starts_with("{\"schema\":\"dex-table-proof/1\",\"fine\":false,\"rounds\":50,\"duels\":20,"));
    assert!(line.ends_with("\"solved_in\":null,\"faults\":[\"`say` says \\\"7\\\" and C:\\\\x\"]}"));
}

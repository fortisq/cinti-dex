//! An opponent knows what a player at its seat can know, and nothing more: however the hidden cards really lie, it decides
//! the same.
extern crate table_core as dex_table;
use table_core::*;

#[path = "games/memory.rs"]
mod memory;
#[path = "games/old_maid.rs"]
mod old_maid;
#[path = "games/rummy.rs"]
mod rummy;
#[path = "games/whist.rs"]
mod whist;

/// Plays rounds and asks at many places twice: with the true table, and with one on which everything this seat does not know
/// lies in another way. Says how many places that were.
fn blind<G: Game>(start: Start, rounds: u64, every: usize) -> usize {
    let mut asked = 0;
    for seed in 0..rounds {
        let mut round = Round::<G>::new(start.clone().seed(seed));
        let mut luck = Luck::new(seed + 100);
        while round.end().is_none() {
            if matches!(round.next(), Next::HandOver(_)) { round.ready() }
            if round.moves().len() > 1 && round.count() % every == 0 {
                let (seat, mut other) = (round.turn(), round.game().clone());
                other.things_mut().guess(seat, &mut luck);
                let differs = other.things() != round.game().things();
                assert_eq!(other.moves(), round.moves());
                for strength in Strength::ALL {
                    let answers = [round.game(), &other].map(|game| Thinker::new(game, strength, seed).quick().think());
                    assert_eq!(answers[0], answers[1], "{strength:?} has looked at hidden cards after {} moves", round.count());
                }
                asked += differs as usize;
            }
            round.play(luck.below(round.moves().len()));
        }
    }
    asked
}

#[test]
fn it_never_looks_at_hidden_cards() {
    let three = ["Pip", "Nell", "Jo"];
    assert!(blind::<whist::Rules>(Start::against(&three), 3, 7) > 10);
    assert!(blind::<rummy::Rules>(Start::against(&three[..2]), 3, 9) > 10);
    assert!(blind::<memory::Rules>(Start::against(&three[..1]), 2, 9) > 10);
    assert!(blind::<old_maid::Rules>(Start::against(&three), 4, 5) > 10);
}

/// It would have been easy to win for somebody who looks: two cards, and only one of them brings a point.
#[derive(Clone)]
struct Guess { things: Things, turns: Turns<()>, slow: bool }
impl Game for Guess {
    type Move = Id;
    const RULES: &'static [&'static str] = &["Find the ace."];
    fn begin(start: &Start, luck: &mut Luck) -> Self {
        let mut things = Things::new();
        things.add_cards([Card::new(0, 1), Card::new(0, 2)], Spot::Pile(0));
        things.shuffle(Spot::Pile(0), luck);
        for n in 0..2 {
            if let Some(id) = things.top(Spot::Pile(0)) { things.go_as(id, Spot::Front(0, n), Seen::Nobody) }
        }
        Guess { things, turns: Turns::new(start.seats(), start.first, ()), slow: start.level == "slow" }
    }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { self.turns.now() }
    fn moves(&self) -> Vec<Id> { self.things.ids().collect() }
    fn play(&mut self, mv: &Id, _luck: &mut Luck) {
        if self.slow { std::thread::sleep(std::time::Duration::from_millis(2)) }
        self.things.open(*mv)
    }
    fn end(&self) -> Option<End> {
        let open = self.things.ids().find(|id| self.things.sees(0, *id))?;
        Some(if self.things.card(open).rank == 1 { End::won([self.turn()]) } else { End::lost([self.turn()]) })
    }
    fn gesture(&self, mv: &Id) -> Gesture { Gesture::click(*mv) }
    fn say(&self, _mv: &Id, _after: &Self, _who: &Names) -> String { String::new() }
    fn task(&self, _who: &Names) -> String { String::new() }
}

#[test]
fn where_one_can_only_guess_it_guesses() {
    for strength in Strength::ALL {
        let won = (0..1000).filter(|seed| {
            let mut round = Round::<Guess>::new(Start::against(&["Pip"]).first(1).strength(strength).seed(*seed));
            let mv = round.thinker().quick().think();
            round.play(mv);
            round.end() == Some(End::won([1]))
        }).count();
        assert!((440..560).contains(&won), "{strength:?} finds the ace {won} times in 1000");
    }
}

#[test]
fn a_slow_computer_answers_too() {
    let round = Round::<Guess>::new(Start::against(&["Pip"]).first(1).strength(Strength::Strong).level("slow"));
    let begin = std::time::Instant::now();
    assert!(round.thinker().think() < 2);
    let took = begin.elapsed().as_secs_f32();
    // It would like to think for a minute here. Room for a PC that does a lot of other things just now.
    assert!((2.5..8.0).contains(&took), "{took} seconds");
    let begin = std::time::Instant::now();
    let mut thinker = round.thinker();
    assert!(thinker.step(20).is_none() && thinker.best() < 2);
    assert!(begin.elapsed().as_secs_f32() < 1.0, "a small step stays small");
}

#[test]
fn a_weak_memory_forgets_what_lies_far_back() {
    // Ten cards are turned up and down again, one after the other. Then everybody is asked for one of them.
    let mut things = Things::default();
    things.add_cards((0..20).map(Card::own), Spot::Pile(0));
    things.shuffle(Spot::Pile(0), &mut Luck::new(3));
    let order: Vec<Id> = things.at(Spot::Pile(0));
    for id in &order[..10] {
        things.open(*id);
        things.close(*id);
    }
    assert!(order[..10].iter().all(|id| things.knows(0, *id)) && !things.knows(0, order[15]));
    // Memory itself: whoever remembers more finds more pairs.
    let better = |strong: Strength, weak: Strength| (0..60).map(|number| {
        let mut start = Start::against(&["Pip"]).seed(number / 2);
        for seat in 0..2 { start.players[seat].who = Who::Computer(if seat == number as usize % 2 { strong } else { weak }) }
        let mut round = Round::<memory::Rules>::new(start);
        while round.end().is_none() { let mv = round.thinker().quick().think(); round.play(mv); }
        round.end().map_or(0.5, |end| end.result(number as usize % 2))
    }).sum::<f32>() / 60.0;
    let (middle, strong) = (better(Strength::Middle, Strength::Easy), better(Strength::Strong, Strength::Middle));
    println!("memory: middle against easy {middle:.2}, strong against middle {strong:.2}");
    assert!(middle > 0.6 && strong > 0.6);
}

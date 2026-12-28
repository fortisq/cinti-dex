//! What an attacker found: games in which the opponent saw too much, rounds that good players never end, a puzzle that seemed to have no way.
extern crate table_core as dex_table;
use table_core::*;

#[path = "traps/bag.rs"]
mod bag;
#[path = "traps/choice.rs"]
mod choice;
#[path = "traps/key.rs"]
mod key;
#[path = "traps/naive.rs"]
mod naive;
#[path = "traps/wait.rs"]
mod wait;

fn proof<G: Game>(start: &Start, duels: usize) -> Report {
    let report = prove::<G>(start, &Proof { rounds: 200, duels, most_seconds: 0.0, ..Proof::default() });
    println!("{report}");
    report
}

fn named(report: &Report, words: &str) {
    assert!(report.faults.iter().any(|fault| fault.contains(words)), "\"{words}\" is missing in {:?}", report.faults);
}

#[test]
fn tiles_and_dice_are_as_secret_as_cards() {
    let round = Round::<bag::Rules>::new(Start::against(&["Pip"]).seed(4));
    let things = round.game().things();
    let mine = things.at(Spot::Hand(0));
    assert!(mine.iter().all(|id| things.knows(0, *id) && !things.knows(1, *id) && things.hides(Some(1), *id) && things.hides(None, *id)));
    assert!(things.at(Spot::Pile(0)).iter().all(|id| !things.knows(0, *id) && things.hides(Some(0), *id)));
    let mut under_a_cup = Things::new();
    let die = under_a_cup.add(What::Die(5), Spot::Hand(0));
    under_a_cup.roll(die, &mut Luck::new(2));
    assert!(under_a_cup.knows(0, die) && !under_a_cup.knows(1, die) && under_a_cup.hides(Some(1), die));
    under_a_cup.go(die, Spot::Pile(0));
    assert!(under_a_cup.knows(1, die), "a die in the middle is read by everybody");
}

#[test]
fn an_opponent_decides_the_same_whatever_tiles_are_hidden() {
    let mut asked = 0;
    for seed in 0..8 {
        let mut round = Round::<bag::Rules>::new(Start::against(&["Pip"]).seed(seed));
        let mut luck = Luck::new(seed + 100);
        while round.end().is_none() {
            if round.moves().len() > 1 {
                let mut other = round.game().clone();
                other.things_mut().guess(round.turn(), &mut luck);
                asked += (other.things() != round.game().things()) as usize;
                for strength in Strength::ALL {
                    let answers = [round.game(), &other].map(|game| Thinker::new(game, strength, seed).quick().think());
                    assert_eq!(answers[0], answers[1], "{strength:?} has looked into the hand of the other one");
                }
            }
            round.play(luck.below(round.moves().len()));
        }
    }
    assert!(asked > 20, "{asked}");
}

#[test]
fn what_can_be_nothing_else_hides_nothing() {
    // Nine white men in a hand: an open game stays an open one, and the opponent looks ahead in it.
    let mut things = Things::new();
    let men: Vec<Id> = (0..18).map(|n| things.add_piece(0, n % 2, Spot::Hand((n % 2) as usize))).collect();
    assert!(things.open_to(0) && men.iter().all(|id| !things.hides(None, *id)));
    // A piece that was taken from the board is known, a tile out of the bag that nobody has seen is not.
    let (taken, unseen) = (things.add_piece(1, 0, Spot::Field(3)), things.add_piece(2, 0, Spot::Pile(0)));
    things.go(taken, Spot::Away);
    things.go(unseen, Spot::Away);
    assert!(things.knows(1, taken) && !things.knows(1, unseen) && !things.open_to(0));
}

#[test]
fn a_secret_in_the_struct_is_named() {
    let start = Start::against(&["Pip"]);
    for duels in [0, 40] {
        named(&proof::<naive::Rules>(&start, duels), "the choice stands in a field of the struct");
    }
    // The right way: the same cards for everybody, laid down face down. Nothing has to be shuffled there.
    let clean = proof::<choice::Rules>(&start, 0);
    assert!(clean.fine(), "{:?}", clean.faults);
}

#[test]
fn a_round_that_good_players_never_end_is_named() {
    let report = proof::<wait::Rules>(&Start::against(&["Pip"]), 20);
    assert!(report.endless == 0 && report.endless_duels > 0, "{report:?}");
    named(&report, "had no end after 2000 moves");
    assert!(report.json().contains(&format!("\"endless_duels\":{},", report.endless_duels)));
}

#[test]
fn a_puzzle_whose_key_stands_in_a_field() {
    let report = proof::<key::Rules<false>>(&Start::solo(), 0);
    named(&report, "something that counts stands in a field of the struct");
    // As soon as the game says anywhere that the key is there, the way is found: three to the left, six to the right.
    let report = proof::<key::Rules<true>>(&Start::solo(), 0);
    assert!(report.fine() && report.solved_in == Some(9), "{report:?}");
    let mut round = Round::<key::Rules<true>>::new(Start::solo());
    while round.end().is_none() && round.count() < 20 {
        let hint = round.thinker().think();
        round.play(hint);
    }
    assert_eq!(round.count(), 9, "the hint goes the shortest way");
}

#[test]
fn several_who_win_or_lose() {
    let start = |lang| Start { lang, ..Start::people(&["Ann", "Ben", "Cem"]) };
    let line = |end, lang| {
        let round = Round::<choice::Rules>::new(start(lang));
        round.game().verdict(end, round.start())
    };
    assert_eq!(line(End::lost([0, 1]), Lang::De), "Ann und Ben verlieren");
    assert_eq!(line(End::lost([0, 1]), Lang::En), "Ann and Ben lose");
    assert_eq!((line(End::lost([2]), Lang::De), line(End::won([0, 2]), Lang::De)), ("Cem verliert".into(), "Ann und Cem gewinnen".into()));
}

#[test]
fn a_touch_that_completes_a_move_is_known_before_it_is_made() {
    let mut round = Round::<bag::Rules>::new(Start::against(&["Pip"]).seed(4));
    assert!(round.completes(Touch::Spot(Spot::Pile(0))), "one touch draws a tile");
    let hers = round.game().things().at(Spot::Hand(1))[0];
    assert!(!round.completes(Touch::Thing(hers)) && !round.completes(Touch::Button("Pass")));
    // Asking changes nothing, and what it says comes true for every touch.
    let count = round.count();
    for touch in round.lit() {
        assert!(round.completes(touch) && round.count() == count && round.picked().is_empty());
    }
    assert_eq!(round.touch(Touch::Spot(Spot::Pile(0))), Picked::Played);
    assert!(!round.completes(Touch::Spot(Spot::Pile(0))), "it is the turn of the other one");
}

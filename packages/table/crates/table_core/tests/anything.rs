//! Whatever a hand, a file or a player who gets up may do to a round: nothing stops the program, and no move is played that
//! the rules do not allow.
extern crate table_core as dex_table;
use table_core::*;

#[path = "games/blackjack.rs"]
#[allow(dead_code)]
mod blackjack;
#[path = "games/chess.rs"]
#[allow(dead_code)]
mod chess;
#[path = "games/draughts.rs"]
#[allow(dead_code)]
mod draughts;
#[path = "games/ludo.rs"]
#[allow(dead_code)]
mod ludo;
#[path = "games/memory.rs"]
#[allow(dead_code)]
mod memory;
#[path = "games/old_maid.rs"]
#[allow(dead_code)]
mod old_maid;
#[path = "games/rummy.rs"]
#[allow(dead_code)]
mod rummy;
#[path = "games/whist.rs"]
#[allow(dead_code)]
mod whist;

/// Touches everything there is and everything there is not.
fn any_touch(luck: &mut Luck) -> Touch {
    let words = ["OK", "Lay down", "Stand", "Hit", "10 chips", "Queen", "Knight", "", "Nonsense"];
    let seat = luck.below(10);
    match luck.below(9) {
        0..=2 => Touch::Thing(Id(luck.below(90) as u16)),
        3 => Touch::Spot(Spot::Field(luck.below(80))),
        4 => Touch::Spot(Spot::Pile(luck.below(4))),
        5 => Touch::Spot([Spot::Hand(seat), Spot::Side(seat), Spot::Front(seat, luck.below(4)), Spot::Away][luck.below(4)]),
        6 => Touch::Button(words[luck.below(words.len())]),
        7 => Touch::Thing(Id(u16::MAX)),
        _ => Touch::Spot(Spot::Field(usize::MAX)),
    }
}

fn anything<G: Game>(start: Start, seed: u64) {
    let mut luck = Luck::new(seed);
    let seats = start.seats();
    let mut round = Round::<G>::new(start.seed(seed));
    let things = round.game().things().len();
    for _ in 0..400 {
        let count = round.count();
        match luck.below(24) {
            0..=9 => {
                let touch = any_touch(&mut luck);
                let played = round.touch(touch) == Picked::Played;
                assert_eq!(round.count(), count + played as usize);
            }
            10..=14 => {
                // On to what leads somewhere.
                let lit = round.lit();
                if !lit.is_empty() {
                    let picked = round.touch(lit[luck.below(lit.len())]);
                    assert!(!matches!(picked, Picked::No(_)), "it was lit and did nothing");
                }
            }
            15..=18 => { round.play(luck.below(round.moves().len() + 1)); }
            19 => { round.take_back(); }
            20 => round.let_go(),
            21 => round.ready(),
            22 => {
                let who = [Who::Person, Who::Computer(Strength::Easy), Who::Person][luck.below(3)];
                round.seat(luck.below(seats + 2), who);
            }
            _ => {
                let line = round.save();
                let again = Round::<G>::load(&line).expect("what was saved goes on");
                assert!(again.game().things() == round.game().things(), "{} is not saved whole", std::any::type_name::<G>());
                // With two at the PC nobody knows who opens it, so it asks first.
                assert!(again.next() == round.next() || matches!(again.next(), Next::HandOver(_)), "{}: {:?} and not {:?}", std::any::type_name::<G>(), again.next(), round.next());
                // A line that was cut off or changed is refused.
                let cut = (0..line.len()).filter(|at| line.is_char_boundary(*at)).nth(luck.below(line.chars().count())).unwrap_or(0);
                assert!(Round::<G>::load(&line[..cut]).is_err());
                let other = line.replacen(['1', '2', '3'], "7", 1);
                assert!(other == line || Round::<G>::load(&other).is_err());
            }
        }
        assert_eq!(round.game().things().len(), things);
        let _ = (round.headline(), round.task(), round.eyes(), round.can_take_back(), round.verdict());
        assert!(round.end().is_some() || !round.moves().is_empty());
    }
}

#[test]
fn nothing_stops_a_round() {
    let names = ["Pip", "Nell", "Jo", "Max", "Ida"];
    for seed in 0..12 {
        for others in 1..=5 {
            anything::<old_maid::Rules>(Start::against(&names[..others]), seed);
            anything::<rummy::Rules>(Start::people(&names[..others]), seed);
            anything::<memory::Rules>(Start::against(&names[..others]), seed);
            anything::<blackjack::Rules>(Start::people(&names[..others]).house("the bank"), seed);
        }
        for others in 1..=3 {
            anything::<ludo::Rules>(Start::against(&names[..others]), seed);
        }
        anything::<blackjack::Rules>(Start::solo().house("the bank"), seed);
        anything::<whist::Rules>(Start::against(&names[..3]), seed);
        anything::<chess::Rules>(Start::against(&["Pip"]), seed);
        anything::<chess::Rules>(Start::people(&["Ann", "Ben"]), seed);
        anything::<draughts::Rules>(Start::against(&["Pip"]), seed);
    }
}

/// Nobody, one alone, far too many: strange, but no reason to stop.
#[test]
fn too_few_and_too_many() {
    let names = ["a"; 20];
    for count in [0, 1, 2, 7, 20] {
        for start in [Start::people(&names[..count]), Start::against(&names[..count]), Start::people(&names[..count]).house("the bank").first(99)] {
            assert!(start.seats() <= MOST_SEATS);
            for seed in 0..3 {
                let mut round = Round::<old_maid::Rules>::new(start.clone().seed(seed));
                let mut luck = Luck::new(seed);
                while round.end().is_none() && round.play(luck.below(round.moves().len())) {}
                let _ = (round.headline(), round.verdict(), Round::<old_maid::Rules>::load(&round.save()).is_ok());
            }
        }
    }
}

#[test]
fn empty_places_and_things_that_do_not_exist() {
    let mut luck = Luck::new(1);
    let mut things = Things::new();
    let (none, nowhere) = (Id(7), Spot::Hand(200));
    assert_eq!((things.deal(Spot::Pile(0), Spot::Hand(0), 5), things.top(Spot::Pile(0)), things.count(nowhere)), (0, None, 0));
    things.shuffle(Spot::Pile(0), &mut luck);
    things.deal_hands(Spot::Pile(0), 0, 3, 5);
    things.deal_hands(Spot::Pile(0), 4, 9, 5);
    things.gather(Spot::Side(3), Spot::Pile(1));
    things.go(none, Spot::Field(3));
    things.go_under(none, Spot::Pile(0));
    things.open(none);
    things.change(none, What::Die(3));
    things.forget(99, none);
    things.guess(99, &mut luck);
    assert!(!things.sees(0, none) && !things.knows(99, none) && things.is_empty() && things.spot(none) == Spot::Away && things.piece(usize::MAX).is_none());
    assert!(!things.pay(Spot::Side(0), Spot::Side(1), 5) && things.pay(None, Spot::Side(1), 5) && things.chips(Spot::Side(1)) == 5);
    assert_eq!(things.take_steps().iter().filter(|step| !matches!(step, Step::Shuffle { .. } | Step::Pay { .. })).count(), 0, "what did not happen is not shown");
    // A field far beside every board is a spot like any other, and costs nothing.
    let id = things.add_piece(0, 0, Spot::Field(5));
    things.go(id, Spot::Field(1_000_000));
    assert_eq!((things.top(Spot::Field(1_000_000)), things.top(Spot::Field(5)), things.count(Spot::Field(1_000_000))), (Some(id), None, 1));
    assert_eq!((End::won([0, 99]).result(0), End::lost([99]).result(0), End::won([2]).result(99)), (1.0, 1.0, 0.0));
}

#[test]
fn a_line_from_anywhere_is_refused() {
    let line = Round::<ludo::Rules>::new(Start::against(&["Pip"])).save();
    let mut luck = Luck::new(4);
    for text in ["", "table 1", "\u{1e}", "table 1\u{1e}1\u{1e}", "🂡🂡🂡", &line.repeat(2), &line.replace("table 1", "table 9")] {
        assert!(Round::<ludo::Rules>::load(text).is_err(), "{text}");
    }
    for _ in 0..500 {
        let mut letters: Vec<char> = line.chars().collect();
        let at = luck.below(letters.len());
        letters[at] = char::from(luck.below(128) as u8);
        let text: String = letters.into_iter().collect();
        assert!(text == line || Round::<ludo::Rules>::load(&text).is_err());
    }
    // The same line, but for another game.
    assert!(Round::<old_maid::Rules>::load(&Round::<whist::Rules>::new(Start::against(&["a", "b", "c"])).save()).is_err());
}

#[test]
fn a_player_gets_up_and_the_computer_goes_on() {
    let mut round = Round::<rummy::Rules>::new(Start::people(&["Ann", "Ben"]).seed(6));
    round.ready();
    let number = round.thinker().think();
    round.play(number);
    round.seat(1, Who::Computer(Strength::Middle));
    assert_eq!((round.eyes(), round.names().of(0), round.names().of(1)), (Some(0), "you", "Ben"));
    round.seat(0, Who::Computer(Strength::Middle));
    while round.end().is_none() {
        let mv = round.thinker().think();
        assert!(round.play(mv));
    }
    assert_eq!(round.verdict().map(|line| line.ends_with(" wins")), Some(true));
    assert!(Round::<rummy::Rules>::load(&round.save()).is_ok_and(|again| again.start() == round.start()));
}

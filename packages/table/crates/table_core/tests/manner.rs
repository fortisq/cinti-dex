//! People at the table have a manner (`fancies`): in eights Mia saves her eights and twos, Ben throws his down at once. It
//! shows, and the strong one is still better than the weak one.
extern crate table_core as dex_table;
use table_core::*;

#[path = "games/eights.rs"]
mod eights;
use eights::{Move, Rules};

/// How often seats 1 and 2 play an eight or a two when another card fits too.
fn at_once(strength: Strength) -> [f32; 2] {
    let (mut could, mut did) = ([0.0; 2], [0.0; 2]);
    for seed in 0..60 {
        let mut round = Round::<Rules>::new(Start::against(&["Mia", "Ben"]).strength(strength).seed(seed));
        while round.end().is_none() && round.count() < 400 {
            let (seat, game) = (round.turn(), round.game().clone());
            let special = |mv: &Move| match mv { Move::Eight(..) => true, Move::Lay(id) => game.things().card(*id).rank == 2, _ => false };
            let moves = game.moves();
            let choice = seat > 0 && game.things().count(Spot::Hand(seat)) > 3 && moves.iter().any(special) && moves.iter().any(|mv| matches!(mv, Move::Lay(_)) && !special(mv));
            let mv = round.thinker().quick().think();
            if choice {
                could[seat - 1] += 1.0;
                did[seat - 1] += special(&moves[mv]) as u8 as f32;
            }
            round.play(mv);
        }
    }
    [did[0] / could[0], did[1] / could[1]]
}

#[test]
fn a_manner_shows_and_the_strong_one_gives_in_to_it_less() {
    let [mia, ben] = at_once(Strength::Middle);
    let [mia_strong, ben_strong] = at_once(Strength::Strong);
    println!("middle: Mia {mia:.2}, Ben {ben:.2}; strong: Mia {mia_strong:.2}, Ben {ben_strong:.2}");
    assert!(mia + 0.25 < ben, "Mia saves hers, Ben throws his down: {mia} {ben}");
    assert!(ben_strong - mia_strong < ben - mia, "{mia_strong} {ben_strong}");
}

#[test]
fn eights_for_two_to_five() {
    for names in [&["Mia"][..], &["Mia", "Ben"], &["Mia", "Ben", "Jo"], &["Mia", "Ben", "Jo", "Max"]] {
        let report = prove::<Rules>(&Start::against(names), &Proof { rounds: 200, duels: 200, most_seconds: 0.0, ..Proof::default() });
        println!("{report}");
        assert!(report.fine(), "{report}");
        assert!(report.strong_wins.is_some_and(|wins| wins - 2.0 * report.give_or_take > 0.5), "{report}");
    }
}

#[test]
fn nobody_plays_past_a_win_for_his_manner() {
    // Seat 1 likes to save an eight; with it as the last card the round would be won.
    #[derive(Clone)]
    struct Last { things: Things, turns: Turns<()>, won: Option<Seat> }
    impl Game for Last {
        type Move = bool;
        const RULES: &'static [&'static str] = &["Win or wait."];
        fn begin(start: &Start, _luck: &mut Luck) -> Self { Last { things: Things::new(), turns: Turns::new(start.seats(), 1, ()), won: None } }
        fn things(&self) -> &Things { &self.things }
        fn things_mut(&mut self) -> &mut Things { &mut self.things }
        fn turn(&self) -> Seat { self.turns.now() }
        fn moves(&self) -> Vec<bool> { vec![false, true] }
        fn play(&mut self, mv: &bool, _luck: &mut Luck) { if *mv { self.won = Some(self.turn()) } else { self.turns.next(()) } }
        fn end(&self) -> Option<End> { self.won.map(|seat| End::won([seat])) }
        fn gesture(&self, mv: &bool) -> Gesture { Gesture::button(if *mv { "Win" } else { "Wait" }) }
        fn say(&self, _mv: &bool, _after: &Self, _who: &Names) -> String { "played".into() }
        fn task(&self, _who: &Names) -> String { "Play".into() }
        fn fancies(&self, mv: &bool) -> f32 { if *mv { -1.0 } else { 1.0 } }
    }
    let game = Last::begin(&Start::against(&["Mia"]), &mut Luck::new(1));
    for strength in Strength::ALL {
        assert_eq!(Thinker::new(&game, strength, 3).quick().think(), 1, "{strength:?}");
    }
}

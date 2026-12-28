//! Games with hidden cards or dice: old maid, whist, rummy, blackjack, ludo.
extern crate table_core as dex_table;
use table_core::*;

#[path = "games/blackjack.rs"]
mod blackjack;
#[path = "games/ludo.rs"]
mod ludo;
#[path = "games/old_maid.rs"]
mod old_maid;
#[path = "games/rummy.rs"]
mod rummy;
#[path = "games/whist.rs"]
mod whist;

fn proven<G: Game>(start: Start, proof: Proof) -> Report {
    let report = prove::<G>(&start, &proof);
    println!("{report}{}", report.json());
    assert!(report.fine(), "{report}");
    report
}

#[test]
fn old_maid_for_two_to_six() {
    for names in [&["Pip"][..], &["Pip", "Nell"], &["Pip", "Nell", "Jo"], &["Pip", "Nell", "Jo", "Max"], &["Pip", "Nell", "Jo", "Max", "Ida"]] {
        proven::<old_maid::Rules>(Start::against(names), Proof { rounds: 500, duels: 0, most_minutes: 8.0, ..Proof::default() });
    }
}

#[test]
fn ludo_for_two_to_four() {
    for names in [&["Pip"][..], &["Pip", "Nell"], &["Pip", "Nell", "Jo"]] {
        proven::<ludo::Rules>(Start::against(names), Proof { rounds: 100, duels: 40, ..Proof::default() });
    }
}

#[test]
fn whist() {
    proven::<whist::Rules>(Start::against(&["Pip", "Nell", "Jo"]), Proof { rounds: 100, duels: 40, ..Proof::default() });
}

#[test]
fn rummy_for_two_and_four() {
    for names in [&["Pip"][..], &["Pip", "Nell", "Jo"]] {
        proven::<rummy::Rules>(Start::against(names), Proof { rounds: 100, duels: 40, ..Proof::default() });
    }
}

/// Plays ten deals as the books say and gives what is left of the hundred chips.
fn by_the_book(seed: u64) -> (u32, usize, usize, usize) {
    use blackjack::Move;
    let mut round = Round::<blackjack::Rules>::new(Start::solo().house("the bank").seed(seed));
    let (mut deals, mut naturals, mut busts) = (0, 0, 0);
    while round.end().is_none() {
        let things = round.game().things();
        let ten = |id: &Id| things.card(*id).rank.min(10) as u32;
        let (mine, bank) = (things.at(Spot::Front(0, 0)), things.at(Spot::Front(1, 0)));
        let soft = mine.iter().any(|id| ten(id) == 1);
        let hard: u32 = mine.iter().map(ten).sum();
        let total = if soft && hard < 12 { hard + 10 } else { hard };
        let shows = bank.first().map_or(0, ten);
        let good = |mv: &Move| match mv {
            Move::Bet(chips) => *chips == 10,
            Move::Double => !soft && (total == 11 || total == 10 && (2..10).contains(&shows)),
            Move::Stand => if soft { total > 17 } else { total > 16 || total > 11 && (2..7).contains(&shows) },
            Move::Hit => true,
            _ => false,
        };
        let moves = round.moves().to_vec();
        let mv = if moves.len() == 1 { moves[0] } else { [Move::Bet(10), Move::Double, Move::Stand, Move::Hit].into_iter().find(|mv| moves.contains(mv) && good(mv)).unwrap() };
        round.play_move(&mv);
        let bank = round.game().things().cards(Spot::Front(1, 0));
        if mv == Move::Deal {
            deals += 1;
            let mine = round.game().things().cards(Spot::Front(0, 0));
            naturals += (mine.len() == 2 && mine.iter().any(|card| card.rank == 1) && mine.iter().any(|card| card.rank >= 10)) as usize;
        }
        let sum: u32 = bank.iter().map(|card| card.rank.min(10) as u32).sum();
        busts += (mv == Move::Draw && sum > 21) as usize;
    }
    (round.game().points(0).unwrap_or(0) as u32, deals, naturals, busts)
}

#[test]
fn blackjack_against_the_bank() {
    proven::<blackjack::Rules>(Start::solo().house("the bank"), Proof { rounds: 1000, ..Proof::default() });
    // Against the published numbers: a blackjack comes in 4.83 of 100 deals, and whoever plays by the book loses about one
    // chip in a hundred.
    let all: Vec<_> = (0..4000).map(by_the_book).collect();
    let sum = |part: fn(&(u32, usize, usize, usize)) -> usize| all.iter().map(part).sum::<usize>() as f64;
    let deals = sum(|one| one.1);
    let (naturals, left) = (100.0 * sum(|one| one.2) / deals, sum(|one| one.0 as usize) / 4000.0);
    println!("{naturals:.2} blackjacks in 100 deals, {left:.1} of 100 chips left, the bank went over 21 in {:.1} of 100", 100.0 * sum(|one| one.3) / deals);
    assert!((4.4..5.3).contains(&naturals) && (97.0..101.0).contains(&left));
}

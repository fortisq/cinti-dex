//! The example of USE.md is a real game: it compiles here, and its rules are proven.
extern crate table_core as dex_table;
use table_core::*;

#[path = "games/memory.rs"]
mod memory;
use memory::Rules;

#[test]
fn the_page_shows_this_very_game() {
    let clean = |text: &str| text.replace('\r', "");
    let page = clean(include_str!("../../../USE.md"));
    assert!(page.contains(clean(include_str!("games/memory.rs")).trim()), "USE.md shows another game than tests/games/memory.rs");
}

#[test]
fn its_rules_hold() {
    let report = prove::<Rules>(&Start::against(&["Pip"]), &Proof { most_minutes: 15.0, ..Proof::default() });
    println!("{report}");
    assert!(report.fine(), "{report}");
}

#[test]
fn a_card_one_has_seen_is_remembered_and_not_shown() {
    let mut round = Round::<Rules>::new(Start::people(&["Ann", "Ben"]).seed(2));
    assert_eq!(round.next(), Next::Person(0), "nothing is hidden from one alone, so nobody passes the seat");
    let (one, two) = (round.game().things().top(Spot::Field(0)).unwrap(), round.game().things().top(Spot::Field(9)).unwrap());
    assert!(!round.game().things().sees(0, one));
    assert_eq!(round.touch(Touch::Spot(Spot::Field(0))), Picked::Played, "the field is as good as the card on it");
    assert!(!round.can_take_back(), "what was seen was seen");
    round.touch(Touch::Thing(two));
    assert_eq!(round.next(), Next::Itself);
    round.play(0);
    let things = round.game().things();
    if things.spot(one) == Spot::Field(0) {
        assert!(!things.sees(0, one) && things.knows(0, one) && things.knows(1, one));
    }
}

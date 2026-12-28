//! Everything a round can do, played with the two tiny games.
use table_core::*;

mod games;
use games::*;

fn race(start: Start) -> Round<Race> {
    Round::new(start)
}

#[test]
fn a_click_and_a_drag_become_moves() {
    let mut round = race(Start::against(&["Nell"]).seed(3));
    assert_eq!(round.next(), Next::Person(0));
    assert_eq!(round.headline(), "Your turn");
    assert_eq!(round.task(), "Roll the die or play a card");
    let mine = round.game().things.at(Spot::Hand(0));
    let hers = round.game().things.at(Spot::Hand(1));
    assert!(round.lit().contains(&Touch::Thing(mine[0])));
    assert_eq!(round.touch(Touch::Thing(hers[0])), Picked::No("That card belongs to Nell".into()));
    assert_eq!(round.touch(Touch::Spot(STOCK)), Picked::No("That is not possible now".into()));
    // A card is picked up, put back, and picked up again.
    assert_eq!(round.touch(Touch::Thing(mine[0])), Picked::More);
    assert!(round.lit().contains(&Touch::Spot(OPEN)));
    assert_eq!(round.touch(Touch::Thing(mine[0])), Picked::LetGo);
    assert_eq!(round.touch(Touch::Thing(mine[0])), Picked::More);
    assert_eq!(round.touch(Touch::Spot(OPEN)), Picked::Played);
    assert_eq!(round.game().things.top(OPEN), Some(mine[0]));
    assert!(round.log()[0].text.starts_with("played the "), "{:?}", round.log());
    // The pawn goes by itself, field by field.
    assert_eq!(round.next(), Next::Itself);
    round.take_steps();
    round.play(0);
    let fields = round.game().field(0);
    assert_eq!(round.take_steps().len(), fields);
    assert_eq!(round.next(), Next::Computer(1));
    assert_eq!(round.headline(), "Nell is thinking");
    assert_eq!(round.touch(Touch::Thing(hers[0])), Picked::No("Nell is playing now".into()));
}

#[test]
fn several_things_and_a_button() {
    let mut round = (0..200).map(|seed| race(Start::against(&["Nell"]).seed(seed)))
        .find(|round| round.moves().iter().any(|mv| matches!(mv, Move::Pair(..)))).expect("one of them has a pair");
    let Some(Move::Pair(one, two)) = round.moves().iter().find(|mv| matches!(mv, Move::Pair(..))).cloned() else { unreachable!() };
    assert_eq!(round.touch(Touch::Thing(two)), Picked::More);
    assert!(round.lit().contains(&Touch::Thing(one)) && round.lit().contains(&Touch::Spot(OPEN)));
    assert_eq!(round.touch(Touch::Thing(one)), Picked::Played);
    assert_eq!(round.game().points(0), Some(6));
}

#[test]
fn nobody_sees_the_hand_of_another() {
    let round = race(Start::people(&["Ann", "Ben"]).seed(5));
    let things = &round.game().things;
    let (mine, his) = (things.at(Spot::Hand(0)), things.at(Spot::Hand(1)));
    assert!(things.sees(0, mine[0]) && !things.sees(0, his[0]) && things.secrets(0));
    // What the opponent is given has the same cards of its own and others elsewhere.
    let mut luck = Luck::new(9);
    let mut other = 0;
    for _ in 0..50 {
        let mut guess = things.clone();
        guess.guess(0, &mut luck);
        assert_eq!(guess.cards(Spot::Hand(0)), things.cards(Spot::Hand(0)));
        other += (guess.cards(Spot::Hand(1)) != things.cards(Spot::Hand(1))) as u32;
    }
    assert!(other > 40);
}

#[test]
fn two_people_pass_the_seat() {
    let mut round = race(Start::people(&["Ann", "Ben"]).seed(5));
    assert_eq!((round.next(), round.eyes()), (Next::HandOver(0), None));
    assert_eq!(round.headline(), "Ann, it is your turn. Nobody else looks");
    round.ready();
    assert_eq!((round.next(), round.eyes()), (Next::Person(0), Some(0)));
    round.play_move(&Move::Roll);
    round.play_move(&Move::Go);
    assert_eq!((round.next(), round.eyes()), (Next::HandOver(1), None));
    // Nothing to hide, nothing to pass.
    let open = Round::<Path>::new(Start::people(&["Ann", "Ben"]).level("o..............x"));
    assert_eq!((open.next(), open.eyes()), (Next::Person(0), Some(0)));
}

#[test]
fn taking_back_is_fair() {
    let mut round = race(Start::against(&["Nell"]).seed(3));
    assert!(!round.can_take_back());
    round.play_move(&Move::Roll);
    assert!(!round.take_back(), "a die that was rolled stays rolled");
    let mut round = race(Start::against(&["Nell"]).seed(3));
    let before = round.game().things.clone();
    let card = before.at(Spot::Hand(0))[0];
    round.play_move(&Move::Lay(card));
    round.play_move(&Move::Go);
    assert!(round.take_back());
    assert!(round.game().things == before && round.log().is_empty() && round.next() == Next::Person(0));
}

#[test]
fn a_round_is_saved_as_a_line() {
    let mut round = race(Start::against(&["Nell", "Jo"]).strength(Strength::Strong).seed(8));
    for _ in 0..7 {
        let mv = round.thinker().think();
        round.play(mv);
    }
    let again = Round::<Race>::load(&round.save()).expect("it goes on");
    assert!(again.game().things == round.game().things && again.log() == round.log() && again.start() == round.start());
    assert_eq!(again.next(), round.next());
    assert!(Round::<Race>::load("table 1").is_err());
    assert!(Round::<Race>::load(&round.save().replace("table 1", "table 0")).is_err());
}

#[test]
fn the_picture_follows_the_steps() {
    let mut round = race(Start::against(&["Nell"]).seed(4));
    let mut picture = Things::default();
    let pace = Pace::default();
    let dealt = round.take_steps();
    assert!(dealt.iter().any(|step| matches!(step, Step::Shuffle { .. })) && pace.all(&dealt) > 0.5);
    dealt.iter().for_each(|step| picture.follow(step));
    assert!(picture == round.game().things);
    while round.end().is_none() {
        let mv = round.thinker().think();
        round.play(mv);
        round.take_steps().iter().for_each(|step| picture.follow(step));
        assert!(picture == round.game().things);
    }
    let last = round.verdict().unwrap_or_default();
    // Whoever has lost reads who has won.
    assert_eq!(last == "You win", round.end() == Some(End::won([0])), "{last}");
    assert!(last == "You win" || last.ends_with(" wins") && !last.starts_with("You"), "{last}");
}

#[test]
fn the_rules_are_proven() {
    let report = prove::<Race>(&Start::against(&["Nell"]), &Proof { rounds: 300, duels: 2400, most_seconds: 0.0, ..Proof::default() });
    println!("{report}{}", report.json());
    assert!(report.fine(), "{report}");
    assert!(report.moves[0] > 2 && report.strong_wins.is_some_and(|wins| wins - 2.0 * report.give_or_take > 0.5), "the strong one is surely better");
}

/// The same race without an end is found out.
#[derive(Clone)]
struct Endless(Race);
impl Game for Endless {
    type Move = Move;
    const RULES: &'static [&'static str] = &[];
    fn begin(start: &Start, luck: &mut Luck) -> Self { Endless(Race::begin(start, luck)) }
    fn things(&self) -> &Things { &self.0.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.0.things }
    fn turn(&self) -> Seat { self.0.turn() }
    fn moves(&self) -> Vec<Move> { vec![Move::Roll, Move::Go] }
    fn play(&mut self, _mv: &Move, luck: &mut Luck) { self.0.things.roll(self.0.die, luck); }
    fn end(&self) -> Option<End> { None }
    fn gesture(&self, _mv: &Move) -> Gesture { Gesture::click(self.0.die) }
    fn say(&self, _mv: &Move, _after: &Self, _who: &Names) -> String { "rolls".into() }
    fn task(&self, _who: &Names) -> String { String::new() }
}

#[test]
fn a_round_without_an_end_is_a_fault() {
    let report = prove::<Endless>(&Start::against(&["Nell"]), &Proof { rounds: 5, duels: 0, most_moves: 100, ..Proof::default() });
    assert_eq!(report.endless, 5);
    assert!(report.faults.iter().any(|fault| fault.contains("limit")) && report.faults.iter().any(|fault| fault.contains("same clicks")), "{report}");
}

#[test]
fn a_puzzle_is_solved_or_not() {
    let start = Start::solo().level("o...#...#......x");
    let way = solve::<Path>(&start, 10_000).expect("there is a way");
    let mut round = Round::<Path>::new(start);
    way.iter().for_each(|number| assert!(round.play(*number)));
    assert_eq!((round.end(), round.verdict()), (Some(End::won([0])), Some("You win".into())));
    assert_eq!(round.log().len(), way.len());
    assert!(round.take_back(), "a puzzle may always be taken back");
    assert_eq!(solve::<Path>(&Start::solo().level("o#..##.........x"), 10_000), None);
    // A hint, and the test player, go the shortest way too; and the proof knows how long it is.
    let start = Start::solo().level("o...#...#......x");
    let mut round = Round::<Path>::new(start.clone());
    while round.end().is_none() {
        let mv = round.thinker().think();
        round.play(mv);
    }
    assert_eq!(round.count(), way.len());
    let report = prove::<Path>(&start, &Proof::default());
    assert!(report.fine() && report.solved_in == Some(way.len()), "{report}");
    let report = prove::<Path>(&start.level("o#..##.........x"), &Proof::default());
    assert!(report.faults.iter().any(|fault| fault.contains("No way to win")), "{report}");
}

#[test]
fn boards_cards_words() {
    let chess = Grid::new(8, 8);
    assert_eq!((chess.name(28), chess.step(7, 1, 0), chess.ray(0, 1, 1).count()), ("e4".into(), None, 7));
    assert_eq!((Path::board().len(), Path::board().size(), Path::paint(0)), (16, [4.0, 4.0], Paint::Dark));
    assert_eq!((Race::board().len(), Race::paint(TRACK - 1)), (TRACK, Paint::Dark));
    assert_eq!(Card::new(Card::HEARTS, 12).name(Lang::En), "Queen of Hearts");
    assert_eq!(Card::new(Card::HEARTS, 12).name(Lang::De), "Herz Dame");
    assert_eq!((Card::deck().len(), Card::short_deck().len()), (52, 32));
    assert_eq!(word("your_turn", Lang::De), "Du bist dran");
    let house = Start::against(&["Pip"]).house("the bank").lang(Lang::De).first(4).take_back(TakeBack::Never);
    assert_eq!((Start::solo().take_back, Start::solo().house("the bank").take_back), (TakeBack::Free, TakeBack::Fair));
    assert_eq!((house.seats(), house.first, house.players[2].who, house.names().of(0)), (3, 1, Who::House, "du"));
}

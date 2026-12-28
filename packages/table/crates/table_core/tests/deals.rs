//! Several deals to so many points are one round: highest card, three cards each, dealt anew until somebody has five points.
use table_core::*;

const POINTS: i32 = 5;

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Part {
    Play,
    Counted,
}

#[derive(Clone, Debug, PartialEq)]
pub enum Move {
    Card(Id),
    Take(Seat),
    Next,
}

#[derive(Clone)]
pub struct Highest {
    things: Things,
    turns: Turns<Part>,
    first: Seat,
    points: Vec<i32>,
}

impl Highest {
    fn lies(&self, seat: Seat) -> Option<Id> {
        self.things.top(Spot::Front(seat, 0))
    }
    fn deal(&mut self, luck: &mut Luck) {
        self.things.shuffle(Spot::Pile(0), luck);
        self.things.deal_hands(Spot::Pile(0), self.points.len(), self.first, 3);
    }
}

impl Game for Highest {
    type Move = Move;
    const RULES: &'static [&'static str] = &["Three cards each.", "The highest card takes a point.", "Whoever has five points first wins."];
    fn begin(start: &Start, luck: &mut Luck) -> Self {
        let mut things = Things::new();
        things.add_cards(Card::deck(), Spot::Pile(0));
        let mut game = Highest { things, turns: Turns::new(start.seats(), start.first, Part::Play), first: start.first, points: vec![0; start.seats()] };
        game.deal(luck);
        game
    }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { self.turns.now() }
    fn moves(&self) -> Vec<Move> {
        if self.turns.is(Part::Counted) {
            return vec![Move::Next];
        }
        let all: Vec<(Seat, Id)> = (0..self.points.len()).filter_map(|seat| Some((seat, self.lies(seat)?))).collect();
        if all.len() == self.points.len() {
            let best = all.iter().max_by_key(|one| { let card = self.things.card(one.1); (card.rank, card.suit) }).map_or(0, |one| one.0);
            return vec![Move::Take(best)];
        }
        self.things.at(Spot::Hand(self.turn())).into_iter().map(Move::Card).collect()
    }
    fn play(&mut self, mv: &Move, luck: &mut Luck) {
        match mv {
            Move::Card(id) => {
                let me = self.turn();
                self.things.go(*id, Spot::Front(me, 0));
                self.turns.next(Part::Play);
            }
            Move::Take(best) => {
                for seat in 0..self.points.len() {
                    self.things.gather(Spot::Front(seat, 0), Spot::Side(*best));
                }
                self.points[*best] += 1;
                self.first = *best;
                let more = self.things.count(Spot::Hand(*best)) > 0;
                // The one who sits at the PC says when it goes on.
                if more { self.turns.give(*best, Part::Play) } else { self.turns.give(0, Part::Counted) }
            }
            Move::Next => {
                for seat in 0..self.points.len() {
                    self.things.gather(Spot::Side(seat), Spot::Pile(0));
                }
                self.deal(luck);
                self.turns.give(self.first, Part::Play);
            }
        }
    }
    fn end(&self) -> Option<End> {
        let best = (0..self.points.len()).max_by_key(|seat| self.points[*seat])?;
        (self.points[best] >= POINTS).then(|| End::won([best]))
    }
    fn gesture(&self, mv: &Move) -> Gesture {
        match mv {
            Move::Card(id) => Gesture::click(*id),
            Move::Take(_) => Gesture::by_itself(),
            Move::Next => Gesture::button("Next deal"),
        }
    }
    fn say(&self, mv: &Move, _after: &Self, _who: &Names) -> String {
        match mv {
            Move::Card(_) => "played a card".into(),
            Move::Take(_) => "took it".into(),
            Move::Next => "dealt again".into(),
        }
    }
    fn task(&self, _who: &Names) -> String { "Play a card".into() }
    fn points(&self, seat: Seat) -> Option<i32> { Some(self.points[seat]) }
    fn worth(&self, seat: Seat) -> f32 {
        let others = (0..self.points.len()).filter(|one| *one != seat).map(|one| self.points[one]).max().unwrap_or(0);
        (self.points[seat] - others) as f32 / POINTS as f32
    }
}

#[test]
fn several_deals_are_one_round() {
    let start = Start::against(&["Mia", "Ben"]).seed(4);
    let mut game = Highest::begin(&start, &mut Luck::new(4));
    let mut luck = Luck::new(4);
    let mut deals = 1;
    for _ in 0..400 {
        if game.end().is_some() { break; }
        let mv = game.moves()[0].clone();
        game.play(&mv, &mut luck);
        if mv == Move::Next {
            deals += 1;
            // Nobody remembers from the last deal where a card lies now.
            for id in game.things.at(Spot::Hand(1)) {
                assert!(!game.things.knows(0, id), "seat 0 knows a card of the new hand of seat 1");
            }
            assert_eq!((0..3).map(|seat| game.things.count(Spot::Hand(seat))).collect::<Vec<_>>(), [3, 3, 3]);
        }
    }
    assert!(game.end().is_some() && deals > 1, "{deals} deals");
}

#[test]
fn it_is_fair_ends_and_the_hidden_hands_stay_hidden() {
    let report = prove::<Highest>(&Start::against(&["Mia", "Ben"]), &Proof { rounds: 60, most_minutes: 10.0, ..Proof::default() });
    assert!(report.fine(), "{report}");
}

#[test]
fn whoever_begins_changes_from_round_to_round_but_never_to_the_dealer_of_the_casino() {
    let two = Start::against(&["Pip"]).in_turn();
    assert_eq!((0..4).map(|rounds| two.clone().after(rounds).first).collect::<Vec<_>>(), [0, 1, 0, 1]);
    assert_eq!(Start::against(&["Pip"]).after(3).first, 0, "only where the game wants it");
    let casino = Start::against(&["Pip"]).house("the bank").in_turn();
    assert!((0..6).all(|rounds| casino.clone().after(rounds).first < 2));
}

#[test]
fn a_second_person_takes_the_seat_of_the_first_opponent() {
    let pair = Start::against(&["Mia", "Ben"]).for_two();
    assert_eq!((pair.persons(), pair.players[2].name.as_str()), (2, "Ben"));
    assert_eq!((pair.names().of(0).to_string(), pair.names().of(1).to_string()), ("Player 1".into(), "Player 2".into()));
    assert_eq!(pair.clone().for_two(), pair, "already two");
    assert_eq!(Start::solo().for_two().persons(), 1, "nobody else has a chair");
}

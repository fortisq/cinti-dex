//! Whist: two against two with all 52 cards. The last card dealt says which suit is trump. Follow suit if you can; the
//! highest card takes the trick, and a trump beats every other suit.
use dex_table::*;

#[derive(Clone, Copy, Debug, PartialEq)]
enum Part { Play, Sweep }

#[derive(Clone, Debug, PartialEq)]
pub enum Move { Play(Id), Sweep }

#[derive(Clone)]
pub struct Rules {
    things: Things,
    turns: Turns<Part>,
    leads: Seat,
    trump: u8,
    /// Who did not follow a suit has none of it: everybody at the table has seen that.
    lacks: [[bool; 4]; 4],
    tricks: [i32; 2],
}

/// The ace is the highest.
fn high(card: Card) -> u8 { if card.rank == 1 { 14 } else { card.rank } }

impl Rules {
    fn played(&self, seat: Seat) -> Option<Card> { self.things.top(Spot::Front(seat, 0)).map(|id| self.things.card(id)) }
    fn suit(&self) -> Option<u8> { self.played(self.leads).map(|card| card.suit) }
    fn winner(&self) -> Seat {
        let strong = |seat: &Seat| self.played(*seat).map(|card| (card.suit == self.trump, Some(card.suit) == self.suit(), high(card)));
        (0..4).max_by_key(strong).unwrap_or(0)
    }
}

impl Game for Rules {
    type Move = Move;
    const RULES: &'static [&'static str] = &["You and the player across the table play together.", "Play a card of the suit that was led. If you have none, play any card.",
        "The highest card of that suit takes the trick, and a trump beats them all.", "The pair with more than six tricks wins."];

    fn begin(start: &Start, luck: &mut Luck) -> Self {
        let mut things = Things::new();
        things.add_cards(Card::deck(), Spot::Pile(0));
        things.shuffle(Spot::Pile(0), luck);
        let last = things.at(Spot::Pile(0))[0];
        things.open(last);
        let trump = things.card(last).suit;
        things.deal_hands(Spot::Pile(0), 4, start.first, 13);
        Rules { things, turns: Turns::new(4, start.first, Part::Play), leads: start.first % 4, trump, lacks: [[false; 4]; 4], tricks: [0; 2] }
    }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { self.turns.now() }

    fn moves(&self) -> Vec<Move> {
        if self.turns.is(Part::Sweep) { return vec![Move::Sweep] }
        let hand = self.things.at(Spot::Hand(self.turn()));
        let follows = |id: &Id| Some(self.things.card(*id).suit) == self.suit();
        let must = hand.iter().any(follows);
        hand.into_iter().filter(|id| !must || follows(id)).map(Move::Play).collect()
    }
    fn play(&mut self, mv: &Move, _luck: &mut Luck) {
        let me = self.turn();
        match mv {
            Move::Play(id) => {
                if let Some(suit) = self.suit().filter(|suit| *suit != self.things.card(*id).suit) { self.lacks[me][suit as usize] = true }
                self.things.go(*id, Spot::Front(me, 0));
                if self.turns.left_of(me) == self.leads { self.turns.go(Part::Sweep) } else { self.turns.next(Part::Play) }
            }
            Move::Sweep => {
                let winner = self.winner();
                // Face down, as at a real table: whoever wants to know what is gone has to remember it.
                for seat in 0..4 {
                    for id in self.things.at(Spot::Front(seat, 0)) { self.things.go_as(id, Spot::Side(winner), Seen::Nobody) }
                }
                self.tricks[winner % 2] += 1;
                self.leads = winner;
                self.turns.give(winner, Part::Play);
            }
        }
    }
    fn end(&self) -> Option<End> {
        (self.tricks[0] + self.tricks[1] == 13).then(|| if self.tricks[0] > self.tricks[1] { End::won([0, 2]) } else { End::won([1, 3]) })
    }
    fn gesture(&self, mv: &Move) -> Gesture {
        if let Move::Play(id) = mv { Gesture::click(*id) } else { Gesture::by_itself() }
    }
    fn say(&self, mv: &Move, _after: &Self, who: &Names) -> String {
        match mv {
            Move::Play(id) => format!("played the {}", self.things.card(*id).name(who.lang)),
            Move::Sweep => String::new(),
        }
    }
    fn task(&self, _who: &Names) -> String {
        self.suit().map_or("Lead any card".into(), |suit| format!("Play {} if you can. {} are trump", Card::suit_name(suit, Lang::En), Card::suit_name(self.trump, Lang::En)))
    }
    fn why_not(&self, seat: Seat, touch: Touch, _who: &Names) -> Option<String> {
        let Touch::Thing(id) = touch else { return None };
        (self.things.spot(id) == Spot::Hand(seat)).then(|| format!("You must follow {}", self.suit().map_or("", |suit| Card::suit_name(suit, Lang::En))))
    }
    fn points(&self, seat: Seat) -> Option<i32> { Some(self.tricks[seat % 2]) }
    fn worth(&self, seat: Seat) -> f32 { (self.tricks[seat % 2] - self.tricks[1 - seat % 2]) as f32 / 13.0 }
    fn could_be(&self, _seat: Seat) -> bool {
        (0..4).all(|seat| self.things.cards(Spot::Hand(seat)).iter().all(|card| !self.lacks[seat][card.suit as usize % 4]))
    }
}

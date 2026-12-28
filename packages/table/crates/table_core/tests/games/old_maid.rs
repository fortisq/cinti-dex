//! Old maid with a joker, for two to six: pairs are laid down, everybody draws from the right, and whoever is left with the
//! joker has lost. Only luck decides, so its proof has `duels: 0`.
use dex_table::*;

/// Pairs for each player: with more of them a round gets long, and nobody has more to decide.
const PAIRS: usize = 4;

#[derive(Clone, Copy, Debug, PartialEq)]
enum Part { First, Draw, Pair }

#[derive(Clone, Debug, PartialEq)]
pub enum Move { Pairs, Draw(Id) }

#[derive(Clone)]
pub struct Rules { things: Things, turns: Turns<Part>, begun: usize }

impl Rules {
    fn plays(&self, seat: Seat) -> bool { self.things.count(Spot::Hand(seat)) > 0 }
    /// The next one on the right who still has cards.
    fn neighbour(&self) -> Seat {
        let mut seat = self.turns.right_of(self.turn());
        while !self.plays(seat) && seat != self.turn() { seat = self.turns.right_of(seat) }
        seat
    }
    fn pairs(&self, seat: Seat) -> Vec<(Id, Id)> {
        let (hand, mut pairs) = (self.things.at(Spot::Hand(seat)), Vec::<(Id, Id)>::new());
        for (n, one) in hand.iter().enumerate() {
            let used = |id: &Id| pairs.iter().any(|pair| pair.0 == *id || pair.1 == *id);
            if used(one) { continue }
            if let Some(two) = hand[n + 1..].iter().find(|two| !used(two) && self.things.card(**two).rank == self.things.card(*one).rank) {
                pairs.push((*one, *two));
            }
        }
        pairs
    }
}

impl Game for Rules {
    type Move = Move;
    const RULES: &'static [&'static str] = &["Two equal cards are a pair, and you lay them down.", "Draw a card from the player on your right.",
        "Nobody can lay down the joker. Whoever has it at the end has lost."];

    fn begin(start: &Start, luck: &mut Luck) -> Self {
        let mut things = Things::new();
        let pairs = (start.seats() * PAIRS).min(13) as u8;
        things.add_cards(Card::deck().into_iter().filter(|card| card.rank <= pairs && matches!(card.suit, Card::HEARTS | Card::SPADES)), Spot::Pile(0));
        things.add(What::Card(Card::JOKER), Spot::Pile(0));
        things.shuffle(Spot::Pile(0), luck);
        for n in 0..things.len() { things.deal(Spot::Pile(0), Spot::Hand((start.first + n) % start.seats()), 1); }
        Rules { things, turns: Turns::new(start.seats(), start.first, Part::First), begun: 0 }
    }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { self.turns.now() }

    fn moves(&self) -> Vec<Move> {
        if !self.turns.is(Part::Draw) { return vec![Move::Pairs] }
        self.things.at(Spot::Hand(self.neighbour())).into_iter().map(Move::Draw).collect()
    }
    fn play(&mut self, mv: &Move, luck: &mut Luck) {
        let me = self.turn();
        match mv {
            Move::Draw(id) => {
                self.things.go(*id, Spot::Hand(me));
                self.turns.go(Part::Pair);
            }
            Move::Pairs => {
                for (one, two) in self.pairs(me) {
                    for id in [one, two] { self.things.go(id, Spot::Side(me)) }
                }
                self.things.shuffle(Spot::Hand(me), luck); // so that nobody remembers where the joker is
                self.begun += 1;
                let part = if self.begun < self.turns.seats() { Part::First } else { Part::Draw };
                let out: Vec<bool> = (0..self.turns.seats()).map(|seat| part == Part::Draw && !self.plays(seat)).collect();
                self.turns.next_of(part, |seat| !out[seat]);
            }
        }
    }
    fn end(&self) -> Option<End> {
        let mut left = (0..self.turns.seats()).filter(|seat| self.plays(*seat));
        let last = left.next()?;
        (self.turns.is(Part::Draw) && left.next().is_none()).then(|| End::lost([last]))
    }
    fn gesture(&self, mv: &Move) -> Gesture {
        if let Move::Draw(id) = mv { Gesture::click(*id) } else { Gesture::by_itself() }
    }
    fn say(&self, mv: &Move, _after: &Self, who: &Names) -> String {
        match (mv, self.pairs(self.turn()).len()) {
            (Move::Draw(_), _) => format!("drew a card from {}", who.of(self.neighbour())),
            (_, 0) => String::new(),
            (_, 1) => "laid down a pair".into(),
            (_, pairs) => format!("laid down {pairs} pairs"),
        }
    }
    fn task(&self, who: &Names) -> String { format!("Draw a card from {}", who.of(self.neighbour())) }
    fn why_not(&self, _seat: Seat, _touch: Touch, who: &Names) -> Option<String> { Some(self.task(who)) }
    fn points(&self, seat: Seat) -> Option<i32> { Some(self.things.count(Spot::Side(seat)) as i32 / 2) }
}

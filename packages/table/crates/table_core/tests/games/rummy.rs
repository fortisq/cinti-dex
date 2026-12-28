//! Rummy for two to six, seven cards each: draw one, lay down sets of three or more, add to sets that lie there, discard one.
use dex_table::*;

const STOCK: Spot = Spot::Pile(0);
const OPEN: Spot = Spot::Pile(1);

#[derive(Clone, Copy, Debug, PartialEq)]
enum Part { Draw, Lay }

#[derive(Clone, Debug, PartialEq)]
pub enum Move { Stock, Open, Mix, Set(Vec<Id>), Add(Id, Spot), Discard(Id) }

#[derive(Clone)]
pub struct Rules { things: Things, turns: Turns<Part>, sets: usize, /** Taken from the open pile just now. */ took: Option<Id> }

/// Three or four of a kind, or three and more of one suit in a row.
fn is_set(cards: &[Card]) -> bool {
    let mut ranks: Vec<u8> = cards.iter().map(|card| card.rank).collect();
    ranks.sort_unstable();
    let row = cards.iter().all(|card| card.suit == cards[0].suit) && ranks.windows(2).all(|two| two[1] == two[0] + 1);
    cards.len() >= 3 && (row || ranks[0] == ranks[ranks.len() - 1])
}

impl Rules {
    fn left(&self, seat: Seat) -> i32 { self.things.cards(Spot::Hand(seat)).iter().map(|card| card.rank.min(10) as i32).sum() }
    fn sets_in(&self, hand: &[Id]) -> Vec<Vec<Id>> {
        let card = |id: &Id| self.things.card(*id);
        let mut found = Vec::new();
        for rank in 1..=13 {
            let same: Vec<Id> = hand.iter().copied().filter(|id| card(id).rank == rank).collect();
            if same.len() == 4 { found.extend((0..4).map(|n| same.iter().copied().filter(|id| *id != same[n]).collect::<Vec<_>>())) }
            if same.len() >= 3 { found.push(same) }
        }
        for suit in 0..4 {
            let mut row: Vec<Id> = hand.iter().copied().filter(|id| card(id).suit == suit).collect();
            row.sort_by_key(|id| card(id).rank);
            for from in 0..row.len() {
                for to in from + 3..=row.len() {
                    if card(&row[to - 1]).rank as usize == card(&row[from]).rank as usize + to - from - 1 { found.push(row[from..to].to_vec()) }
                }
            }
        }
        found
    }
}

impl Game for Rules {
    type Move = Move;
    const RULES: &'static [&'static str] = &["Draw a card from the stock or the open pile.", "Lay down three or more of a kind, or three or more of one suit in a row.",
        "You may add cards to every set on the table.", "End your turn with a card on the open pile. Whoever has no cards left wins."];

    fn begin(start: &Start, luck: &mut Luck) -> Self {
        let mut things = Things::new();
        things.add_cards(Card::deck(), STOCK);
        things.shuffle(STOCK, luck);
        things.deal_hands(STOCK, start.seats(), start.first, if start.seats() > 4 { 6 } else { 7 });
        things.deal(STOCK, OPEN, 1);
        Rules { things, turns: Turns::new(start.seats(), start.first, Part::Draw), sets: 0, took: None }
    }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { self.turns.now() }

    fn moves(&self) -> Vec<Move> {
        if self.turns.is(Part::Draw) {
            if self.things.count(STOCK) == 0 { return vec![Move::Mix] }
            return if self.things.count(OPEN) > 0 { vec![Move::Stock, Move::Open] } else { vec![Move::Stock] };
        }
        let hand = self.things.at(Spot::Hand(self.turn()));
        let mut moves: Vec<Move> = self.sets_in(&hand).into_iter().map(Move::Set).collect();
        for spot in (0..self.sets).flat_map(|n| (0..self.turns.seats()).map(move |seat| Spot::Front(seat, n))) {
            let cards = self.things.cards(spot);
            if cards.is_empty() { continue }
            moves.extend(hand.iter().filter(|id| is_set(&[&cards[..], &[self.things.card(**id)]].concat())).map(|id| Move::Add(*id, spot)));
        }
        moves.extend(hand.iter().filter(|id| Some(**id) != self.took || hand.len() == 1).map(|id| Move::Discard(*id)));
        moves
    }
    fn play(&mut self, mv: &Move, luck: &mut Luck) {
        let me = self.turn();
        match mv {
            Move::Stock => { self.things.deal(STOCK, Spot::Hand(me), 1); self.turns.go(Part::Lay) }
            Move::Open => {
                self.took = self.things.top(OPEN);
                self.things.deal(OPEN, Spot::Hand(me), 1);
                self.turns.go(Part::Lay);
            }
            Move::Mix => {
                let top = self.things.top(OPEN);
                self.things.gather(OPEN, STOCK);
                if let Some(id) = top { self.things.go(id, OPEN) }
                self.things.shuffle(STOCK, luck);
                if self.things.count(STOCK) == 0 { self.turns.go(Part::Lay) } // nothing left to draw: only lay down
            }
            Move::Set(ids) => {
                for id in ids { self.things.go(*id, Spot::Front(me, self.sets)) }
                self.sets += 1;
            }
            Move::Add(id, spot) => self.things.go(*id, *spot),
            Move::Discard(id) => {
                self.things.go(*id, OPEN);
                self.took = None;
                self.turns.next(Part::Draw);
            }
        }
    }
    fn end(&self) -> Option<End> {
        let left: Vec<i32> = (0..self.turns.seats()).map(|seat| self.left(seat)).collect();
        let least = left.iter().copied().min()?;
        // Whoever is out wins; after so many turns whoever holds the least.
        (least == 0 || self.turns.passed as usize >= 25 * left.len()).then(|| End::won((0..left.len()).filter(|seat| left[*seat] == least)))
    }
    fn gesture(&self, mv: &Move) -> Gesture {
        match mv {
            Move::Stock => Gesture::click_spot(STOCK),
            Move::Open => Gesture::click_spot(OPEN),
            Move::Mix => Gesture::by_itself(),
            Move::Set(ids) => Gesture::several(ids, "Lay down"),
            Move::Add(id, spot) => Gesture::drag(*id, *spot),
            Move::Discard(id) => Gesture::drag(*id, OPEN),
        }
    }
    fn say(&self, mv: &Move, _after: &Self, who: &Names) -> String {
        let name = |id: &Id| self.things.card(*id).name(who.lang);
        match mv {
            Move::Stock => "drew a card".into(),
            Move::Open => format!("took the {}", self.things.top(OPEN).map_or(String::new(), |id| name(&id))),
            Move::Mix => "turned the open pile over".into(),
            Move::Set(ids) => format!("laid down {}", ids.iter().map(name).collect::<Vec<_>>().join(", ")),
            Move::Add(id, _) => format!("added the {}", name(id)),
            Move::Discard(id) => format!("discarded the {}", name(id)),
        }
    }
    fn task(&self, _who: &Names) -> String {
        if self.turns.is(Part::Draw) { "Draw a card" } else { "Lay down a set, or drag a card to the open pile" }.into()
    }
    fn points(&self, seat: Seat) -> Option<i32> { Some(self.things.count(Spot::Hand(seat)) as i32) }
    fn worth(&self, seat: Seat) -> f32 {
        // Cards that fit together count half: with one more they can go.
        let heavy = |seat: Seat| -> f32 {
            let cards = self.things.cards(Spot::Hand(seat));
            let fits = |one: &Card, other: &Card| one != other && (one.rank == other.rank || one.suit == other.suit && one.rank.abs_diff(other.rank) < 3);
            cards.iter().map(|card| (4.0 + card.rank.min(10) as f32) * if cards.iter().any(|other| fits(card, other)) { 0.6 } else { 1.0 }).sum()
        };
        let others = (0..self.turns.seats()).filter(|other| *other != seat).map(heavy).fold(100.0, f32::min);
        ((others - heavy(seat)) / 100.0).clamp(-0.98, 0.98)
    }
}

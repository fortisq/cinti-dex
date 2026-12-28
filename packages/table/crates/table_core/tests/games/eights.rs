//! Crazy eights for two to five, five cards each: follow the suit or the number, an eight goes on everything and names a suit,
//! a two makes the next one draw, a queen skips him. Several deals until somebody has 50 points.
use dex_table::*;

const STOCK: Spot = Spot::Pile(0);
const OPEN: Spot = Spot::Pile(1);
const GOAL: i32 = 50;
const SUITS: [&str; 4] = ["Clubs", "Diamonds", "Hearts", "Spades"];
/// The manner of each seat: -1 saves the eights and twos, 1 throws them down at once.
const MANNERS: [f32; 5] = [0.0, -1.0, 1.0, 0.0, 0.0];

#[derive(Clone, Copy, Debug, PartialEq)]
enum Part { Play, Counted }

#[derive(Clone, Debug, PartialEq)]
pub enum Move { Lay(Id), Eight(Id, u8), Draw, Take, Pass, Next }

#[derive(Clone)]
pub struct Rules { things: Things, turns: Turns<Part>, suit: u8, /** Cards that wait behind twos. */ waiting: usize, passes: usize, steps: usize, first: Seat, points: Vec<i32> }

impl Rules {
    fn seats(&self) -> usize { self.points.len() }
    fn cards(&self, seat: Seat) -> usize { self.things.count(Spot::Hand(seat)) as usize }
    fn left(&self, seat: Seat) -> i32 {
        self.things.cards(Spot::Hand(seat)).iter().map(|card| if card.rank == 8 { 20 } else { card.rank.min(10) as i32 }).sum()
    }
    fn fits(&self, id: Id) -> bool {
        let card = self.things.card(id);
        if self.waiting > 0 { return card.rank == 2 }
        card.rank == 8 || card.suit == self.suit || self.things.top(OPEN).is_some_and(|top| self.things.card(top).rank == card.rank)
    }
    fn deal(&mut self, luck: &mut Luck) {
        self.things.shuffle(STOCK, luck);
        self.things.deal_hands(STOCK, self.seats(), self.first, 5);
        self.things.deal(STOCK, OPEN, 1);
        self.suit = self.things.top(OPEN).map_or(0, |id| self.things.card(id).suit);
        (self.waiting, self.passes, self.steps) = (0, 0, 0);
        self.turns.give(self.first, Part::Play);
    }
    fn draw(&mut self, cards: usize, luck: &mut Luck) {
        let me = self.turn();
        for _ in 0..cards {
            if self.things.count(STOCK) == 0 {
                let top = self.things.top(OPEN);
                self.things.gather(OPEN, STOCK);
                if let Some(id) = top { self.things.go(id, OPEN) }
                self.things.shuffle(STOCK, luck);
            }
            self.things.deal(STOCK, Spot::Hand(me), 1);
        }
    }
    /// Whoever is out, or else holds the least, gets what the others hold more.
    fn count(&mut self) {
        let Some(best) = (0..self.seats()).min_by_key(|seat| (self.cards(*seat) > 0, self.left(*seat))) else { return };
        self.points[best] += (0..self.seats()).map(|seat| self.left(seat) - self.left(best)).sum::<i32>();
        (0..self.seats()).flat_map(|seat| self.things.at(Spot::Hand(seat))).collect::<Vec<_>>().into_iter().for_each(|id| self.things.open(id));
        self.turns.give(0, Part::Counted); // the one at the PC says when it goes on
    }
    fn go_on(&mut self, seats: usize) {
        self.steps += 1;
        if self.steps > 150 || self.passes >= self.seats() { return self.count() }
        self.turns.give((self.turn() + seats) % self.seats(), Part::Play);
    }
}

impl Game for Rules {
    type Move = Move;
    const RULES: &'static [&'static str] = &["Play a card of the same suit or the same number, or draw one.", "An eight goes on everything, and you name the suit.",
        "After a two the next one draws two cards or lays a two as well. A queen skips the next one.", "Whoever is out gets points for the cards of the others. 50 points win."];

    fn begin(start: &Start, luck: &mut Luck) -> Self {
        let mut things = Things::new();
        things.add_cards(Card::deck(), STOCK);
        let turns = Turns::new(start.seats(), start.first, Part::Play);
        let mut game = Rules { things, turns, suit: 0, waiting: 0, passes: 0, steps: 0, first: start.first, points: vec![0; start.seats()] };
        game.deal(luck);
        game
    }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { self.turns.now() }

    fn moves(&self) -> Vec<Move> {
        if self.turns.is(Part::Counted) { return if self.end().is_some() { vec![] } else { vec![Move::Next] } }
        let mut moves = Vec::new();
        for id in self.things.at(Spot::Hand(self.turn())).into_iter().filter(|id| self.fits(*id)) {
            if self.things.card(id).rank == 8 { moves.extend((0..4).map(|suit| Move::Eight(id, suit))) } else { moves.push(Move::Lay(id)) }
        }
        let more = self.things.count(STOCK) + self.things.count(OPEN) > 1;
        moves.push(if self.waiting > 0 { Move::Take } else if more { Move::Draw } else { Move::Pass });
        moves
    }
    fn play(&mut self, mv: &Move, luck: &mut Luck) {
        let me = self.turn();
        self.passes = if *mv == Move::Pass { self.passes + 1 } else { 0 };
        match mv {
            Move::Lay(id) | Move::Eight(id, _) => {
                let card = self.things.card(*id);
                self.things.go(*id, OPEN);
                self.suit = if let Move::Eight(_, suit) = mv { *suit } else { card.suit };
                if self.cards(me) == 0 { return self.count() }
                if card.rank == 2 { self.waiting += 2 }
                self.go_on(if card.rank == 12 { 2 } else { 1 });
            }
            Move::Draw => { self.draw(1, luck); self.go_on(1) }
            Move::Take => { let cards = std::mem::take(&mut self.waiting); self.draw(cards, luck); self.go_on(1) }
            Move::Pass => self.go_on(1),
            Move::Next => {
                (0..self.seats()).for_each(|seat| self.things.gather(Spot::Hand(seat), STOCK));
                self.things.gather(OPEN, STOCK);
                self.first = (self.first + 1) % self.seats();
                self.deal(luck);
            }
        }
    }
    fn end(&self) -> Option<End> {
        (0..self.seats()).find(|seat| self.points[*seat] >= GOAL).map(|seat| End::won([seat]))
    }
    fn gesture(&self, mv: &Move) -> Gesture {
        match mv {
            Move::Lay(id) => Gesture::click(*id),
            Move::Eight(id, suit) => Gesture::click(*id).then(Touch::Button(SUITS[*suit as usize])),
            Move::Draw | Move::Take => Gesture::click_spot(STOCK),
            Move::Pass => Gesture::button("Pass"),
            Move::Next => Gesture::button("Next deal"),
        }
    }
    fn say(&self, mv: &Move, _after: &Self, who: &Names) -> String {
        match mv {
            Move::Lay(id) => format!("played the {}", self.things.card(*id).name(who.lang)),
            Move::Eight(_, suit) => format!("played an eight: {}", SUITS[*suit as usize].to_lowercase()),
            Move::Draw => "drew a card".into(),
            Move::Take => format!("took {} cards", self.waiting),
            Move::Pass => "passed".into(),
            Move::Next => "dealt again".into(),
        }
    }
    fn task(&self, _who: &Names) -> String {
        if self.waiting > 0 { return format!("Lay a two, or take {} cards", self.waiting) }
        let eight = self.things.top(OPEN).is_some_and(|id| self.things.card(id).rank == 8);
        if eight { format!("{} were named: play or draw", SUITS[self.suit as usize]) } else { "Play a card, or draw one".into() }
    }
    fn why_not(&self, seat: Seat, touch: Touch, _who: &Names) -> Option<String> {
        let Touch::Thing(id) = touch else { return None };
        (self.things.spot(id) == Spot::Hand(seat) && !self.fits(id)).then(|| if self.waiting > 0 { "Only a two helps now".into() } else { "It needs the same suit or number, or an eight".into() })
    }
    fn points(&self, seat: Seat) -> Option<i32> { Some(self.points[seat]) }
    fn worth(&self, seat: Seat) -> f32 {
        // How it stands and nothing else: the points, and how many cards are still to go.
        let good = |seat: Seat| self.points[seat] as f32 / GOAL as f32 * 0.6 - self.cards(seat) as f32 * 0.04;
        let others = (0..self.seats()).filter(|other| *other != seat).map(good).sum::<f32>() / (self.seats() - 1).max(1) as f32;
        (good(seat) - others).clamp(-0.98, 0.98)
    }
    fn fancies(&self, mv: &Move) -> f32 {
        let special = match mv {
            Move::Eight(..) => true,
            Move::Lay(id) => self.things.card(*id).rank == 2,
            _ => false,
        };
        if special && self.cards(self.turn()) > 3 { MANNERS[self.turn()] } else { 0.0 }
    }
}

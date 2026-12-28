//! Blackjack against the bank, ten deals, for play money only: `Start::solo().house("the bank")`, or with more players
//! before the bank. Bet, hit, stand, double, split; the bank draws to 17; a blackjack brings three for two.
use dex_table::*;

const DEALS: u32 = 10;
const PURSE: u32 = 100;
const CARDS: Spot = Spot::Pile(0);

#[derive(Clone, Copy, Debug, PartialEq)]
enum Part { Bet, Deal, /** This hand of the player, 0 or after a split 1. */ Play(usize), Bank }

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Move { Bet(u32), Watch, Deal, Hit, Stand, Double, Split, Next, Turn, Draw, Pay }

#[derive(Clone)]
pub struct Rules { things: Things, turns: Turns<Part>, bank: Seat, deals: u32, split: Vec<bool> }

/// An ace counts 11 as long as that is not too much. Says also whether it does.
fn total(cards: &[Card]) -> (u32, bool) {
    let sum: u32 = cards.iter().map(|card| card.rank.min(10) as u32).sum();
    let soft = cards.iter().any(|card| card.rank == 1) && sum <= 11;
    (if soft { sum + 10 } else { sum }, soft)
}

impl Rules {
    fn hand(&self, seat: Seat, n: usize) -> Vec<Card> { self.things.cards(Spot::Front(seat, n)) }
    fn total(&self, seat: Seat, n: usize) -> u32 { total(&self.hand(seat, n)).0 }
    fn bet(&self, seat: Seat, n: usize) -> u32 { self.things.chips(Spot::Front(seat, n)) }
    fn chips(&self, seat: Seat) -> u32 { self.things.chips(Spot::Side(seat)) }
    fn draw(&mut self, seat: Seat, n: usize) { self.things.deal(CARDS, Spot::Front(seat, n), 1); }
    fn natural(&self, seat: Seat, n: usize) -> bool { self.total(seat, n) == 21 && self.hand(seat, n).len() == 2 && (seat == self.bank || !self.split[seat]) }
    /// What a hand gives back, the bet included.
    fn pays(&self, seat: Seat, n: usize) -> u32 {
        let (mine, bank, bet) = (self.total(seat, n), self.total(self.bank, 0), self.bet(seat, n));
        match (self.natural(seat, n), self.natural(self.bank, 0)) {
            _ if mine > 21 => 0,
            (true, false) => bet * 5 / 2,
            (false, true) => 0,
            _ if bank > 21 || mine > bank => bet * 2,
            _ => if mine == bank { bet } else { 0 },
        }
    }
    /// The next hand that is played: the second one of a split, the next player with a bet, or the bank.
    fn next_hand(&mut self, n: usize) {
        let me = self.turn();
        if n == 0 && me != self.bank && self.split[me] { return self.turns.go(Part::Play(1)) }
        let from = if me == self.bank { 0 } else { me + 1 };
        match (from..self.bank).find(|seat| self.bet(*seat, 0) > 0) {
            Some(seat) => self.turns.give(seat, Part::Play(0)),
            None => self.turns.give(self.bank, Part::Bank),
        }
    }
}

impl Game for Rules {
    type Move = Move;
    const RULES: &'static [&'static str] = &["Come closer to 21 than the bank, but not above it.", "Pictures count 10, an ace 1 or 11.",
        "An ace and a ten at once are a blackjack and bring three for two.", "The bank draws until it has 17.", "After ten deals you win if you have more chips than at the beginning."];

    fn begin(start: &Start, _luck: &mut Luck) -> Self {
        let mut things = Things::new();
        things.add_cards(Card::deck(), CARDS);
        let bank = start.seats().max(2) - 1;
        for seat in 0..bank { things.pay(None, Spot::Side(seat), PURSE); }
        Rules { things, turns: Turns::new(bank + 1, 0, Part::Bet), bank, deals: 0, split: vec![false; bank] }
    }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { self.turns.now() }

    fn moves(&self) -> Vec<Move> {
        let me = self.turn();
        match self.turns.part() {
            Part::Bet if self.chips(me) < 10 => vec![Move::Watch],
            Part::Bet => [10, 20, 50].into_iter().filter(|bet| *bet <= self.chips(me)).map(Move::Bet).collect(),
            Part::Deal => vec![Move::Deal],
            Part::Play(n) => {
                let cards = self.hand(me, n);
                if total(&cards).0 >= 21 { return vec![Move::Next] }
                let mut moves = vec![Move::Hit, Move::Stand];
                if cards.len() == 2 && self.chips(me) >= self.bet(me, n) {
                    moves.push(Move::Double);
                    if !self.split[me] && cards[0].rank.min(10) == cards[1].rank.min(10) { moves.push(Move::Split) }
                }
                moves
            }
            Part::Bank if self.things.at(Spot::Front(me, 0)).iter().any(|id| !self.things.sees(me, *id)) => vec![Move::Turn],
            Part::Bank if self.total(me, 0) < 17 && (0..me).any(|seat| (0..2).any(|n| self.bet(seat, n) > 0 && self.total(seat, n) <= 21)) => vec![Move::Draw],
            _ => vec![Move::Pay],
        }
    }
    fn play(&mut self, mv: &Move, luck: &mut Luck) {
        let me = self.turn();
        let n = if let Part::Play(n) = self.turns.part() { n } else { 0 };
        match mv {
            Move::Bet(chips) => { self.things.pay(Spot::Side(me), Spot::Front(me, 0), *chips); }
            Move::Deal => {
                self.things.shuffle(CARDS, luck);
                let seats: Vec<Seat> = (0..me).filter(|seat| self.bet(*seat, 0) > 0).collect();
                for _ in 0..2 { for seat in &seats { self.draw(*seat, 0) } }
                self.draw(me, 0);
                if let Some(id) = self.things.top(CARDS) { self.things.go_as(id, Spot::Front(me, 0), Seen::Nobody) }
            }
            Move::Hit => self.draw(me, n),
            Move::Double => {
                self.things.pay(Spot::Side(me), Spot::Front(me, n), self.bet(me, n));
                self.draw(me, n);
            }
            Move::Split => {
                self.split[me] = true;
                self.things.pay(Spot::Side(me), Spot::Front(me, 1), self.bet(me, 0));
                if let Some(id) = self.things.top(Spot::Front(me, 0)) { self.things.go(id, Spot::Front(me, 1)) }
                (0..2).for_each(|n| self.draw(me, n));
            }
            Move::Turn => for id in self.things.at(Spot::Front(me, 0)) { self.things.open(id) },
            Move::Draw => self.draw(me, 0),
            Move::Pay => {
                for (seat, n) in (0..me).flat_map(|seat| [(seat, 0), (seat, 1)]) {
                    let back = self.pays(seat, n);
                    self.things.pay(Spot::Front(seat, n), None, self.bet(seat, n));
                    self.things.pay(None, Spot::Side(seat), back);
                    self.things.gather(Spot::Front(seat, n), CARDS);
                }
                self.things.gather(Spot::Front(me, 0), CARDS);
                self.split.fill(false);
                self.deals += 1;
            }
            Move::Stand | Move::Next | Move::Watch => {}
        }
        match (mv, self.turns.part()) {
            (_, Part::Bet) => self.turns.next(if me + 1 == self.bank { Part::Deal } else { Part::Bet }),
            (Move::Stand | Move::Next | Move::Double, _) | (_, Part::Deal) => self.next_hand(n),
            (Move::Pay, _) => self.turns.next(Part::Bet),
            _ => {}
        }
    }
    fn end(&self) -> Option<End> {
        let chips: Vec<u32> = (0..self.bank).map(|seat| self.chips(seat)).collect();
        let most = chips.iter().copied().max()?;
        if !self.turns.is(Part::Bet) || self.turn() != 0 || self.deals < DEALS && most >= 10 { return None }
        Some(match chips[..] {
            [mine] if mine < PURSE => End::lost([0]),
            [PURSE] => End::Draw,
            _ => End::won((0..self.bank).filter(|seat| chips[*seat] == most)),
        })
    }
    fn gesture(&self, mv: &Move) -> Gesture {
        match mv {
            Move::Bet(10) => Gesture::button("10 chips"),
            Move::Bet(20) => Gesture::button("20 chips"),
            Move::Bet(_) => Gesture::button("50 chips"),
            Move::Hit => Gesture::button("Hit"),
            Move::Stand => Gesture::button("Stand"),
            Move::Double => Gesture::button("Double"),
            Move::Split => Gesture::button("Split"),
            _ => Gesture::by_itself(),
        }
    }
    fn say(&self, mv: &Move, after: &Self, _who: &Names) -> String {
        let me = self.turn();
        let n = if let Part::Play(n) = self.turns.part() { n } else { 0 };
        let now = || if after.total(me, n) > 21 { format!("{} are too many", after.total(me, n)) } else { format!("has {} now", after.total(me, n)) };
        match mv {
            Move::Bet(chips) => format!("bet {chips} chips"),
            Move::Hit | Move::Draw => format!("drew a card: {}", now()),
            Move::Double => format!("doubled the bet: {}", now()),
            Move::Split => "split the pair".into(),
            Move::Turn => format!("turned the card up: {}", now()),
            Move::Stand => format!("stood at {}", self.total(me, n)),
            _ => String::new(),
        }
    }
    fn task(&self, _who: &Names) -> String {
        match self.turns.part() {
            Part::Play(n) => format!("You have {}. Another card?", self.total(self.turn(), n)),
            _ => format!("Deal {} of {DEALS}: how much do you bet?", self.deals + 1),
        }
    }
    fn points(&self, seat: Seat) -> Option<i32> { (seat < self.bank).then(|| self.chips(seat) as i32) }
    fn worth(&self, seat: Seat) -> f32 {
        if seat >= self.bank { return 0.0 }
        // What a hand is worth against a bank that has not played yet, in bets.
        let hope = |n: usize| match total(&self.hand(seat, n)) {
            (22.., _) => 0.0,
            (21, _) => 1.9, (20, _) => 1.7, (19, _) => 1.4, (18, _) => 1.1, (17, _) => 0.8, (_, true) => 1.0, (9..=11, _) => 1.2, (5..=8, _) => 0.8,
            _ => 0.55,
        };
        let bets: f32 = (0..2).map(|n| self.bet(seat, n) as f32 * hope(n)).sum();
        ((self.chips(seat) as f32 + bets - PURSE as f32) / 200.0).clamp(-0.98, 0.98)
    }
}

//! Everybody chooses at the same time. Five number cards each; all lay one face down, then all are turned up; the highest that lies there only once takes the prize.
use dex_table::*;
#[derive(Clone, Copy, Debug, PartialEq)]
enum Part { Choose, Show, Count }
#[derive(Clone, Debug, PartialEq)]
pub enum Move { Lay(Id), Show, Count }
#[derive(Clone)]
pub struct Rules { things: Things, turns: Turns<Part>, prize: i32, won: Vec<i32> }
impl Game for Rules {
    type Move = Move;
    const RULES: &'static [&'static str] = &["All choose a card at the same time, face down.", "Then all cards are turned up.", "The highest card that lies there only once wins the prize."];
    fn begin(start: &Start, _luck: &mut Luck) -> Self {
        let mut things = Things::new();
        for seat in 0..start.seats() { things.add_cards((1..=9).map(|r| Card::new((seat % 4) as u8, r)), Spot::Hand(seat)); }
        Rules { things, turns: Turns::new(start.seats(), 0, Part::Choose), prize: 1, won: vec![0; start.seats()] }
    }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { self.turns.now() }
    fn moves(&self) -> Vec<Move> {
        match self.turns.part() { Part::Choose => self.things.at(Spot::Hand(self.turn())).into_iter().map(Move::Lay).collect(), Part::Show => vec![Move::Show], Part::Count => vec![Move::Count] }
    }
    fn play(&mut self, mv: &Move, _luck: &mut Luck) {
        let seats = self.turns.seats();
        match mv {
            Move::Lay(id) => { let s = self.turn(); self.things.go_as(*id, Spot::Front(s, 0), Seen::Nobody); if s + 1 == seats { self.turns.next(Part::Show) } else { self.turns.next(Part::Choose) } }
            Move::Show => { for s in 0..seats { if let Some(id) = self.things.top(Spot::Front(s, 0)) { self.things.open(id) } } self.turns.go(Part::Count) }
            Move::Count => {
                let laid: Vec<u8> = (0..seats).map(|s| self.things.top(Spot::Front(s, 0)).map_or(0, |id| self.things.card(id).rank)).collect();
                if let Some(best) = (0..seats).filter(|s| laid.iter().filter(|r| **r == laid[*s]).count() == 1).max_by_key(|s| laid[*s]) { self.won[best] += self.prize; }
                for s in 0..seats { self.things.gather(Spot::Front(s, 0), Spot::Away); }
                self.prize += 1; self.turns.go(Part::Choose);
            }
        }
    }
    fn end(&self) -> Option<End> {
        (self.prize > 9).then(|| { let m = *self.won.iter().max().unwrap_or(&0); let b: Vec<Seat> = (0..self.won.len()).filter(|s| self.won[*s] == m).collect(); if b.len() == self.won.len() { End::Draw } else { End::won(b) } })
    }
    fn gesture(&self, mv: &Move) -> Gesture { if let Move::Lay(id) = mv { Gesture::click(*id) } else { Gesture::by_itself() } }
    fn say(&self, mv: &Move, _after: &Self, _who: &Names) -> String { match mv { Move::Lay(_) => "chose a card".into(), _ => String::new() } }
    fn task(&self, _who: &Names) -> String { format!("Choose a card for {} points", self.prize) }
    fn points(&self, seat: Seat) -> Option<i32> { Some(self.won[seat]) }
    fn worth(&self, seat: Seat) -> f32 { let o = (0..self.won.len()).filter(|s| *s != seat).map(|s| self.won[s]).max().unwrap_or(0); (self.won[seat] - o) as f32 / 45.0 }
}

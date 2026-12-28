//! Stone, paper, scissors: everybody presses a button, and the choice is kept in a field of the struct until both have chosen. Best after 15 turns.
use dex_table::*;
#[derive(Clone, Debug, PartialEq)]
pub enum Move { Choose(u8), Show }
#[derive(Clone)]
pub struct Rules { things: Things, chosen: [Option<u8>; 2], won: [i32; 2], played: u32 }
const NAMES: [&str; 3] = ["Stone", "Paper", "Scissors"];
impl Game for Rules {
    type Move = Move;
    const RULES: &'static [&'static str] = &["Both choose at the same time.", "Paper beats stone, scissors beat paper, stone beats scissors."];
    fn begin(_start: &Start, _luck: &mut Luck) -> Self { Rules { things: Things::new(), chosen: [None; 2], won: [0; 2], played: 0 } }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { if self.chosen[0].is_none() { 0 } else { 1 } }
    fn moves(&self) -> Vec<Move> { if self.chosen[1].is_some() { vec![Move::Show] } else { (0..3).map(Move::Choose).collect() } }
    fn play(&mut self, mv: &Move, _luck: &mut Luck) {
        match mv {
            Move::Choose(n) => { let s = self.turn(); self.chosen[s] = Some(*n) }
            Move::Show => { if let [Some(a), Some(b)] = self.chosen { if a != b { self.won[if (a + 3 - b) % 3 == 1 { 0 } else { 1 }] += 1 } } self.chosen = [None; 2]; self.played += 1 }
        }
    }
    fn end(&self) -> Option<End> { (self.played >= 15).then(|| if self.won[0] == self.won[1] { End::Draw } else { End::won([(self.won[1] > self.won[0]) as usize]) }) }
    fn gesture(&self, mv: &Move) -> Gesture { if let Move::Choose(n) = mv { Gesture::button(NAMES[*n as usize]) } else { Gesture::by_itself() } }
    fn say(&self, mv: &Move, _after: &Self, _who: &Names) -> String { if let Move::Choose(_) = mv { "chose".into() } else { String::new() } }
    fn task(&self, _who: &Names) -> String { "Choose".into() }
    fn points(&self, seat: Seat) -> Option<i32> { Some(self.won[seat]) }
    fn worth(&self, seat: Seat) -> f32 { (self.won[seat] - self.won[1 - seat]) as f32 / 15.0 }
}

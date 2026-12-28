//! Number tiles from a closed bag. Everybody has four in his hand; one lays a tile on the row that is higher than the last one, or draws. Whoever has no tile left wins.
use dex_table::*;
#[derive(Clone, Debug, PartialEq)]
pub enum Move { Lay(Id), Draw, Pass }
#[derive(Clone)]
pub struct Rules { things: Things, turns: Turns<()>, quiet: u32 }
impl Game for Rules {
    type Move = Move;
    const PIECES: &'static [&'static str] = &["one", "two", "three", "four", "five", "six", "seven", "eight", "nine"];
    const SIDES: &'static [&'static str] = &["white"];
    const RULES: &'static [&'static str] = &["Lay a tile that is at least as high as the last one, or a one.", "Or draw a tile from the bag.", "Whoever has no tile left wins."];
    fn begin(start: &Start, luck: &mut Luck) -> Self {
        let mut things = Things::new();
        for n in 0..36 { things.add_piece(n % 9, 0, Spot::Pile(0)); }
        things.shuffle(Spot::Pile(0), luck);
        things.deal_hands(Spot::Pile(0), start.seats(), start.first, 4);
        Rules { things, turns: Turns::new(start.seats(), start.first, ()), quiet: 0 }
    }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { self.turns.now() }
    fn moves(&self) -> Vec<Move> {
        let last = self.things.top(Spot::Pile(1)).map_or(0, |id| self.num(id));
        let mut all: Vec<Move> = self.things.at(Spot::Hand(self.turn())).into_iter().filter(|id| self.num(*id) >= last || self.num(*id) == 0).map(Move::Lay).collect();
        all.push(if self.things.count(Spot::Pile(0)) > 0 { Move::Draw } else { Move::Pass }); all
    }
    fn play(&mut self, mv: &Move, _luck: &mut Luck) {
        let s = self.turn(); self.quiet = if *mv == Move::Pass { self.quiet + 1 } else { 0 };
        match mv { Move::Lay(id) => self.things.go(*id, Spot::Pile(1)), Move::Draw => { self.things.deal(Spot::Pile(0), Spot::Hand(s), 1); } Move::Pass => {} }
        self.turns.next(());
    }
    fn end(&self) -> Option<End> {
        let left: Vec<usize> = (0..self.turns.seats()).map(|s| self.things.count(Spot::Hand(s))).collect(); let least = *left.iter().min()?;
        (least == 0 || self.quiet as usize >= left.len()).then(|| { let b: Vec<Seat> = (0..left.len()).filter(|s| left[*s] == least).collect(); if b.len() == left.len() { End::Draw } else { End::won(b) } })
    }
    fn gesture(&self, mv: &Move) -> Gesture { match mv { Move::Lay(id) => Gesture::click(*id), Move::Draw => Gesture::click_spot(Spot::Pile(0)), Move::Pass => Gesture::button("Pass") } }
    fn say(&self, mv: &Move, _after: &Self, _who: &Names) -> String { match mv { Move::Lay(id) => format!("laid the {}", Self::PIECES[self.num(*id) as usize]), Move::Draw => "drew a tile".into(), Move::Pass => "passed".into() } }
    fn task(&self, _who: &Names) -> String { "Lay a tile or draw".into() }
    fn worth(&self, seat: Seat) -> f32 { let c = |s| self.things.count(Spot::Hand(s)) as f32; let o = (0..self.turns.seats()).filter(|s| *s != seat).map(c).fold(99.0, f32::min); (o - c(seat)) / 12.0 }
}
impl Rules { fn num(&self, id: Id) -> u8 { if let What::Piece(p) = self.things.what(id) { p.kind } else { 0 } } }

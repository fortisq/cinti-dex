//! A puzzle on a row of seven: fetch the key at the left end, then go through the door at the right end. Whether one has the key is a bool of the struct, and `SAYS`: the game tells it in `task`.
use dex_table::*;
const G: Grid = Grid::new(7, 1);
#[derive(Clone)]
pub struct Rules<const SAYS: bool> { things: Things, key: bool, at: usize }
impl<const SAYS: bool> Game for Rules<SAYS> {
    type Move = usize;
    const RULES: &'static [&'static str] = &["Fetch the key at the left, then go to the door at the right."];
    fn board() -> Board { Board::Grid(G) }
    fn begin(_start: &Start, _luck: &mut Luck) -> Self { let mut things = Things::new(); things.add_piece(0, 0, Spot::Field(3)); Rules { things, key: false, at: 3 } }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { 0 }
    fn moves(&self) -> Vec<usize> { [-1, 1].iter().filter_map(|w| G.step(self.at, *w, 0)).collect() }
    fn play(&mut self, mv: &usize, _luck: &mut Luck) { self.at = *mv; self.key |= *mv == 0; self.things.go(Id(0), Spot::Field(*mv)); }
    fn end(&self) -> Option<End> { (self.key && self.at == 6).then(|| End::won([0])) }
    fn gesture(&self, mv: &usize) -> Gesture { Gesture::click_spot(Spot::Field(*mv)) }
    fn say(&self, mv: &usize, _after: &Self, _who: &Names) -> String { format!("went to {}", G.name(*mv)) }
    fn task(&self, _who: &Names) -> String { if SAYS && self.key { "Go to the door" } else { "Fetch the key" }.into() }
}

//! Two walkers on a row of nine. Whoever steps on the middle field, the thin ice, has lost. One may step left or right as long as one likes: nothing makes anybody go.
use dex_table::*;
const G: Grid = Grid::new(9, 2);
#[derive(Clone, Debug, PartialEq)]
pub struct Move { id: Id, to: usize }
#[derive(Clone)]
pub struct Rules { things: Things, turns: Turns<()> }
impl Rules { fn me(&self, s: Seat) -> (Id, usize) { let id = Id(s as u16); (id, if let Spot::Field(f) = self.things.spot(id) { f } else { 0 }) } }
impl Game for Rules {
    type Move = Move;
    const RULES: &'static [&'static str] = &["Step to the left or to the right.", "Whoever steps on the thin ice in the middle has lost."];
    fn board() -> Board { Board::Grid(G) }
    fn begin(start: &Start, _luck: &mut Luck) -> Self { let mut things = Things::new(); things.add_piece(0, 0, Spot::Field(0)); things.add_piece(0, 1, Spot::Field(17)); Rules { things, turns: Turns::new(2, start.first, ()) } }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { self.turns.now() }
    fn moves(&self) -> Vec<Move> { let (id, f) = self.me(self.turn()); [-1, 1].iter().filter_map(|w| G.step(f, *w, 0)).map(|to| Move { id, to }).collect() }
    fn play(&mut self, mv: &Move, _luck: &mut Luck) { self.things.go(mv.id, Spot::Field(mv.to)); self.turns.next(()); }
    fn end(&self) -> Option<End> { (0..2).find(|s| self.me(*s).1 % 9 == 4).map(|s| End::lost([s])) }
    fn gesture(&self, mv: &Move) -> Gesture { Gesture::drag(mv.id, Spot::Field(mv.to)) }
    fn say(&self, mv: &Move, _after: &Self, _who: &Names) -> String { format!("to {}", G.name(mv.to)) }
    fn task(&self, _who: &Names) -> String { "Take a step".into() }
}

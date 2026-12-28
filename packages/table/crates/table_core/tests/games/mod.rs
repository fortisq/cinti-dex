//! Two tiny games that go through every type of the crate; the tests of both crates play them. `Race` has cards in hidden hands, an open and a closed pile, a
//! die, chips, a board with pieces, parts of a turn and things that happen by themselves; `Path` is a puzzle for one.
use super::*;

// ---------------------------------------------------------------------------
// A race: roll, or play a card of the hand, and go so many fields. Two equal cards bring a chip.
// ---------------------------------------------------------------------------

pub const TRACK: usize = 12;
pub const STOCK: Spot = Spot::Pile(0);
pub const OPEN: Spot = Spot::Pile(1);
pub const CUP: Spot = Spot::Pile(2);

#[derive(Clone, Copy, Debug, PartialEq)]
pub enum Part {
    Choose,
    /// The pawn goes, so everybody has seen the card or the die before.
    Go(u8),
}

#[derive(Clone, Debug, PartialEq)]
pub enum Move {
    Roll,
    Lay(Id),
    Pair(Id, Id),
    Go,
}

#[derive(Clone)]
pub struct Race {
    pub things: Things,
    pub turns: Turns<Part>,
    pub pawns: Vec<Id>,
    pub die: Id,
}

impl Race {
    pub fn field(&self, seat: Seat) -> usize {
        if let Spot::Field(field) = self.things.spot(self.pawns[seat]) { field } else { 0 }
    }
}

impl Game for Race {
    type Move = Move;
    const PIECES: &'static [&'static str] = &["pawn"];
    const SIDES: &'static [&'static str] = &["red", "blue", "green", "yellow"];
    const RULES: &'static [&'static str] = &["Roll the die or play a card, and your pawn goes so many fields.", "The first pawn at the end wins."];

    fn board() -> Board {
        Board::Points((0..TRACK).map(|field| [field as f32 - 5.5, (field as f32 * 0.6).sin()]).collect())
    }
    fn paint(field: usize) -> Paint {
        if field + 1 == TRACK { Paint::Dark } else { Paint::Light }
    }
    fn begin(start: &Start, luck: &mut Luck) -> Self {
        let mut things = Things::new();
        things.add_cards(Card::deck().into_iter().filter(|card| card.rank <= 6), STOCK);
        things.shuffle(STOCK, luck);
        things.deal_hands(STOCK, start.seats(), start.first, 3);
        let pawns = (0..start.seats()).map(|seat| things.add_piece(0, seat as u8, Spot::Field(0))).collect();
        let die = things.add(What::Die(1), CUP);
        (0..start.seats()).for_each(|seat| { things.pay(None, Spot::Side(seat), 5); });
        Race { things, turns: Turns::new(start.seats(), start.first, Part::Choose), pawns, die }
    }
    fn things(&self) -> &Things {
        &self.things
    }
    fn things_mut(&mut self) -> &mut Things {
        &mut self.things
    }
    fn turn(&self) -> Seat {
        self.turns.now()
    }
    fn moves(&self) -> Vec<Move> {
        if !self.turns.is(Part::Choose) {
            return vec![Move::Go];
        }
        let hand = self.things.at(Spot::Hand(self.turn()));
        let pairs = hand.iter().enumerate().flat_map(|(n, one)| hand[..n].iter().map(move |two| (*two, *one)))
            .filter(|(one, two)| self.things.card(*one).rank == self.things.card(*two).rank).map(|(one, two)| Move::Pair(one, two));
        [Move::Roll].into_iter().chain(hand.iter().copied().map(Move::Lay)).chain(pairs).collect()
    }
    fn play(&mut self, mv: &Move, luck: &mut Luck) {
        let me = self.turn();
        match (mv, self.turns.part()) {
            (Move::Roll, _) => {
                let shows = self.things.roll(self.die, luck);
                self.turns.go(Part::Go(shows));
            }
            (Move::Lay(card), _) => {
                self.things.go(*card, OPEN);
                self.turns.go(Part::Go(self.things.card(*card).rank));
            }
            (Move::Pair(one, two), _) => {
                self.things.go(*one, OPEN);
                self.things.go(*two, OPEN);
                self.things.pay(None, Spot::Side(me), 1);
                self.turns.next(Part::Choose);
            }
            (Move::Go, Part::Go(fields)) => {
                for field in self.field(me) + 1..=(self.field(me) + fields as usize).min(TRACK - 1) {
                    self.things.go(self.pawns[me], Spot::Field(field));
                }
                self.turns.next(Part::Choose);
            }
            (Move::Go, Part::Choose) => unreachable!("not among the moves"),
        }
    }
    fn end(&self) -> Option<End> {
        (0..self.turns.seats()).find(|seat| self.field(*seat) + 1 == TRACK).map(|seat| End::won([seat]))
    }
    fn gesture(&self, mv: &Move) -> Gesture {
        match mv {
            Move::Roll => Gesture::click(self.die),
            Move::Lay(card) => Gesture::drag(*card, OPEN),
            Move::Pair(one, two) => Gesture::several(&[*one, *two], "Lay both down"),
            Move::Go => Gesture::by_itself(),
        }
    }
    fn say(&self, mv: &Move, after: &Self, who: &Names) -> String {
        match mv {
            Move::Roll => format!("rolled a {}", after.things.die(self.die)),
            Move::Lay(card) => format!("played the {}", self.things.card(*card).name(who.lang)),
            Move::Pair(..) => "laid two down for a chip".into(),
            Move::Go => String::new(),
        }
    }
    fn task(&self, _who: &Names) -> String {
        "Roll the die or play a card".into()
    }
    fn why_not(&self, seat: Seat, touch: Touch, who: &Names) -> Option<String> {
        let Touch::Thing(id) = touch else { return None };
        let owner = self.things.spot(id).owner()?;
        (owner != seat).then(|| format!("That card belongs to {}", who.of(owner)))
    }
    fn points(&self, seat: Seat) -> Option<i32> {
        Some(self.things.chips(Spot::Side(seat)) as i32)
    }
    fn worth(&self, seat: Seat) -> f32 {
        let others = (0..self.turns.seats()).filter(|one| *one != seat).map(|one| self.field(one)).max().unwrap_or(0);
        (self.field(seat) as f32 - others as f32) / TRACK as f32
    }
}

// ---------------------------------------------------------------------------
// A puzzle: one piece goes to the last field and slides until something stops it.
// ---------------------------------------------------------------------------

#[derive(Clone)]
pub struct Path {
    things: Things,
    grid: Grid,
    goal: usize,
}

impl Game for Path {
    type Move = usize;
    const PIECES: &'static [&'static str] = &["stone", "wall"];
    const RULES: &'static [&'static str] = &["Slide the stone to the corner."];

    fn board() -> Board {
        Board::Grid(Grid::new(4, 4))
    }
    fn begin(start: &Start, _luck: &mut Luck) -> Self {
        let mut things = Things::new();
        for (field, letter) in start.level.chars().enumerate() {
            match letter {
                'o' => { things.add_piece(0, 0, Spot::Field(field)); }
                '#' => { things.add_piece(1, 1, Spot::Field(field)); }
                _ => {}
            }
        }
        let goal = start.level.find('x').expect("a level has a goal");
        Path { things, grid: Grid::new(4, 4), goal }
    }
    fn things(&self) -> &Things {
        &self.things
    }
    fn things_mut(&mut self) -> &mut Things {
        &mut self.things
    }
    fn turn(&self) -> Seat {
        0
    }
    fn moves(&self) -> Vec<usize> {
        let Some(from) = self.stone().map(|stone| stone.1) else { return Vec::new() };
        let ends = [(1, 0), (0, 1), (-1, 0), (0, -1)].into_iter()
            .filter_map(|(right, away)| self.grid.ray(from, right, away).take_while(|field| self.things.piece(*field).is_none()).last());
        ends.collect()
    }
    fn play(&mut self, mv: &usize, _luck: &mut Luck) {
        if let Some((stone, _)) = self.stone() {
            self.things.go(stone, Spot::Field(*mv));
        }
    }
    fn end(&self) -> Option<End> {
        (self.stone()?.1 == self.goal).then(|| End::won([0]))
    }
    fn gesture(&self, mv: &usize) -> Gesture {
        Gesture::drag(self.stone().expect("there is a stone").0, Spot::Field(*mv))
    }
    fn say(&self, mv: &usize, _after: &Self, _who: &Names) -> String {
        format!("to {}", self.grid.name(*mv))
    }
    fn task(&self, _who: &Names) -> String {
        "Slide the stone".into()
    }
}

impl Path {
    fn stone(&self) -> Option<(Id, usize)> {
        let stone = self.things.find(What::Piece(Piece { kind: 0, side: 0 }))?;
        if let Spot::Field(field) = self.things.spot(stone) { Some((stone, field)) } else { None }
    }
}

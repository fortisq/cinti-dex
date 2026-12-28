use dex_table::*;

const GRID: Grid = Grid::new(6, 4);

#[derive(Clone, Copy, Debug, PartialEq)]
enum Part { First, Second(Id), Both(Id, Id) }

#[derive(Clone, Debug, PartialEq)]
pub enum Move { Open(Id), Take, TurnBack }

#[derive(Clone)]
pub struct Rules { things: Things, turns: Turns<Part> }

impl Game for Rules {
    type Move = Move;
    const PICTURES: &'static [&'static str] = &["cat", "dog", "fox", "owl", "bee", "fish", "tree", "sun", "moon", "boat", "key", "bell"];
    const RULES: &'static [&'static str] = &["Turn up two cards.", "Two equal ones are yours, and you go on.", "Whoever has the most pairs wins."];
    fn board() -> Board { Board::Grid(GRID) }

    fn begin(start: &Start, luck: &mut Luck) -> Self {
        let mut things = Things::new();
        things.add_cards((0..24).map(|n| Card::own(n / 2)), Spot::Pile(0));
        things.shuffle(Spot::Pile(0), luck);
        for field in 0..GRID.len() {
            if let Some(id) = things.top(Spot::Pile(0)) { things.go_as(id, Spot::Field(field), Seen::Nobody); }
        }
        Rules { things, turns: Turns::new(start.seats(), start.first, Part::First) }
    }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { self.turns.now() }

    fn moves(&self) -> Vec<Move> {
        let open = match self.turns.part() {
            Part::Both(one, two) if self.things.card(one) == self.things.card(two) => return vec![Move::Take],
            Part::Both(..) => return vec![Move::TurnBack],
            Part::Second(id) => Some(id),
            Part::First => None,
        };
        let lies = |id: &Id| matches!(self.things.spot(*id), Spot::Field(_)) && Some(*id) != open;
        self.things.ids().filter(lies).map(Move::Open).collect()
    }
    fn play(&mut self, mv: &Move, _luck: &mut Luck) {
        match (mv, self.turns.part()) {
            (Move::Open(id), part) => {
                self.things.open(*id);
                self.turns.go(if let Part::Second(one) = part { Part::Both(one, *id) } else { Part::Second(*id) });
            }
            (Move::Take, Part::Both(one, two)) => {
                for id in [one, two] { self.things.go(id, Spot::Side(self.turns.now())); }
                self.turns.go(Part::First);
            }
            (_, Part::Both(one, two)) => {
                for id in [one, two] { self.things.close(id); }
                self.turns.next(Part::First);
            }
            _ => {}
        }
    }
    fn end(&self) -> Option<End> {
        let pairs: Vec<i32> = (0..self.turns.seats()).filter_map(|seat| self.points(seat)).collect();
        let most = pairs.iter().copied().max()?;
        let best: Vec<Seat> = (0..pairs.len()).filter(|seat| pairs[*seat] == most).collect();
        (pairs.iter().sum::<i32>() == 12).then(|| if best.len() == pairs.len() && best.len() > 1 { End::Draw } else { End::won(best) })
    }
    fn gesture(&self, mv: &Move) -> Gesture {
        if let Move::Open(id) = mv { Gesture::click(*id) } else { Gesture::by_itself() }
    }
    fn say(&self, mv: &Move, _after: &Self, _who: &Names) -> String {
        match mv {
            Move::Open(id) => format!("turned up the {}", Self::PICTURES[self.things.card(*id).rank as usize]),
            Move::Take => "took the pair".into(),
            Move::TurnBack => String::new(),
        }
    }
    fn task(&self, _who: &Names) -> String {
        if self.turns.is(Part::First) { "Turn up a card" } else { "Find the other one" }.into()
    }
    fn points(&self, seat: Seat) -> Option<i32> { Some(self.things.count(Spot::Side(seat)) as i32 / 2) }
    fn worth(&self, seat: Seat) -> f32 {
        let others = (0..self.turns.seats()).filter(|one| *one != seat).filter_map(|one| self.points(one)).max().unwrap_or(0);
        (self.points(seat).unwrap_or(0) - others) as f32 / 12.0
    }
}

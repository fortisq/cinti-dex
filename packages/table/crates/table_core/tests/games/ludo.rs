//! Ludo for two to four: roll, bring your pawns round the board and into the goal, and send the others back to the start.
use dex_table::*;

/// Three, and one of them on its way from the beginning: with four a round takes half an hour.
const PAWNS: usize = 3;
const TRACK: usize = 40;
/// Fields: the track, then the goals of the four arms, then their houses.
const GOALS: usize = TRACK;
const HOUSES: usize = GOALS + 4 * PAWNS;
/// So many turns in all, then the one who has come furthest wins.
const LAST_TURN: u32 = 130;

#[derive(Clone, Copy, Debug, PartialEq)]
enum Part {
    /// So many more tries to roll a six.
    Roll(u8),
    Go(u8),
}

#[derive(Clone, Debug, PartialEq)]
pub enum Move { Roll, Go(Id), Pass }

#[derive(Clone)]
pub struct Rules { things: Things, turns: Turns<Part>, die: Id, pawns: Vec<Vec<Id>> }

impl Rules {
    /// Which of the four arms belongs to a seat: two players sit across from each other.
    fn arm(&self, seat: Seat) -> usize { if self.pawns.len() == 2 { seat * 2 } else { seat % 4 } }
    /// How far a pawn has come: `None` in its house, 40 and more in the goal.
    fn way(&self, seat: Seat, pawn: Id) -> Option<usize> {
        let Spot::Field(field) = self.things.spot(pawn) else { return None };
        let arm = self.arm(seat);
        if field < TRACK { Some((field + TRACK - arm * 10) % TRACK) } else if field < HOUSES { Some(TRACK + field - GOALS - arm * PAWNS) } else { None }
    }
    fn field(&self, seat: Seat, way: usize) -> usize {
        let arm = self.arm(seat);
        if way < TRACK { (way + arm * 10) % TRACK } else { GOALS + arm * PAWNS + way - TRACK }
    }
    /// Where this pawn would come to.
    fn goes_to(&self, seat: Seat, pawn: Id, shows: u8) -> Option<usize> {
        let to = match self.way(seat, pawn) { Some(way) => way + shows as usize, None => (shows == 6).then_some(0)? };
        let free = to < TRACK + PAWNS && self.things.piece(self.field(seat, to)).is_none_or(|other| other.side as Seat != self.arm(seat));
        free.then_some(to)
    }
    /// More tries for whoever has no pawn on the track.
    fn tries(&self, seat: Seat) -> u8 {
        if self.pawns[seat].iter().any(|pawn| self.way(seat, *pawn).is_some_and(|way| way < TRACK)) { 1 } else { 3 }
    }
    fn far(&self, seat: Seat) -> usize { self.pawns[seat].iter().map(|pawn| self.way(seat, *pawn).map_or(0, |way| way + 6)).sum() }
}

impl Game for Rules {
    type Move = Move;
    const PIECES: &'static [&'static str] = &["pawn"];
    const SIDES: &'static [&'static str] = &["red", "blue", "green", "yellow"];
    const RULES: &'static [&'static str] = &["Roll the die and move a pawn so many fields.", "A six brings a pawn out of the house, and you roll again.",
        "Come to a field with another pawn and it goes home.", "Whoever has all three pawns in the goal first wins."];

    fn board() -> Board {
        let quarter = [[-1, -5], [-1, -4], [-1, -3], [-1, -2], [-1, -1], [-2, -1], [-3, -1], [-4, -1], [-5, -1], [-5, 0]];
        let goal = [[0, -4], [0, -3], [0, -2]];
        let house = [[-5, -5], [-4, -5], [-5, -4]];
        let turned = |[x, y]: [i32; 2], arm: usize| (0..arm).fold([x, y], |[x, y], _| [y, -x]).map(|one| one as f32);
        let all = |part: &[[i32; 2]]| (0..4).flat_map(|arm| part.iter().map(move |at| turned(*at, arm))).collect::<Vec<_>>();
        Board::Points([all(&quarter), all(&goal), all(&house)].concat())
    }
    fn paint(field: usize) -> Paint {
        match field {
            0 | 10 | 20 | 30 => Paint::Side(field as u8 / 10),
            0..TRACK => Paint::Light,
            _ => Paint::Side(((field - GOALS) / PAWNS % 4) as u8),
        }
    }
    fn begin(start: &Start, _luck: &mut Luck) -> Self {
        let mut things = Things::new();
        let die = things.add(What::Die(6), Spot::Pile(1));
        let seats = start.seats().clamp(1, 4);
        let mut rules = Rules { things, turns: Turns::new(seats, start.first, Part::Roll(1)), die, pawns: vec![Vec::new(); seats] };
        for seat in 0..seats {
            let arm = rules.arm(seat);
            rules.pawns[seat] = (0..PAWNS).map(|n| rules.things.add_piece(0, arm as u8, Spot::Field(if n == 0 { arm * 10 } else { HOUSES + arm * PAWNS + n }))).collect();
        }
        rules
    }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { self.turns.now() }

    fn moves(&self) -> Vec<Move> {
        let me = self.turn();
        let Part::Go(shows) = self.turns.part() else { return vec![Move::Roll] };
        let mut moves: Vec<Move> = self.pawns[me].iter().filter(|pawn| self.goes_to(me, **pawn, shows).is_some()).map(|pawn| Move::Go(*pawn)).collect();
        // Out of the house it goes one after the other, so of those that wait only the first can be chosen.
        let mut waits = false;
        moves.retain(|mv| !matches!(mv, Move::Go(pawn) if self.way(me, *pawn).is_none()) || !std::mem::replace(&mut waits, true));
        if moves.is_empty() { vec![Move::Pass] } else { moves }
    }
    fn play(&mut self, mv: &Move, luck: &mut Luck) {
        let me = self.turn();
        match (mv, self.turns.part()) {
            (Move::Roll, Part::Roll(tries)) => {
                let shows = self.things.roll(self.die, luck);
                let stuck = self.pawns[me].iter().all(|pawn| self.goes_to(me, *pawn, shows).is_none());
                self.turns.go(if stuck && tries > 1 { Part::Roll(tries - 1) } else { Part::Go(shows) });
                return;
            }
            (Move::Go(pawn), Part::Go(shows)) => {
                let Some(to) = self.goes_to(me, *pawn, shows) else { return };
                for way in self.way(me, *pawn).map_or(0, |way| way + 1)..=to {
                    let field = self.field(me, way);
                    if way == to {
                        if let Some(other) = self.things.top(Spot::Field(field)) { self.send_home(other) }
                    }
                    self.things.go(*pawn, Spot::Field(field));
                }
                if shows == 6 { self.turns.go(Part::Roll(1)); return }
            }
            _ => {}
        }
        let next = self.turns.left_of(me);
        self.turns.next(Part::Roll(self.tries(next)));
    }
    fn end(&self) -> Option<End> {
        let seats = 0..self.pawns.len();
        let home = |seat: &Seat| self.pawns[*seat].iter().all(|pawn| self.way(*seat, *pawn).is_some_and(|way| way >= TRACK));
        if let Some(winner) = seats.clone().find(home) { return Some(End::won([winner])) }
        let most = seats.clone().map(|seat| self.far(seat)).max()?;
        (self.turns.passed >= LAST_TURN).then(|| End::won(seats.filter(|seat| self.far(*seat) == most)))
    }
    fn gesture(&self, mv: &Move) -> Gesture {
        match mv { Move::Roll => Gesture::click(self.die), Move::Go(pawn) => Gesture::click(*pawn), Move::Pass => Gesture::by_itself() }
    }
    fn say(&self, mv: &Move, after: &Self, who: &Names) -> String {
        let me = self.turn();
        match mv {
            Move::Roll => format!("rolled a {}", after.things.die(self.die)),
            Move::Go(pawn) => {
                let back = (0..self.pawns.len()).find(|seat| *seat != me && after.far(*seat) < self.far(*seat));
                let into = after.way(me, *pawn).is_some_and(|way| way >= TRACK) && self.way(me, *pawn).is_some_and(|way| way < TRACK);
                back.map(|seat| format!("sent a pawn of {} home", who.of(seat))).or(into.then(|| "brought a pawn into the goal".into())).unwrap_or_default()
            }
            Move::Pass => "could not move".into(),
        }
    }
    fn task(&self, _who: &Names) -> String {
        if let Part::Go(shows) = self.turns.part() { format!("Choose a pawn for the {shows}") } else { "Roll the die".into() }
    }
    fn points(&self, seat: Seat) -> Option<i32> {
        Some(self.pawns.get(seat)?.iter().filter(|pawn| self.way(seat, **pawn).is_some_and(|way| way >= TRACK)).count() as i32)
    }
    fn worth(&self, seat: Seat) -> f32 {
        let others = (0..self.pawns.len()).filter(|other| *other != seat).map(|other| self.far(other)).max().unwrap_or(0);
        (self.far(seat) as f32 - others as f32) / 140.0
    }
}

impl Rules {
    fn send_home(&mut self, pawn: Id) {
        let What::Piece(piece) = self.things.what(pawn) else { return };
        let house = HOUSES + piece.side as usize * PAWNS;
        if let Some(free) = (house..house + PAWNS).find(|field| self.things.piece(*field).is_none()) { self.things.go(pawn, Spot::Field(free)) }
    }
}

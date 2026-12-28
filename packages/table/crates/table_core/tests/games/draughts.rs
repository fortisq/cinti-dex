//! Draughts on the dark fields of a chess board: men go and take forward, kings both ways, one step at a time. Whoever can
//! take must take, and all he can in one go. Seat 0 begins on the near side.
use dex_table::*;

const BOARD: Grid = Grid::new(8, 8);
const MAN: u8 = 0;
const KING: u8 = 1;

/// The field it stands on, and then every field it comes to.
#[derive(Clone, Debug, PartialEq)]
pub struct Move(pub Vec<usize>);

#[derive(Clone)]
pub struct Rules { things: Things, turns: Turns<()>, quiet: u32 }

fn forward(side: u8) -> isize { if side == 0 { 1 } else { -1 } }
fn ways(piece: Piece) -> impl Iterator<Item = (isize, isize)> {
    let away = [forward(piece.side), -forward(piece.side)];
    away.into_iter().take(if piece.kind == KING { 2 } else { 1 }).flat_map(|away| [(-1, away), (1, away)])
}

impl Rules {
    fn jumps(&self, piece: Piece, way: Vec<usize>, taken: &[usize], found: &mut Vec<Move>) {
        let mut on = false;
        for (right, away) in ways(piece) {
            let Some(over) = way.last().and_then(|at| BOARD.step(*at, right, away)) else { continue };
            let Some(to) = BOARD.step(over, right, away) else { continue };
            let free = self.things.piece(to).is_none() || to == way[0];
            if free && !taken.contains(&over) && self.things.piece(over).is_some_and(|other| other.side != piece.side) {
                on = true;
                self.jumps(piece, [&way[..], &[to]].concat(), &[taken, &[over]].concat(), found);
            }
        }
        if !on && way.len() > 1 { found.push(Move(way)) }
    }
    fn mine(&self) -> impl Iterator<Item = (usize, Piece)> + '_ {
        self.on_board().filter(|(_, piece)| piece.side as Seat == self.turns.now())
    }
    fn on_board(&self) -> impl Iterator<Item = (usize, Piece)> + '_ {
        self.things.ids().filter_map(|id| match (self.things.spot(id), self.things.what(id)) {
            (Spot::Field(field), What::Piece(piece)) => Some((field, piece)),
            _ => None,
        })
    }
}

impl Game for Rules {
    type Move = Move;
    const PIECES: &'static [&'static str] = &["man", "king"];
    const RULES: &'static [&'static str] = &["Move one field forward on the dark fields.", "Jump over a piece of the other side to take it. If you can take, you must.",
        "A man who gets to the last row becomes a king and may go back as well.", "Whoever cannot move any more has lost."];
    fn board() -> Board { Board::Grid(BOARD) }

    fn begin(_start: &Start, _luck: &mut Luck) -> Self {
        let mut things = Things::new();
        for field in (0..BOARD.len()).filter(|field| BOARD.dark(*field)) {
            match BOARD.at(field).1 {
                0..=2 => { things.add_piece(MAN, 0, Spot::Field(field)); }
                5..=7 => { things.add_piece(MAN, 1, Spot::Field(field)); }
                _ => {}
            }
        }
        Rules { things, turns: Turns::new(2, 0, ()), quiet: 0 }
    }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { self.turns.now() }

    fn moves(&self) -> Vec<Move> {
        let mut found = Vec::new();
        for (from, piece) in self.mine() { self.jumps(piece, vec![from], &[], &mut found) }
        if found.is_empty() {
            for (from, piece) in self.mine() {
                let to = ways(piece).filter_map(|(right, away)| BOARD.step(from, right, away)).filter(|to| self.things.piece(*to).is_none());
                found.extend(to.map(|to| Move(vec![from, to])));
            }
        }
        found
    }
    fn play(&mut self, Move(way): &Move, _luck: &mut Luck) {
        let me = self.turns.now();
        let (Some(id), Some(piece)) = (self.things.top(Spot::Field(way[0])), self.things.piece(way[0])) else { return };
        self.quiet = if piece.kind == MAN { 0 } else { self.quiet + 1 };
        for step in way.windows(2) {
            self.things.go(id, Spot::Field(step[1]));
            if step[0].abs_diff(step[1]) > 9 { // two rows: one was jumped over, and it stands in the middle
                if let Some(taken) = self.things.top(Spot::Field((step[0] + step[1]) / 2)) { self.things.go(taken, Spot::Side(me)) }
                self.quiet = 0;
            }
        }
        let last = way.last().map(|field| BOARD.at(*field).1);
        if piece.kind == MAN && last == Some(if me == 0 { 7 } else { 0 }) {
            self.things.change(id, What::Piece(Piece { kind: KING, ..piece }));
        }
        self.turns.next(());
    }
    fn end(&self) -> Option<End> {
        if self.moves().is_empty() { Some(End::won([self.turns.left_of(self.turn())])) } else { (self.quiet >= 80).then_some(End::Draw) }
    }
    fn gesture(&self, Move(way): &Move) -> Gesture {
        let Some(id) = self.things.top(Spot::Field(way[0])) else { return Gesture::click_spot(Spot::Field(way[0])) };
        Gesture::path(id, way[1..].iter().map(|field| Spot::Field(*field)))
    }
    fn say(&self, Move(way): &Move, after: &Self, _who: &Names) -> String {
        let (me, to) = (self.turn(), BOARD.name(*way.last().unwrap_or(&0)));
        let taken = after.things.count(Spot::Side(me)) - self.things.count(Spot::Side(me));
        let piece = |rules: &Self, field| rules.things.piece(field).map(|piece| piece.kind);
        let king = if piece(self, way[0]) != piece(after, *way.last().unwrap_or(&0)) { " and is a king now" } else { "" };
        if taken > 0 { format!("took {taken} on the way to {to}{king}") } else { format!("moved to {to}{king}") }
    }
    fn task(&self, _who: &Names) -> String {
        if self.moves().iter().any(|mv| mv.0[0].abs_diff(mv.0[1]) > 9) { "You must take" } else { "Move a piece forward" }.into()
    }
    fn why_not(&self, _seat: Seat, touch: Touch, who: &Names) -> Option<String> {
        let Touch::Thing(id) = touch else { return None };
        let mine = matches!(self.things.what(id), What::Piece(piece) if piece.side as Seat == self.turn());
        Some(if !mine { "That is not your piece".into() } else if self.task(who).contains("must") { "Another piece can take, and it must".into() } else { "It cannot go anywhere".into() })
    }
    fn points(&self, seat: Seat) -> Option<i32> { Some(self.things.count(Spot::Side(seat)) as i32) }
    fn worth(&self, seat: Seat) -> f32 {
        let sum: f32 = self.on_board().map(|(field, piece)| {
            let (col, row) = BOARD.at(field);
            let gone = if piece.side == 0 { row } else { 7 - row } as f32;
            let middle = 3.5 - (col as f32 - 3.5).abs().max((row as f32 - 3.5).abs());
            // Men in the own last row keep the others from becoming kings.
            let value = if piece.kind == KING { 1.6 + 0.05 * middle } else { 1.0 + 0.03 * gone + if gone == 0.0 { 0.08 } else { 0.0 } };
            if piece.side as Seat == seat { value } else { -value }
        }).sum();
        (sum / 14.0).clamp(-0.98, 0.98)
    }
}

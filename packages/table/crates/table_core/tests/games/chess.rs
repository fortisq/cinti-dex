//! Chess with all its rules. Seat 0 has the white pieces. A level may be a position in the usual writing (FEN).
use dex_table::*;

const BOARD: Grid = Grid::new(8, 8);
const START: &str = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq -";
const PAWN: u8 = 0;
const KNIGHT: u8 = 1;
const BISHOP: u8 = 2;
const ROOK: u8 = 3;
const QUEEN: u8 = 4;
const KING: u8 = 5;
/// Straight ones first, then the slanting ones.
const WAYS: [(isize, isize); 8] = [(1, 0), (0, 1), (-1, 0), (0, -1), (1, 1), (-1, 1), (-1, -1), (1, -1)];
const JUMPS: [(isize, isize); 8] = [(1, 2), (2, 1), (2, -1), (1, -2), (-1, -2), (-2, -1), (-2, 1), (-1, 2)];

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Move { pub from: usize, pub to: usize, pub becomes: Option<u8> }

#[derive(Clone)]
pub struct Rules {
    things: Things,
    turns: Turns<()>,
    /// Who may still castle: white short and long, black short and long.
    castles: [bool; 4],
    /// The field a pawn has just jumped over.
    passing: Option<usize>,
    /// Moves since a pawn went or a piece was taken, and the positions since then.
    quiet: u32,
    came: Vec<u64>,
}

fn ways(kind: u8) -> &'static [(isize, isize)] {
    match kind { ROOK => &WAYS[..4], BISHOP => &WAYS[4..], KNIGHT => &JUMPS, _ => &WAYS }
}
fn forward(side: u8) -> isize { if side == 0 { 1 } else { -1 } }

fn attacked(things: &Things, field: usize, by: u8) -> bool {
    let stands = |at: Option<usize>, kind: u8| at.and_then(|at| things.piece(at)) == Some(Piece { kind, side: by });
    [-1, 1].iter().any(|right| stands(BOARD.step(field, *right, -forward(by)), PAWN))
        || JUMPS.iter().any(|(right, away)| stands(BOARD.step(field, *right, *away), KNIGHT))
        || WAYS.iter().enumerate().any(|(n, (right, away))| {
            stands(BOARD.step(field, *right, *away), KING) || BOARD.ray(field, *right, *away).find_map(|at| things.piece(at))
                .is_some_and(|other| other.side == by && (other.kind == QUEEN || other.kind == if n < 4 { ROOK } else { BISHOP }))
        })
}
fn in_check(things: &Things, side: u8) -> bool {
    let king = things.find(What::Piece(Piece { kind: KING, side }));
    matches!(king.map(|id| things.spot(id)), Some(Spot::Field(field)) if attacked(things, field, 1 - side))
}

impl Rules {
    fn side(&self) -> u8 { self.turns.now() as u8 }
    pub fn check(&self) -> bool { in_check(&self.things, self.side()) }

    /// How the pieces go, without asking whether the own king is in check afterwards.
    fn reach(&self) -> Vec<Move> {
        let (me, mut found) = (self.side(), Vec::with_capacity(48));
        for id in self.things.ids() {
            let (Spot::Field(from), What::Piece(piece)) = (self.things.spot(id), self.things.what(id)) else { continue };
            if piece.side != me { continue }
            let mut add = |to| found.push(Move { from, to, becomes: None });
            match piece.kind {
                PAWN => {
                    let mut to = Vec::with_capacity(4);
                    let free = |at: &usize| self.things.piece(*at).is_none();
                    if let Some(one) = BOARD.step(from, 0, forward(me)).filter(free) {
                        to.push(one);
                        let home = BOARD.at(from).1 == if me == 0 { 1 } else { 6 };
                        to.extend(BOARD.step(one, 0, forward(me)).filter(|two| home && free(two)));
                    }
                    let takes = |at: &usize| self.passing == Some(*at) || self.things.piece(*at).is_some_and(|other| other.side != me);
                    to.extend([-1, 1].iter().filter_map(|right| BOARD.step(from, *right, forward(me))).filter(takes));
                    for to in to {
                        if matches!(BOARD.at(to).1, 0 | 7) {
                            found.extend([QUEEN, ROOK, BISHOP, KNIGHT].map(|kind| Move { from, to, becomes: Some(kind) }));
                        } else {
                            found.push(Move { from, to, becomes: None });
                        }
                    }
                }
                KNIGHT | KING => {
                    let to = ways(piece.kind).iter().filter_map(|(right, away)| BOARD.step(from, *right, *away));
                    to.filter(|to| self.things.piece(*to).is_none_or(|other| other.side != me)).for_each(&mut add);
                    if piece.kind == KING {
                        let quiet = |fields: &[usize]| fields.iter().all(|field| self.things.piece(*field).is_none());
                        let safe = |fields: &[usize]| !fields.iter().any(|field| attacked(&self.things, *field, 1 - me));
                        let may = &self.castles[me as usize * 2..];
                        if may[0] && quiet(&[from + 1, from + 2]) && safe(&[from, from + 1]) { add(from + 2) }
                        if may[1] && quiet(&[from - 1, from - 2, from - 3]) && safe(&[from, from - 1]) { add(from - 2) }
                    }
                }
                kind => for (right, away) in ways(kind) {
                    for to in BOARD.ray(from, *right, *away) {
                        let other = self.things.piece(to);
                        if other.is_none_or(|other| other.side != me) { add(to) }
                        if other.is_some() { break }
                    }
                },
            }
        }
        found
    }
    /// Lays the pieces as this move wants it. Says whether it can never be undone: a pawn went or something was taken.
    fn put(&self, things: &mut Things, mv: &Move) -> bool {
        let (me, piece) = (self.side(), self.things.piece(mv.from));
        let Some((id, piece)) = things.top(Spot::Field(mv.from)).zip(piece) else { return false };
        // En passant the pawn that is taken stands beside the field.
        let beside = piece.kind == PAWN && self.passing == Some(mv.to);
        let taken = if beside { BOARD.step(mv.to, 0, -forward(me)) } else { Some(mv.to) }.and_then(|field| things.top(Spot::Field(field)));
        if let Some(taken) = taken { things.go(taken, Spot::Side(me as Seat)) }
        things.go(id, Spot::Field(mv.to));
        if let Some(kind) = mv.becomes { things.change(id, What::Piece(Piece { kind, side: me })) }
        if piece.kind == KING && mv.from.abs_diff(mv.to) == 2 {
            let (corner, to) = if mv.to > mv.from { (mv.to + 1, mv.to - 1) } else { (mv.to - 2, mv.to + 1) };
            if let Some(rook) = things.top(Spot::Field(corner)) { things.go(rook, Spot::Field(to)) }
        }
        piece.kind == PAWN || taken.is_some()
    }
    /// The same number whenever the same position comes again: the pieces, whose turn it is, and what he may do.
    fn position(&self) -> u64 {
        let more = self.castles.iter().fold(self.turns.now() as u64, |bits, may| bits * 2 + *may as u64);
        self.things.key() ^ (more + 32 * self.passing.map_or(0, |at| at as u64 + 1))
    }
    fn legal(&self) -> impl Iterator<Item = Move> + '_ {
        self.reach().into_iter().filter(|mv| {
            let mut after = self.things.clone();
            self.put(&mut after, mv);
            !in_check(&after, self.side())
        })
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
    const PIECES: &'static [&'static str] = &["pawn", "knight", "bishop", "rook", "queen", "king"];
    const RULES: &'static [&'static str] = &["Take turns and move one piece.", "Whoever attacks the king says check, and he has to get away.",
        "A king who cannot get away is mate, and the round is won.", "Move the king two fields to a rook that has not moved: that is castling."];
    fn board() -> Board { Board::Grid(BOARD) }

    fn begin(start: &Start, _luck: &mut Luck) -> Self {
        let mut things = Things::new();
        let mut parts = if start.level.contains('/') { start.level.as_str() } else { START }.split_whitespace();
        for (row, line) in parts.next().unwrap_or("").split('/').take(8).enumerate() {
            let mut col = 0;
            for letter in line.chars() {
                if let Some(empty) = letter.to_digit(10) { col += empty as usize }
                else if let Some(kind) = "pnbrqk".find(letter.to_ascii_lowercase()).filter(|_| col < 8) {
                    things.add_piece(kind as u8, letter.is_lowercase() as u8, Spot::Field(BOARD.field(col, 7 - row)));
                    col += 1;
                }
            }
        }
        let first = (parts.next() == Some("b")) as Seat;
        let stands = |field, kind, side| things.piece(field) == Some(Piece { kind, side });
        let may = parts.next().unwrap_or("");
        let castle = |letter, king, rook, side| may.contains(letter) && stands(king, KING, side) && stands(rook, ROOK, side);
        let castles = [castle('K', 4, 7, 0), castle('Q', 4, 0, 0), castle('k', 60, 63, 1), castle('q', 60, 56, 1)];
        let passing = parts.next().and_then(|name| (0..BOARD.len()).find(|field| BOARD.name(*field) == name));
        let quiet = parts.next().and_then(|moves| moves.parse().ok()).unwrap_or(0);
        let mut rules = Rules { things, turns: Turns::new(2, first, ()), castles, passing, quiet, came: Vec::new() };
        rules.came.push(rules.position());
        rules
    }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { self.turns.now() }
    fn moves(&self) -> Vec<Move> { self.legal().collect() }

    fn play(&mut self, mv: &Move, _luck: &mut Luck) {
        let pawn = self.things.piece(mv.from).is_some_and(|piece| piece.kind == PAWN);
        let mut things = self.things.clone();
        let for_ever = self.put(&mut things, mv);
        self.things = things;
        (self.quiet, self.passing) = (if for_ever { 0 } else { self.quiet + 1 }, None);
        if for_ever { self.came.clear() }
        let ends = [[4, 7], [4, 0], [60, 63], [60, 56]];
        self.castles.iter_mut().zip(ends).filter(|(_, ends)| ends.contains(&mv.from) || ends.contains(&mv.to)).for_each(|(may, _)| *may = false);
        self.turns.next(());
        if pawn && mv.from.abs_diff(mv.to) == 16 {
            // Only when somebody could take it: else it is the same position as without.
            let other = Some(Piece { kind: PAWN, side: self.side() });
            let beside = [-1, 1].iter().any(|right| BOARD.step(mv.to, *right, 0).and_then(|at| self.things.piece(at)) == other);
            self.passing = beside.then_some((mv.from + mv.to) / 2);
        }
        self.came.push(self.position());
    }
    fn end(&self) -> Option<End> {
        if self.legal().next().is_none() {
            return Some(if self.check() { End::won([self.turns.left_of(self.turn())]) } else { End::Draw });
        }
        let again = self.came.iter().filter(|key| Some(*key) == self.came.last()).count() >= 3;
        let few = self.on_board().count() < 4 && self.on_board().all(|(_, piece)| matches!(piece.kind, KING | KNIGHT | BISHOP));
        (self.quiet >= 100 || again || few).then_some(End::Draw)
    }
    fn gesture(&self, mv: &Move) -> Gesture {
        let Some(id) = self.things.top(Spot::Field(mv.from)) else { return Gesture::click_spot(Spot::Field(mv.from)) };
        let drag = Gesture::drag(id, Spot::Field(mv.to));
        match mv.becomes {
            Some(KNIGHT) => drag.then(Touch::Button("Knight")),
            Some(BISHOP) => drag.then(Touch::Button("Bishop")),
            Some(ROOK) => drag.then(Touch::Button("Rook")),
            Some(_) => drag.then(Touch::Button("Queen")),
            None => drag,
        }
    }
    fn say(&self, mv: &Move, after: &Self, _who: &Names) -> String {
        let name = |field| self.things.piece(field).map_or("piece", |piece| Self::PIECES[piece.kind as usize]);
        let (what, to) = (name(mv.from), BOARD.name(mv.to));
        let mut text = match what {
            "king" if mv.from.abs_diff(mv.to) == 2 => "castled".to_string(),
            _ if after.quiet == 0 && self.things.count(Spot::Side(self.turn())) < after.things.count(Spot::Side(self.turn())) => format!("took on {to} with the {what}"),
            _ => format!("moved the {what} to {to}"),
        };
        if let Some(kind) = mv.becomes { text += &format!(", now a {}", Self::PIECES[kind as usize]) }
        if after.check() { text += if after.end().is_some() { ", mate" } else { ", check" } }
        text
    }
    fn task(&self, _who: &Names) -> String {
        if self.check() { "Your king is in check. Help him" } else { "Move a piece" }.into()
    }
    fn why_not(&self, _seat: Seat, touch: Touch, _who: &Names) -> Option<String> {
        let Touch::Thing(id) = touch else { return None };
        let mine = matches!(self.things.what(id), What::Piece(piece) if piece.side == self.side());
        Some(if !mine { "That is not your piece" } else if self.check() { "Your king would still be in check" } else { "That piece cannot move now" }.into())
    }
    fn worth(&self, seat: Seat) -> f32 {
        let end = self.on_board().filter(|(_, piece)| piece.kind != PAWN).count() < 8;
        let sum: f32 = self.on_board().map(|(field, piece)| {
            let (col, row) = BOARD.at(field);
            let middle = 3.5 - (col as f32 - 3.5).abs().max((row as f32 - 3.5).abs());
            let gone = if piece.side == 0 { row } else { 7 - row } as f32;
            let value = match piece.kind {
                PAWN => 1.0 + 0.02 * gone * gone * if end { 2.0 } else { 1.0 } + 0.06 * middle,
                KNIGHT => 3.0 + 0.12 * middle,
                BISHOP => 3.2 + 0.07 * middle,
                ROOK => 5.0 + if gone == 6.0 { 0.3 } else { 0.0 },
                QUEEN => 9.5 + 0.02 * middle,
                _ => if end { 0.12 * middle } else { -0.15 * gone.min(3.0) - 0.05 * middle },
            };
            if piece.side as Seat == seat { value } else { -value }
        }).sum();
        (sum / 40.0).clamp(-0.98, 0.98)
    }
}

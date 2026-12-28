//! What a game has to say about itself.
use crate::{word, words, Board, Gesture, Lang, Luck, Names, Paint, Seat, Start, Things, Touch, MOST_SEATS};
use std::fmt::Debug;

/// Who has won, when it is over.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum End {
    /// These seats (one bit each) have won, the others have not.
    Won(u8),
    /// These have lost, the others have not.
    Lost(u8),
    Draw,
}

impl End {
    pub fn won(seats: impl IntoIterator<Item = Seat>) -> Self {
        End::Won(bits(seats))
    }
    pub fn lost(seats: impl IntoIterator<Item = Seat>) -> Self {
        End::Lost(bits(seats))
    }
    /// 1 for a win, 0.5 for a draw, 0 for a loss.
    pub fn result(self, seat: Seat) -> f32 {
        let has = |bits: u8| bits & bit(seat) != 0;
        match self {
            End::Won(bits) => has(bits) as u8 as f32,
            End::Lost(bits) => !has(bits) as u8 as f32,
            End::Draw => 0.5,
        }
    }
}

fn bits(seats: impl IntoIterator<Item = Seat>) -> u8 {
    seats.into_iter().fold(0, |all, seat| all | bit(seat))
}

pub(crate) fn bit(seat: Seat) -> u8 {
    if seat < MOST_SEATS { 1 << seat } else { 0 }
}

/// A whole game. The struct that has this is the state of one round: a [`Things`] with everything on the table, whose
/// turn it is, and a few numbers. It is copied many times while the computer thinks, so it holds no pictures and no names.
///
/// All chance comes from `luck`, and only in `begin` and `play`. The same moves must always give the same round.
pub trait Game: Clone + Send + Sync + 'static {
    /// One decision: `enum Move { Draw(Id), Lay(Id, Spot), Pass }`.
    type Move: Clone + PartialEq + Debug + Send + Sync + 'static;

    /// The names of the kinds of pieces: `Piece { kind: 0, .. }` is the first one. The model is looked for by them.
    const PIECES: &'static [&'static str] = &["piece"];
    /// The colours of the sides.
    const SIDES: &'static [&'static str] = &["white", "black"];
    /// The pictures of the game's own cards, for `Card::own`: "cat", "tree".
    const PICTURES: &'static [&'static str] = &[];
    /// The rules for the player, one short sentence each; the page "Rules" shows them.
    const RULES: &'static [&'static str];

    fn board() -> Board {
        Board::None
    }
    /// The colour of a field. The usual ones are light and dark in turn on a grid, and light on every other board.
    fn paint(field: usize) -> Paint {
        match Self::board() {
            Board::Grid(grid) if grid.dark(field) => Paint::Dark,
            _ => Paint::Light,
        }
    }

    /// A new round: put everything on the table, shuffle, deal.
    fn begin(start: &Start, luck: &mut Luck) -> Self;
    fn things(&self) -> &Things;
    fn things_mut(&mut self) -> &mut Things;
    /// Whose turn it is.
    fn turn(&self) -> Seat;
    /// Everything this seat may do now. Never empty while the round goes on: who can do nothing passes, and that is a move too.
    fn moves(&self) -> Vec<Self::Move>;
    /// Does one of these moves.
    fn play(&mut self, mv: &Self::Move, luck: &mut Luck);
    /// `None` while it goes on. A round that could go on for ever needs a limit here.
    fn end(&self) -> Option<End>;
    /// What a person touches to make this move.
    fn gesture(&self, mv: &Self::Move) -> Gesture;

    /// The move for the list of moves, without the name that stands before it, and so that it fits "you" as well as "Nell":
    /// "rolled a 5", "drew from Jo", "knight takes f7"; in German "eine 5 gewürfelt". Everybody reads it, so it never tells a
    /// hidden card. `after` is the state after the move. "" is no line at all.
    fn say(&self, mv: &Self::Move, after: &Self, who: &Names) -> String;
    /// What the player at the PC should do now: "Draw a card from Nell".
    fn task(&self, who: &Names) -> String;
    /// Why touching this does nothing: "You must follow hearts". `None`: the usual words.
    fn why_not(&self, _seat: Seat, _touch: Touch, _who: &Names) -> Option<String> {
        None
    }
    /// The last sentence. The usual one says who has won.
    fn verdict(&self, end: End, start: &Start) -> String {
        usual_verdict(end, start)
    }
    /// What stands beside the name: points, marks, tricks.
    fn points(&self, _seat: Seat) -> Option<i32> {
        None
    }

    /// How well it stands for a seat, -1 to 1, while it goes on. With it the opponent plays better and thinks shorter.
    fn worth(&self, _seat: Seat) -> f32 {
        0.0
    }
    /// How much the one whose turn it is likes this move, -1 to 1. It is a manner and no cleverness: Mia saves her eights, Ben
    /// throws his down at once. It decides among moves that are about as good, and a strong one gives in to it less.
    fn fancies(&self, _mv: &Self::Move) -> f32 {
        0.0
    }
    /// Whether the hidden cards could lie like this, for all this seat has noticed: who did not follow hearts has none.
    fn could_be(&self, _seat: Seat) -> bool {
        true
    }
}

fn usual_verdict(end: End, start: &Start) -> String {
    let (lang, names) = (start.lang, start.names());
    let people: Vec<Seat> = (0..start.seats()).filter(|seat| start.players[*seat].who == crate::Who::Person).collect();
    if end == End::Draw {
        return word("draw", lang).into();
    }
    if let [me] = people[..] {
        if end.result(me) > 0.5 {
            return word("you_win", lang).into();
        }
        // Where somebody else has won, the line says who: that it is lost stands above it already.
        if matches!(end, End::Lost(_)) {
            return word("you_lose", lang).into();
        }
    }
    let list = |bits: u8| -> Vec<&str> { (0..start.seats()).filter(|seat| bits & bit(*seat) != 0).map(|seat| names.of(seat)).collect() };
    let (name, who) = match end {
        End::Won(bits) => ("win", list(bits)),
        End::Lost(bits) => ("loses", list(bits)),
        End::Draw => ("draw", Vec::new()),
    };
    let name = match (name, who.len()) {
        ("win", 0..=1) => "wins",
        ("loses", 2..) => "lose",
        _ => name,
    };
    words::with(name, &joined(&who, lang), lang)
}

fn joined(names: &[&str], lang: Lang) -> String {
    match names {
        [first @ .., last] if !first.is_empty() => format!("{} {} {last}", first.join(", "), word("and", lang)),
        _ => names.concat(),
    }
}

//! Looking ahead in an open game for two, or alone: my move, your answer, my move.. (alpha and beta). It goes one move
//! deeper again and again until it has looked at enough.
//!
//! The line that is being looked at is a list of nodes and not a chain of calls, so it can stop after every single one.
use crate::think::{over, Went};
use crate::{Game, Luck, Seat, Strength};

const FAR: f32 = 10.0;
/// No line is longer.
const LONGEST: usize = 48;

pub(crate) struct Ahead<G: Game> {
    me: Seat,
    them: Option<Seat>,
    /// The table as it is, and the moves that are looked at, the best one of the last time first.
    first: Vec<Kid<G>>,
    /// The line, from my move on.
    line: Vec<Node<G>>,
    /// What each move is worth, from the deepest look that is over.
    values: Vec<Option<f32>>,
    now: Vec<Option<f32>>,
    depth: usize,
    deepest: usize,
    /// Every move gets its own value, not only the best: for those who do not always take the best.
    exact: bool,
    /// How many of the answers are not seen, and which.
    blind: (f32, u64),
    /// A move that was a good answer at this place of another line is tried first.
    good: Vec<Option<G::Move>>,
    /// How many moves were seen, and how many of them take something.
    loud: [u32; 2],
    says: bool,
    looked: usize,
}

struct Kid<G> {
    number: usize,
    game: G,
    value: f32,
    left: usize,
}

struct Node<G> {
    kids: std::vec::IntoIter<Kid<G>>,
    number: usize,
    mine: bool,
    best: f32,
    alpha: f32,
    beta: f32,
}

impl<G: Game> Ahead<G> {
    pub(crate) fn new(game: &G, moves: &[G::Move], me: Seat, strength: Strength, luck: &mut Luck) -> Self {
        let level = strength.number();
        let overlooks = [0.1, 0.02, 0.0][level];
        let never = luck.below(moves.len());
        let mut first: Vec<Kid<G>> = (0..moves.len()).filter(|number| *number == never || !luck.chance(overlooks))
            .map(|number| Kid { number, game: game.clone(), value: 0.0, left: 0 }).collect();
        luck.shuffle(&mut first); // of equal moves not always the same
        Ahead {
            me, them: None, first, line: Vec::new(), values: vec![None; moves.len()], now: vec![None; moves.len()], depth: 0,
            deepest: [2, 3, LONGEST][level], exact: strength != Strength::Strong, blind: ([0.2, 0.04, 0.0][level], luck.next()),
            good: vec![None; LONGEST + 1], loud: [0; 2], says: false, looked: 0,
        }
    }
    pub(crate) fn values(&self) -> &[Option<f32>] {
        &self.values
    }

    /// One node further.
    pub(crate) fn go(&mut self, more: bool, luck: &mut Luck) -> Went {
        self.looked = 0;
        if self.depth == 0 {
            if !self.make_first(luck) {
                return Went::Wrong;
            }
            return Went::On(self.first.len());
        }
        if !more && self.values.iter().any(Option::is_some) {
            // What this look has found until now counts when it has begun with the best one of the last time.
            if !self.exact && self.now.iter().any(Option::is_some) {
                self.values = std::mem::take(&mut self.now);
            }
            return Went::Ready;
        }
        let Some(node) = self.line.last_mut() else { return self.next_look() };
        let kid = if node.alpha < node.beta { node.kids.next() } else { None };
        let (alpha, beta) = (node.alpha, node.beta);
        let value = match kid {
            Some(kid) => match self.open(&kid.game, kid.number, alpha, beta, kid.left, luck) {
                Opened::Known(value) => Some((kid.number, value)),
                Opened::Node => None,
                Opened::Wrong => return Went::Wrong,
            },
            None => self.line.pop().map(|node| (node.number, node.best)),
        };
        if let Some((number, value)) = value {
            self.give(number, value);
        }
        Went::On(self.looked)
    }

    /// Plays every move once and orders them.
    fn make_first(&mut self, luck: &mut Luck) -> bool {
        let moves = self.first.first().map_or(Vec::new(), |kid| kid.game.moves());
        for kid in &mut self.first {
            let used = luck.used();
            let Some(mv) = moves.get(kid.number) else { return false };
            kid.game.play(mv, luck);
            if luck.used() != used {
                return false;
            }
            kid.value = match kid.game.end() {
                Some(end) => over(end, self.me, 0),
                None => kid.game.worth(self.me).clamp(-1.0, 1.0),
            };
            self.says |= kid.value != 0.0;
            self.values[kid.number] = Some(kid.value);
        }
        self.first.sort_by(|one, other| other.value.total_cmp(&one.value));
        self.depth = 1;
        true
    }
    /// One move deeper than the last time.
    fn next_look(&mut self) -> Went {
        if self.now.iter().any(Option::is_some) {
            self.values = std::mem::replace(&mut self.now, vec![None; self.values.len()]);
            let value = |number: usize| self.values[number].unwrap_or(-FAR);
            // The best one comes first; the others keep their order, for of them only a limit is known.
            let best = self.first.iter().map(|kid| kid.number).fold(self.first[0].number, |best, number| if value(number) > value(best) { number } else { best });
            if self.exact {
                self.first.sort_by(|one, other| value(other.number).total_cmp(&value(one.number)));
            } else {
                self.first.sort_by_key(|kid| kid.number != best);
            }
            let sure = |value: f32| value.abs() > 1.5;
            if self.depth >= self.deepest || sure(value(best)) || self.values.iter().flatten().all(|value| sure(*value)) {
                return Went::Ready;
            }
            if self.depth >= 2 && !self.says {
                return Went::Wrong; // the game does not say how it stands, and no end is near
            }
            self.depth += 1;
        } else if self.first.iter().all(|kid| kid.game.end().is_some()) {
            return Went::Ready;
        }
        let kids: Vec<Kid<G>> = self.first.iter().map(|kid| Kid { number: kid.number, game: kid.game.clone(), value: kid.value, left: self.depth - 1 }).collect();
        self.line.push(Node { kids: kids.into_iter(), number: 0, mine: true, best: -FAR, alpha: -FAR, beta: FAR });
        Went::On(1)
    }
    /// A value is known: it counts for the one who could choose it.
    fn give(&mut self, number: usize, value: f32) {
        let depth = self.line.len();
        let Some(node) = self.line.last_mut() else { return };
        if depth == 1 {
            if self.exact {
                self.now[number] = Some(value);
                return;
            }
            // Of what is not better than the best one only a limit is known, and it may be worse than that.
            self.now[number] = Some(if value > node.alpha { value } else { value.min(node.alpha) - 0.001 });
        }
        if node.mine {
            node.best = node.best.max(value);
            node.alpha = node.alpha.max(value);
        } else {
            node.best = node.best.min(value);
            node.beta = node.beta.min(value);
        }
    }

    /// Everything one can do in this position. `left`: so many moves are looked at from here on; with 0 only those that
    /// take something, else it would stop in the middle of an exchange.
    fn open(&mut self, game: &G, number: usize, alpha: f32, beta: f32, left: usize, luck: &mut Luck) -> Opened {
        let after = self.line.len();
        if let Some(end) = game.end() {
            return Opened::Known(over(end, self.me, after));
        }
        let turn = game.turn();
        let mine = turn == self.me;
        if !mine && *self.them.get_or_insert(turn) != turn {
            return Opened::Wrong; // three play
        }
        let (mut alpha, mut beta) = (alpha, beta);
        let mut moves = game.moves();
        if !mine && after == 1 && self.blind.0 > 0.0 {
            let blind = self.blind;
            moves.retain(|mv| !overlooks(mv, blind));
        }
        let mut best = if mine { -FAR } else { FAR };
        if moves.is_empty() || after >= LONGEST {
            return Opened::Known(self.worth(game));
        }
        if let Some(at) = self.good[after].as_ref().and_then(|good| moves.iter().position(|mv| mv == good)) {
            moves.swap(0, at);
        }
        let forced = moves.len() == 1;
        let takes = self.loud[1] * 2 < self.loud[0] || self.loud[0] < 300; // else every move changes something, and it says nothing
        let rest = if forced { left } else { left.saturating_sub(1) };
        let deep = after < (self.depth + 6).min(LONGEST);
        let mut stood = false;
        let mut kids: Vec<Kid<G>> = Vec::new();
        let was = game.things().loud();
        for (place, mv) in moves.iter().enumerate() {
            let (mut kid, used) = (game.clone(), luck.used());
            kid.play(mv, luck);
            self.looked += 1;
            if luck.used() != used {
                return Opened::Wrong; // chance
            }
            let loud = kid.things().loud() != was;
            self.loud[0] += 1;
            self.loud[1] += loud as u32;
            let known = if let Some(end) = kid.end() {
                self.says = true;
                over(end, self.me, after + 1)
            } else if left == 0 && !(loud && takes) && !forced {
                // Nobody has to take: he can leave it as it stands.
                if stood {
                    continue;
                }
                stood = true;
                self.worth(game)
            } else {
                let value = self.worth(&kid);
                if rest > 0 || deep && (forced || loud && takes) {
                    kids.push(Kid { number: place, game: kid, value, left: rest });
                    continue;
                }
                value
            };
            if mine {
                best = best.max(known);
                alpha = alpha.max(known);
            } else {
                best = best.min(known);
                beta = beta.min(known);
            }
            if alpha >= beta {
                self.good[after] = Some(mv.clone());
                return Opened::Known(best);
            }
        }
        if kids.is_empty() {
            return Opened::Known(best);
        }
        kids.sort_by(|one, other| if mine { other.value.total_cmp(&one.value) } else { one.value.total_cmp(&other.value) });
        self.line.push(Node { kids: kids.into_iter(), number, mine, best, alpha, beta });
        Opened::Node
    }
    fn worth(&mut self, game: &G) -> f32 {
        let worth = game.worth(self.me).clamp(-1.0, 1.0);
        self.says |= worth != 0.0;
        worth
    }
}

enum Opened {
    /// It is clear without looking further.
    Known(f32),
    /// Its moves stand at the end of the line now.
    Node,
    Wrong,
}

/// The same answer is overlooked after every move, as it is with people: they have not seen it at all.
fn overlooks<M: std::fmt::Debug>(mv: &M, (part, which): (f32, u64)) -> bool {
    let sum = format!("{mv:?}").bytes().fold(which, |sum, letter| crate::luck::mix(sum ^ letter as u64));
    Luck::new(sum).chance(part)
}

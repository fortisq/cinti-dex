//! The shortest way through a puzzle for one player: all positions after one move, then all after two, and so on.
use crate::think::Went;
use crate::{Game, Luck, Names, Start};
use std::collections::{HashMap, VecDeque};

pub(crate) struct Search<G> {
    root: u64,
    /// From which position, and with which move, each one was reached first.
    came: HashMap<u64, (u64, usize)>,
    waiting: VecDeque<(u64, G)>,
    pub(crate) way: Option<Vec<usize>>,
    first: G,
    /// Two positions with the same things are the same one, unless what the game says about them differs: a key that was taken and stands
    /// only in a field of the struct. Asked for only when no way was found without it: a game that counts its moves never comes twice to the same.
    fine: bool,
}

/// A position in one number.
fn key<G: Game>(game: &G, fine: bool) -> u64 {
    use std::hash::{DefaultHasher, Hash, Hasher};
    let things = game.things().key();
    if !fine {
        return things;
    }
    let (mut sum, seat) = (DefaultHasher::new(), game.turn());
    (things, seat, game.points(seat), game.worth(seat).to_bits(), format!("{:?}", game.moves()), game.task(&Names::default())).hash(&mut sum);
    sum.finish()
}

impl<G: Game> Search<G> {
    pub(crate) fn new(game: G) -> Self {
        let root = key(&game, false);
        Search { root, came: HashMap::new(), waiting: VecDeque::from([(root, game.clone())]), way: None, first: game, fine: false }
    }
    /// Looks at one position. `Wrong`: there is no way, or chance has a part in it.
    pub(crate) fn go(&mut self, luck: &mut Luck) -> Went {
        let Some((at_first, game)) = self.waiting.pop_front() else {
            if self.fine {
                return Went::Wrong;
            }
            // All was seen and nothing found: once more, and closer.
            let root = key(&self.first, true);
            (self.fine, self.root, self.waiting) = (true, root, VecDeque::from([(root, self.first.clone())]));
            self.came.clear();
            return Went::On(1);
        };
        if let Some(end) = game.end() {
            if end.result(game.turn()) <= 0.5 {
                return Went::On(1);
            }
            let (mut way, mut at) = (Vec::new(), at_first);
            while at != self.root {
                let (before, number) = self.came[&at];
                way.push(number);
                at = before;
            }
            way.reverse();
            self.way = Some(way);
            return Went::Ready;
        }
        let moves = game.moves();
        for (number, mv) in moves.iter().enumerate() {
            let (mut then, used) = (game.clone(), luck.used());
            then.play(mv, luck);
            if luck.used() != used {
                return Went::Wrong;
            }
            let next = key(&then, self.fine);
            if next != self.root && !self.came.contains_key(&next) {
                self.came.insert(next, (at_first, number));
                self.waiting.push_back((next, then));
            }
        }
        Went::On(moves.len())
    }
    pub(crate) fn positions(&self) -> usize {
        self.came.len()
    }
}

/// The shortest way to win for one player: the numbers of the moves. `None`: there is none among so many positions.
/// For puzzles: every level is proven before anybody plays it.
pub fn solve<G: Game>(start: &Start, most_positions: usize) -> Option<Vec<usize>> {
    let mut luck = Luck::new(start.seed);
    let mut first = G::begin(start, &mut luck);
    first.things_mut().note_steps(false);
    let mut search = Search::new(first);
    while search.positions() <= most_positions {
        match search.go(&mut luck) {
            Went::On(_) => {}
            Went::Ready => return search.way,
            Went::Wrong => return None,
        }
    }
    None
}

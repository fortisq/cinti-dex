//! The opponent. It is given the table as it might be for all its seat knows, never the true one, and it thinks in small
//! steps, so nothing has to wait for it.
//!
//! It finds out by itself how to think. When its seat knows everything, two play against each other and nothing hangs on
//! chance, it looks ahead ([`crate::ahead`]). With hidden cards or dice it plays the round to its end again and again, each
//! time with other hidden cards ([`crate::tree`]).
use crate::ahead::Ahead;
use crate::solve::Search;
use crate::tree::{Near, Tree};
use crate::{Game, Luck, Seat, Strength};
use std::time::{Duration, Instant};

/// Decides for one seat. `Send`, so it can think beside the picture. The same start gives the same answer, except on a PC
/// that is too slow for it: there it stops after [`Thinker::PATIENCE`] and takes the best it has found.
pub struct Thinker<G: Game> {
    game: G,
    seat: Seat,
    strength: Strength,
    luck: Luck,
    moves: Vec<G::Move>,
    /// How much it likes each of them, by its manner.
    likes: Vec<f32>,
    way: Way<G>,
    /// Positions it has looked at, and how many it may.
    spent: usize,
    most: usize,
    quick: bool,
    alone: bool,
    took: Duration,
}

enum Way<G: Game> {
    Begin,
    Ahead(Ahead<G>),
    Near(Near),
    Tree(Tree<G>),
    Solve(Search<G>),
    Done(usize),
}

/// What came of a small step.
pub(crate) enum Went {
    /// So many positions were looked at, and there is more to do.
    On(usize),
    Ready,
    /// This way of thinking does not fit the game.
    Wrong,
}

impl<G: Game> Thinker<G> {
    /// It never thinks longer than this for one move, however slow the PC is.
    pub const PATIENCE: Duration = Duration::from_secs(3);

    pub fn new(game: &G, strength: Strength, seed: u64) -> Self {
        let mut game = game.clone();
        let seat = game.turn();
        let moves = game.moves();
        let mut luck = Luck::new(seed);
        let things = game.things_mut();
        things.note_steps(false);
        if let Some(span) = [Some(5.0), Some(16.0), None][strength.number()] {
            things.fade(seat, span);
        }
        things.guess(seat, &mut luck); // from here on nobody has the true table any more
        let likes = moves.iter().map(|mv| game.fancies(mv).clamp(-1.0, 1.0)).collect();
        Thinker { game, seat, strength, luck, moves, likes, way: Way::Begin, spent: 0, most: 0, quick: false, alone: false, took: Duration::ZERO }
    }
    pub fn seat(&self) -> Seat {
        self.seat
    }
    /// It looks at a small part only and never at the clock: for a proof of many rounds.
    pub fn quick(mut self) -> Self {
        self.quick = true;
        self
    }
    /// Nobody plays against it: in a puzzle it looks for the way out, whatever its strength.
    pub(crate) fn alone(mut self, alone: bool) -> Self {
        self.alone = alone;
        self
    }
    /// The number of its move among `Round::moves`. Takes as long as it takes: call it beside the picture.
    pub fn think(mut self) -> usize {
        loop {
            if let Some(number) = self.step(2_000) {
                return number;
            }
        }
    }
    /// Thinks on, about so many positions, and says the move when it has one. A hundred take well under a millisecond in
    /// most games, so a picture can call it every time: `if let Some(number) = thinker.step(200) { .. }`.
    pub fn step(&mut self, positions: usize) -> Option<usize> {
        let (begin, until) = (Instant::now(), self.spent + positions.max(1));
        while self.spent < until {
            let went = match &mut self.way {
                Way::Done(number) => return Some(*number),
                Way::Begin => {
                    self.begin();
                    continue;
                }
                Way::Solve(_) if self.spent >= self.most => Went::Wrong,
                Way::Solve(search) => search.go(&mut self.luck),
                Way::Ahead(ahead) => ahead.go(self.spent < self.most, &mut self.luck),
                Way::Near(near) => near.go(&self.game, &self.moves, self.seat, &mut self.luck),
                Way::Tree(tree) => tree.go(&self.game, &self.moves, self.seat, self.most.saturating_sub(self.spent), &mut self.luck),
            };
            match went {
                Went::On(count) => self.spent += count.max(1),
                Went::Ready => self.way = Way::Done(self.best()),
                Went::Wrong if matches!(self.way, Way::Solve(_)) => self.look_ahead(),
                Went::Wrong => self.by_guessing(),
            }
        }
        self.took += begin.elapsed();
        if !self.quick && self.took > Self::PATIENCE {
            self.way = Way::Done(self.best());
        }
        if let Way::Done(number) = self.way { Some(number) } else { None }
    }
    /// The best move it knows until now, for somebody who does not want to wait any longer.
    pub fn best(&mut self) -> usize {
        // How much a move may be worse than it seems: people are not exact. In parts of the way from the usual to the best move.
        let slip = [0.3, 0.1, 0.0][self.strength.number()];
        let taste = Taste { likes: &self.likes, part: [0.9, 0.6, 0.2][self.strength.number()] };
        match &self.way {
            Way::Begin => 0,
            Way::Solve(search) => search.way.as_ref().and_then(|way| way.first().copied()).unwrap_or(0),
            Way::Done(number) => *number,
            Way::Ahead(ahead) => choose(ahead.values(), slip, taste, &mut self.luck),
            Way::Near(near) => choose(&near.values(), slip, taste, &mut self.luck),
            Way::Tree(tree) => choose(&tree.values(slip > 0.0), if slip > 0.0 { 0.3 } else { 0.0 }, taste, &mut self.luck),
        }
    }

    fn begin(&mut self) {
        if self.moves.len() < 2 {
            self.way = Way::Done(0);
        } else if !self.game.things().open_to(self.seat) {
            self.by_guessing();
        } else if self.alone {
            self.most = 60_000;
            self.way = Way::Solve(Search::new(self.game.clone()));
        } else {
            self.look_ahead();
        }
    }
    fn look_ahead(&mut self) {
        self.most = self.spent + if self.quick { 5_000 } else { [6_000, 25_000, 100_000][self.strength.number()] };
        self.way = Way::Ahead(Ahead::new(&self.game, &self.moves, self.seat, self.strength, &mut self.luck));
    }
    fn by_guessing(&mut self) {
        let hidden = !self.game.things().open_to(self.seat);
        // The weak one thinks of the next moment only. When that says nothing it has to play on like the others.
        let near = self.strength == Strength::Easy && !matches!(self.way, Way::Near(_));
        self.most = self.spent + if self.quick { [600, 1_500, 3_000] } else { [1_000, 2_000, 30_000] }[self.strength.number()];
        self.way = if near { Way::Near(Near::new(&self.moves, hidden, &mut self.luck)) } else { Way::Tree(Tree::new(&self.game, &self.moves, hidden)) };
    }
}

/// How it stands for a seat when it is over, more than every `worth`: 2 to 3 is a win, the sooner the better.
pub(crate) fn over(end: crate::End, seat: Seat, after: usize) -> f32 {
    (end.result(seat) - 0.5) * (6.0 - 0.02 * after.min(100) as f32)
}

/// The manner of a player, and how much of the way from the usual to the best move he gives for it.
struct Taste<'a> {
    likes: &'a [f32],
    part: f32,
}

/// The number of the best move, or of one that seems as good to somebody who is not exact. `None`: it was overlooked.
fn choose(values: &[Option<f32>], slip: f32, taste: Taste, luck: &mut Luck) -> usize {
    let mut seen: Vec<f32> = values.iter().flatten().copied().collect();
    seen.sort_unstable_by(f32::total_cmp);
    let (Some(best), Some(usual)) = (seen.last(), seen.get(seen.len() / 2)) else { return 0 };
    let part = if *best > 2.0 { 0.0 } else { best - usual }; // nobody plays past a win he sees
    let (slip, likes) = (slip * part, taste.part * part + 0.0001);
    let mut found = (f32::MIN, 0);
    for (number, value) in values.iter().enumerate() {
        let Some(value) = value else { continue };
        let value = value + likes * taste.likes.get(number).copied().unwrap_or(0.0);
        let felt = if slip > 0.0 { value + slip * bell(luck) } else { value };
        if felt > found.0 {
            found = (felt, number);
        }
    }
    found.1
}

/// Mostly near 0, seldom beyond 2 and -2.
fn bell(luck: &mut Luck) -> f32 {
    let mut any = || luck.below(1 << 20) as f32 / (1 << 20) as f32;
    (any() + any() + any() - 1.5) * 2.0
}

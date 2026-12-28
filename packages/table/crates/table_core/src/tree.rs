//! Playing on with guesses: for games with hidden cards or dice, and for more than two.
use crate::think::Went;
use crate::{Game, Luck, Seat, Touch, MOST_SEATS};

/// The table as it might be. `could_be` may be hard to meet late in a round, so a guess that fitted leads to the next one.
fn guess<G: Game>(game: &G, seat: Seat, last: &mut Option<G>, luck: &mut Luck) -> G {
    let mut table = game.clone();
    for _ in 0..if last.is_some() { 6 } else { 300 } {
        table.things_mut().guess(seat, luck);
        if table.could_be(seat) {
            *last = Some(table.clone());
            return table;
        }
    }
    let Some(fits) = last else { return table };
    for _ in 0..24 {
        let mut other = fits.clone();
        other.things_mut().guess_on(seat, luck);
        if other.could_be(seat) {
            *fits = other;
        }
    }
    fits.clone()
}

/// Everybody goes on by chance, until it is over, or after so many decisions, or when it is this seat's turn again.
/// Says how many moves that were.
fn go_on<G: Game>(game: &mut G, most: usize, until: Option<Seat>, luck: &mut Luck) -> usize {
    let (mut chose, mut others) = (0, false);
    for played in 0..most * 4 {
        if game.end().is_some() {
            return played;
        }
        let moves = game.moves();
        let choice = moves.len() > 1;
        if chose >= most || choice && until == Some(game.turn()) && (others || played == 0) {
            return played;
        }
        let Some(mv) = moves.get(luck.below(moves.len())) else { return played };
        chose += choice as usize;
        others |= until != Some(game.turn());
        game.play(mv, luck);
    }
    most * 4
}

/// 0 to 1 for a seat, and whether the game has said anything. `fair`: what everybody gets of the end when all are equally
/// good, a half for two and a quarter for four. Without it, four at a table would be afraid of every end.
fn stands<G: Game>(game: &G, seat: Seat, fair: f32) -> (f32, bool) {
    match game.end() {
        Some(end) => (end.result(seat), true),
        None => {
            let worth = game.worth(seat).clamp(-1.0, 1.0);
            (fair + 0.9 * worth * if worth > 0.0 { 1.0 - fair } else { fair }, worth != 0.0)
        }
    }
}

// ---------------------------------------------------------------------------

/// What the weak one does: it tries each move and looks how it stands when its turn comes again. It sees what lies before
/// its nose and nothing of what follows.
pub(crate) struct Near {
    sums: Vec<Option<f32>>,
    hidden: bool,
    tried: usize,
    says: bool,
}

impl Near {
    const TRIES: usize = 12;

    pub(crate) fn new<M>(moves: &[M], hidden: bool, luck: &mut Luck) -> Self {
        let never = luck.below(moves.len());
        let sums = (0..moves.len()).map(|number| (number == never || !luck.chance(0.15)).then_some(0.0)).collect();
        Near { sums, hidden, tried: 0, says: false }
    }
    pub(crate) fn values(&self) -> Vec<Option<f32>> {
        self.sums.clone()
    }
    pub(crate) fn go<G: Game>(&mut self, game: &G, moves: &[G::Move], seat: Seat, luck: &mut Luck) -> Went {
        if self.tried == Self::TRIES {
            let mut said = self.sums.iter().flatten();
            let first = said.next();
            return if self.says || said.any(|value| Some(value) != first) { Went::Ready } else { Went::Wrong };
        }
        self.tried += 1;
        let table = if self.hidden { guess(game, seat, &mut None, luck) } else { game.clone() };
        let mut looked = 1;
        for (mv, sum) in moves.iter().zip(&mut self.sums) {
            let Some(sum) = sum else { continue };
            let mut then = table.clone();
            then.play(mv, luck);
            looked += 1 + go_on(&mut then, 10, Some(seat), luck);
            let (value, says) = stands(&then, seat, 0.5);
            self.says |= says;
            *sum += value / Self::TRIES as f32;
        }
        Went::On(looked)
    }
}

// ---------------------------------------------------------------------------

/// Plays the round on again and again, each time with other hidden cards and other dice, and comes back more often to what
/// went well before: for every seat that decides, from its own point of view.
pub(crate) struct Tree<G> {
    nodes: Vec<Vec<Branch>>,
    /// Its real moves. With guessed cards the rules may offer others at the same place; those are never an answer.
    real: usize,
    hidden: bool,
    last: Option<G>,
    rounds: usize,
    looked: usize,
    says: bool,
    /// What has come out for each seat: how often, the sum and the sum of the squares. What is much and what is little
    /// differs from game to game, and from the middle of a round to its end.
    came: [(f32, f32, f32); MOST_SEATS],
    /// Who has decided anything until now, and what came of the ends for all of them together.
    seats: u8,
    ends: (f32, f32),
}

struct Branch {
    /// Which move it is, as the one who makes it can name it: the same card at another place in the hand is the same move.
    mark: u64,
    tries: u32,
    /// How often it could have been chosen.
    offered: u32,
    sum: f32,
    squares: f32,
    node: usize,
}

impl<G: Game> Tree<G> {
    /// After so many more decisions it is asked how it stands, and how much the answer counts.
    const LOOKS: [(usize, f32); 4] = [(0, 0.6), (4, 0.24), (8, 0.1), (12, 0.06)];

    pub(crate) fn new(game: &G, moves: &[G::Move], hidden: bool) -> Self {
        let root = moves.iter().map(|mv| Branch::new(mark(game, mv))).collect();
        Tree { nodes: vec![root], real: moves.len(), hidden, last: None, rounds: 0, looked: 0, says: false, came: [(0.0, 0.0, 0.0); MOST_SEATS], seats: 0, ends: (2.0, 4.0) }
    }
    /// `any`: what was tried only now and then counts as well, because the one who asks is not exact anyway.
    pub(crate) fn values(&self, any: bool) -> Vec<Option<f32>> {
        let root = &self.nodes[0][..self.real];
        let most = root.iter().map(|branch| branch.tries).max().unwrap_or(0);
        let enough = if any { most / 8 } else { most / 2 }.max(1);
        root.iter().map(|branch| (branch.tries >= enough).then(|| branch.sum / branch.tries as f32)).collect()
    }
    /// With so many positions left, no other move can still come to as many tries as the best one.
    fn sure(&self, left: usize) -> bool {
        let mut tries: Vec<u32> = self.nodes[0][..self.real].iter().map(|branch| branch.tries).collect();
        tries.sort_unstable();
        let ahead = tries[tries.len() - 1] - tries[tries.len() - 2];
        ahead as usize > left / (self.looked / self.rounds).max(1)
    }
    /// One round to its end. `left`: so many positions it may still look at.
    pub(crate) fn go(&mut self, game: &G, moves: &[G::Move], seat: Seat, left: usize, luck: &mut Luck) -> Went {
        if self.rounds >= moves.len() * 2 && (left == 0 || self.rounds % 64 == 0 && self.sure(left)) {
            return Went::Ready;
        }
        self.rounds += 1;
        let mut table = if self.hidden { guess(game, seat, &mut self.last, luck) } else { game.clone() };
        let (mut node, mut way, mut looked) = (0, Vec::new(), 1);
        loop {
            if way.len() >= 40 || looked > 400 || table.end().is_some() {
                break;
            }
            let moves = table.moves();
            if moves.is_empty() {
                break;
            }
            looked += 1;
            if let [only] = &moves[..] {
                table.play(only, luck);
                continue;
            }
            let turn = table.turn().min(MOST_SEATS - 1);
            let (number, branch) = self.pick(node, &table, &moves, turn, luck);
            table.play(&moves[number], luck);
            way.push((node, branch, turn));
            let fresh = self.nodes[node][branch].tries == 0;
            if self.nodes[node][branch].node == 0 {
                self.nodes[node][branch].node = self.nodes.len();
                self.nodes.push(Vec::new());
            }
            node = self.nodes[node][branch].node;
            if fresh {
                break;
            }
        }
        // Then everybody plays on by chance, and the game is asked now and then how it stands: soon is surer, late sees
        // further. A game that says nothing is played to its end.
        let seats = way.iter().fold(0u8, |bits, one| bits | 1 << one.2);
        self.seats |= seats;
        let mut results = [0.0; MOST_SEATS];
        let mut left = 1.0;
        for (more, part) in if self.says || self.rounds < 4 { &Self::LOOKS[..] } else { &[(400, 1.0)] } {
            if *more > 0 {
                looked += go_on(&mut table, *more, None, luck);
            }
            let end = table.end();
            let over = end.is_some();
            if let Some(end) = end {
                let all = (0..MOST_SEATS).filter(|seat| self.seats & 1 << seat != 0);
                self.ends = (self.ends.0 + all.clone().map(|seat| end.result(seat)).sum::<f32>() / all.count().max(1) as f32, self.ends.1 + 1.0);
            }
            let fair = self.ends.0 / self.ends.1;
            let part = if over { left } else { *part };
            left -= part;
            for seat in (0..MOST_SEATS).filter(|seat| seats & 1 << seat != 0) {
                let (value, says) = stands(&table, seat, fair);
                self.says |= says && !over;
                results[seat] += value * part;
            }
            if over {
                break;
            }
        }
        for (node, branch, turn) in way {
            let result = results[turn];
            let came = &mut self.came[turn];
            *came = (came.0 + 1.0, came.1 + result, came.2 + result * result);
            let branch = &mut self.nodes[node][branch];
            branch.tries += 1;
            branch.sum += result;
            branch.squares += result * result;
        }
        self.looked += looked;
        Went::On(looked)
    }
    /// What this player tries now: something new, or what has gone well, or what was tried too seldom to know.
    fn pick(&mut self, node: usize, table: &G, moves: &[G::Move], turn: Seat, luck: &mut Luck) -> (usize, usize) {
        let mut found: Vec<(usize, usize)> = Vec::with_capacity(moves.len());
        for (number, mv) in moves.iter().enumerate() {
            let mark = mark(table, mv);
            let there = &mut self.nodes[node];
            let branch = there.iter().position(|branch| branch.mark == mark).unwrap_or_else(|| {
                there.push(Branch::new(mark));
                there.len() - 1
            });
            if !found.iter().any(|one| one.1 == branch) {
                there[branch].offered += 1;
                found.push((number, branch));
            }
        }
        let there = &self.nodes[node];
        let new: Vec<_> = found.iter().copied().filter(|one| there[one.1].tries == 0).collect();
        if !new.is_empty() {
            return new[luck.below(new.len())];
        }
        // How far the results lie apart here says how much a small difference means.
        let apart = |(count, sum, squares): (f32, f32, f32)| (squares / count - (sum / count).powi(2)).max(0.0);
        let here = found.iter().map(|one| &there[one.1]).fold((0.0, 0.0, 0.0), |all, one| (all.0 + one.tries as f32, all.1 + one.sum, all.2 + one.squares));
        let wide = 3.5 * ((here.0 * apart(here) + 4.0 * apart(self.came[turn])) / (here.0 + 4.0)).sqrt().max(0.0003);
        let hope = |one: &(usize, usize)| {
            let branch = &there[one.1];
            let tries = branch.tries as f32;
            branch.sum / tries / wide + 0.6 * ((branch.offered as f32).ln().max(0.0) / tries).sqrt()
        };
        found.iter().copied().max_by(|one, other| hope(one).total_cmp(&hope(other))).unwrap_or((0, 0))
    }
}

impl Branch {
    fn new(mark: u64) -> Self {
        Branch { mark, tries: 0, offered: 0, sum: 0.0, squares: 0.0, node: 0 }
    }
}

/// A move by what its player touches for it. A card he knows is its suit and rank; one he does not know is only the third
/// from the left.
fn mark<G: Game>(game: &G, mv: &G::Move) -> u64 {
    let (things, turn, gesture) = (game.things(), game.turn(), game.gesture(mv));
    let one = |touch: &Touch| crate::luck::mix(match touch {
        Touch::Thing(id) => things.mark(turn, *id),
        Touch::Spot(spot) => crate::Things::mark_spot(*spot),
        Touch::Button(words) => words.bytes().fold(7, |sum, letter| crate::luck::mix(sum ^ letter as u64)),
    });
    if gesture.any_order {
        gesture.touches.iter().fold(1, |sum, touch| sum.wrapping_add(one(touch)))
    } else {
        gesture.touches.iter().fold(2, |sum, touch| crate::luck::mix(sum ^ one(touch)))
    }
}

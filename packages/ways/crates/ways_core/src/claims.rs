//! Right of way where there is no room for two: whoever wants through claims the whole narrow piece first.
//! Those who go the same way share it, those from the other side wait before it, and after a while the
//! direction changes. Nobody ever meets in the middle.
use crate::geo::*;
use crate::search::*;
use std::collections::BTreeMap;

/// Seconds one side may go on letting new ones in while the other side waits: people, vehicles.
const PATIENCE: [f32; 2] = [4.0, 9.0];
/// Whoever still waits says so at least this often.
const STILL: f32 = 0.6;
/// A piece that nobody has been in for so long goes to whoever asks.
const EMPTY: f32 = 2.0;

/// Those who wait on one side of it.
#[derive(Clone, Copy)]
struct Side {
    dir: V2,
    from: f32,
    seen: f32,
}
#[derive(Clone, Copy)]
struct Claim {
    held: u16,
    /// So many of those who hold it have left it behind them and are still further on in the same narrow piece.
    left: u16,
    dir: V2,
    /// Since when this direction has had it, and when somebody was last in it.
    turn: f32,
    last: f32,
    wait: [Side; 2],
    /// When somebody last went in or came out at the other end.
    passed: f32,
}
const NOBODY: Side = Side { dir: V2::ZERO, from: 0.0, seen: -9.0 };
const FREE: Claim = Claim { held: 0, left: 0, dir: V2::ZERO, turn: -9.0, last: -9.0, wait: [NOBODY; 2], passed: -9.0 };

fn same(a: V2, b: V2) -> bool {
    a.dot(b) >= 0.3
}
impl Claim {
    /// Whoever holds it is well past it: a long street is not closed at its beginning until he is out at its far end.
    fn past(&self) -> bool {
        self.left >= self.held
    }
}

pub(crate) struct Claims {
    /// Only the places somebody has claimed: a large map costs nothing.
    table: BTreeMap<u32, Claim>,
    patience: f32,
}

impl Claims {
    pub fn new(walks: bool) -> Claims {
        Claims { table: BTreeMap::new(), patience: PATIENCE[usize::from(!walks)] }
    }
    /// Takes a narrow piece when nobody comes the other way and nobody there has waited longer.
    pub fn take(&mut self, run: &mut Run, now: f32) -> bool {
        if run.held {
            return true;
        }
        if run.since == 0.0 {
            run.since = now;
        }
        let free = self.may(run, now);
        for (cell, dir) in &run.cells {
            let claim = self.table.entry(*cell).or_insert(FREE);
            if free {
                if claim.held == 0 || !same(claim.dir, *dir) {
                    (claim.dir, claim.turn) = (*dir, now);
                }
                claim.held = claim.held.saturating_add(1);
                continue;
            }
            // Its own side of the two; an old entry of nobody is used anew.
            let place = (0..2)
                .find(|n| claim.wait[*n].seen > now - STILL && same(claim.wait[*n].dir, *dir))
                .or_else(|| (0..2).find(|n| claim.wait[*n].seen <= now - STILL));
            if let Some(place) = place {
                let side = &mut claim.wait[place];
                if side.seen <= now - STILL {
                    *side = Side { dir: *dir, from: run.since, seen: now };
                }
                side.seen = now;
                side.from = side.from.min(run.since);
            }
        }
        run.held = free;
        free
    }
    /// It could have it now.
    pub fn may(&self, run: &Run, now: f32) -> bool {
        let since = if run.since == 0.0 { now } else { run.since };
        let (mut others, mut mine, mut turn, mut last, mut held) = (f32::MAX, since, -9.0f32, -9.0f32, false);
        for (cell, dir) in &run.cells {
            let Some(claim) = self.table.get(cell) else { continue };
            if claim.held > 0 && (!claim.past() || same(claim.dir, *dir)) {
                if !same(claim.dir, *dir) {
                    return false;
                }
                held = true;
                turn = turn.max(claim.turn);
            }
            last = last.max(claim.last);
            for side in claim.wait.iter().filter(|side| side.seen > now - STILL) {
                if same(side.dir, *dir) {
                    mine = mine.min(side.from);
                } else {
                    others = others.min(side.from);
                }
            }
        }
        if others == f32::MAX {
            return true;
        }
        if held {
            // Its side is having its turn.
            now - turn.max(others) < self.patience
        } else {
            mine <= others || now - last > EMPTY
        }
    }

    /// Somebody stands in it already: it is his, whoever had it. The others look again whether they still have it.
    pub fn force(&mut self, run: &mut Run, now: f32) {
        for (cell, dir) in &run.cells {
            let claim = self.table.entry(*cell).or_insert(FREE);
            if claim.held == 0 || !same(claim.dir, *dir) {
                (claim.dir, claim.turn) = (*dir, now);
            }
            if !run.held {
                claim.held = claim.held.saturating_add(1);
            }
        }
        run.held = true;
    }
    /// It had it, but somebody was in it who came the other way.
    pub fn lost(&self, run: &Run) -> bool {
        run.ahead().iter().any(|(cell, dir)| self.table.get(cell).is_some_and(|claim| !same(claim.dir, *dir)))
    }
    /// It has come so far that it needs nothing more of what lies further than `rest` metres before its end.
    pub fn leaves(&mut self, run: &mut Run, rest: f32) {
        while run.held && run.rests.get(run.gone).is_some_and(|one| rest < *one) {
            if let Some(claim) = self.table.get_mut(&run.cells[run.gone].0) {
                claim.left += 1;
            }
            run.gone += 1;
        }
    }
    /// This one has come through.
    pub fn through(&mut self, run: &mut Run, now: f32) {
        if run.held {
            for (cell, _) in &run.cells {
                if let Some(claim) = self.table.get_mut(cell) {
                    claim.passed = now;
                }
            }
        }
        self.give(run, now);
    }
    pub fn enters(&mut self, run: &Run, now: f32) {
        for (cell, _) in &run.cells {
            if let Some(claim) = self.table.get_mut(cell) {
                claim.passed = now;
            }
        }
    }
    /// One after the other comes through: who stands before it stands in a queue.
    pub fn flows(&self, run: &Run, now: f32) -> bool {
        let lately = self.patience + 1.0;
        run.cells.iter().any(|(cell, _)| self.table.get(cell).is_some_and(|claim| now - claim.passed < lately))
    }
    pub fn give(&mut self, run: &mut Run, now: f32) {
        if !run.held {
            return;
        }
        run.held = false;
        for (number, (cell, _)) in run.cells.iter().enumerate() {
            if let Some(claim) = self.table.get_mut(cell) {
                claim.held = claim.held.saturating_sub(1);
                claim.left = claim.left.saturating_sub(u16::from(number < run.gone));
                claim.last = now;
            }
        }
        run.gone = 0;
    }
    pub fn give_all(&mut self, way: &mut Way, now: f32) {
        for run in &mut way.runs {
            self.give(run, now);
        }
    }
}

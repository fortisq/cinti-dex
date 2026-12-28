//! Never stuck in silence: sees who does not get on and why, helps step by step, and tells the game when
//! nothing helps. Also: making room for a friend and coming back.
use crate::crowd::*;
use crate::duty::Duty;
use crate::geo::*;
use crate::ground::*;
use crate::stands::nearest_line;
use std::cmp::Reverse;
use std::collections::BinaryHeap;

/// Seconds without getting nearer until the first help, and between the later ones (people, vehicles).
const FIRST: f32 = 1.0;
const NEXT: [f32; 2] = [1.1, 2.0];
/// The same while it waits for a way it has asked for.
const ASKING: f32 = 4.0;
/// A queue may take this long until it is looked at like being stuck.
const QUEUE: f32 = 14.0;
/// So many times it is helped until the game is told.
const TOLD_AFTER: u32 = 4;
/// After so many seconds about the same place the game is told in any case; and when it waits its turn.
const SILENT: f32 = 10.0;
const PATIENT: f32 = 20.0;
/// When so much was looked at in one step to help somebody, the next one is helped in the next step.
pub(crate) const HEAVY: i32 = 300;

impl Ways {
    /// Looks after one: has it arrived, does it get on, who has to be told.
    pub(crate) fn watch(&mut self, n: usize, dt: f32) {
        self.get_out(n);
        self.watch_clocks(n);
        if self.units[n].aside.is_some() {
            self.watch_aside(n, dt);
            return;
        }
        let (walks, sliding) = (self.units[n].kind.walks, self.units[n].free_to.is_some());
        // Nor is anybody stuck whom the game has slowed down to nothing.
        if !self.units[n].under_way || sliding || self.units[n].top() < 0.01 {
            return;
        }
        let Some(post) = self.units[n].post else { return };
        let unit = &self.units[n];
        let far = unit.at.dist(post);
        let slow = unit.vel.len() < unit.kind.speed * 0.35 + 0.3;
        // When others stand too near to the place, beside it is good enough.
        let near = match (walks, unit.tries) {
            (true, 0) => 0.18,
            (true, _) => 1.0,
            (false, 0..=1) => 0.55,
            // Half its length beside the place: nobody sees that.
            (false, _) => (unit.kind.length * 0.5).max(2.5),
        };
        if far < near && slow || far < near * 0.4 {
            self.arrive(n);
            return;
        }
        if unit.way.steps.is_empty() {
            // It waits for a way: that takes some steps at most. Without one it asks again by itself.
            if unit.asked.is_none() && self.now > unit.again {
                self.units[n].again = self.now + 3.0;
                self.choose_again(n);
                self.ask(n, false);
            }
            return;
        }
        let rest = self.rest_of(n);
        if !walks && rest < 40.0 && (self.tick + n as u32) % 20 == 0 && self.heavy < HEAVY && self.units[n].duty == Duty::None && self.is_taken(n) {
            // Somebody stands there: another place near the point at once, before it queues for that one.
            let wish = self.units[n].wish;
            if let Some(other) = self.other_place(n, wish).filter(|other| other.at.dist(wish) < 60.0) {
                self.take_place(n, other);
                self.ask(n, false);
                return;
            }
        }
        if !walks && self.gives_up(n, rest, dt) {
            return;
        }
        let unit = &mut self.units[n];
        if unit.best == f32::MAX {
            // A new way: from here on it has to come nearer.
            unit.best = rest;
            // Whoever backed out first has to get past where it was stuck.
            unit.since = if unit.tries > 0 { unit.since.min(rest) } else { rest };
        }
        // Who is slow needs his time for that.
        let (step, piece) = if walks { (0.35f32, 2.5f32) } else { (0.5, 6.0) };
        if rest < unit.best - step.min(unit.top() * 0.5) {
            (unit.best, unit.slow, unit.jams) = (rest, 0.0, 0);
            unit.waited = (unit.waited - 0.5).max(0.0);
            let away = unit.told && unit.at.dist(unit.told_at) > if walks { 8.0 } else { 25.0 };
            if unit.tries > 0 && (away || rest < unit.since - piece.min(unit.top() * 4.0)) {
                // It really gets on again.
                unit.tries = 0;
                if unit.told {
                    unit.told = false;
                    self.news.push(News::Free(Id(n as u32, unit.age)));
                }
            }
            unit.state = if unit.told { unit.state } else { State::Going };
            return;
        }
        if rest > unit.best + 6.0 {
            // A longer way was chosen, or somebody pushed it back.
            unit.best = rest;
        }
        // It turns on the spot, or its wheels go back and forth: that is work, but not for ever.
        let busy = !walks && (unit.turning.abs() > 0.25 || unit.reverse > 0.0 || unit.back && unit.speed < -0.3);
        if busy && unit.waited < 6.0 {
            unit.waited += dt;
            return;
        }
        if unit.wedged > 0.8 {
            unit.wedged = 0.0;
            // In something, or caught between corners: neither forward nor back helps.
            let deep = self.stuck_in(n);
            let touches = self.touches_solid(n);
            let unit = &mut self.units[n];
            unit.jams = if touches { unit.jams.saturating_add(1) } else { 0 };
            let (tries, again) = (unit.tries, unit.jams >= 2);
            if deep && self.begin_free(n, 16.0) || tries % 4 != 1 && self.begin_rail(n, 24) || (tries >= 2 || again) && self.begin_free(n, 5.0) {
                return;
            }
            let unit = &mut self.units[n];
            unit.reverse = if unit.reverse > 0.0 { 0.0 } else { 2.5 };
        }
        // The one in front has to back out of a corner, and it stands right behind him: it makes room at once.
        if !walks && (self.tick + n as u32) % 10 == 0 && self.units[n].reverse <= 0.0 && self.units[n].asked.is_none() {
            if let Some(front) = self.units[n].front.map(|front| front as usize).filter(|front| self.backs_into(*front, n)) {
                if !self.units[front].holds {
                    self.units[n].reverse = 3.0;
                    return;
                }
            }
        }
        // They are clearing the road for it.
        if self.is_first(n).is_some_and(|road| road.shut) {
            let unit = &mut self.units[n];
            unit.slow = (unit.slow - dt).max(0.0);
            if !matches!(unit.state, State::Stuck(_)) && unit.vel.len() < 0.3 {
                unit.state = State::Waiting;
            }
            return;
        }
        // Only now and then: who waits for whom.
        // Whoever is in its way makes it brake. When it wants to drive and cannot it hangs on something solid, and those who
        // walk past before it are no excuse for that.
        let hangs = !walks && self.units[n].jams >= 2 && self.units[n].front.is_none_or(|front| self.units[front as usize].kind.walks);
        let reason = if hangs { None } else { self.excused(n) };
        if reason.is_some() && !walks && (self.tick + n as u32) % 30 == 0 {
            if let Some(behind) = self.plugs(n) {
                // First out of the way of those who come out.
                if self.step_aside(n, behind) || self.begin_out(n, behind) {
                    return;
                }
            }
        }
        if reason.is_some() && self.units[n].waited < QUEUE {
            let unit = &mut self.units[n];
            // As long as one after the other comes through, a queue may last.
            unit.waited += if reason == Some(true) { 0.0 } else { dt };
            unit.slow = (unit.slow - dt).max(0.0);
            if !matches!(unit.state, State::Stuck(_)) && unit.vel.len() < 0.3 {
                unit.state = State::Waiting;
            }
            return;
        }
        let unit = &mut self.units[n];
        unit.slow += dt;
        if unit.state == State::Waiting {
            unit.state = State::Going;
        }
        // Two vehicles nose to nose: the one without right of way backs off at once. When that does not settle it, the
        // stronger kinds of help have their turn.
        if !walks && self.units[n].tries < 3 && self.units[n].slow > 0.5 && self.units[n].reverse <= 0.0 && self.units[n].asked.is_none() {
            if let Some(front) = self.units[n].front.map(|front| front as usize) {
                let other = &self.units[front];
                let mutual = other.front == Some(n as u32) && !other.kind.walks && other.drives() && other.reverse <= 0.0;
                if mutual && self.seen[n].weight < self.seen[front].weight {
                    let unit = &mut self.units[n];
                    (unit.slow, unit.reverse) = (0.0, 3.0);
                    unit.tries += 1;
                    self.ask(n, true);
                    return;
                }
            }
        }
        // One who has parked there does not go away by himself: there is nothing to wait for.
        let parked = !walks && self.units[n].front.is_some_and(|front| {
            let front = &self.units[front as usize];
            !front.drives() && front.aside.is_none()
        });
        let unit = &mut self.units[n];
        // Whoever has asked for a way waits for it, but not for ever: asking again and again is being stuck too.
        let limit = if unit.asked.is_some() { ASKING } else if unit.tries == 0 || parked { FIRST } else { NEXT[usize::from(!walks)] };
        if unit.slow > limit && self.heavy < HEAVY {
            unit.slow = 0.0;
            unit.waited = 0.0;
            unit.tries += 1;
            self.help(n);
        }
    }

    /// Alone before its place it drives to and fro and gets no nearer, though the net says that there is a way in: it takes
    /// another place then, one with room all round.
    fn gives_up(&mut self, n: usize, rest: f32, dt: f32) -> bool {
        /// So long, and only so near to its place: farther away it may be a knot on the way.
        const LONG: f32 = 45.0;
        const NEAR: f32 = 30.0;
        /// Whoever is so near may be the reason; then other help is the right one.
        const ALONE: f32 = 16.0;
        let at = self.units[n].at;
        let waits = self.wheels.near(at, ALONE).any(|other| other as usize != n && self.seen[other as usize].at.dist(at) < ALONE);
        let unit = &mut self.units[n];
        if rest < unit.nearest.0 - 1.0 {
            unit.nearest = (rest, self.now);
        } else if waits {
            // That is the others' fault.
            unit.nearest.1 += dt;
        }
        if self.now - unit.nearest.1 < LONG || rest > NEAR || unit.duty != Duty::None {
            return false;
        }
        (unit.nearest, unit.roomy) = ((f32::MAX, self.now), true);
        self.next_place(n)
    }

    /// It stands for a good reason: a narrow piece is taken, or the one in front of it (or in front of that
    /// one, and so on) moves or has such a reason. A ring of people who wait for each other is none.
    /// Some(true): and it is a queue in which one after the other gets through.
    pub(crate) fn excused(&self, n: usize) -> Option<bool> {
        let mut here = n;
        for _ in 0..24 {
            let unit = &self.units[here];
            if here != n && (unit.kind.walks || unit.aside.is_some()) && self.waits_for(here, n) {
                return None;
            }
            // Before a door through which one after the other goes.
            let enemy = here != n && unit.side != self.units[n].side;
            if let Some(run) = unit.way.runs.get(unit.run).filter(|_| !enemy) {
                let before = self.rest_of(here) - unit.way.steps[run.from].rest;
                let near = if unit.kind.walks { 9.0 } else { 40.0 };
                let claims = &self.claims[usize::from(!unit.kind.walks)];
                if before > -1.0 && before < near && claims.flows(run, self.now) {
                    // A vehicle that could drive on, but for somebody parked or somebody who waits for it, is in no queue.
                    let alone = unit.front.is_none_or(|front| {
                        let front = &self.units[front as usize];
                        !front.drives() || front.front == Some(here as u32)
                    });
                    if unit.kind.walks || !alone || !run.held && !claims.may(run, self.now) {
                        return Some(true);
                    }
                }
            }
            if unit.holds && !enemy {
                return Some(false);
            }
            if here != n {
                // Nobody waits politely behind somebody of another side who does not move: the game has to know.
                let stands = unit.vel.len() < unit.kind.speed * 0.1;
                if !unit.drives() && unit.aside.is_none() || stands && unit.side != self.units[n].side {
                    return None;
                }
                let fast = unit.vel.len();
                let along = unit.vel.dot(self.units[n].want) > 0.0;
                // He goes on ahead of it, or walks across right before it.
                if fast > unit.kind.speed * 0.15 && along || unit.kind.walks && fast > unit.kind.speed * 0.4 {
                    return Some(false);
                }
            }
            match unit.front {
                Some(front) if front as usize != n && front as usize != here => here = front as usize,
                _ => return None,
            }
        }
        None
    }

    /// Some corner of this vehicle is right at something solid.
    fn touches_solid(&self, n: usize) -> bool {
        let unit = &self.units[n];
        let hull = Hull { at: unit.at, dir: V2::from_angle(unit.head), wide: unit.kind.half(), long: unit.kind.end() };
        self.ground.hull_gap(&hull, 0.3) < 0.1
    }
    /// Somebody on foot stands right at a vehicle that stands too.
    fn touches_wheels(&self, n: usize) -> bool {
        self.wheels.near(self.units[n].at, 1.0 + self.longest).any(|other| {
            let other = other as usize;
            other != n && self.units[other].alive && self.units[other].vel.len() < 0.1 && self.seen[n].apart(&self.seen[other]) < 0.12
        })
    }
    /// This vehicle has to drive back, stands, and that one is right behind it.
    fn backs_into(&self, who: usize, whom: usize) -> bool {
        let (unit, other) = (&self.units[who], &self.units[whom]);
        let back = unit.reverse > 0.0 || unit.way.steps.get(unit.on).is_some_and(|step| step.back);
        let looks = V2::from_angle(unit.head);
        !unit.kind.walks && unit.under_way && back && unit.vel.len() < 0.6
            && (other.at - unit.at).dot(looks) < -unit.kind.end() * 0.7
            && self.seen[who].apart(&self.seen[whom]) < 1.5
    }
    /// `who` stands before the very passage that `whom` still holds: when that one waits for him in turn, both
    /// would stand there for ever.
    fn waits_for(&self, who: usize, whom: usize) -> bool {
        let unit = &self.units[who];
        let Some(run) = unit.way.runs.get(unit.run).filter(|run| !run.held && unit.holds) else { return false };
        let meets = |(cell, dir): &(u32, V2)| run.cells.iter().any(|(other, way)| other == cell && way.dot(*dir) < 0.3);
        self.units[whom].way.runs.iter().any(|mine| mine.held && mine.ahead().iter().any(meets))
    }

    pub(crate) fn arrive(&mut self, n: usize) {
        // It was only sent near its point, and something is being opened just now: perhaps it can go on in a moment.
        let unit = &self.units[n];
        if unit.short >= 2.0 && self.now - unit.chosen < 1.5 && !self.ground.settled() {
            return;
        }
        // Between others and walls it turns into the line it was meant to stand on.
        let line = if self.units[n].kind.walks { None } else { self.has_to_stand(n, false) };
        self.drop_way(n);
        let id = self.id(n);
        let unit = &mut self.units[n];
        unit.under_way = false;
        unit.settle = line.map(|lines| nearest_line(lines, V2::from_angle(unit.head)).angle());
        unit.state = State::Arrived;
        unit.tries = 0;
        if unit.told {
            unit.told = false;
            self.news.push(News::Free(id));
        }
        // Who strolls or follows arrives again and again: the game hears only of those it has sent.
        if unit.duty == Duty::None && !unit.flees && !std::mem::take(&mut unit.returns) {
            self.news.push(News::Arrived(id));
        }
    }

    /// Step by step more: make room and go round, back off, another place, ask everybody, tell the game.
    fn help(&mut self, n: usize) {
        let tries = self.units[n].tries;
        let walks = self.units[n].kind.walks;
        // Who only strolls does not insist: it stands about here for a while and then picks another place.
        if tries >= 3 && matches!(self.units[n].duty, Duty::Wander { .. }) {
            self.halt(n, State::Arrived);
            return;
        }
        if walks && tries >= 4 && self.now - self.units[n].anchor.1 > 6.0 && self.touches_wheels(n) && self.begin_squeeze(n) {
            return;
        }
        let front = self.units[n].front.map(|front| front as usize);
        let rest = self.rest_of(n);
        let room = self.room_of(n);
        self.shut_off(n);
        // A friend who stands at the goal or before it: he moves up, or the places are changed.
        if let Some(front) = front {
            if self.swap_places(n, front, rest) {
                return;
            }
            self.make_way(front, n);
        }
        let anew = !walks && !self.units[n].roomy && tries % 4 == 3 && self.units[n].duty == Duty::None && self.units[n].later == 0;
        if tries >= 2 && !anew && self.units[n].duty == Duty::None {
            self.choose_nearer(n);
        }
        if anew {
            // From the beginning, as if it were sent again.
            let (id, wish, face) = (self.id(n), self.units[n].wish, self.units[n].face);
            let (told, at, tries, since) = (self.units[n].told, self.units[n].told_at, self.units[n].tries, self.units[n].since);
            self.go(&[id], wish, face, false);
            self.heavy += HEAVY;
            let unit = &mut self.units[n];
            (unit.told, unit.told_at, unit.tries, unit.since) = (told, at, tries, since);
            return;
        }
        let post = self.units[n].post.unwrap_or(self.units[n].at);
        // Those who are there already stand all round: here is as good as the place in their middle.
        let me = self.units[n].at;
        let far = me.dist(post);
        let enough = if walks { tries >= 2 && far < 7.0 } else { tries >= 4 && far < room * if tries < 8 { 1.5 } else { 3.0 } };
        if enough && self.units[n].gate.is_none() && self.good_to_stand(n) {
            let crowd = self.live.iter().filter(|other| {
                let other = **other as usize;
                other != n && !self.units[other].under_way && self.units[other].at.dist(me) < room + self.room_of(other) + 1.5
            });
            if crowd.count() >= if tries >= 5 { 1 } else { 2 } {
                self.units[n].post = Some(me);
                self.arrive(n);
                return;
            }
        }
        // Before the next help: some of it takes effect at once, and somebody helped again and again would stay silent.
        self.tell(n);
        let taken = rest < room * 6.0 && self.live.iter().any(|other| {
            let other = *other as usize;
            other != n && !self.units[other].under_way && self.units[other].at.dist(post) < (room + self.room_of(other)) * 0.8
        });
        let taken = if walks { taken } else { rest < room * 6.0 && self.is_taken(n) };
        if taken || tries >= 3 && rest < room * 5.0 {
            // Later it does not look round the place it cannot get to, but where it stands.
            let here = if walks { tries >= 4 && far < room * 12.0 } else { tries >= 6 && far < room * 5.0 };
            let near = if here { me } else { post };
            if let Some(other) = self.other_place(n, near).filter(|other| other.at.dist(post) > 0.5 || tries < 4) {
                if other.at.dist(post) < 30.0_f32.max(if walks { room * 12.0 } else { 0.0 }) {
                    self.take_place(n, other);
                    self.ask(n, true);
                    return;
                }
            }
        }
        // Vehicles that have locked each other: one after the other backs out of the knot.
        if let Some(front) = front.filter(|front| !walks && tries >= 3 && !self.units[*front].kind.walks) {
            if self.begin_out(n, front) {
                return;
            }
        }
        match tries {
            1 => {
                if walks {
                    self.units[n].shove = 1.0;
                } else if front.is_some_and(|front| !self.units[front].drives() && self.seen[n].apart(&self.seen[front]) < 0.6) {
                    // Its nose is at one who has parked there: it takes a run-up.
                    self.units[n].reverse = 2.0;
                }
                self.ask_round(n);
            }
            2 => {
                let unit = &mut self.units[n];
                if walks {
                    unit.shove = 1.5;
                } else if unit.reverse <= 0.0 {
                    unit.reverse = 3.0;
                }
                self.ask(n, true);
            }
            _ => {
                if walks {
                    self.units[n].shove = 2.0;
                } else {
                    self.units[n].reverse = if tries % 2 == 0 { 4.0 } else { 0.0 };
                }
                self.clear_round(n);
                self.ask(n, true);
            }
        }
    }

    /// Whatever it does, waits for or is helped with: somebody who was sent somewhere and has not got away from here for so
    /// long is no longer kept from the game.
    fn watch_clocks(&mut self, n: usize) {
        let now = self.now;
        let unit = &mut self.units[n];
        let top = unit.top();
        let step = if unit.kind.walks { 1.5f32 } else { 3.0 };
        let step = step.min(top * 2.0);
        if !unit.under_way || unit.at.dist(unit.anchor.0) > step || top < 0.01 {
            unit.anchor = (unit.at, now);
        }
        if !unit.under_way || unit.at.dist(unit.base.0) > step * 4.0 || top < 0.01 {
            unit.base = (unit.at, now);
        }
        let (stands, about) = (now - unit.anchor.1, now - unit.base.1);
        // A vehicle that drives to and fro here because it gets another order again and again: it is led along the very
        // poses that were searched. All others get their help step by step.
        let alone = unit.told && !unit.kind.walks && unit.under_way && unit.front.is_none() && now - unit.chosen < 3.0;
        if alone && about > 8.0 && unit.free_to.is_none() && unit.aside.is_none() && (self.tick + n as u32) % 60 == 0 {
            self.begin_rail(n, 24);
            return;
        }
        if unit.told || stands < SILENT && about < PATIENT + SILENT || (self.tick + n as u32) % 30 != 0 {
            return;
        }
        // It waits its turn: that may take longer, and longest in a queue in which one after the other gets through.
        let most = match self.excused(n) {
            Some(true) => 2.0 * PATIENT,
            Some(false) => PATIENT,
            None => SILENT,
        };
        if stands < most && about < PATIENT + most {
            return;
        }
        self.units[n].tries = self.units[n].tries.max(1);
        self.say(n);
        if self.units[n].aside.is_some_and(|aside| self.now < aside.until) && self.units[n].free_to.is_none() {
            // It has made room for long enough.
            self.drop_way(n);
            let unit = &mut self.units[n];
            (unit.aside, unit.slow, unit.firm) = (None, 0.0, now + 12.0);
            self.ask(n, true);
        }
    }

    /// The game is told what is the matter, once; the state says so until it really gets on again.
    fn tell(&mut self, n: usize) {
        // That an enemy stands in the way is known soon: the game decides what to do about him.
        if self.units[n].tries >= if self.why(n) == Reason::Enemy { 2 } else { TOLD_AFTER } {
            self.say(n);
        }
    }
    fn say(&mut self, n: usize) {
        let reason = self.why(n);
        let id = self.id(n);
        let unit = &mut self.units[n];
        unit.state = State::Stuck(reason);
        unit.reason = reason;
        if !unit.told {
            unit.told = true;
            unit.told_at = unit.at;
            self.news.push(News::Stuck(id, reason));
        }
    }

    /// Again no step further, and nobody who could go away is in front: there its body does not fit through, whatever
    /// the net says. For a while its ways do not lead through there.
    fn shut_off(&mut self, n: usize) {
        let unit = &self.units[n];
        let walks = unit.kind.walks;
        let (far, still) = if walks { (0.8, 0.4) } else { (2.0, 0.8) };
        let moves = unit.front.is_some_and(|front| self.units[front as usize].under_way || self.units[front as usize].kind.walks);
        let same = unit.tries >= 3 && unit.at.dist(unit.helped) < still && !moves;
        let next = unit.way.steps.iter().skip(unit.on + 1).map(|step| step.at - unit.at).find(|to| to.len() > far);
        let at = unit.at;
        let unit = &mut self.units[n];
        unit.helped = at;
        if let Some(to) = next.filter(|_| same) {
            unit.shut.retain(|(_, until)| self.now < *until);
            unit.shut.push((at + to * (far / to.len()), self.now + 20.0));
        }
    }

    /// Not in a doorway, not on a bridge, not touching anything.
    fn good_to_stand(&self, n: usize) -> bool {
        let unit = &self.units[n];
        let narrow = unit.way.runs.iter().any(|run| {
            let steps = &unit.way.steps;
            let rest = self.rest_of(n);
            rest < steps[run.from].rest + 2.5 && rest > steps[run.to].rest - 2.5
        });
        !narrow && !self.stuck_in(n) && self.ground.surface(unit.at) != crate::kind::BRIDGE
    }

    /// The same while it is told already: with nobody right in front of it now it is still what it was.
    fn still_why(&self, n: usize) -> Reason {
        if self.units[n].front.is_none() { self.units[n].reason } else { self.why(n) }
    }
    fn why(&self, n: usize) -> Reason {
        match self.units[n].front.map(|front| &self.units[front as usize]) {
            Some(front) if front.side != self.units[n].side => Reason::Enemy,
            Some(_) => Reason::Crowd,
            None if self.units[n].kind.walks => Reason::Crowd,
            None => Reason::Wedged,
        }
    }

    /// The one in front has arrived and stands on the way to my place: he goes on to mine, I take his.
    fn swap_places(&mut self, n: usize, front: usize, rest: f32) -> bool {
        let (me, he) = (&self.units[n], &self.units[front]);
        if me.kind != he.kind || me.side != he.side || rest > 25.0 || he.hand.is_some() || he.aside.is_some_and(|aside| !aside.there) {
            return false;
        }
        let (Some(mine), Some(his)) = (me.post, he.post) else { return false };
        // Two who were sent by different orders only when these lead to the same place.
        if (me.group != he.group || me.group == u32::MAX) && mine.dist(his) > self.room_of(n) * 5.0 {
            return false;
        }
        // Worth it only when both ways become shorter together.
        let now = me.at.dist(mine) + he.at.dist(his);
        let more = if me.kind.walks { 1.0 } else { me.kind.length * 0.6 };
        if me.at.dist(his) + he.at.dist(mine) > now + more || me.at.dist(his) >= me.at.dist(mine) {
            return false;
        }
        self.units[n].post = Some(his);
        self.units[front].post = Some(mine);
        let (one, other) = (self.units[n].stand, self.units[front].stand);
        (self.units[n].stand, self.units[front].stand) = (other, one);
        for who in [n, front] {
            let unit = &mut self.units[who];
            unit.under_way = true;
            unit.aside = None;
            unit.state = State::Going;
            unit.best = f32::MAX;
            self.ask(who, true);
        }
        true
    }

    /// Everybody of the own side near by who does not get on either makes room.
    fn clear_round(&mut self, n: usize) {
        let at = self.units[n].at;
        let reach = if self.units[n].kind.walks { 3.0 } else { 16.0 };
        let near: Vec<usize> = self
            .live
            .iter()
            .map(|other| *other as usize)
            .filter(|other| *other != n && self.units[*other].kind.walks == self.units[n].kind.walks)
            .filter(|other| self.units[*other].at.dist(at) < reach && self.units[*other].vel.len() < 0.3)
            .take(6)
            .collect();
        for other in near {
            let pair = (self.id(other), self.id(n));
            if !self.asked_to_go.contains(&pair) {
                self.asked_to_go.push_back(pair);
            }
        }
    }
    /// Those who were asked to make room look for a place, one after the other.
    pub(crate) fn ask_to_go(&mut self) {
        while self.heavy < HEAVY {
            let Some((who, whom)) = self.asked_to_go.pop_front() else { return };
            if let (Some(who), Some(whom)) = (self.find(who), self.find(whom)) {
                if self.units[whom].under_way {
                    self.make_way(who, whom);
                }
            }
        }
    }

    /// Asks one of the own side to step out of the way of another. He comes back by himself.
    pub(crate) fn make_way(&mut self, who: usize, whom: usize) {
        let (he, me) = (&self.units[who], &self.units[whom]);
        if he.side != me.side || who == whom || he.hand.is_some() || he.free_to.is_some() || he.firm > self.now {
            return;
        }
        if he.top() < 0.01 {
            // The game wants him to stand there.
            return;
        }
        // He has made room for somebody already: once more only when he stands there now, but in the way of this one.
        if he.aside.is_some_and(|aside| !aside.there || he.kind.walks || !self.comes_by(whom, who, he.at)) {
            return;
        }
        // A vehicle on its way does not make room for people: they find a gap beside it.
        if he.under_way && !he.kind.walks && me.kind.walks {
            return;
        }
        // He has just been sent off himself and only waits for his way: he is gone in a moment.
        if he.under_way && !he.kind.walks && he.tries == 0 && he.asked.is_some() && he.way.steps.is_empty() {
            return;
        }
        // Nobody is sent out of a queue.
        if he.under_way && he.kind.walks && self.excused(who).is_some() {
            return;
        }
        // Two who are both under way: the one who has waited longer goes first.
        if he.under_way && self.seen[who].weight > self.seen[whom].weight {
            return;
        }
        let hard = !he.kind.walks && me.tries >= 3;
        if !self.step_aside(who, whom) && hard {
            // Nowhere right beside the way: then it drives out as far as it takes.
            self.begin_out(who, whom);
        }
    }

    fn step_aside(&mut self, who: usize, whom: usize) -> bool {
        let Some(to) = self.side_step(who, whom) else { return false };
        // He is beside the way already, but corner to corner the other cannot even swing out: then really away.
        let close = !self.units[who].kind.walks && self.units[who].at.dist(to) < 1.5 && self.seen[who].apart(&self.seen[whom]) < 0.8;
        if close && self.units[whom].tries >= if self.units[who].under_way { 3 } else { 1 } {
            return self.begin_out(who, whom);
        }
        self.drop_way(who);
        let unit = &mut self.units[who];
        if unit.post.is_none() {
            unit.post = Some(unit.at);
        }
        // Who has an order of his own does not make room for ever.
        let long = if unit.under_way { 9.0 } else { 25.0 };
        unit.aside = Some(Aside { to, whom: whom as u32, until: self.now + long, there: false });
        unit.state = State::Aside;
        unit.best = f32::MAX;
        (unit.slow, unit.waited, unit.reverse) = (0.0, 0.0, 0.0);
        self.ask(who, true);
        true
    }

    /// A vehicle waits before a narrow piece, but those who have it cannot come out, because it stands in their way:
    /// a ring in which everybody waits politely for ever. Gives back who stands right behind it.
    fn plugs(&self, n: usize) -> Option<usize> {
        let me = &self.units[n];
        let run = me.way.runs.get(me.run).filter(|run| me.holds && !run.held)?;
        for u in &self.live {
            let u = *u as usize;
            let one = &self.units[u];
            if u == n || one.kind.walks || !one.under_way || one.vel.len() > 0.3 || one.at.dist(me.at) > 80.0 {
                continue;
            }
            let meets = |(cell, dir): &(u32, V2)| run.cells.iter().any(|(other, way)| other == cell && way.dot(*dir) < 0.3);
            if !one.way.runs.iter().any(|other| other.held && other.ahead().iter().any(meets)) {
                continue;
            }
            let mut here = u;
            for _ in 0..12 {
                let Some(front) = self.units[here].front.map(|front| front as usize) else { break };
                if front == n {
                    return Some(here);
                }
                if front == u {
                    break;
                }
                here = front;
            }
        }
        None
    }

    /// The nearest place beside the way of `whom` where `who` is in nobody's way.
    fn side_step(&mut self, who: usize, whom: usize) -> Option<V2> {
        let (to, looks) = self.beside(who, whom);
        self.heavy += looks;
        to
    }
    /// The same, and how many squares it looked at.
    fn beside(&self, who: usize, whom: usize) -> (Option<V2>, i32) {
        let unit = &self.units[who];
        let net = &self.ground.nets[unit.net];
        let (mine, other) = (&self.seen[who], &self.seen[whom]);
        let (other_tail, other_nose, other_half) = (other.tail(), other.nose(), other.half);
        let Some(start) = net.nearest(unit.at, 8, |_| true) else { return (None, 0) };
        // His way for the next metres, and where he is.
        let ahead = &self.units[whom];
        let mut line: Vec<V2> = vec![other.at];
        line.extend(ahead.way.steps.iter().skip(ahead.on + 1).take(if net.walks { 12 } else { 40 }).step_by(if net.walks { 1 } else { 2 }).map(|step| step.at));
        if line.len() == 1 {
            line.push(ahead.post.unwrap_or(other.at));
        }
        // Whichever way it stands there in the end, no end of it may lie in the way.
        let need = other.half + mine.half + if net.walks { 0.25 } else { mine.long + 0.3 };
        let mut near: Vec<(V2, V2, f32)> = Vec::new();
        if let Some(post) = ahead.post {
            near.push((post, post, need));
        }
        for number in &self.live {
            let one = &self.seen[*number as usize];
            if *number as usize == who || *number as usize == whom || one.walks != net.walks || one.at.dist(unit.at) > 45.0 {
                continue;
            }
            near.push((one.tail(), one.nose(), one.half + mine.half + mine.long * 0.6 + 0.3));
            // Nor right before a narrow piece that somebody has to go through.
            let other = &self.units[*number as usize];
            if let Some(run) = other.way.runs.get(other.run) {
                for step in [&other.way.steps[run.from], &other.way.steps[run.to]] {
                    near.push((step.at, step.at, if net.walks { 1.8 } else { 2.0 * (mine.long + mine.half) + 2.0 }));
                }
            }
        }
        let mut heap: BinaryHeap<Reverse<(u32, u32)>> = BinaryHeap::new();
        let mut done: Vec<u32> = Vec::new();
        heap.push(Reverse((0, start as u32)));
        let most = if net.walks { 500 } else { 1_600 };
        let mut seen = std::collections::BTreeSet::new();
        while let Some(Reverse((far, n))) = heap.pop() {
            if !seen.insert(n) {
                continue;
            }
            done.push(n);
            if done.len() > most {
                break;
            }
            let square = n as usize;
            let p = net.middle(square);
            let free = line.windows(2).all(|two| on_piece(p, two[0], two[1]).dist2(p) > need * need)
                && near.iter().all(|(a, b, room)| on_piece(p, *a, *b).dist2(p) > room * room)
                && (net.walks || net.fit[square].count_ones() >= 4);
            if free {
                return (Some(p), done.len() as i32);
            }
            for (number, step) in STEPS.iter().enumerate() {
                // In a narrow piece a vehicle can only go on or back.
                if !net.walks && net.fit[square] >> (number * 2 % 8) & 1 == 0 {
                    continue;
                }
                if let Some(other) = net.beside(square, *step).filter(|other| net.cost[*other] != 0 && !seen.contains(&(*other as u32)) && (!net.walks || net.joined(square, number, *other))) {
                    // Through others only when there is no other way.
                    let q = net.middle(other);
                    let through = near.iter().any(|(a, b, room)| on_piece(q, *a, *b).dist2(q) < room * room * 0.5);
                    // Not past the very one who wants to come here.
                    let past = on_piece(q, other_tail, other_nose).dist(q) < other_half + mine.half + 0.2;
                    let long = if number % 2 == 1 { 14 } else { 10 } + if through { 60 } else { 0 } + if past { 400 } else { 0 };
                    heap.push(Reverse((far + long, other as u32)));
                }
            }
        }
        (None, done.len() as i32)
    }

    /// Somebody who has stepped aside: is he there, and may he go back?
    fn watch_aside(&mut self, n: usize, dt: f32) {
        let Some(aside) = self.units[n].aside else { return };
        if aside.there && self.units[n].free_to.is_some() {
            return;
        }
        let unit = &mut self.units[n];
        if !aside.there {
            unit.slow += dt;
            if unit.wedged > 0.8 && !unit.kind.walks {
                unit.wedged = 0.0;
                if self.begin_free(n, 4.0) {
                    return;
                }
            }
            let unit = &mut self.units[n];
            let near = if unit.kind.walks { 0.4 } else { 1.0 };
            let there = unit.at.dist(aside.to) < near;
            if there || unit.slow > 7.0 && unit.kind.walks {
                self.drop_way(n);
                let unit = &mut self.units[n];
                unit.slow = 0.0;
                if let Some(aside) = &mut unit.aside {
                    aside.there = true;
                    aside.to = unit.at;
                }
            } else if unit.slow > 9.0 {
                // It cannot get there: then it goes on rather than stand in the way here.
                self.drop_way(n);
                self.units[n].aside = None;
                self.units[n].slow = 0.0;
                self.units[n].firm = self.now + 12.0;
                self.units[n].under_way = true;
                self.units[n].state = if self.units[n].told { State::Stuck(self.still_why(n)) } else { State::Going };
                self.ask(n, true);
                return;
            } else if unit.way.steps.is_empty() && unit.asked.is_none() {
                self.ask(n, true);
            } else if unit.slow > 2.0 && unit.vel.len() < 0.2 && (self.tick + n as u32) % 60 == 0 && self.heavy < HEAVY {
                // It does not get there: then where it can really drive to; whoever stands behind it makes room too, or
                // there is another place by now.
                if !self.units[n].kind.walks && self.begin_out(n, aside.whom as usize) {
                    return;
                }
                if let Some(front) = self.units[n].front.filter(|_| !self.units[n].kind.walks) {
                    self.make_way(front as usize, n);
                }
                if let Some(to) = self.side_step(n, aside.whom as usize) {
                    self.units[n].aside = Some(Aside { to, ..aside });
                    self.ask(n, true);
                }
            }
            if self.now < aside.until {
                return;
            }
        }
        // Twice a second: is anybody still coming along here?
        if (self.tick + n as u32) % 30 != 0 && self.now < aside.until {
            return;
        }
        let whom = &self.units[aside.whom as usize];
        let back = if self.units[n].under_way { self.units[n].at } else { self.units[n].post.unwrap_or(self.units[n].at) };
        let first = aside.whom as usize;
        let coming = whom.alive && whom.under_way && (self.comes_by(first, n, back) || self.on_road(first, n, back));
        let others = coming || !self.units[n].under_way && self.live.iter().any(|other| {
            let other = *other as usize;
            other != n && self.units[other].under_way && self.units[other].aside.is_none()
                && self.units[other].kind.walks == self.units[n].kind.walks
                && self.units[other].at.dist(back) < 25.0 && self.comes_by(other, n, back)
        });
        // It has somewhere to go itself, and he waits right behind it: it drives on rather than wait for him.
        let me = &self.units[n];
        let holds_him = me.under_way && me.free_to.is_none() && me.vel.len() < 0.1 && whom.front == Some(n as u32) && whom.vel.len() < 0.2;
        if others && !holds_him && self.now < aside.until {
            return;
        }
        self.drop_way(n);
        if !self.units[n].under_way && self.units[n].firm > self.now && self.good_to_stand(n) {
            // A road had to be cleared of it: it does not go back into the middle of that.
            self.units[n].post = Some(self.units[n].at);
        }
        let unit = &mut self.units[n];
        unit.aside = None;
        (unit.slow, unit.waited, unit.best) = (0.0, 0.0, f32::MAX);
        let away = unit.post.is_some_and(|post| post.dist(unit.at) > if unit.kind.walks { 2.5 } else { 1.5 });
        if unit.under_way || away {
            unit.returns |= !unit.under_way;
            unit.under_way = true;
            // What the game was told stays true until it really gets on.
            self.units[n].state = if self.units[n].told { State::Stuck(self.still_why(n)) } else { State::Going };
            self.ask(n, false);
        } else {
            // The last steps people stroll by themselves.
            unit.state = State::Arrived;
        }
    }

    /// The way of `who` leads past `at` within the next metres, closer than there is room for `n`.
    pub(crate) fn comes_by(&self, who: usize, n: usize, at: V2) -> bool {
        let (one, me) = (&self.units[who], &self.units[n]);
        // Where it stands now its real body counts, anywhere else it may lie across.
        let here = !me.kind.walks && me.at.dist(at) < 0.5;
        let half = if here { V2::from_angle(me.head) * me.kind.long() } else { V2::ZERO };
        let need = one.kind.half() + me.kind.half() + 0.3 + if here { 0.0 } else { me.kind.long() };
        one.at.dist(at) < one.kind.half() + me.kind.half() + me.kind.long() + 1.3
            || one.way.steps.iter().skip(one.on + 1).take(if one.kind.walks { 12 } else { 30 })
                .any(|step| on_piece(step.at, at - half, at + half).dist(step.at) < need)
    }
}

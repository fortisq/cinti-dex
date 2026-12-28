//! Ready behaviours: they send their unit on by themselves until it gets another order.
use crate::crowd::*;
use crate::geo::*;

/// What somebody does by itself again and again.
#[derive(Clone, Debug, PartialEq, Default)]
pub enum Duty {
    /// Only what it is told.
    #[default]
    None,
    /// Stays about this many metres behind somebody (from body to body) and waits beside him where he waits.
    Follow { whom: Id, distance: f32 },
    /// Runs off when this one comes nearer than `distance`.
    Avoid { whom: Id, distance: f32 },
    /// Strolls from place to place in this circle and stands about for up to `rest` seconds.
    Wander { middle: V2, radius: f32, rest: f32 },
    /// Goes from point to point, and from the last one to the first again.
    Patrol { points: Vec<V2>, next: usize, rest: f32 },
}

impl Ways {
    /// Gives somebody a behaviour. `Duty::None` ends it where it stands.
    pub fn give(&mut self, who: Id, duty: Duty) {
        let Some(n) = self.find(who) else { return };
        if duty == Duty::None {
            self.stop(&[who]);
            return;
        }
        self.units[n].end_duty();
        self.units[n].duty = duty;
        self.units[n].duty_at = self.now;
        self.units[n].beside = None;
    }
    pub fn follow(&mut self, who: Id, whom: Id, distance: f32) {
        self.give(who, Duty::Follow { whom, distance: distance.max(0.5) });
    }
    pub fn avoid(&mut self, who: Id, whom: Id, distance: f32) {
        self.give(who, Duty::Avoid { whom, distance: distance.max(0.5) });
    }
    pub fn wander(&mut self, who: Id, middle: V2, radius: f32) {
        self.give(who, Duty::Wander { middle, radius: radius.max(1.0), rest: 4.0 });
    }
    pub fn patrol(&mut self, who: Id, points: &[V2]) {
        if !points.is_empty() {
            self.give(who, Duty::Patrol { points: points.to_vec(), next: 0, rest: 1.0 });
        }
    }
    /// Whatever else it does by itself: it runs off when somebody of this side comes nearer than `distance`, and goes on
    /// with it afterwards. An order goes first. `None` ends it.
    pub fn fear(&mut self, who: Id, of: Option<(u8, f32)>) {
        let of = of.map(|(side, distance)| (side, distance.max(0.5)));
        if let Some(n) = self.find(who).filter(|n| self.units[*n].fear != of) {
            (self.units[n].fear, self.units[n].flees) = (of, false);
        }
    }
    pub fn duty(&self, who: Id) -> Option<&Duty> {
        self.find(who).map(|n| &self.units[n].duty)
    }

    pub(crate) fn do_duties(&mut self) {
        for place in 0..self.live.len() {
            let n = self.live[place] as usize;
            if self.units[n].duty == Duty::None && self.units[n].fear.is_none() || self.units[n].duty_at > self.now || self.units[n].hand.is_some() || !self.ground.nets[self.units[n].net].usable() {
                continue;
            }
            let id = self.id(n);
            if let Some((side, distance)) = self.units[n].fear {
                if self.flee(n, side, distance) {
                    self.units[n].duty_at = self.now + 0.5;
                    continue;
                }
            }
            let there = !self.units[n].under_way;
            let mut pause = 0.4 + (n % 7) as f32 * 0.02;
            match self.units[n].duty.clone() {
                Duty::None => {}
                Duty::Follow { whom, distance } => {
                    let Some(leader) = self.find(whom) else {
                        self.stop(&[id]);
                        continue;
                    };
                    self.keep_behind(n, leader, distance);
                }
                Duty::Avoid { whom, distance } => {
                    let Some(other) = self.find(whom) else {
                        self.stop(&[id]);
                        continue;
                    };
                    if self.run_from(n, self.units[other].at, distance) {
                        pause = 0.7;
                    } else if there {
                        self.units[n].match_pace = None;
                    }
                }
                Duty::Wander { middle, radius, rest } => {
                    if there {
                        for _ in 0..6 {
                            let angle = self.chance.range(0.0, std::f32::consts::TAU);
                            let to = middle + V2::from_angle(angle) * (radius * self.chance.roll().sqrt());
                            let net = &self.ground.nets[self.units[n].net];
                            let land = net.land(self.units[n].at);
                            if net.index(to).is_some_and(|square| net.on_land(square, land)) {
                                self.go(&[id], to, None, false);
                                break;
                            }
                        }
                    }
                    // Looks again when it has arrived; how long it stands is chance.
                    pause = if there { 1.0 } else { self.chance.range(0.3, 1.0) * rest.max(0.1) };
                }
                Duty::Patrol { points, next, rest } => {
                    if there {
                        let to = points[next % points.len()];
                        self.go(&[id], to, None, false);
                        if let Duty::Patrol { next, .. } = &mut self.units[n].duty {
                            *next = (*next + 1) % points.len();
                        }
                        pause = 0.5;
                    } else {
                        pause = rest.max(0.1);
                    }
                }
            }
            self.units[n].duty_at = self.now + pause;
        }
    }

    /// Follows somebody: close behind him while he goes, at a place of its own beside him while he stands.
    fn keep_behind(&mut self, n: usize, leader: usize, distance: f32) {
        let there = !self.units[n].under_way;
        let (at, vel) = (self.units[leader].at, self.units[leader].vel);
        let me = self.units[n].at;
        let (far, fast) = (me.dist(at), vel.len());
        let top = self.units[n].pace.unwrap_or(self.units[n].kind.speed);
        // From one body to the other.
        let metres = distance;
        let distance = metres + self.units[leader].kind.end() + if self.units[leader].kind.walks { 0.0 } else { self.units[n].kind.end() };
        // Who fell behind runs a little.
        let most = if far > distance * 2.0 + 3.0 { top * 1.35 } else { top };
        let stays = self.units[n].beside.is_some_and(|beside| beside.dist(at) < 1.5);
        if fast <= 0.4 || stays {
            self.units[n].match_pace = Some(most);
            if !stays {
                // It keeps this place until he has gone on.
                self.units[n].beside = Some(at);
                match self.place_beside(n, leader, metres) {
                    Some(to) if to.dist(me) > 0.3 => self.renew(n, to),
                    _ => self.halt(n, State::Arrived),
                }
            }
            return;
        }
        self.units[n].beside = None;
        // Each one a little to the side of the others.
        let aside = ((n % 5) as f32 - 2.0) * 0.3 * distance.min(4.0);
        // Close behind him, and how fast it goes keeps the distance: so it never brakes and starts again.
        let back = -vel.norm_or(v2(0.0, 1.0));
        let to = at + vel * 0.5 + back * (distance * 0.4) + back.right() * aside;
        let old = self.units[n].post.filter(|_| !there).is_some_and(|post| post.dist(to) < 0.8 + far * 0.1);
        if far > distance * 0.9 && !old {
            self.renew(n, to);
        } else if !there && far < distance * 0.6 {
            self.halt(n, State::Arrived);
        }
        self.units[n].match_pace = Some((fast + (far - distance) * 0.8).clamp(top * 0.2, most));
    }

    /// The nearest free place round somebody who stands, so many metres from his body and rather not before him.
    fn place_beside(&self, n: usize, leader: usize, metres: f32) -> Option<V2> {
        let (unit, first) = (&self.units[n], &self.units[leader]);
        let net = &self.ground.nets[unit.net];
        let (land, mine) = (net.land(unit.at), unit.kind.end());
        let dir = V2::from_angle(first.head);
        let body = Hull { at: first.at, dir, wide: first.kind.half(), long: first.kind.end() };
        let wide = mine * 2.0 + 0.35;
        // Where the others stand or go to, as far as they are near enough to matter.
        let others: Vec<(V2, f32)> = self
            .live
            .iter()
            .map(|other| *other as usize)
            .filter(|other| *other != n && *other != leader)
            .map(|other| (self.units[other].post.filter(|_| self.units[other].under_way).unwrap_or(self.units[other].at), self.units[other].kind.end()))
            .filter(|(at, _)| at.dist(first.at) < metres + body.long + wide * 7.0)
            .collect();
        for ring in 0..6 {
            let gap = metres + mine + ring as f32 * wide;
            let round = std::f32::consts::TAU * gap + 4.0 * (body.wide + body.long);
            let count = (round / (wide * 0.5)).ceil().clamp(12.0, 160.0) as i32;
            let mut best: Option<(f32, V2)> = None;
            for part in 0..count {
                let to = V2::from_angle(first.head + part as f32 * std::f32::consts::TAU / count as f32);
                // As far out as it takes in this direction to be so far from his body.
                let (mut low, mut high) = (0.0, body.long + body.wide + gap);
                for _ in 0..10 {
                    let middle = (low + high) * 0.5;
                    if body.gap(first.at + to * middle) < gap { low = middle } else { high = middle }
                }
                let at = first.at + to * high;
                let price = at.dist(unit.at) + (to.dot(dir) * 6.0).max(0.0);
                if best.is_some_and(|best| best.0 <= price)
                    || others.iter().any(|(other, size)| other.dist(at) < size + mine + 0.2)
                    || !net.index(at).is_some_and(|square| net.on_land(square, land))
                    || !self.ground.open(net, at)
                {
                    continue;
                }
                best = Some((price, at));
            }
            if best.is_some() {
                return best.map(|best| best.1);
            }
        }
        None
    }

    /// Runs from the nearest one of this side. Says whether it does, or still runs.
    fn flee(&mut self, n: usize, side: u8, distance: f32) -> bool {
        let unit = &self.units[n];
        if unit.under_way && unit.duty == Duty::None && !unit.flees {
            return false;
        }
        let near = self.feet.near(unit.at, distance).chain(self.wheels.near(unit.at, distance)).map(|other| other as usize);
        let danger = near
            .filter(|other| *other != n && self.units[*other].alive && self.units[*other].side == side)
            .map(|other| self.units[other].at)
            .min_by(|a, b| a.dist2(unit.at).total_cmp(&b.dist2(unit.at)));
        if danger.is_some_and(|danger| self.run_from(n, danger, distance)) {
            (self.units[n].flees, self.units[n].beside) = (true, None);
            return true;
        }
        let unit = &mut self.units[n];
        if unit.flees && !unit.under_way {
            (unit.flees, unit.match_pace) = (false, None);
        }
        unit.flees
    }

    /// Runs off when this place is nearer than `distance`. Says whether it does.
    fn run_from(&mut self, n: usize, danger: V2, distance: f32) -> bool {
        let unit = &self.units[n];
        let near = unit.at.dist(danger) < distance;
        if near && (!unit.under_way || unit.post.unwrap_or(unit.at).dist(danger) < distance * 1.1) {
            if let Some(to) = self.away_from(n, danger, distance) {
                self.go(&[self.id(n)], to, None, false);
            }
            // Who strolled a moment ago runs now.
            let unit = &mut self.units[n];
            let top = unit.pace.unwrap_or(unit.kind.speed);
            unit.match_pace = Some(top.max((top * 2.0).min(3.5)));
        }
        near
    }

    /// Another goal because the one it follows has gone on. How long it is stuck already is not forgotten.
    fn renew(&mut self, n: usize, to: V2) {
        let unit = &self.units[n];
        let (tries, told, state, slow, waited) = (unit.tries, unit.told, unit.state, unit.slow, unit.waited);
        let stuck = unit.under_way && tries > 0;
        self.go(&[self.id(n)], to, None, false);
        let unit = &mut self.units[n];
        if stuck && unit.under_way {
            (unit.tries, unit.told, unit.slow, unit.waited) = (tries, told, slow, waited);
            if told {
                unit.state = state;
            }
        }
    }

    /// The best place to run to from a danger: far from it, reachable, not a corner.
    pub(crate) fn away_from(&self, n: usize, danger: V2, distance: f32) -> Option<V2> {
        let me = self.units[n].at;
        let net = &self.ground.nets[self.units[n].net];
        let land = net.land(me);
        let out = (me - danger).norm_or(v2(1.0, 0.0));
        let mut best: Option<(f32, V2)> = None;
        for turn in 0..16 {
            let dir = V2::from_angle(out.angle() + turn as f32 * std::f32::consts::TAU / 16.0);
            for far in [1.0, 0.6] {
                let to = me + dir * (distance * far + 2.0);
                let Some(square) = net.index(to).filter(|square| net.on_land(*square, land)) else { continue };
                let free = self.ground.clear_at(to).min(3.0);
                let past = on_piece(danger, me, to).dist(danger);
                let worth = to.dist(danger) + past.min(distance) * 1.5 + free * 0.5 - (net.cost[square] as f32 - 16.0) * 0.02;
                if best.is_none_or(|found| worth > found.0) {
                    best = Some((worth, to));
                }
            }
        }
        best.map(|(_, to)| to)
    }
}

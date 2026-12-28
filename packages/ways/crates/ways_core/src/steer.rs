//! From the way to the next step: what to aim for, how to pass others, how fast, and never into a wall.
use crate::crowd::*;
use crate::geo::*;
use crate::ground::SKIN;

/// Seconds people look ahead for others, and vehicles.
const AHEAD_FEET: f32 = 1.8;
const AHEAD_WHEELS: f32 = 4.0;
/// So long at most a vehicle that sets off lets those beside it go first.
const START: f32 = 2.5;
/// How fast it drives out of a row.
const OUT: f32 = 3.5;
/// Directions somebody tries when the straight one is not free; a little to the right first.
const TURNS_FEET: [f32; 9] = [0.0, -0.3, 0.3, -0.65, 0.65, -1.1, 1.1, -1.7, 1.7];
const TURNS_WHEELS: [f32; 9] = [0.0, -0.18, 0.18, -0.4, 0.4, -0.7, 0.7, -1.1, 1.1];

/// What the way says: where to aim, how fast at most.
struct Lead {
    aim: V2,
    cap: f32,
    back: bool,
    rest: f32,
}

impl Ways {
    /// Decides anew what somebody wants to do: ten times a second is enough.
    pub(crate) fn think(&mut self, n: usize) {
        let unit = &mut self.units[n];
        unit.front = None;
        unit.holds = false;
        let going = unit.under_way || unit.aside.is_some_and(|aside| !aside.there);
        let walks = unit.kind.walks;
        if !going {
            if walks {
                self.rest_feet(n);
            } else {
                unit.cap = 0.0;
                unit.want = V2::from_angle(unit.head);
                unit.back = false;
            }
            return;
        }
        if self.units[n].pauses() {
            // It stands still, and keeps no narrow piece from the others: they look for a way past it. When it goes on, everything
            // round it is different: it looks for its way anew then.
            if !self.units[n].way.steps.is_empty() {
                self.drop_way(n);
            }
            self.units[n].again = self.now;
            if walks {
                self.steer_feet(n, V2::ZERO, 0.0);
            } else {
                let unit = &mut self.units[n];
                (unit.cap, unit.back) = (0.0, false);
                unit.want = V2::from_angle(unit.head);
            }
            return;
        }
        let Some(lead) = self.lead(n) else {
            // No way yet: it turns towards the goal and starts when the first metres are free.
            let target = self.target(n).unwrap_or(self.units[n].at);
            let unit = &self.units[n];
            let way = target - unit.at;
            let dir = way.norm_or(V2::from_angle(unit.head));
            let net = &self.ground.nets[unit.net];
            let reach = if walks { 2.5 } else { 1.0 };
            let free = walks && unit.asked.is_some() && (1..=5).all(|k| self.ground.open(net, unit.at + dir * (reach * k as f32 / 5.0)));
            let cap = if free { unit.kind.speed * 0.6 } else { 0.0 };
            if walks {
                self.units[n].back = false;
                self.steer_feet(n, dir * cap, cap.max(0.5));
            } else {
                let unit = &mut self.units[n];
                (unit.cap, unit.back) = (0.0, false);
                unit.want = V2::from_angle(unit.head);
            }
            return;
        };
        if walks {
            let dir = (lead.aim - self.units[n].at).norm_or(V2::ZERO);
            self.steer_feet(n, dir * lead.cap, self.top(n));
        } else {
            let mut lead = lead;
            if let Some(far) = self.road_ahead(n) {
                // The road is being cleared for somebody else: it does not drive onto it now.
                let unit = &mut self.units[n];
                unit.holds = true;
                lead.cap = lead.cap.min((1.6 * unit.kind.brake * (far - 1.5).max(0.0)).sqrt());
            }
            self.steer_wheels(n, lead);
        }
    }

    pub(crate) fn top(&self, n: usize) -> f32 {
        let unit = &self.units[n];
        let mut top = unit.top();
        if unit.under_way && unit.aside.is_none() {
            if let Some(group) = self.groups.get(unit.group as usize) {
                if group.together {
                    top = top.min(group.slowest);
                }
                if group.count > 1 && group.rest > 0.0 {
                    // Who is far ahead of the others takes it easy, who is behind hurries a little.
                    let ahead = group.rest - self.rest_of(n);
                    let loose = unit.spread * 1.5 + 4.0;
                    if ahead > loose {
                        top *= (1.0 - (ahead - loose) * 0.03).max(0.72);
                    } else if ahead < -loose {
                        top *= 1.08;
                    }
                }
            }
        }
        top
    }

    /// Follows the way: how far it has come, the point to aim for, narrow pieces, bends, the end.
    fn lead(&mut self, n: usize) -> Option<Lead> {
        if self.units[n].way.steps.is_empty() {
            return None;
        }
        self.come_along(n);
        let top = self.top(n);
        let rest = self.rest_of(n);
        self.look_for_oncoming(n);
        let hold = self.narrows(n, rest);
        let held = hold.is_some();
        let queue = if self.units[n].kind.walks || self.is_first(n).is_some() { None } else { self.queue(n) };
        let unit = &mut self.units[n];
        unit.holds = held;
        if let Some((_, front)) = queue {
            unit.front = Some(front);
        }
        let net = &self.ground.nets[unit.net];
        let walks = unit.kind.walks;
        let steps = &unit.way.steps;
        let here = steps[unit.on];
        let speed = unit.speed.abs();
        let half = unit.kind.half();
        let long = unit.kind.long();
        // As far ahead as it needs to turn in time.
        let far = if walks { 1.0 + speed * 0.45 } else { 1.2 + long * 0.7 + speed * 0.8 };
        let brake = unit.kind.brake * 0.8;
        let mut cap = top.min((2.0 * brake * rest).sqrt().max(0.25));
        if let Some((metres, gate)) = hold {
            if walks {
                // Not in the way of those who come out: beside the lane that leads out of it.
                let gate = steps[gate];
                let (out, beside) = (-gate.dir, gate.dir.right());
                let from = unit.at - gate.at;
                let (along, across) = (from.dot(out), from.dot(beside));
                let lane = half * 2.0 + 0.35;
                let side = if across > -0.1 { 1.0 } else { -1.0 };
                let clear = across.abs() > lane - 0.1;
                // Closer up only when nobody stands there already.
                let near = if clear && unit.front.is_some() { along } else { (along - 0.6).max(0.8) };
                let to = gate.at + out * near + beside * (side * lane.max(across.abs().min(2.5)));
                let far = to.dist(unit.at);
                let cap = if far < 0.25 { 0.0 } else { top.min(far * 2.0) };
                return Some(Lead { aim: to, cap, back: false, rest });
            }
            // Vehicles queue on their right-hand side of the lane.
            let gate = steps[gate];
            let (out, beside) = (-gate.dir, gate.dir.right());
            let from = unit.at - gate.at;
            let along = from.dot(out);
            // A wide exit lets them out over its whole width.
            let lane = half * 2.0 + 1.1 + (gate.right - 2.5).clamp(0.0, 3.0) * 0.8;
            let off = lane - from.dot(beside);
            let last = long + half + lane + unit.kind.circle * 0.6;
            if along < last + 30.0 && along > 0.0 {
                let left = (along - last).max(0.0).min(queue.map_or(f32::MAX, |queue| queue.0));
                let to = gate.at + out * (along - far * 0.6).max(last) + beside * lane;
                if self.ground.lane_free(net, to, to + out * long) {
                    let stop = (2.0 * brake * left).sqrt();
                    // Once it is in line it does not leave it for a hand's breadth.
                    unit.lined = off.abs() < if unit.lined { 2.4 } else { 1.2 } || to.dist(unit.at) < 1.0;
                    let lead = if !unit.lined {
                        // First beside the lane, however little is left.
                        let cap = cap.min(top * (left / (off.abs() * 2.0)).clamp(0.25, 1.0)).min(stop.max(top * 0.25));
                        Lead { aim: to, cap, back: false, rest }
                    } else {
                        Lead { aim: unit.at - out * 10.0, cap: cap.min(stop), back: false, rest }
                    };
                    return Some(lead);
                }
            }
            cap = cap.min((2.0 * brake * (metres - 0.3).max(0.0)).sqrt());
        }
        if let Some((left, _)) = queue {
            cap = cap.min((2.0 * brake * left).sqrt());
        }
        // The point on the way, moved to the side by its place in the group.
        let pass = half * 2.0 + if walks { 0.15 } else { 0.7 };
        let fade = if walks { 5.0 } else { 14.0 };
        // Behind a door they spread out little by little, not into those who wait beside it.
        let open = match unit.run.checked_sub(1).and_then(|last| unit.way.runs.get(last)) {
            Some(last) => ((steps[last.to].rest - rest - 1.0) / if walks { 7.0 } else { 16.0 }).clamp(0.0, 1.0),
            None => 1.0,
        };
        let place = |metres: f32, beside: f32| {
            let mut left = metres;
            let mut m = unit.on;
            // From its foot on the way.
            let mut p = here.at + here.dir * (unit.at - here.at).dot(here.dir).max(0.0);
            while m + 1 < steps.len() {
                let next = steps[m + 1];
                let piece = p.dist(next.at);
                if piece >= left {
                    p = p + (next.at - p) * (left / piece.max(1e-3));
                    break;
                }
                left -= piece;
                m += 1;
                p = next.at;
                if m + 1 < steps.len() && steps[m].back != here.back {
                    break;
                }
            }
            let step = steps[m.min(steps.len() - 1)];
            let next = steps[(m + 1).min(steps.len() - 1)];
            let (l, r) = (step.left.min(next.left), step.right.min(next.right));
            let (low, high) = (l.min(unit.spread), r.min(unit.spread));
            let mut across = (-low + unit.rank * (low + high)) * open;
            // Where there is room for two and no more, a vehicle always drives on the right.
            let keep = if !walks && l + r < pass * 2.2 { 1.0 } else { unit.keep };
            if keep > 0.0 && l + r >= pass {
                // Somebody comes the other way: both keep to the right.
                let lane = (r - l) * 0.5 + pass * 0.5;
                across += (across.max(lane).min(r) - across) * keep;
            } else if held && !walks {
                across = r.min(pass);
            }
            if walks {
                // Beside a tight bend its own place would lie behind it: there it keeps to the middle.
                let last = (m + 2).min(steps.len());
                let straight = steps[unit.on..last].iter().map(|step| step.dir.dot(here.dir)).fold(1.0, f32::min);
                across *= ((straight - 0.3) / 0.5).clamp(0.0, 1.0);
            }
            let end = steps.last().map_or(0.0, |last| last.at.dist(p));
            (p + step.dir.right() * (across * beside * (end / fade).min(1.0)), step.back)
        };
        let me = unit.at;
        // The net is coarse: what it calls closed is looked at exactly. Who squeezes along a wall sees no way through it.
        let open = |p: V2| {
            self.ground.open(net, p) || walks && net.closed >> self.ground.surface(p) & 1 == 0 && self.ground.nearer(p, half - 0.02).is_none()
        };
        let inside = open(me);
        let looks = V2::from_angle(unit.head);
        let mut found = None;
        for (metres, beside) in [(far, 1.0), (far, 0.0), (far * 0.5, 0.0), (far * 0.25, 0.0), (0.3, 0.0)] {
            let (p, _) = place(metres, beside);
            let free = if walks {
                let long = me.dist(p);
                let parts = (long / (net.size * 0.7)).ceil().max(1.0) as i32;
                (1..=parts).all(|part| open(me.lerp(p, part as f32 / parts as f32)))
            } else {
                here.back || self.ground.lane_free(net, me, p)
            };
            if free || !inside {
                found = Some(p);
                break;
            }
        }
        let aim = found.unwrap_or_else(|| place(if walks { 0.6 } else { 2.0 }, 0.0).0);
        let off = {
            let foot = on_piece(me, here.at, steps[(unit.on + 1).min(steps.len() - 1)].at);
            foot.dist(me)
        };
        let astray = off > unit.spread + if walks { 3.5 } else { 7.0 };
        if found.is_none() && walks || astray {
            unit.lost += 0.1;
        } else {
            unit.lost = 0.0;
        }
        if !walks {
            // Slower before a bend.
            let (then, _) = place(far + speed * speed / (2.0 * brake), 0.0);
            let (soon, _) = place(far, 0.0);
            let bend = (then - soon).norm_or(looks).dot((soon - me).norm_or(looks));
            cap = cap.min(top * (0.35 + 0.65 * bend.max(0.0)));
        }
        let back = here.back;
        let lost = unit.lost > 0.35 && unit.asked.is_none();
        if lost {
            self.units[n].lost = 0.0;
            self.ask(n, false);
        }
        Some(Lead { aim, cap, back, rest })
    }

    /// Before a narrow piece vehicles line up long before they touch: each one keeps behind the one that has
    /// less far to go. Gives back how many metres it may go on, and behind whom.
    fn queue(&self, n: usize) -> Option<(f32, u32)> {
        let (gate, dir, before) = self.units[n].gate?;
        let me = &self.seen[n];
        let mut best: Option<(f32, u32)> = None;
        for other in self.wheels.near(me.at, 45.0) {
            let Some((there, way, left)) = self.units[other as usize].gate else { continue };
            if other as usize == n || there.dist2(gate) > 36.0 || way.dot(dir) < 0.5 {
                continue;
            }
            if left > before || left == before && other as usize > n {
                continue;
            }
            let one = &self.seen[other as usize];
            let room = before - left - (me.end + one.long + one.half + 1.5);
            if best.is_none_or(|found| room < found.0) {
                best = Some((room, other));
            }
        }
        best.map(|(room, other)| (room.max(0.0), other))
    }

    /// Moves the mark of how far it has come along its way.
    fn come_along(&mut self, n: usize) {
        let unit = &mut self.units[n];
        let steps = &unit.way.steps;
        while unit.on + 2 < steps.len() {
            let (here, next) = (steps[unit.on], steps[unit.on + 1]);
            let over = (unit.at - next.at).dot(here.dir);
            let gears = here.back != next.back;
            if gears && over < -0.4 || !gears && over < 0.0 {
                break;
            }
            // Passed on the other side of a wall does not count.
            if (unit.at - next.at).len2() > (unit.spread + 9.0).powi(2) {
                break;
            }
            unit.on += 1;
        }
        // Pushed past a bend by the crowd: on from where it is now, not back to the bend.
        let steps = &unit.way.steps;
        if !unit.kind.walks || unit.on + 2 >= steps.len() {
            return;
        }
        let me = unit.at;
        let off = |on: usize| on_piece(me, steps[on].at, steps[on + 1].at).dist2(me);
        let (mut best, mut near) = (unit.on, off(unit.on) - 0.04);
        for on in unit.on + 1..steps.len() - 1 {
            if steps[unit.on].rest - steps[on].rest > 6.0 {
                break;
            }
            let far = off(on);
            if far < near {
                (best, near) = (on, far);
            }
        }
        if best > unit.on {
            let net = &self.ground.nets[unit.net];
            let to = on_piece(me, steps[best].at, steps[best + 1].at);
            let parts = (me.dist(to) / (net.size * 0.7)).ceil().max(1.0) as i32;
            if (1..=parts).all(|part| self.ground.open(net, me.lerp(to, part as f32 / parts as f32))) {
                unit.on = best;
            }
        }
    }

    /// Somebody comes the other way: then it keeps to the right.
    fn look_for_oncoming(&mut self, n: usize) {
        let me = self.seen[n];
        let ahead = self.units[n].way.steps.get(self.units[n].on).map_or(me.dir, |step| step.dir);
        let (reach, bins) = if me.walks { (6.0, &self.feet) } else { (26.0, &self.wheels) };
        let mut met = false;
        for other in bins.near(me.at + ahead * (reach * 0.5), reach * 0.5) {
            let other = self.seen[other as usize];
            if other.going && other.aims.dot(ahead) < -0.4 && (other.at - me.at).dot(ahead) > 0.0 {
                met = true;
                break;
            }
        }
        let unit = &mut self.units[n];
        unit.keep = if met { (unit.keep + 0.35).min(1.0) } else { (unit.keep - 0.04).max(0.0) };
    }

    /// Narrow pieces ahead: claims them in time. Gives back how far it may go before it has to wait, and
    /// the number of the first step of that piece.
    fn narrows(&mut self, n: usize, rest: f32) -> Option<(f32, usize)> {
        let unit = &mut self.units[n];
        let lane = usize::from(!unit.kind.walks);
        let claims = &mut self.claims[lane];
        let long = unit.kind.long() + unit.kind.half();
        let need = unit.speed * unit.speed / (2.0 * unit.kind.brake) + if unit.kind.walks { 1.2 } else { long + 7.0 };
        let steps = &unit.way.steps;
        while let Some(run) = unit.way.runs.get_mut(unit.run) {
            if rest < steps[run.to].rest - if unit.kind.walks { long } else { long + 3.0 } {
                claims.through(run, self.now);
                unit.run += 1;
                continue;
            }
            claims.leaves(run, rest + long + if unit.kind.walks { 5.0 } else { 15.0 });
            break;
        }
        let mut number = unit.run;
        unit.gate = None;
        while let Some(run) = unit.way.runs.get_mut(number) {
            let before = rest - steps[run.from].rest;
            if number == unit.run && before < 45.0 && !unit.kind.walks {
                unit.gate = Some((steps[run.from].at, steps[run.from].dir, before));
            }
            // Who is still far only looks whether it will have to queue.
            if before > need.max(if unit.kind.walks { 7.0 } else { 40.0 }) {
                break;
            }
            if run.held && before > if unit.kind.walks { -1.3 } else { 0.2 } && unit.vel.len() < 0.3 {
                // It has the right of way and cannot use it: somebody else shall have it.
                unit.dwell += 0.1;
                if unit.dwell > if unit.kind.walks { 1.2 } else { 4.0 } {
                    unit.dwell = 0.0;
                    claims.give(run, self.now);
                }
            } else {
                unit.dwell = 0.0;
            }
            if run.held && !run.inside && before > 0.5 && claims.lost(run) {
                claims.give(run, self.now);
            }
            if run.inside && !run.held {
                claims.force(run, self.now);
            }
            // It goes in: those behind it see that the queue gets on, however long the way through is.
            if run.held && (-1.5..0.0).contains(&before) && unit.speed > 0.3 {
                claims.enters(run, self.now);
            }
            let free = if before > need { claims.may(run, self.now) } else { claims.take(run, self.now) };
            if !run.held && !free {
                let gap = if unit.kind.walks { 0.7 } else { long + 3.0 };
                return Some(((before - gap).max(0.0), run.from));
            }
            number += 1;
            // Who has not left this one yet does not ask for the next: between them there is room to wait.
            if before > -1.0 {
                break;
            }
        }
        None
    }

    // -- people ---------------------------------------------------------------------------------

    /// Stands around: comes back to its place, steps out of the way of others.
    fn rest_feet(&mut self, n: usize) {
        let me = self.seen[n];
        let unit = &self.units[n];
        let home = unit.aside.map(|aside| aside.to).or(unit.post).unwrap_or(me.at);
        let back = home - me.at;
        let far = back.len();
        let near = |reach: f32, bins: &crate::bins::Bins, dist: f32| {
            bins.near(me.at, reach).any(|other| {
                let other = self.seen[other as usize];
                let comes = other.vel.len2() > 0.05 || !other.holds && other.aims.dot(me.at - other.at) > 0.0;
                other.going && comes && other.at.dist2(me.at) < dist * dist
            })
        };
        let busy = near(2.5, &self.feet, 2.5) || self.any_wheels && near(20.0, &self.wheels, 20.0);
        if !busy && far < 0.3 {
            self.units[n].want = V2::ZERO;
            return;
        }
        if !busy && far > 2.5 && unit.aside.is_none() && unit.duty == crate::duty::Duty::None && !unit.flees {
            // He was pushed far off, or ran from a vehicle: back on a real way, not straight on against whatever is there.
            let unit = &mut self.units[n];
            (unit.returns, unit.under_way, unit.state) = (true, true, State::Going);
            (unit.slow, unit.waited, unit.best, unit.tries) = (0.0, 0.0, f32::MAX, 0);
            self.ask(n, false);
            return;
        }
        let want = if far > 0.25 && !(busy && far < 1.2) { back * (1.4f32.min(far * 1.5) / far) } else { V2::ZERO };
        let top = self.units[n].kind.speed.min(2.4);
        self.steer_feet(n, want, top);
    }

    /// Looks for the best step near the wanted one that hits nobody.
    fn steer_feet(&mut self, n: usize, want: V2, top: f32) {
        let me = self.seen[n];
        let shoving = self.units[n].shove > 0.0;
        let idle = !me.going;
        // Who stands around moves easily for others.
        let lazy = if idle { 0.6 } else { 1.0 };
        // The longer it does not get on, the less it likes to go on standing.
        let bored = if idle || me.holds { 0.0 } else { (self.units[n].slow * 0.4).min(0.6) + self.units[n].tries.min(4) as f32 * 0.25 };
        // The nearest of those who matter.
        let mut near: [(f32, u32); 9] = [(f32::MAX, 0); 9];
        // Who is on the other side of a wall is not in the way.
        let wall = self.ground.clear_at(me.at) < 1.6;
        let behind = |at: V2, far: f32| {
            let parts = (far.sqrt() / 0.3).ceil().max(1.0) as i32;
            (1..parts).any(|part| self.ground.nearer(me.at.lerp(at, part as f32 / parts as f32), 0.05).is_some())
        };
        for other in self.feet.near(me.at, 3.2) {
            if other as usize == n {
                continue;
            }
            let there = self.seen[other as usize].at;
            let far = there.dist2(me.at);
            if far < near[8].0 && far < 10.0 && !(wall && far > 0.36 && behind(there, far)) {
                let mut place = 8;
                while place > 0 && near[place - 1].0 > far {
                    near[place] = near[place - 1];
                    place -= 1;
                }
                near[place] = (far, other);
            }
        }
        // Whoever stands behind its goal does not matter.
        let rest = if self.units[n].under_way { self.rest_of(n) } else { want.len() };
        let soon = AHEAD_FEET.min((rest + 0.1) / want.len().max(0.3));
        let mut danger = false;
        let mut cars: [(u32, V2); 4] = [(0, V2::ZERO); 4];
        let mut car_count = 0;
        if self.any_wheels {
            for other in self.wheels.near(me.at, 24.0) {
                let car = self.seen[other as usize];
                // One that wants to go counts as if it did: people let it through. Not for ever, though: one that is
                // wedged would scare them back again and again.
                let wants = car.going && !car.holds && self.units[other as usize].tries < 3;
                let vel = if wants && car.vel.len() < 1.5 { car.dir * 1.5 } else { car.vel };
                let fast = vel.len();
                let edge = car.hull().gap(me.at);
                if edge < 1.5 + fast * 2.4 && car_count < 4 {
                    cars[car_count] = (other, vel);
                    car_count += 1;
                    danger |= fast > 0.8 && {
                        let away = me.at - car.nose();
                        let dir = vel * (1.0 / fast);
                        away.dot(dir) > -1.0 && away.dot(dir) < fast * 1.8 + 1.0 && away.cross(dir).abs() < car.half + 1.1
                    };
                }
            }
        }
        let net = &self.ground.nets[self.units[n].net];
        let free = self.ground.open(net, me.at);
        // The net is coarse: what it calls closed is looked at exactly, else nobody gets out of a pocket along its wall.
        let open = |p: V2| {
            self.ground.open(net, p) || net.closed >> self.ground.surface(p) & 1 == 0 && self.ground.nearer(p, me.half - 0.02).is_none()
        };
        let vel = self.units[n].vel;
        let wish = want.len();
        let passes = if self.now < self.units[n].bend_until { self.units[n].bend } else { 0.0 };
        // Out of the way of a vehicle one runs.
        let fast = if danger { (top * 1.5).max(3.2) } else { top.max(0.1) };
        let ahead = if wish > 0.05 { want * (1.0 / wish) } else { me.dir };
        let mut best = (f32::MAX, V2::ZERO, u32::MAX);
        let mut bend = 0.0;
        let speeds: &[f32] = if danger { &[1.0, 0.55, 0.0] } else if wish > 0.05 { &[1.0, 0.5, 0.0] } else { &[0.0, 0.6] };
        for share in speeds {
            for turn in TURNS_FEET.iter().chain(if danger || wish < 0.05 { &[2.4f32, -2.4, 3.1] as &[f32] } else { &[] }) {
                if *share == 0.0 && *turn != 0.0 {
                    break;
                }
                let speed = if danger || wish < 0.05 { fast * share } else { wish * share };
                let (sin, cos) = turn.sin_cos();
                // To the left for turns above 0.
                let v = (ahead * cos + ahead.left() * sin) * speed;
                let mut price = (v - want).len() / fast.max(wish) * lazy + (v - vel).len() / fast * 0.3 + if *turn > 0.0 { 0.03 } else { 0.0 };
                if *turn * passes < 0.0 {
                    // It was about to pass on the other side.
                    price += 0.15;
                }
                if speed <= 0.0 {
                    price += bored;
                } else if free {
                    if !open(me.at + v * 0.25) {
                        price += 2.5;
                    } else if !open(me.at + v * 0.6) {
                        price += 0.9;
                    }
                }
                // It only gets dearer from here on.
                if price >= best.0 {
                    continue;
                }
                let mut hit = (0.0f32, u32::MAX);
                for (_, number) in near.iter().take_while(|one| one.0 < f32::MAX) {
                    let other = &self.seen[*number as usize];
                    let room = me.half + other.half + 0.06;
                    // Friends who walk give way too: each does half.
                    let toward = if idle && other.going && !other.holds && other.vel.len2() < 0.4 {
                        // He stands before me and wants through.
                        v - other.aims * 0.9
                    } else if other.going || other.vel.len2() > 0.1 {
                        v * 2.0 - vel - other.vel
                    } else {
                        v - other.vel
                    };
                    let soft = if shoving {
                        0.2
                    } else if other.holds && !me.holds {
                        0.35
                    } else if other.going && !other.holds {
                        if me.holds { 1.6 } else { 1.0 }
                    } else {
                        0.8
                    };
                    if let Some(t) = meets(other.at - me.at, toward, room, soon) {
                        let bad = (1.0 - t / AHEAD_FEET).powi(2) * 2.2 * soft;
                        if bad > hit.0 {
                            hit = (bad, *number);
                            if price + bad >= best.0 {
                                break;
                            }
                        }
                    }
                }
                if price + hit.0 >= best.0 {
                    continue;
                }
                for (number, moves) in &cars[..car_count] {
                    let car = &self.seen[*number as usize];
                    let fast = moves.len();
                    let room = me.half + if fast > 0.5 { 0.5 } else { 0.1 };
                    let hull = car.hull();
                    let now = hull.gap(me.at);
                    for t in [0.25, 0.6, 1.0, 1.5, 2.1] {
                        if t > soon && fast <= 0.5 {
                            break;
                        }
                        let then = hull.gap(me.at + v * t - *moves * t);
                        // Along its side is fine, only nearer is not.
                        if then < room && (fast > 0.5 || then < now - 0.02) {
                            let graze = ((room - then) / 0.25).min(1.0);
                            let bad = (1.0 - t / 2.6) * if fast > 0.5 { 4.0 } else { 2.4 * graze };
                            if bad > hit.0 {
                                hit = (bad, *number);
                            }
                            break;
                        }
                    }
                }
                price += hit.0;
                if price < best.0 {
                    best = (price, v, hit.1);
                    bend = if speed > 0.0 { *turn } else { 0.0 };
                }
            }
        }
        // Who is in front, for telling a queue from being stuck.
        let mut front = None;
        if wish > 0.05 {
            let mut least = f32::MAX;
            for (far, number) in near.iter().take_while(|one| one.0 < f32::MAX) {
                let to = self.seen[*number as usize].at - me.at;
                let far = far.sqrt();
                if to.dot(ahead) > far * 0.5 && far < me.half + self.seen[*number as usize].half + 0.55 && far < least {
                    least = far;
                    front = Some(*number);
                }
            }
            if front.is_none() && car_count > 0 && best.2 != u32::MAX && !self.seen[best.2 as usize].walks {
                front = Some(best.2);
            }
        }
        let unit = &mut self.units[n];
        if bend != 0.0 {
            (unit.bend, unit.bend_until) = (bend, self.now + 1.0);
        }
        unit.want = best.1;
        unit.cap = if danger { fast } else { top };
        unit.front = front;
        unit.back = danger;
    }

    // -- vehicles -------------------------------------------------------------------------------

    fn steer_wheels(&mut self, n: usize, lead: Lead) {
        let me = self.seen[n];
        let unit = &self.units[n];
        let net = &self.ground.nets[unit.net];
        let brake = unit.kind.brake * 0.8;
        if lead.back {
            // In reverse it follows its way and only stops for others.
            let dir = (lead.aim - me.at).norm_or(-me.dir);
            let (room, front) = self.room_ahead(n, dir, me.tail(), 10.0);
            let cap = lead.cap.min(unit.kind.speed * 0.4).min((2.0 * brake * (room - 0.5).max(0.0)).sqrt());
            let unit = &mut self.units[n];
            (unit.want, unit.cap, unit.back, unit.front) = (-dir, cap, true, front);
            return;
        }
        let want = (lead.aim - me.at).norm_or(me.dir);
        let mut near: [u32; 8] = [0; 8];
        let mut count = 0;
        for other in self.wheels.near(me.at, 30.0) {
            let one = &self.seen[other as usize];
            if other as usize == n || one.at.dist2(me.at) > 900.0 || count == 8 {
                continue;
            }
            // Who is behind and goes the same way looks out himself.
            let to = one.at - me.at;
            if to.dot(want) < -(me.long + one.long * 0.5) && one.vel.dot(want) >= -0.1 {
                continue;
            }
            near[count] = other;
            count += 1;
        }
        match self.sets_off(n) {
            Start::Go => {}
            Start::Wait(other) => {
                let unit = &mut self.units[n];
                (unit.want, unit.cap, unit.back, unit.front, unit.holds) = (me.dir, 0.0, false, Some(other), true);
                return;
            }
            Start::Out(nose, back) => {
                let unit = &mut self.units[n];
                (unit.want, unit.cap, unit.back, unit.front) = (nose, lead.cap.min(OUT), back, None);
                return;
            }
        }
        let fast = lead.cap.max(2.5);
        let look = (me.long + 3.0 + lead.cap * 1.3).min(lead.rest + 1.0).max(1.0);
        let mut best = (f32::MAX, want, 0.0, None::<(f32, u32)>);
        for turn in TURNS_WHEELS {
            if count == 0 && turn != 0.0 {
                break;
            }
            let (sin, cos) = turn.sin_cos();
            let dir = want * cos + want.left() * sin;
            let mut price = turn.abs() * 0.9 + (turn - unit.bend).abs() * 0.25 + if turn > 0.0 { 0.04 } else { 0.0 };
            if price >= best.0 {
                continue;
            }
            if turn != 0.0 {
                if !self.ground.lane_free(net, me.at, me.at + dir * look.min(4.0)) {
                    price += 3.0;
                } else if !self.ground.lane_free(net, me.at, me.at + dir * look) {
                    price += 0.9;
                }
            }
            if price >= best.0 {
                continue;
            }
            let mut met: Option<(f32, u32)> = None;
            for other in &near[..count] {
                let one = &self.seen[*other as usize];
                for t in [0.3, 0.7, 1.2, 1.8, 2.5, 3.3] {
                    let at = me.at + dir * (fast * t).min(lead.rest);
                    let by = one.vel * t;
                    let to = one.at + by - at;
                    let far = me.corner + one.corner + 0.35;
                    let mut then = me;
                    (then.at, then.dir) = (V2::ZERO, dir);
                    let mut there = *one;
                    there.at = to;
                    if to.len2() < far * far && then.apart(&there) < 0.35 {
                        // The other one gives way when I have the right of way.
                        let gives = one.going && one.vel.len() > 0.5 && one.weight < me.weight && t > 0.8;
                        let bad = (1.0 - t / AHEAD_WHEELS) * if gives { 0.5 } else { 1.7 } + 0.2;
                        price += bad;
                        if met.is_none_or(|met| t < met.0) {
                            met = Some((t, *other));
                        }
                        break;
                    }
                }
            }
            if price < best.0 {
                best = (price, dir, turn, met);
            }
        }
        let (_, dir, turn, met) = best;
        let (room, mut front) = self.room_ahead(n, dir, me.nose(), 24.0);
        let mut cap = lead.cap;
        if let Some(other) = front {
            let one = &self.seen[other as usize];
            let along = one.vel.dot(dir).max(0.0);
            let keep = if one.walks { 0.8 } else { 1.2 };
            cap = cap.min((2.0 * brake * (room - keep).max(0.0)).sqrt() + along);
            if room > 5.0 {
                front = None;
            }
        }
        if let Some((t, other)) = met {
            let one = &self.seen[other as usize];
            // Our ways cross: the one without right of way lets the other through.
            if one.going && one.vel.len() > 0.5 && one.weight > me.weight && one.vel.dot(dir) < 0.7 * one.vel.len() {
                cap = cap.min(if t < 1.0 { 0.0 } else { lead.cap * 0.35 });
                front = front.or(Some(other));
            }
        }
        let unit = &mut self.units[n];
        // In a queue before a narrow piece the one ahead is not always in front of it.
        (unit.want, unit.cap, unit.back, unit.front, unit.bend) = (dir, cap, false, front.or(unit.front), turn);
    }

    /// Where several stand close together and set off, one goes after the other, the front one first. Who has no room to turn
    /// between those beside it drives straight out of the row, forwards or backwards, and turns there; who would turn or drive
    /// into somebody who is about to go away waits until he has gone.
    fn sets_off(&self, n: usize) -> Start {
        let (me, unit) = (&self.seen[n], &self.units[n]);
        let far = unit.kind.length;
        if unit.at.dist(unit.begun) > far * 1.3 || unit.reverse > 0.0 || unit.aside.is_some() {
            return Start::Go;
        }
        // Who only comes by counts no more than anywhere else on the way.
        let comes_by = |one: &Unit| one.drives() && one.at.dist(one.begun) > one.kind.length * 1.3;
        let near: Vec<(u32, Hull, f32)> = self
            .wheels
            .near(me.at, me.corner + self.longest + far + 2.0)
            .filter(|other| *other as usize != n && !comes_by(&self.units[*other as usize]))
            .map(|other| (other, self.seen[other as usize].hull()))
            .filter(|(_, hull)| hull.at.dist(me.at) < me.corner + hull.long + hull.wide + far)
            .map(|(other, hull)| (other, hull, me.hull().apart(&hull)))
            .collect();
        if near.is_empty() {
            return Start::Go;
        }
        let want = self.leaves_to(n);
        let angle = me.dir.cross(want).atan2(me.dir.dot(want));
        let parts = (angle.abs() / 0.25).ceil().max(1.0) as i32;
        let hits = |body: &Hull| near.iter().find(|(_, hull, now)| body.apart(hull) < 0.3f32.min(now - 0.05)).map(|(other, ..)| *other);
        // It turns there and drives on a little: into whom?
        let turns = |at: V2, solid: bool| -> Option<Option<u32>> {
            (1..=parts + 2).find_map(|part| {
                let dir = V2::from_angle(me.dir.angle() + angle * (part.min(parts) as f32 / parts as f32));
                let body = Hull { at: at + want * ((part - parts).max(0) as f32 * 1.5), dir, wide: me.half, long: me.end };
                hits(&body).map(Some).or_else(|| (solid && self.ground.hull_gap(&body, SKIN) < SKIN).then_some(None))
            })
        };
        let Some(Some(first)) = turns(me.at, false) else { return Start::Go };
        // Who is further ahead on his way goes first. Nobody is polite for ever.
        let polite = unit.tries < 2 && unit.waited < START;
        let before = |other: u32| {
            let (one, there) = (&self.units[other as usize], &self.seen[other as usize]);
            let (mine, his) = ((there.at - me.at).dot(want), (me.at - there.at).dot(self.leaves_to(other as usize)));
            // He is about to go, or goes as soon as the one before him has gone.
            let goes = |one: &Unit| self.now - one.drove < 0.5 || one.waited < 1.0;
            let leaves = goes(one) || one.front.is_some_and(|front| goes(&self.units[front as usize]));
            polite && leaves && one.drives() && one.tries < 2 && !one.way.steps.is_empty() && (mine > his || mine == his && (other as usize) < n)
        };
        if before(first) {
            return Start::Wait(first);
        }
        let mut best: Option<(f32, bool)> = None;
        let mut waits = None;
        for back in [false, true] {
            let sign = if back { -1.0 } else { 1.0 };
            for metres in 1..=(far + 3.0) as i32 {
                let price = metres as f32 + if back { 3.0 } else { 0.0 };
                if best.is_some_and(|best| best.0 <= price) {
                    break;
                }
                let body = Hull { at: me.at + me.dir * (sign * metres as f32), dir: me.dir, wide: me.half, long: me.end };
                if let Some(other) = hits(&body) {
                    waits = waits.or(Some(other).filter(|other| before(*other)));
                    break;
                }
                if self.ground.hull_gap(&body, SKIN) < SKIN {
                    break;
                }
                if turns(body.at, true).is_none() {
                    best = Some((price, back));
                }
            }
        }
        match (best, waits) {
            // Forwards it already turns as far as there is room.
            (Some((_, false)), _) => Start::Out(V2::from_angle(me.dir.angle() + angle.clamp(-0.45, 0.45)), false),
            (Some((_, true)), _) => Start::Out(me.dir, true),
            (None, Some(other)) => Start::Wait(other),
            (None, None) => Start::Go,
        }
    }
    /// The direction of its way over the first metres.
    fn leaves_to(&self, n: usize) -> V2 {
        let (unit, me) = (&self.units[n], &self.seen[n]);
        let steps = unit.way.steps.get(unit.on..).unwrap_or(&[]);
        let step = steps.iter().find(|step| step.at.dist(me.at) > unit.kind.length).or(steps.last());
        step.map_or(me.dir, |step| (step.at - me.at).norm_or(me.dir))
    }

    /// Metres that are free in one direction from the end of its body, and who is there.
    fn room_ahead(&self, n: usize, dir: V2, from: V2, most: f32) -> (f32, Option<u32>) {
        let me = &self.seen[n];
        let mut best = (most, None);
        let reach = most * 0.5 + 2.0;
        let middle = from + dir * (most * 0.5);
        for other in self.wheels.near(middle, reach + self.longest) {
            if other as usize == n {
                continue;
            }
            let one = &self.seen[other as usize];
            let room = me.half + one.half + 0.25;
            let mut far = 0.0;
            while far < best.0 {
                let p = from + dir * far;
                let apart = on_piece(p, one.tail(), one.nose()).dist(p) - room;
                if apart <= 0.0 {
                    best = (far, Some(other));
                    break;
                }
                far += apart.max(0.4);
            }
        }
        for other in self.feet.near(middle, reach) {
            let one = &self.seen[other as usize];
            let to = one.at - from;
            let far = to.dot(dir);
            if far > -1.0 && far < best.0 && (to - dir * far).len() < me.half + one.half + 0.1 {
                best = ((far - one.half).max(0.0), Some(other));
            }
        }
        best
    }

    // -- moving -----------------------------------------------------------------------------------

    pub(crate) fn move_on(&mut self, n: usize, dt: f32) {
        if let Some((to, head)) = self.units[n].free_to {
            self.slide(n, to, head, dt);
        } else if self.units[n].kind.walks {
            self.walk(n, dt);
        } else {
            self.roll(n, dt);
        }
        if !self.units[n].kind.walks {
            // Whoever moves after it in this step looks at where it is now: two who turn at once would else get into each other.
            (self.seen[n].at, self.seen[n].dir) = (self.units[n].at, V2::from_angle(self.units[n].head));
        }
    }

    fn walk(&mut self, n: usize, dt: f32) {
        let unit = &mut self.units[n];
        unit.shove = (unit.shove - dt).max(0.0);
        if unit.want == V2::ZERO && unit.vel.len2() < 1e-4 {
            unit.vel = V2::ZERO;
            unit.speed = 0.0;
            unit.turning = 0.0;
            if !unit.under_way && unit.aside.is_none() {
                if let Some(face) = unit.face {
                    let by = wrap(face - unit.head);
                    if by.abs() > 0.02 {
                        unit.turning = by.signum() * (unit.kind.turn * 0.5).min(by.abs() / dt);
                        unit.head = wrap(unit.head + unit.turning * dt);
                    }
                }
            }
            return;
        }
        let hurry = if unit.back { 2.2 } else { 1.0 };
        let change = unit.want - unit.vel;
        let limit = if unit.want.dot(change) > 0.0 { unit.kind.gain } else { unit.kind.brake } * hurry * dt;
        unit.vel += change.at_most(limit);
        // The front follows the way it goes; sideways and backwards it only takes small steps.
        // It looks where it has been going for a moment, not where every small step goes.
        let looks = unit.look;
        unit.look = looks + (unit.vel - looks) * (dt * 3.5 * hurry).min(1.0);
        let mut turning = 0.0;
        // Who stands about and is nudged a little does not turn round for that.
        let rests = !unit.under_way && unit.aside.is_none() && unit.post.is_some_and(|post| post.dist(unit.at) < 0.35);
        if unit.look.len() > 0.25 && !rests {
            let by = wrap(unit.look.angle() - unit.head);
            let by = if by.abs() < 0.08 && unit.turning == 0.0 { 0.0 } else { by };
            turning = by.clamp(-unit.kind.turn * hurry * dt, unit.kind.turn * hurry * dt);
            unit.head = wrap(unit.head + turning);
            let off = (by - turning).abs();
            if off > 0.6 {
                let most = (0.9f32).max(unit.kind.speed * (1.0 - (off - 0.6) * 0.8));
                unit.vel = unit.vel.at_most(most);
            }
        }
        unit.turning = turning / dt;
        let (from, to) = (unit.at, unit.at + unit.vel * dt);
        self.units[n].at = self.dry(n, from, to);
    }

    /// Nobody walks or is pushed into water: along its edge instead.
    fn dry(&self, n: usize, from: V2, to: V2) -> V2 {
        let closed = self.ground.nets[self.units[n].net].closed;
        let wet = |p: V2| closed >> self.ground.surface(p) & 1 == 1;
        if closed == 0 || !wet(to) || wet(from) {
            return to;
        }
        let (x, z) = (v2(to.x, from.z), v2(from.x, to.z));
        if !wet(x) {
            x
        } else if !wet(z) {
            z
        } else {
            from
        }
    }

    fn roll(&mut self, n: usize, dt: f32) {
        let unit = &self.units[n];
        let idle = !unit.under_way && unit.aside.is_none_or(|aside| aside.there);
        if idle && unit.speed.abs() < 0.01 && unit.reverse <= 0.0 {
            let mut turning = 0.0;
            // It drove off somebody's road and stands there as it got there: turned otherwise it may be in his way again.
            let drove_out = unit.aside.is_some() && !unit.rails.is_empty();
            if let Some(face) = unit.face.or(unit.settle).filter(|_| unit.kind.circle <= 0.0 && !drove_out) {
                let by = wrap(face - unit.head);
                if by.abs() > 0.02 {
                    turning = by.signum() * (unit.kind.turn * 0.7).min(by.abs() / dt);
                }
            }
            let (at, head) = (unit.at, wrap(unit.head + turning * dt));
            let may = turning != 0.0 && self.may_stand(n, at, head);
            let unit = &mut self.units[n];
            (unit.speed, unit.vel, unit.turning) = (0.0, V2::ZERO, 0.0);
            if may {
                (unit.head, unit.turning) = (head, turning);
            }
            return;
        }
        let mut want = unit.want;
        let mut cap = unit.cap;
        let mut back = unit.back;
        if unit.under_way && unit.aside.is_none() {
            // The speed was meant for a moment ago. Before the goal it brakes by the metres that are left now.
            cap = cap.min((1.8 * unit.kind.brake * self.rest_of(n)).sqrt().max(0.25));
        }
        if unit.reverse > 0.0 {
            // Backs off a little to get free: away from where it wanted to go.
            back = unit.off.unwrap_or(!unit.back);
            want = V2::from_angle(unit.head);
            cap = (unit.kind.speed * 0.3).clamp(1.0, 2.5);
        }
        let off = (unit.reverse > 0.0).then_some(back);
        let looks = V2::from_angle(unit.head);
        let by = looks.cross(want).atan2(looks.dot(want));
        let kind = &unit.kind;
        // The more it has to turn, the slower it goes. In reverse it steers with its tail.
        let keen = if kind.circle > 0.0 { (1.25 - by.abs() * 0.6).clamp(0.3, 1.0) } else { ((by.cos() - 0.35) / 0.65).clamp(0.0, 1.0) };
        let wish = cap * keen * if back { -1.0 } else { 1.0 };
        let slower = wish.abs() < unit.speed.abs() || wish * unit.speed < 0.0;
        let most = if slower { kind.brake } else { kind.gain } * dt;
        let speed = unit.speed + (wish - unit.speed).clamp(-most, most);
        let mut rate = kind.turn;
        if kind.circle > 0.0 {
            rate = rate.min(speed.abs() / kind.circle);
        }
        // Where it stands it does not turn its nose to and fro: the other way only after a moment.
        if unit.speed.abs() < 0.4 && by * unit.swing.0 < 0.0 && self.now - unit.swing.1 < 0.6 {
            rate = 0.0;
        }
        // Slowly out of a turn, so that it does not swing.
        let turn = by.clamp(-rate * dt, rate * dt);
        let (at, head) = (unit.at, unit.head);
        let step = |head: f32, speed: f32, slip: f32| at + V2::from_angle(head) * (speed * dt) + V2::from_angle(head).right() * (slip * dt);
        let new = wrap(head + turn);
        let still = if kind.circle > 0.0 { head } else { new };
        // As it likes; else only straight on, else only turning.
        let (mut done, mut scrapes) = (None, false);
        let ahead = if back { -1.0f32 } else { 1.0 };
        'tries: for (number, (head_then, then)) in [(new, speed), (head, speed), (still, 0.0)].into_iter().enumerate() {
            if number == 1 && by.abs() > 0.05 {
                // Something beside it does not let it turn, a wall along its whole side: driving on along that, forward or
                // back, it draws away from there.
                let across = by.abs() > 1.0;
                let first = if across && unit.speed.abs() > 0.05 { unit.speed.signum() } else { ahead };
                for sign in [first, -first] {
                    if sign != ahead && !across {
                        continue;
                    }
                    let wish = sign * wish.abs().max(cap.min(1.2));
                    let then = unit.speed + (wish - unit.speed).clamp(-kind.gain * dt, kind.gain * dt);
                    let to = step(head_then, then, -by.signum() * ahead * 0.28);
                    if self.may_stand(n, to, head_then) {
                        done = Some((to, head_then, then, number));
                        break 'tries;
                    }
                }
            }
            if number == 1 && by.abs() > 1.3 && !back {
                continue;
            }
            let to = step(head_then, then, 0.0);
            if self.may_stand(n, to, head_then) {
                done = Some((to, head_then, then, number));
                break;
            }
        }
        // It touches something: with less of a turn, or scraping along a little to one side. Who stands like that for
        // longer does not try it in every step.
        if done.is_none() && (unit.wedged < 0.4 || (self.tick + n as u32) % 6 == 0) {
            let slow = speed.clamp(-1.2, 1.2);
            'all: for (share, then) in [(0.4, slow), (0.15, slow), (1.0, 0.0), (0.0, slow)] {
                for slip in [0.0, 0.25, -0.25] {
                    if kind.circle > 0.0 && then == 0.0 || slip == 0.0 && (then == 0.0 || share == 0.0) {
                        continue;
                    }
                    let head_then = wrap(head + turn * share);
                    let to = step(head_then, then, slip);
                    if self.may_stand(n, to, head_then) {
                        (done, scrapes) = (Some((to, head_then, then, 1)), true);
                        break 'all;
                    }
                }
            }
        }
        let unit = &mut self.units[n];
        let (to, head_then, then, number) = done.unwrap_or((at, head, 0.0, 3));
        unit.vel = (to - at) * (1.0 / dt);
        unit.turning = wrap(head_then - head) / dt;
        if unit.turning.abs() > 0.15 {
            unit.swing = (unit.turning.signum(), self.now);
        }
        (unit.at, unit.head, unit.speed) = (to, head_then, then);
        let moved = unit.vel.len() > 0.1 || unit.turning.abs() > 0.15;
        if moved {
            unit.drove = self.now;
        }
        if (!moved || scrapes || number == 1 && then.abs() < 0.6) && cap > 0.3 {
            unit.wedged += dt;
        } else if moved && number == 0 {
            // A little turn now and then while its nose scrapes along a wall is not getting on yet.
            unit.wedged = if unit.vel.len() > 0.6 || cap < 1.0 { 0.0 } else { (unit.wedged - dt * 0.5).max(0.0) };
        }
        unit.off = off;
        unit.reverse = if unit.reverse > 0.0 && number < 2 { (unit.reverse - unit.vel.len() * dt - dt * 0.2).max(0.0) } else { 0.0 };
    }

    /// A vehicle may be here like this: in nothing solid and in no other vehicle, or at least less than now.
    pub(crate) fn may_stand(&self, n: usize, at: V2, head: f32) -> bool {
        let unit = &self.units[n];
        let dir = V2::from_angle(head);
        let (half, long) = (unit.kind.half(), unit.kind.long());
        let now = V2::from_angle(unit.head);
        let parts = if long < 0.05 { 0 } else { (long / (half * 0.6).max(0.2)).ceil().max(1.0) as i32 };
        let along = |part: i32| if parts == 0 { 0.0 } else { long * part as f32 / parts as f32 };
        // The edge of the map is a wall for its middle.
        let rim = self.ground.rim(at);
        if rim < half && rim < self.ground.rim(unit.at) - 1e-4 {
            return false;
        }
        let mut me = self.seen[n];
        (me.at, me.dir) = (at, dir);
        // Where it sets off it keeps a little more off those beside it, as long as that goes.
        let starts = unit.under_way && unit.aside.is_none() && unit.tries == 0 && unit.wedged < 0.6 && unit.at.dist(unit.begun) < unit.kind.length * 1.3;
        let then = self.ground.hull_gap(&me.hull(), SKIN);
        if then < SKIN {
            // It touches something: that is only allowed when it touched it before and gets no deeper.
            let mut old = me;
            (old.at, old.dir) = (unit.at, now);
            if then < self.ground.hull_gap(&old.hull(), SKIN) - 2e-4 {
                return false;
            }
        }
        // Not into water; with an end of it over the edge already it may move, but not with its middle.
        let net = &self.ground.nets[unit.net];
        if net.closed != 0 {
            let wet = |at: V2| net.closed >> self.ground.surface(at) & 1 == 1;
            let any = |at: V2, dir: V2| (-parts..=parts).any(|part| wet(at + dir * along(part)));
            if any(at, dir) && (!any(unit.at, now) || wet(at) && !wet(unit.at)) {
                return false;
            }
        }
        for other in self.wheels.near(at, me.corner + self.longest + 0.2) {
            if other as usize == n {
                continue;
            }
            let other = &self.seen[other as usize];
            if other.at.dist(at) > me.corner + other.corner + 0.1 {
                continue;
            }
            let then = me.apart(other);
            // Wedged between others for long, it may scrape along them.
            let least = if unit.tries >= 3 { 0.01 } else if starts { 0.25 } else { 0.08 };
            if then < least && then < self.seen[n].apart(other) - 1e-4 {
                return false;
            }
        }
        // People are pushed aside, but nobody is crushed against a wall.
        let (hull, old) = (me.hull(), self.seen[n].hull());
        for other in self.feet.near(at, me.corner + 0.5) {
            let there = self.units[other as usize].at;
            let room = self.seen[other as usize].half;
            let then = hull.gap(there) - room;
            if then < -0.1 && then < old.gap(there) - room - 1e-4 {
                return false;
            }
        }
        true
    }

    /// Nobody stands in anybody or in anything solid: people give way to each other, to vehicles and to walls.
    pub(crate) fn part(&mut self, n: usize, dt: f32) {
        if !self.units[n].kind.walks || self.units[n].free_to.is_some() {
            self.seen[n].at = self.units[n].at;
            self.seen[n].dir = V2::from_angle(self.units[n].head);
            self.seen[n].vel = self.units[n].vel;
            return;
        }
        let from = self.units[n].at;
        let mut at = from;
        let half = self.units[n].kind.half();
        let mine = if self.units[n].shove > 0.0 { 0.15 } else if self.seen[n].going { 0.5 } else { 0.75 };
        let mut push = V2::ZERO;
        for other in self.feet.near(at, 1.6) {
            let other = other as usize;
            if other == n {
                continue;
            }
            let there = self.units[other].at;
            let room = half + self.units[other].kind.half() - 0.04;
            let away = at - there;
            let far = away.len2();
            if far >= room * room {
                continue;
            }
            let far = far.sqrt();
            // Exactly in one place: the one who came later goes one way, the other the other way.
            let dir = away.norm_or(V2::from_angle(n as f32 * 2.4));
            push += dir * ((room - far) * mine);
        }
        let most = (self.units[n].kind.speed * 1.2).max(2.0) * dt;
        at += push.at_most(most);
        if self.any_wheels {
            for other in self.wheels.near(at, self.longest + half + 0.5) {
                let car = &self.seen[other as usize];
                let (gap, out) = car.hull().push(at);
                if gap < half {
                    at += out * (half - gap).min((car.vel.len() * 1.5 + 4.0) * dt);
                }
            }
        }
        // Out of walls, whatever pushed it there. From deep inside it walks out at its own speed.
        // Where it is narrower than its shoulders it goes through sideways: no wider there than its way was planned.
        let pushed = at;
        'wide: for wide in [half, self.ground.nets[self.units[n].net].radius.min(half)] {
            at = pushed;
            for _ in 0..3 {
                let Some(gap) = self.ground.nearer(at, wide) else { break 'wide };
                let (_, out) = self.ground.gap(at);
                let deep = wide - gap;
                if deep <= 1e-4 {
                    break 'wide;
                }
                if deep > wide * 1.5 {
                    at += out * (self.units[n].kind.speed * dt).min(deep);
                    break 'wide;
                }
                at += out * deep;
            }
        }
        if self.any_wheels {
            // Between a vehicle and a wall: out along its side, by the shorter way that is open.
            for other in self.wheels.near(at, self.longest + half + 0.5) {
                let car = &self.seen[other as usize];
                if car.hull().gap(at) < half - 0.08 {
                    let near = if (at - car.at).dot(car.dir) >= 0.0 { car.dir } else { -car.dir };
                    let open = |dir: V2| self.ground.nearer(at + dir * (half + 0.5), half * 0.8).is_none();
                    let along = if !open(near) && open(-near) { -near } else { near };
                    at += along * (self.units[n].kind.speed.max(2.0) * dt);
                    if let Some(gap) = self.ground.nearer(at, half) {
                        at += self.ground.gap(at).1 * (half - gap).max(0.0);
                    }
                }
            }
        }
        at = self.dry(n, from, at);
        let (low, high) = (self.ground.low, self.ground.high);
        at = v2(at.x.clamp(low.x, high.x), at.z.clamp(low.z, high.z));
        let unit = &mut self.units[n];
        let shift = at - from;
        unit.at = at;
        if shift.len2() > 1e-8 {
            // What was pushed back is not kept as speed.
            let dir = shift.norm_or(V2::ZERO);
            let into = unit.vel.dot(dir);
            if into < 0.0 {
                unit.vel -= dir * into;
            }
        }
        unit.speed = unit.vel.len();
        self.seen[n].at = at;
        self.seen[n].vel = unit.vel;
        self.seen[n].dir = V2::from_angle(unit.head);
    }
}

/// What a vehicle does that stands close to others and sets off.
enum Start {
    Go,
    /// Until this one has gone.
    Wait(u32),
    /// Out of the row first, with its nose this way; true: backwards.
    Out(V2, bool),
}

/// Seconds until two meet: `to` is where the other one is, `v` how we move seen from it.
fn meets(to: V2, v: V2, room: f32, most: f32) -> Option<f32> {
    let c = to.len2() - room * room;
    let b = to.dot(v);
    if b <= 0.0 {
        return None;
    }
    if c < 0.0 {
        return Some(0.0);
    }
    let a = v.len2();
    let d = b * b - a * c;
    if d <= 0.0 {
        return None;
    }
    let t = (b - d.sqrt()) / a;
    (t < most).then_some(t)
}

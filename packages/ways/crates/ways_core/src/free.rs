//! Out of trouble: who was put into a house, had a wreck dropped on it or is wedged between corners gets to
//! the nearest place where it can stand and turn. Right after it has joined at once, later by sliding there.
use crate::crowd::*;
use crate::geo::*;

/// Steps after joining in which it is simply set to a free place: nobody has seen it yet.
pub(crate) const FRESH: u8 = 20;
/// Metres per second a vehicle that is led creeps to the side at most: nobody sees that.
const CREEP: f32 = 0.28;
/// So much to the side for every metre forward or back still looks like driving.
const SLANT: f32 = 0.15;
/// Metres to a point for a vehicle that looks this way: what goes to the side beyond that counts much more.
fn shift(to: V2, looks: V2) -> f32 {
    to.len() + 4.0 * (to.cross(looks).abs() - to.dot(looks).abs() * SLANT).max(0.0)
}
/// Who is so deep in something goes straight through it to get out.
const DEEP: f32 = 0.35;
/// So many quarters of a second somebody on foot may be pushed to and fro between two things.
const PRESSED: u8 = 4;

impl Ways {
    /// It stands in something solid.
    pub(crate) fn stuck_in(&self, n: usize) -> bool {
        self.depth(n, self.units[n].at, V2::from_angle(self.units[n].head)) > 0.06
    }

    /// The nearest place, and the direction there, in which it touches nothing. Who is deep in something may
    /// go through it when there is no better way out.
    pub(crate) fn nearest_pose(&self, n: usize, reach: f32) -> Option<(V2, f32)> {
        let now = self.depth(n, self.units[n].at, V2::from_angle(self.units[n].head));
        let new = self.units[n].fresh > 0;
        let out = if new { None } else { self.pose_near(n, reach, now + 0.12) };
        if out.is_some() || !new && now < DEEP {
            return out;
        }
        // Straight through, as far as it takes: a whole hall may have been built on top of it.
        [reach, 50.0, 200.0].into_iter().find_map(|reach| self.pose_near(n, reach, f32::MAX))
    }
    fn pose_near(&self, n: usize, reach: f32, most: f32) -> Option<(V2, f32)> {
        let unit = &self.units[n];
        let net = &self.ground.nets[unit.net];
        let land = unit.post.filter(|_| unit.under_way).map_or(0, |post| net.land(post));
        let spot = |v: f32, n: usize| ((v / net.size).floor().max(0.0) as usize).min(n - 1);
        let (x0, x1) = (spot(unit.at.x - reach - net.low.x, net.nx), spot(unit.at.x + reach - net.low.x, net.nx));
        let (z0, z1) = (spot(unit.at.z - reach - net.low.z, net.nz), spot(unit.at.z + reach - net.low.z, net.nz));
        let mut best: Option<(f32, V2, f32)> = None;
        for z in z0..=z1 {
            for x in x0..=x1 {
                let square = z * net.nx + x;
                if net.cost[square] == 0 {
                    continue;
                }
                let mut at = net.middle(square);
                // To the side it only shuffles: rather forward or back.
                let mut price = if net.walks || most == f32::MAX { at.dist(unit.at) } else { shift(at - unit.at, V2::from_angle(unit.head)) };
                let known = land != 0 && net.land.known;
                if net.walks && known && net.label[square] != land || land == 0 && !net.is_large(square) {
                    price += 6.0;
                }
                if price > reach || best.is_some_and(|best| best.0 <= price) {
                    continue;
                }
                let mut turn = 0.0;
                if !net.walks {
                    let mut least = f32::MAX;
                    for dir in (0..8).filter(|dir| net.may(square * 8 + dir)) {
                        let by = wrap(dir as f32 * std::f32::consts::FRAC_PI_4 - unit.head);
                        if by.abs() > 1.6 {
                            continue;
                        }
                        // Where it can stand as it is it does not turn; and it has to get away from there.
                        let by = if net.fit[square] == 0xFF && !net.is_moved(square) { 0.0 } else { by };
                        let lost = known && net.number_of(square * 8 + dir) != land;
                        let worth = by.abs() * 1.5 + if lost { 6.0 } else { 0.0 };
                        if worth < least {
                            (least, turn) = (worth, by);
                            if net.is_moved(square) {
                                let stand = net.stand(square * 8 + dir);
                                (at, turn) = (stand.0, wrap(stand.1 - unit.head));
                            }
                        }
                    }
                    price += least;
                }
                if price > reach || best.is_some_and(|best| best.0 <= price) {
                    continue;
                }
                let head = wrap(unit.head + turn);
                if most == f32::MAX && !net.walks && unit.fresh == 0 && !(1..4).all(|part| self.others_free(n, unit.at.lerp(at, part as f32 * 0.25), head)) {
                    // Somebody stands in the straight way out.
                    price += 10.0;
                    if price > reach || best.is_some_and(|best| best.0 <= price) {
                        continue;
                    }
                }
                if self.others_free(n, at, head) && (most == f32::MAX || self.slides(n, at, head, most)) {
                    best = Some((price, at, head));
                }
            }
        }
        best.map(|(_, at, head)| (at, head))
    }

    /// How deep its body is in something solid when it stands there; 0 when it is free.
    pub(crate) fn depth(&self, n: usize, at: V2, dir: V2) -> f32 {
        let kind = &self.units[n].kind;
        if kind.walks {
            return self.ground.nearer(at, kind.half()).map_or(0.0, |gap| kind.half() - gap);
        }
        (-self.ground.hull_gap(&Hull { at, dir, wide: kind.half(), long: kind.end() }, 0.0)).max(0.0)
    }

    /// On the straight way there it only grazes what is solid, or gets no deeper into it than it is already.
    fn slides(&self, n: usize, to: V2, head: f32, most: f32) -> bool {
        let unit = &self.units[n];
        let by = wrap(head - unit.head);
        let parts = (unit.at.dist(to) / 0.7).max(by.abs() / 0.25).ceil().max(1.0) as i32;
        (1..parts).all(|part| {
            let share = part as f32 / parts as f32;
            !self.into_water(n, unit.at.lerp(to, share)) && self.depth(n, unit.at.lerp(to, share), V2::from_angle(unit.head + by * share)) < most
        })
    }
    /// There is water where it stands on dry ground now.
    pub(crate) fn into_water(&self, n: usize, at: V2) -> bool {
        let unit = &self.units[n];
        let closed = self.ground.nets[unit.net].closed;
        let wet = |at: V2| closed >> self.ground.surface(at) & 1 == 1;
        closed != 0 && wet(at) && !wet(unit.at)
    }

    /// No other vehicle stands there; people do not count, they step aside.
    fn others_free(&self, n: usize, at: V2, head: f32) -> bool {
        let mut me = self.seen[n];
        (me.at, me.dir) = (at, V2::from_angle(head));
        let reach = me.corner + self.longest + 0.5;
        self.wheels.near(at, reach).all(|other| {
            let other = other as usize;
            // Who is just being led somewhere counts where he will stand, too: else two are led to the same place.
            let one = &self.units[other];
            let later = one.free_to.map(|to| if one.rail > 0 { one.rails.last().copied().unwrap_or(to) } else { to });
            other == n || !one.alive || me.apart(&self.seen[other]) > 0.1
                && later.is_none_or(|(at, head)| me.apart(&Seen { at, dir: V2::from_angle(head), ..self.seen[other] }) > 0.1)
        })
    }

    /// In the first moments it is set to a free place at once.
    pub(crate) fn settle_in(&mut self, n: usize) {
        if !self.ground.nets[self.units[n].net].ready {
            return;
        }
        self.units[n].fresh -= 1;
        // The solids round it are often built a moment later: so it is looked at more than once.
        if self.units[n].fresh % 4 != 1 || !self.stuck_in(n) && !self.tangled(n) {
            return;
        }
        let Some((at, head)) = self.nearest_pose(n, 16.0) else { return };
        let unit = &mut self.units[n];
        (unit.at, unit.head) = (at, head);
        if unit.under_way {
            self.ask(n, false);
        } else {
            unit.post = Some(at);
        }
        self.see(n);
    }

    /// It stands where the search for ways does not count it as standing: too near to a corner, or askew.
    /// Right where it stands no pose is connected with its goal, but there are some near by.
    pub(crate) fn off_the_land(&self, n: usize) -> bool {
        let unit = &self.units[n];
        let net = &self.ground.nets[unit.net];
        let Some(post) = unit.post.filter(|_| net.land.known) else { return false };
        net.land(unit.at) != net.land(post) && net.home(unit.at) == net.land(post)
    }
    /// Where it stands it cannot turn into the first metres of its way: too near to a wall.
    pub(crate) fn cannot_begin(&self, n: usize) -> bool {
        let unit = &self.units[n];
        let Some(first) = unit.way.steps.first().filter(|_| self.stuck_in(n) == false) else { return self.off_the_land(n) };
        let looks = V2::from_angle(unit.head);
        let to = if first.back { -first.dir } else { first.dir };
        self.off_the_land(n) || unit.kind.circle <= 0.0 && to.dot(looks) < 0.94 && !self.swings_free(n, to)
    }
    /// Turning on the spot it touches nothing solid.
    fn swings_free(&self, n: usize, to: V2) -> bool {
        let unit = &self.units[n];
        let by = wrap(to.angle() - unit.head);
        let parts = (by.abs() / 0.12).ceil().max(1.0) as i32;
        let now = self.depth(n, unit.at, V2::from_angle(unit.head));
        (1..=parts).all(|part| self.depth(n, unit.at, V2::from_angle(unit.head + by * part as f32 / parts as f32)) <= now + 0.01)
    }
    pub(crate) fn off_the_net(&self, n: usize) -> bool {
        let unit = &self.units[n];
        let net = &self.ground.nets[unit.net];
        let Some(square) = net.index(unit.at) else { return true };
        if net.cost[square] == 0 {
            return true;
        }
        let eighth = (unit.head.rem_euclid(std::f32::consts::PI) / std::f32::consts::PI * 8.0).round() as u32 % 8;
        !net.walks && net.fit[square] >> eighth & 1 == 0
    }

    /// It stands in another vehicle, and it is the one of the two that has to go.
    fn tangled(&self, n: usize) -> bool {
        let unit = &self.units[n];
        // One of the two goes; when it finds no place, a few seconds later the other one.
        let turn = if (self.now / 3.0) as u32 % 2 == 0 { 0 } else { u32::MAX };
        !unit.kind.walks
            && self.wheels.near(unit.at, self.seen[n].corner + self.longest + 0.2).any(|other| {
                let one = &self.units[other as usize];
                let goes = (unit.under_way || unit.fresh > 0 || turn > 0, n as u32 ^ turn) > (one.under_way || one.fresh > 0 || turn > 0, other ^ turn);
                other as usize != n && one.alive && one.free_to.is_none() && goes && self.seen[n].apart(&self.seen[other as usize]) < -0.12
            })
    }

    /// Later it slides out, slowly.
    pub(crate) fn begin_free(&mut self, n: usize, reach: f32) -> bool {
        let deep = self.depth(n, self.units[n].at, V2::from_angle(self.units[n].head)) > DEEP || self.units[n].pressed > PRESSED;
        let tangled = self.tangled(n);
        if !deep && !tangled && self.led_in_vain(n) {
            return false;
        }
        let Some((at, head)) = self.nearest_pose(n, reach) else { return false };
        let over = deep && self.led_in_vain(n);
        self.drop_way(n);
        let now = self.now;
        let unit = &mut self.units[n];
        unit.led = (unit.at, now);
        unit.over = over;
        unit.through = deep || tangled;
        unit.rail = 0;
        // Its clock begins anew, also when it is led to where it was led before.
        unit.drag.1 = f32::MAX;
        unit.free_to = Some((at, head));
        unit.reverse = 0.0;
        unit.wedged = 0.0;
        true
    }

    /// Somebody on foot is caught between vehicles that stand, or between one and a wall: he squeezes past them, where
    /// there is hardly less room than he needs, to the nearest place where he can stand.
    pub(crate) fn begin_squeeze(&mut self, n: usize) -> bool {
        let unit = &self.units[n];
        let net = &self.ground.nets[unit.net];
        let half = unit.kind.half();
        let ahead = unit.way.steps.get(unit.on + 1).map_or(V2::ZERO, |step| (step.at - unit.at).norm_or(V2::ZERO));
        let near: Vec<usize> = self.wheels.near(unit.at, 9.5 + self.longest).map(|other| other as usize).collect();
        // How far he is from the next vehicle there.
        let room = |at: V2| {
            let mut me = self.seen[n];
            me.at = at;
            near.iter().filter(|other| self.units[**other].alive).map(|other| me.apart(&self.seen[*other])).fold(f32::MAX, f32::min)
        };
        let now = room(unit.at).min(0.0);
        let mut best: Option<(f32, V2)> = None;
        for ring in 2..=36 {
            for turn in 0..72 {
                let to = V2::from_angle(turn as f32 * std::f32::consts::TAU / 72.0);
                let at = unit.at + to * (ring as f32 * 0.25);
                let price = ring as f32 * 0.25 - to.dot(ahead);
                if best.is_some_and(|best| best.0 <= price) || room(at) < 0.1 || !self.ground.open(net, at) {
                    continue;
                }
                let thin = (1..ring).all(|part| {
                    let at = unit.at + to * (part as f32 * 0.25);
                    room(at) > now - half * 0.8 && !self.into_water(n, at) && self.ground.nearer(at, half).is_none_or(|gap| gap > half * 0.7)
                });
                if thin {
                    best = Some((price, at));
                }
            }
        }
        let Some((_, at)) = best else { return false };
        let head = (at - unit.at).angle();
        self.drop_way(n);
        let unit = &mut self.units[n];
        (unit.through, unit.rail, unit.free_to) = (true, 0, Some((at, head)));
        (unit.slow, unit.anchor) = (0.0, (unit.at, self.now));
        unit.drag.1 = f32::MAX;
        true
    }

    /// It was led a moment ago and is still here.
    fn led_in_vain(&self, n: usize) -> bool {
        let unit = &self.units[n];
        self.now - unit.led.1 < 4.0 && unit.at.dist(unit.led.0) < 0.5
    }

    /// Between corners where its steering gets nowhere it is led for some metres, as on rails, through the
    /// very poses the search went through: they are known to fit.
    pub(crate) fn begin_rail(&mut self, n: usize, most: usize) -> bool {
        let unit = &self.units[n];
        let looks = V2::from_angle(unit.head);
        let off = |pose: &(V2, f32)| shift(pose.0 - unit.at, looks) + wrap(pose.1 - unit.head).abs() * 1.5;
        let rail = &unit.way.rail;
        let Some(near) = (0..rail.len()).min_by(|a, b| off(&rail[*a]).total_cmp(&off(&rail[*b]))) else { return false };
        if off(&rail[near]) > 9.0 || near + 2 > rail.len() || self.led_in_vain(n) {
            return false;
        }
        let (to, head) = rail[near];
        if !self.slides(n, to, head, self.depth(n, unit.at, V2::from_angle(unit.head)) + 0.12) {
            return false;
        }
        let unit = &mut self.units[n];
        unit.led = (unit.at, self.now);
        (unit.reverse, unit.wedged, unit.rail, unit.through) = (0.0, 0.0, near + 1, false);
        unit.rails.clone_from(&unit.way.rail);
        unit.rails.truncate(near + most);
        unit.free_to = Some((to, head));
        true
    }

    /// It may be there like that while it is led: in nothing solid and in no other vehicle, or no deeper than now.
    fn led_free(&self, n: usize, at: V2, head: f32) -> bool {
        if self.into_water(n, at) {
            return false;
        }
        let unit = &self.units[n];
        if !unit.through {
            let before = self.depth(n, unit.at, V2::from_angle(unit.head));
            if self.depth(n, at, V2::from_angle(head)) > (before + 1e-5).max(0.06) {
                return false;
            }
        }
        if unit.kind.walks {
            return true;
        }
        let mut me = self.seen[n];
        (me.at, me.dir) = (at, V2::from_angle(head));
        self.wheels.near(at, me.corner + self.longest + 0.5).filter(|other| *other as usize != n).all(|other| {
            let other = &self.seen[other as usize];
            let (then, now) = (me.apart(other), self.seen[n].apart(other));
            then > 0.0 || then >= now - 1e-4 || unit.through && (now < 0.0 || unit.over)
        })
    }

    /// Moves on to the pose it is led to. A vehicle drives there: forward, back or turning on the spot, with its real
    /// speed; to the side it only creeps, except out of something that was built on top of it.
    pub(crate) fn slide(&mut self, n: usize, to: V2, head: f32, dt: f32) {
        let now = self.now;
        let unit = &mut self.units[n];
        let need = unit.at.dist(to) + wrap(head - unit.head).abs();
        if unit.drag.0 != to || need < unit.drag.1 - 0.1 {
            unit.drag = (to, need, now);
        }
        // Somebody has come between, or it only wriggles: it does not try for ever.
        let vain = now - unit.drag.2 > 2.5;
        let unit = &self.units[n];
        let kind = &unit.kind;
        let left = to - unit.at;
        // Who walks looks where he goes.
        let head = if kind.walks && left.len() > 0.05 { left.angle() } else { head };
        let by = wrap(head - unit.head);
        let looks = V2::from_angle(unit.head + by * 0.5);
        let last = unit.rail == 0 || unit.rail >= unit.rails.len();
        // Where it is after this step, how it looks then, and its speed.
        let (step, done) = if kind.walks || unit.through {
            let fast = if kind.walks { kind.speed.clamp(1.0, 3.0) } else { 1.6 };
            let share = (fast * dt / left.len().max(1e-6)).min(1.0);
            let turn = by.clamp(-kind.turn * dt, kind.turn * dt);
            let at = unit.at + left * share;
            let speed = if kind.walks { fast * share.min(left.len()) } else { left.dot(looks) * share / dt };
            let step = self.led_free(n, at, unit.head + turn).then_some((at, turn, speed));
            (step, left.len() < 0.03 && (kind.walks || by.abs() < 0.03))
        } else {
            let (along, side) = (left.dot(looks), left.dot(looks.right()));
            let fast = (unit.speed.abs() + kind.gain * dt).min((kind.speed * 0.35).clamp(1.0, 2.5));
            let share = dt / (along.abs() / fast).max(by.abs() / (kind.turn * 0.6)).max(dt);
            let slip = side.clamp(-CREEP * dt, CREEP * dt);
            let part = |(go, turn, slip): (f32, f32, f32)| {
                let (at, turn) = (unit.at + looks * (along * go) + looks.right() * slip, by * turn);
                let moves = at.dist(unit.at) + turn.abs() > 1e-4;
                (moves && self.led_free(n, at, unit.head + turn)).then_some((at, turn, along * go / dt))
            };
            let step = [(share, share, slip), (share, share, 0.0), (0.0, share, slip)].into_iter().find_map(part);
            // Turning, a corner of it touches something for a moment: it draws away from there a little.
            let step = step.or_else(|| {
                let (turn, aside, ahead) = (by * share * 0.2, looks.right() * (CREEP * dt), looks * (CREEP * 2.0 * dt));
                let turns = turn.abs() > 1e-3;
                [aside, -aside, -ahead, ahead].into_iter().map(|shift| unit.at + shift).find_map(|at| {
                    (turns && self.led_free(n, at, unit.head + turn)).then_some((at, turn, 0.0))
                })
            });
            let step = step.or_else(|| [(share, 0.0, slip), (0.0, 0.0, slip)].into_iter().find_map(part));
            // A little beside the next pose is good enough, as long as it goes on from there.
            (step, along.abs() < 0.03 && by.abs() < 0.03 && side.abs() < if last { 0.03 } else { 0.35 })
        };
        let unit = &mut self.units[n];
        let speed = std::mem::take(&mut unit.speed);
        if let Some((at, turn, speed)) = step.filter(|_| !done && !vain) {
            unit.speed = speed;
            unit.vel = (at - unit.at) * (1.0 / dt);
            unit.turning = turn / dt;
            (unit.at, unit.head) = (at, wrap(unit.head + turn));
            return;
        }
        (unit.vel, unit.turning) = (V2::ZERO, 0.0);
        if !done && !vain && unit.rail > 0 && unit.aside.is_some() && now - unit.drag.2 < 1.5 {
            // Somebody is just passing there.
            return;
        }
        unit.free_to = None;
        if done && unit.rail > 0 && unit.rail < unit.rails.len() {
            // It drives on without a stop.
            unit.speed = speed;
            unit.free_to = Some(unit.rails[unit.rail]);
            unit.rail += 1;
            return;
        }
        unit.rail = 0;
        if unit.aside.is_some_and(|aside| aside.there) {
            // Out of the knot, or the way out was closed again.
            if done {
                return;
            }
            unit.aside = None;
        }
        if unit.under_way || unit.aside.is_some() {
            self.ask(n, true);
            return;
        }
        let net = &self.ground.nets[unit.net];
        // It stays here, unless it can go back to where it stood.
        if unit.post.is_none_or(|post| post.dist(unit.at) < 1.0 || !self.ground.open(net, post)) {
            unit.post = Some(unit.at);
        } else if !unit.kind.walks {
            unit.under_way = true;
            self.ask(n, true);
            return;
        }
        if done && unit.told {
            (unit.told, unit.tries) = (false, 0);
            unit.state = State::Idle;
            let id = self.id(n);
            self.news.push(News::Free(id));
        }
    }

    /// Something was built on top of it, or the game put it into a house: it comes out, sent somewhere or not. When there
    /// is no way out at all the game is told.
    pub(crate) fn get_out(&mut self, n: usize) {
        let unit = &self.units[n];
        if (self.tick + n as u32) % 15 != 0 || unit.free_to.is_some() || unit.fresh > 0 {
            return;
        }
        let deep = self.depth(n, unit.at, V2::from_angle(unit.head));
        let moves = unit.under_way || unit.aside.is_some();
        // Whoever walks is pushed out of things by itself, but not where there is another one on the other side.
        let pressed = if unit.kind.walks && deep > unit.kind.half() * 0.3 { unit.pressed.saturating_add(1) } else { 0 };
        self.units[n].pressed = pressed;
        let unit = &self.units[n];
        let fine = pressed <= PRESSED && deep < if unit.kind.walks { unit.kind.half() + 0.1 } else if moves { DEEP } else { 0.06 };
        let tangled = self.tangled(n);
        if fine && !tangled || self.begin_free(n, 16.0) || tangled && self.drive_apart(n) {
            return;
        }
        let id = self.id(n);
        let unit = &mut self.units[n];
        if deep > DEEP && !unit.told {
            (unit.told, unit.told_at, unit.tries) = (true, unit.at, unit.tries.max(1));
            unit.state = State::Stuck(Reason::Wedged);
            self.news.push(News::Stuck(id, Reason::Wedged));
        }
    }
}

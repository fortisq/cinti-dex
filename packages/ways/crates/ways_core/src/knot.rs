//! Knots of vehicles. One of them backs out by itself; and when the small kinds of help have not undone a knot, the road is
//! cleared for one after the other: everybody else in it drives off that road and waits until the first one is through.
use crate::crowd::*;
use crate::geo::*;
use crate::poses::gets_on;
use std::cmp::Reverse;
use std::collections::{BTreeMap, BinaryHeap};

/// After so many seconds about the same place the road is cleared for a vehicle.
const LATE: f32 = 25.0;
/// The same when others round it do get on, or it only waits its turn: one of them was twelve metres away so lately.
const PATIENT: f32 = 50.0;
const RECENT: f32 = 14.0;
/// The same when nobody round it moves any more either.
const DEAD: f32 = 7.0;
/// A friend who has parked in its way is seen from so far.
const PLUG: f32 = 30.0;
/// It sets out as soon as so many metres before it are free.
const FRONT: f32 = 10.0;
/// Whoever has been in the same knot for long stands still so near to it, until it is through.
const STILL: f32 = 12.0;
/// So many metres of its way are cleared, and so long at most.
const ROAD: f32 = 34.0;
/// The same when a friend is parked in the way: he has to drive out of the whole alley.
const ALLEY: f32 = 60.0;
const LONGEST: f32 = 60.0;
/// Whoever had to drive so far out of an alley stays outside; out of a gate it goes back to its place.
const DEEP: f32 = 16.0;
/// So long it may take until it has come nearer by a metre and a half.
const VAIN: f32 = 12.0;

/// The road of one vehicle is being cleared.
pub(crate) struct Road {
    pub who: u32,
    from: V2,
    /// So many metres of its way are cleared.
    long: f32,
    since: f32,
    best: f32,
    better: f32,
    /// Where its body will be on the next metres, a little wider than it is.
    pub hulls: Vec<Hull>,
    /// Somebody still stands on it.
    pub shut: bool,
    /// When somebody drove off it last.
    left: f32,
    /// It has its way, and the road is that way.
    fixed: bool,
    /// Whom it asked to go, until when he need not be asked again, and whether he found a way.
    asked: Vec<(u32, f32, bool)>,
}

/// Why a vehicle drives out of where it stands, by the exact measure of everything round it.
#[derive(Clone, Copy, PartialEq)]
enum Out {
    /// To where it is in nobody's way.
    Away,
    /// The same, and this one, who stands behind it, gets out.
    For(usize),
    /// To where there are ways again.
    Back,
}

impl Ways {
    /// Four times a second: for whom, and who has to get off the road.
    pub(crate) fn clear_roads(&mut self) {
        if self.tick % 15 != 0 || !self.any_wheels {
            return;
        }
        let now = self.now;
        let mut roads = std::mem::take(&mut self.roads);
        let mut over = Vec::new();
        roads.retain_mut(|road| {
            let n = road.who as usize;
            let unit = &self.units[n];
            if !unit.alive || !unit.under_way || unit.hand.is_some() || unit.aside.is_some() || unit.at.dist(road.from) > road.long * 1.3 {
                return false;
            }
            if !unit.way.steps.is_empty() {
                let rest = self.rest_of(n);
                if rest < road.best - 1.5 || rest > road.best + 8.0 {
                    (road.best, road.better) = (rest, now);
                }
            }
            // Out of an alley the way is long: as long as somebody is driving off it, it is not in vain.
            let better = if road.long > ROAD { road.better.max(road.left) } else { road.better };
            let goes_on = now - better < VAIN && now - road.since < LONGEST * road.long / ROAD && !(road.shut && road.fixed && now - road.left > 4.0);
            if !goes_on {
                // That was in vain. For a while it tries again by itself.
                over.push(n);
            }
            goes_on
        });
        for n in over {
            self.units[n].crowned.1 = now;
        }
        self.roads = roads;
        if let Some(n) = self.next_first() {
            self.units[n].crowned.0 += 1;
            self.units[n].crowned.1 = now;
            let unit = &mut self.units[n];
            (unit.aside, unit.rail, unit.reverse, unit.firm) = (None, 0, 0.0, now + LONGEST);
            if !unit.through {
                unit.free_to = None;
            }
            // A way through a friend who has parked there is the one it needs; it does not look for another one first.
            let plugged = self.plugged(n);
            let long = if plugged { ALLEY } else { ROAD };
            self.roads.push(Road { who: n as u32, from: self.units[n].at, long, since: now, best: f32::MAX, better: now, hulls: Vec::new(), shut: true, left: now, fixed: false, asked: Vec::new() });
            if !plugged {
                self.ask(n, false);
            }
        }
        let mut roads = std::mem::take(&mut self.roads);
        for road in &mut roads {
            self.clear_road(road);
        }
        self.roads = roads;
    }

    /// Who has been about the same place for long and is in no queue that gets on: whoever had his turn least often, and of
    /// these the one who has least to go. One in each knot.
    fn next_first(&self) -> Option<usize> {
        let mut best: Option<((u32, f32), usize)> = None;
        for n in &self.live {
            let n = *n as usize;
            let unit = &self.units[n];
            if unit.kind.walks || !unit.under_way || unit.hand.is_some() || unit.top() < 0.01 || unit.way.steps.is_empty() {
                continue;
            }
            let late = self.now - unit.base.1;
            // When nothing round it moves at all, nobody has to wait for that.
            let dead = late < LATE && late > DEAD && self.dead_still(n);
            let plugged = late < PATIENT && self.plugged(n) && !self.flows_by(n) && !self.crowded(n);
            let late = if dead || plugged { PATIENT } else { late };
            if late < LATE || self.now - unit.crowned.1 < 8.0 || unit.free_to.is_some() && unit.through {
                continue;
            }
            let key = (unit.crowned.0, self.rest_of(n));
            let near = |road: &Road| self.units[road.who as usize].at.dist(unit.at) < 60.0;
            if best.is_some_and(|best| best.0 <= key) || self.roads.iter().any(near) {
                continue;
            }
            if late < PATIENT && (self.excused(n).is_some() || self.flows_by(n)) || !self.beset(n) {
                continue;
            }
            best = Some((key, n));
        }
        best.map(|best| best.1)
    }
    /// A friend has parked where its way leads through, and there is no way round him: waiting does not help.
    fn plugged(&self, n: usize) -> bool {
        let unit = &self.units[n];
        let Some(first) = unit.way.steps.get(unit.on) else { return false };
        let mine = self.seen[n].hull();
        if self.now - unit.chosen < 0.5 {
            return false;
        }
        self.wheels.near(unit.at, PLUG + self.longest).map(|other| other as usize).any(|other| {
            let one = &self.units[other];
            // Where there are no walls round him there is a way round him, or he is asked aside as usual.
            if other == n || one.drives() || self.ground.hull_gap(&self.seen[other].hull(), 2.9) >= 2.9 || one.free_to.is_some() || one.at.dist(unit.at) > PLUG || !self.may_send_off(other, n) {
                return false;
            }
            let there = self.seen[other].hull();
            unit.way.steps[unit.on..].iter().take_while(|step| first.rest - step.rest < PLUG)
                .find(|step| step.at.dist(unit.at) > 0.5 && Hull { at: step.at, dir: step.dir, ..mine }.apart(&there) < -0.4)
                .is_some_and(|step| {
                    // Is there room beside him, it gets past by itself.
                    let right = step.dir.right();
                    let half = there.dir.dot(right).abs() * there.long + there.dir.dot(step.dir).abs() * there.wide;
                    [1.0, -1.0].iter().all(|sign| {
                        let beside = Hull { at: there.at + right * (sign * (half + mine.wide + 0.4)), dir: step.dir, ..mine };
                        self.ground.hull_gap(&beside, 0.2) < 0.1
                    })
                })
        })
    }
    /// Round it one after the other does get on: that is no knot.
    fn flows_by(&self, n: usize) -> bool {
        self.wheels.near(self.units[n].at, 30.0).filter(|other| *other as usize != n).any(|other| {
            let other = &self.units[other as usize];
            other.under_way && other.aside.is_none() && other.at.dist(self.units[n].at) < 30.0 && self.now - other.base.1 < RECENT
        })
    }
    /// So many round it are on their way that clearing a road for one would hold up the others.
    fn crowded(&self, n: usize) -> bool {
        let at = self.units[n].at;
        let near = self.wheels.near(at, 40.0).map(|other| &self.units[other as usize]);
        near.filter(|other| other.under_way && other.at.dist(at) < 40.0).count() > 1
    }
    /// Neither it nor any vehicle round it that is on its way has moved for some seconds: this knot does not undo itself.
    fn dead_still(&self, n: usize) -> bool {
        let still = |unit: &Unit| unit.vel.len() < 0.1 && self.now - unit.anchor.1 > DEAD && unit.free_to.is_none();
        let at = self.units[n].at;
        still(&self.units[n]) && self.wheels.near(at, 30.0).all(|other| {
            let other = &self.units[other as usize];
            !other.alive || !other.drives() || other.at.dist(at) > 30.0 || still(other)
        })
    }
    /// Another vehicle that could go away stands near it.
    fn beset(&self, n: usize) -> bool {
        self.wheels.near(self.units[n].at, 25.0).any(|other| {
            let other = other as usize;
            other != n && self.seen[other].at.dist(self.units[n].at) < 25.0 && self.may_send_off(other, n)
        })
    }
    /// Of the own side everybody; of others only who is on his way himself: nobody asks an enemy who has parked there.
    fn may_send_off(&self, who: usize, whom: usize) -> bool {
        let (he, me) = (&self.units[who], &self.units[whom]);
        he.alive && he.hand.is_none() && (he.side == me.side || he.under_way) && he.top() >= 0.01
    }

    fn clear_road(&mut self, road: &mut Road) {
        let n = road.who as usize;
        let unit = &self.units[n];
        let steps = &unit.way.steps;
        if unit.asked.is_some() || steps.is_empty() {
            return;
        }
        if !road.fixed {
            (road.fixed, road.left) = (true, self.now);
        }
        road.hulls.clear();
        let (first, wide, long) = (steps[unit.on.min(steps.len() - 1)], unit.kind.half() + 0.3, unit.kind.end());
        let (mut last, mut looks) = (first.rest + 9.0, V2::ZERO);
        road.hulls.push(Hull { at: unit.at, dir: V2::from_angle(unit.head), wide, long });
        // Where it turns on the spot its corners need room too. Others have to go from there, but it does not wait for that.
        let mut bends = Vec::new();
        let turns = |hulls: &mut Vec<Hull>, at: V2, from: V2, to: V2| {
            let angle = from.cross(to).atan2(from.dot(to));
            let parts = if unit.kind.circle > 0.0 { 1 } else { (angle.abs() / 0.4).ceil().max(1.0) as i32 };
            hulls.extend((1..parts).map(|part| Hull { at, dir: V2::from_angle(from.angle() + angle * (part as f32 / parts as f32)), wide, long }));
        };
        turns(&mut bends, unit.at, V2::from_angle(unit.head), if first.back { -first.dir } else { first.dir });
        let mut front = 0;
        for step in &steps[unit.on..] {
            if first.rest - step.rest > road.long {
                break;
            }
            if first.rest - step.rest < FRONT {
                front = road.hulls.len() + 1;
            }
            if last - step.rest > 2.0 || step.dir.dot(looks) < 0.95 {
                if looks.len2() > 0.5 && step.dir.dot(looks) > -0.8 {
                    turns(&mut bends, step.at, looks, step.dir);
                }
                road.hulls.push(Hull { at: step.at, dir: step.dir, wide, long });
                (last, looks) = (step.rest, step.dir);
            }
        }
        let front = front.clamp(1, road.hulls.len());
        road.hulls.append(&mut bends);
        let at = unit.at;
        // Whoever drives on before it is not in its way.
        let goes = |other: &Unit| other.aside.is_none() && other.under_way && other.vel.dot(other.at - at) > 1.0 * other.at.dist(at);
        let mut on_it: Vec<(f32, usize)> = self
            .wheels
            .near(at, road.long + 15.0)
            .map(|other| other as usize)
            .filter(|other| *other != n && self.may_send_off(*other, n) && !goes(&self.units[*other]) && off(&road.hulls, &self.seen[*other].hull()) < 0.0)
            .map(|other| (self.units[other].at.dist2(at), other))
            .collect();
        on_it.sort_by(|a, b| b.0.total_cmp(&a.0).then(a.1.cmp(&b.1)));
        // It may set out as soon as the next metres are free.
        let front = &road.hulls[..front];
        // When nobody can get any further away, a hand's breadth beside them is enough.
        let least = if self.now - road.left > 2.0 { -0.25 } else { 0.0 };
        road.shut = on_it.iter().any(|(_, other)| off(front, &self.seen[*other].hull()) < least);
        let drives = |unit: &Unit| unit.free_to.is_some() && unit.aside.is_some();
        if on_it.iter().any(|(_, other)| drives(&self.units[*other])) {
            road.left = self.now;
        }
        // One search in each round: that is work. Whoever finds no way out may find one when those round it have made room.
        let now = self.now;
        road.asked.retain(|one| one.1 > now);
        let mut row: Vec<(usize, Option<usize>)> = on_it.iter().map(|one| (one.1, None)).collect();
        let mut looked = 0;
        while let Some((other, _)) = row.get(looked).copied() {
            looked += 1;
            if drives(&self.units[other]) {
                continue;
            }
            match road.asked.iter().find(|one| one.0 as usize == other) {
                Some((_, _, true)) => {}
                Some(_) if row.len() < 16 => {
                    let mut round: Vec<(f32, usize)> = self
                        .wheels
                        .near(self.units[other].at, 16.0)
                        .map(|one| one as usize)
                        .filter(|one| *one != n && !row.iter().any(|old| old.0 == *one) && self.may_send_off(*one, n))
                        .map(|one| (self.seen[one].apart(&self.seen[other]), one))
                        .filter(|one| one.0 < 2.0)
                        .collect();
                    round.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
                    row.extend(round.into_iter().map(|one| (one.1, Some(other))));
                }
                Some(_) => {}
                None => {
                    let room_at = if road.long > ROAD { self.beside_road(n, other, road) } else { None };
                    let goes = self.drive_out(other, n, &road.hulls, room_at, row[looked - 1].1.map_or(Out::Away, Out::For));
                    if goes {
                        road.left = now;
                    }
                    road.asked.push((other as u32, now + if goes { 3.0 } else { 1.8 }, goes));
                    return;
                }
            }
        }
    }

    /// The road that is being cleared for somebody else, when this one is not on it but about to drive onto it: metres to there.
    pub(crate) fn road_ahead(&self, n: usize) -> Option<f32> {
        if self.roads.is_empty() {
            return None;
        }
        let unit = &self.units[n];
        let mine = self.seen[n].hull();
        if self.is_first(n).is_some_and(|road| road.shut) {
            // It waits until everybody is off its road.
            return Some(0.0);
        }
        let road = self.roads.iter().find(|road| road.who as usize != n && self.units[road.who as usize].at.dist(unit.at) < road.long + 20.0)?;
        if unit.aside.is_some() || off(&road.hulls, &mine) < 0.0 {
            return None;
        }
        let first = unit.way.steps.get(unit.on)?.rest;
        // Whoever is in the same knot stands still meanwhile: one at a time.
        if self.now - unit.base.1 > 6.0 && self.units[road.who as usize].at.dist(unit.at) < STILL {
            return Some(0.0);
        }
        let far = 6.0 + unit.speed * unit.speed / unit.kind.brake;
        unit.way.steps[unit.on..].iter().take_while(|step| first - step.rest < far).find_map(|step| {
            (off(&road.hulls, &Hull { at: step.at, dir: step.dir, ..mine }) < 0.0).then_some(first - step.rest)
        })
    }
    /// The first place beside the road of `n`, from where `who` stands on it, that he fits into.
    fn beside_road(&self, n: usize, who: usize, road: &Road) -> Option<V2> {
        let (unit, he) = (&self.units[n], self.seen[who].hull());
        let steps = &unit.way.steps[unit.on.min(unit.way.steps.len())..];
        let first = steps.first()?.rest;
        let from = (0..steps.len()).min_by(|a, b| steps[*a].at.dist2(he.at).total_cmp(&steps[*b].at.dist2(he.at)))?;
        let aside = unit.kind.half() + he.wide + 0.8;
        steps[from..].iter().step_by(2).take_while(|step| first - step.rest < road.long).find_map(|step| {
            [1.0, -1.0].iter().map(|sign| Hull { at: step.at + step.dir.right() * (aside * sign), dir: step.dir, ..he }).find(|body| {
                self.ground.rim(body.at) > he.long && self.ground.hull_gap(body, 0.3) > 0.2 && off(&road.hulls, body) > 0.3
                    && self.wheels.near(body.at, he.long * 2.0 + self.longest).all(|other| other as usize == who || self.seen[other as usize].hull().apart(body) > 0.3)
            }).map(|body| body.at)
        })
    }
    /// The road is being cleared for `whom`, and `n` would be in his way there.
    pub(crate) fn on_road(&self, whom: usize, n: usize, at: V2) -> bool {
        self.is_first(whom).is_some_and(|road| off(&road.hulls, &Hull { at, ..self.seen[n].hull() }) < 0.0)
    }
    /// The road is being cleared for this one.
    pub(crate) fn is_first(&self, n: usize) -> Option<&Road> {
        self.roads.iter().find(|road| road.who as usize == n)
    }

    /// Caught in a knot of vehicles: it looks for the nearest place outside to which it really can drive, all
    /// the others taken as solid, and waits there until they are through. So a knot loosens from outside.
    pub(crate) fn begin_out(&mut self, n: usize, whom: usize) -> bool {
        if self.is_first(n).is_some() {
            return false;
        }
        // One at a time.
        let near = self.wheels.near(self.units[n].at, 22.0 + 2.0 * self.longest);
        let busy = near.map(|other| &self.units[other as usize]).any(|other| other.alive && other.rail > 0 && other.aside.is_some());
        !busy && self.drive_out(n, whom, &[], None, Out::Away)
    }
    /// It stands in a pocket from which no way leads: it drives out of it as it got in.
    pub(crate) fn drive_back(&mut self, n: usize) -> bool {
        let unit = &self.units[n];
        !gets_on(&self.ground.nets[unit.net], unit.at, unit.head) && self.drive_out(n, n, &[], None, Out::Back)
    }
    /// Two are in each other, and straight to the side there is no room: it drives out as one parks out.
    pub(crate) fn drive_apart(&mut self, n: usize) -> bool {
        if self.heavy > 0 || !self.drive_out(n, n, &[], None, Out::Away) {
            return false;
        }
        let unit = &mut self.units[n];
        unit.through = true;
        if !unit.under_way {
            // There it stays.
            unit.post = unit.aside.take().map(|aside| aside.to);
        }
        true
    }
    /// `road`: it only has to get off this, and may stand close to others there. It searches from the very spot and the very
    /// direction it stands in, not from the net: in a knot there is no room to get onto the net first.
    /// `room_at`: there is the first room beside the road; in an alley the way to there is long.
    fn drive_out(&mut self, n: usize, whom: usize, road: &[Hull], room_at: Option<V2>, why: Out) -> bool {
        let unit = &self.units[n];
        let (reach, most, free) = if road.is_empty() { (22.0, 260, 2.5) } else { (ALLEY, if room_at.is_some() { 1500 } else { 420 }, 0.15) };
        let (from, first) = (unit.at, unit.head);
        let me = self.seen[n];
        let mut near = Vec::new();
        for other in self.wheels.near(from, reach + 2.0 * self.longest) {
            let other = other as usize;
            if other == n || !self.units[other].alive {
                continue;
            }
            near.push((other, self.seen[other], me.apart(&self.seen[other])));
            // Who is driving out counts where he will stand, too.
            let one = &self.units[other];
            if let Some((at, head)) = one.rails.last().filter(|_| one.rail > 0 && one.aside.is_some()) {
                near.push((other, Seen { at: *at, dir: V2::from_angle(*head), ..self.seen[other] }, 0.0));
            }
        }
        let body = |at: V2, head: f32| Seen { at, dir: V2::from_angle(head), ..me };
        // Metres to the next vehicle, 3 at most.
        let room = |me: &Seen| {
            let mut least = 3.0f32;
            for (_, other, _) in &near {
                let far = me.corner + other.corner + least;
                if me.at.dist2(other.at) < far * far {
                    least = least.min(me.apart(other));
                }
            }
            least
        };
        // It fits there: nothing solid, and nobody nearer than a hand, unless he is that near already.
        let deep = self.depth(n, from, me.dir).max(0.03);
        let net = &self.ground.nets[unit.net];
        let rim = self.ground.rim(from).min(me.half);
        let wet = |me: &Seen| {
            [-1.0, -0.5, 0.0, 0.5, 1.0].iter().any(|part| net.closed >> self.ground.surface(me.at + me.dir * (me.long * part)) & 1 == 1)
        };
        let wades = net.closed == 0 || wet(&me);
        let fits = |me: &Seen| {
            near.iter().all(|(_, other, now)| {
                let far = me.corner + other.corner + 0.05;
                // Out of another one it does not get without a little more of it at first.
                let least = if *now < -0.12 { now - 0.6 } else { now.min(0.05) };
                me.at.dist2(other.at) >= far * far || me.apart(other) >= least
            }) && self.ground.rim(me.at) >= rim && self.depth(n, me.at, me.dir) <= deep && if wades { !self.into_water(n, me.at) } else { !wet(me) }
        };
        let (home, gets_on) = (net.home(from), gets_on(net, from, first));
        let good = |me: &Seen| {
            // Nowhere from where it finds no way back.
            if net.home(me.at) != home || (gets_on || why == Out::Back) && !crate::poses::gets_on(net, me.at, me.dir.angle()) {
                return false;
            }
            if why == Out::Back {
                return room(me) > 0.15;
            }
            if !road.is_empty() {
                let makes = !matches!(why, Out::For(one) if self.seen[one].apart(me) <= 3.0);
                return makes && off(road, &me.hull()) > 0.4 && room(me) > free;
            }
            me.at.dist(from) > me.long + 2.0
                && room(me) > free
                && !near.iter().any(|(other, ..)| self.units[*other].under_way && self.comes_by(*other, n, me.at))
        };
        // So far it still has to go at least: off the road, or away from here to where there is room.
        let ahead = |me: &Seen| {
            if why == Out::Back {
                0.0
            } else if road.is_empty() {
                (me.long + 2.0 - me.at.dist(from)).max(0.0) + (free - room(me)).max(0.0)
            } else {
                (0.4 - off(road, &me.hull())).clamp(0.0, 30.0) + room_at.map_or(0.0, |there| me.at.dist(there))
            }
        };
        const PACE: f32 = 0.9;
        let bend = if unit.kind.circle > 0.1 { PACE / unit.kind.circle } else { 0.0 };
        // Metres ahead, radians, price.
        // Between two walls a long vehicle has no room for a whole turn: it straightens a little at a time.
        let narrow = room_at.is_some();
        let moves: &[(f32, f32, f32)] = if bend == 0.0 && narrow {
            &[(PACE, 0.0, 0.9), (-PACE, 0.0, 1.1), (0.0, 0.3, 0.8), (0.0, -0.3, 0.8), (PACE, 0.06, 1.0), (PACE, -0.06, 1.0), (-PACE, 0.06, 1.2), (-PACE, -0.06, 1.2)]
        } else if bend == 0.0 {
            &[(PACE, 0.0, 0.9), (-PACE, 0.0, 1.1), (0.0, 0.3, 0.8), (0.0, -0.3, 0.8)]
        } else {
            &[(PACE, 0.0, 0.9), (-PACE, 0.0, 1.2), (PACE, bend, 1.0), (PACE, -bend, 1.0), (-PACE, bend, 1.3), (-PACE, -bend, 1.3)]
        };
        let cell = |at: V2, head: f32| {
            let to = at - from;
            ((to.x * 1.6).round() as i32, (to.z * 1.6).round() as i32, (wrap(head) * if narrow { 16.0 } else { 5.0 }).round() as i32)
        };
        // Where, which way, how dear, and from which one.
        let mut poses: Vec<(V2, f32, f32, u32)> = vec![(from, first, 0.0, 0)];
        let mut known = BTreeMap::from([(cell(from, first), 0.0f32)]);
        let mut heap = BinaryHeap::from([Reverse(((ahead(&me) * 1.5 * 100.0) as u32, 0u32))]);
        let mut looks = 0;
        let mut end = None;
        while let Some(Reverse((_, one))) = heap.pop() {
            let (at, head, price, _) = poses[one as usize];
            if price > known[&cell(at, head)] {
                continue;
            }
            looks += 1;
            if looks > most {
                break;
            }
            if one > 0 && good(&body(at, head)) {
                end = Some(one);
                break;
            }
            for (go, by, dear) in moves {
                let to = at + V2::from_angle(head + by * 0.5) * *go;
                let (then, price) = (wrap(head + by), price + dear);
                let cell = cell(to, then);
                if known.get(&cell).is_some_and(|old| *old <= price) || to.dist(from) > reach {
                    continue;
                }
                let there = body(to, then);
                // Turning on the spot a corner swings out farthest on the way.
                let between: &[f32] = if narrow && *go == 0.0 { &[0.25, 0.5, 0.75] } else { &[0.5] };
                if !between.iter().all(|part| fits(&body(at.lerp(to, *part), head + by * part))) || !fits(&there) {
                    continue;
                }
                known.insert(cell, price);
                poses.push((to, then, price, one));
                heap.push(Reverse((((price + ahead(&there) * 1.5) * 100.0) as u32, poses.len() as u32 - 1)));
            }
        }
        self.heavy += looks * 8;
        let Some(end) = end else { return false };
        let mut rail = Vec::new();
        let mut one = end;
        while one > 0 {
            let (at, head, _, before) = poses[one as usize];
            rail.push((at, head));
            one = before;
        }
        rail.reverse();
        let to = rail[rail.len() - 1].0;
        self.drop_way(n);
        let long = if !road.is_empty() { 40.0 } else if self.units[n].under_way { 9.0 } else { 14.0 };
        let until = self.now + long;
        let unit = &mut self.units[n];
        if unit.post.is_none() {
            unit.post = Some(unit.at);
        }
        let deep_in = unit.at.dist(to) > DEEP;
        if room_at.is_some() && !unit.under_way && deep_in {
            // From deep in an alley: it does not go back in and stand in the way of the next one.
            (unit.post, unit.face, unit.settle) = (Some(to), None, None);
        }
        if !road.is_empty() && (room_at.is_none() || deep_in) {
            unit.firm = until + 5.0;
        }
        unit.aside = Some(Aside { to, whom: whom as u32, until, there: true });
        if !unit.told {
            unit.state = State::Aside;
        }
        unit.free_to = Some(rail[0]);
        unit.drag = (rail[0].0, f32::MAX, self.now);
        unit.through = false;
        (unit.rails, unit.rail) = (rail, 1);
        (unit.slow, unit.waited, unit.reverse, unit.wedged, unit.best) = (0.0, 0.0, 0.0, 0.0, f32::MAX);
        true
    }
}

/// Metres between a body and a road; below 0: it stands on it.
fn off(road: &[Hull], body: &Hull) -> f32 {
    let corner = |hull: &Hull| hull.wide + hull.long;
    let mut least = f32::MAX;
    for part in road {
        let most = corner(part) + corner(body) + 0.5;
        if part.at.dist2(body.at) < most * most {
            least = least.min(part.apart(body));
            if least < 0.0 {
                break;
            }
        }
    }
    least
}

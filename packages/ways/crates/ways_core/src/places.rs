//! Places at a goal: everybody gets one of their own that is free, reachable and large enough.
use crate::crowd::*;
use crate::geo::*;
use crate::ground::*;
use crate::kind::{Kind, BRIDGE};
use crate::stands::*;
use std::cmp::Reverse;
use std::collections::BinaryHeap;

/// Squares looked at for one group and kind at most.
const LOOK: usize = 24_000;
/// Up to so many everybody is compared with everybody when the places are given out.
const MANY: usize = 120;

fn room_for(kind: &Kind) -> f32 {
    if kind.walks { kind.half() + 0.3 } else { (kind.length * 0.5 + 0.25).max(kind.half() + 0.6) }
}

impl Ways {
    /// The room somebody takes where it stands, as a radius.
    pub(crate) fn room_of(&self, n: usize) -> f32 {
        room_for(&self.units[n].kind)
    }

    // -- questions, for a game that chooses the places itself ----------------------------------

    /// Worked out and counted. What was closed since the last count is counted again in the next steps, not all at once.
    fn net_to_ask(&mut self, kind: &Kind) -> usize {
        let number = self.ground.net_for(kind);
        self.ground.settle_all();
        self.ground.nets[number].count_first();
        self.ground.nets[number].no_link();
        number
    }
    /// Somebody of this kind can stand here: nothing solid is too near, the ground is one he goes on, and it is on the map. A
    /// vehicle fits when it can stand here in one direction at least in which it also gets in and out again, and does not close
    /// a street for all others there.
    pub fn fits(&mut self, kind: &Kind, at: V2) -> bool {
        let number = self.net_to_ask(kind);
        let net = &self.ground.nets[number];
        if net.walks {
            return self.ground.open(net, at);
        }
        let lines = self.lines_at(number, at, 0);
        lines != 0 && self.lets_pass(number, at, lines)
    }
    /// The number of the connected ground somebody at this point belongs to, 0 when there is none: places with the same number can
    /// be reached from each other. The numbers hold until something is built or taken away.
    pub fn land(&mut self, kind: &Kind, at: V2) -> u16 {
        let net = self.net_to_ask(kind);
        self.ground.nets[net].home(at)
    }
    /// There is a way from one place to the other for somebody of this kind. Much cheaper than looking for it. What was closed
    /// just now is known a few steps later.
    pub fn reaches(&mut self, kind: &Kind, from: V2, to: V2) -> bool {
        let land = self.land(kind, from);
        if land == 0 || land == self.land(kind, to) {
            return land != 0;
        }
        let number = self.net_to_ask(kind);
        !kind.walks && self.lines_at(number, to, land) != 0
    }
    /// The nearest place to `near` where somebody of this kind who comes from `from` can stand, with room to all the `taken`
    /// ones (where, and their radius). Not in a doorway and not before a bridge as long as there is another one.
    pub fn place(&mut self, kind: &Kind, near: V2, from: V2, taken: &[(V2, f32)]) -> Option<V2> {
        let land = self.land(kind, from);
        self.place_from(kind, near, land, near - from, taken)
    }
    /// The same for whoever has the number of the ground already, see `land`.
    pub fn place_on(&mut self, kind: &Kind, near: V2, land: u16, taken: &[(V2, f32)]) -> Option<V2> {
        self.place_from(kind, near, land, V2::ZERO, taken)
    }
    fn place_from(&mut self, kind: &Kind, near: V2, land: u16, ahead: V2, taken: &[(V2, f32)]) -> Option<V2> {
        let number = self.net_to_ask(kind);
        let net = &self.ground.nets[number];
        if !net.walks {
            if land == 0 {
                return None;
            }
            let taken: Vec<Taken> = taken.iter().map(|(at, far)| Taken::Round(*at, *far)).collect();
            let asks = Asks { net: number, land, goal: near, count: 1, ahead, taken: &taken, who: &[], roomy: false };
            return self.stands(&asks).first().map(|spot| spot.at);
        }
        let root = net.nearest(near, 40, |square| land != 0 && net.on_land(square, land))?;
        let middle = if self.ground.open(net, near) && net.home(near) == land { near } else { net.middle(root) };
        self.spots(number, root, middle, 1, room_for(kind), taken, f32::MAX).first().copied()
    }

    /// For each one a place of its own near `goal`, and the point the common way leads to. `face`: how they shall look there.
    pub(crate) fn places(&mut self, list: &[u32], goal: V2, face: Option<f32>) -> Vec<Option<(Spot, V2)>> {
        let mut out: Vec<Option<(Spot, V2)>> = vec![None; list.len()];
        // What was built before the first step counts already.
        if self.tick == 0 {
            self.ground.settle_all();
        }
        for n in list {
            self.ground.nets[self.units[*n as usize].net].count_first();
        }
        // Where the others stand or are going to stand.
        let mut taken: Vec<(V2, f32)> = Vec::new();
        for n in &self.live {
            if list.binary_search(n).is_err() {
                let unit = &self.units[*n as usize];
                taken.push((unit.post.unwrap_or(unit.at), self.room_of(*n as usize)));
            }
        }
        // The big ones first: small ones find a gap everywhere.
        let mut order: Vec<usize> = (0..list.len()).collect();
        order.sort_by(|a, b| {
            let room = |place: &usize| self.room_of(list[*place] as usize);
            room(b).total_cmp(&room(a)).then(a.cmp(b))
        });
        let mut done = vec![false; list.len()];
        for &first in &order {
            if done[first] {
                continue;
            }
            // Those with the same net on the same land are served together.
            let n = list[first] as usize;
            let number = self.units[n].net;
            let land = self.ground.nets[number].home(self.units[n].at);
            let same: Vec<usize> = order
                .iter()
                .copied()
                .filter(|place| {
                    let unit = &self.units[list[*place] as usize];
                    !done[*place] && unit.net == number && self.ground.nets[number].home(unit.at) == land
                })
                .collect();
            for place in &same {
                done[*place] = true;
            }
            let net = &self.ground.nets[number];
            if land == 0 {
                continue;
            }
            let room = self.room_of(n);
            let far = net.nx.max(net.nz) as i32;
            if !net.walks {
                // Where the big ones of this order are going to stand is known already.
                let mut bodies = self.takes(list, goal, f32::MAX);
                bodies.extend(out.iter().zip(list).filter_map(|(place, who)| {
                    let (spot, kind) = (place.as_ref()?.0, &self.units[*who as usize].kind);
                    Some(Taken::Body(Hull { at: spot.at, dir: spot.along?, wide: kind.half(), long: kind.end() }))
                }));
                let from = same.iter().fold(V2::ZERO, |sum, place| sum + self.units[list[*place] as usize].at) * (1.0 / same.len() as f32);
                let ahead = face.map_or(goal - from, V2::from_angle);
                let spots = self.stands(&Asks { net: number, land, goal, count: same.len(), ahead, taken: &bodies, who: list, roomy: false });
                let Some(first) = spots.first() else { continue };
                // The point all of them go to first: one where a vehicle can turn, when there is one right there.
                let middle = if same.len() == 1 { first.at } else {
                    let net = &self.ground.nets[number];
                    let root = net.nearest(goal, 8, |square| net.fit[square] == 0xFF && net.lines(square, land) != 0);
                    match root {
                        Some(root) if net.index(goal) == Some(root) => goal,
                        Some(root) => net.middle(root),
                        None => first.at,
                    }
                };
                let places: Vec<V2> = spots.iter().map(|spot| spot.at).collect();
                for (place, spot) in same.iter().zip(self.share_out(list, &same, &places)) {
                    if let Some(spot) = spot {
                        out[*place] = Some((spots[spot], middle));
                        taken.push((spots[spot].at, room));
                    }
                }
                continue;
            }
            let best = net.nearest(goal, 40, |square| net.on_land(square, land));
            let Some(root) = best.or_else(|| net.nearest(goal, far, |square| net.on_land(square, land))) else { continue };
            let middle = if net.index(goal) == Some(root) { goal } else { net.middle(root) };
            // Nearly always a look round the goal is enough.
            let near = 30.0 + room * 5.0 * (same.len() as f32).sqrt();
            let mut spots = self.spots(number, root, middle, same.len(), room, &taken, near);
            if spots.len() < same.len() {
                spots = self.spots(number, root, middle, same.len(), room, &taken, f32::MAX);
            }
            let mine: Vec<usize> = same.clone();
            let given = self.share_out(list, &mine, &spots);
            for (place, spot) in mine.iter().zip(given) {
                if let Some(spot) = spot {
                    out[*place] = Some((Spot { at: spots[spot], along: None }, middle));
                    taken.push((spots[spot], room));
                }
            }
        }
        out
    }

    /// `count` places for people round a square, the nearest first, each reached from it. For vehicles see `stands`.
    /// `far`: farther away than that it does not look.
    #[allow(clippy::too_many_arguments)]
    fn spots(&mut self, number: usize, root: usize, middle: V2, count: usize, room: f32, taken: &[(V2, f32)], far: f32) -> Vec<V2> {
        let mut marks = std::mem::take(&mut self.marks);
        let net = &self.ground.nets[number];
        if marks.full.len() < net.cost.len() || marks.now > u32::MAX - 4 {
            marks = Marks { full: vec![0; net.cost.len()], seen: vec![0; net.cost.len()], now: 0 };
        }
        marks.now += 1;
        let now = marks.now;
        let (full, seen) = (&mut marks.full, &mut marks.seen);
        let mark = |full: &mut Vec<u32>, at: V2, reach: f32| {
            let place = |v: f32, n: usize| ((v / net.size).max(0.0) as usize).min(n);
            for z in place(at.z - reach - net.low.z, net.nz)..place(at.z + reach - net.low.z + net.size, net.nz) {
                for x in place(at.x - reach - net.low.x, net.nx)..place(at.x + reach - net.low.x + net.size, net.nx) {
                    if net.center(x, z).dist2(at) < reach * reach {
                        full[z * net.nx + x] = now;
                    }
                }
            }
        };
        for (at, other) in taken.iter().filter(|(at, other)| at.dist(middle) < far + other + room) {
            mark(full, *at, other + room);
        }
        let on_bridge = self.ground.surface(middle) == BRIDGE;
        // Who parks right behind a bridge or a gate closes it for everybody else.
        let keep = 1.8;
        let mut doors: Vec<V2> = Vec::new();
        for one in self.live.iter().map(|n| &self.units[*n as usize]).filter(|one| one.kind.walks) {
            for run in one.way.runs.iter().skip(one.run) {
                for step in [&one.way.steps[run.from], &one.way.steps[run.to]] {
                    if step.at.dist(middle) < 120.0 && !doors.iter().any(|door| door.dist(step.at) < 1.0) {
                        doors.push(step.at);
                    }
                }
            }
        }
        let before_door = |p: V2| {
            let bridge = |far: f32, parts: i32| {
                (0..parts).any(|k| self.ground.surface(p + V2::from_angle(k as f32 * std::f32::consts::TAU / parts as f32) * far) == BRIDGE)
            };
            doors.iter().any(|door| door.dist2(p) < keep * keep) || !on_bridge && (bridge(keep, 16) || bridge(keep * 0.5, 8))
        };
        // Good places first: room all round, not in a doorway, not on a bridge. Then any place.
        let mut out: Vec<V2> = Vec::new();
        for (round, strict) in [true, false].into_iter().enumerate() {
            let been = now + round as u32;
            let mut heap: BinaryHeap<Reverse<(u32, u32)>> = BinaryHeap::new();
            heap.push(Reverse((0, root as u32)));
            let mut looked = 0;
            while let Some(Reverse((price, n))) = heap.pop() {
                let n = n as usize;
                if seen[n] == been {
                    continue;
                }
                seen[n] = been;
                looked += 1;
                if out.len() >= count || looked > LOOK {
                    break;
                }
                let p = if n == root { middle } else { net.middle(n) };
                if p.dist(middle) > far {
                    continue;
                }
                if full[n] != now {
                    if !net.on_land(n, net.label[root]) {
                        continue;
                    }
                    let clear = self.ground.clear_at(p);
                    let good = clear > 0.95 && net.cost[n] < 40 && self.ground.rim(p) > 0.95;
                    let bridge = !on_bridge && self.ground.surface(p) == BRIDGE;
                    if !strict || good && !bridge && !before_door(p) {
                        // Not all in rows.
                        let loose = v2(self.chance.range(-0.5, 0.5), self.chance.range(-0.5, 0.5)) * (net.size * 0.5);
                        let p = if n != root && net.cost_at(p + loose) == net.cost[n] { p + loose } else { p };
                        out.push(p);
                        mark(full, p, room * 2.0);
                    }
                }
                for (number, step) in STEPS.iter().enumerate() {
                    let Some(other) = net.beside(n, *step) else { continue };
                    if net.cost[other] == 0 || seen[other] == been || !net.joined(n, number, other) {
                        continue;
                    }
                    let long = if number % 2 == 1 { 14 } else { 10 };
                    heap.push(Reverse((price + long, other as u32)));
                }
            }
            if out.len() >= count {
                break;
            }
        }
        marks.now += 1;
        self.marks = marks;
        out
    }

    /// Who takes which place: so that the ways are short and cross as little as possible.
    fn share_out(&self, list: &[u32], who: &[usize], spots: &[V2]) -> Vec<Option<usize>> {
        let at = |place: usize| self.units[list[who[place]] as usize].at;
        let count = who.len().min(spots.len());
        if count == 0 {
            return vec![None; who.len()];
        }
        let from = (0..who.len()).fold(V2::ZERO, |sum, place| sum + at(place)) * (1.0 / who.len() as f32);
        let to = spots.iter().fold(V2::ZERO, |sum, spot| sum + *spot) * (1.0 / spots.len() as f32);
        let ahead = (to - from).norm_or(v2(0.0, 1.0));
        // Those in front go to the back of the place, so that nobody has to pass anybody.
        let sorted = |points: Vec<V2>, middle: V2| {
            let mut order: Vec<usize> = (0..points.len()).collect();
            let key = |n: usize| (points[n] - middle).dot(ahead);
            order.sort_by(|a, b| key(*b).total_cmp(&key(*a)).then(a.cmp(b)));
            order
        };
        let mut units = sorted((0..who.len()).map(at).collect(), from);
        let mut places = sorted(spots.to_vec(), to);
        // With very many not everybody is compared with everybody: row by row from left to right, and then with the rows
        // before and behind.
        let row = if who.len() > MANY { (count as f32).sqrt().ceil() as usize } else { count };
        if row < count {
            let across = ahead.right();
            for part in units.chunks_mut(row) {
                part.sort_by(|a, b| at(*a).dot(across).total_cmp(&at(*b).dot(across)).then(a.cmp(b)));
            }
            for part in places.chunks_mut(row) {
                part.sort_by(|a, b| spots[*a].dot(across).total_cmp(&spots[*b].dot(across)).then(a.cmp(b)));
            }
        }
        let mut pairs: Vec<(usize, usize)> = units.into_iter().zip(places).collect();
        let price = |unit: usize, spot: usize| (at(unit) - from).dist2(spots[spot] - to) + at(unit).dist2(spots[spot]) * 0.25;
        for _ in 0..4 {
            let mut better = false;
            for a in 0..pairs.len() {
                for b in a + 1..pairs.len().min(a.saturating_add(if row < count { row * 2 } else { count })) {
                    let ((ua, sa), (ub, sb)) = (pairs[a], pairs[b]);
                    if price(ua, sb) + price(ub, sa) + 0.01 < price(ua, sa) + price(ub, sb) {
                        (pairs[a].1, pairs[b].1) = (sb, sa);
                        better = true;
                    }
                }
            }
            if !better {
                break;
            }
        }
        let mut out = vec![None; who.len()];
        for (unit, spot) in pairs {
            out[unit] = Some(spot);
        }
        out
    }

    /// Another free place near its own for somebody who cannot get to the one it has.
    pub(crate) fn other_place(&mut self, n: usize, near: V2) -> Option<Spot> {
        let number = self.units[n].net;
        let land = self.ground.nets[number].home(self.units[n].at);
        let net = &self.ground.nets[number];
        if !net.walks {
            let unit = &self.units[n];
            let mut taken = self.takes(&[n as u32], near, 90.0);
            taken.extend(unit.bad.iter().map(|bad| Taken::Round(*bad, 0.0)));
            let ahead = unit.way.steps.last().map_or(near - unit.at, |step| step.dir);
            let asks = Asks { net: number, land, goal: near, count: 1, ahead, taken: &taken, who: &[n as u32], roomy: unit.roomy };
            let spot = self.stands(&asks).first().copied();
            // That is work: others who look for one have their turn in the next step.
            self.heavy += crate::help::HEAVY;
            return spot;
        }
        let root = net.nearest(near, 40, |square| land == 0 || net.on_land(square, land))?;
        let middle = net.middle(root);
        let mut taken: Vec<(V2, f32)> = Vec::new();
        for other in &self.live {
            let other = *other as usize;
            if other == n {
                continue;
            }
            let unit = &self.units[other];
            let room = self.room_of(other);
            if unit.at.dist(near) < 60.0 {
                taken.push((unit.at, room));
            }
            if let Some(post) = unit.post.filter(|post| post.dist(near) < 60.0) {
                taken.push((post, room));
            }
        }
        taken.extend(self.units[n].bad.iter().map(|bad| (*bad, 2.0)));
        self.spots(number, root, middle, 1, self.room_of(n), &taken, f32::MAX).first().map(|at| Spot { at: *at, along: None })
    }
}

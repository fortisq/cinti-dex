//! Where a vehicle stands at a goal: the nearest place its body fits on in one direction in which it gets in and out again.
//! What others take is their body as it will stand there, not a circle round it: so several stand side by side.
use crate::bins::Bins;
use crate::crowd::*;
use crate::geo::*;
use crate::ground::*;
use crate::kind::BRIDGE;
use crate::poses::bit;
use crate::search::swings;
use std::cmp::Reverse;
use std::collections::BinaryHeap;

/// Squares looked at for one group at most.
const LOOK: usize = 24_000;
/// Metres between two vehicles that stand beside each other, and between one and a circle that is taken.
const BESIDE: f32 = 1.4;
const ROUND: f32 = 1.25;
/// With so much between them they drive in and out without waiting for each other; what is missing of it makes a place worse.
const EASY: f32 = 2.6;
/// A large group stands looser, but not where something solid is so near.
const WALLS: f32 = 5.0;
const CROWD: f32 = 2.0;
/// How many metres further away a better place may be: for each direction in which it cannot stand, for standing across to the
/// way it comes, for a doorway, for a bridge and the strip before it, and for hanging over the edge of the map.
const TIGHT: f32 = 0.35;
const ACROSS: f32 = 1.2;
const DOOR: f32 = 15.0;
const DECK: f32 = 45.0;
const EDGE: f32 = 30.0;
/// The same when nobody would get past it any more in a street that leads on.
const CLOSES: f32 = 20.0;
/// The same for each friend on foot who has to go away for it.
const FRIEND: f32 = 0.5;
/// Of the way round things to a place so much counts, the rest is how far it is from the point as the crow flies.
const WALK: f32 = 0.5;

/// A place of its own. `along`: the line a vehicle stands on there; whether forwards or backwards is all the same.
#[derive(Clone, Copy, Debug, PartialEq)]
pub(crate) struct Spot {
    pub at: V2,
    pub along: Option<V2>,
}

/// What is taken already.
#[derive(Clone, Copy, Debug)]
pub(crate) enum Taken {
    /// So many metres round a point.
    Round(V2, f32),
    /// A vehicle as it stands there.
    Body(Hull),
    /// A friend on foot: he makes room for a vehicle, so a place where nobody has to is only a little better.
    Friend(V2),
}
impl Taken {
    fn at(&self) -> V2 {
        match self {
            Taken::Round(at, _) | Taken::Friend(at) => *at,
            Taken::Body(hull) => hull.at,
        }
    }
    /// Metres between it and a body, above what there has to be.
    fn room(&self, hull: &Hull) -> f32 {
        match self {
            Taken::Round(at, far) => hull.gap(*at) - far - ROUND,
            Taken::Body(other) => hull.apart(other) - BESIDE,
            Taken::Friend(_) => f32::MAX,
        }
    }
}

/// All that is taken, sorted by where it is: only what is near to a place is compared with it.
struct Around {
    list: Vec<Taken>,
    /// So many of them are in the squares; those that came later are few and looked at one by one.
    sorted: usize,
    bins: Bins,
    reach: f32,
    /// Squares on which nobody can have his middle any more, whichever way he stands.
    full: Seen,
}
/// Who is where round a point. What is farther away counts as if it were at the edge.
fn bins_round(goal: V2) -> Bins {
    let far = v2(64.0, 64.0);
    Bins::new(goal - far, goal + far, 8.0)
}
impl Around {
    fn new(net: &Net, goal: V2, taken: &[Taken], full: Seen) -> Around {
        let mut bins = bins_round(goal);
        bins.fill(taken.iter().enumerate().map(|(number, one)| (number as u32, one.at())));
        let reach = taken.iter().map(|one| match one {
            Taken::Round(_, far) => *far + ROUND,
            Taken::Body(hull) => hull.long + hull.wide,
            Taken::Friend(_) => 0.4,
        });
        let mut around = Around { list: taken.to_vec(), sorted: taken.len(), bins, reach: reach.fold(0.0, f32::max), full };
        taken.iter().for_each(|one| around.fill(net, one));
        around
    }
    fn fill(&mut self, net: &Net, one: &Taken) {
        let far = match one {
            Taken::Round(_, far) => far + ROUND + net.half,
            Taken::Body(hull) => hull.long + hull.wide + BESIDE + net.half,
            Taken::Friend(_) => return,
        };
        let (at, step) = (one.at(), far + net.size);
        let place = |v: f32, n: usize| ((v / net.size).max(0.0) as usize).min(n);
        for z in place(at.z - step - net.low.z, net.nz)..place(at.z + step - net.low.z, net.nz) {
            for x in place(at.x - step - net.low.x, net.nx)..place(at.x + step - net.low.x, net.nx) {
                let p = net.center(x, z);
                // The middle a body really has may lie a little beside that of its square.
                let near = net.size * 0.75;
                if match one {
                    Taken::Body(hull) => hull.gap(p) < net.half + BESIDE - near,
                    _ => p.dist(at) < far - near,
                } {
                    self.full.add(z * net.nx + x);
                }
            }
        }
    }
    fn add(&mut self, net: &Net, one: Taken) {
        self.fill(net, &one);
        self.list.push(one);
    }
    fn near(&self, at: V2, far: f32) -> impl Iterator<Item = &Taken> {
        self.bins.near(at, far + self.reach).map(|number| &self.list[number as usize]).chain(&self.list[self.sorted..])
    }
}

/// Squares seen by one of many small looks round, so that nothing has to be wiped.
#[derive(Default)]
pub(crate) struct Seen {
    marks: Vec<u32>,
    now: u32,
}
impl Seen {
    /// Large enough for this net, and nothing is marked.
    fn ready(&mut self, net: &Net) {
        if self.marks.len() < net.cost.len() || self.now > u32::MAX - 1_000_000 {
            *self = Seen { marks: vec![0; net.cost.len()], now: 0 };
        }
        self.begin();
    }
    fn begin(&mut self) {
        self.now += 1;
    }
    fn has(&self, n: usize) -> bool {
        self.marks[n] == self.now
    }
    /// True when it is new.
    fn add(&mut self, n: usize) -> bool {
        std::mem::replace(&mut self.marks[n], self.now) != self.now
    }
}

/// Kept from one question to the next: on a large map the lists for all of its squares are dearer than the question.
#[derive(Default)]
pub(crate) struct Sheets {
    seen: Seen,
    full: Seen,
    /// How far it is to a square; holds only where it is marked.
    known: Seen,
    ways: Vec<u32>,
}

/// A place that was found: where, on which line (none: all of a square, still to be looked at), what was added to it already,
/// and what does not change with those who get theirs before it: for where it is, and whether it closes a street.
struct Found {
    at: V2,
    line: Option<usize>,
    paid: f32,
    here: Option<f32>,
    closes: Option<f32>,
}

/// How a vehicle has to drive into its place: on which line it stands there, and who stands beside it or will.
pub(crate) struct Arrival {
    lines: u8,
    goes: Vec<Hull>,
    parks: Vec<Hull>,
}
impl Arrival {
    /// Straight from there it comes to stand as it has to, or it turns into that line at its place; and it touches nobody.
    pub fn good(&self, ground: &Ground, net: &Net, from: V2, to: V2) -> bool {
        let dir = (to - from).norm_or(v2(0.0, 1.0));
        let line = nearest_line(self.lines, dir);
        let body = Hull { at: to, dir, wide: net.half, long: net.end };
        let turned = dir.cross(line).abs();
        if turned > 0.2 && (net.circle > 0.0 || !swings(ground, net, to, dir, line) || self.goes.iter().any(|other| other.apart(&body) < 0.3)) {
            return false;
        }
        let (tail, nose) = (from - dir * net.long, to + dir * net.long);
        self.parks.iter().all(|other| {
            let long = other.dir * (other.long - other.wide).max(0.0);
            other.apart(&body) > 0.3 && pieces_apart(tail, nose, other.at - long, other.at + long) > net.half + other.wide + 0.2
        })
    }
}

/// What is asked for: places for vehicles with this net, round a point.
pub(crate) struct Asks<'a> {
    pub net: usize,
    /// The ground they are on; 0 when nobody knows.
    pub land: u16,
    pub goal: V2,
    pub count: usize,
    /// Which way they come, or have to look.
    pub ahead: V2,
    pub taken: &'a [Taken],
    /// Those the places are for: their old ways do not count.
    pub who: &'a [u32],
    /// Only where there is room to turn all the way round.
    pub roomy: bool,
}

fn axis(dir: usize) -> V2 {
    V2::from_angle(dir as f32 * std::f32::consts::FRAC_PI_4)
}
/// Of the lines one can stand on, as bits, the one nearest to a direction, and which way round.
pub(crate) fn nearest_line(lines: u8, dir: V2) -> V2 {
    let best = (0..8).filter(|way| lines >> (way % 4) & 1 == 1).map(axis).max_by(|a, b| a.dot(dir).total_cmp(&b.dot(dir)));
    best.unwrap_or(dir)
}

impl Net {
    /// On which of the four lines a vehicle can stand on this square so that it gets on from there to that land, as bits.
    /// `land` 0: to any that is no small pocket.
    pub fn lines(&self, square: usize, land: u16) -> u8 {
        let good = |dir: usize| self.may(square * 8 + dir) && self.leads_to(square * 8 + dir, land);
        (0..4).filter(|line| good(*line) || good(*line + 4)).fold(0, |bits, line| bits | 1 << line)
    }
}

impl Ways {
    /// The lines on which a vehicle can stand right at this point, as bits.
    pub(crate) fn lines_at(&self, number: usize, at: V2, land: u16) -> u8 {
        let net = &self.ground.nets[number];
        let Some(square) = net.index(at).filter(|square| net.cost[*square] != 0) else { return 0 };
        let bits = net.lines(square, land);
        // Where it is narrow the place is a little beside the middle of its square, and the vehicle stands a little turned.
        let exactly = |line: usize| net.stand(square * 8 + line).2 && net.stand(square * 8 + line).0.dist(at) < 0.1;
        (0..4).filter(|line| bits >> line & 1 == 1 && (exactly(*line) || self.ground.fits(net, at, axis(*line)))).fold(0, |bits, line| bits | 1 << line)
    }
    /// How it stands there on one of the four lines.
    fn body_on(net: &Net, at: V2, line: usize) -> Hull {
        let (there, head, moved) = net.index(at).map_or((at, 0.0, false), |square| net.stand(square * 8 + line));
        let dir = if moved && there.dist(at) < 0.1 { V2::from_angle(head) } else { axis(line) };
        Hull { at, dir, wide: net.half, long: net.end }
    }

    /// How a vehicle takes room: where it stands, or where it is going to.
    pub(crate) fn body_of(&self, n: usize) -> Hull {
        let unit = &self.units[n];
        let (mut at, mut dir) = (unit.at, V2::from_angle(unit.head));
        if unit.under_way {
            if let Some(post) = unit.post {
                at = post;
                dir = self.line_of(n).unwrap_or_else(|| (post - unit.at).norm_or(dir));
            }
        } else if let Some(settle) = unit.settle.filter(|_| unit.aside.is_none()) {
            // It is there and still turns into its line.
            dir = V2::from_angle(settle);
        }
        Hull { at, dir, wide: unit.kind.half(), long: unit.kind.end() }
    }
    /// The line it stands on at its place, as long as that is still its place.
    pub(crate) fn line_of(&self, n: usize) -> Option<V2> {
        let unit = &self.units[n];
        unit.stand.filter(|(at, _)| unit.post == Some(*at)).map(|(_, along)| along)
    }
    /// The lines it can stand on at its place, as bits, when it matters: something solid or another vehicle is so near to the
    /// place that it cannot stand there any way it likes. `parked`: others only count when they stand there already.
    pub(crate) fn has_to_stand(&self, n: usize, parked: bool) -> Option<u8> {
        /// So much room to others is enough on another line than the one that was chosen.
        const OTHER: f32 = 0.9;
        let unit = &self.units[n];
        let along = self.line_of(n).filter(|_| unit.aside.is_none())?;
        let (at, net) = (unit.post?, &self.ground.nets[unit.net]);
        let square = net.index(at)?;
        let far = unit.kind.corner() + 0.3;
        let near: Vec<Hull> = self.live.iter().map(|other| *other as usize)
            .filter(|other| *other != n && !self.units[*other].kind.walks && !(parked && self.units[*other].drives()))
            .filter(|other| { let one = &self.units[*other]; one.at.dist(at).min(one.post.map_or(f32::MAX, |post| post.dist(at))) < far + one.kind.corner() })
            .map(|other| self.body_of(other)).filter(|body| body.gap(at) < far).collect();
        if near.is_empty() && net.fit[square] == 0xFF {
            return None;
        }
        let good = |line: usize| {
            let body = Hull { at, dir: axis(line), wide: net.half, long: net.end };
            net.lines(square, 0) >> line & 1 == 1 && near.iter().all(|other| other.apart(&body) > OTHER) && self.ground.fits(net, at, axis(line))
        };
        let chosen = (0..4).max_by(|a, b| axis(*a).dot(along).abs().total_cmp(&axis(*b).dot(along).abs()))?;
        Some((0..4).filter(|line| *line == chosen || good(*line)).fold(0, |bits, line| bits | 1 << line))
    }
    /// What to look at when it drives into its place in a straight line; none when it may come as it likes.
    pub(crate) fn arrival(&self, n: usize, to: V2) -> Option<Arrival> {
        let unit = &self.units[n];
        // Beside those who are still on their way it comes as it likes, and turns into its line on the spot.
        let lines = self.has_to_stand(n, true).filter(|_| unit.post == Some(to))?;
        let near = |drives: bool| {
            self.live.iter().map(|other| *other as usize)
                .filter(|other| *other != n && !self.units[*other].kind.walks && self.units[*other].drives() == drives)
                .map(|other| self.body_of(other)).filter(|body| body.at.dist(to) < 25.0).collect()
        };
        Some(Arrival { lines, goes: near(true), parks: near(false) })
    }
    /// Its place, with the line it stands on there.
    pub(crate) fn take_place(&mut self, n: usize, spot: Spot) {
        let unit = &mut self.units[n];
        unit.post = Some(spot.at);
        unit.stand = spot.along.map(|along| (spot.at, along));
    }
    /// Another vehicle has parked where it is going to. Who only pauses there goes on again.
    pub(crate) fn is_taken(&self, n: usize) -> bool {
        let mine = self.body_of(n);
        self.live.iter().any(|other| {
            let other = *other as usize;
            let one = &self.units[other];
            other != n && !one.kind.walks && !one.under_way && one.aside.is_none()
                && one.at.dist(mine.at) < mine.long + mine.wide + one.kind.corner()
                && self.body_of(other).apart(&mine) < 0.3
        })
    }
    /// Everybody else, for places near a point: vehicles as they stand or are going to stand, people with a little room.
    pub(crate) fn takes(&self, list: &[u32], near: V2, far: f32) -> Vec<Taken> {
        let side = list.first().map(|n| self.units[*n as usize].side);
        self.live
            .iter()
            .filter(|n| list.binary_search(n).is_err())
            .map(|n| {
                let unit = &self.units[*n as usize];
                if unit.kind.walks && Some(unit.side) == side {
                    Taken::Friend(unit.post.unwrap_or(unit.at))
                } else if unit.kind.walks {
                    Taken::Round(unit.post.unwrap_or(unit.at), unit.kind.half() + 0.1 - ROUND + 0.5)
                } else {
                    Taken::Body(self.body_of(*n as usize))
                }
            })
            .filter(|one| one.at().dist(near) < far)
            .collect()
    }

    /// Before the ends of bridges, and on them: nobody parks there.
    fn decks(&self, net: &Net, near: V2, keep: f32) -> Vec<Hull> {
        let mut out = Vec::new();
        for (body, _) in self.ground.areas().filter(|(body, surface)| *surface == BRIDGE && body.at.dist(near) < 150.0) {
            let turned = |x: f32, z: f32| v2(x, z).turned(body.turn);
            match &body.shape {
                Shape::Box { half } => {
                    let lines = [(turned(0.0, 1.0), half.z, half.x), (turned(1.0, 0.0), half.x, half.z)];
                    // It is driven over from one end to the other: not where there is water beside it.
                    let leads = |(dir, long, _): &(V2, f32, f32)| [1.0, -1.0].iter().any(|sign| self.ground.open(net, body.at + *dir * (sign * (long + net.radius + 1.0))));
                    for (dir, long, wide) in lines.iter().filter(|line| leads(line)) {
                        out.push(Hull { at: body.at, dir: *dir, wide: *wide, long: long + keep });
                    }
                }
                Shape::Line { points, half } => {
                    for two in points.windows(2) {
                        let (from, to) = (body.at + two[0].turned(body.turn), body.at + two[1].turned(body.turn));
                        out.push(Hull { at: from.lerp(to, 0.5), dir: (to - from).norm_or(v2(0.0, 1.0)), wide: *half, long: from.dist(to) * 0.5 + keep });
                    }
                }
                Shape::Round { radius } => out.push(Hull { at: body.at, dir: v2(0.0, 1.0), wide: *radius + keep * 0.7, long: *radius + keep * 0.7 }),
                Shape::Poly { points } => {
                    let far = points.iter().map(|p| p.len()).fold(0.0, f32::max);
                    out.push(Hull { at: body.at, dir: v2(0.0, 1.0), wide: far, long: far });
                }
            }
        }
        out
    }
    /// The narrow pieces others have to go through, with some metres before and behind them; and half their width.
    fn doors(&self, asks: &Asks) -> Vec<(V2, V2, f32)> {
        let mut out: Vec<(V2, V2, f32)> = Vec::new();
        // Those who go together have the same way.
        let mut been: std::collections::BTreeSet<[i32; 4]> = Default::default();
        let mut add = |from: V2, to: V2, half: f32| {
            if been.insert([from.x, from.z, to.x, to.z].map(|v| v.round() as i32)) {
                out.push((from, to, half));
            }
        };
        for n in &self.live {
            let one = &self.units[*n as usize];
            if one.kind.walks || !one.under_way || asks.who.contains(n) {
                continue;
            }
            let (steps, reach, half) = (&one.way.steps, one.kind.length, one.kind.half());
            for run in one.way.runs.iter().skip(one.run) {
                let (first, last) = (&steps[run.from], &steps[run.to]);
                if first.at.dist(asks.goal) > 90.0 && last.at.dist(asks.goal) > 90.0 {
                    continue;
                }
                add(first.at - first.dir * reach, first.at, half);
                let mut from = first.at;
                for step in steps[run.from..=run.to].iter().skip(3).step_by(3) {
                    add(from, step.at, half);
                    from = step.at;
                }
                // Its way may end there: then nobody has to come out.
                add(from, last.at + last.dir * reach.min(last.rest), half);
            }
        }
        out
    }

    /// Places round a point, the best one first: near to it, with room, and in nobody's way.
    pub(crate) fn stands(&mut self, asks: &Asks) -> Vec<Spot> {
        let mut sheets = std::mem::take(&mut self.sheets);
        let out = self.stands_on(asks, &mut sheets);
        self.sheets = sheets;
        out
    }
    fn stands_on(&self, asks: &Asks, sheets: &mut Sheets) -> Vec<Spot> {
        let net = &self.ground.nets[asks.net];
        // Large groups stand a little looser: the last ones have to get between the first.
        let easy = if asks.count > 6 { (3.7 + asks.count as f32 * 0.07).min(5.0) } else { EASY };
        let (goal, land) = (asks.goal, asks.land);
        let mut out: Vec<Spot> = Vec::new();
        let far = net.nx.max(net.nz) as i32;
        let Some(root) = net.nearest(goal, 12, |square| net.lines(square, land) != 0).or_else(|| net.nearest(goal, far, |square| net.lines(square, land) != 0)) else {
            return out;
        };
        let Sheets { seen, full, known, ways } = sheets;
        [&mut *seen, &mut *full, &mut *known].into_iter().for_each(|sheet| sheet.ready(net));
        ways.resize(ways.len().max(net.cost.len()), 0);
        let mut taken = Around::new(net, goal, asks.taken, std::mem::take(full));
        let reach = net.end + net.half + easy;
        let doors = self.doors(asks);
        let mut by_door = bins_round(goal);
        by_door.fill(doors.iter().enumerate().map(|(number, (from, to, _))| (number as u32, from.lerp(*to, 0.5))));
        let doors_reach = doors.iter().map(|(from, to, half)| from.dist(*to) * 0.5 + half).fold(0.0, f32::max) + reach;
        let decks = self.decks(net, goal, net.end * 2.0 + 2.0);
        let on_bridge = self.ground.surface(goal) == BRIDGE;
        // What makes a place worse; looked at only when it would be the next one.
        let here = |body: &Hull| {
            let line = (body.at - body.dir * net.long, body.at + body.dir * net.long);
            let mut more = 0.0;
            if by_door.near(body.at, doors_reach).any(|number| {
                let (from, to, half) = doors[number as usize];
                pieces_apart(line.0, line.1, from, to) < half + net.half + 0.2
            }) {
                more += DOOR;
            }
            if !(on_bridge && body.at.dist(goal) < 1.0) && decks.iter().any(|deck| deck.apart(body) < 0.0) {
                more += DECK;
            }
            if self.over_edge(body) {
                more += EDGE;
            }
            more
        };
        // The same for those who stand there; none when it is taken.
        let crowd = |body: &Hull, taken: &Around| {
            // Between walls everybody stands as close as he can.
            let easy = if self.ground.clear_at(body.at) < WALLS { EASY } else { easy };
            let (mut least, mut friends) = (easy - BESIDE, 0);
            for one in taken.near(body.at, reach) {
                match one {
                    Taken::Friend(at) => friends += i32::from(body.gap(*at) < 0.4),
                    Taken::Body(other) => {
                        let far = other.at.dist2(body.at);
                        if far < (other.wide + body.wide + BESIDE).powi(2) {
                            return None;
                        }
                        if far < (other.long + other.wide + body.long + body.wide + easy).powi(2) {
                            least = least.min(one.room(body));
                            if least < 0.0 {
                                return None;
                            }
                        }
                    }
                    Taken::Round(..) if one.room(body) < 0.0 => return None,
                    Taken::Round(..) => {}
                }
            }
            (least >= 0.0).then_some((easy - BESIDE - least) * CROWD + friends as f32 * FRIEND)
        };
        let key = |metres: f32| (metres * 1000.0) as u32;
        let ahead = asks.ahead.norm_or(v2(0.0, 1.0));
        // Squares by the way to them, and places by how good they are.
        let mut open: BinaryHeap<Reverse<(u32, u32)>> = BinaryHeap::new();
        let mut good: BinaryHeap<Reverse<(u32, u32)>> = BinaryHeap::new();
        let mut found: Vec<Found> = Vec::new();
        let start = goal.dist(net.middle(root));
        known.add(root);
        ways[root] = key(start);
        open.push(Reverse((key(start), root as u32)));
        let mut looked = 0;
        let mut spare: Option<Spot> = None;
        loop {
            // Nothing that is still to come can be better than this.
            let floor = open.peek().filter(|_| looked < LOOK).map_or(u32::MAX, |Reverse((way, _))| (*way as f32 * WALK) as u32);
            while let Some(Reverse((worth, number))) = good.peek().copied().filter(|Reverse((worth, _))| *worth <= floor) {
                good.pop();
                let Found { at, line, paid, here: fixed, closes } = found[number as usize];
                let Some(line) = line else {
                    // A square whose turn it is: the lines one can stand on there.
                    let n = net.index(at).unwrap_or(root);
                    if taken.full.has(n) {
                        continue;
                    }
                    let lines = net.lines(n, land);
                    for line in (0..4).filter(|line| lines >> line & 1 == 1) {
                        let across = axis(line).cross(ahead).powi(2) * ACROSS;
                        let mut add = |at: V2, worth: u32| {
                            good.push(Reverse((worth + key(across), found.len() as u32)));
                            found.push(Found { at, line: Some(line), paid: 0.0, here: None, closes: None });
                        };
                        if n == root && net.index(goal) == Some(root) && self.ground.fits(net, goal, axis(line)) {
                            // Right at the point itself.
                            add(goal, key((8 - net.fit[n].count_ones()) as f32 * TIGHT));
                        }
                        let (at, _, _) = net.stand(n * 8 + line);
                        add(at, worth + key(at.dist(goal) * (1.0 - WALK)) - key(net.middle(n).dist(goal) * (1.0 - WALK)).min(worth));
                    }
                    continue;
                };
                let body = Self::body_on(net, at, line);
                let Some(mut more) = crowd(&body, &taken) else { continue };
                more += fixed.unwrap_or_else(|| here(&body)) + closes.unwrap_or(0.0);
                if more <= paid + 0.01 && closes.is_none() {
                    // Looked at last: it takes the longest.
                    let closes = if self.closes(net, &body, seen) { CLOSES } else { 0.0 };
                    found[number as usize].closes = Some(closes);
                    more += closes;
                }
                if more > paid + 0.01 {
                    let one = &mut found[number as usize];
                    one.here = one.here.or_else(|| Some(here(&body)));
                    one.paid = more;
                    good.push(Reverse((worth + key(more - paid), number)));
                    continue;
                }
                if !self.drives_in(net, &body) {
                    // It stands there only when there is no other place at all.
                    spare = spare.or(Some(Spot { at, along: Some(body.dir) }));
                    continue;
                }
                if !self.gets_out(net, &body, line, &taken, seen) {
                    continue;
                }
                out.push(Spot { at, along: Some(body.dir) });
                taken.add(net, Taken::Body(body));
                if out.len() >= asks.count {
                    *full = taken.full;
                    return out;
                }
            }
            let next = open.pop().filter(|_| looked < LOOK);
            let Some(Reverse((way, n))) = next else {
                out.extend(spare.filter(|_| out.is_empty()));
                *full = taken.full;
                return out;
            };
            let n = n as usize;
            if way > ways[n] {
                continue;
            }
            looked += 1;
            if !taken.full.has(n) && net.lines(n, land) != 0 && (!asks.roomy || net.fit[n] == 0xFF) {
                let at = net.middle(n);
                let tight = (8 - net.fit[n].count_ones()) as f32 * TIGHT;
                good.push(Reverse((key(at.dist(goal) * (1.0 - WALK) + way as f32 * 0.001 * WALK + tight), found.len() as u32)));
                found.push(Found { at, line: None, paid: 0.0, here: None, closes: None });
            }
            let place = net.place_of(n);
            for (number, step) in STEPS.iter().enumerate() {
                let Some(other) = net.beside_at(place, *step).filter(|other| net.cost[*other] != 0) else { continue };
                let way = way + key(net.size * if number % 2 == 1 { DIAGONAL } else { 1.0 });
                if known.add(other) || way < ways[other] {
                    ways[other] = way;
                    open.push(Reverse((way, other as u32)));
                }
            }
        }
    }

    /// So near to the edge of the map that an end of it hangs over when it turns into its place or comes a little askew: there
    /// may be a wall or a cliff.
    fn over_edge(&self, body: &Hull) -> bool {
        self.ground.rim(body.at) < (body.wide * body.wide + body.long * body.long).sqrt()
    }
    /// On one of these lines at least it stands on the map, others still get past, and it really gets in and out.
    pub(crate) fn lets_pass(&mut self, number: usize, at: V2, lines: u8) -> bool {
        let mut seen = std::mem::take(&mut self.sheets.seen);
        let net = &self.ground.nets[number];
        seen.ready(net);
        let passes = (0..4).filter(|line| lines >> line & 1 == 1).any(|line| {
            let body = Self::body_on(net, at, line);
            !self.over_edge(&body) && !self.closes(net, &body, &mut seen) && self.drives_in(net, &body)
        });
        self.sheets.seen = seen;
        passes
    }
    /// Whoever stands here closes a street: one gets to its front and to its back, but not from one to the other.
    fn closes(&self, net: &Net, body: &Hull, seen: &mut Seen) -> bool {
        /// So far away the street leads on.
        const ON: f32 = 18.0;
        // It stands on one of four lines, and a bridge may lead on a little askew.
        let ways: &[f32] = if self.ground.surface(body.at) == BRIDGE { &[0.0, 0.15, -0.15, 0.24, -0.24, 0.42, -0.42] } else { &[0.0] };
        let ends = [1.0, -1.0].map(|sign| {
            let far = body.long + net.radius + 0.6;
            ways.iter().map(|by| body.at + (body.dir * (sign * far)).turned(*by))
                .find_map(|p| net.index(p).filter(|square| net.cost[*square] != 0 && body.gap(net.middle(*square)) > net.radius))
        });
        let [Some(front), Some(back)] = ends else { return false };
        // Most of the time there is room along one side of it.
        let (side, long) = (body.dir.right() * (body.wide + net.radius + 0.6), body.long + net.radius + 0.6);
        let parts = (long * 2.0 / net.size).ceil() as i32;
        if [side, -side].iter().any(|side| (0..=parts).all(|part| net.cost_at(body.at + *side + body.dir * (long * (part as f32 * 2.0 / parts as f32 - 1.0))) != 0)) {
            return false;
        }
        seen.begin();
        for (start, end) in [(front, back), (back, front)] {
            let mut todo = vec![start];
            let mut on = false;
            seen.add(start);
            while let Some(n) = todo.pop() {
                let place = net.place_of(n);
                for step in STEPS {
                    let Some(other) = net.beside_at(place, step).filter(|other| net.cost[*other] != 0 && !seen.has(*other)) else { continue };
                    let p = net.middle(other);
                    if other == end {
                        return false;
                    }
                    if p.dist(body.at) > ON {
                        on = true;
                        continue;
                    }
                    if body.gap(p) > net.radius {
                        seen.add(other);
                        todo.push(other);
                    }
                }
            }
            if !on {
                // Only a corner lies behind it.
                return false;
            }
        }
        true
    }

    /// Measured body by body it really drives from this place to where there is room to turn. The net looks at single poses and
    /// not at what lies between them: at a corner a long body may catch between two good ones.
    pub(crate) fn drives_in(&self, net: &Net, body: &Hull) -> bool {
        /// So far away it is out, and so many poses are looked at.
        const OUT: f32 = 16.0;
        const MOST: usize = 600;
        /// So much room there has to be: whoever steers does not hit every pose exactly.
        const HAND: f32 = 0.05;
        let Some(square) = net.index(body.at) else { return true };
        if net.fit[square] == 0xFF {
            return true;
        }
        let roomy = |at: V2| self.ground.clear_at(at) > net.corner + 0.3;
        // From one pose to the next.
        let passes = |(a, from): (V2, f32), (b, to): (V2, f32)| {
            if roomy(a) && roomy(b) {
                return true;
            }
            let by = wrap(to - from);
            // Driving round a corner it swings out a little.
            let way = b - a;
            let side = V2::from_angle(from + by * 0.5).right() * (way.len() * 0.5 * (by * 0.25).tan());
            let parts = (way.len() / 0.35).max(by.abs() / 0.12).ceil().max(1.0) as i32;
            (1..=parts).all(|part| {
                let share = part as f32 / parts as f32;
                let at = a + way * share + side * (4.0 * share * (1.0 - share));
                self.ground.hull_gap(&Hull { at, dir: V2::from_angle(from + by * share), ..*body }, HAND) >= HAND
            })
        };
        let line = (body.dir.angle() / std::f32::consts::FRAC_PI_4).round() as i32;
        let start = square * 8 + line.rem_euclid(8) as usize;
        let pose = |node: usize| { let (at, head, _) = net.stand(node); (at, head) };
        let mut seen = std::collections::BTreeSet::from([start]);
        // Those that are farthest away first.
        let mut todo = BinaryHeap::from([(0u32, start)]);
        let mut beside = [(0usize, 0.0f32, 0u8); 8];
        while let Some((_, node)) = todo.pop() {
            let from = if node == start { (body.at, body.dir.angle()) } else { pose(node) };
            let count = net.beside_pose(node, &mut beside);
            for (other, ..) in &beside[..count] {
                if seen.contains(other) {
                    continue;
                }
                let there = pose(*other);
                if !passes(from, there) {
                    continue;
                }
                if net.fit[other / 8] == 0xFF || there.0.dist(body.at) > OUT || seen.len() > MOST {
                    return true;
                }
                seen.insert(*other);
                todo.push(((there.0.dist(body.at) * 100.0) as u32, *other));
            }
        }
        false
    }

    /// From this place it drives out between those who stand round it.
    fn gets_out(&self, net: &Net, body: &Hull, line: usize, taken: &Around, seen: &mut Seen) -> bool {
        /// So far away it is out.
        const OUT: f32 = 14.0;
        let near: Vec<Hull> = taken
            .near(body.at, OUT + net.end)
            .filter_map(|one| match one {
                Taken::Body(hull) if hull.at.dist(body.at) < OUT + hull.long + net.end => Some(*hull),
                _ => None,
            })
            .collect();
        if near.is_empty() {
            return true;
        }
        let Some(start) = net.index(body.at) else { return true };
        seen.begin();
        seen.add(start);
        let mut looked = 0;
        let mut todo = vec![start];
        let mut first = true;
        while let Some(n) = todo.pop() {
            let place = net.place_of(n);
            for (number, step) in STEPS.iter().enumerate() {
                if first && number % 4 != line {
                    continue;
                }
                let Some(other) = net.beside_at(place, *step) else { continue };
                if net.fit[n] & net.fit[other] & bit(number) == 0 || seen.has(other) {
                    continue;
                }
                let p = net.middle(other);
                let now = net.middle(n);
                // Past the others, or at least away from them.
                if near.iter().any(|hull| { let gap = hull.gap(p); gap < net.half + 0.15 && gap < hull.gap(now) + 0.01 }) {
                    continue;
                }
                if p.dist(body.at) > OUT || looked > 700 {
                    return true;
                }
                seen.add(other);
                looked += 1;
                todo.push(other);
            }
            first = false;
        }
        false
    }
}

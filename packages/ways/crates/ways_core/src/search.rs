//! Finding ways. A search begins at the goal and grows until it has reached everybody who asked, so many
//! with the same goal cost little more than one. It stops after a fixed amount of work and goes on in the
//! next step. For people it looks at squares, for vehicles at squares and eight directions, so that a long
//! body is never sent round a corner it does not fit round, and backs out where it cannot turn.
use std::sync::atomic::{AtomicU32, Ordering::Relaxed};
use crate::geo::*;
use crate::ground::*;
use crate::poses::*;
use std::cmp::Reverse;
use std::collections::BinaryHeap;

/// One point of a way.
#[derive(Clone, Copy, Debug)]
pub struct Step {
    pub at: V2,
    /// Towards the next point.
    pub dir: V2,
    /// How far one can go to the left and to the right of it.
    pub left: f32,
    pub right: f32,
    /// Metres from here to the end.
    pub rest: f32,
    /// In reverse gear from here to the next point.
    pub back: bool,
    /// Too narrow for two.
    pub tight: bool,
}

/// A narrow piece of a way, from one point to another.
#[derive(Clone, Debug)]
pub(crate) struct Run {
    pub from: usize,
    pub to: usize,
    /// The squares of the table of claims it crosses, and which way.
    pub cells: Vec<(u32, V2)>,
    /// Metres from each of them to the end of the way, and how many of them it has left behind already.
    pub rests: Vec<f32>,
    pub gone: usize,
    pub held: bool,
    pub since: f32,
    /// It stood in it already when it set out: then nobody can make it wait outside.
    pub inside: bool,
}

impl Run {
    /// The squares it still needs: those it has left are for others.
    pub fn ahead(&self) -> &[(u32, V2)] {
        &self.cells[self.gone..]
    }
}

#[derive(Clone, Debug, Default)]
pub(crate) struct Way {
    pub steps: Vec<Step>,
    pub runs: Vec<Run>,
    /// Vehicles: the poses of the first metres, just as they were found.
    pub rail: Vec<(V2, f32)>,
}

/// From this price on nothing leads through, not even for whoever stands right before it.
pub(crate) const SHUT: f32 = 150.0;

/// Somebody who stands around: from and to are the ends of the body.
#[derive(Clone, Copy, Debug)]
pub(crate) struct Stander {
    pub from: V2,
    pub to: V2,
    pub radius: f32,
    /// Metres it is worth going round it.
    pub price: f32,
}

#[derive(Clone, Copy, Debug)]
pub(crate) struct Asker {
    pub who: u32,
    pub at: V2,
    pub head: f32,
    node: usize,
    reached: bool,
    /// It cannot get away from where it stands.
    pub caught: bool,
}
impl Asker {
    pub fn new(who: u32, at: V2, head: f32) -> Asker {
        Asker { who, at, head, node: usize::MAX, reached: false, caught: false }
    }
    pub fn reached(&self) -> bool {
        self.reached
    }
}

const ROOT: u8 = 15;
/// What is still to go is taken for a little more than it is. The ways get one or two in a hundred longer,
/// and are found with a quarter of the work.
const GREED: f32 = 1.2;
/// Half the size of a table of claims' square, for people and for vehicles.
pub(crate) const CLAIM: [f32; 2] = [1.0, 2.5];

/// What is known of one square or pose. All in one place: most of the time of a search goes into fetching it.
#[derive(Clone, Copy, Default)]
struct Cell {
    spent: f32,
    /// The number of the search it belongs to, twice, plus one when it is done.
    mark: u32,
    /// How one goes on from here; plus `AIM` when somebody waits here.
    from: u8,
}
const AIM: u8 = 128;
const CODE: u8 = 15;

pub(crate) struct Search {
    walks: bool,
    /// Squares looked at along straight lines.
    looked: AtomicU32,
    cells: Vec<Cell>,
    now: u32,
    heap: BinaryHeap<Reverse<u64>>,
    /// How dear it is to push through somebody who stands there, and which squares have such a price.
    busy: Vec<f32>,
    pushed: Vec<u32>,
    hint: Vec<f32>,
    pub askers: Vec<Asker>,
    left: usize,
    pub net: usize,
    middle: V2,
    around: f32,
    least: f32,
    /// Squares it may still look at; and what every block costs at least that the first look did not reach.
    most: usize,
    beyond: f32,
    /// Vehicles look at squares first: whether they still do, and what they found.
    ahead: bool,
    near: Vec<f32>,
    root: usize,
    roots: Vec<usize>,
}

impl Search {
    pub fn new(walks: bool) -> Search {
        Search {
            walks,
            looked: AtomicU32::new(0),
            cells: Vec::new(),
            now: 0,
            heap: BinaryHeap::new(),
            busy: Vec::new(),
            pushed: Vec::new(),
            hint: Vec::new(),
            askers: Vec::new(),
            left: 0,
            net: 0,
            middle: V2::ZERO,
            around: 0.0,
            least: 1.0,
            most: 0,
            beyond: 0.0,
            ahead: false,
            near: Vec::new(),
            root: 0,
            roots: Vec::new(),
        }
    }

    /// Prepares a search from `goal` to everybody in `askers`. False when there is no ground at the goal.
    #[allow(clippy::too_many_arguments)]
    pub fn begin(
        &mut self, ground: &Ground, number: usize, goal: V2, looks: Option<V2>, lines: Option<u8>, mut askers: Vec<Asker>,
        standers: &[Stander], most: usize,
    ) -> bool {
        let net = &ground.nets[number];
        let squares = net.nx * net.nz;
        let nodes = if self.walks { squares } else { squares * 8 };
        self.room_for(nodes, squares);
        for square in self.pushed.drain(..) {
            self.busy[square as usize] = 0.0;
        }
        self.net = number;
        self.now += 1;
        self.heap.clear();
        let Some(root) = net.nearest(goal, 12, |_| true) else { return false };
        for stander in standers.iter().filter(|one| one.price < SHUT) {
            self.block(net, stander);
        }
        let roots = |good: &dyn Fn(usize) -> bool| -> Vec<usize> {
            (0..8)
                .filter(|dir| !self.walks && good(*dir))
                .map(|dir| root * 8 + dir)
                .filter(|node| net.may(*node))
                .collect()
        };
        let mut roots = match (looks, lines) {
            (Some(looks), _) => roots(&|dir| looks.dot(V2::from_angle(dir as f32 * std::f32::consts::FRAC_PI_4)) > 0.85),
            // On these lines, forwards or backwards; when that cannot be any more, as it likes.
            (None, Some(lines)) => Some(roots(&|dir| lines >> (dir % 4) & 1 == 1)).filter(|some| !some.is_empty()).unwrap_or_else(|| roots(&|_| true)),
            (None, None) => roots(&|_| true),
        };
        if looks.is_none() && net.land.known && roots.iter().any(|node| net.leads_to(*node, 0)) {
            // Not into a pocket from which nobody gets out again.
            roots.retain(|node| net.leads_to(*node, 0));
        }
        // Where everybody stands, as a node.
        for asker in &mut askers {
            asker.reached = false;
            asker.node = if self.walks {
                net.nearest(asker.at, 3, |node| net.linked(root, node)).unwrap_or_else(|| {
                    asker.caught = net.land.known;
                    net.nearest(asker.at, 8, |_| true).unwrap_or(usize::MAX)
                })
            } else {
                let linked = |node: usize| roots.iter().any(|root| net.linked(*root, node));
                seat(net, asker.at, asker.head, 2, linked).unwrap_or_else(|| {
                    // Nothing that has to do with the goal is right here: it is caught between things.
                    asker.caught = net.land.known;
                    let any = || net.nearest(asker.at, 60, |_| true).and_then(|n| (0..8).map(|dir| n * 8 + dir).find(|node| net.may(*node)));
                    seat(net, asker.at, asker.head, 6, |_| true).or_else(any).unwrap_or(usize::MAX)
                })
            };
        }
        askers.retain(|asker| asker.node != usize::MAX);
        if askers.is_empty() {
            return false;
        }
        for asker in &askers {
            // Out of where it stands it gets, however near the others are.
            self.leave(net, if self.walks { asker.node } else { asker.node / 8 });
        }
        for stander in standers.iter().filter(|one| one.price >= SHUT) {
            self.block(net, stander);
        }
        self.middle = askers.iter().fold(V2::ZERO, |sum, one| sum + one.at) * (1.0 / askers.len() as f32);
        self.around = askers.iter().map(|one| one.at.dist(self.middle)).fold(0.0, f32::max);
        self.least = net.least;
        self.left = 0;
        for asker in askers.iter().filter(|asker| !asker.caught) {
            let cell = &mut self.cells[asker.node];
            if cell.mark >> 1 != self.now {
                *cell = Cell { spent: f32::MAX, mark: self.now << 1, from: AIM };
                self.left += 1;
            }
        }
        self.askers = askers;
        self.most = most;
        self.beyond = 0.0;
        if self.walks {
            self.look_ahead(net, root);
            self.reach(net, root, 0.0, ROOT);
            return true;
        }
        self.root = root;
        self.roots = roots;
        self.ahead = true;
        self.near.clear();
        self.near.resize(squares, f32::MAX);
        for asker in &self.askers {
            let square = asker.node / 8;
            self.near[square] = 0.0;
            self.heap.push(Reverse(square as u64));
        }
        true
    }

    /// Takes the memory for a net, best while the game loads.
    pub fn room_for(&mut self, nodes: usize, squares: usize) {
        if self.cells.len() < nodes {
            self.cells.clear();
            self.cells.resize(nodes, Cell { spent: f32::MAX, ..Cell::default() });
        }
        if self.busy.len() < squares {
            self.busy.resize(squares, 0.0);
            self.near.resize(squares, f32::MAX);
        }
    }

    fn block(&mut self, net: &Net, stander: &Stander) {
        let reach = stander.radius;
        let low = v2(stander.from.x.min(stander.to.x) - reach, stander.from.z.min(stander.to.z) - reach);
        let high = v2(stander.from.x.max(stander.to.x) + reach, stander.from.z.max(stander.to.z) + reach);
        let place = |v: f32, n: usize| ((v / net.size).max(0.0) as usize).min(n);
        for z in place(low.z - net.low.z, net.nz)..place(high.z - net.low.z + net.size, net.nz) {
            for x in place(low.x - net.low.x, net.nx)..place(high.x - net.low.x + net.size, net.nx) {
                let p = net.center(x, z);
                if on_piece(p, stander.from, stander.to).dist2(p) >= reach * reach {
                    continue;
                }
                let square = z * net.nx + x;
                if self.busy[square] == 0.0 {
                    self.pushed.push(square as u32);
                }
                self.busy[square] = self.busy[square].max(stander.price);
            }
        }
    }
    /// For the few steps with which one begins one pays little: enough to begin on the free side.
    fn leave(&mut self, net: &Net, n: usize) {
        let around = if self.walks { (1.0 / net.size).ceil() } else { (1.5 / net.size).ceil() } as i32;
        for dz in -around..=around {
            for dx in -around..=around {
                if let Some(other) = net.beside(n, (dx, dz)) {
                    self.busy[other] = self.busy[other].min(4.0);
                }
            }
        }
    }
    fn price(&self, n: usize) -> f32 {
        self.busy[n]
    }

    /// For vehicles, before their real search: how far it is from those who ask to every square between them
    /// and the goal, as if one could turn everywhere. That leads the real one, which has eight times as many
    /// to look at, nearly straight to where it has to go. True when it is done.
    fn look_near(&mut self, net: &Net, work: &mut i32) -> bool {
        while let Some(Reverse(key)) = self.heap.pop() {
            let n = (key & 0xFFFF_FFFF) as usize;
            let whole = f32::from_bits((key >> 32) as u32);
            let far = self.near[n];
            if whole > far + self.to_root(net, n) + 0.01 {
                continue;
            }
            if self.near[self.root] < f32::MAX && whole > self.near[self.root] * 1.03 + 3.0 {
                self.beyond = whole;
                break;
            }
            let here = net.cost[n] as f32;
            let place = net.place_of(n);
            for (number, step) in STEPS.iter().enumerate() {
                let Some(other) = net.beside_at(place, *step) else { continue };
                // It drives along its own length: so it has to fit in that direction.
                if net.fit[n] & net.fit[other] & bit(number) == 0 {
                    continue;
                }
                let cost = net.cost[other];
                let long = net.size * if number % 2 == 1 { DIAGONAL } else { 1.0 };
                let more = far + long * (here + cost as f32) / 32.0 + self.price(n);
                if more < self.near[other] {
                    self.near[other] = more;
                    let whole = more + self.to_root(net, other);
                    self.heap.push(Reverse((whole.to_bits() as u64) << 32 | other as u64));
                }
            }
            *work -= 1;
            if *work <= 0 {
                return false;
            }
        }
        self.heap.clear();
        true
    }

    /// At least so much is left from a square to the goal.
    fn to_root(&self, net: &Net, square: usize) -> f32 {
        net.middle(square).dist(net.middle(self.root)) * self.least
    }

    /// The distances from everybody who asks to each block: they lead the search round big things.
    fn look_ahead(&mut self, net: &Net, root: usize) {
        self.hint.clear();
        self.hint.resize(net.bx * net.bz, f32::MAX);
        self.beyond = 0.0;
        if self.middle.dist(net.middle(root)) + self.around < 25.0 {
            // So near that it does not pay.
            return;
        }
        let root = net.block_of(root);
        let mut heap: BinaryHeap<Reverse<u64>> = BinaryHeap::new();
        for asker in &self.askers {
            let block = net.block_of(if self.walks { asker.node } else { asker.node / 8 });
            self.hint[block] = 0.0;
            heap.push(Reverse(block as u64));
        }
        let side = net.per as f32 * net.size;
        while let Some(Reverse(key)) = heap.pop() {
            let block = (key & 0xFFFF_FFFF) as usize;
            let far = f32::from_bits((key >> 32) as u32);
            if far > self.hint[block] {
                continue;
            }
            if self.hint[root] < f32::MAX && far > self.hint[root] * 1.2 + 12.0 {
                // So far round nobody goes.
                self.beyond = far;
                break;
            }
            for (number, (dx, dz)) in STEPS.iter().enumerate() {
                if net.links[block] >> number & 1 == 0 {
                    continue;
                }
                let next = (block as i32 + dz * net.bx as i32 + dx) as usize;
                let dear = (net.cheap[block] as f32 + net.cheap[next] as f32) / 32.0;
                let more = far + dear * side * if dx * dz == 0 { 1.0 } else { DIAGONAL };
                if more < self.hint[next] {
                    self.hint[next] = more;
                    heap.push(Reverse((more.to_bits() as u64) << 32 | next as u64));
                }
            }
        }
    }

    /// What is still to go from a square to the nearest of those who ask, never much too high.
    fn guess(&self, net: &Net, square: usize) -> f32 {
        if !self.walks {
            let near = self.near[square];
            // What the first look did not reach costs at least so much that it was not worth it.
            return if near == f32::MAX { (self.beyond - self.to_root(net, square)).max(0.0) } else { near } * GREED;
        }
        let p = net.middle(square);
        let straight = (p.dist(self.middle) - self.around).max(0.0) * self.least;
        let hint = self.hint[net.block_of(square)];
        let hint = if hint == f32::MAX { self.beyond } else { hint };
        straight.max(hint - BLOCK * 1.3 * self.least) * GREED
    }

    fn reach(&mut self, net: &Net, node: usize, spent: f32, from: u8) {
        let cell = &mut self.cells[node];
        let mut aim = 0;
        if cell.mark >> 1 == self.now {
            if cell.spent <= spent || cell.mark & 1 == 1 {
                return;
            }
            aim = cell.from & AIM;
        }
        *cell = Cell { spent, mark: self.now << 1, from: from | aim };
        let square = if self.walks { node } else { node / 8 };
        let whole = spent + self.guess(net, square);
        self.heap.push(Reverse((whole.to_bits() as u64) << 32 | node as u64));
    }

    /// Goes on for `work` nodes at most, takes them off, and says whether it is finished.
    pub fn go_on(&mut self, ground: &Ground, work: &mut i32) -> bool {
        let net = &ground.nets[self.net];
        if self.ahead && self.left > 0 {
            if !self.look_near(net, work) {
                return false;
            }
            self.ahead = false;
            for node in std::mem::take(&mut self.roots) {
                self.reach(net, node, 0.0, ROOT);
            }
        }
        while *work > 0 {
            if self.left == 0 || self.most == 0 {
                self.heap.clear();
                break;
            }
            self.most -= 1;
            let Some(Reverse(key)) = self.heap.pop() else { break };
            let node = (key & 0xFFFF_FFFF) as usize;
            let cell = &mut self.cells[node];
            if cell.mark & 1 == 1 {
                continue;
            }
            cell.mark |= 1;
            let aim = cell.from & AIM != 0;
            *work -= if self.walks { 1 } else { 2 };
            if aim {
                self.left -= 1;
                if self.left == 0 {
                    break;
                }
            }
            if self.walks {
                self.grow_square(net, node);
            } else {
                self.grow_pose(net, node);
            }
        }
        if self.left > 0 && !self.heap.is_empty() {
            return false;
        }
        for asker in &mut self.askers {
            asker.reached = !asker.caught && self.cells[asker.node].mark == self.now << 1 | 1;
        }
        true
    }

    fn grow_square(&mut self, net: &Net, n: usize) {
        let here = net.cost[n] as f32;
        let spent = self.cells[n].spent;
        let place = net.place_of(n);
        let mut open = [None; 8];
        for (number, step) in STEPS.iter().enumerate() {
            open[number] = net.beside_at(place, *step).filter(|other| net.cost[*other] != 0 && net.joined(n, number, *other));
        }
        for number in 0..8 {
            let Some(other) = open[number] else { continue };
            let slanted = number % 2 == 1;
            // No cutting of corners.
            if slanted && (open[(number + 1) % 8].is_none() || open[(number + 7) % 8].is_none()) {
                continue;
            }
            let long = net.size * if slanted { DIAGONAL } else { 1.0 };
            let price = long * (here + net.cost[other] as f32) / 32.0 + self.price(other);
            // The way goes back by the opposite step.
            self.reach(net, other, spent + price, ((number + 4) % 8) as u8);
        }
    }

    fn grow_pose(&mut self, net: &Net, node: usize) {
        let spent = self.cells[node].spent;
        let mut beside = [(0, 0.0, 0); 8];
        let count = net.beside_pose(node, &mut beside);
        for (other, price, code) in &beside[..count] {
            let price = price + self.price(other / 8);
            self.reach(net, *other, spent + price, *code);
        }
    }

    /// How much work it was to pull the last ways tight, in squares of a search.
    pub fn pulled(&self) -> i32 {
        (self.looked.swap(0, Relaxed) / 40) as i32
    }
    /// The way of one who was reached: corners only, with true for a piece in reverse gear.
    pub fn trace(&self, ground: &Ground, asker: &Asker, goal: V2) -> Vec<(V2, bool)> {
        if self.walks {
            self.trace_squares(ground, asker, goal)
        } else {
            self.trace_poses(ground, asker, goal)
        }
    }

    fn trace_squares(&self, ground: &Ground, asker: &Asker, goal: V2) -> Vec<(V2, bool)> {
        let net = &ground.nets[self.net];
        let mut points = vec![(asker.at, self.cells[asker.node].spent)];
        let mut n = asker.node;
        for _ in 0..net.cost.len() {
            points.push((net.spot(n), self.cells[n].spent));
            let code = self.cells[n].from & CODE;
            if code == ROOT {
                break;
            }
            let Some(next) = net.beside(n, STEPS[code as usize & 7]) else { break };
            n = next;
        }
        if ground.open(net, goal) && goal.dist(net.middle(n)) < net.size * 1.5 {
            points.push((goal, 0.0));
        }
        // Pull the string tight wherever the straight line is not dearer.
        let last = points.len() - 1;
        let mut out = vec![(points[0].0, false)];
        let mut here = 0;
        while here < last {
            let (from, spent) = points[here];
            let fine = |to: usize| {
                let (p, then) = points[to];
                self.line(ground, from, p, (spent - then) * 1.01 + net.size * 0.75)
            };
            let mut good = here + 1;
            if fine(last) {
                good = last;
            } else {
                let mut bad = last;
                while bad - good > 1 {
                    let mid = (good + bad) / 2;
                    if fine(mid) {
                        good = mid;
                    } else {
                        bad = mid;
                    }
                }
            }
            out.push((points[good].0, false));
            here = good;
        }
        out
    }

    /// Nothing is in the way of the straight line, and it costs no more than this.
    fn line(&self, ground: &Ground, from: V2, to: V2, most: f32) -> bool {
        let net = &ground.nets[self.net];
        let far = from.dist(to);
        let steps = (far / (net.size * 0.7)).ceil().max(1.0) as usize;
        let each = far / steps as f32;
        let (mut price, mut before) = (0.0, usize::MAX);
        for step in 1..=steps {
            let p = from.lerp(to, step as f32 / steps as f32);
            self.looked.fetch_add(1, Relaxed);
            let Some(n) = net.index(p) else { return false };
            let cost = net.cost[n];
            if cost == 0 || price > most || net.walks && net.is_moved(n) && !ground.stands(net, p, net.radius) {
                return false;
            }
            price += each * cost as f32 / 16.0;
            if n != before {
                price += self.price(n);
                before = n;
            }
        }
        price <= most
    }

    /// The pose after this one on the way to the goal, and the middle of the arc between them.
    fn next_pose(&self, net: &Net, node: usize) -> Option<(usize, Option<usize>)> {
        let (n, dir) = (node / 8, node % 8);
        let step = STEPS[dir];
        let (next, dir, mid) = match self.cells[node].from & CODE {
            FORWARD => (net.beside(n, step), dir, None),
            REVERSE => (net.beside(n, (-step.0, -step.1)), dir, None),
            TURN_LEFT => (Some(n), turned(dir, 1), None),
            TURN_RIGHT => (Some(n), turned(dir, -1), None),
            code @ (ARC_LEFT | ARC_RIGHT) => {
                let hand = if code == ARC_LEFT { 1 } else { -1 };
                let arc = net.arcs[dir * 2 + usize::from(hand < 0)];
                (net.beside(n, arc.end), turned(dir, hand), net.beside(n, arc.mid))
            }
            code @ (BACK_ARC_LEFT | BACK_ARC_RIGHT) => {
                let hand = if code == BACK_ARC_LEFT { 1 } else { -1 };
                let then = turned(dir, -hand);
                let arc = net.arcs[then * 2 + usize::from(hand < 0)];
                let end = net.beside(n, (-arc.end.0, -arc.end.1));
                (end, then, end.and_then(|end| net.beside(end, arc.mid)))
            }
            _ => return None,
        };
        next.map(|next| (next * 8 + dir, mid))
    }

    /// The poses of the first metres, just as they were found: place and direction.
    pub fn rail(&self, ground: &Ground, asker: &Asker) -> Vec<(V2, f32)> {
        let net = &ground.nets[self.net];
        let pose = |node: usize| { let (at, head, _) = net.stand(node); (at, head) };
        let mut node = asker.node;
        let mut out = vec![pose(node)];
        while out.len() < 24 {
            let Some((next, mid)) = self.next_pose(net, node) else { break };
            if let Some(mid) = mid {
                // Half way it also looks half way round.
                let (from, to) = (pose(node).1, pose(next).1);
                out.push((net.middle(mid), wrap(from + wrap(to - from) * 0.5)));
            }
            out.push(pose(next));
            node = next;
        }
        out
    }

    fn trace_poses(&self, ground: &Ground, asker: &Asker, goal: V2) -> Vec<(V2, bool)> {
        let net = &ground.nets[self.net];
        let mut points: Vec<Point> = Vec::new();
        let mut node = asker.node;
        for _ in 0..self.cells.len() {
            let Cell { from, spent, .. } = self.cells[node];
            let back = matches!(from & CODE, REVERSE | BACK_ARC_LEFT | BACK_ARC_RIGHT);
            let (at, head, narrow) = net.stand(node);
            points.push(Point { at, spent, head, back, narrow });
            let Some((next, mid)) = self.next_pose(net, node) else { break };
            if let Some(mid) = mid {
                points.push(Point { at: net.middle(mid), spent, head: if back { net.stand(next).1 } else { head }, back, narrow: false });
            }
            node = next;
        }
        if let Some(last) = points.last().copied() {
            let dir = V2::from_angle(last.head);
            if goal.dist(last.at) < net.size * 1.5 && ground.fits(net, goal, dir) {
                // The last square may lie a little behind the goal: nobody drives past it and turns round for that.
                if points.len() > 2 && ((goal - last.at).dot(dir) < 0.0) != points[points.len() - 2].back {
                    points.pop();
                }
                points.push(Point { at: goal, spent: 0.0, back: false, narrow: false, ..last });
            }
        }
        let points = lead_through(ground, net, points, asker.at);
        let last = points.len() - 1;
        let mut out = vec![(asker.at, points[0].back)];
        let mut looks = V2::from_angle(asker.head);
        let mut here = 0;
        // The first point is the square he stands on, a little beside him.
        let mut from = asker.at;
        while here < last {
            if points[here].back {
                // In reverse nothing is made shorter: it follows what was found, point by point.
                here += 1;
                looks = V2::from_angle(points[here].head);
                let gear = points[here].back;
                out.push((points[here].at, gear));
                from = points[here].at;
                continue;
            }
            let end = (here + 1..=last).find(|n| points[*n].back || *n == last).unwrap_or(last);
            let spent = points[here].spent;
            let fine = |to: usize| {
                let to = &points[to];
                let way = to.at - from;
                if way.len() < 0.3 {
                    return true;
                }
                let dir_now = way.norm_or(looks);
                self.line(ground, from, to.at, (spent - to.spent) * 1.02 + net.size * 1.5)
                    && ground.lane_free(net, from, to.at)
                    && swings(ground, net, from, looks, dir_now)
                    && swings(ground, net, to.at, dir_now, V2::from_angle(to.head))
            };
            let mut good = here + 1;
            let mut bad = end + 1;
            if end > here && fine(end) {
                good = end;
                bad = end;
            }
            while bad > good + 1 {
                let mid = (good + bad) / 2;
                if fine(mid) {
                    good = mid;
                } else {
                    bad = mid;
                }
            }
            let p = points[good].at;
            if p.dist(from) > 0.05 {
                looks = (p - from).norm_or(looks);
                out.push((p, points[good].back));
                from = p;
            } else if let Some(end) = out.last_mut() {
                end.1 = points[good].back;
            }
            here = good;
        }
        out
    }
}

/// A point of the way of a vehicle as it was found: what is left to spend, which way it looks there, whether it goes
/// on in reverse, and whether it only just fits there.
#[derive(Clone, Copy, Debug)]
struct Point {
    at: V2,
    spent: f32,
    head: f32,
    back: bool,
    narrow: bool,
}

/// Through a narrow place it drives in one straight line that begins some metres before it: from the squares before it
/// the line would be a little askew, and it would touch.
fn lead_through(ground: &Ground, net: &Net, points: Vec<Point>, from: V2) -> Vec<Point> {
    if !points.iter().any(|point| point.narrow && !point.back) {
        return points;
    }
    let mut out: Vec<Point> = Vec::with_capacity(points.len() + 4);
    let mut n = 0;
    while n < points.len() {
        if !points[n].narrow || points[n].back {
            out.push(points[n]);
            n += 1;
            continue;
        }
        let first = n;
        while n < points.len() && points[n].narrow && !points[n].back {
            n += 1;
        }
        let gate = points[(first + n - 1) / 2];
        let dir = V2::from_angle(gate.head);
        let (behind, ahead) = ground.lane_through(net, gate.at, dir);
        if behind == 0.0 || ahead == 0.0 {
            out.extend_from_slice(&points[first..n]);
            continue;
        }
        let on_lane = |p: V2| {
            let to = p - gate.at;
            let along = to.dot(dir);
            along > -behind && along < ahead && to.dot(dir.right()).abs() < net.end + 1.0
        };
        let mut spent = points[first].spent;
        while let Some(before) = out.last().filter(|point| !point.back && on_lane(point.at)) {
            spent = before.spent;
            out.pop();
        }
        // Who is in it already does not go back to where it begins.
        if !(out.is_empty() && on_lane(from) && (from - gate.at).dot(dir.right()).abs() < 1.0) {
            out.push(Point { at: gate.at - dir * behind, spent, ..gate });
        }
        out.push(gate);
        let mut left = points[n - 1].spent;
        while n + 1 < points.len() && !points[n].back && on_lane(points[n].at) {
            left = points[n].spent;
            n += 1;
        }
        // The goal may lie before the end of the line.
        if n < points.len() && !on_lane(points[n].at) {
            out.push(Point { at: gate.at + dir * ahead, spent: left, ..gate });
        }
    }
    out
}

/// It can turn here from one direction to another.
pub(crate) fn swings(ground: &Ground, net: &Net, at: V2, from: V2, to: V2) -> bool {
    let angle = from.cross(to).atan2(from.dot(to));
    if angle.abs() < 0.2 {
        return true;
    }
    if net.circle > 0.0 {
        // On its circle it cuts the corner by so much.
        let half = (angle.abs() * 0.5).min(1.45);
        let cut = net.circle * (1.0 / half.cos() - 1.0);
        return ground.clear_at(at) - net.radius >= cut.min(FAR - net.radius - 0.1);
    }
    if ground.clear_at(at) >= net.corner + 0.1 {
        return true;
    }
    let steps = (angle.abs() / 0.35).ceil() as i32;
    let begin = from.angle();
    (1..steps).all(|n| ground.fits(net, at, V2::from_angle(begin + angle * n as f32 / steps as f32)))
}



impl Way {
    /// Lays points along the corners, finds out how much room there is beside them and where it is too
    /// narrow for two. `half`: half the width of the body.
    pub fn new(ground: &Ground, number: usize, corners: &[(V2, bool)], half: f32, length: f32) -> Way {
        let net = &ground.nets[number];
        let gap = if net.walks { 0.8 } else { 1.2 };
        let mut steps: Vec<Step> = Vec::new();
        let step = |at: V2, dir: V2, back: bool| Step { at, dir, left: 0.0, right: 0.0, rest: 0.0, back, tight: false };
        for two in corners.windows(2) {
            let ((from, back), (to, _)) = (two[0], two[1]);
            let far = from.dist(to);
            if far < 1e-3 {
                continue;
            }
            let dir = (to - from) * (1.0 / far);
            let pieces = (far / gap).ceil().max(1.0) as usize;
            for n in 0..pieces {
                steps.push(step(from.lerp(to, n as f32 / pieces as f32), dir, back));
            }
        }
        let end = corners.last().map_or(V2::ZERO, |last| last.0);
        let dir = steps.last().map_or(v2(0.0, 1.0), |last| last.dir);
        let back = steps.last().is_some_and(|last| last.back);
        steps.push(step(end, dir, back));
        for n in (0..steps.len() - 1).rev() {
            steps[n].rest = steps[n + 1].rest + steps[n].at.dist(steps[n + 1].at);
        }
        // Two of a kind pass each other when the middle can move so far sideways.
        // People do not walk in rails: two streams need more than two single ones. Two vehicles that only just have room squeeze
        // past each other: letting one of them wait for the whole length of a street costs far more time than that.
        let both = half * 2.0 + (half - net.radius).max(0.0) * 2.0;
        let pass = both + if net.walks { 0.55 } else { 0.3 };
        // A bridge is worse than a street: whoever gets entangled there cannot go round.
        let on_bridge = both + if net.walks { 0.55 } else { 0.7 + length * 0.8 };
        for n in 0..steps.len() {
            let before = if n > 0 { steps[n - 1].dir } else { steps[n].dir };
            let ahead = (steps[n].dir + before).norm_or(steps[n].dir);
            let here = &mut steps[n];
            // Nothing is nearer than this, whatever the direction.
            let open = ground.room(net, here.at) - net.long;
            here.left = beside(ground, net, here.at, ahead, ahead.left(), open);
            here.right = beside(ground, net, here.at, ahead, ahead.right(), open);
            let pass = if ground.surface(here.at) == crate::kind::BRIDGE { on_bridge } else { pass };
            here.tight = here.left + here.right < pass;
        }
        let runs = runs(&steps, net, length);
        Way { steps, runs, rail: Vec::new() }
    }
    pub fn end(&self) -> Option<V2> {
        self.steps.last().map(|step| step.at)
    }
}

/// How far the middle can move to one side.
fn beside(ground: &Ground, net: &Net, at: V2, ahead: V2, side: V2, open: f32) -> f32 {
    let (each, most) = if net.walks { (0.5, 8) } else { (1.0, 7) };
    let free = |far: f32| {
        let p = at + side * far;
        if net.walks { ground.open(net, p) } else { ground.fits(net, p, ahead) }
    };
    for n in 1..=most {
        let far = each * n as f32;
        if far < open - net.size || free(far) {
            continue;
        }
        // Between the last free place and this one.
        let mut good = far - each;
        for part in [0.5, 0.25, 0.125] {
            let p = at + side * (good + each * part);
            let fine = ground.fits(net, p, ahead);
            if fine {
                good += each * part;
            }
        }
        return good;
    }
    each * most as f32
}

fn runs(steps: &[Step], net: &Net, length: f32) -> Vec<Run> {
    // Between two narrow pieces there has to be room to wait, else they are one.
    let join = if net.walks { 5.0 } else { length * 3.0 };
    let mut out: Vec<Run> = Vec::new();
    for (n, step) in steps.iter().enumerate() {
        if !step.tight {
            continue;
        }
        match out.last_mut() {
            Some(last) if steps[last.to].rest - step.rest <= join => last.to = n,
            _ => out.push(Run { from: n, to: n, cells: Vec::new(), rests: Vec::new(), gone: 0, held: false, since: 0.0, inside: n == 0 }),
        }
    }
    let size = CLAIM[usize::from(!net.walks)];
    let across = claims_across(net);
    let tight: Vec<(usize, usize)> = out.iter().map(|run| (run.from, run.to)).collect();
    if net.walks {
        // A step before and behind it belong to it: who comes out needs a free place to step on.
        for run in &mut out {
            let (begin, end) = (steps[run.from].rest, steps[run.to].rest);
            while run.from > 0 && steps[run.from - 1].rest - begin < 1.3 {
                run.from -= 1;
            }
            while run.to + 1 < steps.len() && end - steps[run.to + 1].rest < 1.7 {
                run.to += 1;
            }
        }
    }
    for (run, (begin, end)) in out.iter_mut().zip(tight) {
        for n in run.from..=run.to {
            // Before it they come from all sides: what counts is which way they go through it.
            let (step, dir) = (&steps[n], steps[n.clamp(begin, end)].dir);
            let whole = (step.left + step.right).min(size * 3.0);
            let parts = (whole / size).ceil().max(1.0) as i32;
            for part in 0..=parts {
                let p = step.at + step.dir.right() * (whole * part as f32 / parts as f32 - step.left.min(whole));
                let (x, z) = ((p.x - net.low.x) / size, (p.z - net.low.z) / size);
                if x < 0.0 || z < 0.0 || x as u32 >= across {
                    continue;
                }
                let cell = z as u32 * across + x as u32;
                if !run.cells.iter().rev().take(12).any(|(other, _)| *other == cell) {
                    run.cells.push((cell, dir));
                    run.rests.push(step.rest);
                }
            }
        }
    }
    out
}

/// Squares of the table of claims from west to east.
pub(crate) fn claims_across(net: &Net) -> u32 {
    (net.nx as f32 * net.size / CLAIM[usize::from(!net.walks)]).ceil() as u32 + 1
}

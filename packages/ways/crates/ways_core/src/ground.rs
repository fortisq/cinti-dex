//! The ground: what is solid, what it is made of, and for every size of mover where there is room.
//! It is a fine net of squares that know how far the next solid thing is. Things may come and go while the
//! game runs: only the squares around them are worked out again.
use crate::geo::*;
use crate::kind::*;
use crate::land::*;
use crate::poses::*;
use std::collections::{BTreeMap, VecDeque};

/// Distances above this many metres are not told apart.
pub(crate) const FAR: f32 = 6.0;
/// The edge of the ground is no wall: whoever moves stays inside with his middle, but the end of a long vehicle that
/// turns there may hang over it so far.
const OVER: f32 = 5.0;
/// Solids are listed in every bin they are this near to, so that one look finds all that matter.
const BIN: f32 = 4.0;
const BIN_REACH: f32 = 3.0;
/// Work in one step at most while something has changed; one is about a square of the ground looked at once.
const SETTLE: isize = 4_000;
/// What is larger than this many metres is worked out tile by tile.
const TILE: f32 = 20.0;
/// So many squares of a net for vehicles are worked out in one go.
const STRIP: usize = 100;
/// Squares along the longer side at most, and metres of the largest ground.
const MOST: f32 = 2_000.0;
pub(crate) const LARGEST: f32 = 4_000.0;
/// Closer than this to something solid no vehicle drives.
pub(crate) const SKIN: f32 = 0.02;
/// Metres along the side of a block, the coarse net that tells a search where to look first.
pub(crate) const BLOCK: f32 = 4.0;

/// Something solid that was put on the ground.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash, PartialOrd, Ord)]
pub struct SolidId(pub(crate) u32, pub(crate) u32);
/// An area that was laid on the ground.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub struct AreaId(u32);

struct Slot {
    body: Option<Body>,
    age: u32,
}

#[derive(Clone, Copy, PartialEq)]
enum What {
    /// This solid was put there.
    Solid(u32, u32),
    /// One was taken away.
    Gone,
    /// An area was laid or lifted.
    Area,
    /// Only this net, which is new.
    Net(usize),
}
#[derive(Clone, Copy)]
struct Change {
    field: Field,
    what: What,
    /// What of it is done: first the ground itself, then one net after the other, and of that net so many rows.
    part: usize,
    row: usize,
    /// Ground was closed there, or opened.
    closes: bool,
    opens: bool,
}

/// How far each square is from the ground a kind never enters.
struct Away {
    closed: u16,
    far: Vec<f32>,
}

/// The net of one size of mover.
pub(crate) struct Net {
    /// Half the width it plans with, and how far its round ends lie from its middle.
    pub radius: f32,
    pub long: f32,
    /// Vehicles: half the real width and length, and from the middle to a corner.
    pub half: f32,
    pub end: f32,
    pub corner: f32,
    pub circle: f32,
    pub walks: bool,
    dear: [f32; SURFACES],
    /// Surfaces it never enters, as bits.
    pub closed: u16,
    away: Option<usize>,
    wet: f32,
    /// How many squares of the ground make one of this net along its side; metres of that side.
    step: usize,
    pub size: f32,
    pub nx: usize,
    pub nz: usize,
    pub low: V2,
    /// 0 is closed; else sixteen times what a metre costs here.
    pub cost: Vec<u8>,
    /// For long ones: in which of eight directions (over half a turn) the body fits here.
    pub fit: Vec<u8>,
    /// Where it is narrow the middle of a square may be in the wall and yet there is room beside it: then the place is
    /// moved a little, and a vehicle turned a little too. Which squares have such places, and the places (for vehicles
    /// eight numbers to a square).
    moved: Vec<u64>,
    nudges: BTreeMap<u32, (V2, f32)>,
    /// For people: to which of its eight neighbours nobody gets from such a place, because a thin wall is between them.
    cuts: BTreeMap<u32, u8>,
    /// All of it has been worked out once.
    pub ready: bool,
    /// Squares with the same number are connected; 0 is closed.
    pub label: Vec<u16>,
    /// Vehicles: the same for every pose. And how that is counted.
    pub pose: Vec<u16>,
    pub land: Land,
    pub arcs: Vec<Arc>,
    /// The cheapest metre there is.
    pub least: f32,
    /// Squares along a block, blocks, and which of its eight neighbours a block is open to.
    pub per: usize,
    pub bx: usize,
    pub bz: usize,
    pub links: Vec<u8>,
    /// What a square of a block costs, about.
    pub cheap: Vec<u8>,
}

pub struct Ground {
    pub(crate) low: V2,
    pub(crate) high: V2,
    pub(crate) cell: f32,
    pub(crate) nx: usize,
    pub(crate) nz: usize,
    clear: Vec<f32>,
    floor: Vec<u8>,
    slots: Vec<Slot>,
    holes: Vec<u32>,
    bins: Vec<Vec<u32>>,
    /// Those that reach out over the edge: the end of a long vehicle does so, too, and no square knows of them there.
    over: Vec<u32>,
    bin_x: usize,
    bin_z: usize,
    areas: Vec<Option<(Body, Surface)>>,
    /// Nothing has been worked out yet: the game loads, all of it is done in one go.
    fresh: bool,
    away: Vec<Away>,
    pending: VecDeque<Change>,
    pub(crate) nets: Vec<Net>,
    /// What has changed since the last step: where, and whether it closes something.
    pub(crate) news: Vec<(Field, bool)>,
}

/// The eight steps from a square to its neighbours; number times 45 degrees is the angle.
pub(crate) const STEPS: [(i32, i32); 8] = [(0, 1), (1, 1), (1, 0), (1, -1), (0, -1), (-1, -1), (-1, 0), (-1, 1)];
pub(crate) const DIAGONAL: f32 = std::f32::consts::SQRT_2;

impl Ground {
    /// The ground between two corners. `cell` is the side of a square in metres; 0 chooses it by the size.
    pub fn new(low: V2, high: V2, cell: f32) -> Ground {
        let (low, high) = if low.finite() && high.finite() { (low, high) } else { (V2::ZERO, V2::ZERO) };
        // Larger than that no computer has the memory for: the part round the middle is left.
        let (middle, size) = (low.lerp(high, 0.5), high - low);
        let size = v2(size.x.clamp(1.0, LARGEST), size.z.clamp(1.0, LARGEST));
        let (low, high) = (middle - size * 0.5, middle + size * 0.5);
        let longest = size.x.max(size.z);
        let cell = if cell > 0.0 { cell } else { (longest / 300.0).clamp(0.25, 0.5) }.max(longest / MOST);
        let nx = (size.x / cell).ceil() as usize;
        let nz = (size.z / cell).ceil() as usize;
        let (bin_x, bin_z) = ((size.x / BIN).ceil() as usize, (size.z / BIN).ceil() as usize);
        let mut ground = Ground {
            low,
            high,
            cell,
            nx,
            nz,
            clear: vec![FAR; nx * nz],
            floor: vec![OPEN; nx * nz],
            slots: Vec::new(),
            holes: Vec::new(),
            bins: vec![Vec::new(); bin_x * bin_z],
            over: Vec::new(),
            bin_x,
            bin_z,
            areas: Vec::new(),
            fresh: true,
            away: Vec::new(),
            pending: VecDeque::new(),
            nets: Vec::new(),
            news: Vec::new(),
        };
        ground.measure(Field { low: ground.low, high: ground.high });
        ground
    }

    // -- what the game puts there -------------------------------------------------------------

    /// Puts something solid on the ground. Nobody walks through it from now on.
    pub fn add(&mut self, shape: Shape, at: V2, turn: f32) -> SolidId {
        let body = Body::new(shape, at, turn);
        let number = self.holes.pop().unwrap_or_else(|| {
            self.slots.push(Slot { body: None, age: 0 });
            self.slots.len() as u32 - 1
        });
        self.list(number, &body, true);
        let field = Field { low: body.low, high: body.high };
        let slot = &mut self.slots[number as usize];
        slot.body = Some(body);
        slot.age += 1;
        let age = slot.age;
        self.change(field, What::Solid(number, age));
        SolidId(number, age)
    }
    /// Takes it away again. True when it was there.
    pub fn remove(&mut self, id: SolidId) -> bool {
        let Some(slot) = self.slots.get_mut(id.0 as usize) else { return false };
        if slot.age != id.1 {
            return false;
        }
        let Some(body) = slot.body.take() else { return false };
        self.list(id.0, &body, false);
        self.holes.push(id.0);
        let field = Field { low: body.low, high: body.high };
        self.change(field, What::Gone);
        true
    }
    /// Notes what has to be worked out again, large things in pieces.
    fn change(&mut self, field: Field, what: What) {
        if self.fresh {
            return;
        }
        let low = v2(field.low.x.max(self.low.x - FAR), field.low.z.max(self.low.z - FAR));
        let high = v2(field.high.x.min(self.high.x + FAR), field.high.z.min(self.high.z + FAR));
        let size = high - low;
        if !(size.x >= 0.0 && size.z >= 0.0) {
            // Outside of the ground.
            return;
        }
        let (nx, nz) = ((size.x / TILE).ceil().max(1.0) as usize, (size.z / TILE).ceil().max(1.0) as usize);
        let each = v2(size.x / nx as f32, size.z / nz as f32);
        for z in 0..nz {
            for x in 0..nx {
                let low = low + v2(each.x * x as f32, each.z * z as f32);
                let (closes, opens) = (!matches!(what, What::Gone), !matches!(what, What::Solid(..)));
                self.pending.push_back(Change { field: Field { low, high: low + each }, what, part: 0, row: 0, closes, opens });
            }
        }
    }
    pub fn holds(&self, id: SolidId) -> bool {
        self.slots.get(id.0 as usize).is_some_and(|slot| slot.age == id.1 && slot.body.is_some())
    }
    pub fn body(&self, id: SolidId) -> Option<&Body> {
        self.slots.get(id.0 as usize).filter(|slot| slot.age == id.1).and_then(|slot| slot.body.as_ref())
    }
    /// All solids that lie there now.
    pub fn solids(&self) -> impl Iterator<Item = &Body> {
        self.slots.iter().filter_map(|slot| slot.body.as_ref())
    }
    /// Lays an area: water, a road, mud. What is laid later lies on top.
    pub fn lay(&mut self, surface: Surface, shape: Shape, at: V2, turn: f32) -> AreaId {
        let body = Body::new(shape, at, turn);
        self.change_area(&body);
        self.areas.push(Some((body, surface % SURFACES as u8)));
        AreaId(self.areas.len() as u32 - 1)
    }
    fn change_area(&mut self, body: &Body) {
        if let Shape::Line { points, half } = &body.shape {
            // Piece by piece: a river lies slantwise across the whole ground.
            for two in points.windows(2) {
                let piece = Body::new(Shape::Line { points: two.to_vec(), half: *half }, body.at, body.turn);
                self.change(Field { low: piece.low, high: piece.high }, What::Area);
            }
        } else {
            self.change(Field { low: body.low, high: body.high }, What::Area);
        }
    }
    pub fn lift(&mut self, id: AreaId) {
        if let Some((body, _)) = self.areas.get_mut(id.0 as usize).and_then(Option::take) {
            self.change_area(&body);
        }
    }
    pub fn areas(&self) -> impl Iterator<Item = (&Body, Surface)> {
        self.areas.iter().flatten().map(|(body, surface)| (body, *surface))
    }
    pub fn clear_all(&mut self) {
        self.slots.iter_mut().for_each(|slot| {
            slot.body = None;
            slot.age += 1;
        });
        self.holes = (0..self.slots.len() as u32).rev().collect();
        self.bins.iter_mut().for_each(Vec::clear);
        self.over.clear();
        self.areas.clear();
        self.pending.clear();
        self.fresh = true;
    }

    // -- questions ----------------------------------------------------------------------------

    pub fn surface(&self, p: V2) -> Surface {
        self.index(p).map_or(OPEN, |n| self.floor[n])
    }
    /// Its two corners.
    pub fn edge(&self) -> (V2, V2) {
        (self.low, self.high)
    }
    pub fn inside(&self, p: V2) -> bool {
        p.x >= self.low.x && p.z >= self.low.z && p.x < self.high.x && p.z < self.high.z
    }
    /// Metres to the nearest solid thing (below 0 in one) and the way out; exact up to 3 metres.
    pub fn gap(&self, p: V2) -> (f32, V2) {
        let mut best = (f32::MAX, V2::ZERO);
        if let Some(bin) = self.bin(p) {
            for number in &self.bins[bin] {
                if let Some(body) = &self.slots[*number as usize].body {
                    let found = body.push(p);
                    if found.0 < best.0 {
                        best = found;
                    }
                }
            }
        }
        best
    }
    /// Metres between a vehicle and the nearest solid thing, below 0 when it is in one; `room` when nothing is nearer.
    pub(crate) fn hull_gap(&self, hull: &Hull, room: f32) -> f32 {
        let far = (hull.wide * hull.wide + hull.long * hull.long).sqrt();
        if self.settled() && self.index(hull.at).is_some_and(|n| self.clear[n] > far + room + self.cell * 0.75) {
            return room;
        }
        let (x, z) = (
            hull.dir.x.abs() * hull.long + hull.dir.z.abs() * hull.wide + room,
            hull.dir.z.abs() * hull.long + hull.dir.x.abs() * hull.wide + room,
        );
        let mine = Field { low: hull.at - v2(x, z), high: hull.at + v2(x, z) };
        let place = |v: f32, low: f32, n: usize| ((((v - low) / BIN).max(0.0)) as usize).min(n - 1);
        let (x0, x1) = (place(mine.low.x, self.low.x, self.bin_x), place(mine.high.x, self.low.x, self.bin_x));
        let (z0, z1) = (place(mine.low.z, self.low.z, self.bin_z), place(mine.high.z, self.low.z, self.bin_z));
        let mut least = room;
        for bz in z0..=z1 {
            for bx in x0..=x1 {
                for number in &self.bins[bz * self.bin_x + bx] {
                    let Some(body) = &self.slots[*number as usize].body else { continue };
                    if !mine.meets(Field { low: body.low, high: body.high }) {
                        continue;
                    }
                    // It is listed in many bins: only the first of those counts.
                    let first = |v: f32, low: f32, n: usize, from: usize| place(v - BIN_REACH, low, n).max(from);
                    if bx == first(body.low.x, self.low.x, self.bin_x, x0) && bz == first(body.low.z, self.low.z, self.bin_z, z0) {
                        least = least.min(body.hull_gap(hull));
                    }
                }
            }
        }
        least
    }
    /// Nothing solid is nearer than `room`, exactly.
    pub(crate) fn free(&self, p: V2, room: f32) -> bool {
        if !self.over.is_empty() && self.rim(p) < 0.0 {
            let near = |number: &u32| self.slots[*number as usize].body.as_ref().is_some_and(|body| body.distance(p) < room);
            if self.over.iter().any(near) {
                return false;
            }
        }
        let clear = self.clear_at(p);
        let blur = self.cell * 0.72;
        if clear >= room + blur || room > BIN_REACH - 0.05 {
            return clear >= room;
        }
        clear >= room - blur && self.rim(p) + OVER >= room && self.away_from_all(p, room)
    }
    /// Every solid thing is at least so far from here (up to 3 metres), exactly.
    fn away_from_all(&self, p: V2, room: f32) -> bool {
        self.bin(p).is_none_or(|bin| {
            self.bins[bin].iter().filter_map(|number| self.slots[*number as usize].body.as_ref()).all(|body| {
                p.x < body.low.x - room || p.z < body.low.z - room || p.x > body.high.x + room || p.z > body.high.z + room || body.distance(p) >= room
            })
        })
    }
    /// A first look at `free`: false when it certainly is not.
    fn perhaps(&self, p: V2, room: f32) -> bool {
        self.clear_at(p) >= room - self.cell * 0.72
    }
    /// The same without the way out, and only when something is nearer than `room`.
    pub(crate) fn nearer(&self, p: V2, room: f32) -> Option<f32> {
        if let Some(n) = self.index(p) {
            if self.clear[n] > room + self.cell * 0.75 && self.settled() {
                return None;
            }
        }
        let gap = self.gap(p).0;
        (gap < room).then_some(gap)
    }
    /// Where somebody of this radius ends who wants to go straight to `to`: he slides along what is solid. For whoever
    /// the game moves by itself.
    pub fn slide(&self, from: V2, to: V2, radius: f32) -> V2 {
        let radius = radius.max(0.05);
        let parts = (from.dist(to) / (radius * 0.5)).ceil().clamp(1.0, 64.0);
        let step = (to - from) * (1.0 / parts);
        let mut at = from;
        for _ in 0..parts as usize {
            at += step;
            for _ in 0..3 {
                let (gap, out) = self.gap(at);
                if gap >= radius {
                    break;
                }
                at += out * (radius - gap);
            }
        }
        v2(
            at.x.clamp(self.low.x + radius, self.high.x - radius),
            at.z.clamp(self.low.z + radius, self.high.z - radius),
        )
    }
    /// Nothing solid between two points for something of this radius.
    pub fn sees(&self, from: V2, to: V2, radius: f32) -> bool {
        let far = from.dist(to);
        let steps = (far / (self.cell * 0.7)).ceil().max(1.0) as usize;
        (0..=steps).all(|n| self.clear_at(from.lerp(to, n as f32 / steps as f32)) > radius)
    }

    fn index(&self, p: V2) -> Option<usize> {
        let (x, z) = ((p.x - self.low.x) / self.cell, (p.z - self.low.z) / self.cell);
        (x >= 0.0 && z >= 0.0 && (x as usize) < self.nx && (z as usize) < self.nz)
            .then(|| z as usize * self.nx + x as usize)
    }
    fn bin(&self, p: V2) -> Option<usize> {
        let (x, z) = ((p.x - self.low.x) / BIN, (p.z - self.low.z) / BIN);
        (x >= 0.0 && z >= 0.0 && (x as usize) < self.bin_x && (z as usize) < self.bin_z)
            .then(|| z as usize * self.bin_x + x as usize)
    }
    fn center(&self, x: usize, z: usize) -> V2 {
        v2(self.low.x + (x as f32 + 0.5) * self.cell, self.low.z + (z as f32 + 0.5) * self.cell)
    }
    /// The same point, or the nearest one that lies on the ground.
    pub(crate) fn within(&self, p: V2) -> V2 {
        if !p.finite() {
            return self.low.lerp(self.high, 0.5);
        }
        let most = self.cell * 0.5;
        v2(p.x.clamp(self.low.x + most, self.high.x - most), p.z.clamp(self.low.z + most, self.high.z - most))
    }
    /// Metres to the edge of the ground; below 0 outside.
    pub(crate) fn rim(&self, p: V2) -> f32 {
        (p.x - self.low.x).min(self.high.x - p.x).min(p.z - self.low.z).min(self.high.z - p.z)
    }
    /// Metres to the nearest solid or to where even the end of a body may not be, between the squares too; nothing
    /// above `FAR`.
    pub(crate) fn clear_at(&self, p: V2) -> f32 {
        let rim = self.rim(p);
        if rim < 0.0 {
            let inside = v2(p.x.clamp(self.low.x, self.high.x), p.z.clamp(self.low.z, self.high.z));
            return self.clear_at(inside).min(rim + OVER);
        }
        blend(&self.clear, self.nx, self.nz, (p.x - self.low.x) / self.cell - 0.5, (p.z - self.low.z) / self.cell - 0.5)
    }
    fn away_at(&self, away: usize, p: V2) -> f32 {
        let p = v2(p.x.clamp(self.low.x, self.high.x), p.z.clamp(self.low.z, self.high.z));
        blend(&self.away[away].far, self.nx, self.nz, (p.x - self.low.x) / self.cell - 0.5, (p.z - self.low.z) / self.cell - 0.5)
    }

    fn list(&mut self, number: u32, body: &Body, on: bool) {
        if !on {
            self.over.retain(|other| *other != number);
        } else if body.low.x < self.low.x || body.low.z < self.low.z || body.high.x > self.high.x || body.high.z > self.high.z {
            self.over.push(number);
        }
        let from = (body.low - self.low - v2(BIN_REACH, BIN_REACH)) * (1.0 / BIN);
        let to = (body.high - self.low + v2(BIN_REACH, BIN_REACH)) * (1.0 / BIN);
        if to.x < 0.0 || to.z < 0.0 {
            return;
        }
        for z in from.z.max(0.0) as usize..=(to.z as usize).min(self.bin_z.saturating_sub(1)) {
            for x in from.x.max(0.0) as usize..=(to.x as usize).min(self.bin_x.saturating_sub(1)) {
                let bin = &mut self.bins[z * self.bin_x + x];
                if on {
                    bin.push(number);
                } else {
                    bin.retain(|other| *other != number);
                }
            }
        }
    }

    // -- working out what has changed ---------------------------------------------------------

    /// True when every change has been worked out.
    pub(crate) fn settled(&self) -> bool {
        self.pending.is_empty() && !self.fresh
    }
    /// Works out everything there is at once: while the game loads.
    pub(crate) fn settle_all(&mut self) {
        while !self.settled() {
            self.settle();
        }
    }

    /// Works out what has changed since the last call: all of it at once before the first step and after a new map,
    /// later a small amount of work in every step.
    pub(crate) fn settle(&mut self) {
        if self.fresh {
            self.rebuild();
            return;
        }
        // Many at once: more in each step, so that it does not take long either.
        let mut left = SETTLE + (self.pending.len() as isize * SETTLE / 60).min(SETTLE);
        while left > 0 {
            // First the ground itself wherever something has changed, then one kind after the other.
            if let Some(place) = self.pending.iter().position(|change| change.part == 0 && !matches!(change.what, What::Net(_))) {
                left -= self.ground_part(place);
                continue;
            }
            let Some(change) = self.pending.front_mut() else { break };
            let (part, row) = (change.part, change.row);
            change.part += 1;
            let change = *change;
            if let What::Net(number) = change.what {
                let last = !self.pending.iter().skip(1).any(|other| other.what == change.what);
                let (work, rows) = self.net_part(number, change.field, last, Some(row), true);
                left -= work;
                if let Some(rows) = rows {
                    self.pending[0].row = rows;
                    continue;
                }
                self.pending.pop_front();
                if last {
                    self.nets[number].ready = true;
                    self.nets[number].count_anew();
                }
            } else if part <= self.nets.len() {
                if self.nets[part - 1].ready {
                    let (work, rows) = self.net_part(part - 1, change.field.wider(FAR), change.opens, Some(row), false);
                    left -= work;
                    self.pending[0].row = rows.unwrap_or(0);
                    if rows.is_some() {
                        self.pending[0].part = part;
                    }
                }
            } else {
                if change.closes {
                    self.news.push((change.field, true));
                }
                if change.opens {
                    self.news.push((change.field, false));
                }
                self.pending.pop_front();
            }
        }
    }
    /// The ground itself where this change in the row is. Gives back how much work that was.
    fn ground_part(&mut self, place: usize) -> isize {
        let change = self.pending[place];
        let field = change.field.wider(FAR);
        let squares = self.squares(field) as isize;
        let work = match change.what {
            What::Gone => {
                self.measure(field);
                squares
            }
            What::Solid(slot, age) => {
                let slot = &self.slots[slot as usize];
                if slot.age == age {
                    if let Some(body) = slot.body.clone() {
                        self.stamp(&body, field);
                    }
                }
                squares / 2
            }
            What::Area => {
                self.paint(change.field);
                for number in 0..self.away.len() {
                    self.spread(number, field);
                }
                squares * (1 + 2 * self.away.len() as isize)
            }
            What::Net(_) => 0,
        };
        self.pending[place].part = 1;
        // What moves goes here and comes there: nearly the same place is worked out once for each kind and not twice.
        let area = |field: Field| {
            let size = field.wider(FAR + 3.0).high - field.wider(FAR + 3.0).low;
            size.x * size.z
        };
        let waits = |other: &Change| other.part == 1 && other.row == 0 && !matches!(other.what, What::Net(_));
        let both = |other: &Change| Field {
            low: v2(other.field.low.x.min(change.field.low.x), other.field.low.z.min(change.field.low.z)),
            high: v2(other.field.high.x.max(change.field.high.x), other.field.high.z.max(change.field.high.z)),
        };
        let near = |other: &Change| {
            let both = both(other);
            let size = both.high - both.low;
            waits(other) && size.x.max(size.z) < TILE * 1.5 && area(both) < (area(other.field) + area(change.field)) * 0.75
        };
        if let Some(other) = self.pending.iter_mut().take(place).find(|other| near(other)) {
            other.field = both(other);
            other.closes |= change.closes;
            other.opens |= change.opens;
            self.pending.remove(place);
        }
        work + 40
    }

    fn rebuild(&mut self) {
        self.pending.clear();
        self.fresh = false;
        let all = Field { low: self.low, high: self.high };
        self.paint(all);
        for number in 0..self.away.len() {
            self.spread(number, all);
        }
        self.measure(all);
        self.news.push((all, true));
        self.news.push((all, false));
        for number in 0..self.nets.len() {
            self.net_part(number, all, true, None, true);
            self.nets[number].ready = true;
            self.nets[number].count_anew();
        }
    }

    /// The squares a part of the ground touches: from and to, the last one not included.
    fn span(&self, field: Field) -> (usize, usize, usize, usize) {
        let place = |v: f32, n: usize| (v.max(0.0) as usize).min(n);
        let (low, high) = ((field.low - self.low) * (1.0 / self.cell), (field.high - self.low) * (1.0 / self.cell));
        (place(low.x, self.nx), place(high.x + 1.0, self.nx), place(low.z, self.nz), place(high.z + 1.0, self.nz))
    }
    fn squares(&self, field: Field) -> usize {
        let (x0, x1, z0, z1) = self.span(field);
        x1.saturating_sub(x0) * z1.saturating_sub(z0)
    }
    fn stamp(&mut self, body: &Body, field: Field) {
        // What lies farther away than that is not told apart.
        let near = Field { low: body.low, high: body.high }.wider(FAR);
        if !near.meets(field) {
            return;
        }
        let both = Field {
            low: v2(near.low.x.max(field.low.x), near.low.z.max(field.low.z)),
            high: v2(near.high.x.min(field.high.x), near.high.z.min(field.high.z)),
        };
        let (x0, x1, z0, z1) = self.span(both);
        for z in z0..z1 {
            for x in x0..x1 {
                let far = body.distance(self.center(x, z));
                let clear = &mut self.clear[z * self.nx + x];
                if far < *clear {
                    *clear = far;
                }
            }
        }
    }
    /// Measures a part of the ground from nothing.
    fn measure(&mut self, field: Field) {
        let (x0, x1, z0, z1) = self.span(field);
        for z in z0..z1 {
            for x in x0..x1 {
                let p = self.center(x, z);
                self.clear[z * self.nx + x] = (self.rim(p) + OVER).min(FAR);
            }
        }
        for number in 0..self.slots.len() {
            let Some(body) = &self.slots[number].body else { continue };
            if (Field { low: body.low, high: body.high }).wider(FAR).meets(field) {
                let body = body.clone();
                self.stamp(&body, field);
            }
        }
    }
    /// Paints all areas onto a part of the ground, the later ones on top.
    fn paint(&mut self, whole: Field) {
        let (x0, x1, z0, z1) = self.span(whole);
        for z in z0..z1 {
            self.floor[z * self.nx + x0..z * self.nx + x1].fill(OPEN);
        }
        let areas = std::mem::take(&mut self.areas);
        for (body, surface) in areas.iter().flatten() {
            if !(Field { low: body.low, high: body.high }).meets(whole) {
                continue;
            }
            let mut parts = vec![(body.clone(), Field { low: body.low, high: body.high })];
            if let Shape::Line { points, half } = &body.shape {
                // Piece by piece: a long river would else be measured everywhere.
                parts = points
                    .windows(2)
                    .map(|two| {
                        let piece = Body::new(Shape::Line { points: two.to_vec(), half: *half }, body.at, body.turn);
                        let field = Field { low: piece.low, high: piece.high };
                        (piece, field)
                    })
                    .collect();
            }
            for (part, field) in parts.into_iter().filter(|(_, field)| field.meets(whole)) {
                let (px0, px1, pz0, pz1) = self.span(field);
                for z in pz0.max(z0)..pz1.min(z1) {
                    for x in px0.max(x0)..px1.min(x1) {
                        if part.distance(self.center(x, z)) <= 0.0 {
                            self.floor[z * self.nx + x] = *surface;
                        }
                    }
                }
            }
        }
        self.areas = areas;
    }
    /// For every square of a part of the ground the metres to the nearest one with a closed surface (two sweeps).
    fn spread(&mut self, number: usize, field: Field) {
        const NONE: (i32, i32) = (10_000, 10_000);
        let closed = self.away[number].closed;
        // What matters for it may lie outside of it.
        let (x0, x1, z0, z1) = self.span(field.wider(FAR));
        if x1 <= x0 || z1 <= z0 {
            return;
        }
        let (nx, nz) = ((x1 - x0) as i32, (z1 - z0) as i32);
        let mut any = false;
        let mut to: Vec<(i32, i32)> = Vec::with_capacity((nx * nz) as usize);
        for z in z0..z1 {
            for surface in &self.floor[z * self.nx + x0..z * self.nx + x1] {
                let shut = closed >> surface & 1 == 1;
                any |= shut;
                to.push(if shut { (0, 0) } else { NONE });
            }
        }
        let (ax0, ax1, az0, az1) = self.span(field);
        if !any {
            for z in az0..az1 {
                self.away[number].far[z * self.nx + ax0..z * self.nx + ax1].fill(FAR);
            }
            return;
        }
        let far = |v: (i32, i32)| v.0 * v.0 + v.1 * v.1;
        let try_from = |to: &mut Vec<(i32, i32)>, x: i32, z: i32, dx: i32, dz: i32| {
            let (ox, oz) = (x + dx, z + dz);
            if ox < 0 || oz < 0 || ox >= nx || oz >= nz {
                return;
            }
            let other = to[(oz * nx + ox) as usize];
            let new = (other.0 + dx, other.1 + dz);
            let here = &mut to[(z * nx + x) as usize];
            if far(new) < far(*here) {
                *here = new;
            }
        };
        for z in 0..nz {
            for x in 0..nx {
                for (dx, dz) in [(-1, 0), (0, -1), (-1, -1), (1, -1)] {
                    try_from(&mut to, x, z, dx, dz);
                }
            }
            for x in (0..nx).rev() {
                try_from(&mut to, x, z, 1, 0);
            }
        }
        for z in (0..nz).rev() {
            for x in (0..nx).rev() {
                for (dx, dz) in [(1, 0), (0, 1), (1, 1), (-1, 1)] {
                    try_from(&mut to, x, z, dx, dz);
                }
            }
            for x in 0..nx {
                try_from(&mut to, x, z, -1, 0);
            }
        }
        // To the border of that square, not to its middle.
        for z in az0..az1 {
            for x in ax0..ax1 {
                let v = to[(z - z0) * nx as usize + (x - x0)];
                self.away[number].far[z * self.nx + x] = ((far(v) as f32).sqrt() * self.cell - self.cell * 0.5).min(FAR);
            }
        }
    }

    // -- the nets -------------------------------------------------------------------------------

    /// The net for this kind; kinds of the same size and taste share one.
    pub(crate) fn net_for(&mut self, kind: &Kind) -> usize {
        // People squeeze through a door sideways, vehicles want a hand's breadth on both sides.
        let radius = if kind.walks { (kind.half() * 0.84).max(0.1) } else { kind.half() + 0.15 };
        let radius = (radius * 20.0).round() / 20.0;
        let long = (kind.long() * 10.0).round() / 10.0;
        let circle = (kind.circle * 2.0).round() / 2.0;
        let closed = kind.closed();
        if let Some(found) = self.nets.iter().position(|net| {
            net.walks == kind.walks
                && net.radius == radius
                && net.long == long
                && net.circle == circle
                && net.closed == closed
                && net.dear == kind.dear
        }) {
            return found;
        }
        let all = Field { low: self.low, high: self.high };
        let away = (closed != 0).then(|| {
            self.away.iter().position(|away| away.closed == closed).unwrap_or_else(|| {
                self.away.push(Away { closed, far: vec![FAR; self.nx * self.nz] });
                let number = self.away.len() - 1;
                if !self.fresh {
                    self.spread(number, all);
                }
                number
            })
        });
        let step = if kind.walks || self.cell > 0.8 { 1 } else { (1.0 / self.cell).round().max(1.0) as usize };
        let size = self.cell * step as f32;
        let (nx, nz) = (self.nx.div_ceil(step), self.nz.div_ceil(step));
        let per = (BLOCK / size).round().max(1.0) as usize;
        let (bx, bz) = (nx.div_ceil(per), nz.div_ceil(per));
        self.nets.push(Net {
            radius,
            long,
            half: kind.half(),
            end: kind.end(),
            corner: kind.corner(),
            circle,
            walks: kind.walks,
            dear: kind.dear,
            closed,
            away,
            // The wheels have to stand on firm ground, the sides may hang over.
            wet: if kind.walks { radius * 0.4 } else { kind.half() * 0.8 },
            step,
            size,
            nx,
            nz,
            low: self.low,
            cost: vec![0; nx * nz],
            fit: if kind.walks { Vec::new() } else { vec![0; nx * nz] },
            moved: vec![0; (nx * nz).div_ceil(64)],
            nudges: BTreeMap::new(),
            cuts: BTreeMap::new(),
            ready: false,
            label: vec![0; nx * nz],
            pose: Vec::new(),
            land: Land::default(),
            arcs: Vec::new(),
            least: kind.dear.iter().copied().fold(f32::MAX, f32::min).min(1.0),
            per,
            bx,
            bz,
            links: vec![0; bx * bz],
            cheap: vec![0; bx * bz],
        });
        let number = self.nets.len() - 1;
        self.nets[number].arcs = arcs(&self.nets[number]);
        // While the game loads it is worked out with everything else, later in pieces.
        self.change(all, What::Net(number));
        number
    }

    /// Room at one point for one net: how far the body's edge is from anything closed. Between the squares it is
    /// only about right.
    pub(crate) fn room(&self, net: &Net, p: V2) -> f32 {
        let solid = self.clear_at(p) - net.radius;
        match net.away {
            Some(away) => solid.min(self.away_at(away, p) - net.wet),
            None => solid,
        }
    }
    /// The middle of the body may be here, exactly.
    pub(crate) fn stands(&self, net: &Net, p: V2, radius: f32) -> bool {
        self.free(p, radius) && net.away.is_none_or(|away| self.away_at(away, p) >= net.wet)
    }
    /// The same by the square: quick, and exact where the net has moved the place in it.
    pub(crate) fn open(&self, net: &Net, p: V2) -> bool {
        net.index(p).is_some_and(|n| net.cost[n] != 0 && (!net.walks || !net.is_moved(n) || self.stands(net, p, net.radius)))
    }
    /// The four corners stick out of the round ends of a vehicle.
    fn corner_free(&self, net: &Net, p: V2, dir: V2, side: f32) -> bool {
        let small = net.half * 0.3;
        let (l, w) = (dir * ((net.end + 0.08 - small) * side), dir.right() * (net.radius - 0.05 - small));
        self.free(p + l + w, small) && self.free(p + l - w, small)
    }
    /// The body fits here when it looks this way.
    pub(crate) fn fits(&self, net: &Net, p: V2, dir: V2) -> bool {
        if net.walks {
            return self.stands(net, p, net.radius);
        }
        let parts = (net.long / (net.radius * 0.6).max(0.2)).ceil().max(1.0) as i32;
        // Most of the time a glance tells that it does not.
        (-1..=1).all(|n| self.perhaps(p + dir * (net.long * n as f32), net.radius)) && (-parts..=parts).all(|n| self.stands(net, p + dir * (net.long * n as f32 / parts as f32), net.radius))
            && self.corner_free(net, p, dir, 1.0)
            && self.corner_free(net, p, dir, -1.0)
    }
    /// The way straight ahead is free for a long body that looks along it.
    pub(crate) fn lane_free(&self, net: &Net, from: V2, to: V2) -> bool {
        self.lane(net, from, to, net.radius)
    }
    fn lane(&self, net: &Net, from: V2, to: V2, radius: f32) -> bool {
        let way = to - from;
        let far = way.len();
        if far < 0.01 {
            return true;
        }
        let dir = way * (1.0 / far);
        let whole = far + net.long * 2.0;
        let steps = (whole / 0.5).ceil() as i32;
        let start = from - dir * net.long;
        (0..=steps).all(|n| self.stands(net, start + dir * (whole * n as f32 / steps as f32), radius))
            && self.corner_free(net, to, dir, 1.0)
            && self.corner_free(net, from, dir, -1.0)
    }
    /// Through a narrow place straight on: so far one can come to it from behind and drive on before it, at most.
    pub(crate) fn lane_through(&self, net: &Net, at: V2, dir: V2) -> (f32, f32) {
        let reach = |sign: f32| {
            let whole = net.end * 2.0 + 4.0;
            [1.0, 0.8, 0.65, 0.5].iter().map(|share| whole * share)
                .find(|far| self.lane(net, at, at + dir * (sign * far), net.half + 0.05))
                .unwrap_or(0.0)
        };
        (reach(-1.0), reach(1.0))
    }

    /// The middle of this square is in a wall or too near to it, and yet somebody on foot gets through beside it: there.
    /// `mouth`: it leads to such a place, however much room there is on its other side.
    fn squeeze_feet(&self, net: &Net, p: V2, mouth: bool) -> Option<V2> {
        let half = net.size * 0.5;
        let inside = |q: V2| v2(q.x.clamp(p.x - half, p.x + half), q.z.clamp(p.z - half, p.z + half));
        let mut q = p;
        for _ in 0..6 {
            let (gap, out) = self.gap(q);
            if gap >= net.radius {
                break;
            }
            q = inside(q + out * (net.radius + 0.01 - gap));
        }
        let (gap, out) = self.gap(q);
        // Is there more room a square further on, the net has a place there.
        if gap < net.radius || !mouth && [0.5, 0.75, 1.0, 1.5].iter().all(|far| self.gap(q + out * (net.size * far)).0 >= net.radius) {
            return None;
        }
        // In the middle between the two sides.
        let (mut best, mut most) = (q, gap);
        for part in 1..=4 {
            let there = inside(q + out * (net.size * 0.25 * part as f32));
            let gap = self.gap(there).0;
            if gap > most {
                (best, most) = (there, gap);
            }
        }
        self.stands(net, best, net.radius).then_some(best)
    }

    /// Two places may lie on two sides of a wire or of a gap that is too narrow: from the one to the other nobody gets.
    fn cut(&self, net: &mut Net, n: usize) {
        let from = net.spot(n);
        let mut cuts = 0u8;
        for (number, step) in STEPS.iter().enumerate() {
            if let Some(other) = net.beside(n, *step).filter(|other| net.cost[*other] != 0) {
                let to = net.spot(other);
                if (1..4).any(|part| self.gap(from.lerp(to, part as f32 * 0.25)).0 < (net.radius * 0.95).max(0.15)) {
                    cuts |= 1 << number;
                }
            }
        }
        if cuts == 0 {
            net.cuts.remove(&(n as u32));
        } else {
            net.cuts.insert(n as u32, cuts);
        }
    }

    /// The body does not fit here when it looks this way, but a little beside and turned a little it does, and it is so
    /// narrow that the squares beside it are no help: where, and how much it is turned.
    /// `like`: it leads to such a place, where the body is turned by so much; then it may be wide here.
    fn squeeze(&self, net: &Net, p: V2, dir: V2, like: Option<f32>) -> Option<(V2, f32)> {
        const FINE: f32 = 0.15;
        const WIDE: i32 = 10;
        let radius = net.half + 0.06;
        let side = dir.right();
        let parts = (net.long / 0.6).ceil().max(1.0) as i32;
        // Round pieces along its middle, and one more before and behind them: its corners.
        let small = net.half * 0.3;
        let along = |part: i32| if part.abs() > parts { (net.end + 0.05 - small) * part.signum() as f32 } else { net.long * part as f32 / parts as f32 };
        let may = |part: i32, beside: f32, radius: f32| {
            let q = p + dir * along(part) + side * beside;
            if part.abs() > parts {
                let w = side * (radius - small);
                self.free(q + w, small) && self.free(q - w, small)
            } else {
                self.stands(net, q, radius)
            }
        };
        let free = |part: i32, beside: i32| may(part, beside as f32 * FINE, radius);
        // So many steps further to the side it is free for certain, as much room as there is.
        let sure = |part: i32, beside: i32| {
            let q = p + dir * along(part) + side * (beside as f32 * FINE);
            let room = if part.abs() > parts {
                let w = side * (radius - small);
                self.clear_at(q + w).min(self.clear_at(q - w)) - small
            } else {
                self.room(net, q) + net.radius - radius
            };
            ((room - self.cell * 0.75) / FINE).max(0.0) as i32
        };
        // The last free step in this direction; one more than there are when nothing is in the way.
        let last = |part: i32, near: i32, way: i32| {
            let mut at = near;
            loop {
                at += way * sure(part, at);
                if at * way >= WIDE {
                    return way * (WIDE + 1);
                }
                if !free(part, at + way) {
                    return at;
                }
                at += way;
            }
        };
        // Between what it may lie to the side at each of these points.
        let span = |part: i32| -> Option<(i32, i32)> {
            let near = (0..=5).flat_map(|n| [n, -n]).find(|n| free(part, *n))?;
            Some((last(part, near, -1), last(part, near, 1)))
        };
        // Too deep in something for a few steps to the side to help.
        let deep = |part: i32| {
            let need = if part.abs() > parts { small } else { radius };
            self.clear_at(p + dir * along(part)) < need - 5.0 * FINE - self.cell * 0.75
        };
        if (-parts - 1..=parts + 1).any(deep) {
            return None;
        }
        let shut: Vec<i32> = (-parts - 1..=parts + 1).filter(|part| !may(*part, 0.0, net.radius)).collect();
        let (mut low, mut high) = (-WIDE - 1, WIDE + 1);
        for part in &shut {
            let (l, h) = span(*part)?;
            (low, high) = (low.max(l), high.min(h));
        }
        if like.is_none() && (low == -WIDE - 1 || high == WIDE + 1 || (high - low) as f32 * FINE > net.size) {
            return None;
        }
        let mut spans = Vec::with_capacity(2 * parts as usize + 3);
        for part in -parts - 1..=parts + 1 {
            let (l, h) = span(part)?;
            spans.push((along(part), l as f32 * FINE, h as f32 * FINE));
        }
        // A straight line through all of them, turned by at most half the way to the next direction.
        let mut lines: Vec<(f32, f32, f32)> = Vec::new();
        for turn in -4..=4 {
            let turn = turn as f32 * std::f32::consts::PI / 32.0;
            let lean = -turn.tan();
            let low = spans.iter().map(|(t, low, _)| low - t * lean).fold(f32::MIN, f32::max);
            let high = spans.iter().map(|(t, _, high)| high - t * lean).fold(f32::MAX, f32::min);
            if high >= low - 0.02 {
                let beside = ((low + high) * 0.5).clamp(-net.size * 0.6, net.size * 0.6);
                // Where it is wide it stays as near to the middle of the square as it can.
                let beside = if high - low > net.size { 0.0f32.clamp(low + 0.1, high - 0.1) } else { beside };
                lines.push(((high - low).min(0.3) - (turn - like.unwrap_or(0.0)).abs() * 0.4, turn, beside));
            }
        }
        lines.sort_by(|a, b| b.0.total_cmp(&a.0));
        lines.iter().take(4).find_map(|(_, turn, beside)| {
            let at = p + side * *beside;
            let hull = Hull { at, dir: dir.turned(*turn), wide: net.half, long: net.end };
            (self.hull_gap(&hull, 0.3) >= 0.04 && self.rim(at) >= net.radius).then_some((at, *turn))
        })
    }

    /// Squares in which the middle between two solids lies that are so near to each other that a vehicle of this net just gets
    /// through: only there is it worth looking closely. One further round each of them counts too.
    fn ridges(&self, net: &Net, x: std::ops::Range<usize>, z: std::ops::Range<usize>) -> Ridges {
        let more = (net.end / net.size).ceil() as usize + 2;
        let (x0, x1) = (x.start.saturating_sub(more), (x.end + more).min(net.nx));
        let (z0, z1) = (z.start.saturating_sub(more), (z.end + more).min(net.nz));
        let mut found = Ridges { low: (x0 as i32, z0 as i32), nx: x1.saturating_sub(x0) as i32, nz: z1.saturating_sub(z0) as i32, on: Vec::new() };
        found.on.resize((found.nx * found.nz) as usize, false);
        let far = (1.0 / self.cell).round().max(1.0) as usize;
        let metres = far as f32 * self.cell;
        let room = |n: usize| {
            let solid = self.clear[n] - net.radius;
            net.away.map_or(solid, |away| solid.min(self.away[away].far[n] - net.wet))
        };
        for z in (z0 * net.step).max(far)..(z1 * net.step).min(self.nz.saturating_sub(far)) {
            for x in (x0 * net.step).max(far)..(x1 * net.step).min(self.nx.saturating_sub(far)) {
                let n = z * self.nx + x;
                let here = room(n);
                if !(-0.2..0.75).contains(&here) {
                    continue;
                }
                // Less room on both sides: that is never so beside one straight wall or one corner.
                let between = [(1, 1.0f32), (self.nx, 1.0), (self.nx + 1, DIAGONAL), (self.nx - 1, DIAGONAL)].iter().any(|(step, long)| {
                    let less = here - 0.25 * metres * long;
                    room(n - far * step) < less && room(n + far * step) < less
                });
                if between {
                    let (x, z) = ((x / net.step) as i32 - found.low.0, (z / net.step) as i32 - found.low.1);
                    for z in (z - 1).max(0)..(z + 2).min(found.nz) {
                        for x in (x - 1).max(0)..(x + 2).min(found.nx) {
                            found.on[(z * found.nx + x) as usize] = true;
                        }
                    }
                }
            }
        }
        found
    }

    /// Works out a part of a net again: all of it, or some rows from this one on when it is a net for vehicles. `first`: there
    /// was nothing before. Gives back how much work that was, and the row to go on with if there are more.
    fn net_part(&mut self, number: usize, field: Field, opens: bool, row: Option<usize>, first: bool) -> (isize, Option<usize>) {
        let mut net = std::mem::replace(&mut self.nets[number], Net::none());
        let more = if first && !net.walks { 0.0 } else { net.end + net.size };
        let field = field.wider(more);
        let place = |v: f32, n: usize| (v.max(0.0) as usize).min(n);
        let (low, high) = ((field.low - self.low) * (1.0 / net.size), (field.high - self.low) * (1.0 / net.size));
        let (x0, x1) = (place(low.x, net.nx), place(high.x + 1.0, net.nx));
        let (all0, all1) = (place(low.z, net.nz), place(high.z + 1.0, net.nz));
        let (z0, z1) = match row.filter(|_| !net.walks) {
            Some(row) => (all0 + row, (all0 + row + (STRIP / (x1.max(x0 + 1) - x0)).max(1)).min(all1)),
            None => (all0, all1),
        };
        // From here on a wall is no nearer than one likes.
        let comfort = if net.walks { 0.7 } else { 0.8 + net.long * 0.5 };
        let dislike = if net.walks { 1.0 } else { 1.4 };
        // People on a coarse net: a wall between two squares closes both of them.
        let least = if net.walks { net.radius.max(net.size * 0.5) } else { net.radius };
        let mut work = 0;
        // Narrow places that were found: what leads to them comes after.
        let mut mouths: Vec<(usize, usize, f32, u8)> = Vec::new();
        let price = |dear: f32, room: f32| {
            let tight = (1.0 - room.max(0.0) / comfort).max(0.0);
            (16.0 * dear * (1.0 + dislike * tight * tight)).round().clamp(1.0, 255.0) as u8
        };
        let ridges = if net.walks { Ridges::default() } else { self.ridges(&net, x0..x1, z0..z1) };
        // The middle line of the body crosses one of them.
        let end = net.end / net.size;
        let narrow = |x: usize, z: usize, dir: V2| {
            let parts = end.ceil();
            (-parts as i32..=parts as i32).any(|part| {
                let far = end * part as f32 / parts;
                ridges.on((x as f32 + 0.5 + dir.x * far) as i32, (z as f32 + 0.5 + dir.z * far) as i32)
            })
        };
        for z in z0..z1 {
            for x in x0..x1 {
                let n = z * net.nx + x;
                net.settle_here(n);
                let p = net.center(x, z);
                let room = if net.step == 1 {
                    let solid = self.clear[z * self.nx + x] - net.radius;
                    net.away.map_or(solid, |away| solid.min(self.away[away].far[z * self.nx + x] - net.wet))
                } else {
                    self.room(&net, p)
                };
                work += 1;
                let floor = self.index(p).map_or(OPEN, |n| self.floor[n]);
                let dear = net.dear[floor as usize];
                net.cost[n] = 0;
                if !net.walks {
                    net.fit[n] = 0;
                }
                if !dear.is_finite() || self.rim(p) < net.radius {
                    continue;
                }
                if net.walks {
                    if room >= least - net.radius {
                        net.cost[n] = price(dear, room);
                    } else if room > -net.size * 0.75 {
                        work += 4;
                        if let Some(at) = self.squeeze_feet(&net, p, false) {
                            net.nudge(n, 0, at, 0.0);
                            net.cost[n] = price(dear, 0.0);
                            mouths.push((n, 0, 0.0, 0));
                        }
                    }
                    continue;
                }
                if room > net.corner - net.radius + 0.1 {
                    net.fit[n] = 0xFF;
                    net.cost[n] = price(dear, room);
                    continue;
                }
                if room < -1.0 {
                    continue;
                }
                work += 40;
                let mut fit = 0u8;
                for turn in 0..8 {
                    let dir = V2::from_angle(turn as f32 * std::f32::consts::PI / 8.0);
                    if self.fits(&net, p, dir) {
                        fit |= 1 << turn;
                    } else if turn % 2 == 0 && narrow(x, z, dir) {
                        if let Some((at, by)) = self.squeeze(&net, p, dir, None) {
                            net.nudge(n, turn, at, by);
                            fit |= 1 << turn;
                            mouths.push((n, turn, by, 0));
                        }
                    }
                }
                net.fit[n] = fit;
                if fit != 0 {
                    net.cost[n] = price(dear, room);
                }
            }
        }
        // Those a little outside of this part count too: what leads to them may lie in it.
        if x1 > x0 && z1 > z0 && !net.nudges.is_empty() {
            for z in z0.saturating_sub(4)..(z1 + 4).min(net.nz) {
                for x in x0.saturating_sub(4)..(x1 + 4).min(net.nx) {
                    let n = z * net.nx + x;
                    if (z0..z1).contains(&z) && (x0..x1).contains(&x) || !net.is_moved(n) {
                        continue;
                    }
                    for turn in 0..if net.walks { 1 } else { 8 } {
                        if let Some((_, by)) = net.nudges.get(&net.key(n, turn)) {
                            mouths.push((n, turn, *by, 0));
                        }
                    }
                }
            }
        }
        if net.walks && x1 > x0 && z1 > z0 {
            // Two open squares that only touch at a corner, both squares beside it closed: one of them has room for a step.
            for z in z0..z1 {
                for x in x0..x1 {
                    let n = z * net.nx + x;
                    if net.cost[n] != 0 {
                        continue;
                    }
                    let open = |dx: i32, dz: i32| net.beside(n, (dx, dz)).is_some_and(|other| net.cost[other] != 0);
                    let sides = [(1, 0), (0, 1), (-1, 0), (0, -1)];
                    let corner = (0..4).any(|k| {
                        let (a, b) = (sides[k], sides[(k + 1) % 4]);
                        open(a.0, a.1) && open(b.0, b.1) && !open(a.0 + b.0, a.1 + b.1)
                    });
                    let p = net.middle(n);
                    let dear = net.dear[self.index(p).map_or(OPEN, |n| self.floor[n]) as usize];
                    if !corner || !dear.is_finite() || self.rim(p) < net.radius {
                        continue;
                    }
                    work += 4;
                    if let Some(at) = self.squeeze_feet(&net, p, true) {
                        net.nudge(n, 0, at, 0.0);
                        net.cost[n] = price(dear, 0.0);
                    }
                }
            }
        }
        while let Some((from, turn, by, far)) = mouths.pop() {
            if far >= 3 {
                continue;
            }
            // The squares before and behind it, and the same place seen from the next direction.
            let quarter = std::f32::consts::FRAC_PI_4;
            let along = STEPS[turn / 2];
            let beside: &[((i32, i32), i32)] = if net.walks {
                &[((0, 1), 0), ((1, 0), 0), ((0, -1), 0), ((-1, 0), 0)]
            } else {
                &[(along, 0), ((-along.0, -along.1), 0), ((0, 0), 1), ((0, 0), -1)]
            };
            for (step, other) in beside {
                let Some(n) = net.beside(from, *step) else { continue };
                let (x, z) = net.place_of(n);
                let (x, z) = (x as usize, z as usize);
                if x + 4 < x0 || x >= x1 + 4 || z + 4 < z0 || z >= z1 + 4 {
                    continue;
                }
                let p = net.middle(n);
                let floor = self.index(p).map_or(OPEN, |n| self.floor[n]);
                let dear = net.dear[floor as usize];
                if !dear.is_finite() || self.rim(p) < net.radius {
                    continue;
                }
                work += 20;
                if net.walks {
                    if net.cost[n] == 0 {
                        if let Some(at) = self.squeeze_feet(&net, p, true) {
                            net.nudge(n, 0, at, 0.0);
                            net.cost[n] = price(dear, 0.0);
                            mouths.push((n, 0, 0.0, far + 2));
                        }
                    }
                    continue;
                }
                let turn = (turn as i32 + other * 2).rem_euclid(8) as usize;
                let like = by - *other as f32 * quarter;
                if net.fit[n] >> turn & 1 == 1 || like.abs() > 0.45 {
                    continue;
                }
                let dir = V2::from_angle(turn as f32 * std::f32::consts::PI / 8.0);
                if let Some((at, by)) = self.squeeze(&net, p, dir, Some(like)) {
                    net.nudge(n, turn, at, by);
                    net.fit[n] |= 1 << turn;
                    if net.cost[n] == 0 {
                        net.cost[n] = price(dear, 0.0);
                    }
                    mouths.push((n, turn, by, far + 1));
                }
            }
        }
        if net.walks && x1 > x0 && z1 > z0 && !net.nudges.is_empty() {
            for z in z0.saturating_sub(1)..(z1 + 1).min(net.nz) {
                for x in x0.saturating_sub(1)..(x1 + 1).min(net.nx) {
                    let n = z * net.nx + x;
                    if net.is_moved(n) {
                        work += 4;
                        self.cut(&mut net, n);
                    }
                }
            }
        }
        if z1 < all1 {
            self.nets[number] = net;
            return (work, Some(z1 - all0));
        }
        let z0 = all0;
        // The blocks these squares belong to, and their neighbours to the west and north.
        if x1 > x0 && z1 > z0 {
            let block = |v: usize| v / net.per;
            let (bx0, bz0) = (block(x0).saturating_sub(1), block(z0).saturating_sub(1));
            let (bx1, bz1) = (block(x1 - 1), block(z1 - 1) + 1);
            for bz in bz0..=bz1.min(net.bz - 1) {
                for bx in bx0..=bx1.min(net.bx - 1) {
                    net.link(bx, bz);
                }
            }
            if opens {
                net.opened(x0..x1, z0..z1);
            } else {
                net.closed();
            }
        }
        self.nets[number] = net;
        (work, None)
    }
}

/// Between four squares. Outside of the ground nothing is free.
/// The squares of a part of a net in which `ridges` were found.
#[derive(Default)]
struct Ridges {
    low: (i32, i32),
    nx: i32,
    nz: i32,
    on: Vec<bool>,
}
impl Ridges {
    fn on(&self, x: i32, z: i32) -> bool {
        let (x, z) = (x - self.low.0, z - self.low.1);
        x >= 0 && z >= 0 && x < self.nx && z < self.nz && self.on[(z * self.nx + x) as usize]
    }
}

fn blend(values: &[f32], nx: usize, nz: usize, x: f32, z: f32) -> f32 {
    if !(x >= -1.0 && z >= -1.0 && x <= nx as f32 && z <= nz as f32) {
        return -1.0;
    }
    let (x, z) = (x.clamp(0.0, nx as f32 - 1.001), z.clamp(0.0, nz as f32 - 1.001));
    let (ix, iz) = (x as usize, z as usize);
    let (fx, fz) = (x - ix as f32, z - iz as f32);
    let n = iz * nx + ix;
    let (east, south) = (usize::from(ix + 1 < nx), if iz + 1 < nz { nx } else { 0 });
    let top = values[n] + (values[n + east] - values[n]) * fx;
    let low = values[n + south] + (values[n + south + east] - values[n + south]) * fx;
    top + (low - top) * fz
}

impl Net {
    fn none() -> Net {
        Net {
            radius: 0.0, long: 0.0, half: 0.0, end: 0.0, corner: 0.0, circle: 0.0, moved: Vec::new(), nudges: BTreeMap::new(), cuts: BTreeMap::new(), ready: false, walks: true, dear: [1.0; SURFACES], closed: 0, away: None, wet: 0.0,
            step: 1, size: 1.0, nx: 0, nz: 0, low: V2::ZERO, cost: Vec::new(), fit: Vec::new(), label: Vec::new(),
            pose: Vec::new(), land: Land::default(), arcs: Vec::new(), least: 1.0, per: 1, bx: 0, bz: 0, links: Vec::new(), cheap: Vec::new(),
        }
    }
    /// The place in this square is not its middle.
    pub fn is_moved(&self, n: usize) -> bool {
        self.moved[n / 64] >> (n % 64) & 1 == 1
    }
    /// Forgets the places that were moved in this square.
    fn settle_here(&mut self, n: usize) {
        if self.is_moved(n) {
            self.moved[n / 64] &= !(1 << (n % 64));
            self.cuts.remove(&(n as u32));
            for turn in 0..if self.walks { 1 } else { 8 } {
                self.nudges.remove(&self.key(n, turn));
            }
        }
    }
    fn key(&self, n: usize, turn: usize) -> u32 {
        if self.walks { n as u32 } else { (n * 8 + turn) as u32 }
    }
    fn nudge(&mut self, n: usize, turn: usize, at: V2, by: f32) {
        self.moved[n / 64] |= 1 << (n % 64);
        let key = self.key(n, turn);
        self.nudges.insert(key, (at, by));
    }
    /// From this square one gets to its neighbour in this direction, when both are open.
    pub fn joined(&self, n: usize, number: usize, other: usize) -> bool {
        if self.cuts.is_empty() {
            return true;
        }
        let cut = |n: usize, number: usize| self.is_moved(n) && self.cuts.get(&(n as u32)).is_some_and(|cuts| cuts >> number & 1 == 1);
        !cut(n, number) && !cut(other, (number + 4) % 8)
    }
    /// Where one stands on this square.
    pub fn spot(&self, n: usize) -> V2 {
        if self.is_moved(n) {
            if let Some((at, _)) = self.nudges.get(&(n as u32)).filter(|_| self.walks) {
                return *at;
            }
        }
        self.middle(n)
    }
    /// Where a vehicle stands in this pose and which way it looks; and whether that is a narrow place.
    pub fn stand(&self, node: usize) -> (V2, f32, bool) {
        let (n, dir) = (node / 8, node % 8);
        let head = dir as f32 * std::f32::consts::FRAC_PI_4;
        if self.is_moved(n) {
            if let Some((at, by)) = self.nudges.get(&self.key(n, dir * 2 % 8)) {
                return (*at, wrap(head + by), true);
            }
        }
        (self.middle(n), wrap(head), false)
    }
    /// Two poses in one narrow square are really the same one, turned from one direction and from the next.
    pub fn same_stand(&self, a: usize, b: usize) -> bool {
        self.is_moved(a / 8) && {
            let (one, other) = (self.stand(a), self.stand(b));
            one.0.dist(other.0) < 0.45 && wrap(one.1 - other.1).abs() < 0.25
        }
    }
    pub fn center(&self, x: usize, z: usize) -> V2 {
        v2(self.low.x + (x as f32 + 0.5) * self.size, self.low.z + (z as f32 + 0.5) * self.size)
    }
    pub fn middle(&self, n: usize) -> V2 {
        let (x, z) = self.place_of(n);
        self.center(x as usize, z as usize)
    }
    pub fn index(&self, p: V2) -> Option<usize> {
        let (x, z) = ((p.x - self.low.x) / self.size, (p.z - self.low.z) / self.size);
        (x >= 0.0 && z >= 0.0 && (x as usize) < self.nx && (z as usize) < self.nz)
            .then(|| z as usize * self.nx + x as usize)
    }
    pub fn beside(&self, n: usize, step: (i32, i32)) -> Option<usize> {
        self.beside_at(self.place_of(n), step)
    }
    /// Column and row of a square. To divide takes long: once for all its neighbours is enough.
    pub fn place_of(&self, n: usize) -> (i32, i32) {
        let (n, nx) = (n as u32, self.nx as u32);
        ((n % nx) as i32, (n / nx) as i32)
    }
    pub fn beside_at(&self, at: (i32, i32), step: (i32, i32)) -> Option<usize> {
        let (x, z) = (at.0 + step.0, at.1 + step.1);
        (x >= 0 && z >= 0 && (x as usize) < self.nx && (z as usize) < self.nz)
            .then(|| z as usize * self.nx + x as usize)
    }
    pub fn cost_at(&self, p: V2) -> u8 {
        self.index(p).map_or(0, |n| self.cost[n])
    }
    pub fn block_of(&self, n: usize) -> usize {
        let ((x, z), per) = (self.place_of(n), self.per as u32);
        (z as u32 / per) as usize * self.bx + (x as u32 / per) as usize
    }

    /// Finds out to which neighbours in the east and south this block is open, and tells them too.
    fn link(&mut self, bx: usize, bz: usize) {
        let (x0, z0) = (bx * self.per, bz * self.per);
        let (x1, z1) = ((x0 + self.per).min(self.nx), (z0 + self.per).min(self.nz));
        let mut cheap = u8::MAX;
        let (mut sum, mut many) = (0u32, 0u32);
        for z in z0..z1 {
            for cost in &self.cost[z * self.nx + x0..z * self.nx + x1] {
                if *cost != 0 {
                    cheap = cheap.min(*cost);
                    sum += *cost as u32;
                    many += 1;
                }
            }
        }
        // Between the cheapest and the mean: nobody finds only the best squares.
        self.cheap[bz * self.bx + bx] = if many > 0 { ((cheap as u32 + sum / many) / 2) as u8 } else { cheap };
        let open = |x: usize, z: usize| x < self.nx && z < self.nz && self.cost[z * self.nx + x] != 0;
        let mut found = [false; 4];
        if x1 < self.nx {
            found[0] = (z0..z1).any(|z| open(x1 - 1, z) && open(x1, z));
        }
        if z1 < self.nz {
            found[1] = (x0..x1).any(|x| open(x, z1 - 1) && open(x, z1));
        }
        if x1 < self.nx && z1 < self.nz {
            found[2] = open(x1 - 1, z1 - 1) && open(x1, z1);
        }
        if x1 < self.nx && z0 > 0 {
            found[3] = open(x1 - 1, z0) && open(x1, z0 - 1);
        }
        // East is step 2, south 0, south-east 1, north-east 3.
        for (ok, step) in found.into_iter().zip([2usize, 0, 1, 3]) {
            let (dx, dz) = STEPS[step];
            let (ox, oz) = (bx as i32 + dx, bz as i32 + dz);
            if ox < 0 || oz < 0 || ox as usize >= self.bx || oz as usize >= self.bz {
                continue;
            }
            let (here, there) = (bz * self.bx + bx, oz as usize * self.bx + ox as usize);
            for (block, bit) in [(here, step), (there, (step + 4) % 8)] {
                if ok {
                    self.links[block] |= 1 << bit;
                } else {
                    self.links[block] &= !(1 << bit);
                }
            }
        }
    }

    /// The number of the connected ground at or right beside a point; 0 when there is none.
    pub fn land(&self, p: V2) -> u16 {
        self.nearest(p, 6, |n| self.label[n] != 0).map_or(0, |n| self.label[n])
    }
    /// The nearest square within some rings that is open and that `good` likes.
    pub fn nearest(&self, p: V2, rings: i32, good: impl Fn(usize) -> bool) -> Option<usize> {
        let x = (((p.x - self.low.x) / self.size).floor() as i32).clamp(0, self.nx as i32 - 1);
        let z = (((p.z - self.low.z) / self.size).floor() as i32).clamp(0, self.nz as i32 - 1);
        let mut best: Option<(f32, usize)> = None;
        for ring in 0..=rings {
            if best.is_some_and(|(far, _)| (ring - 1) as f32 * self.size > far) {
                break;
            }
            let mut look = |dx: i32, dz: i32| {
                let (x, z) = (x + dx, z + dz);
                if x < 0 || z < 0 || x >= self.nx as i32 || z >= self.nz as i32 {
                    return;
                }
                let n = z as usize * self.nx + x as usize;
                if self.cost[n] != 0 && good(n) {
                    let far = self.middle(n).dist(p);
                    if best.is_none_or(|found| far < found.0) {
                        best = Some((far, n));
                    }
                }
            };
            for d in -ring..=ring {
                look(d, -ring);
                if ring > 0 {
                    look(d, ring);
                }
            }
            for d in 1 - ring..ring {
                look(-ring, d);
                look(ring, d);
            }
        }
        best.map(|(_, n)| n)
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// The end of a long vehicle may stick out over the edge of the map. What stands out there is solid all the same.
    #[test]
    fn what_stands_beyond_the_edge_is_solid() {
        let mut ground = Ground::new(v2(-28.79, -28.79), v2(28.79, 28.79), 0.0);
        let points = vec![v2(-25.1, 18.35), v2(-32.5, 6.69), v2(-29.28, 18.6), v2(-41.62, 29.27)];
        let wall = ground.add(Shape::Line { points, half: 0.15 }, V2::ZERO, 0.0);
        let net = ground.net_for(&crate::Kind::tank(4.0, 10.0));
        (0..100).for_each(|_| ground.settle());
        // It looks to the left, and its end is two metres and a half outside.
        let (at, dir) = (v2(-26.29, 21.71), v2(-1.0, 0.0));
        assert!(ground.hull_gap(&Hull { at, dir, wide: 2.0, long: 5.0 }, 0.0) < -0.5);
        assert!(!ground.fits(&ground.nets[net], at, dir), "it fits into a wall");
        ground.remove(wall);
        (0..100).for_each(|_| ground.settle());
        assert!(ground.fits(&ground.nets[net], at, dir), "the wall is gone");
    }
}

//! Flat geometry: x runs east, z runs south, as in Bevy seen from above. An angle is the one of
//! `Quat::from_rotation_y`: 0 looks along +z, a quarter turn along +x.
use std::ops::{Add, AddAssign, Mul, Neg, Sub, SubAssign};

/// A point or a direction on the ground.
#[derive(Clone, Copy, PartialEq, Debug, Default)]
pub struct V2 {
    pub x: f32,
    pub z: f32,
}

pub const fn v2(x: f32, z: f32) -> V2 {
    V2 { x, z }
}

impl V2 {
    pub const ZERO: V2 = v2(0.0, 0.0);

    pub fn from_angle(angle: f32) -> V2 {
        let (sin, cos) = angle.sin_cos();
        v2(sin, cos)
    }
    /// Turned to the left by an angle, as a model is that is turned round y.
    pub fn turned(self, angle: f32) -> V2 {
        let (sin, cos) = angle.sin_cos();
        v2(self.x * cos + self.z * sin, self.z * cos - self.x * sin)
    }
    pub fn angle(self) -> f32 {
        self.x.atan2(self.z)
    }
    pub fn dot(self, other: V2) -> f32 {
        self.x * other.x + self.z * other.z
    }
    /// Above 0 when `other` points to the left of `self`.
    pub fn cross(self, other: V2) -> f32 {
        self.z * other.x - self.x * other.z
    }
    pub fn len2(self) -> f32 {
        self.dot(self)
    }
    pub fn len(self) -> f32 {
        self.len2().sqrt()
    }
    pub fn dist(self, other: V2) -> f32 {
        (self - other).len()
    }
    pub fn dist2(self, other: V2) -> f32 {
        (self - other).len2()
    }
    /// Length 1, or `other` when there is no direction.
    pub fn norm_or(self, other: V2) -> V2 {
        let len = self.len();
        if len > 1e-5 {
            self * (1.0 / len)
        } else {
            other
        }
    }
    /// What lies to the right of somebody who looks this way.
    pub fn right(self) -> V2 {
        v2(-self.z, self.x)
    }
    pub fn left(self) -> V2 {
        v2(self.z, -self.x)
    }
    pub fn lerp(self, other: V2, part: f32) -> V2 {
        self + (other - self) * part
    }
    pub fn at_most(self, len: f32) -> V2 {
        let now = self.len();
        if now > len {
            self * (len / now)
        } else {
            self
        }
    }
    pub fn finite(self) -> bool {
        self.x.is_finite() && self.z.is_finite()
    }
}
impl Add for V2 {
    type Output = V2;
    fn add(self, o: V2) -> V2 {
        v2(self.x + o.x, self.z + o.z)
    }
}
impl Sub for V2 {
    type Output = V2;
    fn sub(self, o: V2) -> V2 {
        v2(self.x - o.x, self.z - o.z)
    }
}
impl Mul<f32> for V2 {
    type Output = V2;
    fn mul(self, by: f32) -> V2 {
        v2(self.x * by, self.z * by)
    }
}
impl Neg for V2 {
    type Output = V2;
    fn neg(self) -> V2 {
        v2(-self.x, -self.z)
    }
}
impl AddAssign for V2 {
    fn add_assign(&mut self, o: V2) {
        *self = *self + o;
    }
}
impl SubAssign for V2 {
    fn sub_assign(&mut self, o: V2) {
        *self = *self - o;
    }
}

/// The same angle between -pi and pi.
pub fn wrap(angle: f32) -> f32 {
    use std::f32::consts::{PI, TAU};
    if (-PI..=PI).contains(&angle) {
        return angle;
    }
    let turned = (angle + PI).rem_euclid(TAU) - PI;
    if turned < -PI {
        turned + TAU
    } else {
        turned
    }
}

/// The point of the piece from `a` to `b` that is nearest to `p`.
pub fn on_piece(p: V2, a: V2, b: V2) -> V2 {
    let way = b - a;
    let long = way.len2();
    if long < 1e-9 {
        return a;
    }
    a + way * ((p - a).dot(way) / long).clamp(0.0, 1.0)
}

/// The least distance between two pieces, 0 when they cross.
pub fn pieces_apart(a0: V2, a1: V2, b0: V2, b1: V2) -> f32 {
    let (a, b) = (a1 - a0, b1 - b0);
    let low = a.cross(b);
    if low.abs() > 1e-9 {
        let to = b0 - a0;
        let s = to.cross(b) / low;
        let t = to.cross(a) / low;
        if (0.0..=1.0).contains(&s) && (0.0..=1.0).contains(&t) {
            return 0.0;
        }
    }
    let one = on_piece(a0, b0, b1).dist2(a0).min(on_piece(a1, b0, b1).dist2(a1));
    let two = on_piece(b0, a0, a1).dist2(b0).min(on_piece(b1, a0, a1).dist2(b1));
    one.min(two).sqrt()
}

/// A body with corners, as it is drawn: half its width and half its length.
#[derive(Clone, Copy, Debug, Default)]
pub(crate) struct Hull {
    pub at: V2,
    pub dir: V2,
    pub wide: f32,
    pub long: f32,
}
impl Hull {
    pub fn corners(&self) -> [V2; 4] {
        let (l, w) = (self.dir * self.long, self.dir.right() * self.wide);
        [self.at + l + w, self.at + l - w, self.at - l - w, self.at - l + w]
    }
    /// Metres from a point to its outline (below 0 inside), and the way out.
    pub fn push(&self, p: V2) -> (f32, V2) {
        let to = p - self.at;
        let right = self.dir.right();
        let (a, b) = (to.dot(right), to.dot(self.dir));
        let (x, z) = (a.abs() - self.wide, b.abs() - self.long);
        let (sx, sz) = (if a < 0.0 { -right } else { right }, if b < 0.0 { -self.dir } else { self.dir });
        if x <= 0.0 && z <= 0.0 {
            return if x > z { (x, sx) } else { (z, sz) };
        }
        let (x, z) = (x.max(0.0), z.max(0.0));
        let far = v2(x, z).len().max(1e-6);
        (far, (sx * x + sz * z) * (1.0 / far))
    }
    pub fn gap(&self, p: V2) -> f32 {
        let to = p - self.at;
        let (x, z) = (to.dot(self.dir.right()).abs() - self.wide, to.dot(self.dir).abs() - self.long);
        if x <= 0.0 && z <= 0.0 {
            x.max(z)
        } else {
            v2(x.max(0.0), z.max(0.0)).len()
        }
    }
    /// Half as much as it covers of a direction.
    fn reach(&self, axis: V2) -> f32 {
        self.wide * axis.dot(self.dir.right()).abs() + self.long * axis.dot(self.dir).abs()
    }
    /// Metres between two of them; below 0: so deep they are in each other.
    pub fn apart(&self, other: &Hull) -> f32 {
        let to = other.at - self.at;
        let mut most = f32::MIN;
        for axis in [self.dir, self.dir.right(), other.dir, other.dir.right()] {
            most = most.max(to.dot(axis).abs() - self.reach(axis) - other.reach(axis));
        }
        if most <= 0.0 || most > 3.0 {
            return most;
        }
        let one = self.corners().iter().map(|p| other.gap(*p)).fold(f32::MAX, f32::min);
        other.corners().iter().map(|p| self.gap(*p)).fold(one, f32::min)
    }
}

/// The outline of an obstacle or an area, seen from its own middle.
#[derive(Clone, Debug, PartialEq)]
pub enum Shape {
    /// Half its width (x) and half its length (z).
    Box { half: V2 },
    Round { radius: f32 },
    /// Any outline without crossings, also with corners that point inwards.
    Poly { points: Vec<V2> },
    /// A line of points with a width: a wall, a fence, a road, a river.
    Line { points: Vec<V2>, half: f32 },
}

/// A shape at its place on the ground.
#[derive(Clone, Debug)]
pub struct Body {
    pub shape: Shape,
    pub at: V2,
    pub turn: f32,
    sin: f32,
    cos: f32,
    pub low: V2,
    pub high: V2,
}

impl Body {
    pub fn new(shape: Shape, at: V2, turn: f32) -> Body {
        let (sin, cos) = turn.sin_cos();
        let mut body = Body { shape, at, turn, sin, cos, low: at, high: at };
        let mut low = v2(f32::MAX, f32::MAX);
        let mut high = v2(f32::MIN, f32::MIN);
        let mut take = |p: V2, more: f32| {
            low = v2(low.x.min(p.x - more), low.z.min(p.z - more));
            high = v2(high.x.max(p.x + more), high.z.max(p.z + more));
        };
        match &body.shape {
            Shape::Box { half } => {
                for (x, z) in [(1.0, 1.0), (1.0, -1.0), (-1.0, 1.0), (-1.0, -1.0)] {
                    take(body.outward(v2(half.x * x, half.z * z)) + at, 0.0);
                }
            }
            Shape::Round { radius } => take(at, *radius),
            Shape::Poly { points } => points.iter().for_each(|p| take(body.outward(*p) + at, 0.0)),
            Shape::Line { points, half } => points.iter().for_each(|p| take(body.outward(*p) + at, *half)),
        }
        if low.x > high.x {
            (low, high) = (at, at);
        }
        body.low = low;
        body.high = high;
        body
    }
    /// From the shape's own frame to the world, as a direction.
    fn outward(&self, p: V2) -> V2 {
        v2(p.x * self.cos + p.z * self.sin, p.z * self.cos - p.x * self.sin)
    }
    fn inward(&self, p: V2) -> V2 {
        v2(p.x * self.cos - p.z * self.sin, p.x * self.sin + p.z * self.cos)
    }
    /// Metres between it and a body with corners; below 0: so deep that one is in it.
    pub(crate) fn hull_gap(&self, hull: &Hull) -> f32 {
        let piece = |from: V2, to: V2| {
            let way = to - from;
            Hull { at: from.lerp(to, 0.5), dir: way.norm_or(v2(0.0, 1.0)), wide: 0.0, long: way.len() * 0.5 }
        };
        match &self.shape {
            Shape::Box { half } => {
                hull.apart(&Hull { at: self.at, dir: self.outward(v2(0.0, 1.0)), wide: half.x, long: half.z })
            }
            Shape::Round { radius } => hull.gap(self.at) - radius,
            Shape::Line { points, half } => {
                let mut least = f32::MAX;
                let mut before = points.first().copied().unwrap_or_default();
                for &here in points {
                    least = least.min(piece(self.outward(before) + self.at, self.outward(here) + self.at).apart(hull) - half);
                    before = here;
                }
                least
            }
            Shape::Poly { points } => {
                let mut least = f32::MAX;
                let mut deep = 0.0f32;
                let mut before = self.outward(points.last().copied().unwrap_or_default()) + self.at;
                for point in points {
                    let here = self.outward(*point) + self.at;
                    least = least.min(piece(before, here).apart(hull));
                    deep = deep.min(hull.gap(here));
                    before = here;
                }
                let corners = hull.corners();
                for p in corners.into_iter().chain([hull.at]) {
                    deep = deep.min(self.push(p).0);
                }
                if least <= 0.0 {
                    // A corner that comes out again on the other side of a wall is not deep in it, but the sides are.
                    for n in 0..4 {
                        let (from, to) = (corners[n], corners[(n + 1) % 4]);
                        let parts = (from.dist(to) / 0.4).ceil().max(1.0) as i32;
                        for part in 1..parts {
                            deep = deep.min(self.push(from.lerp(to, part as f32 / parts as f32)).0);
                        }
                    }
                }
                if deep < 0.0 { deep } else { least.max(if least <= 0.0 { -0.01 } else { 0.0 }) }
            }
        }
    }
    /// Metres to the outline, below 0 inside.
    pub fn distance(&self, p: V2) -> f32 {
        match &self.shape {
            Shape::Box { half } => {
                let q = self.inward(p - self.at);
                let (x, z) = (q.x.abs() - half.x, q.z.abs() - half.z);
                if x <= 0.0 && z <= 0.0 {
                    x.max(z)
                } else {
                    v2(x.max(0.0), z.max(0.0)).len()
                }
            }
            Shape::Round { radius } => p.dist(self.at) - radius,
            _ => self.push(p).0,
        }
    }
    /// Metres to the outline (below 0 inside), and the shortest way out of it.
    pub fn push(&self, p: V2) -> (f32, V2) {
        match &self.shape {
            Shape::Box { half } => {
                let q = self.inward(p - self.at);
                let (x, z) = (q.x.abs() - half.x, q.z.abs() - half.z);
                let (sx, sz) = (if q.x < 0.0 { -1.0 } else { 1.0 }, if q.z < 0.0 { -1.0 } else { 1.0 });
                if x <= 0.0 && z <= 0.0 {
                    if x > z {
                        (x, self.outward(v2(sx, 0.0)))
                    } else {
                        (z, self.outward(v2(0.0, sz)))
                    }
                } else {
                    let out = v2(x.max(0.0), z.max(0.0));
                    let far = out.len().max(1e-6);
                    (far, self.outward(v2(out.x * sx, out.z * sz) * (1.0 / far)))
                }
            }
            Shape::Round { radius } => {
                let away = p - self.at;
                (away.len() - radius, away.norm_or(v2(1.0, 0.0)))
            }
            Shape::Poly { points } => {
                let q = self.inward(p - self.at);
                let mut best = (f32::MAX, V2::ZERO);
                let mut inside = false;
                let mut before = points.last().copied().unwrap_or_default();
                for &here in points {
                    let near = on_piece(q, before, here);
                    let far = near.dist2(q);
                    if far < best.0 {
                        best = (far, near);
                    }
                    if (here.z > q.z) != (before.z > q.z)
                        && q.x < (before.x - here.x) * (q.z - here.z) / (before.z - here.z) + here.x
                    {
                        inside = !inside;
                    }
                    before = here;
                }
                if best.0 == f32::MAX {
                    return (f32::MAX, V2::ZERO);
                }
                let far = best.0.sqrt();
                let out = if inside { best.1 - q } else { q - best.1 };
                (if inside { -far } else { far }, self.outward(out.norm_or(v2(1.0, 0.0))))
            }
            Shape::Line { points, half } => {
                let q = self.inward(p - self.at);
                let mut best = (f32::MAX, V2::ZERO);
                let mut before = points.first().copied().unwrap_or_default();
                for &here in points {
                    let near = on_piece(q, before, here);
                    let far = near.dist2(q);
                    if far < best.0 {
                        best = (far, near);
                    }
                    before = here;
                }
                if best.0 == f32::MAX {
                    return (f32::MAX, V2::ZERO);
                }
                (best.0.sqrt() - half, self.outward((q - best.1).norm_or(v2(1.0, 0.0))))
            }
        }
    }
}

/// A part of the ground between two corners.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Field {
    pub low: V2,
    pub high: V2,
}
impl Field {
    pub fn wider(self, by: f32) -> Field {
        Field { low: self.low - v2(by, by), high: self.high + v2(by, by) }
    }
    pub fn holds(self, p: V2) -> bool {
        p.x >= self.low.x && p.z >= self.low.z && p.x <= self.high.x && p.z <= self.high.z
    }
    pub fn meets(self, other: Field) -> bool {
        self.low.x <= other.high.x && self.high.x >= other.low.x && self.low.z <= other.high.z && self.high.z >= other.low.z
    }
}

/// Chance that is the same every time: the same seed gives the same numbers.
#[derive(Clone, Debug)]
pub struct Chance(u64);
impl Chance {
    pub fn new(seed: u64) -> Chance {
        Chance(seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) ^ 0x2545_F491_4F6C_DD1D)
    }
    pub fn roll(&mut self) -> f32 {
        self.0 = self.0.wrapping_add(0x9E37_79B9_7F4A_7C15);
        let mut z = self.0;
        z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
        z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
        ((z ^ (z >> 31)) >> 40) as f32 / (1u64 << 24) as f32
    }
    pub fn range(&mut self, low: f32, high: f32) -> f32 {
        low + (high - low) * self.roll()
    }
}

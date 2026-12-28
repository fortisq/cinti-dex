//! Where a long body can stand and how it looks there: a square and one of eight directions make a pose.
//! Everything that can be driven forward can be driven back, so what leads from one pose to another also
//! leads back.
use crate::geo::*;
use crate::ground::*;

pub(crate) const FORWARD: u8 = 0;
pub(crate) const REVERSE: u8 = 1;
pub(crate) const TURN_LEFT: u8 = 2;
pub(crate) const TURN_RIGHT: u8 = 3;
pub(crate) const ARC_LEFT: u8 = 4;
pub(crate) const ARC_RIGHT: u8 = 5;
pub(crate) const BACK_ARC_LEFT: u8 = 6;
pub(crate) const BACK_ARC_RIGHT: u8 = 7;
/// A metre in reverse costs so many forward.
const REVERSE_PRICE: f32 = 2.2;

/// An eighth of a circle: where it ends and its middle, in squares, for one direction and hand.
#[derive(Clone, Copy, Default)]
pub(crate) struct Arc {
    pub end: (i32, i32),
    pub mid: (i32, i32),
}

pub(crate) fn turned(dir: usize, by: i32) -> usize {
    ((dir as i32 + by).rem_euclid(8)) as usize
}
/// The bit of `fit` for one of the eight directions.
pub(crate) fn bit(dir: usize) -> u8 {
    1 << (dir * 2 % 8)
}
fn between(dir: usize, hand: i32) -> u8 {
    1 << ((dir as i32 * 2 + hand).rem_euclid(8))
}

impl Net {
    /// From which poses one comes to this one, what that costs and how it is done. As everything can also be
    /// driven in reverse, they are the same to which one gets from here.
    pub fn beside_pose(&self, node: usize, out: &mut [(usize, f32, u8); 8]) -> usize {
        let (n, dir) = (node / 8, node % 8);
        let place = self.place_of(n);
        let here = self.cost[n] as f32;
        let step = STEPS[dir];
        let long = self.size * if dir % 2 == 1 { DIAGONAL } else { 1.0 };
        let mut count = 0;
        let mut found = |node: usize, price: f32, code: u8| {
            out[count] = (node, price, code);
            count += 1;
        };
        for (sign, code, more) in [(-1, FORWARD, 1.0), (1, REVERSE, REVERSE_PRICE)] {
            if let Some(other) = self.beside_at(place, (step.0 * sign, step.1 * sign)) {
                if self.fit[other] & bit(dir) != 0 {
                    found(other * 8 + dir, long * more * (here + self.cost[other] as f32) / 32.0, code);
                }
            }
        }
        for hand in [1i32, -1] {
            let before = turned(dir, -hand);
            if self.fit[n] & bit(before) != 0 && self.same_stand(node, n * 8 + before) {
                found(n * 8 + before, 0.1, if hand > 0 { TURN_LEFT } else { TURN_RIGHT });
                if self.circle <= 0.0 {
                    continue;
                }
            }
            if self.circle <= 0.0 {
                // It stood here and looked the other way before.
                if self.fit[n] & bit(before) != 0 && self.fit[n] & between(before, hand) != 0 {
                    found(n * 8 + before, 1.6 + self.long * 0.3, if hand > 0 { TURN_LEFT } else { TURN_RIGHT });
                }
                continue;
            }
            let long = self.circle * std::f32::consts::FRAC_PI_4;
            // Forward along an arc from `before` to here.
            let arc = self.arcs[before * 2 + usize::from(hand < 0)];
            if let Some(start) = self.beside_at(place, (-arc.end.0, -arc.end.1)) {
                let mid = self.beside(start, arc.mid);
                if self.fit[start] & bit(before) != 0 && mid.is_some_and(|mid| self.fit[mid] & between(before, hand) != 0) {
                    let price = long * (here + self.cost[start] as f32) / 32.0 * 1.1;
                    found(start * 8 + before, price, if hand > 0 { ARC_LEFT } else { ARC_RIGHT });
                }
            }
            // Backwards along the arc that would lead from here to `after`.
            let after = turned(dir, hand);
            let arc = self.arcs[dir * 2 + usize::from(hand < 0)];
            if let Some(start) = self.beside_at(place, arc.end) {
                let mid = self.beside_at(place, arc.mid);
                if self.fit[start] & bit(after) != 0 && mid.is_some_and(|mid| self.fit[mid] & between(dir, hand) != 0) {
                    let price = long * REVERSE_PRICE * (here + self.cost[start] as f32) / 32.0 + 2.0;
                    found(start * 8 + after, price, if hand > 0 { BACK_ARC_LEFT } else { BACK_ARC_RIGHT });
                }
            }
        }
        count
    }

    /// The body fits here in this direction.
    pub fn may(&self, node: usize) -> bool {
        self.fit[node / 8] & bit(node % 8) != 0
    }
}

/// From where and how it stands there a vehicle finds a way out of there.
pub(crate) fn gets_on(net: &Net, at: V2, head: f32) -> bool {
    seat(net, at, head, 2, |node| net.leads_to(node, 0)).is_some()
}

/// The pose of those `good` likes that is nearest to how somebody stands.
pub(crate) fn seat(net: &Net, at: V2, head: f32, reach: i32, good: impl Fn(usize) -> bool) -> Option<usize> {
    let wish = (wrap(head) / std::f32::consts::FRAC_PI_4).round() as i32;
    let mut best: Option<(f32, usize)> = None;
    let middle = net.index(at).or_else(|| net.nearest(at, 60, |_| true))?;
    for ring in 0..=reach {
        for dx in -ring..=ring {
            for dz in -ring..=ring {
                if dx.abs().max(dz.abs()) != ring {
                    continue;
                }
                let Some(n) = net.beside(middle, (dx, dz)) else { continue };
                if net.fit[n] == 0 {
                    continue;
                }
                for by in [0, 1, -1, 2, -2] {
                    let dir = turned(wish.rem_euclid(8) as usize, by);
                    if net.fit[n] & bit(dir) == 0 || !good(n * 8 + dir) {
                        continue;
                    }
                    let (there, looks, _) = net.stand(n * 8 + dir);
                    let far = there.dist(at) + wrap(looks - head).abs() * 1.5;
                    if best.is_none_or(|found| far < found.0) {
                        best = Some((far, n * 8 + dir));
                    }
                }
            }
        }
        if best.is_some_and(|(far, _)| far < (ring as f32 + 0.5) * net.size) {
            break;
        }
    }
    best.map(|(_, node)| node)
}

pub(crate) fn arcs(net: &Net) -> Vec<Arc> {
    let mut out = Vec::new();
    let radius = net.circle / net.size;
    for dir in 0..8 {
        let ahead = V2::from_angle(dir as f32 * std::f32::consts::FRAC_PI_4);
        for hand in [1.0f32, -1.0] {
            let side = ahead.left() * hand;
            let place = |angle: f32| {
                let p = ahead * (radius * angle.sin()) + side * (radius * (1.0 - angle.cos()));
                (p.x.round() as i32, p.z.round() as i32)
            };
            out.push(Arc { end: place(std::f32::consts::FRAC_PI_4), mid: place(std::f32::consts::FRAC_PI_8) });
        }
    }
    out
}

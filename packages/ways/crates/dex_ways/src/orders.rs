//! The resource with which a game gives orders and asks questions.
use bevy::prelude::*;
use std::borrow::Borrow;
use std::collections::HashMap;
use std::sync::atomic::{AtomicUsize, Ordering};
use ways_core::{v2, AreaId, Duty, Id, Kind, Shape, SolidId, Surface, V2};

pub(crate) fn flat(v: Vec3) -> V2 {
    v2(v.x, v.z)
}

fn all(who: impl IntoIterator<Item = impl Borrow<Entity>>) -> Vec<Entity> {
    who.into_iter().map(|who| *who.borrow()).collect()
}

/// Somebody the ways know, and where they put it last.
pub(crate) struct Known {
    pub id: Id,
    pub kind: Kind,
    pub side: u8,
    pub at: V2,
    pub head: f32,
    pub seen: u32,
    /// The last order to go somewhere, and when.
    pub sent: Option<Sent>,
}
#[derive(Clone, Copy)]
pub(crate) struct Sent {
    pub what: (V2, Option<f32>, bool),
    pub at: f32,
    /// When the same order came last.
    pub again: f32,
}
/// A solid the ways know.
pub(crate) struct Lies {
    pub id: SolidId,
    pub shape: Shape,
    pub at: V2,
    pub turn: f32,
    /// When it was put there.
    pub since: f32,
}

/// An order waits until the next step, so that it also reaches those who were spawned a moment ago.
pub(crate) enum Order {
    Go { who: Vec<Entity>, to: V2, face: Option<f32>, together: bool },
    Stop(Vec<Entity>),
    Follow { who: Vec<Entity>, whom: Entity, metres: f32 },
    Avoid { who: Vec<Entity>, whom: Entity, metres: f32 },
    Duty { who: Vec<Entity>, duty: Duty },
}
impl Order {
    pub fn who(&self) -> &[Entity] {
        match self {
            Order::Go { who, .. } | Order::Stop(who) => who,
            Order::Follow { who, .. } | Order::Avoid { who, .. } | Order::Duty { who, .. } => who,
        }
    }
}

/// Orders and questions. An order takes effect in the same frame when it is given before [`crate::WaysSet`], else in the
/// next one; a new order replaces the old one. When very many are given at once, the last ones begin some frames later.
#[derive(Resource)]
pub struct Ways {
    pub(crate) core: ways_core::Ways,
    pub(crate) who: HashMap<Entity, Known>,
    pub(crate) names: HashMap<Id, Entity>,
    pub(crate) solids: HashMap<Entity, Lies>,
    pub(crate) orders: Vec<(Order, u8)>,
    pub(crate) again: bool,
    /// Solids that move all the time and wait to be laid down anew.
    pub(crate) late: Vec<Entity>,
    pub(crate) turn: u32,
    /// Seconds in which there were steps.
    pub(crate) clock: f32,
    /// The height of the ground, when the plugin was given one.
    pub height: Option<fn(f32, f32) -> f32>,
    /// True: nobody moves. The orders are kept.
    pub paused: bool,
    pub(crate) count: Count,
    pub(crate) asked: AtomicUsize,
}

/// What was done since the game began, for the test: whoever put the ways into a game sees here whether it uses them.
#[derive(Clone, Copy, Default, PartialEq, Debug)]
pub(crate) struct Count {
    pub movers: usize,
    pub sent: usize,
    pub arrived: usize,
    pub stuck: usize,
    /// Questions: a game may move its people itself and only ask for the way.
    pub asked: usize,
}

impl Ways {
    pub(crate) fn new(low: Vec2, high: Vec2, height: Option<fn(f32, f32) -> f32>) -> Ways {
        Ways {
            core: ways_core::Ways::new(v2(low.x, low.y), v2(high.x, high.y), 0.0),
            who: HashMap::new(),
            names: HashMap::new(),
            solids: HashMap::new(),
            orders: Vec::new(),
            again: true,
            late: Vec::new(),
            turn: 0,
            clock: 0.0,
            height,
            paused: false,
            count: Count::default(),
            asked: AtomicUsize::new(0),
        }
    }

    // -- orders -------------------------------------------------------------------------------

    /// Sends one or many to a point. Everybody gets a place of their own there that is free and large enough; when
    /// the point is in a house, in water or off the map, the nearest good one.
    pub fn send(&mut self, who: impl IntoIterator<Item = impl Borrow<Entity>>, to: Vec3) {
        self.order(Order::Go { who: all(who), to: flat(to), face: None, together: false });
    }
    /// The same, and at the end they look in this direction.
    pub fn send_facing(&mut self, who: impl IntoIterator<Item = impl Borrow<Entity>>, to: Vec3, look: Vec3) {
        let face = Some(look.x.atan2(look.z));
        self.order(Order::Go { who: all(who), to: flat(to), face, together: false });
    }
    /// The same, but all go as fast as the slowest: a column, an escort.
    pub fn send_together(&mut self, who: impl IntoIterator<Item = impl Borrow<Entity>>, to: Vec3) {
        self.order(Order::Go { who: all(who), to: flat(to), face: None, together: true });
    }
    /// They stop where they are and stay there. Also ends following, wandering and patrols.
    pub fn stop(&mut self, who: impl IntoIterator<Item = impl Borrow<Entity>>) {
        self.order(Order::Stop(all(who)));
    }
    /// They stay so many metres behind somebody until they get another order. A companion, a squad behind a tank; with 1.0
    /// to 1.5 a hunter.
    pub fn follow(&mut self, who: impl IntoIterator<Item = impl Borrow<Entity>>, whom: Entity, metres: f32) {
        self.order(Order::Follow { who: all(who), whom, metres });
    }
    /// They run off whenever this one comes nearer than so many metres, and do nothing else.
    pub fn avoid(&mut self, who: impl IntoIterator<Item = impl Borrow<Entity>>, whom: Entity, metres: f32) {
        self.order(Order::Avoid { who: all(who), whom, metres });
    }
    /// They stroll about in a circle, each for himself, and stand for up to `rest` seconds in between.
    pub fn wander(&mut self, who: impl IntoIterator<Item = impl Borrow<Entity>>, middle: Vec3, radius: f32, rest: f32) {
        self.order(Order::Duty { who: all(who), duty: Duty::Wander { middle: flat(middle), radius: radius.max(1.0), rest } });
    }
    /// They go from point to point and begin again after the last one.
    pub fn patrol(&mut self, who: impl IntoIterator<Item = impl Borrow<Entity>>, points: &[Vec3]) {
        if !points.is_empty() {
            let points = points.iter().map(|p| flat(*p)).collect();
            self.order(Order::Duty { who: all(who), duty: Duty::Patrol { points, next: 0, rest: 1.0 } });
        }
    }
    fn order(&mut self, order: Order) {
        self.count.sent += order.who().len();
        self.orders.push((order, 0));
    }

    // -- the ground ---------------------------------------------------------------------------

    /// Lays an area onto the ground: `ROAD`, `WATER`, `ICE`, `MUD`, `SHALLOW`, `BRIDGE`... `turn` is about y. What is
    /// laid later lies on top: first the river, then the bridge.
    pub fn area(&mut self, surface: Surface, at: Vec3, width: f32, length: f32, turn: f32) -> AreaId {
        self.core.ground.lay(surface, Shape::Box { half: v2(width * 0.5, length * 0.5) }, flat(at), turn)
    }
    /// An area along a line of points: a river, a road.
    pub fn strip(&mut self, surface: Surface, points: &[Vec3], width: f32) -> AreaId {
        let points = points.iter().map(|p| flat(*p)).collect();
        self.core.ground.lay(surface, Shape::Line { points, half: width * 0.5 }, V2::ZERO, 0.0)
    }
    /// An area with any outline: a lake.
    pub fn outline(&mut self, surface: Surface, points: &[Vec3]) -> AreaId {
        let points = points.iter().map(|p| flat(*p)).collect();
        self.core.ground.lay(surface, Shape::Poly { points }, V2::ZERO, 0.0)
    }
    /// Takes an area away again: a bridge that was blown up.
    pub fn lift(&mut self, area: AreaId) {
        self.core.ground.lift(area);
    }
    /// Another map: all areas and orders are gone, the edges are new. Entities that are still there are taken in again by
    /// themselves.
    pub fn new_map(&mut self, low: Vec2, high: Vec2) {
        let (height, turn, count) = (self.height, self.turn, self.count);
        let asked = AtomicUsize::new(self.asked.load(Ordering::Relaxed));
        *self = Ways { turn, paused: self.paused, count, asked, ..Ways::new(low, high, height) };
    }

    // -- questions ----------------------------------------------------------------------------
    // What was spawned or laid in this very frame they know in the next one.

    fn ask(&self) {
        self.asked.fetch_add(1, Ordering::Relaxed);
    }
    pub(crate) fn counted(&self) -> Count {
        Count { asked: self.asked.load(Ordering::Relaxed), ..self.count }
    }

    /// Where somebody ends whom the game moves by itself (`Mover::by_hand`) and who wants to go straight to `to`: he slides
    /// along walls and vehicles, squeezes past people and never goes through. His size is that of his kind.
    pub fn slide(&self, who: Entity, from: Vec3, to: Vec3) -> Vec3 {
        self.ask();
        let end = match self.who.get(&who) {
            Some(known) => self.core.slide_past(known.id, flat(from), flat(to)),
            // He is so new that he is not known yet.
            None => self.core.ground.slide(flat(from), flat(to), 0.3),
        };
        Vec3::new(end.x, to.y, end.z)
    }
    /// Nothing solid between two points, for a body of this width: a line of sight, a shot, a jump.
    pub fn sees(&self, from: Vec3, to: Vec3, width: f32) -> bool {
        self.ask();
        self.core.ground.sees(flat(from), flat(to), width * 0.5)
    }
    /// Metres from a point to the nearest solid thing, below 0 in one. 4.0 means that nothing is nearer than 3 metres.
    pub fn room_at(&self, at: Vec3) -> f32 {
        self.ask();
        let gap = self.core.ground.gap(flat(at)).0;
        if gap < 3.0 { gap } else { 4.0 }
    }
    /// Metres between the place somebody goes to or stands at and the point it was sent to. Far (more than the group is
    /// wide) means that nobody can get there, and it was given the nearest good place instead.
    pub fn off(&self, who: Entity) -> f32 {
        self.who.get(&who).map_or(0.0, |known| self.core.off(known.id))
    }
    pub fn surface(&self, at: Vec3) -> Surface {
        self.core.ground.surface(flat(at))
    }
    /// The way somebody follows, for drawing it.
    pub fn way(&self, who: Entity) -> Vec<Vec3> {
        let Some(known) = self.who.get(&who) else { return Vec::new() };
        self.core.way(known.id).iter().map(|step| Vec3::new(step.at.x, 0.0, step.at.z)).collect()
    }
    /// The way from one point to another for somebody of this kind, corner by corner; empty when nobody gets there. For whoever
    /// the game moves by itself. Ask once when somebody sets out, not in every frame.
    pub fn path(&mut self, kind: &Kind, from: Vec3, to: Vec3) -> Vec<Vec3> {
        self.ask();
        self.core.path(kind, flat(from), flat(to)).into_iter().map(|p| Vec3::new(p.x, 0.0, p.z)).collect()
    }
    /// Somebody of this kind can stand here: nothing solid is too near, no water, on the map.
    pub fn fits(&mut self, kind: &Kind, at: Vec3) -> bool {
        self.ask();
        self.core.fits(kind, flat(at))
    }
    /// He gets from one place to the other. Cheap: for choosing among many places.
    pub fn reaches(&mut self, kind: &Kind, from: Vec3, to: Vec3) -> bool {
        self.ask();
        self.core.reaches(kind, flat(from), flat(to))
    }
    /// The nearest place to `near` where he can stand and that he reaches from `from`, with room to all the `taken` ones (where,
    /// and their radius). For a game that gives out the places itself; whoever is sent with [`Ways::send`] gets one anyway.
    pub fn place(&mut self, kind: &Kind, near: Vec3, from: Vec3, taken: &[(Vec3, f32)]) -> Option<Vec3> {
        self.ask();
        let taken: Vec<_> = taken.iter().map(|(at, room)| (flat(*at), *room)).collect();
        self.core.place(kind, flat(near), flat(from), &taken).map(|at| Vec3::new(at.x, near.y, at.z))
    }
    /// One line that says what somebody does and why, for finding a fault.
    pub fn explain(&self, who: Entity) -> String {
        self.who.get(&who).map_or("is not known to the ways: no Mover, or not active".into(), |known| self.core.explain(known.id))
    }
    /// The part without Bevy, for what is not offered here.
    pub fn core(&mut self) -> &mut ways_core::Ways {
        &mut self.core
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    /// A game may move its people itself and only ask for the way: then the package did not lie idle.
    #[test]
    fn questions_are_counted() {
        let mut ways = Ways::new(Vec2::splat(-40.0), Vec2::splat(40.0), None);
        assert_eq!(ways.counted(), Count::default());
        assert!(!ways.path(&Kind::person(), Vec3::ZERO, Vec3::X * 20.0).is_empty());
        assert!(ways.sees(Vec3::ZERO, Vec3::X * 20.0, 1.0) && ways.fits(&Kind::person(), Vec3::ZERO));
        assert_eq!((ways.counted().asked, ways.counted().sent), (3, 0));
        ways.new_map(Vec2::splat(-20.0), Vec2::splat(20.0));
        assert_eq!(ways.counted().asked, 3, "another map does not take it away");
    }
}

//! What a game puts onto its entities, and what it is told.
use bevy::prelude::*;
use ways_core::{v2, Kind, Reason, Shape, State as Doing, V2};

/// Whoever moves by itself. The plugin moves its `Transform` (x, z and the turn about y); the game only sends it.
/// Take the component off, or despawn the entity, and it is gone from the ways.
///
/// `kind`, `side`, `pace`, `fears`, `active` and `by_hand` may be changed at any time. All other fields are only for reading.
#[derive(Component, Clone, Debug)]
#[require(Transform)]
pub struct Mover {
    pub kind: Kind,
    /// Those of one side step aside for each other; others do not, and block the way.
    pub side: u8,
    /// Metres per second it goes at most, when not as fast as its kind: wounded, running, on patrol.
    pub pace: Option<f32>,
    /// Runs off when somebody of this side comes nearer than so many metres, and goes on afterwards with what it did:
    /// wandering, a patrol, following, standing about. An order of `Ways::send` goes first.
    pub fears: Option<(u8, f32)>,
    /// False: it is not on the ground just now (rides, flies, lies there) and is in nobody's way.
    pub active: bool,
    /// True: the game moves its `Transform` by itself, for example the figure the player steers. It takes no orders;
    /// the others see it, make room and go round it. `Ways::slide` keeps it out of walls.
    pub by_hand: bool,
    /// What it does now.
    pub doing: Doing,
    /// Metres per second along its front, below 0 in reverse: for wheels, tracks and legs.
    pub speed: f32,
    /// Radians per second it turns to the left.
    pub turning: f32,
    pub velocity: Vec3,
    /// Metres it still has to go.
    pub rest: f32,
    /// The place it goes to: its own, near the point it was sent to.
    pub goal: Option<Vec3>,
}

impl Mover {
    pub fn new(kind: Kind, side: u8) -> Mover {
        Mover {
            kind,
            side,
            pace: None,
            fears: None,
            active: true,
            by_hand: false,
            doing: Doing::Idle,
            speed: 0.0,
            turning: 0.0,
            velocity: Vec3::ZERO,
            rest: 0.0,
            goal: None,
        }
    }
    /// Runs off when somebody of this side comes nearer than so many metres: `Mover::new(Kind::person(), 0).fears(2, 12.0)`.
    pub fn fears(mut self, side: u8, metres: f32) -> Mover {
        self.fears = Some((side, metres));
        self
    }
    /// The figure the player steers: the game moves it, the others go round it.
    pub fn by_hand(kind: Kind, side: u8) -> Mover {
        Mover { by_hand: true, ..Mover::new(kind, side) }
    }
    /// It has an order that is not done yet.
    pub fn under_way(&self) -> bool {
        self.doing.busy() || self.doing == Doing::Aside && self.rest > 0.0
    }
    /// It says that it does not get on, and why. It goes on trying.
    pub fn stuck(&self) -> Option<Reason> {
        match self.doing {
            Doing::Stuck(reason) => Some(reason),
            _ => None,
        }
    }
}

/// Nobody passes through this entity. It lies where its `Transform` is (scale counts, height does not), follows it
/// when it is moved, and is gone with the entity or the component: a gate opens with `remove::<Solid>()`.
#[derive(Component, Clone, Debug, PartialEq)]
#[require(Transform)]
pub struct Solid {
    pub shape: Shape,
}

impl Solid {
    /// Metres along x and along z of the model, as it stands without a turn.
    pub fn boxed(width: f32, length: f32) -> Solid {
        Solid { shape: Shape::Box { half: v2(width * 0.5, length * 0.5) } }
    }
    pub fn round(radius: f32) -> Solid {
        Solid { shape: Shape::Round { radius } }
    }
    /// An outline in metres (x, z) round the middle of the entity.
    pub fn polygon(points: &[Vec2]) -> Solid {
        Solid { shape: Shape::Poly { points: points.iter().map(|p| v2(p.x, p.y)).collect() } }
    }
    /// A wall or fence from point to point, seen from the entity (world points when it stands at 0, 0).
    pub fn wall(points: &[Vec3], thick: f32) -> Solid {
        Solid { shape: Shape::Line { points: points.iter().map(|p| v2(p.x, p.z)).collect(), half: thick * 0.5 } }
    }
    pub(crate) fn scaled(&self, scale: Vec3) -> Shape {
        let (x, z) = (scale.x.abs(), scale.z.abs());
        let mean = (x + z) * 0.5;
        let each = |points: &[V2]| points.iter().map(|p| v2(p.x * x, p.z * z)).collect();
        match &self.shape {
            Shape::Box { half } => Shape::Box { half: v2(half.x * x, half.z * z) },
            Shape::Round { radius } => Shape::Round { radius: radius * mean },
            Shape::Poly { points } => Shape::Poly { points: each(points) },
            Shape::Line { points, half } => Shape::Line { points: each(points), half: half * mean },
        }
    }
}

/// `solids_from_models!` leaves this one alone: an arch, a carport, a rug, something high up.
#[derive(Component, Clone, Copy, Default, Debug)]
pub struct Passable;

/// What has happened. Read it with `MessageReader<WaysNews>`.
#[derive(Message, Clone, Copy, PartialEq, Debug)]
pub enum WaysNews {
    Arrived(Entity),
    /// Nothing has helped for some seconds. It goes on trying; the game may send it elsewhere, or shoot the
    /// enemy who stands in the way.
    Stuck(Entity, Reason),
    /// It gets on again.
    Free(Entity),
}
impl WaysNews {
    pub fn entity(&self) -> Entity {
        match self {
            WaysNews::Arrived(who) | WaysNews::Stuck(who, _) | WaysNews::Free(who) => *who,
        }
    }
}

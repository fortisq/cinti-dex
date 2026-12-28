//! Everybody who moves on the ground gets where they were sent, looks sensible on the way and is never stuck
//! in silence. Add [`WaysPlugin`], give obstacles a [`Solid`] and whoever moves a [`Mover`], and send them with
//! the resource [`Ways`]. How it is done is in `ways_core`; this crate only connects it to Bevy.
//!
//! ```no_run
//! use bevy::prelude::*;
//! use dex_ways::*;
//!
//! fn main() {
//!     App::new().add_plugins((MinimalPlugins, WaysPlugin::square(150.0))).add_systems(Startup, begin).run();
//! }
//! fn begin(mut commands: Commands, mut ways: ResMut<Ways>) {
//!     commands.spawn((Transform::from_xyz(0.0, 0.0, 0.0), Solid::boxed(8.0, 12.0)));
//!     let tank = commands.spawn((Transform::from_xyz(-30.0, 0.0, 0.0), Mover::new(Kind::tank(3.6, 7.0), 1))).id();
//!     ways.send([tank], Vec3::new(30.0, 0.0, 0.0));
//! }
//! ```
#![forbid(unsafe_code)]

mod models;
mod orders;
mod parts;
mod step;

pub use models::solid_for;
pub use orders::Ways;
pub use parts::{Mover, Passable, Solid, WaysNews};
pub use ways_core::{
    self, AreaId, Kind, Reason, Shape, State as Doing, Surface, BRIDGE, GRASS, ICE, MUD, OPEN, ROAD, SHALLOW, WATER,
};

use bevy::prelude::*;

/// Everybody moves in this set, in `Update`. A camera that follows somebody, a turret or a health bar comes
/// `.after(WaysSet)`; then it does not lag behind.
#[derive(SystemSet, Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub struct WaysSet;

/// Add it once. The ground is flat for the ways; the height of whoever moves is that of `height`, or stays
/// as the game sets it.
pub struct WaysPlugin {
    low: Vec2,
    high: Vec2,
    height: Option<fn(f32, f32) -> f32>,
}

impl WaysPlugin {
    /// A map of this many metres from edge to edge, its middle at 0, 0.
    pub fn square(size: f32) -> Self {
        Self::field(Vec2::splat(-size * 0.5), Vec2::splat(size * 0.5))
    }
    /// A map between two corners (x, z).
    pub fn field(low: Vec2, high: Vec2) -> Self {
        WaysPlugin { low, high, height: None }
    }
    /// The height of the ground at x, z: whoever moves gets it as its `translation.y`.
    pub fn height(mut self, height: fn(f32, f32) -> f32) -> Self {
        self.height = Some(height);
        self
    }
}

impl Plugin for WaysPlugin {
    fn build(&self, app: &mut App) {
        app.insert_resource(Ways::new(self.low, self.high, self.height))
            .add_message::<WaysNews>()
            .add_systems(Update, (step::take_solids, step::go).chain().in_set(WaysSet));
        if std::env::var_os("DEX_BRIDGE_PORT").is_some() {
            app.add_systems(Last, step::tell);
        }
    }
}

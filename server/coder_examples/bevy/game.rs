//! What is where
//! rules.rs   phases, orders, shared components, all numbers
//! map.rs     the place, who comes when, a new round, winning and losing
//! camera.rs  looking around, mouse and keys to orders, the first steps
//! units.rs   moving, shooting, damage
//! mind.rs    everybody the player does not steer
//! hud.rs     on-screen text
//! tester.rs  DexPlaytest: facts and actions; acting for a film
use bevy::prelude::*;

mod camera;
mod hud;
mod map;
mod mind;
mod rules;
mod tester;
mod units;

pub struct GamePlugin;
impl Plugin for GamePlugin {
    fn build(&self, app: &mut App) {
        app.world_mut().resource_mut::<crate::DexInput>().takeover = true;
        app.add_plugins((rules::plugin, map::plugin, camera::plugin, units::plugin,
                         mind::plugin, hud::plugin, tester::plugin));
    }
}

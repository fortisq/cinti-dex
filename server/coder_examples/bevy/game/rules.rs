use bevy::prelude::*;

/// Metres, metres per second, seconds between two shots.
pub struct Kind { pub role: &'static str, pub speed: f32, pub health: f32, pub range: f32, pub damage: f32, pub pause: f32 }
pub const TANK: Kind = Kind { role: "tank", speed: 6.0, health: 100.0, range: 28.0, damage: 25.0, pause: 2.0 };
pub const GUARD: Kind = Kind { role: "guard", speed: 3.0, health: 40.0, range: 22.0, damage: 3.0, pause: 0.9 };
pub const TOWER: Vec3 = Vec3::new(0.0, 0.0, -20.0);

#[derive(States, Default, Debug, Clone, Copy, PartialEq, Eq, Hash)]
pub enum Phase { #[default] Briefing, Playing, Won, Lost }

/// All a player can do; mouse, keys and the tester write these.
#[derive(Message, Clone, Copy)]
pub enum Order { Start, Move(Vec3), Stop, Again }

/// Goes when a new round begins.
#[derive(Component)]
pub struct Round;
#[derive(Component, Clone, Copy, PartialEq, Eq)]
pub enum Side { Mine, Enemy }
#[derive(Component)]
pub struct Unit { pub kind: &'static Kind, pub health: f32, pub reload: f32 }
/// Where a unit is going. The host reports who has one and does not get there.
pub(crate) use crate::DexGoal as Goal;

pub type Units<'w, 's> = Query<'w, 's, (Entity, &'static Transform, &'static Side), With<Unit>>;

pub fn spot(x: f32, z: f32) -> Vec3 { Vec3::new(x, 0.0, z) }

pub fn plugin(app: &mut App) {
    app.init_state::<Phase>().add_message::<Order>();
}

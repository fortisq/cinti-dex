use bevy::prelude::*;
use crate::hud::{Hud, HudMap, Ring, Row};
use super::rules::*;

// These ids are those of THIS example: use the ids of your game.
pub fn plugin(app: &mut App) {
    app.add_systems(Update, show);
}

/// The truth, every frame.
fn show(mut hud: ResMut<Hud>, units: Query<(Entity, &Transform, &Side, &Unit)>) {
    let mut map = HudMap::new(Vec2::splat(-80.0), Vec2::splat(80.0));
    let (mut mine, mut enemies, mut health) = (0, 0, 0.0);
    for (entity, at, side, unit) in &units {
        let part = unit.health / unit.kind.health;
        let tone = if *side == Side::Mine { mine += 1; health += part / 3.0; "good" } else { enemies += 1; "bad" };
        map.dot(at.translation, tone);
        if *side == Side::Mine { hud.ring(entity, Ring::new(at.translation, 3.5).tone(tone)); }
        if part < 1.0 { hud.unit_bar(entity, at.translation + Vec3::Y * 4.0, part, tone); }
    }
    hud.map("map", map);
    hud.title("goal", "Take the tower");
    hud.rows("goal", [Row::new(format!("{enemies} enemies near")).tone("bad")]);
    hud.value("tanks", health);
    hud.text("tanks_saved", mine); // for the page of the result
    hud.text("enemies_left", enemies);
}

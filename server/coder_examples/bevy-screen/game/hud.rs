use bevy::prelude::*;
use crate::{hud::{Hud, HudClick, HudMap, Ring, Row}, DexFilm};
use super::{camera::Lesson, rules::*};

// DEX draws the screen. These ids are those of THIS example: use the ids of your game.
pub fn plugin(app: &mut App) {
    app.add_systems(Update, (buttons, menus, show.run_if(in_state(Phase::Playing))).chain());
}

fn buttons(mut clicks: MessageReader<HudClick>, mut hud: ResMut<Hud>, mut orders: MessageWriter<Order>) {
    for click in clicks.read() {
        match click.id.as_str() {
            "start" => { orders.write(Order::Start); }
            "resume" => hud.close(),
            "victory_to_menu" | "defeat_to_menu" => { orders.write(Order::Again); }
            _ => {}
        }
    }
}

/// Each phase has its menu. While a menu is open the game stands still.
fn menus(mut hud: ResMut<Hud>, mut time: ResMut<Time<Virtual>>, film: Res<DexFilm>, phase: Res<State<Phase>>,
         keys: Res<ButtonInput<KeyCode>>) {
    if phase.is_changed() && !film.filming {
        match phase.get() {
            Phase::Briefing => hud.screen("main_menu"),
            Phase::Playing => hud.close(),
            Phase::Won => hud.screen("victory"),
            Phase::Lost => hud.screen("defeat"),
        }
    }
    if keys.just_pressed(KeyCode::Escape) && hud.open().is_none() { hud.screen("pause"); }
    if hud.open().is_some() { time.pause(); } else { time.unpause(); }
}

/// The truth, every frame.
fn show(mut hud: ResMut<Hud>, lesson: Res<Lesson>, units: Query<(Entity, &Transform, &Side, &Unit)>) {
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
    hud.text("tanks_saved", mine); // for menus
    hud.text("enemies_left", enemies);
    if let Some((key, step)) = lesson.now().split_once("  ") { hud.prompt(key.trim_matches(['[', ']']), step); }
}

use bevy::prelude::*;
use serde_json::json;
use crate::{DexFilm, DexPlaytest};
use super::{camera::View, map::Plan, mind::{Mind, Mood}, rules::*, units::nearest};

pub fn plugin(app: &mut App) {
    app.add_systems(Update, (act, report));
}

fn act(mut play: ResMut<DexPlaytest>, film: Res<DexFilm>, mut orders: MessageWriter<Order>, mut view: ResMut<View>, units: Units) {
    let mut wanted = std::mem::take(&mut play.inbox);
    if film.filming {
        view.0 = view.0.lerp(nearest(TOWER, 99.0, Side::Enemy, &units).map_or(TOWER, |tank| tank.1), 0.02);
        wanted.push("advance".into());
    }
    for action in wanted {
        orders.write(match action.as_str() {
            "advance" => Order::Move(nearest(TOWER, 60.0, Side::Mine, &units).map_or(TOWER, |foe| foe.1) + Vec3::Z * 13.0),
            "hold" => Order::Stop,
            "look_at_tower" => { view.0 = TOWER; continue }
            _ => continue,
        });
    }
}

/// Only what goes on in the round.
fn report(mut play: ResMut<DexPlaytest>, plan: Res<Plan>, minds: Query<&Mind>,
          units: Query<(&Transform, &Side, &Unit)>) {
    let mood = |wanted: Mood| minds.iter().filter(|mind| mind.mood == wanted).count();
    play.state = json!({
        "objective": "Beat all at the tower",
        "lineup": plan.lineup, "seconds": plan.seconds.round(),
        "my_tanks_health_x_z": units.iter().filter(|(_, side, _)| **side == Side::Mine).map(|(at, _, unit)|
            [unit.health, at.translation.x.round(), at.translation.z.round()]).collect::<Vec<_>>(),
        "enemies": { "calm": mood(Mood::Calm), "alert": mood(Mood::Alert), "act": mood(Mood::Act), "afraid": mood(Mood::Afraid) },
    }).to_string();
    play.actions = [("look_at_tower", "look at the tower"), ("advance", "attack"), ("hold", "stop all tanks")]
        .map(|(name, what)| (name.to_string(), what.to_string())).to_vec();
}

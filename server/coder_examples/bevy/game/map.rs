use bevy::prelude::*;
use std::f32::consts::TAU;
use crate::{model, offer_maps, play_sound, spawn_life, spawn_map, spawn_model, spawn_road, DexDice, DexTint};
use super::{mind::Mind, rules::*};

/// Second, who, x, z: quiet, contact, surprise, peak. Each round takes another line-up.
const LINEUPS: [&[(f32, &Kind, f32, f32)]; 3] = [
    // The tower is held, help comes.
    &[(0.0, &GUARD, -6.0, -15.0), (0.0, &GUARD, 5.0, -17.0), (4.0, &TANK, 12.0, -60.0), (13.0, &TANK, -52.0, 20.0)],
    // It looks empty: they wait on both sides.
    &[(0.0, &GUARD, -30.0, -20.0), (0.0, &TANK, 34.0, -26.0), (5.0, &GUARD, 4.0, -58.0), (12.0, &TANK, -4.0, -62.0)],
    // A patrol comes to you, the strong ones last.
    &[(0.0, &GUARD, 2.0, 0.0), (0.0, &GUARD, -3.0, -4.0), (5.0, &GUARD, 52.0, -10.0), (13.0, &TANK, 54.0, -30.0)],
];

#[derive(Resource, Default)]
pub struct Plan { pub lineup: usize, pub seconds: f32, pub come: usize }

pub fn plugin(app: &mut App) {
    app.init_resource::<Plan>().add_systems(Startup, build).add_systems(OnEnter(Phase::Briefing), new_round)
        .add_systems(Update, (change_phase, (arrive, judge).chain().run_if(in_state(Phase::Playing))));
    offer_maps(app, &["Old Tower"], start_map);
}

/// Tests and films begin any map by its name, from any phase. This game has one. With several, clear the old one away
/// and build the one called `name` here, or every test and every film shows the first map.
fn start_map(world: &mut World, name: &str) {
    if name != "Old Tower" { return; }
    let _ = world.run_system_cached(new_round);
    world.resource_mut::<NextState<Phase>>().set(Phase::Playing);
}

fn build(mut commands: Commands, mut dice: ResMut<DexDice>) {
    spawn_map(&mut commands, "Old Tower", 160.0); // ground, horizon, light and weather of this map
    spawn_road(&mut commands, &[spot(14.0, 80.0), spot(6.0, 0.0), spot(14.0, -80.0)], 7.0, "dirt");
    // One landmark, round it groups of different size, no row.
    spawn_model(&mut commands, "tower", Transform::from_translation(TOWER));
    let wide = model("house").map_or(10.0, |house| house.width.max(house.length) + 2.0);
    for (yard, houses) in [(spot(-40.0, -46.0), 5), (spot(42.0, -56.0), 3), (spot(44.0, 16.0), 2)] {
        for number in 0..houses {
            let turn = Quat::from_rotation_y((number as f32 + dice.range(-0.1, 0.1)) * TAU / houses as f32);
            let out = turn * Vec3::Z * (houses as f32 * wide / TAU + dice.range(6.0, 9.0));
            spawn_model(&mut commands, "house", Transform::from_translation(yard + out).looking_to(out, Vec3::Y));
            for (thing, far) in [(*dice.pick(&["crate", "cart"]), 0.3), ("tree", 1.7)] { // in the yard, behind it
                let at = Transform::from_translation(yard + out * far).with_rotation(turn * turn);
                spawn_model(&mut commands, thing, at);
            }
        }
    }
    spawn_life(&mut commands, Rect::new(-50.0, -70.0, 50.0, 30.0));
}

fn new_round(mut commands: Commands, old: Query<Entity, With<Round>>, mut dice: ResMut<DexDice>, mut plan: ResMut<Plan>) {
    for entity in &old { commands.entity(entity).try_despawn(); }
    dice.new_round();
    *plan = Plan { lineup: dice.lineup(LINEUPS.len()), ..default() };
    for at in [spot(-9.0, 32.0), spot(1.0, 28.0), spot(10.0, 34.0)] { place(&mut commands, &TANK, Side::Mine, at); }
}

fn place(commands: &mut Commands, kind: &'static Kind, side: Side, at: Vec3) -> Entity {
    let colour = if side == Side::Mine { Color::srgb(0.75, 0.85, 1.0) } else { Color::srgb(1.0, 0.8, 0.7) };
    let there = Transform::from_translation(at).looking_to(at - TOWER, Vec3::Y);
    // No model: give its Kind the nearest role of the list, never a bare shape.
    let unit = spawn_model(commands, kind.role, there).unwrap_or_else(|| commands.spawn(there).id());
    commands.entity(unit).insert((Round, side, Unit { kind, health: kind.health, reload: 1.0 }, DexTint(colour)));
    unit
}

fn arrive(mut commands: Commands, time: Res<Time>, mut plan: ResMut<Plan>) {
    plan.seconds += time.delta_secs();
    while let Some(&(second, kind, x, z)) = LINEUPS[plan.lineup].get(plan.come).filter(|next| next.0 <= plan.seconds) {
        plan.come += 1;
        let unit = place(&mut commands, kind, Side::Enemy, spot(x, z));
        let home = if second > 0.0 { TOWER + Vec3::X * 9.0 } else { spot(x, z) };
        commands.entity(unit).insert(Mind { home, about: home, ..default() });
    }
}

fn change_phase(mut orders: MessageReader<Order>, phase: Res<State<Phase>>, mut next: ResMut<NextState<Phase>>) {
    for order in orders.read() {
        match (phase.get(), order) {
            (Phase::Briefing, Order::Start) => next.set(Phase::Playing),
            (Phase::Won | Phase::Lost, Order::Again) => next.set(Phase::Briefing),
            _ => {}
        }
    }
}

fn judge(mut commands: Commands, units: Units, plan: Res<Plan>, mut next: ResMut<NextState<Phase>>) {
    let none = |wanted: Side| units.iter().all(|unit| *unit.2 != wanted);
    let (phase, sound) = if none(Side::Mine) { (Phase::Lost, "lose") }
        else if none(Side::Enemy) && plan.come == LINEUPS[plan.lineup].len() { (Phase::Won, "win") } else { return };
    next.set(phase);
    play_sound(&mut commands, sound);
}

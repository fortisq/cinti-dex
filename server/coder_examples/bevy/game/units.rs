use bevy::prelude::*;
use crate::{burst, burst_towards, DexAim, DexDice, DexFall, DexHit, DexSwing};
use super::{mind::{Mind, Mood}, rules::*};

pub fn plugin(app: &mut App) {
    app.add_systems(Update, (obey, drive, shoot).chain().run_if(in_state(Phase::Playing)));
}

fn obey(mut commands: Commands, mut orders: MessageReader<Order>, units: Units) {
    let mut mine: Vec<_> = units.iter().filter(|unit| *unit.2 == Side::Mine).collect();
    mine.sort_by_key(|unit| unit.1.translation.x as i32);
    for order in orders.read() {
        for (number, (unit, ..)) in mine.iter().enumerate() {
            let beside = spot(number as f32 * 9.0 - 9.0, (number as f32 * 2.0).sin() * 5.0); // no row
            match order {
                Order::Move(to) => { commands.entity(*unit).try_insert(Goal(*to + beside)); }
                Order::Stop => { commands.entity(*unit).try_remove::<Goal>(); }
                _ => {}
            }
        }
    }
}

/// Goes to the goal; who has none turns to the target.
fn drive(mut commands: Commands, time: Res<Time>,
         mut units: Query<(Entity, &mut Transform, &Unit, Option<&Goal>, Option<&DexAim>)>) {
    let delta = time.delta_secs();
    for (entity, mut place, unit, goal, aim) in &mut units {
        let Some(point) = goal.map(|goal| goal.0).or(aim.map(|aim| aim.0)) else { continue };
        let way = (point - place.translation).with_y(0.0);
        if way.length() < 0.5 { commands.entity(entity).try_remove::<Goal>(); continue; }
        place.rotation = place.rotation.slerp(Quat::from_rotation_y(way.x.atan2(way.z)), (3.0 * delta).min(1.0));
        if goal.is_some() { place.translation += way.normalize() * unit.kind.speed * delta; }
    }
}

/// The nearest opponent of a side within reach.
pub fn nearest(from: Vec3, reach: f32, side: Side, units: &Units) -> Option<(Entity, Vec3)> {
    units.iter().filter(|unit| *unit.2 != side).map(|(unit, place, _)| (unit, place.translation))
        .filter(|(_, at)| at.distance(from) < reach).min_by(|a, b| a.1.distance(from).total_cmp(&b.1.distance(from)))
}

fn shoot(mut commands: Commands, time: Res<Time>, mut dice: ResMut<DexDice>, others: Units,
         mut units: Query<(Entity, &Transform, &Side, &mut Unit, Option<&Mind>, Has<Goal>)>) {
    let mut hits = Vec::new();
    for (shooter, eye, side, mut unit, mind, moving) in &mut units {
        unit.reload -= time.delta_secs();
        let Some((target, at)) = nearest(eye.translation, unit.kind.range, *side, &others)
            .filter(|_| mind.is_none_or(|mind| mind.mood == Mood::Act)) else {
            commands.entity(shooter).try_remove::<DexAim>();
            continue;
        };
        commands.entity(shooter).try_insert(DexAim(at)); // the turret follows
        let tank = unit.kind.role == TANK.role;
        if unit.reload > 0.0 || moving && !tank { continue; } // a soldier stands still to shoot
        unit.reload = unit.kind.pause * dice.range(0.9, 1.3); // never all together
        commands.entity(shooter).try_insert(DexSwing); // aims, sounds, warns everybody near
        let size = if tank { 2.0 } else { 0.5 };
        let start = eye.translation + Vec3::Y * 1.6;
        let way = (at + Vec3::Y - start).normalize_or(Vec3::Z);
        burst_towards(&mut commands, "muzzle", start + way * size * 2.0, way, size);
        burst(&mut commands, "sparks", at + Vec3::Y - way, size);
        hits.push((target, unit.kind.damage, at));
    }
    for (target, damage, at) in hits {
        // Nobody falls twice.
        let Some((.., mut unit, _, _)) = units.get_mut(target).ok().filter(|found| found.3.health > 0.0) else { continue };
        unit.health -= damage;
        if unit.health > 0.0 {
            commands.entity(target).try_insert(DexHit); // winces
        } else {
            commands.entity(target).try_insert(DexFall);
            if unit.kind.role == TANK.role { burst(&mut commands, "explosion", at, 6.0); }
        }
    }
}

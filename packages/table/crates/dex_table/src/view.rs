//! The eyes: they sit in the seat, lean closer when one wants to look closely, and never end up in a wall.
use crate::hand::Pointing;
use crate::room::{OfSeat, Setting};
use crate::{Look, Person, Place, Shown, Table, TableCamera};
use bevy::input::mouse::MouseWheel;
use bevy::picking::mesh_picking::ray_cast::{MeshRayCast, MeshRayCastSettings, RayCastVisibility};
use bevy::prelude::*;
use table_core::{Game, Seat};

/// How the eyes are now.
#[derive(Resource, Default)]
pub(crate) struct Eyes {
    seat: Option<Seat>,
    /// 0 sits upright, 1 leans over the table.
    lean: f32,
    wanted: f32,
    /// What one looks at closely.
    over: Vec3,
    /// How much of the way from the table to the eyes is free.
    free: f32,
    look_in: f32,
    drift: Vec2,
}

/// Where the eyes are when they lean over a point.
fn close(place: &Place, seat: Seat, over: Vec3) -> Transform {
    let out = place.turned(seat) * Vec3::Z;
    Transform::from_translation(over + out * 0.20 + Vec3::Y * 0.34).looking_at(over, Vec3::Y)
}

#[allow(clippy::too_many_arguments, clippy::type_complexity)]
pub(crate) fn sit<G: Game>(time: Res<Time<Real>>, look: Res<Look>, table: Res<Table<G>>, mut place: ResMut<Place>, setting: Res<Setting>, pointing: Res<Pointing>, mut eyes: ResMut<Eyes>,
                          mouse: Option<Res<ButtonInput<MouseButton>>>, mut wheel: Option<MessageReader<MouseWheel>>, mut cast: Option<MeshRayCast>,
                          links: Query<&ChildOf>, soft: Query<(), Or<(With<OfSeat>, With<Shown>, With<Person>, With<TableCamera>)>>,
                          mut cameras: Query<(&mut Transform, Option<&mut Projection>), With<TableCamera>>) {
    let Some(round) = table.round() else { return };
    let seat = round.eyes().or(eyes.seat).unwrap_or(0);
    if place.eyes != Some(seat) {
        place.eyes = Some(seat);
        if let Some(held) = place.held.get_mut(seat) {
            *held = true;
        }
    }
    if eyes.seat != Some(seat) {
        *eyes = Eyes { seat: Some(seat), free: 1.0, ..default() };
    }
    let seconds = time.delta_secs().min(0.1);
    let turned: f32 = wheel.as_mut().map_or(0.0, |wheel| wheel.read().map(|one| one.y.signum()).sum());
    if turned != 0.0 && !pointing.blocked {
        eyes.wanted = (eyes.wanted + turned * 0.34).clamp(0.0, 1.0);
    }
    let presses = mouse.as_ref().is_some_and(|mouse| mouse.pressed(MouseButton::Right));
    let goal = if look.steady { 0.0 } else if presses { eyes.wanted.max(0.85) } else { eyes.wanted };
    if let Some(at) = pointing.at {
        let turn = place.turned(seat);
        let at = turn.inverse() * (at - place.top);
        let mut over = turn.inverse() * (eyes.over - place.top);
        if eyes.lean < 0.03 {
            over = at;
        } else if eyes.lean > 0.6 {
            // Whoever points to the edge of the picture looks further that way.
            let far = at - over;
            over += Vec3::new(far.x - far.x.clamp(-0.20, 0.20), 0.0, far.z - far.z.clamp(-0.13, 0.10)) * (seconds * 1.6).min(1.0);
        }
        // Always over something: the board, or the middle of the cloth and not the own hand or lap.
        let board = (turn.inverse() * place.board_half(&G::board()).extend(0.0).xzy()).abs();
        let most = if board.x > 0.0 { Vec4::new(board.x, board.x, board.z, board.z) * 0.6 } else { Vec4::new(place.wide(seat), place.wide(seat), place.reach(seat), if place.trick { 0.0 } else { place.reach(seat) * 0.25 }) * Vec4::new(0.7, 0.7, 0.6, 1.0) };
        over = Vec3::new(over.x.clamp(-most.x, most.y), 0.0, over.z.clamp(-most.z, most.w));
        eyes.over = place.top + turn * over;
    }
    eyes.lean += (goal - eyes.lean) * (1.0 - (-seconds * 7.0).exp());

    let base = place.eyes(seat);
    // Is there a wall between the table and the eyes? The room comes later than the first picture, so this is asked again.
    eyes.look_in -= seconds;
    if let Some(cast) = cast.as_mut().filter(|_| setting.laid && eyes.look_in <= 0.0) {
        eyes.look_in = 1.5;
        let from = place.top + Vec3::Y * 0.32;
        let way = base.translation - from;
        let is_wall = |mut one: Entity| loop {
            if soft.contains(one) {
                return false;
            }
            match links.get(one) {
                Ok(up) => one = up.0,
                Err(_) => return true,
            }
        };
        let settings = MeshRayCastSettings::default().with_visibility(RayCastVisibility::Visible).with_filter(&is_wall);
        let hit = Dir3::new(way).ok().and_then(|way| cast.cast_ray(Ray3d::new(from, way), &settings).first().map(|hit| hit.1.distance));
        eyes.free = hit.map_or(1.0, |hit| ((hit - 0.14) / way.length()).clamp(0.35, 1.0));
    }
    let from = place.top + Vec3::Y * 0.32;
    let mut at = base;
    at.translation = from + (base.translation - from) * eyes.free;
    if eyes.lean > 0.001 {
        let near = close(&place, seat, eyes.over);
        at.translation = at.translation.lerp(near.translation, eyes.lean);
        at.rotation = at.rotation.slerp(near.rotation, eyes.lean);
    }
    // A head is never quite still, and it follows the hand a little.
    if !look.steady {
        let wanted = pointing.at.map_or(Vec2::ZERO, |at| (at - place.top).xz().clamp(Vec2::splat(-0.7), Vec2::splat(0.7)));
        let step = (wanted - eyes.drift) * (1.0 - (-seconds * 2.0).exp());
        eyes.drift += step;
        let side = (place.turned(seat).inverse() * Vec3::new(eyes.drift.x, 0.0, eyes.drift.y)).x;
        let breath = time.elapsed_secs() * 0.9;
        at.translation += at.rotation * Vec3::new(side * 0.030 + breath.sin() * 0.0016, (breath * 0.7).cos() * 0.0020, 0.0);
        at.rotation *= Quat::from_rotation_y(-side * 0.020);
    }
    for (mut camera, lens) in &mut cameras {
        camera.set_if_neq(at);
        if let Some(mut lens) = lens {
            let wanted = look.sight.to_radians();
            if matches!(&*lens, Projection::Perspective(lens) if (lens.fov - wanted).abs() > 0.001 || lens.near > 0.06) {
                if let Projection::Perspective(lens) = &mut *lens {
                    (lens.fov, lens.near) = (wanted, 0.05);
                }
            }
        }
    }
}

pub(crate) fn open_camera(mut commands: Commands, place: Res<Place>) {
    commands.spawn((Camera3d::default(), TableCamera, place.eyes(0)));
}

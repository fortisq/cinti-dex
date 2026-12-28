use bevy::prelude::*;
use crate::{recall, remember, DexCamera};
use super::rules::*;

#[derive(Resource)]
pub struct View(pub Vec3);

/// The first minute: how many steps the player has done.
#[derive(Resource)]
pub struct Lesson(usize);
const STEPS: [&str; 3] = ["[W A S D]  Look at the tower", "[Right click]  Send your tanks there", "[X]  Stop them out of range"];
impl Lesson {
    pub fn now(&self) -> &'static str { STEPS.get(self.0).copied().unwrap_or("") }
}

pub fn plugin(app: &mut App) {
    // Who has learned it all never sees it again.
    app.insert_resource(Lesson(if recall("learned").is_some() { 3 } else { 0 })).insert_resource(View(spot(0.0, 18.0)))
        .add_systems(Update, (look_around, press_keys, (click_ground, learn).run_if(in_state(Phase::Playing))));
}

fn learn(time: Res<Time>, mut lesson: ResMut<Lesson>, view: Res<View>, mut orders: MessageReader<Order>, mut shown: Local<f32>) {
    let mut done = lesson.0.max((view.0.distance(TOWER) < 15.0) as usize);
    for order in orders.read() {
        done = done.max(match order { Order::Move(_) => 2, Order::Stop => 3, _ => 0 });
    }
    if done == 2 { *shown += time.delta_secs(); }
    if *shown > 9.0 { done = 3; }
    if done == 3 && lesson.0 < 3 { remember("learned", true); }
    lesson.0 = done;
}

fn look_around(time: Res<Time>, keys: Res<ButtonInput<KeyCode>>, mut view: ResMut<View>,
               mut camera: Query<&mut Transform, With<DexCamera>>) {
    let held = |key| keys.pressed(key) as i32 as f32;
    let step = spot(held(KeyCode::KeyD) - held(KeyCode::KeyA), held(KeyCode::KeyS) - held(KeyCode::KeyW));
    view.0 = (view.0 + step.normalize_or_zero() * 50.0 * time.delta_secs()).clamp(spot(-70.0, -70.0), spot(70.0, 70.0));
    let offset = Vec3::new(0.0, 28.0, 36.0);
    let part = if time.elapsed_secs() < 0.5 { 1.0 } else { (8.0 * time.delta_secs()).min(1.0) };
    for mut place in &mut camera {
        place.translation = place.translation.lerp(view.0 + offset, part);
        place.look_to(-offset, Vec3::Y);
    }
}

fn press_keys(keys: Res<ButtonInput<KeyCode>>, mut orders: MessageWriter<Order>) {
    for (key, order) in [(KeyCode::Enter, Order::Start), (KeyCode::KeyX, Order::Stop), (KeyCode::KeyR, Order::Again)] {
        if keys.just_pressed(key) { orders.write(order); }
    }
}

fn click_ground(buttons: Res<ButtonInput<MouseButton>>, windows: Query<&Window>,
                camera: Query<(&Camera, &GlobalTransform), With<DexCamera>>, mut orders: MessageWriter<Order>) {
    if !buttons.just_pressed(MouseButton::Right) { return; }
    let (Ok(window), Ok((camera, eye))) = (windows.single(), camera.single()) else { return };
    let Some(pointer) = window.cursor_position() else { return };
    let Ok(ray) = camera.viewport_to_world(eye, pointer) else { return };
    if let Some(point) = ray.plane_intersection_point(Vec3::ZERO, InfinitePlane3d::new(Vec3::Y)) {
        orders.write(Order::Move(point));
    }
}

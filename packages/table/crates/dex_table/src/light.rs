//! What shines and what is dark: a soft light around everything that may be touched, and a soft shade under everything that
//! lies on the table, so that it does not float.
use crate::kit::Craft;
use crate::show::{Gliding, Kind, Rest};
use crate::{shapes, Look, Place, Shown, Table};
use bevy::asset::RenderAssetUsages;
use bevy::light::{NotShadowCaster, NotShadowReceiver};
use bevy::platform::collections::HashMap;
use bevy::prelude::*;
use bevy::render::render_resource::{Extent3d, TextureDimension, TextureFormat};
use table_core::{Board, Game, Id, Spot, Touch};

/// It may be touched now, and lights up.
#[derive(Component, Clone, Copy, Debug)]
pub struct Lit;

/// The soft shapes, made once.
#[derive(Resource)]
pub(crate) struct Soft {
    sheet: Handle<Mesh>,
    /// Around a card, around a piece, on a field, under a piece that stands on a square; each once as an offer and once for what is picked up.
    glow: [[Handle<StandardMaterial>; 2]; 4],
    /// Under a card, under a piece.
    shade: [Handle<StandardMaterial>; 2],
}

/// How far the light goes beyond a card, as a part of its width and height.
const AROUND: Vec2 = Vec2::new(1.42, 1.30);
const SIDE: usize = 128;

/// A white picture whose strength comes from where one is, from -1 to 1.
fn picture(craft: &mut Craft, strength: impl Fn(Vec2) -> f32) -> Handle<Image> {
    let mut data = Vec::with_capacity(SIDE * SIDE * 4);
    for number in 0..SIDE * SIDE {
        let at = (Vec2::new((number % SIDE) as f32, (number / SIDE) as f32) + 0.5) / SIDE as f32 * 2.0 - 1.0;
        data.extend([255, 255, 255, (strength(at).clamp(0.0, 1.0) * 255.0) as u8]);
    }
    let size = Extent3d { width: SIDE as u32, height: SIDE as u32, depth_or_array_layers: 1 };
    craft.images.add(Image::new(size, TextureDimension::D2, data, TextureFormat::Rgba8UnormSrgb, RenderAssetUsages::default()))
}

pub(crate) fn make_soft(mut commands: Commands, mut craft: Craft) {
    // The light is strongest at the edge of what it surrounds and fades outwards.
    let ring = |far: f32, wide: f32| if far < 0.0 { (1.0 + far / 0.05).max(0.0) } else { (1.0 - far / wide).max(0.0).powi(2) };
    let card = picture(&mut craft, |at| {
        let half = 1.0 / AROUND;
        ring(shapes::rounded(at, half, 0.06), 0.27)
    });
    let round = picture(&mut craft, |at| ring(at.length() - 0.62, 0.36));
    let field = picture(&mut craft, |at| {
        let far = at.length();
        let ring = (1.0 - ((far - 0.60) / 0.16).abs()).max(0.0).powf(0.7);
        ring.max((1.0 - far / 0.95).max(0.0) * 0.55)
    });
    // A draughtsman fills his square nearly: a ring at his foot would be hidden by himself, so the whole square shines.
    let square = picture(&mut craft, |at| {
        let far = -shapes::rounded(at, Vec2::splat(0.97), 0.05);
        (far / 0.05).clamp(0.0, 1.0) * (0.55 + 0.45 * (1.0 - far / 0.45).clamp(0.0, 1.0))
    });
    let halo = picture(&mut craft, |at| ring(at.length() - 0.80, 0.20));
    let shade_card = picture(&mut craft, |at| {
        let far = shapes::rounded(at, Vec2::splat(0.80), 0.10);
        ((0.18 - far) / 0.24).clamp(0.0, 1.0).powi(2) * 0.62
    });
    let shade_round = picture(&mut craft, |at| ((1.0 - at.length()) / 0.42).clamp(0.0, 1.0).powi(2) * 0.72);
    let mut made = |picture: &Handle<Image>, colour: Color, bias: f32| {
        craft.materials.add(StandardMaterial { base_color: colour, base_color_texture: Some(picture.clone()), unlit: true, alpha_mode: AlphaMode::Blend, depth_bias: bias, fog_enabled: false, ..default() })
    };
    let glow = [(&card, &card), (&round, &round), (&field, &field), (&square, &halo)].map(|(offer, taken)| [made(offer, OFFER, 2.0), made(taken, TAKEN, 3.0)]);
    let shade = [&shade_card, &shade_round].map(|picture| made(picture, Color::srgba(0.0, 0.0, 0.0, 0.85), 1.0));
    let sheet = craft.meshes.add(shapes::sheet());
    commands.insert_resource(Soft { sheet, glow, shade });
}

/// Brighter than white paper: gold on dark wood would else turn olive.
const OFFER: Color = Color::linear_rgba(1.95, 0.78, 0.06, 0.85);
const TAKEN: Color = Color::linear_rgba(1.5, 1.35, 1.05, 1.0);

/// The offers breathe, so that one sees them without looking for them.
pub(crate) fn breathe(time: Res<Time<Real>>, look: Res<Look>, soft: Option<Res<Soft>>, table: Res<crate::TableScreen>, mut materials: ResMut<Assets<StandardMaterial>>) {
    let Some(soft) = soft.filter(|_| !look.steady && table.ended.is_none()) else { return };
    let strong = 0.68 + 0.24 * (time.elapsed_secs() * 3.2).sin();
    for glow in &soft.glow {
        if let Some(mut material) = materials.get_mut(&glow[0]) {
            material.base_color = OFFER.with_alpha(strong);
        }
    }
}

/// A light of its own on the table: a field, a pile.
#[derive(Component)]
pub(crate) struct SpotLit(Spot);

/// Marks what may be touched and lets it shine.
#[allow(clippy::type_complexity, clippy::too_many_arguments)]
pub(crate) fn light_up<G: Game>(mut commands: Commands, table: Res<Table<G>>, look: Res<Look>, place: Res<Place>, soft: Option<Res<Soft>>,
                               shown: Query<(Entity, &Shown, &Rest, Has<Lit>)>, glows: Query<(Entity, &ChildOf, &MeshMaterial3d<StandardMaterial>), With<GlowOf>>, spots: Query<(Entity, &SpotLit)>) {
    let mut lit = if look.lights { table.lit() } else { Vec::new() };
    let picked = table.round().map(|round| round.picked().to_vec()).unwrap_or_default();
    lit.extend(picked.iter().filter(|one| !lit.contains(one)).copied().collect::<Vec<_>>());
    let squares = matches!(G::board(), Board::Grid(_));
    for (entity, Shown(id), rest, is) in &shown {
        let touch = Touch::Thing(*id);
        let should = lit.contains(&touch);
        if !should {
            if is {
                commands.entity(entity).remove::<Lit>();
                glows.iter().filter(|one| one.1 .0 == entity).for_each(|one| commands.entity(one.0).despawn());
            }
            continue;
        }
        let Some(soft) = &soft else {
            commands.entity(entity).insert(Lit);
            continue;
        };
        let card = rest.kind == Kind::Card;
        let square = squares && !card && matches!(table.picture().spot(*id), Spot::Field(_));
        let surface = &soft.glow[if card { 0 } else if square { 3 } else { 1 }][picked.contains(&touch) as usize];
        let mut known = glows.iter().filter(|one| one.1 .0 == entity);
        if let Some(glow) = known.next() {
            if glow.2 .0 != *surface {
                commands.entity(glow.0).insert(MeshMaterial3d(surface.clone()));
            }
        } else if !is {
            commands.entity(entity).insert(Lit);
            let own = rest.to.scale.x.max(0.01);
            // Below a card, just above the board at the foot of a piece. A die turns, so its light stays with the table.
            // In a hand it lies behind all cards: between them it would shine on the next one.
            let (size, high) = if card { (place.card * AROUND, if rest.held.is_some() { -rest.deep - 0.0045 } else { -0.0006 }) } else if square { (Vec2::splat(place.field * 0.97), 0.0012) } else { (Vec2::splat(rest.size.x * 2.0 / 0.60), 0.0016) };
            let under = Transform { translation: Vec3::Y * high / own, scale: Vec3::new(size.x / if card { 1.0 } else { own }, 1.0, size.y / if card { 1.0 } else { own }), ..default() };
            if rest.kind != Kind::Die {
                commands.spawn((GlowOf, Mesh3d(soft.sheet.clone()), MeshMaterial3d(surface.clone()), under, NotShadowCaster, NotShadowReceiver, ChildOf(entity)));
            }
        }
    }
    let Some(soft) = soft else { return };
    let mut wanted: Vec<Spot> = lit.iter().filter_map(|touch| if let Touch::Spot(spot) = touch { Some(*spot) } else { None }).collect();
    // The foot of a die shines like a field.
    wanted.retain(|spot| *spot != Spot::Away);
    for (entity, SpotLit(spot)) in &spots {
        if let Some(at) = wanted.iter().position(|one| one == spot) {
            wanted.swap_remove(at);
        } else {
            commands.entity(entity).despawn();
        }
    }
    let board = G::board();
    for spot in wanted {
        let rest = place.rest(&board, spot, 0, 1);
        let field = matches!(spot, Spot::Field(_));
        let size = if field { Vec2::splat(place.field * 0.94) } else { place.card * place.large(spot) * AROUND };
        let at = Transform { translation: rest.at + Vec3::Y * 0.0012, rotation: rest.turn, scale: Vec3::new(size.x, 1.0, size.y) };
        commands.spawn((SpotLit(spot), Mesh3d(soft.sheet.clone()), MeshMaterial3d(soft.glow[if field { 2 } else { 0 }][0].clone()), at, NotShadowCaster, NotShadowReceiver));
    }
}

/// The light of a thing.
#[derive(Component)]
pub(crate) struct GlowOf;

/// The shade of a thing on the table.
#[derive(Component)]
pub(crate) struct ShadeOf(Id);

/// The shades follow the things, and fade where something is lifted.
#[allow(clippy::type_complexity)]
pub(crate) fn shade<G: Game>(mut commands: Commands, soft: Option<Res<Soft>>, place: Res<Place>, shown: Query<(&Shown, &Rest, &Transform, Has<Gliding>), Without<ShadeOf>>,
                            mut shades: Query<(Entity, &ShadeOf, &mut Transform, &mut Visibility)>, mut known: Local<HashMap<Id, Entity>>) {
    let Some(soft) = soft else { return };
    let board = G::board();
    known.retain(|_, entity| shades.contains(*entity));
    let things: HashMap<Id, (&Rest, &Transform, bool)> = shown.iter().map(|one| (one.0 .0, (one.1, one.2, one.3))).collect();
    for (entity, of, mut at, mut seen) in &mut shades {
        let Some((rest, thing, moves)) = things.get(&of.0) else {
            commands.entity(entity).despawn();
            continue;
        };
        let ground = place.top.y + if on_board(&place, &board, thing.translation) { place.board_high } else { place.cloth_high };
        let high = thing.translation.y - ground - if rest.kind == Kind::Die { rest.size.y * 0.5 } else { 0.0 };
        let there = rest.low && high < 0.05 || *moves && rest.held.is_none() && (0.004..0.05).contains(&high);
        seen.set_if_neq(if there { Visibility::Inherited } else { Visibility::Hidden });
        if there {
            let (size, turn) = if rest.kind == Kind::Card { (Vec2::new(rest.size.x, rest.size.z) * 2.0 / 0.80, thing.rotation) } else { (Vec2::splat(rest.size.x * 2.0 / 0.66), Quat::IDENTITY) };
            let ahead = turn * Vec3::NEG_Z;
            let turn = Quat::from_rotation_y(f32::atan2(-ahead.x, -ahead.z));
            let grow = 1.0 + high.max(0.0) * 5.0;
            // The lamp hangs in the middle, so the shade falls a little outwards.
            let out = (thing.translation - place.top).with_y(0.0) * high.max(0.0) * 0.8;
            at.set_if_neq(Transform { translation: thing.translation.with_y(ground + 0.0007) + out, rotation: turn, scale: Vec3::new(size.x * grow, 1.0, size.y * grow) });
        }
    }
    for (id, (rest, thing, _)) in things {
        known.entry(id).or_insert_with(|| {
            let surface = soft.shade[if rest.kind == Kind::Card { 0 } else { 1 }].clone();
            commands.spawn((ShadeOf(id), Mesh3d(soft.sheet.clone()), MeshMaterial3d(surface), Transform::from_translation(thing.translation), Visibility::Hidden, NotShadowCaster, NotShadowReceiver)).id()
        });
    }
}

fn on_board(place: &Place, board: &Board, at: Vec3) -> bool {
    let half = Vec2::from(board.size()) * place.field * 0.5;
    place.board_high > 0.0 && !board.is_empty() && (at - place.top).xz().abs().cmple(half).all()
}

//! Clicks and drags become touches. A finger never hits exactly: what lies on top under it counts, and beside everything the
//! nearest one that leads on. Only when nothing leads on near by the player hears why it does not go.
use crate::show::{Kind, Rest};
use crate::{Place, Shown, Table};
use bevy::prelude::*;
use bevy::window::PrimaryWindow;
use table_core::{Board, Game, Id, Picked, Spot, Touch};

/// The camera through which one looks at the table.
#[derive(Component, Clone, Copy, Debug, Default)]
pub struct TableCamera;

/// How far beside a thing one may click, in metres.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Reach {
    /// For what leads on.
    pub lit: f32,
    /// For everything else.
    pub other: f32,
}

impl Default for Reach {
    fn default() -> Self {
        Reach { lit: 0.075, other: 0.045 }
    }
}

/// Something under or near the pointer.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Near {
    pub touch: Touch,
    /// How far the pointer is beside it, in metres; 0 is on it.
    pub beside: f32,
    /// How far it is from the eyes.
    pub deep: f32,
}

/// What the pointer does. The host blocks it while the pointer is on a plate of its screen.
#[derive(Resource, Default, Debug)]
pub struct Pointing {
    pub blocked: bool,
    /// What it points at, when that means something.
    pub over: Option<Touch>,
    /// The thing it carries, and where.
    pub carried: Option<(Id, Vec3)>,
    /// Where it meets the table.
    pub at: Option<Vec3>,
    /// Where the button went down, on what, and whether that was taken before.
    down: Option<(Vec2, Touch, bool)>,
    /// What went down would play a move at once: it is played when the button comes up over it, and until then one can think better of it.
    waits: bool,
}

/// The sensible one among these.
pub fn choose(near: &[Near], lit: &[Touch], reach: Reach) -> Option<Touch> {
    let leads = |one: &&Near| lit.contains(&one.touch);
    let first = |one: &&Near, other: &&Near| one.deep.total_cmp(&other.deep);
    let closest = |one: &&Near, other: &&Near| one.beside.total_cmp(&other.beside);
    let on = || near.iter().filter(|one| one.beside <= 0.0);
    let thing = on().filter(|one| matches!(one.touch, Touch::Thing(_))).min_by(first);
    if let Some(thing) = thing.filter(leads) {
        return Some(thing.touch);
    }
    // A field or a pile that waits for something may have something on it.
    if let Some(spot) = on().filter(|one| matches!(one.touch, Touch::Spot(_))).filter(leads).min_by(first) {
        return Some(spot.touch);
    }
    if let Some(thing) = thing {
        return Some(thing.touch);
    }
    near.iter().filter(leads).filter(|one| one.beside <= reach.lit).min_by(closest)
        .or_else(|| on().min_by(first))
        .or_else(|| near.iter().filter(|one| one.beside <= reach.other).min_by(closest))
        .map(|one| one.touch)
}

/// How far a ray passes beside a thing, and how deep.
fn beside(ray: Ray3d, rest: &Rest) -> Option<(f32, f32)> {
    let at = &rest.to;
    if rest.kind == Kind::Card {
        let deep = ray.intersect_plane(at.translation, InfinitePlane3d::new(at.rotation * Vec3::Y))?;
        let flat = at.rotation.inverse() * (ray.get_point(deep) - at.translation);
        let out = (Vec2::new(flat.x, flat.z).abs() - Vec2::new(rest.size.x, rest.size.z)).max(Vec2::ZERO).length();
        return Some((out, deep));
    }
    // A piece: an upright line with a girth.
    let base = at.translation - if rest.kind == Kind::Die { Vec3::Y * rest.size.y * 0.5 } else { Vec3::ZERO };
    let (way, from) = (Vec3::from(ray.direction), ray.origin - base);
    let slant = way.y;
    let flat = 1.0 - slant * slant;
    let high = if flat < 1e-5 { 0.0 } else { (from.y - slant * from.dot(way)) / flat }.clamp(0.0, rest.size.y);
    let deep = (Vec3::Y * high - from).dot(way);
    (deep > 0.0).then(|| ((from + way * deep - Vec3::Y * high).length() - rest.size.x, deep)).map(|(out, deep)| (out.max(0.0), deep))
}

/// How far a ray passes beside a spot on the table.
fn beside_spot(ray: Ray3d, place: &Place, board: &Board, spot: Spot) -> Option<(f32, f32)> {
    let rest = place.rest(board, spot, 0, 1);
    let deep = ray.intersect_plane(rest.at, InfinitePlane3d::new(Vec3::Y))?;
    let flat = rest.turn.inverse() * (ray.get_point(deep) - rest.at);
    let flat = Vec2::new(flat.x, flat.z).abs();
    let out = match (spot, board) {
        (Spot::Field(_), Board::Grid(_)) => (flat - place.field * 0.5).max(Vec2::ZERO).length(),
        (Spot::Field(_), _) => (flat.length() - place.field * 0.45).max(0.0),
        _ => (flat - place.card * place.large(spot) * 0.62).max(Vec2::ZERO).length(),
    };
    Some((out, deep + 0.002))
}

/// What a hand at this point of the picture would touch.
fn found<'a>(ray: Ray3d, place: &Place, board: &Board, lit: &[Touch], shown: impl Iterator<Item = (&'a Shown, &'a Rest)>, carried: Option<Id>) -> Option<Touch> {
    let mut near: Vec<Near> = shown.filter(|(shown, rest)| Some(shown.0) != carried && rest.to.translation.y > place.top.y - 1.0)
        .filter_map(|(shown, rest)| beside(ray, rest).map(|(beside, deep)| Near { touch: Touch::Thing(shown.0), beside, deep })).collect();
    let spots = (0..board.len()).map(Spot::Field).chain(lit.iter().filter_map(|touch| match touch {
        Touch::Spot(spot) if !matches!(spot, Spot::Field(_)) => Some(*spot),
        _ => None,
    }));
    near.extend(spots.filter_map(|spot| beside_spot(ray, place, board, spot).map(|(beside, deep)| Near { touch: Touch::Spot(spot), beside, deep })));
    choose(&near, lit, Reach::default())
}

/// For whoever tests a finished game with a real mouse: where in the picture (0 to 1 from the left and from above) one has to click for
/// what leads on now, how often something was taken back, and how often somebody was hurried.
#[derive(Resource, Clone, Debug, Default, PartialEq)]
pub struct Hands {
    pub reach: Vec<[f32; 2]>,
    pub picked: usize,
    pub took_back: usize,
    pub hurried: usize,
}

pub(crate) fn tell_the_tester<G: Game>(cameras: Query<(&Camera, &GlobalTransform), With<TableCamera>>, place: Res<Place>, shown: Query<(&Shown, &Rest)>, table: Res<Table<G>>,
                                       mut news: MessageReader<crate::TableNews>, mut hands: ResMut<Hands>) {
    hands.took_back += news.read().filter(|one| matches!(one, crate::TableNews::TookBack)).count();
    (hands.hurried, hands.picked) = (table.hurried, table.round().map_or(0, |round| round.picked().len()));
    let (board, lit) = (G::board(), table.lit());
    let Some((camera, at)) = cameras.iter().next() else { return };
    let Some(size) = camera.logical_viewport_size() else { return };
    // Of a card in a fan one sees only a strip: a few places of each thing are tried, until the hand would really take it there.
    let tries = |touch: &Touch| -> Vec<Vec3> {
        match touch {
            Touch::Thing(id) => shown.iter().filter(|(shown, _)| shown.0 == *id).flat_map(|(_, rest)| {
                let up = if rest.kind == Kind::Piece { rest.size.y * 0.5 } else { 0.0 };
                [0.0, -0.7, 0.7, -0.4, 0.4].map(|side| rest.to.translation + rest.to.rotation * Vec3::new(rest.size.x * side, up, 0.0))
            }).collect(),
            Touch::Spot(spot) => vec![place.rest(&board, *spot, 0, 1).at],
            _ => Vec::new(),
        }
    };
    hands.reach = lit.iter().filter_map(|touch| tries(touch).into_iter().find_map(|there| {
        let on = camera.world_to_viewport(at, there).ok().filter(|on| on.cmpgt(Vec2::ZERO).all() && on.cmplt(size).all())?;
        let ray = camera.viewport_to_world(at, on).ok()?;
        (found(ray, &place, &board, &lit, shown.iter(), None) == Some(*touch)).then(|| (on / size).to_array())
    })).take(12).collect();
}

/// Over the middle of the table, where cards are laid, and not over its near edge, where the own hand is.
fn on_table(place: &Place, at: Vec3) -> bool {
    let flat = place.turned(place.eyes.unwrap_or(0)).inverse() * (at - place.top);
    flat.x.abs() < place.half.x && -flat.z < place.half.y && flat.z < place.half.y * 0.55
}

#[allow(clippy::too_many_arguments)]
pub(crate) fn take_clicks<G: Game>(mouse: Option<Res<ButtonInput<MouseButton>>>, windows: Query<&Window, With<PrimaryWindow>>,
                                  cameras: Query<(&Camera, &GlobalTransform), With<TableCamera>>, place: Res<Place>, shown: Query<(&Shown, &Rest)>,
                                  mut table: ResMut<Table<G>>, mut pointing: ResMut<Pointing>) {
    let Some(mouse) = mouse else { return };
    let looking = || {
        let cursor = windows.iter().next()?.cursor_position()?;
        let (camera, at) = cameras.iter().next()?;
        Some((cursor, camera.viewport_to_world(at, cursor).ok()?))
    };
    let Some((cursor, ray)) = looking().filter(|_| !pointing.blocked) else {
        (pointing.over, pointing.at, pointing.carried) = (None, None, None);
        if !mouse.pressed(MouseButton::Left) {
            (pointing.down, pointing.waits) = (None, false);
        }
        return;
    };
    pointing.at = ray.plane_intersection_point(place.top, InfinitePlane3d::new(Vec3::Y));
    let board = G::board();
    let lit = table.lit();
    let carried = pointing.carried.map(|one| one.0);
    let found = found(ray, &place, &board, &lit, shown.iter(), carried);

    // One's own cards rise under the pointer at any time, everything else only when it leads on.
    let mine = |touch: &Touch| matches!(touch, Touch::Thing(id) if shown.iter().any(|(shown, rest)| shown.0 == *id && rest.held.is_some() && rest.held == place.eyes));
    pointing.over = found.filter(|touch| lit.contains(touch) || mine(touch));

    if mouse.just_pressed(MouseButton::Left) {
        pointing.down = None;
        if let Some(touch) = found {
            let taken = table.round().is_some_and(|round| round.picked().contains(&touch));
            pointing.down = Some((cursor, touch, taken));
            pointing.waits = !taken && table.completes(touch);
            if !taken && !pointing.waits {
                table.touch(touch);
            }
        }
    }
    let Some((from, touch, taken)) = pointing.down else { return };
    if let (Touch::Thing(id), Some(at)) = (touch, pointing.at) {
        // A card that needs no goal is laid somewhere on the table; a stone that one only touches stays where it is.
        let picked = if pointing.waits { matches!(table.picture().spot(id), Spot::Hand(_)) } else { table.round().is_some_and(|round| round.picked().last() == Some(&touch)) };
        if mouse.pressed(MouseButton::Left) && picked && (carried.is_some() || from.distance(cursor) > 9.0) {
            pointing.carried = Some((id, at));
        }
    }
    if mouse.just_released(MouseButton::Left) {
        pointing.down = None;
        let carried = pointing.carried.take();
        if std::mem::take(&mut pointing.waits) {
            // Let go over it, or carried out onto the table. Back over the own hand and beside the table it was only a thought.
            let laid = carried.is_some() && !found.is_some_and(|other| mine(&other)) && pointing.at.is_some_and(|at| on_table(&place, at));
            if laid || carried.is_none() && found == Some(touch) {
                table.touch(touch);
            }
        } else if carried.is_some() {
            // Let go over something: there it goes. Beside everything it goes back.
            if found.is_none_or(|other| !matches!(table.touch(other), Picked::Played | Picked::More)) {
                table.let_go();
            }
        } else if taken && found == Some(touch) {
            table.touch(touch);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn card(right: f32) -> Rest {
        Rest { to: Transform::from_xyz(right, 0.0, 0.0), size: Vec3::new(0.035, 0.0004, 0.049), kind: Kind::Card, held: None, low: true, deep: 0.0 }
    }

    #[test]
    fn a_ray_knows_how_far_it_misses() {
        let down = |right: f32| Ray3d::new(Vec3::new(right, 1.0, 0.0), Dir3::NEG_Y);
        assert_eq!(beside(down(0.02), &card(0.0)).map(|one| one.0), Some(0.0));
        assert!((beside(down(0.055), &card(0.0)).expect("it is before the eyes").0 - 0.02).abs() < 0.0001);
        // A tall piece is hit at its head as well as at its foot.
        let king = Rest { to: Transform::IDENTITY, size: Vec3::new(0.016, 0.088, 0.016), kind: Kind::Piece, held: None, low: true, deep: 0.0 };
        let across = Ray3d::new(Vec3::new(0.01, 0.08, 1.0), Dir3::NEG_Z);
        assert_eq!(beside(across, &king).map(|one| one.0), Some(0.0));
        assert!(beside(Ray3d::new(Vec3::new(0.0, 0.2, 1.0), Dir3::NEG_Z), &king).expect("it is before the eyes").0 > 0.09);
    }
}

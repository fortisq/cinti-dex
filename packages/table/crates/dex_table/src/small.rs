//! The small things of the game: what stands at the rim of the table, what hangs on the wall, and the animal that lives there. Whoever sits
//! at seat 0 sees each of them, and none lies where cards, pieces and hands go. What a thing is good for, its size alone tells.
use crate::room::Furniture;
use crate::{Host, Look, Place};
use bevy::prelude::*;
use std::f32::consts::TAU;
use table_core::{Board, Game};

/// A clock, a picture, a calendar: flat, and too small to stand on the floor.
pub(crate) fn hangs(size: Vec3) -> bool {
    size.z < 0.16 && size.z < size.x.min(size.y) * 0.4 && (0.15..1.2).contains(&size.y) && size.x < 1.7
}

/// A cup, a note pad, a candle.
fn is_small(size: Vec3) -> bool {
    size.y < 0.36 && size.x.max(size.z) < 0.42 && !hangs(size)
}

/// The roles the table needs itself.
pub(crate) fn taken(look: &Look) -> [&'static str; 9] {
    [look.table, look.chair, look.board, look.die, look.chip, "wall", "window", "floor", "lamp"]
}

/// "queen" and "white-queen": models of the game for its pieces.
fn is_piece<G: Game>(role: &str) -> bool {
    G::PIECES.iter().any(|piece| role == *piece || role.strip_suffix(piece).is_some_and(|side| side.ends_with('-') && G::SIDES.contains(&side.trim_end_matches('-'))))
}

/// Where something as large as this may stand, from the middle of the table: between two who sit side by side, or at the corners beside a board.
/// What is nearest to whoever looks comes first.
fn rim(place: &Place, board: &Board, wide: f32) -> Vec<Vec2> {
    let r = wide * 0.5;
    let used = if board.is_empty() { Vec2::ZERO } else { (Vec2::from(board.size()) * place.field * 0.5).max(place.board_half(board)) };
    let ways: Vec<f32> = match place.seats {
        // The taken pieces lie beside the board, from the near right corner of each seat on: the other two corners are free.
        _ if used != Vec2::ZERO => vec![-0.125, 0.375],
        // A long row of piles reaches to both sides.
        1 if place.piles > 4 => vec![0.5],
        2 if place.piles > 4 => Vec::new(),
        0 | 1 => vec![-0.25, 0.25, 0.5],
        // Where many sit, the won cards and the chips of everybody lie there.
        many if many > 3 => Vec::new(),
        many => (0..many).map(|seat| -(seat as f32 + 0.5) / many as f32).collect(),
    };
    let mut free: Vec<Vec2> = ways.into_iter().map(|part| {
        let out = Quat::from_rotation_y(part * TAU) * Vec3::Z;
        out.xz() * (place.reach_to(out) - r - 0.05)
    }).filter(|at| {
        let beside = used == Vec2::ZERO || at.x.abs() - r > used.x + 0.01 || at.y.abs() - r > used.y + 0.01;
        beside && place.elsewhere.iter().all(|one| one.1.distance(*at) > r + 0.15)
    }).collect();
    free.sort_by(|one, other| other.y.total_cmp(&one.y).then(one.x.total_cmp(&other.x)));
    free
}

/// Puts the small things of the game onto the table, each only once, the widest first.
pub(crate) fn set_out<G: Game>(commands: &mut Commands, host: &Host, look: &Look, place: &Place) {
    let own = taken(look);
    let mut things: Vec<(&'static str, Vec3)> = (host.things)().into_iter().filter(|role| !own.contains(role) && !is_piece::<G>(role))
        .filter_map(|role| (host.size)(role).map(|size| (role, size))).filter(|one| is_small(one.1)).collect();
    things.sort_by(|one, other| other.1.x.max(other.1.z).total_cmp(&one.1.x.max(one.1.z)).then(one.0.cmp(other.0)));
    let mut used: Vec<Vec2> = Vec::new();
    for (number, (role, size)) in things.into_iter().enumerate() {
        let Some(at) = rim(place, &G::board(), size.x.max(size.z)).into_iter().find(|at| used.iter().all(|one| one.distance(*at) > 0.2)) else { return };
        used.push(at);
        let there = Transform::from_translation(place.top + Vec3::new(at.x, place.cloth_high, at.y)).with_rotation(Quat::from_rotation_y([0.22, -0.30, 0.12][number % 3]));
        if let Some(entity) = (host.model)(commands, role, there) {
            commands.entity(entity).insert(Furniture);
        }
    }
}

/// How far to the side something so wide hangs at the back wall: not behind what is high there, not before the window, not on each other.
/// Straight ahead comes last: there is the head of whoever sits opposite, and above it the line that says whose turn it is.
fn free_at_the_wall(wide: f32, taken: &[(f32, f32)]) -> Option<f32> {
    [-0.95, -1.45, 0.42, -0.42, -1.95, 1.95, 0.0].into_iter().find(|at| taken.iter().all(|(middle, other)| (at - middle).abs() > (wide + other) * 0.5 + 0.08))
}

/// Hangs what is flat at the back wall, as high as one hangs it and still sees it whole from seat 0. `taken`: the middle and the width of what is
/// in the way already. `wall`: how far away it is.
pub(crate) fn hang(commands: &mut Commands, host: &Host, look: &Look, place: &Place, wall: f32, mut taken: Vec<(f32, f32)>) {
    let own = self::taken(look);
    let mut things: Vec<(&'static str, Vec3)> = (host.things)().into_iter().filter(|role| !own.contains(role)).filter_map(|role| (host.size)(role).map(|size| (role, size))).filter(|one| hangs(one.1)).collect();
    things.sort_by(|one, other| (other.1.x * other.1.y).total_cmp(&(one.1.x * one.1.y)).then(one.0.cmp(other.0)));
    for (role, size) in things {
        let Some(right) = free_at_the_wall(size.x, &taken) else { return };
        taken.push((right, size.x));
        let at = place.top.with_y(0.0) + Vec3::new(right, height_at(place, wall, size.y), size.z * 0.5 + 0.015 - wall);
        if let Some(entity) = (host.model)(commands, role, Transform::from_translation(at)) {
            commands.entity(entity).insert(Furniture);
        }
    }
}

/// How high the lower edge of something so high hangs.
fn height_at(place: &Place, wall: f32, high: f32) -> f32 {
    let eyes = place.eyes(0);
    let ahead = eyes.forward();
    let steep = ahead.y.asin() + (place.sight * 0.5).to_radians() * 0.93;
    (eyes.translation.y + (eyes.translation.z + wall) * steep.tan() - high).clamp(1.0, 1.75)
}

/// An animal of the game that is no larger than a dog sits there. `on`: the top of something low at the wall, where a cat likes to be.
pub(crate) fn keep_a_pet(commands: &mut Commands, host: &Host, place: &Place, on: Option<(Vec3, f32)>) {
    let Some((role, size)) = (host.animals)().into_iter().filter_map(|role| (host.size)(role).map(|size| (role, size))).find(|one| (0.18..0.95).contains(&one.1.y)) else { return };
    let small = size.y < 0.46;
    let (at, turn) = match on.filter(|(_, wide)| small && size.z < wide + 0.1) {
        Some((top, _)) => (top, 1.15),
        // Beside the chair on the left, where one sees the floor from seat 0.
        None => (place.top.with_y(0.0) + Vec3::new(-place.half.x - 1.02, 0.0, -0.75), 0.75),
    };
    if let Some(pet) = (host.model)(commands, role, Transform::from_translation(at).with_rotation(Quat::from_rotation_y(turn))) {
        commands.entity(pet).insert(Furniture);
        (host.act)(commands, pet, "sit");
    }
}

#[cfg(test)]
mod tests {
    use super::*;
    use table_core::Spot;

    const CUP: Vec3 = Vec3::new(0.16, 0.07, 0.14);
    const PAD: Vec3 = Vec3::new(0.16, 0.04, 0.25);
    const CLOCK: Vec3 = Vec3::new(0.48, 0.48, 0.05);

    #[test]
    fn a_size_tells_what_a_thing_is_good_for() {
        assert!(is_small(CUP) && is_small(PAD) && !is_small(CLOCK) && hangs(CLOCK) && !hangs(CUP));
        assert!(!hangs(Vec3::new(0.9, 2.0, 0.08)), "a door");
        assert!(!is_small(Vec3::new(1.0, 0.95, 1.03)) && !hangs(Vec3::new(1.0, 0.95, 1.03)), "a counter");
    }

    #[test]
    fn small_things_stay_on_the_table_and_off_the_cards() {
        for round in [true, false] {
            for seats in 1..=6 {
                let place = Place { seats, round, held: vec![true; seats], ..default() };
                let free = rim(&place, &Board::None, 0.25);
                assert!(seats > 3 || free.len() >= seats, "{seats} {round}");
                for at in free {
                    let out = Vec3::new(at.x, 0.0, at.y);
                    assert!(out.length() + 0.12 < place.reach_to(out.normalize()), "{seats} {round} {at}");
                    let spots = (0..seats).flat_map(|seat| [Spot::Side(seat), Spot::Front(seat, 0)]).chain([Spot::Pile(0), Spot::Pile(1)]);
                    for spot in spots {
                        let lies = place.rest(&Board::None, spot, 0, 1).at - place.top;
                        assert!(lies.xz().distance(at) > 0.14, "{spot:?} lies at {lies}, {seats} {round} {at}");
                    }
                }
            }
        }
    }

    #[test]
    fn a_clock_hangs_in_sight() {
        for cards in [true, false] {
            let place = Place { cards, ..default() };
            let low = height_at(&place, 2.5, CLOCK.y);
            assert!((1.0..1.75).contains(&low), "{low}");
            let eyes = place.eyes(0);
            let seen = eyes.rotation.inverse() * (Vec3::new(-0.95, low + CLOCK.y * 0.5, -2.5) - eyes.translation);
            assert!((seen.y / -seen.z).abs() < (place.sight * 0.5).to_radians().tan(), "its middle is in the picture");
        }
        // Beside a high shelf on the left and the window on the right.
        let taken = [(-1.9, 1.2), (1.35, 1.0)];
        let at = free_at_the_wall(CLOCK.x, &taken).expect("there is room");
        assert!((at + 1.9).abs() > 0.9 && (at - 1.35).abs() > 0.78, "{at}");
    }
}

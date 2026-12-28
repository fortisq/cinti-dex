//! The things on the table: what they look like, where they rest, and how they move.
use crate::deck::{Deck, THICK};
use crate::hand::Pointing;
use crate::kit::{Craft, Kit};
use crate::room::Setting;
use crate::{Host, Lit, Look, Person, Place, Resting, Shows, Table};
use bevy::platform::collections::HashMap;
use bevy::prelude::*;
use std::f32::consts::{FRAC_PI_2, PI, TAU};
use table_core::{Board, Game, Id, Seat, Spot, Step, Things, What};

/// This is a thing of the table.
#[derive(Component, Clone, Copy, Debug, PartialEq, Eq)]
pub struct Shown(pub Id);

/// It is on its way.
#[derive(Component, Clone, Copy, Debug)]
pub struct Gliding {
    pub from: Transform,
    pub to: Transform,
    pub seconds: f32,
    pub passed: f32,
    /// How high it is lifted on the way, in metres.
    pub lift: f32,
    /// How often it tumbles on the way: a die.
    pub tumbles: f32,
    /// It swings to this side and back: a card that is shuffled.
    pub aside: Vec3,
}

/// Where a thing belongs, and what the light and a finger need to know about it.
#[derive(Component, Clone, Copy, Debug)]
pub(crate) struct Rest {
    pub to: Transform,
    /// Half of its width and depth, and its height.
    pub size: Vec3,
    pub kind: Kind,
    /// It is in the hand of a seat that holds its cards up.
    pub held: Option<Seat>,
    /// It lies on the table itself and not on another thing.
    pub low: bool,
    /// How far behind it the last card of the same hand is.
    pub deep: f32,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) enum Kind {
    Card,
    Piece,
    Die,
}

/// What it is dressed as. Whoever looks must not see what a hidden thing is, from no side: a card has its back on both sides, a piece is
/// an empty tile and a die has no eyes.
#[derive(Component, Clone, Copy, Debug, PartialEq)]
pub struct Dressed {
    what: What,
    held: bool,
    hidden: bool,
}

impl Dressed {
    /// What one could read on it; `None`: nothing.
    pub fn shows(&self) -> Option<What> {
        (!self.hidden).then_some(self.what)
    }
}

/// A model of the game stands for this piece; its size is that one.
#[derive(Component, Clone, Copy)]
pub(crate) struct Sized(Vec3);

/// A shape of the package for a kind of piece: its name, half its width and its height on a field of five centimetres.
pub(crate) fn shape_of(kind: &str, all: &[&str]) -> (&'static str, f32, f32) {
    let has = |word: &str| kind.contains(word);
    let draughts = all.iter().any(|one| one.contains("man") || one.contains("draught") || one.contains("checker"));
    match kind {
        _ if draughts && (has("king") || has("queen") || has("dame")) => ("crowned", 0.0195, 0.0165),
        _ if has("man") || has("draught") || has("checker") || has("disc") || has("counter") => ("man", 0.0195, 0.0095),
        _ if has("king") => ("king", 0.0165, 0.088),
        _ if has("queen") => ("queen", 0.0160, 0.078),
        _ if has("bishop") => ("bishop", 0.0145, 0.066),
        _ if has("knight") => ("knight", 0.0150, 0.058),
        _ if has("rook") || has("castle") || has("tower") => ("rook", 0.0150, 0.050),
        _ if has("pawn") && all.iter().any(|one| one.contains("king")) => ("pawn", 0.0130, 0.046),
        _ if has("stone") || has("pebble") => ("stone", 0.0170, 0.0085),
        _ if has("cross") || kind == "x" => ("cross", 0.0190, 0.0070),
        _ if has("ring") || has("nought") || has("circle") || kind == "o" => ("ring", 0.0190, 0.0070),
        _ if has("meeple") || has("person") || has("farmer") => ("meeple", 0.0130, 0.026),
        _ if has("wall") || has("block") || has("crate") => ("block", 0.0215, 0.0200),
        _ if has("tile") || written(kind).chars().count() < 3 || all.iter().any(|one| *one != kind && shape_of(one, &[]).0 == "peg") && strange(kind) => TILE,
        _ => ("peg", 0.0125, 0.036),
    }
}

/// Flat, with what it is called written on it: numbers, letters, and pieces of which the package has no shape.
const TILE: (&str, f32, f32) = ("tile", 0.0185, 0.0080);

/// No shape of the package is meant by this name. A single one is a peg; several would all be the same peg.
fn strange(kind: &str) -> bool {
    !["pawn", "peg", "token", "marker", "piece", "figure"].iter().any(|word| kind.contains(word)) && shape_of(kind, &[]).0 == "peg"
}

/// What stands on a tile: a number as a number, everything else in capital letters.
pub(crate) fn written(kind: &str) -> String {
    const NUMBERS: [&str; 13] = ["zero", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "eleven", "twelve"];
    if let Some(number) = NUMBERS.iter().position(|word| *word == kind) {
        return number.to_string();
    }
    let name = kind.strip_prefix("tile").or(kind.strip_suffix("tile")).unwrap_or(kind).trim_matches(['-', '_', ' ']);
    name.to_uppercase().chars().map(|sign| if sign == '_' || sign == ' ' { '-' } else { sign }).filter(|sign| crate::signs::ORDER.contains(*sign)).take(9).collect()
}

/// Everything lies where the picture says, and what has just moved glides there.
#[allow(clippy::too_many_arguments, clippy::type_complexity)]
pub(crate) fn lay_things<G: Game>(mut commands: Commands, table: Res<Table<G>>, look: Res<Look>, host: Res<Host>, mut place: ResMut<Place>, setting: Res<Setting>,
                                 mut shows: MessageReader<Shows>, mut shown: Query<(Entity, &Shown, &Transform, &mut Rest, &Dressed, Option<&mut Gliding>, Option<&Sized>)>,
                                 mut tools: Option<(ResMut<Kit>, ResMut<Deck>)>, mut craft: Option<Craft>, mut fresh: Local<u32>, mut sat: Local<Option<Seat>>, people: Query<&Person>) {
    let Some(round) = table.round().filter(|_| setting.laid) else { return };
    if *fresh != table.fresh {
        *fresh = table.fresh;
        shown.iter().for_each(|one| commands.entity(one.0).despawn());
        shows.clear();
        return; // They are gone in the next picture, and the new ones come.
    }
    let (things, board) = (table.picture(), G::board());
    arrange(things, &mut place);
    // Somebody else looks from now on, from another chair: nothing turns over before his eyes, it lies right at once.
    let other = std::mem::replace(&mut *sat, place.eyes) != place.eyes;
    let new: Vec<Shows> = shows.read().cloned().collect();
    // Whoever plays with hands reaches for the thing before it moves.
    let reaches = round.log().last().is_some_and(|line| people.iter().any(|person| person.seat == line.seat && round.eyes() != Some(line.seat) && person.has_hands()));
    let known: HashMap<Id, Entity> = shown.iter().map(|one| (one.1 .0, one.0)).collect();
    for id in things.ids() {
        let what = things.what(id);
        let spot = things.spot(id);
        let held = matches!(spot, Spot::Hand(seat) if place.held.get(seat).copied().unwrap_or(false));
        let hidden = things.hides(round.eyes(), id);
        let mine = new.iter().rev().find(|show| match &show.step {
            Step::Go { id: one, .. } | Step::Turn { id: one, .. } | Step::Roll { id: one, .. } | Step::Change { id: one, .. } => *one == id,
            Step::Shuffle { now, .. } => now.iter().any(|one| one.0 == id),
            _ => false,
        });
        let Some((entity, _, at, mut rest, dressed, gliding, sized)) = known.get(&id).and_then(|entity| shown.get_mut(*entity).ok()) else {
            let (entity, sized) = dress::<G>(&mut commands, &host, &look, &place, tools.as_mut(), craft.as_mut(), None, Dressed { what, held, hidden });
            let rest = resting::<G>(things, &board, &place, &look, id, round.eyes(), sized, hidden);
            let mut thing = commands.entity(entity);
            thing.insert((Shown(id), rest, Dressed { what, held, hidden }, rest.to));
            if let Some(size) = sized {
                thing.insert(Sized(size));
            }
            continue;
        };
        let still = gliding.is_none() && mine.is_none();
        // What is turned over keeps its face until it lies there. What is turned up has it before it moves.
        let hidden = hidden && (dressed.hidden || still || other);
        let changed = hidden != dressed.hidden || !hidden && match (dressed.what, what) {
            (What::Die(_), What::Die(_)) => false,
            (one, other) => one != other,
        };
        let mut sized = sized.map(|one| one.0);
        // A card bends more once it is in a hand, but not while it flies there.
        if changed || dressed.held != held && gliding.is_none() && matches!(what, What::Card(_)) {
            let now = Dressed { what, held, hidden };
            sized = dress::<G>(&mut commands, &host, &look, &place, tools.as_mut(), craft.as_mut(), Some(entity), now).1;
            let mut thing = commands.entity(entity);
            thing.insert(now);
            // A model of the game has its own size, an empty tile that of the package.
            if let Some(size) = sized { thing.insert(Sized(size)); } else { thing.remove::<Sized>(); }
        }
        let now = resting::<G>(things, &board, &place, &look, id, round.eyes(), sized, hidden);
        let moved = now.to != rest.to;
        *rest = now;
        if let Some(show) = mine {
            let seconds = if show.quick { table_core::Pace::default().go.min(show.seconds * 3.0) } else { show.seconds };
            let mut way = way(show, id, *at, now, seconds, &place);
            if reaches && !show.quick && seconds > 0.2 && matches!(show.step, Step::Go { .. }) {
                way.passed = -REACHES;
            }
            commands.entity(entity).insert(way);
        } else if other && (held || gliding.is_none()) {
            commands.entity(entity).insert(now.to).remove::<Gliding>();
        } else if let Some(mut gliding) = gliding.filter(|_| moved) {
            gliding.to = now.to;
        }
    }
}

/// Seconds a hand needs to get to a thing.
const REACHES: f32 = 0.24;

/// How a thing gets there: a card in a low bow, a piece set down, a die with two jumps.
fn way(show: &Shows, id: Id, from: Transform, rest: Rest, seconds: f32, place: &Place) -> Gliding {
    let far = from.translation.distance(rest.to.translation);
    let mut way = Gliding { from, to: rest.to, seconds, passed: 0.0, lift: 0.0, tumbles: 0.0, aside: Vec3::ZERO };
    match (&show.step, rest.kind) {
        (Step::Roll { .. }, _) => {
            way.lift = 0.09;
            way.tumbles = 2.0 + (id.0 % 3) as f32;
            way.from.translation = rest.to.translation + place.turned(place.eyes.unwrap_or(0)) * Vec3::new(0.05 - 0.03 * (id.0 % 4) as f32, 0.0, 0.16);
        }
        (Step::Shuffle { now, .. }, _) => {
            let number = now.iter().position(|one| one.0 == id).unwrap_or(0);
            let side = if number % 2 == 0 { 1.0 } else { -1.0 };
            way.aside = Vec3::new(side * place.card.x * 0.62, 0.0, 0.0);
            way.passed = -(number as f32 / now.len().max(1) as f32) * seconds * 0.35;
        }
        // Turning over takes at least half of its width.
        (Step::Turn { .. }, Kind::Card) => way.lift = place.card.x * 0.62,
        (Step::Change { .. }, _) => way.lift = 0.02,
        (_, Kind::Card) => way.lift = if show.quick { 0.05 } else { (far * 0.16).clamp(0.03, 0.10) },
        (_, _) => way.lift = (rest.size.y * 0.55 + 0.022 + far * 0.08).min(0.12),
    }
    way
}

/// Tells the layout how many groups lie before the seats and how many piles there are.
fn arrange(things: &Things, place: &mut ResMut<Place>) {
    let mut fronts: Vec<(Seat, Vec<usize>)> = Vec::new();
    let mut piles = 2;
    let mut in_hand = false;
    for id in things.ids() {
        match things.spot(id) {
            Spot::Front(seat, group) if group < 24 => {
                let at = fronts.iter().position(|one| one.0 == seat).unwrap_or_else(|| {
                    fronts.push((seat, Vec::new()));
                    fronts.len() - 1
                });
                let groups = &mut fronts[at].1;
                groups.resize(groups.len().max(group + 1), 0);
                groups[group] += 1;
            }
            Spot::Pile(pile) => piles = piles.max(pile + 1),
            Spot::Hand(_) => in_hand = true,
            _ => {}
        }
    }
    fronts.sort();
    // A pile that was there once keeps its place, so that nothing else has to move.
    piles = piles.max(place.piles);
    // One card from each hand is a trick. When the hands are empty, the last one stays what it was.
    let single = !fronts.is_empty() && fronts.iter().all(|one| one.1.len() == 1 && one.1[0] <= 1);
    let trick = place.cards && place.seats > 2 && if single { in_hand || place.trick } else { fronts.is_empty() && place.trick };
    if place.trick != trick {
        place.trick = trick;
    }
    if (&place.fronts, place.piles) != (&fronts, piles) {
        (place.fronts, place.piles) = (fronts, piles);
    }
}

/// Where a thing rests in the picture, face up or face down for these eyes.
#[allow(clippy::too_many_arguments)]
fn resting<G: Game>(things: &Things, board: &Board, place: &Place, look: &Look, id: Id, eyes: Option<Seat>, sized: Option<Vec3>, hidden: bool) -> Rest {
    let spot = things.spot(id);
    let what = things.what(id);
    let mut list = things.at(spot);
    if look.sorted && eyes.is_some_and(|seat| spot == Spot::Hand(seat)) {
        list.sort_by_key(|one| { let card = things.card(*one); ([0, 1, 3, 2, 4, 5].get(card.suit as usize).copied().unwrap_or(6), if card.rank == 1 { 14 } else { card.rank }, *one) });
    }
    let number = list.iter().position(|one| *one == id).unwrap_or(0);
    let of = list.len();
    let gone = spot == Spot::Away;
    match what {
        What::Card(_) => {
            let Resting { at, turn } = place.rest(board, spot, number, of);
            let held = match spot { Spot::Hand(seat) if place.held.get(seat).copied().unwrap_or(false) => Some(seat), _ => None };
            let seen = eyes.is_some_and(|seat| things.sees(seat, id));
            let over = match held {
                // Whoever holds it sees its face, unless it is hidden from everybody or shown to the others. While two people
                // change places nobody looks, and the hand that lies before the camera is turned over.
                Some(seat) => !things.sees(seat, id) || eyes != Some(seat) && seen || eyes.is_none() && place.eyes == Some(seat),
                None => !seen,
            };
            let turn = if over { turn * Quat::from_rotation_z(PI) } else { turn };
            let lifted = if over && held.is_none() { Vec3::Y * (THICK + 0.0011) } else { Vec3::ZERO };
            let scale = place.large(spot);
            let to = Transform { translation: at + lifted, rotation: turn, scale: Vec3::splat(if gone { 0.01 } else { scale }) };
            Rest { to, size: Vec3::new(place.card.x * 0.5 * scale, THICK, place.card.y * 0.5 * scale), kind: Kind::Card, held, low: held.is_none() && !gone && (number == 0 || matches!(spot, Spot::Front(..))), deep: if held.is_some() { number as f32 * crate::place::FANNED } else { 0.0 } }
        }
        What::Piece(piece) => {
            let (name, half, tall) = if hidden { TILE } else { shape_of(Look::kind::<G>(piece.kind), G::PIECES) };
            let grow = piece_scale(place, board);
            let (scale, size) = match sized {
                Some(size) => {
                    let fits = (place.field * 0.80 / size.x.max(size.z).max(0.001)).min(place.field * 2.0 / size.y.max(0.001));
                    (fits, Vec3::new(size.x * 0.5, size.y, size.z * 0.5) * fits)
                }
                None => (grow, Vec3::new(half, tall, half) * grow),
            };
            let Resting { at, turn } = place.stand(board, spot, number, of, Vec2::new(size.x * 2.0, size.y));
            // Every side looks to the other one: a knight, a crown.
            let turn = if matches!(spot, Spot::Field(_)) && G::SIDES.len() >= place.seats { Quat::from_rotation_y(place.angle(piece.side as usize)) } else { turn };
            // What is written on it is read from here.
            let turn = if name == "tile" { place.turned(place.eyes.unwrap_or(0)) } else { turn };
            // Only from the side a horse is a horse.
            let turn = if !hidden && Look::kind::<G>(piece.kind).contains("knight") { turn * Quat::from_rotation_y(0.95) } else { turn };
            let to = Transform { translation: at, rotation: turn, scale: Vec3::splat(if gone { 0.01 } else { scale }) };
            Rest { to, size, kind: Kind::Piece, held: None, low: !gone, deep: 0.0 }
        }
        What::Die(shows) => {
            let half = 0.0088 * DIE;
            let Resting { at, turn } = place.stand(board, spot, number, of, Vec2::splat(half * 2.6));
            let to = Transform { translation: at + Vec3::Y * half, rotation: turn * face(shows), scale: Vec3::splat(if gone { 0.01 } else { DIE }) };
            Rest { to, size: Vec3::new(half, half * 2.0, half), kind: Kind::Die, held: None, low: !gone, deep: 0.0 }
        }
    }
}

fn piece_scale(place: &Place, board: &Board) -> f32 {
    if board.is_empty() { 1.0 } else { (place.field / 0.05).clamp(0.45, 1.5) }
}

/// Larger than a real one, so that everybody reads it from the seat.
const DIE: f32 = 1.5;

/// Turns the die of the package so that this number is on top.
pub(crate) fn face(shows: u8) -> Quat {
    match shows {
        2 => Quat::from_rotation_x(-FRAC_PI_2),
        3 => Quat::from_rotation_z(FRAC_PI_2),
        4 => Quat::from_rotation_z(-FRAC_PI_2),
        5 => Quat::from_rotation_x(FRAC_PI_2),
        6 => Quat::from_rotation_x(PI),
        _ => Quat::IDENTITY,
    }
}

/// Gives a thing its looks: a model of the game, else one of the package. Says how large the model of the game is.
#[allow(clippy::too_many_arguments)]
fn dress<G: Game>(commands: &mut Commands, host: &Host, look: &Look, place: &Place, tools: Option<&mut (ResMut<Kit>, ResMut<Deck>)>, craft: Option<&mut Craft>,
                  old: Option<Entity>, now: Dressed) -> (Entity, Option<Vec3>) {
    let _ = place;
    let start = Transform::from_translation(Vec3::NEG_Y * 5.0);
    let whole = old.unwrap_or_else(|| commands.spawn((start, Visibility::default())).id());
    if old.is_some() {
        commands.entity(whole).despawn_related::<Children>();
    }
    let Dressed { what, held, hidden } = now;
    match what {
        What::Card(card) => {
            if let (Some((_, deck)), Some(craft)) = (tools, craft) {
                deck.dress::<G>(commands, craft, whole, card, held, hidden);
            }
        }
        What::Piece(piece) if hidden => {
            // The side everybody may see, and nothing else.
            if let (Some((kit, _)), Some(craft)) = (tools, craft) {
                if let Some(model) = kit.put(commands, craft, TILE.0, Look::side::<G>(piece.side), Transform::IDENTITY) {
                    commands.entity(model).insert(ChildOf(whole));
                }
            }
        }
        What::Piece(piece) => {
            let kind = Look::kind::<G>(piece.kind);
            let role = Look::piece::<G>(piece);
            for role in [role.as_str(), kind] {
                if let Some(size) = (host.size)(role) {
                    if let Some(model) = (host.model)(commands, role, Transform::IDENTITY) {
                        commands.entity(model).insert(ChildOf(whole));
                        return (whole, Some(size));
                    }
                }
            }
            if let (Some((kit, _)), Some(craft)) = (tools, craft) {
                let (name, half, tall) = shape_of(kind, G::PIECES);
                if let Some(model) = kit.put(commands, craft, name, Look::side::<G>(piece.side), Transform::IDENTITY) {
                    commands.entity(model).insert(ChildOf(whole));
                }
                if name == TILE.0 {
                    let sign = kit.sign(commands, craft, &written(kind), Look::side::<G>(piece.side), half, tall);
                    commands.entity(sign).insert(ChildOf(whole));
                }
            }
        }
        What::Die(_) => {
            if let (Some((kit, _)), Some(craft)) = (tools, craft) {
                if let Some(model) = kit.put(commands, craft, if hidden { "blank" } else { look.die }, "bone", Transform::IDENTITY) {
                    commands.entity(model).insert(ChildOf(whole));
                }
            }
        }
    }
    (whole, None)
}

/// From 0 to 1, quickly away and softly down.
fn soft(part: f32) -> f32 {
    let part = part.clamp(0.0, 1.0);
    part * part * (3.0 - 2.0 * part)
}

pub(crate) fn glide(time: Res<Time>, mut commands: Commands, mut all: Query<(Entity, &mut Gliding, &mut Transform)>) {
    for (entity, mut glide, mut at) in &mut all {
        glide.passed += time.delta_secs();
        let part = (glide.passed / glide.seconds.max(0.01)).clamp(0.0, 1.0);
        let along = soft(part);
        let bow = if glide.tumbles > 0.0 {
            // Two jumps, the second a small one.
            if part < 0.62 { (PI * part / 0.62).sin() } else { 0.28 * (PI * (part - 0.62) / 0.38).sin() }
        } else {
            (PI * along).sin()
        };
        at.translation = glide.from.translation.lerp(glide.to.translation, along) + Vec3::Y * (glide.lift * bow) + glide.aside * (PI * part).sin();
        at.rotation = glide.from.rotation.slerp(glide.to.rotation, along);
        if glide.tumbles > 0.0 {
            at.rotation = Quat::from_axis_angle(Vec3::new(0.8, 0.25, 0.55).normalize(), (1.0 - soft((part * 1.15).min(1.0))) * glide.tumbles * TAU) * glide.to.rotation;
        }
        at.scale = glide.from.scale.lerp(glide.to.scale, along);
        if part >= 1.0 {
            *at = glide.to;
            commands.entity(entity).remove::<Gliding>();
        }
    }
}

/// What does not travel stays near its place: it makes room, rises under the pointer, and follows the hand that holds it.
pub(crate) fn settle<G: Game>(time: Res<Time>, table: Res<Table<G>>, place: Res<Place>, pointing: Res<Pointing>, mut all: Query<(&Shown, &Rest, &mut Transform, Has<Lit>), Without<Gliding>>) {
    let picked = table.round().map(|round| round.picked().to_vec()).unwrap_or_default();
    let part = 1.0 - (-time.delta_secs() * 15.0).exp();
    // Only some cards of the own hand may be played: those stand out a little.
    let own = |rest: &Rest| rest.held.is_some() && rest.held == place.eyes;
    let some = all.iter().any(|one| own(one.1) && one.3) && all.iter().any(|one| own(one.1) && !one.3);
    for (shown, rest, mut at, lit) in &mut all {
        let touch = table_core::Touch::Thing(shown.0);
        let mut goal = rest.to;
        if some && lit && own(rest) {
            goal.translation += goal.rotation * Vec3::new(0.0, 0.0, -0.011);
        }
        let (hovered, taken) = (pointing.over == Some(touch), picked.contains(&touch));
        if let Some(point) = pointing.carried.filter(|one| one.0 == shown.0).map(|one| one.1) {
            goal.translation = point + Vec3::Y * if rest.kind == Kind::Card { 0.03 } else { 0.025 };
            if rest.kind == Kind::Card {
                goal.rotation = place.turned(place.eyes.unwrap_or(0)) * Quat::from_rotation_x(0.18);
            }
        } else if hovered || taken {
            let mine = own(rest);
            goal.translation += match rest.kind {
                Kind::Card if mine => goal.rotation * Vec3::new(0.0, 0.006, if taken { -0.034 } else { -0.022 }),
                Kind::Card if rest.held.is_some() => goal.rotation * Vec3::new(0.0, 0.0, -0.024),
                Kind::Card => Vec3::Y * if taken { 0.012 } else { 0.004 },
                _ => Vec3::Y * if taken { 0.016 } else { 0.0 },
            };
        }
        if *at == goal {
            continue;
        }
        let near = at.translation.distance_squared(goal.translation) < 1e-9 && at.rotation.dot(goal.rotation).abs() > 0.99999;
        let next = if near { goal } else {
            Transform { translation: at.translation.lerp(goal.translation, part), rotation: at.rotation.slerp(goal.rotation, part), scale: at.scale.lerp(goal.scale, part) }
        };
        *at = next;
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn a_die_shows_what_was_rolled() {
        // On the die of the package lie 1 on top, 2 in front, 3 at the right, and opposite sides are seven together.
        let sides = [(1, Vec3::Y), (6, Vec3::NEG_Y), (2, Vec3::Z), (5, Vec3::NEG_Z), (3, Vec3::X), (4, Vec3::NEG_X)];
        for (number, side) in sides {
            assert!((face(number) * side).distance(Vec3::Y) < 0.001, "{number}");
        }
    }

    #[test]
    fn pieces_are_known_by_their_names() {
        let chess = ["king", "queen", "rook", "bishop", "knight", "pawn"];
        for kind in chess {
            assert_eq!(shape_of(kind, &chess).0, kind);
        }
        assert_eq!((shape_of("man", &["man", "king"]).0, shape_of("king", &["man", "king"]).0), ("man", "crowned"));
        assert_eq!((shape_of("pawn", &["pawn"]).0, shape_of("anything", &["anything"]).0), ("peg", "peg"));
    }

    #[test]
    fn numbers_and_letters_stand_on_tiles() {
        let all = ["one", "two", "13", "A", "spy", "scout"];
        for (kind, sign) in all.into_iter().zip(["1", "2", "13", "A", "SPY", "SCOUT"]) {
            assert_eq!((shape_of(kind, &all).0, written(kind).as_str()), ("tile", sign));
        }
        assert_eq!((shape_of("7", &["7"]).0, written("tile-7")), ("tile", "7".into()));
        // Beside a pawn a second kind without a shape is no second pawn, and what has a shape keeps it.
        assert_eq!((shape_of("pawn", &["pawn", "castle"]).0, shape_of("castle", &["pawn", "castle"]).0, shape_of("x", &["x", "o"]).0), ("peg", "rook", "cross"));
        assert_eq!((shape_of("fox", &["fox", "goose"]).0, shape_of("pawn", &["pawn", "fox"]).0, shape_of("king", &["king", "fox"]).0), ("tile", "peg", "king"));
    }
}

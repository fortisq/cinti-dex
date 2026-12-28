//! Whoever sits at the table: on the chair, hands on the table or around the cards, the eyes on whoever plays. The hand
//! goes to the thing and takes it along, and the body leans after it.
//!
//! It works on top of whatever the model does by itself, with any skeleton whose bones have names one can read. Bones are
//! bent after the animation of a frame and before the engine works out where everything is.
use crate::show::{Gliding, Rest};
use crate::{Host, Look, Place, Shown, Table, TableScreen};
use bevy::math::Affine3A;
use bevy::prelude::*;
use table_core::{End, Game, Seat};

/// Somebody who sits at a seat.
#[derive(Component, Debug)]
pub struct Person {
    pub seat: Seat,
    /// How high the chair is.
    pub(crate) seat_high: f32,
    /// Above the head, where the name hangs. It follows slowly and only far ways, and stays at the highest, so that it hangs still.
    pub(crate) crown: Option<Vec3>,
    bones: Option<Bones>,
    /// Seconds since it came, and until its bones are looked for again.
    age: f32,
    search_in: f32,
    /// Where the wrists are, as the seat sees it; the right one first.
    wrists: [Option<Vec3>; 2],
    /// Up, to the left: where the head turns.
    gaze: Vec2,
    lean: f32,
    /// How far he has risen from his chair to reach over the table, in metres.
    risen: f32,
    /// 1 has won, -1 has lost.
    mood: f32,
    /// How a bone stood before it was bent, and how it was left: when no animation has moved it since, it is not bent twice.
    bent: Vec<(Entity, Quat, Quat)>,
}

impl Person {
    pub(crate) fn new(seat: Seat, seat_high: f32) -> Self {
        Person { seat, seat_high, crown: None, bones: None, age: 0.0, search_in: 0.0, wrists: [None; 2], gaze: Vec2::ZERO, lean: 0.0, risen: 0.0, mood: 0.0, bent: Vec::new() }
    }
    pub(crate) fn has_hands(&self) -> bool {
        self.bones.as_ref().is_some_and(|bones| bones.arms[0].is_some())
    }
}

#[derive(Debug)]
struct Bones {
    hips: Option<Entity>,
    spine: Option<Entity>,
    neck: Option<Entity>,
    head: Option<Entity>,
    /// The right arm and the left one.
    arms: [Option<Arm>; 2],
}

#[derive(Debug, Clone, Copy)]
struct Arm {
    upper: Entity,
    lower: Entity,
    hand: Entity,
    finger: Option<Entity>,
    thumb: Option<Entity>,
}

/// Only small letters, so that all ways of writing a name look the same.
fn plain(name: &str) -> String {
    name.rsplit(':').next().unwrap_or(name).chars().filter(|sign| sign.is_alphabetic()).collect::<String>().to_lowercase()
}

fn is(name: &str, words: &[&str]) -> bool {
    let helper = ["twist", "roll", "pole", "target", "ctrl", "ik", "end", "nub", "mesh"].iter().any(|word| name.contains(word));
    !helper && words.iter().any(|word| name.contains(word))
}

type Tree<'w, 's> = (Query<'w, 's, (Entity, &'static ChildOf)>, Query<'w, 's, &'static Children>, Query<'w, 's, &'static Name>);

fn find_bones(person: Entity, tree: &Tree) -> Option<Bones> {
    let (links, below, names) = tree;
    let all: Vec<(Entity, String)> = below.iter_descendants(person).filter_map(|one| Some((one, plain(names.get(one).ok()?)))).collect();
    let first = |words: &[&str]| all.iter().filter(|one| is(&one.1, words)).min_by_key(|one| depth(one.0, links)).map(|one| one.0);
    let hips = first(&["hips", "pelvis", "hip"]);
    let mut arms = [None, None];
    let forearms: Vec<Entity> = all.iter().filter(|one| is(&one.1, &["forearm", "lowerarm", "elbow", "armlower"])).map(|one| one.0).collect();
    for lower in forearms.iter().copied().filter(|one| !links.get(*one).is_ok_and(|up| forearms.contains(&up.1 .0))) {
        let Ok((_, up)) = links.get(lower) else { continue };
        let name = |one: Entity| names.get(one).map(|name| plain(name)).unwrap_or_default();
        let of = |root: Entity, words: &[&str]| below.iter_descendants(root).find(|one| is(&name(*one), words));
        let Some(hand) = of(lower, &["hand", "wrist", "fist", "palm"]) else { continue };
        let thumb = below.iter_descendants(hand).filter(|one| is(&name(*one), &["thumb"])).last();
        let finger = of(hand, &["middle"]).or_else(|| of(hand, &["index"])).or_else(|| of(hand, &["finger", "ring"]));
        let arm = Arm { upper: up.0, lower, hand, finger, thumb };
        let slot = if arms[0].is_none() { 0 } else { 1 };
        arms[slot] = Some(arm);
    }
    let spine = first(&["spine", "abdomen", "chest", "torso"]);
    (hips.is_some() || arms[1].is_some()).then(|| Bones { hips, spine, neck: first(&["neck"]), head: first(&["head"]), arms })
}

fn depth(mut one: Entity, links: &Query<(Entity, &ChildOf)>) -> usize {
    let mut count = 0;
    while let Ok((_, up)) = links.get(one) {
        one = up.0;
        count += 1;
        if count > 200 {
            break;
        }
    }
    count
}

/// The skeleton as it stands in this frame, before the engine has worked it out.
struct Body<'a, 'w, 's, 'x, 'y> {
    at: &'a mut Query<'w, 's, &'static mut Transform>,
    links: &'a Query<'x, 'y, (Entity, &'static ChildOf)>,
}

impl Body<'_, '_, '_, '_, '_> {
    fn whole(&self, one: Entity) -> Affine3A {
        let own = self.at.get(one).map_or(Affine3A::IDENTITY, |at| at.compute_affine());
        self.links.get(one).map_or(own, |up| self.whole(up.1 .0) * own)
    }
    fn point(&self, one: Entity) -> Vec3 {
        self.whole(one).translation.into()
    }
    fn turn(&self, one: Entity) -> Quat {
        self.whole(one).to_scale_rotation_translation().1
    }
    fn above(&self, one: Entity) -> Quat {
        self.links.get(one).map_or(Quat::IDENTITY, |up| self.turn(up.1 .0))
    }
    /// Turns a bone to this direction in the world.
    fn set(&mut self, one: Entity, turn: Quat, part: f32) {
        let local = (self.above(one).inverse() * turn).normalize();
        if let Ok(mut at) = self.at.get_mut(one) {
            at.rotation = at.rotation.slerp(local, part).normalize();
        }
    }
    /// Turns a bone by so much, as the world sees it.
    fn bend(&mut self, one: Option<Entity>, by: Quat, bent: &mut Vec<(Entity, Quat, Quat)>) {
        let Some((one, now)) = one.and_then(|one| Some((one, self.at.get(one).ok()?.rotation))) else { return };
        let known = bent.iter().position(|known| known.0 == one).unwrap_or_else(|| {
            bent.push((one, now, now));
            bent.len() - 1
        });
        let base = if now == bent[known].2 { bent[known].1 } else { now };
        if let Ok(mut at) = self.at.get_mut(one) {
            at.rotation = base;
        }
        let turn = by * self.turn(one);
        self.set(one, turn, 1.0);
        bent[known] = (one, base, self.at.get(one).map_or(base, |at| at.rotation));
    }

    /// The wrist goes there, the elbow hangs to `hint`, the fingers point along `ahead` with the thumb at the side of `thumb`.
    fn reach(&mut self, arm: Arm, to: Vec3, hint: Vec3, ahead: Vec3, thumb: Vec3, part: f32) {
        let (shoulder, elbow, wrist) = (self.point(arm.upper), self.point(arm.lower), self.point(arm.hand));
        let (a, b) = (shoulder.distance(elbow), elbow.distance(wrist));
        if a < 0.02 || b < 0.02 {
            return;
        }
        let ways = [arm.finger, arm.thumb].map(|one| one.map(|one| self.point(one) - wrist));
        let hand = self.turn(arm.hand);
        let way = to - shoulder;
        let far = way.length().clamp((a - b).abs() + 0.02, (a + b) * 0.985);
        let along = way.normalize_or(Vec3::NEG_Y);
        let side = (hint - along * hint.dot(along)).normalize_or(Vec3::NEG_Y);
        let cos = ((a * a + far * far - b * b) / (2.0 * a * far)).clamp(-1.0, 1.0);
        let new_elbow = shoulder + along * (a * cos) + side * (a * (1.0 - cos * cos).sqrt());
        let upper = Quat::from_rotation_arc((elbow - shoulder).normalize(), (new_elbow - shoulder).normalize());
        let turned = upper * self.turn(arm.upper);
        self.set(arm.upper, turned, part);
        let (elbow, wrist) = (self.point(arm.lower), self.point(arm.hand));
        let goal = shoulder + along * far;
        let lower = Quat::from_rotation_arc((wrist - elbow).normalize_or(Vec3::Y), (goal - elbow).normalize_or(Vec3::Y));
        let turned = lower * self.turn(arm.lower);
        self.set(arm.lower, turned, part);
        if let [Some(finger), Some(old_thumb)] = ways {
            let turned = frame(ahead, thumb) * frame(finger, old_thumb).inverse() * hand;
            self.set(arm.hand, turned, part);
        }
    }
}

/// The turn whose X looks along `ahead` and whose Y is as near to `side` as it goes.
fn frame(ahead: Vec3, side: Vec3) -> Quat {
    let x = ahead.normalize_or(Vec3::X);
    let y = (side - x * side.dot(x)).normalize_or(x.any_orthonormal_vector());
    Quat::from_mat3(&Mat3::from_cols(x, y, x.cross(y)))
}

/// How far somebody gets up from his chair, when his neck is so far above the table while he leans forward like this.
fn rises(neck: f32, lean: f32) -> f32 {
    // Sitting straight nobody rises, however small he is.
    (CHIN - neck).clamp(0.0, 0.24) * ((lean - 0.06) / 0.16).clamp(0.0, 1.0)
}

/// So far above the table the neck stays when somebody leans over it: the chin, the nose and what is on the table have room below.
const CHIN: f32 = 0.20;
/// How far above the seat the hips are.
const HIPS: f32 = 0.095;
/// So far a head may move under its name.
const NOD: f32 = 0.025;
/// From the wrist to the tips of the fingers.
const FINGERS: f32 = 0.145;
/// So far down a head bends, by angle. The picture is seen from above: a head that hangs lower shows its hair and no face. For cards that
/// are held up the eyes are enough.
const DOWN: f32 = -0.52;
const DOWN_AT_CARDS: f32 = -0.36;

/// Where somebody looks while nothing moves.
#[derive(Clone, Copy, Debug, PartialEq)]
enum Glance {
    Own,
    Middle,
    /// At the one beside him.
    Next,
    /// At whoever plays.
    Turn,
}

/// The eyes stay nowhere for long. Everybody has a time of his own, so that no two heads turn together.
fn wanders(age: f32, seat: Seat, thinks: bool) -> Glance {
    let long = 1.9 + 0.37 * (seat % 5) as f32;
    let count = (age / long) as usize + seat * 3;
    if thinks {
        [Glance::Own, Glance::Middle, Glance::Own, Glance::Own, Glance::Next, Glance::Middle][count % 6]
    } else {
        [Glance::Turn, Glance::Turn, Glance::Own, Glance::Turn, Glance::Middle, Glance::Turn, Glance::Next][count % 7]
    }
}

/// Everybody sits, holds, reaches and looks.
#[allow(clippy::type_complexity, clippy::too_many_arguments)]
pub(crate) fn live<G: Game>(time: Res<Time>, table: Res<Table<G>>, place: Res<Place>, screen: Res<TableScreen>, look: Res<Look>, host: Res<Host>, mut people: Query<(Entity, &mut Person)>,
                           moving: Query<(Entity, &Shown, &Gliding, &Rest)>, tree: Tree, mut at: Query<&'static mut Transform>) {
    let Some(round) = table.round() else { return };
    let seconds = time.delta_secs().min(0.1);
    let (turn, board) = (round.turn(), G::board());
    let actor = round.log().last().map(|line| line.seat);
    // What is on its way now, and slowly enough to be carried.
    let carried = moving.iter().filter(|one| one.2.seconds > 0.2 && one.2.aside == Vec3::ZERO).min_by(|one, other| one.1 .0.cmp(&other.1 .0))
        .and_then(|one| Some((at.get(one.0).ok()?.translation, one.3.size.y)));
    let end = screen.ended.as_ref().and_then(|_| round.end());
    for (entity, mut person) in &mut people {
        let person = &mut *person;
        person.age += seconds;
        if person.bones.is_none() {
            person.search_in -= seconds;
            if person.search_in <= 0.0 && person.age < 20.0 {
                person.search_in = 0.2;
                person.bones = find_bones(entity, &tree);
            }
            if person.bones.is_none() {
                continue;
            }
            // Which arm is the right one, one sees from where it is: whoever looks to +Z has the right hand at -X.
            let body = Body { at: &mut at, links: &tree.0 };
            let whole = body.whole(entity).inverse();
            if let Some(bones) = &mut person.bones {
                let side = |arm: &Option<Arm>| arm.as_ref().map_or(0.0, |arm| whole.transform_point3(body.point(arm.hand)).x);
                if side(&bones.arms[0]) > side(&bones.arms[1]) {
                    bones.arms.swap(0, 1);
                }
            }
        }
        let Some(bones) = &person.bones else { continue };
        let seat = person.seat;
        let turned = place.turned(seat);
        // As the seat sees it: to its right, up from the table, away over the table.
        let there = |right: f32, up: f32, over: f32| place.edge(seat) + turned * Vec3::new(right, up, -over);
        let way = |right: f32, up: f32, over: f32| turned * Vec3::new(right, up, -over);
        let mut body = Body { at: &mut at, links: &tree.0 };

        // The hips come onto the chair.
        if let Some(hips) = bones.hips {
            let wanted = there(0.0, 0.0, -0.215).with_y(person.seat_high + HIPS + person.risen);
            let off = wanted - body.point(hips);
            let part = if person.age < 0.6 { 1.0 } else { 1.0 - (-seconds * 4.0).exp() };
            if off.length() < 3.0 {
                if let Ok(mut root) = body.at.get_mut(entity) {
                    root.translation += off * part;
                }
            }
        }

        let mood = match end {
            Some(End::Draw) | None => 0.0,
            Some(end) => end.result(seat) * 2.0 - 1.0,
        };
        person.mood += (mood - person.mood) * (1.0 - (-seconds * 3.0).exp());
        let holds = place.held.get(seat).copied().unwrap_or(false) && table.picture().count(table_core::Spot::Hand(seat)) > 0;
        let mine = carried.filter(|_| actor == Some(seat));

        // Where the wrists want to be, how the fingers lie, on which side the thumb is.
        // Beside a board they stay off its fields.
        let free = place.reach(seat) - place.board_half(&board).dot((turned * Vec3::Z).xz().abs());
        let rests = (free - 0.165).clamp(-0.03, 0.085);
        let apart = if place.board_high > 0.0 { 0.215 } else { 0.165 };
        let breath = (person.age * 1.3 + seat as f32).sin() * 0.004;
        let mut goals = [
            (there(apart, 0.040 + breath, rests), way(-0.32, -0.14, 1.0), way(-1.0, 0.1, -0.3)),
            (there(-apart, 0.040 - breath, rests), way(0.32, -0.14, 1.0), way(1.0, 0.1, -0.3)),
        ];
        if holds {
            goals[1] = (there(-0.075, 0.067 + breath, 0.045), way(0.80, 0.52, 0.22), way(-0.45, 0.75, -0.45));
        }
        if person.mood > 0.05 {
            let wave = (person.age * 9.0).sin() * 0.03;
            let up = |right: f32| there(right, 0.05 + (0.34 + wave) * person.mood, 0.0);
            goals = [(up(0.24), way(0.1, 1.0, 0.1), way(-1.0, 0.0, 0.0)), (up(-0.24), way(-0.1, 1.0, 0.1), way(1.0, 0.0, 0.0))];
        }
        let mut quick = 6.0;
        let mut lean = -0.02 + 0.03 * (person.age * 0.23 + seat as f32 * 1.7).sin();
        if let Some((thing, tall)) = mine {
            let over = turned.inverse() * (thing - place.edge(seat));
            let fingers = way(-over.x * 0.9 - 0.10, -0.55, 1.0).normalize();
            goals[0] = (thing + Vec3::Y * (tall * 0.75 + 0.012) - fingers * FINGERS, fingers, way(-1.0, 0.15, -0.2));
            quick = 13.0;
            if let Some(arm) = &bones.arms[0] {
                let shoulder = there(0.17, 0.30, -0.2);
                let long = body.point(arm.upper).distance(body.point(arm.lower)) + body.point(arm.lower).distance(body.point(arm.hand));
                lean += ((goals[0].0.distance(shoulder) - long * 0.88) / 0.40).clamp(0.0, 1.0) * 0.62;
            }
        }
        lean -= person.mood.max(0.0) * 0.08;
        person.lean += (lean - person.lean) * (1.0 - (-seconds * 7.0).exp());
        body.bend(bones.spine, Quat::from_axis_angle(turned * Vec3::NEG_X, person.lean), &mut person.bent);
        // Whoever reaches far gets up a little: else his face would lie on the table, and small people would sink into it.
        if let (Some(neck), Some(_)) = (bones.neck.or(bones.head), bones.hips) {
            let rise = rises(body.point(neck).y - person.risen - place.top.y, person.lean);
            if let Ok(mut root) = body.at.get_mut(entity) {
                root.translation.y += rise - person.risen;
            }
            person.risen = rise;
        }

        let part = (person.age / 0.4).min(1.0);
        for (number, arm) in bones.arms.iter().enumerate() {
            let Some(arm) = arm else { continue };
            let (goal, ahead, thumb) = goals[number];
            // Kept as the seat sees it: so a new seat needs no way through the table.
            let goal = turned.inverse() * (goal - place.edge(seat));
            let now = person.wrists[number].map_or(goal, |now| now + (goal - now) * (1.0 - (-seconds * quick).exp()));
            person.wrists[number] = Some(now);
            let side = if number == 0 { 1.0 } else { -1.0 };
            body.reach(*arm, place.edge(seat) + turned * now, way(side * 0.62, -0.72, -0.30), ahead, thumb, part);
        }

        // The eyes follow what moves, else whoever plays; now and then they go to the own cards, to the middle or to somebody else.
        let own = there(0.0, 0.06, if holds { 0.0 } else { 0.35 });
        let face = |of: Seat| if place.eyes == Some(of) { place.eyes(of).translation } else { place.head(of) };
        let seats = round.start().seats();
        let looks_at = match (carried, wanders(person.age, seat, turn == seat)) {
            (Some((thing, _)), _) => thing,
            (None, Glance::Own) => own,
            (None, Glance::Middle) => place.top,
            (None, Glance::Next) if seats > 1 => face((seat + 1) % seats),
            (None, _) if turn != seat => face(turn),
            (None, _) => own,
        };
        if let Some(head) = bones.head.or(bones.neck) {
            if person.age > 1.0 && person.mood < 0.05 {
                let now = body.point(head) + Vec3::Y * if crate::kit::is_real(&look, &host) { 0.19 } else { 0.25 };
                let known = person.crown.get_or_insert(now);
                // A nod or a breath does not move the name, a bent back does.
                let off = now - *known;
                if off.length() > NOD {
                    *known += off * (1.0 - NOD / off.length()) * (seconds * 4.0).min(1.0);
                }
            }
            let from = turned.inverse() * (looks_at - body.point(head) - Vec3::Y * 0.08);
            let left = f32::atan2(-from.x, -from.z).clamp(-1.15, 1.15);
            let up = f32::atan2(from.y, from.xz().length().max(0.05)).clamp(if holds { DOWN_AT_CARDS } else { DOWN }, 0.35) * 0.8 - person.mood.min(0.0).abs() * 0.35 + person.lean.max(0.0) * 0.7;
            person.gaze += (Vec2::new(up, left) - person.gaze) * (1.0 - (-seconds * 5.0).exp());
            let turn_by = |part: f32, up: f32, left: f32| turned * Quat::from_rotation_y(left * part) * Quat::from_rotation_x(up * part) * turned.inverse();
            let gaze = person.gaze;
            body.bend(bones.neck.filter(|_| bones.head.is_some()), turn_by(0.4, gaze.x, gaze.y), &mut person.bent);
            body.bend(Some(head), turn_by(if bones.neck.is_some() && bones.head.is_some() { 0.6 } else { 1.0 }, gaze.x, gaze.y), &mut person.bent);
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn bones_are_known_by_many_names() {
        for (name, words) in [("mixamorig:LeftForeArm", "forearm"), ("LowerArm.L", "lowerarm"), ("Elbow_L", "elbow"), ("lowerarm_r", "lowerarm")] {
            assert!(is(&plain(name), &[words]), "{name}");
        }
        assert!(!is(&plain("lowerarm_twist_01_l"), &["lowerarm"]) && !is(&plain("Head_end"), &["head"]));
    }

    #[test]
    fn nobody_stares_at_one_place() {
        for thinks in [false, true] {
            for seat in 0..6 {
                let seen: Vec<Glance> = (0..300).map(|tenth| wanders(tenth as f32 * 0.1, seat, thinks)).collect();
                assert!(seen.contains(&Glance::Own) && seen.contains(&Glance::Middle) && seen.contains(&Glance::Next), "{seat} {thinks}");
                assert!(seen.chunk_by(|one, next| one == next).all(|same| same.len() <= 80), "{seat} {thinks}");
            }
        }
        // Not everybody at the same moment.
        let turns = |seat| (0..300).filter(move |tenth| wanders(*tenth as f32 * 0.1, seat, false) != wanders(*tenth as f32 * 0.1 + 0.1, seat, false)).collect::<Vec<_>>();
        assert_ne!(turns(1), turns(2));
    }

    #[test]
    fn whoever_reaches_far_gets_up_instead_of_sinking_into_the_table() {
        // A small and a tall one, from upright to as far as one leans: the neck ends above the table, and it goes up and down softly.
        for long in [0.30, 0.38, 0.46] {
            let neck = |lean: f32| -0.08 + long * lean.cos();
            let mut before = 0.0;
            for step in 0..=64 {
                let lean = step as f32 * 0.01;
                let rise = rises(neck(lean), lean);
                assert!((rise - before).abs() < 0.02, "{long} {lean}: {rise} after {before}");
                assert!(lean < 0.25 || neck(lean) + rise > 0.17, "{long} {lean}: {}", neck(lean) + rise);
                before = rise;
            }
            assert_eq!(rises(neck(0.02), 0.02), 0.0);
        }
    }

    #[test]
    fn a_frame_looks_where_it_should() {
        let turn = frame(Vec3::NEG_Z, Vec3::X + Vec3::Z);
        assert!((turn * Vec3::X).distance(Vec3::NEG_Z) < 0.001 && (turn * Vec3::Y).distance(Vec3::X) < 0.001);
    }
}

//! What stands still: the table, the chairs, the board or the cloth, the lamp, and the room around it all.
//!
//! The models of the game come first. Their size is measured once they are there, with a few rays from above: how high the
//! top is, whether it has corners, how high one sits. Then everything else is laid out for exactly this table.
use crate::deck::Deck;
use crate::kit::{Craft, Kit};
use crate::people::Person;
use crate::shapes::{self, BOARD_HIGH, CLOTH_HIGH};
use crate::{small, Host, Look, Place, Stand, Table};
use bevy::light::NotShadowCaster;
use bevy::picking::mesh_picking::ray_cast::{MeshRayCast, MeshRayCastSettings, RayCastVisibility};
use bevy::prelude::*;
use std::f32::consts::{FRAC_PI_2, PI};
use table_core::{Board, Game, Paint, Seat, Spot, What, Who};

/// Furniture of the round that is shown.
#[derive(Component)]
pub(crate) struct Furniture;

/// It belongs to a seat, and whoever looks from there does not see it.
#[derive(Component)]
pub(crate) struct OfSeat(pub Seat);

/// How far the setting of the table is.
#[derive(Resource, Default)]
pub(crate) struct Setting {
    /// The round this was built for, and for how many seats.
    built: Option<(u32, usize)>,
    /// The table was measured, or there is none to measure.
    measured: bool,
    /// Everything stands, the things may be laid out.
    pub laid: bool,
    table: Option<(Entity, Vec3)>,
    chairs: Vec<Entity>,
    waited: f32,
}

/// How long one waits for the models, in seconds.
const PATIENCE: f32 = 3.0;
/// How high a table and a seat are, in metres.
const TABLE: f32 = 0.75;
const SEAT: f32 = 0.45;
/// How far behind the edge of the table one sits.
const BEHIND: f32 = 0.21;

/// A new round with other seats: the furniture is set out anew.
#[allow(clippy::too_many_arguments)]
pub(crate) fn set_the_table<G: Game>(mut commands: Commands, table: Res<Table<G>>, look: Res<Look>, host: Res<Host>, mut place: ResMut<Place>, mut setting: ResMut<Setting>,
                                    old: Query<Entity, With<Furniture>>, mut kit: Option<ResMut<Kit>>, mut deck: Option<ResMut<Deck>>, mut craft: Option<Craft>) {
    let Some(round) = table.round() else { return };
    let seats = round.start().seats();
    // Only the things are new; the furniture stays. A host may have cleared everything away between two rounds.
    if setting.built.is_some_and(|built| built.1 == seats && (built.0 == table.fresh || !old.is_empty())) {
        return;
    }
    if kit.as_ref().is_some_and(|kit| !kit.ready) {
        return;
    }
    if let (Some(kit), Some(craft), None) = (&kit, &mut craft, &deck) {
        let mut made = Deck::new(craft, &look, kit.real);
        made.ask::<G>(craft);
        // One card is there from the start, tiny and inside the table: the first one dealt would be black for a moment.
        let things = round.game().things();
        if let Some(card) = things.ids().find_map(|id| if let What::Card(card) = things.what(id) { Some(card) } else { None }) {
            let there = Transform::from_translation(place.top - Vec3::Y * 0.02).with_scale(Vec3::splat(0.03));
            let first = commands.spawn((there, Visibility::default(), Furniture, NotShadowCaster)).id();
            made.dress::<G>(&mut commands, craft, first, card, false, false);
        }
        commands.insert_resource(made);
    }
    if let (Some(deck), Some(craft)) = (&mut deck, &mut craft) {
        deck.ask::<G>(craft);
    }
    old.iter().for_each(|one| commands.entity(one).despawn());
    *setting = Setting { built: Some((table.fresh, seats)), ..default() };
    (place.seats, place.card, place.sight) = (seats, look.card, look.sight);
    place.held = (0..seats).map(|seat| seat == 0 || person_at(&look, &host, seat, false).is_some()).collect();

    // The table of the game, as high as a table is, and wide enough for what has to lie on it.
    let model = (host.size)(look.table);
    let size = model.unwrap_or(Vec3::new(1.24, TABLE, 1.24));
    let high = if (0.66..0.82).contains(&size.y) { 1.0 } else { TABLE / size.y.max(0.05) };
    let need = if G::board().is_empty() || seats > 2 { 1.04 } else { 0.92 };
    let across = Vec2::new(size.x, size.z) * high.min(1.0);
    let wider = (need / across.min_element().max(0.1)).clamp(1.0, 1.3);
    // Its long side lies before seat 0.
    let along = size.z > size.x * 1.15;
    let half = across * wider * 0.5;
    place.top.y = size.y * high;
    place.half = if along { half.yx() } else { half };
    let grow = Vec3::new(high.min(1.0) * wider, high, high.min(1.0) * wider);
    let at = Transform { translation: place.top.with_y(0.0), rotation: Quat::from_rotation_y(if along { FRAC_PI_2 } else { 0.0 }), scale: grow };
    let stands = if model.is_some() { (host.model)(&mut commands, look.table, at) } else {
        place.round = true;
        kit.as_mut().zip(craft.as_mut()).and_then(|(kit, craft)| kit.put(&mut commands, craft, "table", "side", at))
    };
    if let Some(entity) = stands {
        commands.entity(entity).insert(Furniture);
        setting.table = Some((entity, size * grow));
    }
}

/// Who sits at a seat: the role of a model the game has. `shared`: several people take turns at this PC, so somebody sits
/// at seat 0 as well when another one looks.
pub(crate) fn person_at(look: &Look, host: &Host, seat: Seat, shared: bool) -> Option<&'static str> {
    let there: Vec<&'static str> = look.people.iter().copied().filter(|role| !role.is_empty() && (host.size)(role).is_some()).collect();
    match look.people.get(seat).copied() {
        Some("") => there.last().copied().filter(|_| shared),
        Some(role) if there.contains(&role) => Some(role),
        // Rather two who look alike than cards in front of an empty chair.
        _ => (!there.is_empty()).then(|| there[seat % there.len()]),
    }
}

fn is_shared<G: Game>(table: &Table<G>) -> bool {
    table.round().is_some_and(|round| round.start().players.iter().filter(|player| player.who == Who::Person).count() > 1)
}

/// Measures the table as soon as it stands there. A step of its own: what looks at shapes cannot make any.
pub(crate) fn measure(time: Res<Time>, mut place: ResMut<Place>, mut setting: ResMut<Setting>, mut cast: Option<MeshRayCast>, below: Query<&Children>, kit: Option<Res<Kit>>) {
    if setting.built.is_none() || setting.measured {
        return;
    }
    setting.waited += time.delta_secs();
    if let (Some((entity, size)), Some(cast), true) = (setting.table, &mut cast, kit.is_some()) {
        let whole: Vec<Entity> = below.iter_descendants(entity).collect();
        let mut high = |right: f32, near: f32| height(cast, &|one| whole.contains(&one), place.top.with_y(size.y + 0.6) + Vec3::new(right * place.half.x, 0.0, near * place.half.y));
        // A top of several boards has gaps: three rays see more than one.
        let middle = [(0.02, 0.03), (0.21, 0.17), (-0.19, 0.22)].map(|(x, z)| high(x, z)).into_iter().flatten().fold(f32::MIN, f32::max);
        if middle < 0.2 && setting.waited < PATIENCE {
            return; // Not there yet.
        }
        if middle > 0.2 {
            let corners = [(0.93, 0.93), (-0.93, 0.93), (0.93, -0.93), (-0.93, -0.93)].into_iter().filter(|(x, z)| high(*x, *z).is_some_and(|y| y > middle - 0.1)).count();
            (place.top.y, place.round) = (middle, corners < 2);
        }
    }
    setting.measured = true;
}

/// Puts everything else where it belongs, for exactly this table.
#[allow(clippy::too_many_arguments)]
pub(crate) fn lay_the_table<G: Game>(mut commands: Commands, table: Res<Table<G>>, look: Res<Look>, host: Res<Host>, mut place: ResMut<Place>, mut setting: ResMut<Setting>,
                                    mut kit: Option<ResMut<Kit>>, mut craft: Option<Craft>) {
    if !setting.measured || setting.laid {
        return;
    }
    setting.laid = true;
    let (board, seats) = (G::board(), place.seats);
    let pieces = table.round().is_some_and(|round| { let things = round.game().things(); things.ids().any(|id| matches!(things.what(id), What::Piece(_))) });
    place.fit(&board, seats);
    let things = table.round().map(|round| round.game().things());
    let piles = things.into_iter().flat_map(|things| things.ids().filter_map(|id| if let Spot::Pile(pile) = things.spot(id) { Some(pile + 1) } else { None })).max();
    place.piles = place.piles.max(piles.unwrap_or(0));
    if !board.is_empty() && pieces {
        place.board_high = if look.board.is_empty() { BOARD_HIGH } else { (host.size)(look.board).map_or(BOARD_HIGH, |size| size.y) };
        place.cards = false;
    } else if !board.is_empty() {
        place.fit_cards(&board);
        place.cards = false;
    }
    if !board.is_empty() && !look.board.is_empty() {
        if let Some(entity) = (host.model)(&mut commands, look.board, Transform::from_translation(place.top)) {
            commands.entity(entity).insert(Furniture);
        }
    }
    for seat in 0..seats {
        let out = place.turned(seat) * Vec3::Z;
        let at = place.edge(seat).with_y(0.0) + out * BEHIND;
        let facing = Transform::from_translation(at).with_rotation(place.turned(seat) * Quat::from_rotation_y(PI));
        let chair = (host.size)(look.chair);
        // A chair of a bench and of a throne: as wide as a chair. How high its seat is, a ray finds out later.
        let grow = chair.map_or(1.0, |size| (0.56 / size.x.max(0.1)).clamp(0.6, 1.25));
        let made = if chair.is_some() { (host.model)(&mut commands, look.chair, facing.with_scale(Vec3::splat(grow))) } else {
            kit.as_mut().zip(craft.as_mut()).and_then(|(kit, craft)| kit.put(&mut commands, craft, "stool", "side", facing))
        };
        if let Some(chair) = made {
            commands.entity(chair).insert((Furniture, OfSeat(seat)));
            setting.chairs.push(chair);
        }
        if let Some(person) = person_at(&look, &host, seat, is_shared(&table)).and_then(|role| (host.model)(&mut commands, role, facing)) {
            commands.entity(person).insert((Furniture, OfSeat(seat), Person::new(seat, SEAT)));
            (host.act)(&mut commands, person, "sit");
        }
    }
    // Whoever names what stands around the table has put out the small things too.
    let by_itself = look.around.is_empty();
    let (Some(kit), Some(craft)) = (&mut kit, &mut craft) else {
        if by_itself {
            small::set_out::<G>(&mut commands, &host, &look, &place);
            small::keep_a_pet(&mut commands, &host, &place, None);
        }
        return;
    };
    if !board.is_empty() && pieces && look.board.is_empty() {
        lay_board::<G>(&mut commands, kit, craft, &board, &place);
    } else if look.cloth != Some(Color::NONE) && !(0..G::board().len()).any(|_| pieces) {
        let half = (place.half - 0.085).min(Vec2::splat(0.62)).max(Vec2::splat(0.2));
        let corner = if place.round { -1.0 } else { 0.05 };
        let mesh = craft.meshes.add(shapes::cloth(half, corner).mesh());
        let lines = craft.meshes.add(shapes::cloth_lines(half, corner).mesh());
        let gold = kit.surface(craft, "line");
        commands.spawn((Mesh3d(lines), MeshMaterial3d(gold), Transform::from_translation(place.top), Furniture, NotShadowCaster));
        let mut felt = kit.surface(craft, "felt");
        if let Some((colour, known)) = look.cloth.zip(craft.materials.get(&felt).cloned()) {
            felt = craft.materials.add(StandardMaterial { base_color: colour, ..known });
        }
        commands.spawn((Mesh3d(mesh), MeshMaterial3d(felt), Transform::from_translation(place.top), Furniture, NotShadowCaster));
        place.cloth_high = CLOTH_HIGH + 0.0002;
    }
    // What is low at the back wall, and how wide it is.
    let mut low = None;
    let mut inside = look.room.unwrap_or(host.indoors);
    kit.day = host.day;
    if inside {
        inside = build_room(&mut commands, kit, craft, &host, &look, &place, &mut low);
    }
    if by_itself {
        small::set_out::<G>(&mut commands, &host, &look, &place);
        small::keep_a_pet(&mut commands, &host, &place, low);
    }
    hang_lamp(&mut commands, kit, craft, &look, &place, inside, inside && host.day);
    // A lamp and a room change nothing for whoever laid them out by hand.
    for stand in &look.around {
        put(&mut commands, &host, *stand, &place, Vec3::ONE);
    }
}

/// How high something is there, seen from above.
pub(crate) fn height(cast: &mut MeshRayCast, of: &dyn Fn(Entity) -> bool, from: Vec3) -> Option<f32> {
    let settings = MeshRayCastSettings::default().with_visibility(RayCastVisibility::Any).with_filter(&of);
    cast.cast_ray(Ray3d::new(from, Dir3::NEG_Y), &settings).first().map(|hit| hit.1.point.y)
}

/// The chairs are there: their seats are brought to the height of a seat, once.
pub(crate) fn fit_chairs(mut setting: ResMut<Setting>, time: Res<Time>, mut cast: Option<MeshRayCast>, below: Query<&Children>, mut chairs: Query<(&OfSeat, &mut Transform)>, mut people: Query<&mut Person>) {
    if !setting.laid || setting.chairs.is_empty() {
        return;
    }
    let Some(cast) = &mut cast else { return };
    setting.waited += time.delta_secs();
    let late = setting.waited > PATIENCE * 2.0;
    let mut waiting = std::mem::take(&mut setting.chairs);
    waiting.retain(|chair| {
        let Ok((of, mut at)) = chairs.get_mut(*chair) else { return false };
        let whole: Vec<Entity> = below.iter_descendants(*chair).collect();
        let front = at.rotation * Vec3::Z;
        // A little before the middle, where no back and no arm is.
        let Some(high) = height(cast, &|one| whole.contains(&one), at.translation + front * 0.05 + Vec3::Y * 2.0) else { return !late };
        // Not every chair comes the right way round: its back is where it is highest, and that belongs behind.
        let mut round = |quarter: usize| {
            let out = at.rotation * Quat::from_rotation_y(FRAC_PI_2 * quarter as f32);
            [0.16, 0.19, 0.22, 0.25, 0.28, 0.32].into_iter().flat_map(|far| [-0.09, 0.0, 0.09].map(|side| Vec3::new(side, 0.0, -far)))
                .filter_map(|to| height(cast, &|one| whole.contains(&one), at.translation + out * to + Vec3::Y * 2.4)).fold(0.0, f32::max)
        };
        let sides: Vec<f32> = (0..4).map(&mut round).collect();
        let back = (1..4).fold(0, |best, one| if sides[one] > sides[best] + 0.06 { one } else { best });
        if sides[back] > high + 0.15 {
            at.rotate_local_y(-FRAC_PI_2 * back as f32);
        }
        if (0.2..1.1).contains(&high) {
            let grow = if (SEAT - 0.04..SEAT + 0.05).contains(&high) { 1.0 } else { SEAT / high };
            at.scale.y *= grow;
            for mut person in people.iter_mut().filter(|person| person.seat == of.0) {
                person.seat_high = high * grow;
            }
        }
        false
    });
    setting.chairs = waiting;
}

/// Whoever looks from a seat does not see the chair and the person of that seat.
pub(crate) fn free_the_view(place: Res<Place>, mut all: Query<(&OfSeat, &mut Visibility)>) {
    for (of, mut seen) in &mut all {
        seen.set_if_neq(if place.eyes == Some(of.0) { Visibility::Hidden } else { Visibility::Inherited });
    }
}

fn lay_board<G: Game>(commands: &mut Commands, kit: &mut Kit, craft: &mut Craft, board: &Board, place: &Place) {
    let made = shapes::board(board, G::paint, place.field, !kit.real);
    let whole = commands.spawn((Transform::from_translation(place.top), Visibility::default(), Furniture)).id();
    let mut parts = vec![(made.frame, "frame"), (made.line, "line"), (made.panel, "frame")];
    for (paint, shape) in made.fields {
        parts.push((shape, match paint {
            Paint::Light => "light",
            Paint::Dark => "dark",
            Paint::Side(side) => Look::side::<G>(side),
            Paint::Hole => continue,
        }));
    }
    for (shape, surface) in parts.into_iter().filter(|one| !one.0.is_empty()) {
        let surface = kit.surface(craft, surface);
        commands.spawn((Mesh3d(craft.meshes.add(shape.mesh())), MeshMaterial3d(surface), Transform::default(), ChildOf(whole)));
    }
}

/// How high the shade hangs above the table.
const LAMP: f32 = 1.12;

/// The light of a lamp above the table. It makes the shadows, and a weaker one fills them.
fn hang_lamp(commands: &mut Commands, kit: &mut Kit, craft: &mut Craft, look: &Look, place: &Place, inside: bool, day: bool) {
    if look.lamp <= 0.0 || !inside && look.lamp == 1.0 {
        return; // Under the open sky the sun does it.
    }
    let at = place.top + Vec3::new(0.0, LAMP, -0.04);
    // By day no lamp is lit. The light from above stays, weaker and white, because cards have to be read; what one sees is the sun that falls in at the window.
    if day {
        let window = Vec3::new(ROOM.x * 0.62, 2.35, -ROOM.z + 0.35);
        commands.spawn((
            SpotLight { color: Color::srgb(1.0, 0.90, 0.70), intensity: 190_000.0, range: 9.0, radius: 0.10, shadow_maps_enabled: true, inner_angle: 0.30, outer_angle: 0.52, shadow_depth_bias: 0.012, shadow_normal_bias: 1.0, ..default() },
            Transform::from_translation(place.top.with_y(0.0) + window).looking_at(place.top + Vec3::new(-0.15, 0.0, 0.15), Vec3::Y), Furniture,
        ));
    } else if let Some(lamp) = kit.put(commands, craft, "lamp", "side", Transform::from_translation(at)) {
        commands.entity(lamp).insert(Furniture);
    }
    let (warm, high) = if day { (Color::srgb(1.0, 0.97, 0.92), 30_000.0) } else { (Color::srgb(1.0, 0.84, 0.62), 54_000.0) };
    commands.spawn((
        SpotLight { color: warm, intensity: high * look.lamp, range: 7.0, radius: 0.06, shadow_maps_enabled: true, inner_angle: 0.62, outer_angle: 1.18, shadow_depth_bias: 0.012, shadow_normal_bias: 1.0, ..default() },
        Transform::from_translation(at - Vec3::Y * 0.02).looking_to(Vec3::NEG_Y, Vec3::NEG_Z), Furniture,
    ));
    // The far corners of a room are not black: one still sees where one sits. By day the walls throw back far more.
    let walls = if day { 2.7 } else { 1.0 };
    for side in if inside { [-1.0, 1.0].as_slice() } else { &[] } {
        commands.spawn((
            PointLight { color: if day { Color::srgb(1.0, 0.95, 0.88) } else { Color::srgb(1.0, 0.80, 0.58) }, intensity: 62_000.0 * walls * look.lamp, range: 7.0, radius: 0.3, shadow_maps_enabled: false, ..default() },
            Transform::from_translation(place.top.with_y(1.75) + Vec3::new(side * ROOM.x * 0.62, 0.0, -ROOM.z * 0.42)), Furniture,
        ));
    }
    // What walls and ceiling throw back.
    commands.spawn((
        PointLight { color: if day { Color::srgb(1.0, 0.97, 0.93) } else { Color::srgb(1.0, 0.90, 0.78) }, intensity: 42_000.0 * look.lamp, range: 9.0, radius: 0.3, shadow_maps_enabled: false, ..default() },
        Transform::from_translation(place.top + Vec3::new(0.0, 1.35, 0.7)), Furniture,
    ));
    // And one from behind whoever looks, so that the faces opposite and the cards in the hand are lit.
    commands.spawn((
        PointLight { color: Color::srgb(1.0, 0.92, 0.84), intensity: 12_000.0 * look.lamp, range: 6.0, radius: 0.3, shadow_maps_enabled: false, ..default() },
        Transform::from_translation(place.top + Vec3::new(0.35, 0.95, place.half.y + 0.9)), Furniture,
    ));
}

/// Half of the room, to the side and to the front, and how high it is.
pub(crate) const ROOM: Vec3 = Vec3::new(2.7, 2.62, 2.5);

/// Floor, walls and ceiling, and along the walls what the game has in furniture. False: there is nothing to build with.
fn build_room(commands: &mut Commands, kit: &mut Kit, craft: &mut Craft, host: &Host, look: &Look, place: &Place, low: &mut Option<(Vec3, f32)>) -> bool {
    let own = (host.size)("wall");
    if own.is_none() && !kit.has("wall") {
        return false;
    }
    // A wall of the game has its own width and height; those of the package are one metre wide.
    let (wide, high) = own.map_or((1.0, ROOM.y), |size| (size.x.max(0.5), size.y));
    let grow = if own.is_some() { (ROOM.y / high).clamp(0.6, 1.2) } else { 1.0 };
    let wide = wide * grow;
    let count = |half: f32| ((half * 2.0 / wide).round() as usize).max(1);
    let half = Vec2::new(count(ROOM.x) as f32, count(ROOM.z) as f32) * wide * 0.5;
    let middle = place.top.with_y(0.0);
    let sides = [
        (Vec3::new(0.0, 0.0, -half.y), 0.0, count(ROOM.x), true), (Vec3::new(-half.x, 0.0, 0.0), FRAC_PI_2, count(ROOM.z), false),
        (Vec3::new(half.x, 0.0, 0.0), -FRAC_PI_2, count(ROOM.z), false), (Vec3::new(0.0, 0.0, half.y), PI, count(ROOM.x), false),
    ];
    for (at, turn, many, back) in sides {
        let turn = Quat::from_rotation_y(turn);
        for number in 0..many {
            let along = (number as f32 + 0.5 - many as f32 * 0.5) * wide;
            let there = Transform { translation: middle + at + turn * Vec3::X * along, rotation: turn, scale: Vec3::splat(grow) };
            // One window at the back, beside the head of whoever sits opposite.
            let window = back && number == if many > 3 { many - 2 } else { 0 };
            let made = if own.is_some() {
                let role = if window && (host.size)("window").is_some() { "window" } else { "wall" };
                (host.model)(commands, role, there)
            } else {
                kit.put(commands, craft, if window && kit.has("window") { "window" } else { "wall" }, "side", there)
            };
            if let Some(entity) = made {
                commands.entity(entity).insert(Furniture);
            }
        }
    }
    let room = half * 2.0;
    let laid = (host.size)("floor");
    // The floor of the package lies below the one of the game, too: planks with gaps would show the ground outside.
    let mut surface = kit.surface(craft, "floor");
    if let Some(known) = craft.materials.get(&surface).cloned().filter(|_| laid.is_some()) {
        let dim = known.base_color.to_linear() * 0.12;
        surface = craft.materials.add(StandardMaterial { base_color: dim.with_alpha(1.0).into(), ..known });
    }
    let mesh = craft.meshes.add(shapes::floor(half));
    commands.spawn((Mesh3d(mesh), MeshMaterial3d(surface), Transform::from_translation(middle + Vec3::Y * 0.004), Furniture));
    if let Some(size) = laid {
        let tiles = (room / Vec2::new(size.x, size.z).max(Vec2::splat(0.3)) / grow).ceil().max(Vec2::ONE);
        for tile in 0..(tiles.x * tiles.y) as usize {
            let number = Vec2::new((tile % tiles.x as usize) as f32, (tile / tiles.x as usize) as f32);
            let at = (number + 0.5 - tiles * 0.5) * Vec2::new(size.x, size.z) * grow;
            let there = Transform::from_translation(middle + Vec3::new(at.x, -size.y * grow + 0.016, at.y)).with_scale(Vec3::splat(grow));
            if let Some(entity) = (host.model)(commands, "floor", there) {
                commands.entity(entity).insert(Furniture);
            }
        }
    }
    let surface = kit.surface(craft, "plaster");
    let mesh = craft.meshes.add(shapes::floor(half));
    commands.spawn((Mesh3d(mesh), MeshMaterial3d(surface), Transform::from_translation(middle + Vec3::Y * high * grow).with_rotation(Quat::from_rotation_x(PI)), Furniture));
    if look.around.is_empty() {
        // The window is there too: see above.
        let many = count(ROOM.x);
        let window = ((if many > 3 { many - 2 } else { 0 }) as f32 + 0.5 - many as f32 * 0.5) * wide;
        *low = furnish(commands, host, look, place, half, (window, wide));
    }
    true
}

/// Puts the furniture of the game along the walls: what is tall at the back, the rest at the sides. Then it hangs up what is
/// flat. The top of something low at the back, and how wide it is.
fn furnish(commands: &mut Commands, host: &Host, look: &Look, place: &Place, half: Vec2, window: (f32, f32)) -> Option<(Vec3, f32)> {
    let taken = small::taken(look);
    let mut things: Vec<(&'static str, Vec3)> = (host.things)().into_iter().filter(|role| !taken.contains(role))
        .filter_map(|role| (host.size)(role).map(|size| (role, size)))
        .filter(|(_, size)| (0.55..2.5).contains(&size.y) && size.x.max(size.z) < 2.3 && !small::hangs(*size)).collect();
    things.sort_by(|one, other| other.1.y.total_cmp(&one.1.y).then(one.0.cmp(other.0)));
    // With one cupboard a room looks empty: two of a kind stand side by side, as in a kitchen.
    if things.len() < 3 {
        things = things.into_iter().flat_map(|one| [one, one]).collect();
    }
    let mut before = "";
    // Free stretches of wall: where they begin, which way they run, how long they are, which way one looks from them.
    let mut walls = [
        (Vec2::new(-half.x + 0.25, -half.y), Vec2::X, half.x * 2.0 - 0.5, 0.0), (Vec2::new(-half.x, -half.y + 0.9), Vec2::Y, half.y * 1.5, FRAC_PI_2),
        (Vec2::new(half.x, -half.y + 0.9), Vec2::Y, half.y * 1.5, -FRAC_PI_2),
    ];
    let (mut low, mut high) = (None, vec![window]);
    for (number, (role, size)) in things.into_iter().enumerate() {
        let order = if number < 3 { [0, 1, 2] } else { [1, 2, 0] };
        // Nothing high stands before the window.
        let clear = size.y < 1.0 || walls[0].0.x + size.x < window.0 - window.1 * 0.5 || walls[0].0.x > window.0 + window.1 * 0.5;
        let Some(side) = order.into_iter().find(|side| walls[*side].2 >= size.x + 0.12 && (*side != 0 || clear)) else { continue };
        let (from, along, free, turn) = &mut walls[side];
        if before == role && side == 0 {
            *from -= *along * 0.15;
            *free += 0.15;
        }
        before = role;
        let inwards = Quat::from_rotation_y(*turn) * Vec3::Z;
        let at = *from + *along * (size.x * 0.5) + inwards.xz() * (size.z * 0.5 + 0.06);
        *from += *along * (size.x + 0.16);
        *free -= size.x + 0.16;
        if side == 0 && size.y > 0.95 {
            high.push((at.x, size.x));
        } else if side == 0 && size.y > 0.6 && size.z > 0.28 {
            // At its right end: there no plate of the screen covers it.
            low = Some((place.top.with_y(size.y) + Vec3::new(at.x + size.x * 0.22, 0.0, at.y), size.x));
        }
        put(commands, host, Stand::new(role, at.x, -at.y, turn.to_degrees()), place, Vec3::ONE);
    }
    small::hang(commands, host, look, place, half.y, high);
    low
}

fn put(commands: &mut Commands, host: &Host, stand: Stand, place: &Place, scale: Vec3) {
    let at = place.top.with_y(0.0) + Vec3::new(stand.right, 0.0, -stand.away);
    let there = Transform { translation: at, rotation: Quat::from_rotation_y(stand.turn.to_radians()), scale };
    if let Some(entity) = (host.model)(commands, stand.role, there) {
        commands.entity(entity).insert(Furniture);
    }
}

//! Obstacles from the models a DEX game has placed.
use crate::Solid;
use bevy::prelude::Vec3;

/// One goes over it or through it, however large it is.
const OPEN: &[&str] = &[
    "bridge", "footbridge", "drawbridge", "viaduct", "overpass", "underpass", "tunnel", "arch", "archway", "gateway", "torii", "jetty",
];
const FLIES: &[&str] = &["plane", "airplane", "aeroplane", "airliner", "biplane", "seaplane", "jet", "aircraft", "helicopter", "glider"];
const STONE: &[&str] = &["log", "cliff", "stump", "hill", "iceberg", "hedge", "pillar"];

/// What a name is about: the last word before a comma, a dash or a word like "with": the "house" of "Old stone house with a
/// wooden floor, snow", the "bridge" of "stone-bridge-2".
fn noun(name: &str) -> String {
    let name = name.to_lowercase();
    let first = name.split([',', ';', ':', '(']).next().unwrap_or("");
    let mut last = "";
    for word in first.split(|c: char| !c.is_alphanumeric()).filter(|word| !word.is_empty()) {
        if ["with", "of", "over", "in", "on", "at", "for", "from", "across", "without", "and", "to", "by", "under"].contains(&word) {
            break;
        }
        if !word.chars().all(|c| c.is_ascii_digit()) {
            last = word;
        }
    }
    last.to_string()
}

/// What `solids_from_models!` puts onto a model of this kind ("building", "vehicle", "prop", "nature", "character"), role, name
/// and real size (width, height, length) at this scale. None: it is no obstacle.
pub fn solid_for(kind: &str, role: &str, name: &str, size: Vec3, scale: Vec3) -> Option<Solid> {
    let (wide, high, long) = (size.x, size.y * scale.y.abs(), size.z);
    let nouns = [noun(role), noun(name)];
    let about = |list: &[&str]| nouns.iter().any(|noun| list.iter().any(|word| noun == word || noun.strip_suffix('s') == Some(word)));
    // Everybody steps or drives over what is lower than a knee.
    if high < 0.45 || about(OPEN) {
        return None;
    }
    let boxed = |part: f32| Some(Solid::boxed((wide * part).max(0.1), (long * part).max(0.1)));
    match kind {
        // Under its wings there is room.
        "vehicle" if about(FLIES) => Some(Solid::boxed(wide * 0.18, long * 0.9)),
        "building" | "vehicle" => boxed(1.0),
        "prop" if wide.max(long) > 0.25 => boxed(1.0),
        "nature" => {
            let words = format!("{role} {name}").to_lowercase();
            if about(STONE) || ["rock", "stone", "boulder"].iter().any(|word| words.contains(word)) {
                return boxed(0.85);
            }
            // The crown of a tree is above their heads.
            (high > 2.5).then(|| Solid::round((size.y * 0.035).clamp(0.12, 0.6)))
        }
        _ => None,
    }
}

/// Call it once in the plugin of the game: `dex_ways::solids_from_models!(app);`
///
/// Everything `spawn_model` places becomes an obstacle in its real size: houses, walls, rocks, crates, wrecks, parked
/// vehicles, of trees only the trunk. Left out are whoever has a `Mover`, people, animals, bushes, small things to step over,
/// bridges, tunnels and arches, whatever is lower than 45 cm (floors, roads, carpets), what is `Passable`, what hangs in the air, what is a child of
/// another entity and what lives in the background. The log names every large model that is left out. A vehicle that falls
/// (`DexFall`) lies there as a wreck until the host takes it away. `DexGoal` is set and taken off by itself for all who have
/// a `Mover`.
#[macro_export]
macro_rules! solids_from_models {
    ($app:expr) => {{
        use bevy::prelude::*;

        #[allow(clippy::type_complexity)]
        fn dex_ways_solids(
            mut commands: Commands,
            mut told: Local<Vec<&'static str>>,
            ways: Res<$crate::Ways>,
            new: Query<
                (Entity, &crate::actors::DexModelIndex, &Transform, Has<crate::moves::DexFall>),
                (
                    Or<(Added<crate::actors::DexModelIndex>, Added<crate::moves::DexFall>)>,
                    With<crate::scene::DexActor>,
                    Without<$crate::Mover>,
                    Without<$crate::Solid>,
                    Without<$crate::Passable>,
                    Without<ChildOf>,
                ),
            >,
        ) {
            for (who, index, place, fell) in &new {
                let model = crate::actors::model_of(index);
                if fell && model.kind != "vehicle" {
                    continue;
                }
                let at = place.translation;
                let up = at.y - ways.height.map_or(0.0, |height| height(at.x, at.z));
                let high = model.height * place.scale.y;
                if up > 2.0 || up + high < 0.3 || !model.used.is_empty() || model.moves == "fly" {
                    continue;
                }
                let size = Vec3::new(model.width, model.height, model.length);
                match $crate::solid_for(model.kind, model.role, model.name, size, place.scale) {
                    Some(solid) => {
                        commands.entity(who).try_insert(solid);
                    }
                    None if high > 1.0 && matches!(model.kind, "building" | "vehicle" | "prop") && !told.contains(&model.name) => {
                        told.push(model.name);
                        info!("ways: \"{}\" ({}) is no obstacle; insert a Solid if it should be one", model.name, model.role);
                    }
                    None => {}
                }
            }
        }

        fn dex_ways_goals(
            mut commands: Commands,
            movers: Query<(Entity, &$crate::Mover, Option<&crate::census::DexGoal>)>,
        ) {
            for (who, mover, has) in &movers {
                // Who waits its turn at a bridge is not stuck.
                let goal = mover.goal.filter(|_| mover.doing != $crate::Doing::Waiting);
                match (goal, has) {
                    (Some(to), Some(old)) if old.0.distance_squared(to) < 0.01 => {}
                    (Some(to), _) => {
                        commands.entity(who).try_insert(crate::census::DexGoal(to));
                    }
                    (None, Some(_)) => {
                        commands.entity(who).try_remove::<crate::census::DexGoal>();
                    }
                    (None, None) => {}
                }
            }
        }

        $app.add_systems(Update, dex_ways_solids.before($crate::WaysSet));
        $app.add_systems(Update, dex_ways_goals.after($crate::WaysSet));
    }};
}

//! Chips are amounts for the rules and stacks for the eyes. When an amount changes, chips of the right worth slide over.
use crate::kit::{Craft, Kit};
use crate::room::Setting;
use crate::show::Gliding;
use crate::{Look, Place, Table};
use bevy::platform::collections::HashMap;
use bevy::prelude::*;
use table_core::{Game, Spot};

/// What a chip is worth and the name of its colour.
const WORTH: [(u32, &str); 8] = [(5000, "orange"), (1000, "yellow"), (500, "purple"), (100, "black"), (25, "green"), (10, "blue"), (5, "red"), (1, "white")];
const HIGH: f32 = 0.0034;
/// So many lie in one column at most, and so many columns stand beside each other.
const COLUMN: usize = 16;
const COLUMNS: usize = 5;

/// A chip on the table: where it belongs and what it is worth.
#[derive(Component, Clone, Copy, Debug, PartialEq, Eq)]
pub(crate) struct Chip(Spot, usize);

/// The chips for an amount, the most valuable first. `purse`: every worth has some, for whoever pays 5 needs small ones. A bet
/// or a pot takes as few as possible.
pub(crate) fn chips_for(amount: u32, purse: bool) -> Vec<usize> {
    let mut left = amount;
    let mut list = Vec::new();
    for (number, (worth, _)) in WORTH.iter().enumerate() {
        let small: u32 = WORTH.get(number + 1).map_or(0, |next| next.0 * 4);
        // Four of the next smaller ones stay in reserve, when there is enough.
        let spare = if purse && amount >= *worth.max(&20) { small.min(left) } else { 0 };
        let count = (left - spare) / worth;
        list.extend(std::iter::repeat_n(number, count as usize));
        left -= count * worth;
    }
    list.truncate(COLUMN * COLUMNS);
    list
}

#[allow(clippy::too_many_arguments)]
pub(crate) fn stack<G: Game>(mut commands: Commands, table: Res<Table<G>>, look: Res<Look>, place: Res<Place>, setting: Res<Setting>, kit: Option<ResMut<Kit>>, craft: Option<Craft>,
                            chips: Query<(Entity, &Chip, &Transform)>, mut shown: Local<Vec<(Spot, u32)>>, mut fresh: Local<(u32, usize)>) {
    let (Some(mut kit), Some(mut craft)) = (kit, craft) else { return };
    if !setting.laid || table.round().is_none() {
        return;
    }
    let mut now: Vec<(Spot, u32)> = table.picture().stacks().collect();
    now.sort();
    let mark = (table.fresh, place.fronts.iter().map(|one| one.1.iter().sum::<usize>()).sum());
    if *shown == now && *fresh == mark {
        return;
    }
    let new_round = fresh.0 != table.fresh;
    (*shown, *fresh) = (now.clone(), mark);
    // What lies where now, worth by worth. Too many at one spot go where some are missing.
    let mut lying: HashMap<(Spot, usize), Vec<Entity>> = HashMap::default();
    for (entity, chip, _) in &chips {
        lying.entry((chip.0, chip.1)).or_default().push(entity);
    }
    let wanted: Vec<(Spot, Vec<usize>)> = now.iter().map(|(spot, amount)| (*spot, chips_for(*amount, matches!(spot, Spot::Side(_))))).collect();
    let mut spare: Vec<(usize, Entity)> = Vec::new();
    let mut kept: HashMap<(Spot, usize), Vec<Entity>> = HashMap::default();
    for (key, mut list) in lying {
        let need = wanted.iter().find(|one| one.0 == key.0).map_or(0, |one| one.1.iter().filter(|worth| **worth == key.1).count());
        spare.extend(list.split_off(need.min(list.len())).into_iter().map(|one| (key.1, one)));
        kept.insert(key, list);
    }
    let board = G::board();
    let bank = place.top + Vec3::new(0.0, 0.12, -place.half.y * 0.9);
    for (spot, list) in wanted {
        // Every worth has its own column, a full column goes on beside it.
        let mut columns: Vec<(usize, usize)> = Vec::new();
        for worth in &list {
            match columns.last_mut() {
                Some((known, count)) if known == worth && *count < COLUMN => *count += 1,
                _ => columns.push((*worth, 1)),
            }
        }
        for (number, (worth, count)) in columns.iter().enumerate() {
            let foot = place.chips(&board, spot, number, columns.len());
            for level in 0..*count {
                let salt = (number * 31 + level * 7) as f32;
                let to = Transform::from_translation(foot + Vec3::new((salt * 1.7).sin() * 0.0007, level as f32 * HIGH, (salt * 2.3).cos() * 0.0007)).with_rotation(Quat::from_rotation_y(salt));
                let entity = kept.get_mut(&(spot, *worth)).and_then(Vec::pop);
                let (entity, from) = match entity {
                    Some(entity) => (entity, chips.get(entity).map_or(to, |one| *one.2)),
                    None => match spare.iter().position(|one| one.0 == *worth).map(|at| spare.swap_remove(at).1) {
                        Some(entity) => (entity, chips.get(entity).map_or(to, |one| *one.2)),
                        None => {
                            let from = if new_round { to } else { Transform::from_translation(bank) };
                            let Some(entity) = kit.put(&mut commands, &mut craft, look.chip, WORTH[*worth].1, from) else { return };
                            (entity, from)
                        }
                    },
                };
                commands.entity(entity).insert(Chip(spot, *worth));
                if from != to {
                    let far = from.translation.distance(to.translation);
                    commands.entity(entity).insert(Gliding { from, to, seconds: 0.30 + level as f32 * 0.012, passed: 0.0, lift: (far * 0.2).min(0.06), tumbles: 0.0, aside: Vec3::ZERO });
                }
            }
        }
    }
    for (_, entity) in spare {
        commands.entity(entity).despawn();
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn an_amount_is_the_sum_of_its_chips() {
        for amount in [1, 7, 40, 99, 100, 250, 1234] {
            for purse in [true, false] {
                let list = chips_for(amount, purse);
                assert_eq!(list.iter().map(|number| WORTH[*number].0).sum::<u32>(), amount, "{amount}: {list:?}");
            }
        }
        assert!(chips_for(100, true).len() >= 5, "a purse of a hundred is not one single chip");
        assert_eq!((chips_for(100, false).len(), chips_for(0, true).len()), (1, 0));
    }
}

//! Every movement sounds like what it is. The host has the sounds by these names; where a game lacks one it plays the
//! older, more general one.
use crate::{Host, Place, Shows, Table};
use bevy::prelude::*;
use table_core::{Game, Spot, Step, Things, What};

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Sound {
    pub name: &'static str,
    pub instead: &'static str,
}

const DEAL: Sound = Sound { name: "table-deal", instead: "card" };
const SLIDE: Sound = Sound { name: "table-slide", instead: "card" };
const TURN: Sound = Sound { name: "table-turn", instead: "card" };
const DOWN: Sound = Sound { name: "table-down", instead: "piece" };
const SHUFFLE: Sound = Sound { name: "table-shuffle", instead: "card" };
const ROLL: Sound = Sound { name: "table-roll", instead: "dice" };
const CHIPS: Sound = Sound { name: "table-chips", instead: "coin" };

/// All of them, for the plan of a game.
pub const SOUNDS: [Sound; 7] = [DEAL, SLIDE, TURN, DOWN, SHUFFLE, ROLL, CHIPS];

/// Which sound a step makes: a card that is dealt, one that slides into a hand, something set down.
pub fn sound_of(step: &Step, things: &Things, quick: bool) -> Option<Sound> {
    match step {
        Step::Add { .. } => None,
        Step::Go { to: Spot::Away, .. } => None,
        Step::Go { id, to, .. } => Some(match things.what(*id) {
            What::Card(_) if quick => DEAL,
            What::Card(_) if matches!(to, Spot::Hand(_)) => SLIDE,
            _ => DOWN,
        }),
        Step::Turn { .. } | Step::Change { .. } => Some(TURN),
        Step::Roll { .. } => Some(ROLL),
        Step::Shuffle { .. } => Some(SHUFFLE),
        Step::Pay { .. } => Some(CHIPS),
    }
}

pub(crate) fn play_them<G: Game>(mut shows: MessageReader<Shows>, mut commands: Commands, table: Res<Table<G>>, place: Res<Place>, host: Res<Host>) {
    // Of what happens in the same picture one hears only the last.
    let Some(sound) = shows.read().filter_map(|shown| sound_of(&shown.step, table.picture(), shown.quick)).last() else { return };
    if !(host.sound)(&mut commands, sound.name, place.top) {
        (host.sound)(&mut commands, sound.instead, place.top);
    }
}

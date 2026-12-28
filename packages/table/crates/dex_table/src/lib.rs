//! A table one can sit at, for any game whose rules are a [`Game`]. Add [`TablePlugin`] once, and begin a round with
//! [`Table::begin`]; in a game of DEX the macro [`play_at_table!`] does both and speaks with the host.
//!
//! The rules live in `table_core`; here is what one sees, hears and touches. The picture is always a second table, a few
//! steps behind the true one: every step is shown at a pace one can follow. This crate opens no window and has no camera,
//! unless the game asks for one with [`TablePlugin::with_camera`].
//!
//! Which file does what: `table` lets time pass, `place` says where a spot lies, `show` puts things there and moves them,
//! `hand` makes touches out of clicks and drags, `sounds` names the sounds, `screen` is what the host writes on its screen,
//! `host` are the few things only the host can do, `bridge` ties both together, `proof` lets DEX try the rules.
//! For the eyes: `room` sets out table, chairs, board, lamp and walls, `kit` has the finished pieces of the package, `deck`
//! the cards, `chips` the stacks, `people` lets them sit and reach, `light` shines and shades, `view` is the camera,
//! `shapes` makes the few shapes that depend on the rules: a board, a card, a cloth.
#![forbid(unsafe_code)]

mod bridge;
mod chips;
mod deck;
mod hand;
mod host;
mod kit;
mod light;
mod look;
mod people;
mod place;
mod proof;
mod room;
mod screen;
mod shapes;
mod signs;
mod show;
mod small;
mod sounds;
mod table;
mod view;

pub use hand::{choose, Hands, Near, Pointing, Reach, TableCamera};
pub use host::{by_day, Host};
pub use light::Lit;
pub use look::{Look, Stand, Style};
pub use people::Person;
pub use place::{Place, Resting};
pub use proof::prove_if_asked;
pub use screen::{Ended, SeatLine, TableNews, TableOrder, TableScreen};
pub use show::{Dressed, Gliding, Shown};
pub use sounds::{sound_of, Sound, SOUNDS};
pub use table::{Shows, Table};
pub use table_core::{self, *};

use bevy::app::AnimationSystems;
use bevy::prelude::*;
use std::marker::PhantomData;

/// The round goes on in this set, in `Update`: clicks, time, sounds. The host lets it run only while nobody has a page open:
/// `app.configure_sets(Update, TableSet.run_if(playing))`.
#[derive(SystemSet, Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub struct TableSet;

/// What one sees is brought up to date here, right after it and always: the table also stands behind the title.
#[derive(SystemSet, Clone, Copy, PartialEq, Eq, Hash, Debug)]
pub struct TableSeen;

/// Add it once, with the rules of the game: `app.add_plugins(TablePlugin::<Rules>::new())`.
pub struct TablePlugin<G: Game> {
    camera: bool,
    look: Look,
    rules: PhantomData<fn() -> G>,
}

impl<G: Game> Default for TablePlugin<G> {
    fn default() -> Self {
        TablePlugin { camera: false, look: Look::default(), rules: PhantomData }
    }
}

impl<G: Game> TablePlugin<G> {
    pub fn new() -> Self {
        Self::default()
    }
    /// How the table looks and how fast it goes.
    pub fn look(mut self, look: Look) -> Self {
        self.look = look;
        self
    }
    /// A camera at seat 0, for a program without one. A game of DEX has the camera of the host.
    pub fn with_camera(mut self) -> Self {
        self.camera = true;
        self
    }
}

impl<G: Game> Plugin for TablePlugin<G> {
    fn build(&self, app: &mut App) {
        app.insert_resource(self.look.clone())
            .insert_resource(Table::<G>::new(self.look.pace))
            .init_resource::<Place>()
            .init_resource::<Host>()
            .init_resource::<TableScreen>()
            .init_resource::<hand::Pointing>()
            .init_resource::<hand::Hands>()
            .init_resource::<room::Setting>()
            .init_resource::<view::Eyes>()
            .add_message::<TableNews>()
            .add_message::<TableOrder>()
            .add_message::<Shows>()
            .configure_sets(Update, TableSeen.after(TableSet))
            .add_systems(Update, (
                (hand::take_clicks::<G>, screen::take_orders::<G>, table::go_on::<G>, sounds::play_them::<G>).chain().in_set(TableSet),
                (
                    view::sit::<G>, room::set_the_table::<G>, room::measure, room::lay_the_table::<G>, show::lay_things::<G>, chips::stack::<G>, show::glide, show::settle::<G>,
                    screen::tell::<G>,
                ).chain().in_set(TableSeen),
            ))
            .add_systems(PostUpdate, hand::tell_the_tester::<G>.after(TransformSystems::Propagate).run_if(|| std::env::var_os("DEX_BRIDGE_PORT").is_some()))
            .add_systems(PostUpdate, people::live::<G>.after(AnimationSystems).before(TransformSystems::Propagate));
        // Without files and pictures (a test) the table is played all the same, only nothing is dressed.
        if app.world().contains_resource::<AssetServer>() {
            app.add_systems(Startup, (kit::open, light::make_soft)).add_systems(Update, (
                kit::unpack.before(TableSeen),
                (room::fit_chairs, room::free_the_view, light::light_up::<G>, light::shade::<G>, light::breathe).chain().after(TableSeen),
            ));
        } else {
            app.add_systems(Update, light::light_up::<G>.after(TableSeen));
        }
        if self.camera {
            app.add_systems(Startup, view::open_camera);
        }
    }
}

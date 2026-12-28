//! Everybody who moves on the ground gets where they were sent, looks sensible on the way and is never
//! stuck in silence. This is the part without an engine: plain Rust, no dependencies, the same result for
//! the same numbers. `dex_ways` puts it into Bevy.
//!
//! ```
//! use ways_core::*;
//! let mut ways = Ways::square(100.0);
//! ways.ground.add(Shape::Box { half: v2(5.0, 5.0) }, v2(0.0, 0.0), 0.3);
//! let who = ways.join(Kind::person(), 1, v2(-20.0, 0.0), 0.0);
//! ways.send(&[who], v2(20.0, 0.0));
//! for _ in 0..900 { ways.step(1.0 / 60.0); }
//! assert_eq!(ways.state(who), Some(State::Arrived));
//! ```
#![forbid(unsafe_code)]

mod bins;
mod claims;
mod crowd;
mod duty;
mod free;
mod geo;
mod ground;
mod help;
mod kind;
mod knot;
mod land;
mod places;
mod poses;
mod search;
mod stands;
mod steer;

pub use crowd::{Answer, Id, News, Reason, State, Ways};
pub use duty::Duty;
pub use geo::{v2, wrap, Body, Chance, Field, Shape, V2};
pub use ground::{AreaId, Ground, SolidId};
pub use kind::*;
pub use search::Step;

/// An engine keeps the whole in a resource that several threads may read.
const _: () = {
    const fn shared<T: Send + Sync>() {}
    shared::<Ways>();
};

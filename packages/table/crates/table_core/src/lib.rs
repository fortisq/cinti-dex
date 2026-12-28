//! The rules side of any game at a table: board, cards, dice, chips, pieces. No engine, no picture, no sound.
//!
//! A game is one struct that is its own state. It says what lies on the table, whose turn it is, which moves are
//! legal and what a move does ([`Game`]). Everything else is here: [`Round`] plays it (turns, clicks into moves,
//! taking back, the log, saving), [`Thinker`] is the opponent, [`prove`] plays thousands of quick rounds and says
//! in plain words what is wrong with the rules.
//!
//! How the parts fit together, and which game was thought through against them, stands in `DESIGN.md` of the package.
#![forbid(unsafe_code)]

mod ahead;
mod board;
mod card;
mod game;
mod gesture;
mod luck;
mod pace;
mod prove;
mod round;
mod save;
mod solve;
mod start;
mod things;
mod think;
mod tree;
mod turns;
mod words;

pub use board::{Board, Grid, Paint};
pub use card::Card;
pub use game::{End, Game};
pub use gesture::{Gesture, Touch};
pub use luck::Luck;
pub use pace::Pace;
pub use prove::{prove, Proof, Report};
pub use round::{Line, Next, Picked, Round};
pub use solve::solve;
pub use start::{Names, Player, Seat, Start, Strength, TakeBack, Who, MOST_SEATS};
pub use things::{Id, Piece, Seen, Spot, Step, Things, What};
pub use think::Thinker;
pub use turns::Turns;
pub use words::{word, Lang};

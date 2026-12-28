//! How the table looks and how fast it goes. Everything has a value that fits; a game changes what it wants to be different.
use bevy::prelude::*;
use table_core::{Card, Game, Pace, Piece};

/// One look for the whole game, never a mix.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Style {
    /// The one of the game: the host knows it.
    #[default]
    Auto,
    /// Wood, felt and linen paper as photographed.
    Realistic,
    /// Clear shapes and plain colours.
    Simple,
}

/// A model of the game that stands around the table.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Stand {
    pub role: &'static str,
    /// Metres from the middle of the table, as seat 0 sees it.
    pub right: f32,
    pub away: f32,
    /// Degrees; 0 looks at seat 0.
    pub turn: f32,
}

impl Stand {
    pub fn new(role: &'static str, right: f32, away: f32, turn: f32) -> Self {
        Stand { role, right, away, turn }
    }
}

#[derive(Resource, Clone, Debug)]
pub struct Look {
    pub style: Style,
    /// The roles of the models, as the plan of the game names them.
    pub table: &'static str,
    pub chair: &'static str,
    /// Who sits at the seats, seat 0 first; "" is an empty chair, as at the seat of the person who looks.
    pub people: Vec<&'static str>,
    /// A model for the board; "" and the package makes one for exactly the fields of the rules.
    pub board: &'static str,
    pub die: &'static str,
    pub chip: &'static str,
    /// A sheet with the faces of the usual cards, below `assets/`; "" is the deck of the package. 14 columns (ace to king,
    /// then the joker, and in the row below it the back), one row for each suit in the order of `Card::CLUBS` to `Card::SPADES`.
    pub faces: &'static str,
    /// A card, in metres: to the side and up.
    pub card: Vec2,
    /// The mat under the cards. `None`: green where cards are played; `Some(Color::NONE)`: the bare table.
    pub cloth: Option<Color>,
    /// How bright the lamp above the table is; 0 is no lamp.
    pub lamp: f32,
    /// A room around the table, made of the models "wall", "window" and "floor" of the game or of those of the package.
    /// `None`: where the map of the game lies indoors, or where it has none.
    pub room: Option<bool>,
    /// What stands around the table. Empty: what the game has in models is put along the walls.
    pub around: Vec<Stand>,
    /// How much the eyes take in, in degrees from top to bottom.
    pub sight: f32,
    /// How large the cards in one's own hand are shown: 1.0, and 0.7 to 1.3 with the slider "card_size" of the settings.
    pub hand: f32,
    /// The hand of the person who looks lies sorted.
    pub sorted: bool,
    /// Legal things light up.
    pub lights: bool,
    pub pace: Pace,
    /// The same picture every time, for tests and films: the opponent thinks in step with the pictures.
    pub steady: bool,
    /// Nobody plays: the computer also takes the seats of people.
    pub alone: bool,
}

impl Default for Look {
    fn default() -> Self {
        Look {
            style: Style::Auto, table: "table", chair: "chair", people: vec!["", "player", "player-2", "player-3", "player-4", "player-5"],
            board: "", die: "die", chip: "chip", faces: "", card: Vec2::new(0.080, 0.112), cloth: None, lamp: 1.0, room: None, around: Vec::new(),
            sight: 53.0, hand: 1.0, sorted: true, lights: true, pace: Pace { go: 0.52, ..Pace::default() }, steady: false, alone: false,
        }
    }
}

impl Look {
    /// The role of a piece: "white-queen". A game without a model for the side asks for "queen" next, and then the package has one.
    pub fn piece<G: Game>(piece: Piece) -> String {
        format!("{}-{}", Self::side::<G>(piece.side), Self::kind::<G>(piece.kind))
    }
    pub(crate) fn side<G: Game>(side: u8) -> &'static str {
        G::SIDES.get(side as usize).copied().unwrap_or("white")
    }
    pub(crate) fn kind<G: Game>(kind: u8) -> &'static str {
        G::PIECES.get(kind as usize).copied().unwrap_or("piece")
    }
    /// The picture of a card of the game's own: `Card::own(2)` is the third of `Game::PICTURES`.
    pub fn picture<G: Game>(card: Card) -> Option<String> {
        (card.suit >= Card::OWN).then(|| G::PICTURES.get(card.rank as usize).map(|name| format!("table/{name}.png")))?
    }
}

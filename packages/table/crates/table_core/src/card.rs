//! A playing card.
use crate::Lang;

/// `suit` 0 to 3 are the usual ones, 4 is the joker, from 5 on they are the game's own. `rank` 1 is the ace, 11 jack,
/// 12 queen, 13 king; what beats what only the game knows.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub struct Card {
    pub suit: u8,
    pub rank: u8,
}

impl Card {
    pub const CLUBS: u8 = 0;
    pub const DIAMONDS: u8 = 1;
    pub const HEARTS: u8 = 2;
    pub const SPADES: u8 = 3;
    pub const JOKER: Card = Card { suit: 4, rank: 0 };
    /// The first suit of a game's own cards.
    pub const OWN: u8 = 5;

    pub const fn new(suit: u8, rank: u8) -> Self {
        Card { suit, rank }
    }
    /// A card with a picture of the game's own: number 2 is the third of `Game::PICTURES`.
    pub const fn own(picture: u8) -> Self {
        Card { suit: Self::OWN, rank: picture }
    }
    /// 52 cards.
    pub fn deck() -> Vec<Card> {
        (0..4).flat_map(|suit| (1..=13).map(move |rank| Card { suit, rank })).collect()
    }
    /// 32 cards, from the seven to the ace.
    pub fn short_deck() -> Vec<Card> {
        Self::deck().into_iter().filter(|card| card.rank == 1 || card.rank >= 7).collect()
    }
    pub fn red(self) -> bool {
        self.suit == Self::DIAMONDS || self.suit == Self::HEARTS
    }
    /// "Queen of Hearts", "Herz Dame". A game with its own cards names them itself.
    pub fn name(self, lang: Lang) -> String {
        if self == Self::JOKER {
            return "Joker".into();
        }
        let german = lang == Lang::De;
        let rank = match self.rank {
            1 => if german { "Ass" } else { "Ace" }.to_string(),
            11 => if german { "Bube" } else { "Jack" }.to_string(),
            12 => if german { "Dame" } else { "Queen" }.to_string(),
            13 => if german { "König" } else { "King" }.to_string(),
            number => number.to_string(),
        };
        match (Self::suit_name(self.suit, lang), german) {
            ("", _) => rank,
            (suit, true) => format!("{suit} {rank}"),
            (suit, false) => format!("{rank} of {suit}"),
        }
    }
    /// "Hearts", "Herz".
    pub fn suit_name(suit: u8, lang: Lang) -> &'static str {
        let names = match lang {
            Lang::En => ["Clubs", "Diamonds", "Hearts", "Spades"],
            Lang::De => ["Kreuz", "Karo", "Herz", "Pik"],
        };
        names.get(suit as usize).copied().unwrap_or("")
    }
}

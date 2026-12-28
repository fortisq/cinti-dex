//! What only the host can do: models of the shelf, their sizes, sounds. A game of DEX fills this in with
//! `play_at_table!`; without a host nothing is there and nothing is heard, and the rules still run.
use bevy::prelude::*;

#[derive(Resource, Clone, Copy)]
pub struct Host {
    /// Puts a model there by its role; its middle is that of its base and it looks to +Z. `None`: the game has no such model.
    pub model: fn(&mut Commands, &str, Transform) -> Option<Entity>,
    /// How large the model of a role is, in metres: to the side, up, to the front.
    pub size: fn(&str) -> Option<Vec3>,
    /// The roles of all things of the game that may stand in a room.
    pub things: fn() -> Vec<&'static str>,
    /// The roles of all animals of the game.
    pub animals: fn() -> Vec<&'static str>,
    /// Plays a sound at a place. False: the game has none of this name.
    pub sound: fn(&mut Commands, &str, Vec3) -> bool,
    /// Lets a person or an animal do something once or go on doing it: "sit", "talk", "cheer", "look".
    pub act: fn(&mut Commands, Entity, &str),
    /// The game looks realistic.
    pub real: bool,
    /// The table stands under a roof.
    pub indoors: bool,
    /// The sun looks in at the window; otherwise it is evening and the lamp is lit.
    pub day: bool,
}

/// Do these words about the light of a place speak of the day? "Bright, warm morning sun" does; without a word it is evening at a table.
pub fn by_day(words: &str) -> bool {
    const DAY: [&str; 13] = ["morning", "noon", "midday", "afternoon", "daylight", "sunny", "sunlight", "sunshine", "sun", "vormittag", "mittag", "nachmittag", "tageslicht"];
    const DAY_BEGINS: [&str; 4] = ["morgensonn", "sonnig", "sonnenlicht", "sonnenschein"];
    const EVENING: [&str; 16] = ["evening", "night", "dusk", "twilight", "sunset", "lamp", "candle", "moon", "dark", "dim", "abend", "nacht", "kerze", "mond", "dunkel", "dämmer"];
    let words = words.to_lowercase();
    let mut all = words.split(|sign: char| !sign.is_alphanumeric()).filter(|word| !word.is_empty());
    !EVENING.iter().any(|word| words.contains(word)) && all.any(|word| DAY.contains(&word) || word == "sonne" || word == "morgen" || DAY_BEGINS.iter().any(|begin| word.starts_with(begin)))
}

#[test]
fn a_sentence_says_whether_the_sun_looks_in() {
    for words in ["Bright, warm morning sun.", "A sunny afternoon", "Helle Morgensonne", "Warmes Tageslicht am Morgen", "Soft daylight from the window"] {
        assert!(by_day(words), "{words}");
    }
    for words in ["", "Evening, warm lamp light on the board, soft shadows in the room.", "Dark blue outside the window, warm lamp light on the table", "Ein Sonntagabend", "Sunday, quiet",
                  "The sun goes down behind the hills: evening", "Warm light"] {
        assert!(!by_day(words), "{words}");
    }
}

impl Default for Host {
    fn default() -> Self {
        Host { model: |_, _, _| None, size: |_| None, things: Vec::new, animals: Vec::new, sound: |_, _, _| false, act: |_, _, _| {}, real: false, indoors: true, day: false }
    }
}

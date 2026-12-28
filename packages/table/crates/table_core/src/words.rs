//! Every word the package itself says to a player, English and German. The only place they stand in.

#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Lang {
    #[default]
    En,
    De,
}

const WORDS: &[(&str, [&str; 2])] = &[
    ("you", ["you", "du"]),
    ("your_turn", ["Your turn", "Du bist dran"]),
    ("turn_of", ["{}'s turn", "{} ist dran"]),
    ("thinks", ["{} is thinking", "{} überlegt"]),
    ("not_your_turn", ["{} is playing now", "Jetzt spielt {}"]),
    ("dealing", ["Dealing", "Es wird ausgeteilt"]),
    ("cards", ["{} cards", "{} Karten"]),
    ("card", ["1 card", "1 Karte"]),
    ("not_now", ["That is not possible now", "Das geht jetzt nicht"]),
    ("is_over", ["This round is over", "Diese Runde ist vorbei"]),
    ("you_win", ["You win", "Du hast gewonnen"]),
    ("you_lose", ["You lose this time", "Diesmal hast du verloren"]),
    ("wins", ["{} wins", "{} gewinnt"]),
    ("win", ["{} win", "{} gewinnen"]),
    ("loses", ["{} loses", "{} verliert"]),
    ("lose", ["{} lose", "{} verlieren"]),
    ("and", ["and", "und"]),
    ("draw", ["A draw", "Unentschieden"]),
    ("hand_over", ["{}, it is your turn. Nobody else looks", "{}, du bist dran. Niemand sonst schaut hin"]),
    ("ready", ["I am ready", "Ich bin so weit"]),
    ("take_back", ["Take back", "Zurücknehmen"]),
    ("took_back", ["took that back", "das zurückgenommen"]),
    ("skip", ["Faster", "Schneller"]),
    ("player", ["Player {}", "Spieler {}"]),
    ("old_round", ["This round comes from another version and cannot go on", "Diese Runde kommt aus einer anderen Version und kann nicht weitergehen"]),
];

/// A word or sentence by its name; "" when there is none. `{}` stands for a name.
pub fn word(name: &str, lang: Lang) -> &'static str {
    WORDS.iter().find(|(known, _)| *known == name).map_or("", |(_, words)| words[lang as usize])
}
/// The same with a name in it, and a large letter at the beginning.
pub(crate) fn with(name: &str, who: &str, lang: Lang) -> String {
    let text = word(name, lang).replace("{}", who);
    let mut letters = text.chars();
    letters.next().map_or(String::new(), |first| first.to_uppercase().chain(letters).collect())
}

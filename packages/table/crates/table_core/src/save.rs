//! A round as one line of text, for the host's saving: how it began and the number of every move. The game itself
//! writes nothing for it.
use crate::{Game, Lang, Player, Round, Start, Strength, TakeBack, Who, MOST_SEATS};

const FORM: &str = "table 1";

impl<G: Game> Round<G> {
    pub fn save(&self) -> String {
        let start = self.start();
        let players: Vec<String> = start.players.iter().map(|player| {
            let who = match player.who {
                Who::Person => "p",
                Who::House => "h",
                Who::Computer(strength) => ["0", "1", "2"][strength.number()],
            };
            format!("{who}{}", player.name)
        }).collect();
        let moves: Vec<String> = self.played().iter().map(u16::to_string).collect();
        let line = [FORM.to_string(), start.seed.to_string(), start.first.to_string(), (start.lang as usize).to_string(), (start.take_back as usize).to_string(),
         players.iter().map(|name| clean(name)).collect::<Vec<_>>().join("\u{1f}"), clean(&start.level), self.sum().to_string(), moves.join(" ")].join("\u{1e}");
        format!("{line}\u{1e}{}", check(&line))
    }
    /// The round goes on. `Err`: it comes from another version of the rules; the sentence is for the player.
    pub fn load(text: &str) -> Result<Self, String> {
        let old = || crate::word("old_round", Lang::En).to_string();
        // A line that was cut off or changed is not even tried.
        let (line, sum) = text.trim_end().rsplit_once('\u{1e}').ok_or_else(old)?;
        if check(line).to_string() != sum {
            return Err(old());
        }
        let parts: Vec<&str> = line.split('\u{1e}').collect();
        let [FORM, seed, first, lang, back, players, level, sum, moves] = parts[..] else { return Err(old()) };
        let players = players.split('\u{1f}').map(|player| {
            let mut letters = player.chars();
            let who = match letters.next()? {
                'p' => Who::Person,
                'h' => Who::House,
                number => Who::Computer(*Strength::ALL.get(number.to_digit(10)? as usize)?),
            };
            Some(Player { name: letters.collect(), who })
        }).collect::<Option<Vec<_>>>().filter(|players| players.len() <= MOST_SEATS).ok_or_else(old)?;
        let start = Start {
            players,
            first: first.parse().map_err(|_| old())?,
            seed: seed.parse().map_err(|_| old())?,
            level: level.to_string(),
            take_back: match back { "1" => TakeBack::Free, "2" => TakeBack::Never, _ => TakeBack::Fair },
            lang: if lang == "1" { Lang::De } else { Lang::En },
            in_turn: false,         // who begins is settled
        };
        let old = || crate::word("old_round", start.lang).to_string();
        let numbers = moves.split_whitespace().map(str::parse).collect::<Result<Vec<u16>, _>>().map_err(|_| old())?;
        let mut round = Self::again(start.clone(), &numbers).filter(|round| round.sum().to_string() == sum).ok_or_else(old)?;
        round.take_steps();
        round.nobody_there();
        Ok(round)
    }
    /// How the table lies and whose turn it is, in one number: a round saved by other rules does not come out the same.
    fn sum(&self) -> u64 {
        self.game().things().key().rotate_left(7) ^ self.turn() as u64
    }
}

fn check(line: &str) -> u64 {
    line.bytes().fold(17, |sum, letter| crate::luck::mix(sum ^ letter as u64))
}

fn clean(text: &str) -> String {
    text.chars().filter(|letter| !matches!(letter, '\u{1e}' | '\u{1f}')).collect()
}

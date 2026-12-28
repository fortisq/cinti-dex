//! Who sits at the table, and how a round begins.
use crate::Lang;

/// A place at the table, from 0. The next one to the left is one more. Seat 0 sits at the near side of the picture.
pub type Seat = usize;
/// No table has more.
pub const MOST_SEATS: usize = 8;

/// How well the computer plays.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq, Hash)]
pub enum Strength {
    /// Overlooks much and forgets what it has seen.
    Easy,
    #[default]
    Middle,
    /// Plays as well as it can in good time.
    Strong,
}

impl Strength {
    pub const ALL: [Strength; 3] = [Strength::Easy, Strength::Middle, Strength::Strong];
    /// 0, 1, 2.
    pub fn number(self) -> usize {
        self as usize
    }
}

/// Who plays a seat.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Who {
    Person,
    Computer(Strength),
    /// Only follows the rules and wants nothing: the dealer of a casino. It has one legal move at a time.
    House,
}

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Player {
    pub name: String,
    pub who: Who,
}

/// When a person may take a move back.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum TakeBack {
    /// As long as no die was rolled, no card was shuffled and nobody has seen anything new since.
    #[default]
    Fair,
    /// Always: a puzzle, a patience, a lesson.
    Free,
    Never,
}

/// How a round begins. `Start::against(&["Pip", "Nell"]).strength(Strength::Strong)`.
#[derive(Clone, Debug, PartialEq)]
pub struct Start {
    pub players: Vec<Player>,
    /// Who begins.
    pub first: Seat,
    /// The same number gives the same cards and dice.
    pub seed: u64,
    /// What the level says (`flow.level().data`), for puzzles and variants; else "".
    pub level: String,
    pub take_back: TakeBack,
    pub lang: Lang,
    /// Every round somebody else begins: the colours change, the next one deals.
    pub in_turn: bool,
}

impl Start {
    fn with(players: Vec<Player>) -> Self {
        Start { players, first: 0, seed: 1, level: String::new(), take_back: TakeBack::Fair, lang: Lang::En, in_turn: false }.seated()
    }
    /// At least one plays, no more than the table has seats, and one of them begins.
    pub(crate) fn seated(mut self) -> Self {
        self.players.truncate(MOST_SEATS);
        if self.players.is_empty() {
            self.players.push(Player { name: String::new(), who: Who::Person });
        }
        self.first %= self.players.len();
        self
    }
    /// One person and no opponent.
    pub fn solo() -> Self {
        Start { take_back: TakeBack::Free, ..Self::with(vec![Player { name: String::new(), who: Who::Person }]) }
    }
    /// One person at seat 0, the computer plays the others.
    pub fn against(names: &[&str]) -> Self {
        let others = names.iter().map(|name| Player { name: name.to_string(), who: Who::Computer(Strength::Middle) });
        Self::with(std::iter::once(Player { name: String::new(), who: Who::Person }).chain(others).collect())
    }
    /// People at one PC.
    pub fn people(names: &[&str]) -> Self {
        Self::with(names.iter().map(|name| Player { name: name.to_string(), who: Who::Person }).collect())
    }
    /// One more seat that only follows the rules: the dealer. A card he has dealt cannot be given back, also not when one
    /// plays alone against him.
    pub fn house(mut self, name: &str) -> Self {
        self.take_back = TakeBack::Fair;
        if self.players.len() < MOST_SEATS {
            self.players.push(Player { name: name.to_string(), who: Who::House });
        }
        self
    }
    /// How well all computer players play.
    pub fn strength(mut self, strength: Strength) -> Self {
        for player in &mut self.players {
            if let Who::Computer(old) = &mut player.who {
                *old = strength;
            }
        }
        self
    }
    pub fn first(mut self, seat: Seat) -> Self {
        self.first = seat % self.players.len().max(1);
        self
    }
    /// Whoever begins changes from round to round: with `start.first` as the dark side the colours change too.
    pub fn in_turn(mut self) -> Self {
        self.in_turn = true;
        self
    }
    /// After so many finished rounds: who begins now. The dealer of a casino never does.
    pub fn after(mut self, rounds: usize) -> Self {
        let players = self.players.iter().filter(|player| player.who != Who::House).count().max(1);
        if self.in_turn {
            self.first = (self.first + rounds) % players;
        }
        self
    }
    /// How many people at this PC play.
    pub fn persons(&self) -> usize {
        self.players.iter().filter(|player| player.who == Who::Person).count()
    }
    /// The same round for two people at one PC: the second one takes the seat of the first opponent.
    pub fn for_two(mut self) -> Self {
        if let Some(seat) = self.players.iter().position(|player| matches!(player.who, Who::Computer(_))).filter(|_| self.persons() == 1) {
            self.players[seat].who = Who::Person;
            for (number, player) in self.players.iter_mut().filter(|player| player.who == Who::Person).enumerate() {
                player.name = crate::word("player", self.lang).replace("{}", &(number + 1).to_string());
            }
        }
        self
    }
    pub fn seed(mut self, seed: u64) -> Self {
        self.seed = seed;
        self
    }
    pub fn level(mut self, data: &str) -> Self {
        self.level = data.to_string();
        self
    }
    pub fn take_back(mut self, when: TakeBack) -> Self {
        self.take_back = when;
        self
    }
    pub fn lang(mut self, lang: Lang) -> Self {
        self.lang = lang;
        self
    }
    /// How many sit there.
    pub fn seats(&self) -> usize {
        self.players.len()
    }
    pub fn names(&self) -> Names {
        let alone = self.players.iter().filter(|player| player.who == Who::Person).count() == 1;
        Names { names: self.players.iter().map(|player| if player.who == Who::Person && (alone || player.name.is_empty()) {
            crate::word("you", self.lang).to_string()
        } else {
            player.name.clone()
        }).collect(), lang: self.lang }
    }
}

/// What the players are called: `who.of(2)`. The one person at the PC is "you". `who.lang` is for `Card::name`.
#[derive(Default, Clone, Debug, PartialEq)]
pub struct Names {
    names: Vec<String>,
    pub lang: Lang,
}

impl Names {
    pub fn of(&self, seat: Seat) -> &str {
        self.names.get(seat).map_or("", String::as_str)
    }
}

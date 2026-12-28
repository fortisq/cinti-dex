//! One round at the table: whose turn it is, what a click means, taking back, the list of moves.
use crate::{word, words, End, Game, Gesture, Luck, Names, Seat, Start, Step, TakeBack, Thinker, Touch, Who};

/// What the round waits for.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum Next {
    /// This person decides: `touch`.
    Person(Seat),
    /// The computer or the house decides: `thinker`, then `play`.
    Computer(Seat),
    /// The one move happens by itself after a moment: `play(0)`.
    Itself,
    /// Somebody else sits down at the PC, and there are hidden cards: `ready` when the seat has changed.
    HandOver(Seat),
    Over,
}

/// What a touch did.
#[derive(Clone, Debug, PartialEq)]
pub enum Picked {
    /// It was a whole move, and it is done.
    Played,
    /// It goes on: `lit` says where.
    More,
    /// Put down again.
    LetGo,
    /// It does nothing, and this is why, in one short sentence for the player.
    No(String),
}

/// One line of the list of moves.
#[derive(Clone, Debug, PartialEq)]
pub struct Line {
    pub seat: Seat,
    pub text: String,
}

struct Before<G> {
    game: G,
    luck: Luck,
    /// A person had a choice here: taking back leads to this place.
    choice: Option<Seat>,
}

/// A round that is being played.
pub struct Round<G: Game> {
    game: G,
    start: Start,
    luck: Luck,
    names: Names,
    moves: Vec<G::Move>,
    gestures: Vec<Gesture>,
    picked: Vec<Touch>,
    /// The number of each move among the legal ones: with the start this is the whole round.
    played: Vec<u16>,
    log: Vec<Line>,
    before: Vec<Before<G>>,
    steps: Vec<Step>,
    eyes: Option<Seat>,
}

impl<G: Game> Round<G> {
    pub fn new(start: Start) -> Self {
        let start = start.seated();
        let mut luck = Luck::new(start.seed);
        let mut game = G::begin(&start, &mut luck);
        // What was put out in `begin` is replayed, so the picture shows how it was dealt.
        let steps = game.things_mut().take_steps();
        game.things_mut().note_steps(false);
        let mut people = (0..start.seats()).filter(|seat| start.players[*seat].who == Who::Person);
        let eyes = match (people.next(), people.next()) {
            (Some(one), None) => Some(one),
            (None, _) => Some(0),
            // The first one sits down only when he has said so.
            (Some(_), Some(_)) => None,
        };
        let mut round = Round {
            names: start.names(), game, start, luck, moves: Vec::new(), gestures: Vec::new(), picked: Vec::new(),
            played: Vec::new(), log: Vec::new(), before: Vec::new(), steps, eyes,
        };
        round.look();
        round
    }

    // ---- what is ----

    pub fn game(&self) -> &G {
        &self.game
    }
    pub fn start(&self) -> &Start {
        &self.start
    }
    pub fn names(&self) -> &Names {
        &self.names
    }
    pub fn turn(&self) -> Seat {
        self.game.turn()
    }
    /// All legal moves of now, always in the same order.
    pub fn moves(&self) -> &[G::Move] {
        &self.moves
    }
    pub fn gestures(&self) -> &[Gesture] {
        &self.gestures
    }
    pub fn end(&self) -> Option<End> {
        self.game.end()
    }
    /// The last sentence, when it is over.
    pub fn verdict(&self) -> Option<String> {
        self.end().map(|end| self.game.verdict(end, &self.start))
    }
    pub fn log(&self) -> &[Line] {
        &self.log
    }
    /// How many moves were played.
    pub fn count(&self) -> usize {
        self.played.len()
    }
    pub fn next(&self) -> Next {
        let seat = self.turn();
        if self.end().is_some() {
            Next::Over
        } else if self.moves.len() == 1 && self.gestures[0].happens_by_itself() {
            Next::Itself
        } else if self.start.players.get(seat).is_none_or(|player| player.who != Who::Person) {
            Next::Computer(seat)
        } else if self.eyes != Some(seat) && self.people().any(|person| self.game.things().secrets(person)) {
            Next::HandOver(seat)
        } else {
            Next::Person(seat)
        }
    }
    /// With whose eyes the picture is seen. `None`: the seat is just changing, and all hidden cards lie face down.
    pub fn eyes(&self) -> Option<Seat> {
        self.eyes.filter(|_| !matches!(self.next(), Next::HandOver(_)))
    }
    fn people(&self) -> impl Iterator<Item = Seat> + '_ {
        (0..self.start.seats()).filter(|seat| self.start.players[*seat].who == Who::Person)
    }
    /// The next person sits there now. Does nothing when nobody was asked to sit down.
    pub fn ready(&mut self) {
        if let Next::HandOver(seat) = self.next() {
            self.eyes = Some(seat);
        }
    }
    /// Somebody else plays this seat from now on: a person gets up and the computer goes on for him, or the other way round.
    pub fn seat(&mut self, seat: Seat, who: Who) {
        let Some(player) = self.start.players.get_mut(seat) else { return };
        player.who = who;
        self.names = self.start.names();
        let people: Vec<Seat> = self.people().collect();
        if people.len() < 2 {
            self.eyes = people.first().copied().or(Some(0)); // one alone at the PC always looks with his own eyes
        } else if self.eyes == Some(seat) {
            self.eyes = None;
        }
        self.look();
    }
    /// The line at the top: whose turn it is.
    pub fn headline(&self) -> String {
        let (seat, lang) = (self.turn(), self.start.lang);
        let name = self.names.of(seat);
        match self.next() {
            Next::Over => self.verdict().unwrap_or_default(),
            Next::HandOver(_) => words::with("hand_over", name, lang),
            _ if self.start.players.get(seat).is_some_and(|player| player.who == Who::Person) => {
                if name == word("you", lang) { word("your_turn", lang).into() } else { words::with("turn_of", name, lang) }
            }
            Next::Computer(_) => words::with("thinks", name, lang),
            _ => words::with("turn_of", name, lang),
        }
    }
    /// What the person should do now; "" when it is somebody else's turn.
    pub fn task(&self) -> String {
        if matches!(self.next(), Next::Person(_)) { self.game.task(&self.names) } else { String::new() }
    }

    // ---- moves ----

    /// Plays one of `moves` by its number.
    pub fn play(&mut self, number: usize) -> bool {
        let Some(mv) = self.moves.get(number).cloned() else { return false };
        if self.end().is_some() {
            return false;
        }
        let seat = self.turn();
        let choice = matches!(self.next(), Next::Person(_)).then_some(seat);
        self.before.push(Before { game: self.game.clone(), luck: self.luck.clone(), choice });
        self.game.things_mut().note_steps(true);
        self.game.play(&mv, &mut self.luck);
        self.steps.extend(self.game.things_mut().take_steps());
        self.game.things_mut().note_steps(false);
        let text = self.before.last().map_or(String::new(), |before| before.game.say(&mv, &self.game, &self.names));
        if !text.is_empty() {
            self.log.push(Line { seat, text });
        }
        self.played.push(number as u16);
        self.look();
        true
    }
    pub fn play_move(&mut self, mv: &G::Move) -> bool {
        self.moves.iter().position(|one| one == mv).is_some_and(|number| self.play(number))
    }
    /// What happened since the last time, for the picture.
    pub fn take_steps(&mut self) -> Vec<Step> {
        std::mem::take(&mut self.steps)
    }

    // ---- the hand of a person ----

    /// Somebody touched this.
    pub fn touch(&mut self, touch: Touch) -> Picked {
        let Next::Person(seat) = self.next() else {
            return Picked::No(self.refusal(None, touch));
        };
        if self.picked.last().is_some_and(|last| self.same(*last, touch)) && self.fitting(&self.with(touch)).is_empty() {
            self.picked.pop();
            return Picked::LetGo;
        }
        let mut wanted = self.with(touch);
        if self.finishing(touch).is_none() && self.fitting(&wanted).is_empty() {
            wanted = vec![touch]; // something else was meant
        }
        if let Some(number) = self.finishing(touch) {
            self.play(number);
            return Picked::Played;
        }
        match self.fitting(&wanted)[..] {
            [] => Picked::No(self.refusal(Some(seat), touch)),
            [one] if self.gestures[one].touches.len() == wanted.len() => {
                self.play(one);
                Picked::Played
            }
            _ => {
                self.picked = wanted;
                Picked::More
            }
        }
    }
    /// Whether this touch would play a move at once: whoever clicks may still think better of it until the button is up.
    pub fn completes(&self, touch: Touch) -> bool {
        if !matches!(self.next(), Next::Person(_)) || self.picked.last().is_some_and(|last| self.same(*last, touch)) && self.fitting(&self.with(touch)).is_empty() {
            return false;
        }
        let whole = |touches: Vec<Touch>| match self.fitting(&touches)[..] {
            [] => None,
            [one] => Some(self.gestures[one].touches.len() == touches.len()),
            _ => Some(false),
        };
        self.finishing(touch).is_some() || whole(self.with(touch)).or_else(|| whole(vec![touch])).unwrap_or(false)
    }
    /// What was touched for the move that is being made.
    pub fn picked(&self) -> &[Touch] {
        &self.picked
    }
    pub fn let_go(&mut self) {
        self.picked.clear();
    }
    /// Everything that leads on when it is touched next: these light up.
    pub fn lit(&self) -> Vec<Touch> {
        let mut lit = Vec::new();
        if !matches!(self.next(), Next::Person(_)) {
            return lit;
        }
        for number in self.fitting(&self.picked) {
            let gesture = &self.gestures[number];
            if gesture.touches.len() == self.picked.len() {
                lit.push(Touch::Button(if gesture.done.is_empty() { "OK" } else { gesture.done }));
            } else if gesture.any_order {
                lit.extend(gesture.touches.iter().filter(|touch| !self.picked.iter().any(|one| self.same(*one, **touch))));
            } else {
                lit.push(gesture.touches[self.picked.len()]);
            }
        }
        let mut once: Vec<Touch> = Vec::new();
        lit.into_iter().for_each(|touch| if !once.contains(&touch) { once.push(touch) });
        once
    }

    fn with(&self, touch: Touch) -> Vec<Touch> {
        self.picked.iter().copied().chain([touch]).collect()
    }
    /// A piece is as good as the field it stands on, and the top card as good as its pile.
    fn same(&self, one: Touch, other: Touch) -> bool {
        let things = self.game.things();
        one == other || match (one, other) {
            (Touch::Thing(id), Touch::Spot(spot)) | (Touch::Spot(spot), Touch::Thing(id)) => {
                things.spot(id) == spot && !matches!(spot, crate::Spot::Hand(_))
            }
            _ => false,
        }
    }
    /// The numbers of the moves that can still become of these touches.
    fn fitting(&self, touches: &[Touch]) -> Vec<usize> {
        (0..self.gestures.len()).filter(|number| {
            let gesture = &self.gestures[*number];
            touches.len() <= gesture.touches.len() && if gesture.any_order {
                touches.iter().enumerate().all(|(n, touch)| {
                    gesture.touches.iter().any(|one| self.same(*one, *touch)) && !touches[..n].iter().any(|one| self.same(*one, *touch))
                })
            } else {
                touches.iter().zip(&gesture.touches).all(|(touch, one)| self.same(*one, *touch))
            }
        }).collect()
    }
    /// The move that this button ends.
    fn finishing(&self, touch: Touch) -> Option<usize> {
        let Touch::Button(words) = touch else { return None };
        self.fitting(&self.picked).into_iter().find(|number| {
            let gesture = &self.gestures[*number];
            !self.picked.is_empty() && gesture.touches.len() == self.picked.len() && (gesture.done == words || gesture.done.is_empty() && words == "OK")
        })
    }
    fn refusal(&self, seat: Option<Seat>, touch: Touch) -> String {
        let lang = self.start.lang;
        match seat {
            _ if self.end().is_some() => word("is_over", lang).into(),
            None => words::with("not_your_turn", self.names.of(self.turn()), lang),
            Some(seat) => {
                // A click on a field means the piece on it, too.
                let upon = if let Touch::Spot(spot) = touch { self.game.things().top(spot).map(Touch::Thing) } else { None };
                self.game.why_not(seat, touch, &self.names).or_else(|| self.game.why_not(seat, upon?, &self.names)).unwrap_or_else(|| word("not_now", lang).into())
            }
        }
    }

    // ---- taking back ----

    /// Where taking back would lead, when it is allowed.
    fn way_back(&self) -> Option<usize> {
        let to = self.before.iter().rposition(|before| before.choice.is_some())?;
        let old = &self.before[to];
        let fair = || {
            let (then, now) = (old.game.things(), self.game.things());
            let news = |seat: Seat| now.ids().any(|id| now.knows(seat, id) && !then.knows(seat, id));
            old.luck.used() == self.luck.used() && !self.people().any(news)
        };
        match self.start.take_back {
            TakeBack::Never => None,
            TakeBack::Free => Some(to),
            TakeBack::Fair => fair().then_some(to),
        }
    }
    pub fn can_take_back(&self) -> bool {
        self.way_back().is_some()
    }
    /// Back to the last decision of a person. The picture then takes `game().things()` as it is.
    pub fn take_back(&mut self) -> bool {
        let Some(to) = self.way_back() else { return false };
        let Some(mut round) = Self::again(self.start.clone(), &self.played[..to]) else { return false };
        round.steps.clear();
        round.eyes = self.eyes; // with hidden cards the other one has to sit down again
        round.look();
        *self = round;
        true
    }
    /// The same round from its start and the numbers of its moves.
    pub(crate) fn again(start: Start, numbers: &[u16]) -> Option<Self> {
        let mut round = Self::new(start);
        for number in numbers {
            if matches!(round.next(), Next::HandOver(_)) {
                round.ready();
            }
            if !round.play(*number as usize) {
                return None;
            }
        }
        Some(round)
    }
    pub(crate) fn played(&self) -> &[u16] {
        &self.played
    }
    /// Whoever opens a saved round is not yet known to be the one whose cards lie there.
    pub(crate) fn nobody_there(&mut self) {
        if self.people().count() > 1 {
            self.eyes = None;
            self.look();
        }
    }
    /// How often chance was asked.
    pub(crate) fn chance(&self) -> u32 {
        self.luck.used()
    }

    // ---- the opponent ----

    /// The one who decides for the seat whose turn it is. It can be sent to another thread; the answer is a number for `play`.
    pub fn thinker(&self) -> Thinker<G> {
        let strength = match self.start.players.get(self.turn()).map(|player| player.who) {
            Some(Who::Computer(strength)) => strength,
            _ => crate::Strength::Middle,
        };
        Thinker::new(&self.game, strength, self.start.seed ^ (self.played.len() as u64).wrapping_mul(0x9E37_79B9)).alone(self.start.seats() == 1)
    }

    fn look(&mut self) {
        self.picked.clear();
        self.moves = if self.end().is_some() { Vec::new() } else { self.game.moves() };
        self.gestures = self.moves.iter().map(|mv| self.game.gesture(mv)).collect();
        if let Next::Person(seat) = self.next() {
            self.eyes = Some(seat);
        }
    }
}

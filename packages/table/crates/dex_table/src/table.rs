//! Time at the table: a step is shown, then the next; then whoever has to decide decides.
use crate::{Look, TableNews};
use bevy::prelude::*;
use bevy::tasks::{block_on, futures_lite::future, AsyncComputeTaskPool, Task};
use std::collections::VecDeque;
use table_core::{Game, Next, Pace, Picked, Round, Spot, Start, Step, Things, Touch, Who};

/// This step is shown now, and takes so long.
#[derive(Message, Clone, Debug)]
pub struct Shows {
    pub step: Step,
    pub seconds: f32,
    /// More of the same follow at once: cards that are dealt.
    pub quick: bool,
}

/// The round that is being played, and the picture of it.
#[derive(Resource)]
pub struct Table<G: Game> {
    round: Option<Round<G>>,
    /// What one sees: some steps behind the true table.
    picture: Things,
    waiting: VecDeque<Step>,
    left: f32,
    rested: f32,
    thinking: Option<Task<usize>>,
    thought: Option<usize>,
    pace: Pace,
    /// What moves now moves at once.
    hurry: bool,
    /// Everybody is quicker until somebody at this PC has to decide.
    rush: bool,
    /// How often that has made somebody quicker.
    pub(crate) hurried: usize,
    told: usize,
    ended: bool,
    /// What moves now is dealt to several players, and it is nobody's turn yet.
    deals: bool,
    /// Counts up when the picture is a new one and nothing of the old one may stay.
    pub(crate) fresh: u32,
    /// What there is to tell; `screen` sends it.
    pub(crate) news: Vec<TableNews>,
}

/// So long there is at least to notice a slip and to press Z.
const SLIP: f32 = 1.5;

/// Do these steps give something to the hands of several players?
fn deals<'a>(steps: impl Iterator<Item = &'a Step>) -> bool {
    let mut first = None;
    steps.filter_map(|step| if let Step::Go { from: Spot::Pile(_), to: Spot::Hand(seat), .. } = step { Some(*seat) } else { None }).any(|seat| *first.get_or_insert(seat) != seat)
}

impl<G: Game> Table<G> {
    pub(crate) fn new(pace: Pace) -> Self {
        Table {
            round: None, picture: Things::default(), waiting: VecDeque::new(), left: 0.0, rested: 0.0, thinking: None, thought: None, pace,
            hurry: false, rush: false, hurried: 0, told: 0, ended: false, deals: false, fresh: 0, news: Vec::new(),
        }
    }
    /// A new round. Everything of the last one is gone.
    pub fn begin(&mut self, start: Start) {
        self.sit(Round::new(start), false);
    }
    /// The round that `save` wrote down goes on. The sentence is for the player: it comes from another version.
    pub fn go_on(&mut self, saved: &str) -> Result<(), String> {
        self.sit(Round::load(saved)?, true);
        Ok(())
    }
    fn sit(&mut self, mut round: Round<G>, at_once: bool) {
        let fresh = self.fresh + 1;
        *self = Table { fresh, hurried: self.hurried, ..Table::new(self.pace) };
        self.waiting = round.take_steps().into();
        self.deals = deals(self.waiting.iter());
        if at_once {
            self.waiting.clear();
            self.picture = round.game().things().clone();
            self.told = round.log().len();
        }
        self.round = Some(round);
    }
    /// The round itself, for everything one wants to know: `table.round()?.game()`.
    pub fn round(&self) -> Option<&Round<G>> {
        self.round.as_ref()
    }
    /// The table as one sees it now.
    pub fn picture(&self) -> &Things {
        &self.picture
    }
    /// Something is still moving.
    pub fn busy(&self) -> bool {
        !self.waiting.is_empty() || self.left > 0.0
    }
    /// Everybody is given something just now.
    pub fn dealing(&self) -> bool {
        self.deals && self.busy()
    }
    /// What is still to come on the table has come, all at once.
    pub fn lie_there(&mut self) {
        while let Some(step) = self.waiting.pop_front() {
            self.picture.follow(&step);
        }
        self.left = 0.0;
        self.fresh += 1;
    }
    /// The whole round in one line, for the host's saving.
    pub fn save(&self) -> Option<String> {
        self.round.as_ref().map(Round::save)
    }

    /// The same, when there is a move that is not kept yet. The rules are ahead of the picture: a move is kept as soon as it is made, and not
    /// only when the card has arrived. `kept`: how many moves the last line had.
    pub fn unsaved(&self, kept: usize) -> Option<String> {
        self.round.as_ref().filter(|round| round.count() != kept && round.count() > 0).map(Round::save)
    }

    // ---- what a person does ----

    /// Somebody clicked here. While something still moves, a click makes it quick.
    pub fn touch(&mut self, touch: Touch) -> Picked {
        if self.busy() {
            self.hurry = true;
            return Picked::More;
        }
        let Some(round) = &mut self.round else { return Picked::LetGo };
        let picked = round.touch(touch);
        match &picked {
            Picked::Played => self.moved(),
            Picked::No(why) => self.news.push(TableNews::Refused(why.clone())),
            _ => {}
        }
        picked
    }
    /// Whether a click here would play a move at once.
    pub fn completes(&self, touch: Touch) -> bool {
        !self.busy() && self.round.as_ref().is_some_and(|round| round.completes(touch))
    }
    /// Whatever was picked up goes back.
    pub fn let_go(&mut self) {
        if let Some(round) = &mut self.round {
            round.let_go();
        }
    }
    /// What may be touched next.
    pub fn lit(&self) -> Vec<Touch> {
        if self.busy() { Vec::new() } else { self.round.as_ref().map(Round::lit).unwrap_or_default() }
    }
    /// The next person sits there now.
    pub fn ready(&mut self) {
        if let Some(round) = &mut self.round {
            round.ready();
        }
    }
    pub fn take_back(&mut self) -> bool {
        let Some(round) = self.round.as_mut().filter(|round| round.can_take_back()) else { return false };
        round.take_back();
        self.picture = round.game().things().clone();
        self.told = round.log().len();
        (self.thinking, self.thought) = (None, None);
        self.waiting.clear();
        (self.left, self.rested, self.ended) = (0.0, 0.0, false);
        self.fresh += 1;
        self.news.push(TableNews::TookBack);
        true
    }
    /// What moves now moves at once, and everybody is quicker until it is the turn of somebody at this PC.
    pub fn skip(&mut self) {
        if !self.busy() && !self.round.as_ref().is_some_and(|round| matches!(round.next(), Next::Computer(_) | Next::Itself)) {
            return; // one's own turn
        }
        self.hurried += usize::from(!self.rush);
        (self.hurry, self.rush) = (true, true);
    }
    /// Plays a legal move by its number: for tests, films and a hint.
    pub fn play(&mut self, number: usize) -> bool {
        let played = self.round.as_mut().is_some_and(|round| round.play(number));
        if played {
            self.moved();
        }
        played
    }

    fn moved(&mut self) {
        (self.thinking, self.thought) = (None, None);
        self.rested = 0.0;
        self.hurry = false;
        let Some(round) = &mut self.round else { return };
        let steps = round.take_steps();
        self.deals = deals(steps.iter());
        self.waiting.extend(steps);
        for line in round.log().iter().skip(self.told) {
            self.news.push(TableNews::Moved { seat: line.seat, who: round.names().of(line.seat).to_string(), text: line.text.clone() });
        }
        self.told = round.log().len();
    }

    /// How long everything takes, against its usual time.
    fn speed(&self) -> f32 {
        if self.rush { 0.3 } else { 1.0 }
    }

    /// The next step for the picture, when the last one is over.
    fn step(&mut self, seconds: f32) -> Vec<Shows> {
        let mut shows = Vec::new();
        self.left -= seconds;
        while self.left <= 0.0 {
            let Some(step) = self.waiting.pop_front() else { break };
            let usual = self.pace.seconds(&step, self.waiting.front());
            let seconds = usual * if self.hurry { 0.12 } else { self.speed() };
            self.picture.follow(&step);
            self.left = self.left.max(-0.1) + seconds;
            shows.push(Shows { quick: usual < self.pace.go, step, seconds: seconds.max(0.01) });
        }
        if self.waiting.is_empty() {
            self.left = self.left.max(0.0);
        }
        shows
    }

    /// Nothing moves: whoever is next decides.
    fn decide(&mut self, seconds: f32, look: &Look) {
        let Some(round) = &self.round else { return };
        self.rested += seconds;
        let seat = round.turn();
        match round.next() {
            Next::Over => {
                if !self.ended {
                    self.ended = true;
                    self.news.push(TableNews::Over);
                }
            }
            Next::Itself if self.rested >= self.pace.look * self.speed() => {
                self.play(0);
            }
            Next::HandOver(_) if look.alone => self.ready(),
            next if matches!(next, Next::Computer(_)) || look.alone && matches!(next, Next::Person(_)) => {
                let thinker = round.thinker();
                let long_enough = self.pace.thinking(match round.start().players.get(seat).map(|player| player.who) {
                    Some(Who::Computer(strength)) => strength,
                    _ => Default::default(),
                });
                // With hidden cards a card can only be taken back until the next one has played: so long he waits for a slip of the hand.
                let hides = (0..round.start().seats()).any(|seat| crate::screen::hidden_cards(round.game().things(), seat, round.eyes()).is_some());
                let long_enough = if !look.alone && hides && round.can_take_back() { long_enough.max(SLIP) } else { long_enough };
                if self.thought.is_none() && self.thinking.is_none() {
                    self.thinking = Some(AsyncComputeTaskPool::get().spawn(async move { thinker.think() }));
                }
                let over = self.rested >= long_enough * self.speed();
                if let Some(task) = &mut self.thinking {
                    // In a film every picture waits for the answer, so it is the same film every time.
                    self.thought = if look.steady && over { Some(block_on(task)) } else { block_on(future::poll_once(task)) };
                    if self.thought.is_some() {
                        self.thinking = None;
                    }
                }
                if let Some(number) = self.thought.filter(|_| over) {
                    self.play(number);
                }
            }
            _ => {}
        }
    }
}

pub(crate) fn go_on<G: Game>(time: Res<Time>, look: Res<Look>, mut table: ResMut<Table<G>>, mut shows: MessageWriter<Shows>) {
    if table.round.is_none() {
        return;
    }
    let seconds = time.delta_secs();
    if seconds <= 0.0 {
        return; // a page is open
    }
    table.pace = look.pace;
    shows.write_batch(table.step(seconds));
    if !table.busy() {
        table.hurry = false;
        let waits = table.round.as_ref().is_none_or(|round| matches!(round.next(), Next::Person(_) | Next::Over | Next::HandOver(_)));
        table.rush &= !waits || look.alone;
        table.decide(seconds, &look);
    }
}

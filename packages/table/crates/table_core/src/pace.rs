//! How fast it goes, in seconds. The picture and the length of a round in the proof use the same numbers.
use crate::{Step, Strength};

#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Pace {
    /// A person needs so long for a decision. Only for the proof.
    pub person: f32,
    /// The computer looks as if it thought, at least so long.
    pub think: f32,
    /// What happens by itself comes after so long, because one wants to see what lay there.
    pub look: f32,
    /// One thing goes from here to there.
    pub go: f32,
    /// From one dealt card to the next.
    pub deal: f32,
    pub turn: f32,
    pub roll: f32,
    pub shuffle: f32,
}

impl Default for Pace {
    fn default() -> Self {
        Pace { person: 5.0, think: 1.1, look: 1.0, go: 0.45, deal: 0.12, turn: 0.3, roll: 1.0, shuffle: 0.9 }
    }
}

impl Pace {
    /// So long until the next step begins. Many cards from one pile come quickly one after the other.
    pub fn seconds(&self, step: &Step, next: Option<&Step>) -> f32 {
        match (step, next) {
            (Step::Add { .. }, _) => 0.0,
            // It stays where it lies.
            (Step::Go { from, to, .. }, _) if from == to => 0.0,
            // A pile is gathered in one go; only what is dealt is followed card by card.
            (Step::Go { to: to @ crate::Spot::Pile(_), .. }, Some(Step::Go { to: again, .. })) if to == again => self.deal * 0.25,
            (Step::Go { from, .. }, Some(Step::Go { from: again, .. })) if from == again => self.deal,
            (Step::Go { to, .. }, Some(Step::Go { to: again, .. })) if to == again => self.deal,
            (Step::Go { .. } | Step::Pay { .. }, _) => self.go,
            (Step::Turn { .. } | Step::Change { .. }, _) => self.turn,
            (Step::Roll { .. }, _) => self.roll,
            // Mixed several times in a row, for luck or to decide something: that is one shuffle to whoever looks on.
            (Step::Shuffle { .. }, Some(Step::Shuffle { .. })) => 0.0,
            (Step::Shuffle { .. }, _) => self.shuffle,
        }
    }
    pub fn all(&self, steps: &[Step]) -> f32 {
        steps.iter().enumerate().map(|(n, step)| self.seconds(step, steps.get(n + 1))).sum()
    }
    /// The strong one thinks a little longer.
    pub fn thinking(&self, strength: Strength) -> f32 {
        self.think * [0.8, 1.0, 1.3][strength.number()]
    }
}

#[test]
fn several_shuffles_in_a_row_are_one_to_whoever_looks_on() {
    let pace = Pace::default();
    let mix = || Step::Shuffle { spot: crate::Spot::Pile(0), now: Vec::new() };
    assert_eq!(pace.all(&[mix(), mix(), mix(), mix()]), pace.shuffle);
}

#[test]
fn a_new_deal_is_there_in_a_few_seconds_however_the_rules_gather_the_cards() {
    use crate::{Card, Seen, Spot, Things};
    let pace = Pace::default();
    let mut things = Things::new();
    things.add_cards(Card::deck(), Spot::Pile(0));
    let all: Vec<_> = things.ids().collect();
    things.take_steps();
    things.note_steps(true);
    // Put where they lie already.
    all.iter().for_each(|id| things.go_as(*id, Spot::Pile(0), Seen::Nobody));
    assert_eq!(pace.all(&things.take_steps()), 0.0);
    // Fifteen are dealt one by one, the others gathered from the open pile at once.
    all.iter().take(15).enumerate().for_each(|(n, id)| things.go(*id, Spot::Hand(n % 3)));
    let dealt = pace.all(&things.take_steps());
    assert!((1.5..3.0).contains(&dealt), "{dealt}");
    all.iter().for_each(|id| things.go(*id, Spot::Pile(1)));
    let gathered = pace.all(&things.take_steps());
    assert!(gathered < 2.2, "{gathered}");
}

//! How a person makes a move with the mouse: the things and spots that are touched, one after the other. A click is
//! one touch, a drag is two, and so is a click here and a click there.
use crate::{Id, Spot};

/// One thing a hand can do.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Touch {
    Thing(Id),
    Spot(Spot),
    /// A button with these words. Only for what lies nowhere: "Stand", "Queen".
    Button(&'static str),
}

/// What has to be touched for one move.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct Gesture {
    pub touches: Vec<Touch>,
    /// They may come in any order: the cards of a set.
    pub any_order: bool,
    /// The button that ends it when more could follow: "Lay down". "" when nothing can.
    pub done: &'static str,
}

impl Gesture {
    /// Nobody has to do anything: when it is the only legal move, it happens after a moment. For everything a player should
    /// see before it goes on: a trick is taken, two wrong pictures turn back, a player who can do nothing passes.
    pub fn by_itself() -> Self {
        Self::default()
    }
    /// One click on a thing.
    pub fn click(id: Id) -> Self {
        Gesture { touches: vec![Touch::Thing(id)], ..Self::default() }
    }
    /// One click on a spot where perhaps nothing lies.
    pub fn click_spot(spot: Spot) -> Self {
        Gesture { touches: vec![Touch::Spot(spot)], ..Self::default() }
    }
    /// A thing goes to a spot, by dragging or with two clicks.
    pub fn drag(id: Id, to: Spot) -> Self {
        Gesture { touches: vec![Touch::Thing(id), Touch::Spot(to)], ..Self::default() }
    }
    /// A thing goes over several spots.
    pub fn path(id: Id, over: impl IntoIterator<Item = Spot>) -> Self {
        let touches = std::iter::once(Touch::Thing(id)).chain(over.into_iter().map(Touch::Spot)).collect();
        Gesture { touches, ..Self::default() }
    }
    /// Several things in any order, then the button.
    pub fn several(ids: &[Id], done: &'static str) -> Self {
        Gesture { touches: ids.iter().copied().map(Touch::Thing).collect(), any_order: true, done }
    }
    pub fn button(words: &'static str) -> Self {
        Gesture { touches: vec![Touch::Button(words)], ..Self::default() }
    }
    /// One more touch at the end: `Gesture::drag(pawn, field).then(Touch::Button("Queen"))`.
    pub fn then(mut self, touch: Touch) -> Self {
        self.touches.push(touch);
        self
    }
    pub fn happens_by_itself(&self) -> bool {
        self.touches.is_empty()
    }
}

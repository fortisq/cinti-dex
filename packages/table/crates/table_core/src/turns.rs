//! Whose turn it is, and in which part of the turn.
use crate::Seat;

/// `Turns::new(seats, first, Part::Draw)`. `P` is an enum of the game: the parts of one turn.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Turns<P> {
    seats: usize,
    now: Seat,
    part: P,
    back: bool,
    /// How often the turn was passed on.
    pub passed: u32,
}

impl<P: Copy + PartialEq> Turns<P> {
    pub fn new(seats: usize, first: Seat, part: P) -> Self {
        Turns { seats: seats.max(1), now: first % seats.max(1), part, back: false, passed: 0 }
    }
    pub fn now(&self) -> Seat {
        self.now
    }
    pub fn part(&self) -> P {
        self.part
    }
    pub fn is(&self, part: P) -> bool {
        self.part == part
    }
    pub fn seats(&self) -> usize {
        self.seats
    }
    /// The next part of the same turn.
    pub fn go(&mut self, part: P) {
        self.part = part;
    }
    /// The next seat begins with this part.
    pub fn next(&mut self, part: P) {
        self.next_of(part, |_| true);
    }
    /// The next seat that still plays: `self.turns.next_of(Part::Draw, |seat| !out[seat])`.
    pub fn next_of(&mut self, part: P, plays: impl Fn(Seat) -> bool) {
        for _ in 0..self.seats {
            self.now = if self.back { self.right_of(self.now) } else { self.left_of(self.now) };
            if plays(self.now) {
                break;
            }
        }
        self.part = part;
        self.passed += 1;
    }
    /// This seat is next, whoever it would have been: the winner of a trick leads.
    pub fn give(&mut self, seat: Seat, part: P) {
        self.now = seat % self.seats;
        self.part = part;
        self.passed += 1;
    }
    /// From now on it goes round the other way.
    pub fn turn_round(&mut self) {
        self.back = !self.back;
    }
    pub fn left_of(&self, seat: Seat) -> Seat {
        (seat + 1) % self.seats
    }
    pub fn right_of(&self, seat: Seat) -> Seat {
        (seat + self.seats - 1) % self.seats
    }
}

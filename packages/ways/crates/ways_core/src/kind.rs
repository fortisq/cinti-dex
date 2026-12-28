//! What moves: its size, how fast it is, how it turns, what ground it likes.

/// What the ground is made of. A number of your own up to 15 works as well.
pub type Surface = u8;
pub const OPEN: Surface = 0;
pub const ROAD: Surface = 1;
pub const MUD: Surface = 2;
/// Deep: nobody goes in, unless its kind says so.
pub const WATER: Surface = 3;
/// Carries people and animals, no vehicles.
pub const ICE: Surface = 4;
pub const SHALLOW: Surface = 5;
pub const GRASS: Surface = 6;
/// A deck over water or ice; everybody may use it.
pub const BRIDGE: Surface = 7;
pub(crate) const SURFACES: usize = 16;

/// How something moves. Begin with one of the ready ones and change what differs:
/// `Kind::tank(3.6, 7.0).speed(8.0).surface(MUD, 1.5)`.
#[derive(Clone, Debug, PartialEq)]
pub struct Kind {
    /// Metres from side to side and from end to end.
    pub width: f32,
    pub length: f32,
    /// Metres per second.
    pub speed: f32,
    /// Metres per second that it gains and loses in a second.
    pub gain: f32,
    pub brake: f32,
    /// Radians per second it turns at most.
    pub turn: f32,
    /// Radius of the smallest circle it can drive. 0: it turns on the spot.
    pub circle: f32,
    /// Walks: it is round, sidesteps, jumps out of the way of vehicles and can be nudged by others.
    pub walks: bool,
    /// How dear a metre is on each surface: 1 is usual, 0.5 is liked, 3 is avoided, infinite is closed.
    pub dear: [f32; SURFACES],
}

impl Kind {
    fn new(width: f32, length: f32, walks: bool) -> Kind {
        let mut dear = [1.0; SURFACES];
        dear[WATER as usize] = f32::INFINITY;
        dear[MUD as usize] = 1.6;
        dear[SHALLOW as usize] = 2.0;
        dear[BRIDGE as usize] = 0.9;
        Kind {
            width: width.max(0.1),
            length: length.max(width.max(0.1)),
            speed: 3.0,
            gain: 6.0,
            brake: 8.0,
            turn: 8.0,
            circle: 0.0,
            walks,
            dear,
        }
    }
    /// Somebody on two legs, 0.6 m across, 3 m/s.
    pub fn person() -> Kind {
        let mut kind = Kind::new(0.6, 0.6, true);
        kind.dear[ICE as usize] = 1.4;
        kind.dear[ROAD as usize] = 0.95;
        kind
    }
    /// A person who shambles: slow, turns slowly.
    pub fn zombie() -> Kind {
        Kind { speed: 1.1, gain: 2.0, turn: 3.0, ..Kind::person() }
    }
    /// An animal of this size on four legs.
    pub fn animal(width: f32, length: f32) -> Kind {
        // It is treated as round: a little less than its length across.
        let across = (width.max(0.2) * 0.6 + length * 0.4).max(0.25);
        Kind { speed: 3.5, turn: 5.0, width: across, length: across, ..Kind::person() }
    }
    /// Tracks: turns on the spot, slowly. Width and length are those of the model.
    pub fn tank(width: f32, length: f32) -> Kind {
        let mut kind = Kind { speed: 8.0, gain: 3.5, brake: 6.0, turn: 1.4, ..Kind::new(width, length, false) };
        kind.dear[ICE as usize] = f32::INFINITY;
        kind.dear[ROAD as usize] = 0.8;
        kind.dear[MUD as usize] = 1.3;
        kind
    }
    /// Wheels: has a turning circle and backs up when there is no room. Likes roads.
    pub fn car(width: f32, length: f32) -> Kind {
        let mut kind = Kind { speed: 12.0, gain: 4.5, brake: 8.0, turn: 2.0, ..Kind::new(width, length, false) };
        kind.circle = (length * 1.05).max(2.0);
        kind.dear[ICE as usize] = f32::INFINITY;
        kind.dear[ROAD as usize] = 0.6;
        kind.dear[MUD as usize] = 2.5;
        kind
    }
    pub fn speed(mut self, metres_per_second: f32) -> Kind {
        self.speed = metres_per_second.max(0.1);
        self
    }
    pub fn gain(mut self, gain: f32) -> Kind {
        self.gain = gain.max(0.2);
        self
    }
    pub fn brake(mut self, brake: f32) -> Kind {
        self.brake = brake.max(0.5);
        self
    }
    pub fn turn(mut self, radians_per_second: f32) -> Kind {
        self.turn = radians_per_second.max(0.1);
        self
    }
    /// Radius of its turning circle; 0 turns on the spot.
    pub fn circle(mut self, radius: f32) -> Kind {
        self.circle = radius.max(0.0);
        self
    }
    /// How dear a metre on this surface is: 1 usual, 0.5 liked, 3 avoided.
    pub fn surface(mut self, surface: Surface, dear: f32) -> Kind {
        self.dear[surface as usize % SURFACES] = dear.max(0.25);
        self
    }
    /// Never goes onto this surface.
    pub fn never(mut self, surface: Surface) -> Kind {
        self.dear[surface as usize % SURFACES] = f32::INFINITY;
        self
    }
    /// Half its width: the radius of its body.
    pub fn half(&self) -> f32 {
        self.width * 0.5
    }
    /// How far the round ends of its body lie before and behind its middle.
    pub(crate) fn long(&self) -> f32 {
        if self.walks {
            0.0
        } else {
            ((self.length - self.width) * 0.5).max(0.0)
        }
    }
    /// From its middle to its front, and to a corner.
    pub(crate) fn end(&self) -> f32 {
        if self.walks { self.half() } else { self.length * 0.5 }
    }
    pub(crate) fn corner(&self) -> f32 {
        if self.walks { self.half() } else { (self.width * self.width + self.length * self.length).sqrt() * 0.5 }
    }
    /// The surfaces it never enters, as bits.
    pub(crate) fn closed(&self) -> u16 {
        self.dear.iter().enumerate().filter(|(_, dear)| !dear.is_finite()).fold(0, |bits, (n, _)| bits | 1 << n)
    }
}

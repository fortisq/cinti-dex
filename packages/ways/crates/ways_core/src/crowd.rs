//! Everybody who moves, their orders, and one step of time.
use crate::bins::Bins;
use crate::claims::Claims;
use crate::duty::Duty;
use crate::geo::*;
use crate::ground::*;
use crate::kind::Kind;
use crate::search::*;
use std::collections::VecDeque;

/// Somebody who moves.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash, PartialOrd, Ord)]
pub struct Id(pub(crate) u32, pub(crate) u32);

/// Why somebody does not get on.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub enum Reason {
    /// There is no way to that place any more: a wall, a closed gate, water.
    NoWay,
    /// Others of the own side stand in the way and cannot make room.
    Crowd,
    /// Somebody of another side stands in the only way.
    Enemy,
    /// It is wedged against something solid.
    Wedged,
}

/// What somebody does right now.
#[derive(Clone, Copy, PartialEq, Eq, Debug, Hash)]
pub enum State {
    /// Was sent nowhere.
    Idle,
    /// On the way.
    Going,
    /// On the way, but waits its turn: a queue, a narrow piece somebody else is in.
    Waiting,
    /// Steps out of the way of a friend and comes back by itself.
    Aside,
    /// Stands where it was sent.
    Arrived,
    /// Does not get on and says why. It goes on trying by itself.
    Stuck(Reason),
}
impl State {
    /// It has an order that is not done yet.
    pub fn busy(self) -> bool {
        matches!(self, State::Going | State::Waiting | State::Stuck(_))
    }
}

/// What the game may want to know at once.
#[derive(Clone, Copy, PartialEq, Debug)]
pub enum News {
    Arrived(Id),
    /// Told once, when nothing has helped for some seconds.
    Stuck(Id, Reason),
    /// It gets on again.
    Free(Id),
}

/// What became of an order.
#[derive(Clone, Copy, PartialEq, Debug)]
pub struct Answer {
    /// How many got a place and are on their way.
    pub sent: usize,
    /// How many of them were not known (removed, or never joined).
    pub unknown: usize,
    /// The middle of the places they go to, and how far that is from the point that was asked for: far
    /// means that nobody can get there, so they go to the nearest good place.
    pub place: V2,
    pub off: f32,
}

/// Stepping out of the way: where to, for whom, until when at most.
#[derive(Clone, Copy, Debug)]
pub(crate) struct Aside {
    pub to: V2,
    pub whom: u32,
    pub until: f32,
    pub there: bool,
}

pub(crate) struct Unit {
    pub age: u32,
    pub alive: bool,
    pub kind: Kind,
    pub side: u8,
    pub net: usize,
    pub at: V2,
    pub head: f32,
    pub vel: V2,
    /// Along its front; below 0 in reverse.
    pub speed: f32,
    pub turning: f32,
    /// To which side it turned last, and when.
    pub swing: (f32, f32),
    /// People: where it has been going for the last moment.
    pub look: V2,
    /// Another top speed than that of its kind.
    pub pace: Option<f32>,
    pub state: State,
    pub duty: Duty,
    pub duty_at: f32,
    /// Metres per second with which it keeps its distance to somebody it follows.
    pub match_pace: Option<f32>,
    /// Runs off from this side, and does so now.
    pub fear: Option<(u8, f32)>,
    pub flees: bool,
    /// It has made room for somebody and goes back to its place: the game does not hear of that.
    pub returns: bool,
    /// Where the one stood whom it follows, when it chose its place beside him.
    pub beside: Option<V2>,
    /// The place of its own at the goal; stays when it has arrived, so that it can come back to it. And the point it was
    /// sent to.
    pub post: Option<V2>,
    pub wish: V2,
    pub face: Option<f32>,
    /// The line a vehicle stands on at its place, and the place that was chosen for; and which way it turns when it is there.
    pub stand: Option<(V2, V2)>,
    pub settle: Option<f32>,
    /// The nearest it has been to its place, in metres still to go, and when; and it has given a place up already: from then
    /// on it only takes one with room all round.
    pub nearest: (f32, f32),
    pub roomy: bool,
    /// Where it stood when it was sent off, and when it drove or walked last.
    pub begun: V2,
    pub drove: f32,
    /// It still has to get to `post`.
    pub under_way: bool,
    pub group: u32,
    /// Its place across the group, 0 left to 1 right, and how wide the group likes to go.
    pub rank: f32,
    pub spread: f32,
    pub way: Way,
    pub on: usize,
    pub run: usize,
    /// The number of the search it waits for.
    pub asked: Option<u32>,
    pub think: f32,
    // What it wants to do until it thinks again.
    pub want: V2,
    pub cap: f32,
    pub back: bool,
    pub bend: f32,
    /// Until then it goes on passing on the same side.
    pub bend_until: f32,
    /// Who is right in front of it, and whether it waits for a narrow piece.
    pub front: Option<u32>,
    pub holds: bool,
    /// It stands in the queue beside the lane.
    pub lined: bool,
    /// The next narrow piece of a vehicle: where it begins, which way it leads, metres to there.
    pub gate: Option<(V2, V2, f32)>,
    pub keep: f32,
    pub lost: f32,
    /// Seconds it stands before a narrow piece that is its own already.
    pub dwell: f32,
    // Getting on.
    pub best: f32,
    pub since: f32,
    /// Where it was when it last got on a step, and a good piece, and when that was: the clocks that only getting on sets
    /// back, whatever it does or waits for.
    pub anchor: (V2, f32),
    pub base: (V2, f32),
    pub slow: f32,
    pub waited: f32,
    pub tries: u32,
    pub told: bool,
    pub told_at: V2,
    pub aside: Option<Aside>,
    pub shove: f32,
    pub reverse: f32,
    /// And in which direction: back (true), or forward when its way led back.
    pub off: Option<bool>,
    pub wedged: f32,
    /// So many times in a row its steering got nowhere, without a metre in between.
    pub jams: u8,
    pub again: f32,
    /// Where and when it was led the last time: when that did not help it tries something else first.
    pub led: (V2, f32),
    /// It is led out of something that was built on top of it, and others who stand in the way are no hindrance.
    pub over: bool,
    /// The number of its order that waits until the ground is worked out for its size; 0 when there is none.
    pub later: u32,
    /// It was sent a few metres beside the end of the way it has: the last part is searched when it is near.
    pub moved: bool,
    /// Where the common way of its order ends, and the place it got then: good as long as that is its place.
    pub common: Option<(V2, V2)>,
    /// So many quarters of a second a person has been pressed between things that leave no room for him.
    pub pressed: u8,
    /// What the game was told the last time.
    pub reason: Reason,
    /// When it chose its place, and how far from the point it was sent to the places begin: 0 when one can get there.
    pub chosen: f32,
    pub short: f32,
    /// Steps since it joined that still count as the beginning, and where it slides to get free.
    pub fresh: u8,
    pub free_to: Option<(V2, f32)>,
    /// How much was left to there at best, and since when it has not become less.
    pub drag: (V2, f32, f32),
    /// It is so deep in something solid that it goes straight through it.
    pub through: bool,
    /// On rails: the poses it is led through, and the next of them.
    pub rails: Vec<(V2, f32)>,
    pub rail: usize,
    /// Places at this goal to which there was no way.
    pub bad: Vec<V2>,
    /// Where it was at the last help, and where it could not get through, until when.
    pub helped: V2,
    pub shut: Vec<(V2, f32)>,
    /// It could not get aside just now: until then it is not asked again, but goes on itself.
    pub firm: f32,
    /// How often the road was cleared for it, and when last.
    pub crowned: (u32, f32),
    /// The game moves it by itself: where it was at the last step.
    pub hand: Option<V2>,
}

/// What others see of somebody in this step.
#[derive(Clone, Copy, Default)]
pub(crate) struct Seen {
    pub at: V2,
    pub vel: V2,
    pub dir: V2,
    pub half: f32,
    pub long: f32,
    /// From its middle to its front, and to a corner.
    pub end: f32,
    pub corner: f32,
    pub walks: bool,
    pub alive: bool,
    /// Moves or wants to, and which way.
    pub going: bool,
    pub aims: V2,
    /// Waits for its turn before a narrow piece.
    pub holds: bool,
    pub weight: u32,
}
impl Seen {
    pub fn tail(&self) -> V2 {
        self.at - self.dir * self.long
    }
    pub fn nose(&self) -> V2 {
        self.at + self.dir * self.long
    }
    /// A vehicle with its corners.
    pub fn hull(&self) -> Hull {
        Hull { at: self.at, dir: self.dir, wide: self.half, long: self.end }
    }
    /// Metres between the edges of two bodies, below 0 when they are in each other.
    pub fn apart(&self, other: &Seen) -> f32 {
        match (self.walks, other.walks) {
            (true, true) => self.at.dist(other.at) - self.half - other.half,
            (true, false) => other.hull().gap(self.at) - self.half,
            (false, true) => self.hull().gap(other.at) - other.half,
            (false, false) => self.hull().apart(&other.hull()),
        }
    }
}

pub(crate) struct Group {
    pub age: u32,
    /// Metres that are left, on average over those under way; how many they are.
    pub rest: f32,
    pub count: u32,
    pub together: bool,
    pub slowest: f32,
}

/// Somebody or many who want a way.
#[derive(Default)]
struct Wish {
    number: u32,
    who: Vec<u32>,
    net: usize,
    goal: V2,
    /// Go round those too who only wait.
    hard: bool,
    /// Only a piece is wanted: these corners come before it, or these after it.
    before: Vec<(V2, bool)>,
    after: Vec<(V2, bool)>,
    /// How it has to look at the goal of the piece, and where it begins when that is not where it stands.
    looks: Option<V2>,
    from: Option<(V2, f32)>,
    /// The lines it has to stand on at the goal, as bits, forwards or backwards.
    lines: Option<u8>,
}
impl Wish {
    fn piece(&self) -> bool {
        self.looks.is_some() || self.from.is_some()
    }
}
struct Job {
    wish: Wish,
    traced: usize,
    ready: bool,
    /// Those who will follow the way that is found for the first one.
    behind: Vec<u32>,
}
struct Lane {
    search: Search,
    job: Option<Job>,
    queue: VecDeque<Wish>,
}

/// The whole: the ground and everybody on it.
pub struct Ways {
    pub ground: Ground,
    pub(crate) units: Vec<Unit>,
    pub(crate) live: Vec<u32>,
    /// The same list while a step goes on.
    order: Vec<u32>,
    holes: Vec<u32>,
    pub(crate) seen: Vec<Seen>,
    pub(crate) feet: Bins,
    pub(crate) wheels: Bins,
    pub(crate) any_wheels: bool,
    pub(crate) longest: f32,
    pub(crate) groups: Vec<Group>,
    lanes: [Lane; 2],
    pub(crate) claims: [Claims; 2],
    asked: u32,
    pub(crate) now: f32,
    /// When something was built or taken away for the last time.
    pub(crate) changed: f32,
    pub(crate) news: Vec<News>,
    pub(crate) chance: Chance,
    pub(crate) tick: u32,
    /// Orders for those whose size is so new that the ground is not worked out for it yet.
    later: Vec<Later>,
    /// So many were sent since the last step began.
    orders: usize,
    pub(crate) marks: Marks,
    /// Squares a search may look at in one step: the limit of work per frame. Up to two and a half times as many when
    /// somebody has waited for a second.
    pub work: i32,
    pub(crate) roads: Vec<crate::knot::Road>,
    /// How much was looked at in this step to help somebody (about 1 for a thousandth of a millisecond), and who has still to
    /// be asked to make room for whom.
    pub(crate) heavy: i32,
    pub(crate) asked_to_go: std::collections::VecDeque<(Id, Id)>,
    /// Something was opened: these may get nearer to where they were sent.
    nearer: Vec<u32>,
    /// For so many seconds there has always been somebody who waits for a way.
    late: f32,
    pub(crate) sheets: crate::stands::Sheets,
}

/// When so many have been sent in one step, further orders wait for the next one.
const AT_ONCE: usize = 36;
/// So many metres before its end the last part of a way is searched again when the goal has moved: on foot, on wheels.
const NEAR_END: [f32; 2] = [6.0, 16.0];

/// An order that waits until the ground is worked out for this size of mover.
struct Later {
    number: u32,
    who: Vec<Id>,
    to: V2,
    face: Option<f32>,
    together: bool,
}

/// Who has stood for so long sets off anew when he is sent: others may have come to stand beside him.
const STOOD: f32 = 4.0;

/// What was looked at in the search for places: the number of that search for each square, so that nothing has to be wiped.
#[derive(Default)]
pub(crate) struct Marks {
    pub full: Vec<u32>,
    pub seen: Vec<u32>,
    pub now: u32,
}

impl Unit {
    /// The speed it may go now.
    pub fn top(&self) -> f32 {
        self.match_pace.or(self.pace).unwrap_or(self.kind.speed)
    }
    /// The game has slowed it down to nothing: a pause to shoot, to open a door. It keeps its order, but to all others it is
    /// somebody who stands there.
    pub fn pauses(&self) -> bool {
        self.under_way && self.aside.is_none() && self.top() < 0.01
    }
    /// It is on its way, and not just standing for a while because the game wants that.
    pub fn drives(&self) -> bool {
        self.under_way && !self.pauses()
    }
    /// It gets another order. Who has been standing about under way does so still, whatever he is told meanwhile: his clocks
    /// go on, and what the game has been told stays true until he really gets on.
    fn ordered(&mut self, now: f32) {
        if now - self.drove > STOOD {
            self.begun = self.at;
        }
        if !self.under_way {
            (self.anchor, self.base) = ((self.at, now), (self.at, now));
            (self.waited, self.slow) = (0.0, 0.0);
        }
        if self.under_way && self.told && self.state != State::Stuck(Reason::NoWay) {
            // Metres to another goal say nothing: it has to get away from here.
            // And the help it has had already counts on, else it always begins with the same one.
            (self.tries, self.since) = (self.tries.max(1), 0.0);
        } else {
            (self.under_way, self.told, self.tries, self.state) = (true, false, 0, State::Going);
        }
    }
    pub fn end_duty(&mut self) {
        (self.duty, self.match_pace, self.flees, self.returns) = (Duty::None, None, false, false);
    }
}

impl Ways {
    /// A square ground of this many metres with its middle at 0, 0.
    pub fn square(size: f32) -> Ways {
        Ways::new(v2(-size * 0.5, -size * 0.5), v2(size * 0.5, size * 0.5), 0.0)
    }
    /// The ground between two corners. `cell`: metres of one square of its net, 0 chooses.
    pub fn new(low: V2, high: V2, cell: f32) -> Ways {
        let lane = |walks| Lane { search: Search::new(walks), job: None, queue: VecDeque::new() };
        Ways {
            ground: Ground::new(low, high, cell),
            units: Vec::new(),
            live: Vec::new(),
            order: Vec::new(),
            holes: Vec::new(),
            seen: Vec::new(),
            feet: Bins::new(low, high, 3.0),
            wheels: Bins::new(low, high, 12.0),
            any_wheels: false,
            longest: 0.0,
            groups: Vec::new(),
            lanes: [lane(true), lane(false)],
            claims: [Claims::new(true), Claims::new(false)],
            asked: 0,
            later: Vec::new(),
            orders: 0,
            marks: Marks::default(),
            now: 1.0,
            changed: 0.0,
            news: Vec::new(),
            chance: Chance::new(7),
            tick: 0,
            work: 1_600,
            late: 0.0,
            sheets: Default::default(),
            roads: Vec::new(),
            heavy: 0,
            asked_to_go: Default::default(),
            nearer: Vec::new(),
        }
    }

    // -- who is there -------------------------------------------------------------------------

    /// Somebody new. `side`: friends make room for each other, others do not. `head`: where it looks.
    pub fn join(&mut self, kind: Kind, side: u8, at: V2, head: f32) -> Id {
        let net = self.ground.net_for(&kind);
        let at = self.ground.within(at);
        let head = if head.is_finite() { wrap(head) } else { 0.0 };
        let number = self.holes.pop().unwrap_or(self.units.len() as u32);
        let age = self.units.get(number as usize).map_or(0, |old| old.age + 1);
        let unit = Unit {
            age,
            alive: true,
            kind,
            side,
            net,
            at,
            head,
            vel: V2::ZERO,
            speed: 0.0,
            turning: 0.0,
            swing: (0.0, 0.0),
            look: V2::ZERO,
            pace: None,
            hand: None,
            state: State::Idle,
            duty: Duty::None,
            duty_at: 0.0,
            match_pace: None,
            fear: None,
            flees: false,
            returns: false,
            beside: None,
            post: Some(at),
            wish: at,
            face: None,
            stand: None,
            settle: None,
            nearest: (f32::MAX, 0.0),
            roomy: false,
            begun: at,
            drove: -STOOD,
            under_way: false,
            group: u32::MAX,
            rank: 0.5,
            spread: 0.0,
            way: Way::default(),
            on: 0,
            run: 0,
            asked: None,
            think: (number % 6) as f32 * 0.016,
            want: V2::ZERO,
            cap: 0.0,
            back: false,
            bend: 0.0,
            bend_until: 0.0,
            front: None,
            holds: false,
            lined: false,
            gate: None,
            keep: 0.0,
            lost: 0.0,
            dwell: 0.0,
            best: f32::MAX,
            since: 0.0,
            anchor: (at, self.now),
            base: (at, self.now),
            slow: 0.0,
            waited: 0.0,
            tries: 0,
            told: false,
            told_at: V2::ZERO,
            aside: None,
            shove: 0.0,
            reverse: 0.0,
            off: None,
            wedged: 0.0,
            jams: 0,
            again: 0.0,
            over: false,
            later: 0,
            moved: false,
            common: None,
            pressed: 0,
            reason: Reason::Crowd,
            chosen: 0.0,
            short: 0.0,
            led: (V2::ZERO, -99.0),
            fresh: crate::free::FRESH,
            free_to: None,
            drag: (V2::ZERO, 0.0, 0.0),
            through: false,
            rails: Vec::new(),
            rail: 0,
            bad: Vec::new(),
            helped: V2::ZERO,
            firm: 0.0,
            crowned: (0, -99.0),
            shut: Vec::new(),
        };
        if number as usize == self.units.len() {
            self.units.push(unit);
            self.seen.push(Seen::default());
        } else {
            self.units[number as usize] = unit;
        }
        let place = self.live.partition_point(|other| *other < number);
        self.live.insert(place, number);
        self.see(number as usize);
        Id(number, age)
    }
    /// Takes somebody out: dead, gone, picked up.
    pub fn leave(&mut self, id: Id) -> bool {
        let Some(n) = self.find(id) else { return false };
        self.drop_way(n);
        self.units[n].alive = false;
        self.seen[n].alive = false;
        self.live.retain(|other| *other != id.0);
        self.holes.push(id.0);
        true
    }
    pub fn everybody(&self) -> impl Iterator<Item = Id> + '_ {
        self.live.iter().map(|n| Id(*n, self.units[*n as usize].age))
    }
    pub(crate) fn find(&self, id: Id) -> Option<usize> {
        self.units.get(id.0 as usize).filter(|unit| unit.alive && unit.age == id.1).map(|_| id.0 as usize)
    }
    pub(crate) fn id(&self, n: usize) -> Id {
        Id(n as u32, self.units[n].age)
    }

    pub fn state(&self, id: Id) -> Option<State> {
        self.find(id).map(|n| self.units[n].state)
    }
    pub fn at(&self, id: Id) -> Option<V2> {
        self.find(id).map(|n| self.units[n].at)
    }
    pub fn side(&self, id: Id) -> Option<u8> {
        self.find(id).map(|n| self.units[n].side)
    }
    /// It has not yet got to where it was sent.
    pub fn under_way(&self, id: Id) -> bool {
        self.find(id).is_some_and(|n| self.units[n].under_way)
    }
    /// Where its front points, as an angle.
    pub fn head(&self, id: Id) -> Option<f32> {
        self.find(id).map(|n| self.units[n].head)
    }
    /// Metres per second along its front (below 0 in reverse), and radians per second it turns to the left.
    pub fn motion(&self, id: Id) -> (f32, f32) {
        self.find(id).map_or((0.0, 0.0), |n| (self.units[n].speed, self.units[n].turning))
    }
    pub fn velocity(&self, id: Id) -> V2 {
        self.find(id).map_or(V2::ZERO, |n| self.units[n].vel)
    }
    pub fn kind(&self, id: Id) -> Option<&Kind> {
        self.find(id).map(|n| &self.units[n].kind)
    }
    /// The place it was sent to, or where it stands and comes back to.
    pub fn goal(&self, id: Id) -> Option<V2> {
        self.find(id).and_then(|n| self.units[n].post)
    }
    /// Metres between the place it goes to or stands at and the point it was sent to: far when nobody can get there, so
    /// that it was given the nearest good place instead.
    pub fn off(&self, id: Id) -> f32 {
        self.find(id).map_or(0.0, |n| self.units[n].post.unwrap_or(self.units[n].at).dist(self.units[n].wish))
    }
    /// Metres it still has to go; 0 when it goes nowhere.
    pub fn rest(&self, id: Id) -> f32 {
        self.find(id).map_or(0.0, |n| if self.units[n].under_way { self.rest_of(n) } else { 0.0 })
    }
    /// The way it follows, for drawing it.
    pub fn way(&self, id: Id) -> &[Step] {
        self.find(id).map_or(&[], |n| {
            let unit = &self.units[n];
            unit.way.steps.get(unit.on..).unwrap_or(&[])
        })
    }
    /// The way from one point to another for somebody of this kind, corner by corner with both ends; empty when nobody gets
    /// there. For whoever the game moves by itself; it is worked out at once, so ask when somebody sets out and not in
    /// every frame.
    pub fn path(&mut self, kind: &Kind, from: V2, to: V2) -> Vec<V2> {
        let net = self.ground.net_for(kind);
        self.ground.settle_all();
        let mut search = Search::new(kind.walks);
        if !search.begin(&self.ground, net, to, None, None, vec![Asker::new(0, from, (to - from).angle())], &[], usize::MAX) {
            return Vec::new();
        }
        while !search.go_on(&self.ground, &mut { i32::MAX }) {}
        let Some(asker) = search.askers.first().copied().filter(Asker::reached) else { return Vec::new() };
        search.trace(&self.ground, &asker, to).into_iter().map(|(corner, _)| corner).collect()
    }
    /// One line for finding out why somebody does what it does.
    pub fn explain(&self, id: Id) -> String {
        let Some(n) = self.find(id) else { return "is not there".into() };
        let unit = &self.units[n];
        let mut out = format!(
            "{:?} at {:.1} {:.1}, {:.2} m/s, wants {:.2} m/s, {:.1} m to go, helped {} times",
            unit.state, unit.at.x, unit.at.z, unit.vel.len(), if unit.kind.walks { unit.want.len() } else { unit.cap },
            self.rest(id), unit.tries
        );
        if let Some(front) = unit.front {
            out += &format!(", behind {front}");
        }
        if let (Some(run), false) = (unit.way.runs.get(unit.run), unit.way.steps.is_empty()) {
            let before = self.rest_of(n) - unit.way.steps[run.from].rest;
            out += &format!(", {:.1} m before a narrow piece ({})", before, if run.held { "it is his turn" } else { "not his turn" });
        }
        if let Some(aside) = unit.aside {
            out += &format!(", makes room for {} for {:.0} s", aside.whom, (aside.until - self.now).max(0.0));
        }
        if let Some((to, _)) = unit.free_to {
            out += &format!(", is led to {:.1} {:.1}{}", to.x, to.z, if unit.rail > 0 { " step by step" } else { "" });
        } else if unit.way.steps.is_empty() && unit.under_way && unit.asked.is_none() {
            out += &format!(", has no way and looks for one in {:.1} s", (unit.again - self.now).max(0.0));
        }
        if let Some(asked) = unit.asked {
            let lane = &self.lanes[usize::from(!unit.kind.walks)];
            let before = lane.queue.iter().position(|wish| wish.number == asked);
            out += &format!(", waits for a way ({} before it)", before.map_or(0, |before| before + 1));
        }
        out
    }
    /// What has happened since the last call.
    pub fn take_news(&mut self) -> Vec<News> {
        std::mem::take(&mut self.news)
    }

    /// Puts it somewhere else at once: a teleport, or because the game moved it by itself.
    pub fn put(&mut self, id: Id, at: V2, head: f32) {
        let Some(n) = self.find(id) else { return };
        if !at.finite() || !head.is_finite() {
            return;
        }
        let at = self.ground.within(at);
        let far = self.units[n].at.dist(at);
        self.units[n].at = at;
        self.units[n].head = wrap(head);
        self.units[n].free_to = None;
        self.see(n);
        if far > 1.0 {
            self.units[n].fresh = crate::free::FRESH;
            if self.units[n].under_way || self.units[n].aside.is_some() {
                self.ask(n, false);
            } else {
                self.units[n].post = Some(at);
            }
        }
    }
    /// The game moves this one by itself, with [`Ways::put`]: the player's own figure. The others see it, make room and go
    /// round it, but it is never moved from here and takes no orders.
    pub fn by_hand(&mut self, id: Id, on: bool) {
        let Some(n) = self.find(id) else { return };
        if on != self.units[n].hand.is_some() {
            self.units[n].end_duty();
            self.halt(n, State::Idle);
            let unit = &mut self.units[n];
            unit.hand = on.then_some(unit.at);
            (unit.vel, unit.speed, unit.turning) = (V2::ZERO, 0.0, 0.0);
            (unit.free_to, unit.rail, unit.fresh) = (None, 0, if on { 0 } else { crate::free::FRESH });
        }
    }
    /// Where this one ends when the game wants to move it from here to there: along walls and along vehicles, and past
    /// people with a little squeezing. Nothing throws it farther than it wants to go; and who is in something already gets
    /// out of it, but not deeper into it.
    pub fn slide_past(&self, id: Id, from: V2, to: V2) -> V2 {
        let Some(n) = self.find(id) else { return self.ground.slide(from, to, 0.3) };
        let kind = &self.units[n].kind;
        let (half, long, dir) = (kind.half().max(0.05), kind.long(), V2::from_angle(self.units[n].head));
        // A long one is as many circles, one behind the other, as it takes to leave no gap.
        let round = (long / half).ceil() as i32;
        let parts: Vec<V2> = (-round..=round).map(|part| dir * (part as f32 / round.max(1) as f32 * long)).collect();
        let reach = from.dist(to) + kind.corner() + 1.0;
        let others = self.live.iter().map(|other| *other as usize).filter(|other| *other != n && self.seen[*other].alive);
        let near: Vec<Seen> = others.map(|other| self.seen[other]).filter(|other| other.at.dist(from) < reach + other.corner).collect();
        // How deep it is in the others at this place, and the way out of the one it is deepest in.
        let press = |at: V2| {
            let mut worst = (0.0f32, V2::ZERO);
            for part in &parts {
                let p = at + *part;
                for other in &near {
                    let (gap, out) = if other.walks {
                        let to = p - other.at;
                        // They give way a little.
                        (to.len() - (half + other.half) * 0.7, to.norm_or(v2(1.0, 0.0)))
                    } else {
                        let (gap, out) = other.hull().push(p);
                        (gap - half, out)
                    };
                    if -gap > worst.0 {
                        worst = (-gap, out);
                    }
                }
            }
            worst
        };
        let steps = (from.dist(to) / (half * 0.5)).ceil().clamp(1.0, 64.0);
        let step = (to - from) * (1.0 / steps);
        let mut at = from;
        for _ in 0..steps as usize {
            let last = at;
            let deep = press(last).0;
            at += step;
            for _ in 0..4 {
                let (more, out) = press(at);
                if more <= deep + 0.001 {
                    break;
                }
                at += out * (more - deep);
            }
            for part in &parts {
                let p = at + *part;
                at += self.ground.slide(p, p, half) - p;
            }
            // Between a wall and somebody, or thrown: it stays where it was.
            if press(at).0 > deep + 0.02 || at.dist(last) > step.len() * 1.05 + 0.001 && self.ground.gap(last).0 >= half {
                at = last;
            }
        }
        at
    }
    /// Another top speed: a wounded one, a run, a slow march. None: that of its kind.
    pub fn pace(&mut self, id: Id, metres_per_second: Option<f32>) {
        if let Some(n) = self.find(id) {
            self.units[n].pace = metres_per_second.map(|pace| pace.max(0.0));
        }
    }

    // -- orders -------------------------------------------------------------------------------

    /// Sends one or many to a point. Everybody gets a place of their own there.
    pub fn send(&mut self, who: &[Id], to: V2) -> Answer {
        self.send_facing(who, to, None)
    }
    /// The same; at the end they look in this direction.
    pub fn send_facing(&mut self, who: &[Id], to: V2, face: Option<f32>) -> Answer {
        for id in who {
            if let Some(n) = self.find(*id) {
                self.units[n].end_duty();
            }
        }
        self.go(who, to, face, false)
    }
    /// The same, but all of them go as fast as the slowest.
    pub fn send_together(&mut self, who: &[Id], to: V2) -> Answer {
        for id in who {
            if let Some(n) = self.find(*id) {
                self.units[n].end_duty();
            }
        }
        self.go(who, to, None, true)
    }
    /// Stops here and stays.
    pub fn stop(&mut self, who: &[Id]) {
        for id in who {
            let Some(n) = self.find(*id) else { continue };
            self.units[n].end_duty();
            self.halt(n, State::Idle);
        }
    }
    pub(crate) fn halt(&mut self, n: usize, state: State) {
        self.drop_way(n);
        let unit = &mut self.units[n];
        unit.under_way = false;
        unit.later = 0;
        unit.aside = None;
        unit.settle = None;
        unit.post = Some(unit.at);
        unit.wish = unit.at;
        unit.state = state;
    }

    pub(crate) fn go(&mut self, who: &[Id], to: V2, face: Option<f32>, together: bool) -> Answer {
        let mut list: Vec<u32> =
            who.iter().filter_map(|id| self.find(*id)).filter(|n| self.units[*n].hand.is_none()).map(|n| n as u32).collect();
        list.sort_unstable();
        list.dedup();
        let unknown = who.len().saturating_sub(list.len());
        if !to.finite() || list.is_empty() {
            return Answer { sent: 0, unknown, place: to, off: 0.0 };
        }
        let waiting = if self.tick > 0 { self.put_off(&mut list, to, face, together) } else { 0 };
        if list.is_empty() {
            return Answer { sent: waiting, unknown, place: to, off: 0.0 };
        }
        let places = self.places(&list, to, face);
        let group = self.new_group(together);
        let mut wishes: Vec<Wish> = Vec::new();
        let (mut sent, mut sum) = (0, V2::ZERO);
        for (n, place) in list.iter().zip(&places) {
            let n = *n as usize;
            let Some((spot, middle)) = place else {
                // Nowhere at all it could stand: the game hears of it at every order.
                let id = self.id(n);
                self.drop_way(n);
                let unit = &mut self.units[n];
                unit.later = 0;
                (unit.post, unit.wish, unit.aside, unit.face, unit.rail) = (Some(to), to, None, face, 0);
                (unit.anchor, unit.base) = ((unit.at, self.now), (unit.at, self.now));
                // It goes as soon as something is taken away.
                (unit.under_way, unit.state) = (true, State::Stuck(Reason::NoWay));
                (unit.told, unit.told_at, unit.tries) = (true, unit.at, 1);
                (unit.again, unit.chosen) = (self.now + 3.0, self.now);
                unit.bad.clear();
                self.news.push(News::Stuck(id, Reason::NoWay));
                continue;
            };
            let post = spot.at;
            sent += 1;
            sum += post;
            self.asked += 1;
            let number = self.asked;
            let keeps = self.leads_near(n, *middle);
            let unit = &mut self.units[n];
            unit.moved = keeps;
            unit.later = 0;
            // Nearly there, and the point is moved by a step: a vehicle does not shuffle after it.
            let there = !unit.kind.walks && unit.under_way && [unit.post.unwrap_or(to), post].iter().all(|post| post.dist(unit.at) < 2.0);
            unit.post = Some(post);
            unit.stand = spot.along.map(|along| (post, along));
            unit.common = Some((*middle, post));
            if !unit.under_way || unit.wish.dist(to) > 1.0 {
                (unit.nearest, unit.roomy) = ((f32::MAX, self.now), false);
            }
            unit.wish = to;
            unit.chosen = self.now;
            unit.short = middle.dist(to);
            unit.ordered(self.now);
            if there {
                unit.tries = unit.tries.max(2);
            }
            unit.face = face;
            unit.settle = None;
            unit.aside = None;
            unit.group = group;
            unit.reverse = 0.0;
            unit.bad.clear();
            unit.shut.clear();
            unit.crowned.0 = 0;
            if keeps {
                unit.asked = None;
                continue;
            }
            unit.rail = 0;
            let net = unit.net;
            let lines = self.has_to_stand(n, true).filter(|_| post == *middle);
            match wishes.iter_mut().find(|wish| wish.net == net && wish.goal == *middle && wish.who.len() < 400) {
                Some(wish) => {
                    // Only one of them ends there: the others come by as they like.
                    wish.lines = None;
                    wish.who.push(n as u32);
                }
                None => wishes.push(Wish { number, who: vec![n as u32], net, goal: *middle, lines, ..Wish::default() }),
            }
        }
        let place = if sent > 0 { sum * (1.0 / sent as f32) } else { to };
        self.line_up(&list, place);
        for wish in wishes {
            for n in &wish.who {
                self.units[*n as usize].asked = Some(wish.number);
            }
            self.lanes[usize::from(!self.ground.nets[wish.net].walks)].queue.push_back(wish);
        }
        Answer { sent: sent + waiting, unknown, place, off: place.dist(to) }
    }
    /// Those for whose size the ground is not worked out yet are sent as soon as it is: a new size of vehicle may join
    /// at any time without a jolt. And when there are very many orders at once the last ones wait for the next step.
    /// Takes them out of the list and gives back how many there are.
    fn put_off(&mut self, list: &mut Vec<u32>, to: V2, face: Option<f32>, together: bool) -> usize {
        let (nets, many) = (&self.ground.nets, self.orders >= AT_ONCE);
        let (ready, new): (Vec<u32>, Vec<u32>) = list.iter().partition(|n| !many && nets[self.units[**n as usize].net].usable());
        if new.is_empty() {
            self.orders += list.len() + 3;
            return 0;
        }
        self.orders += ready.len() + 3;
        *list = ready;
        self.asked += 1;
        let number = self.asked;
        for n in &new {
            let n = *n as usize;
            self.drop_way(n);
            let unit = &mut self.units[n];
            (unit.later, unit.post, unit.wish, unit.face, unit.aside) = (number, None, to, face, None);
            unit.ordered(self.now);
        }
        let who: Vec<Id> = new.iter().map(|n| self.id(*n as usize)).collect();
        self.later.push(Later { number, who, to, face, together });
        new.len()
    }
    /// Orders that had to wait.
    fn do_later(&mut self) {
        for mut order in std::mem::take(&mut self.later) {
            order.who.retain(|id| self.find(*id).is_some_and(|n| self.units[n].later == order.number));
            let usable = |id: &Id| self.find(*id).is_some_and(|n| self.ground.nets[self.units[n].net].usable());
            if self.orders < AT_ONCE && order.who.iter().all(usable) {
                self.go(&order.who, order.to, order.face, order.together);
            } else {
                self.later.push(order);
            }
        }
    }

    fn new_group(&mut self, together: bool) -> u32 {
        let group = Group { age: 0, rest: 0.0, count: 0, together, slowest: f32::MAX };
        // A group nobody belongs to any more is used again.
        if let Some(free) = self.groups.iter().position(|group| group.count == 0 && group.age > 200) {
            self.groups[free] = group;
            return free as u32;
        }
        self.groups.push(group);
        self.groups.len() as u32 - 1
    }

    /// It is on a way that ends right beside this point, and still far from it. Whoever is sent again and again to
    /// a point that moves would else turn round for every new way that begins a little better in the other direction.
    fn leads_near(&self, n: usize, goal: V2) -> bool {
        let unit = &self.units[n];
        let Some(end) = unit.way.steps.last() else { return false };
        let (rest, far) = (self.rest_of(n), end.at.dist(goal));
        if !unit.under_way || unit.aside.is_some() || unit.free_to.is_some() || rest < NEAR_END[usize::from(!unit.kind.walks)] * 1.5 || far > 3.0 || far > rest * 0.2 {
            return false;
        }
        // On the other side of a wall or of water it is another place, however near.
        let (net, parts) = (&self.ground.nets[unit.net], (far / 0.3).ceil().max(1.0) as i32);
        (0..=parts).all(|part| self.ground.open(net, end.at.lerp(goal, part as f32 / parts as f32)))
    }

    /// Gives everybody a place across the group, so that they do not walk in one line.
    fn line_up(&mut self, list: &[u32], goal: V2) {
        let list: Vec<u32> = list.iter().copied().filter(|n| self.units[*n as usize].under_way).collect();
        if list.is_empty() {
            return;
        }
        let middle = list.iter().fold(V2::ZERO, |sum, n| sum + self.units[*n as usize].at) * (1.0 / list.len() as f32);
        let right = (goal - middle).norm_or(v2(0.0, 1.0)).right();
        let mut across: Vec<(f32, u32)> = list
            .iter()
            .map(|n| {
                let unit = &self.units[*n as usize];
                let post = unit.post.unwrap_or(goal);
                ((unit.at - middle).dot(right) + (post - goal).dot(right), *n)
            })
            .collect();
        across.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
        let count = across.len();
        for (place, (_, n)) in across.iter().enumerate() {
            let unit = &mut self.units[*n as usize];
            unit.rank = if count > 1 { place as f32 / (count - 1) as f32 } else { 0.5 };
            // As wide as deep, but a column rather than a line.
            let room = unit.kind.width + if unit.kind.walks { 0.6 } else { 1.5 };
            unit.spread = if count > 1 { room * 0.45 * (count as f32).sqrt() } else { 0.0 };
        }
    }

    // -- one step of time ---------------------------------------------------------------------

    /// Lets time go on. Long steps are cut into short ones.
    pub fn step(&mut self, seconds: f32) {
        if !(seconds > 0.0) {
            return;
        }
        let seconds = seconds.min(0.25);
        for n in &self.live {
            let unit = &mut self.units[*n as usize];
            if let Some(from) = unit.hand {
                let vel = (unit.at - from) * (1.0 / seconds);
                // Faster than it can go: it was put somewhere else.
                unit.vel = if vel.len() < unit.kind.speed * 3.0 + 5.0 { vel } else { V2::ZERO };
                unit.speed = unit.vel.dot(V2::from_angle(unit.head));
                (unit.hand, unit.post) = (Some(unit.at), Some(unit.at));
            }
        }
        // Each part searches as much as a whole step: else everybody drives on for longer while his way is searched.
        let parts = (seconds / 0.051).ceil().max(1.0);
        for _ in 0..parts as usize {
            self.one_step(seconds / parts);
        }
    }

    fn one_step(&mut self, dt: f32) {
        self.now += dt;
        self.tick = self.tick.wrapping_add(1);
        self.ground.settle();
        self.hear_ground();
        self.nearer_now();
        self.orders = 0;
        if !self.later.is_empty() {
            self.do_later();
        }
        self.do_duties();
        self.find_ways(dt);
        let mut live = std::mem::take(&mut self.order);
        live.clone_from(&self.live);
        for n in &live {
            self.see(*n as usize);
        }
        let seen = &self.seen;
        let who = |walks: bool| {
            live.iter().filter(move |n| seen[**n as usize].walks == walks).map(|n| (*n, seen[*n as usize].at))
        };
        self.feet.fill(who(true));
        self.wheels.fill(who(false));
        self.any_wheels = live.iter().any(|n| !self.seen[*n as usize].walks);
        self.longest = live.iter().map(|n| self.seen[*n as usize].corner).fold(0.0, f32::max);
        self.count_groups(&live);
        self.clear_roads();
        live.retain(|n| self.units[*n as usize].hand.is_none());
        for n in &live {
            let n = *n as usize;
            if self.units[n].fresh > 0 {
                self.settle_in(n);
            }
            self.units[n].think -= dt;
            if self.units[n].think <= 0.0 {
                self.units[n].think = 0.1;
                self.think(n);
            }
        }
        for n in &live {
            self.move_on(*n as usize, dt);
        }
        for n in &live {
            self.part(*n as usize, dt);
        }
        for n in &live {
            let n = *n as usize;
            self.watch(n, dt);
            if self.units[n].moved && self.units[n].asked.is_none() && self.rest_of(n) < NEAR_END[usize::from(!self.units[n].kind.walks)] {
                self.units[n].moved = false;
                if self.units[n].under_way && self.units[n].aside.is_none() {
                    self.ask(n, false);
                }
            }
        }
        self.ask_to_go();
        self.order = live;
    }

    pub(crate) fn see(&mut self, n: usize) {
        let unit = &self.units[n];
        self.seen[n] = Seen {
            at: unit.at,
            vel: unit.vel,
            dir: V2::from_angle(unit.head),
            half: unit.kind.half(),
            long: unit.kind.long(),
            end: unit.kind.end(),
            corner: unit.kind.corner(),
            walks: unit.kind.walks,
            alive: unit.alive,
            going: unit.under_way || unit.aside.is_some_and(|aside| !aside.there) || unit.hand.is_some() && unit.vel.len() > 0.3,
            holds: unit.holds,
            aims: unit.way.steps.get(unit.on).map_or(unit.vel.norm_or(V2::ZERO), |step| step.dir),
            // Who has waited longest goes first; else the order in which they came.
            weight: if self.is_first(n).is_some() { u32::MAX } else { unit.tries.min(20) * 100_000 + 50_000u32.saturating_sub(n as u32) },
        };
    }

    fn count_groups(&mut self, live: &[u32]) {
        if self.tick % 8 != 0 {
            return;
        }
        for group in &mut self.groups {
            (group.rest, group.count) = (0.0, 0);
            group.age += 1;
            group.slowest = f32::MAX;
        }
        for n in live {
            let unit = &self.units[*n as usize];
            if !unit.under_way {
                continue;
            }
            let rest = if unit.way.steps.is_empty() { f32::NAN } else { self.rest_of(*n as usize) };
            let top = unit.top();
            if let Some(group) = self.groups.get_mut(unit.group as usize) {
                group.count += 1;
                group.slowest = group.slowest.min(top);
                group.rest += if rest.is_finite() { rest } else { 0.0 };
            }
        }
        for group in &mut self.groups {
            group.rest /= group.count.max(1) as f32;
        }
    }

    /// Something was built or has gone: whose way is touched plans again at once.
    fn hear_ground(&mut self) {
        for net in &mut self.ground.nets {
            // While the game loads; later it is counted little by little.
            if self.tick <= 1 {
                net.count_first();
            }
            let squares = net.nx * net.nz;
            self.lanes[usize::from(!net.walks)].search.room_for(if net.walks { squares } else { squares * 8 }, squares);
        }
        if self.ground.news.is_empty() {
            return;
        }
        let news = std::mem::take(&mut self.ground.news);
        self.changed = self.now;
        for lane in &mut self.lanes {
            // What is being searched is searched again: it may have gone through there.
            let Some(mut job) = lane.job.take() else { continue };
            let left = lane.search.askers.iter().skip(job.traced).map(|asker| asker.who);
            job.wish.who = left.chain(job.behind).collect();
            lane.queue.push_front(job.wish);
        }
        for place in 0..self.live.len() {
            let n = self.live[place] as usize;
            let unit = &self.units[n];
            let net = &self.ground.nets[unit.net];
            // Something was built on its place: another one near by. Who stands there comes out by himself.
            let shut = |post: &V2| {
                news.iter().any(|(field, closes)| *closes && field.wider(net.radius + net.size).holds(*post)) && !self.ground.open(net, *post)
            };
            if unit.aside.is_none() && unit.post.as_ref().is_some_and(shut) {
                if unit.under_way {
                    self.another_place(n);
                } else if self.depth(n, unit.at, V2::from_angle(unit.head)) <= 0.06 {
                    self.units[n].post = Some(self.units[n].at);
                }
                continue;
            }
            let unit = &self.units[n];
            if !unit.under_way && unit.aside.is_none() || unit.asked.is_some() {
                continue;
            }
            let net = &self.ground.nets[unit.net];
            let (mut again, mut soon) = (false, false);
            for (field, closes) in &news {
                if *closes {
                    let field = field.wider(net.radius + net.size);
                    again |= unit.way.steps.iter().skip(unit.on).any(|step| field.holds(step.at) && !self.ground.open(net, step.at));
                } else {
                    // Perhaps the way is shorter or there is one at all now.
                    again |= matches!(unit.state, State::Stuck(why) if why != Reason::NoWay);
                    soon |= unit.way.steps.is_empty();
                    if let (Some(step), Some(end)) = (unit.way.steps.get(unit.on), unit.way.end()) {
                        again |= step.rest > 8.0 && step.rest > unit.at.dist(end) * 1.3;
                    }
                }
            }
            if again {
                self.ask_with_others(n);
            } else if soon {
                self.units[n].again = self.units[n].again.min(self.now + 0.5);
            }
        }
        if news.iter().any(|(_, closes)| !closes) {
            self.nearer.clone_from(&self.live);
        }
    }
    /// Something was opened: whoever could only be sent near his point goes to it now, if he can. So an order may be given
    /// in the same moment in which the gate opens.
    fn nearer_now(&mut self) {
        // A few in each step: to look for the nearest place is work.
        let mut looks = 0;
        while let Some(n) = self.nearer.pop() {
            let unit = &self.units[n as usize];
            if !unit.alive || unit.short < 2.0 || !unit.under_way || unit.later != 0 {
                continue;
            }
            let net = &self.ground.nets[unit.net];
            let land = net.home(unit.at);
            let reach = ((unit.short - 1.0).min(8.0) / net.size) as i32;
            looks += 1;
            if !net.usable() || net.nearest(unit.wish, reach, |square| net.on_land(square, land)).is_none() {
                if looks > 4 {
                    return;
                }
                continue;
            }
            let (wish, face, group) = (unit.wish, unit.face, unit.group);
            let with = |other: &&u32| {
                let other = &self.units[**other as usize];
                other.group == group && other.wish == wish && other.under_way && other.short >= 2.0
            };
            let who: Vec<Id> = self.live.iter().filter(with).map(|other| self.id(*other as usize)).collect();
            let together = self.groups[group as usize].together;
            self.go(&who, wish, face, together);
            return;
        }
    }

    // -- finding ways -------------------------------------------------------------------------

    /// Where it is on its way to right now: aside, or to its place.
    pub(crate) fn target(&self, n: usize) -> Option<V2> {
        let unit = &self.units[n];
        unit.aside.map(|aside| aside.to).or(unit.post)
    }
    pub(crate) fn drop_way(&mut self, n: usize) {
        let unit = &mut self.units[n];
        self.claims[usize::from(!unit.kind.walks)].give_all(&mut unit.way, self.now);
        unit.way = Way::default();
        (unit.on, unit.run, unit.asked, unit.holds, unit.gate) = (0, 0, None, false, None);
    }
    /// Wants a new way to where it is going. It goes on along the old one until the new one is there.
    pub(crate) fn ask(&mut self, n: usize, hard: bool) {
        let Some(goal) = self.target(n) else { return };
        let lines = self.has_to_stand(n, true);
        self.ask_for(n, Wish { goal, hard, lines, ..Wish::default() });
    }
    /// Something closed the way of many at once: one search does for all of a group, as when they were sent.
    fn ask_with_others(&mut self, n: usize) {
        let unit = &self.units[n];
        let far = unit.at.dist(unit.post.unwrap_or(unit.at));
        let common = unit.common.filter(|(end, post)| unit.aside.is_none() && unit.post == Some(*post) && end.dist(*post) < far * 0.3 && self.ground.open(&self.ground.nets[unit.net], *end));
        let Some((goal, _)) = common else { return self.ask(n, false) };
        let (net, lane) = (unit.net, usize::from(!unit.kind.walks));
        let same = |wish: &&mut Wish| wish.net == net && wish.goal == goal && !wish.hard && !wish.piece() && wish.who.len() < 400;
        match self.lanes[lane].queue.iter_mut().find(same) {
            Some(wish) => {
                wish.who.push(n as u32);
                self.units[n].asked = Some(wish.number);
            }
            None => self.ask_for(n, Wish { goal, ..Wish::default() }),
        }
    }
    fn ask_for(&mut self, n: usize, wish: Wish) {
        self.asked += 1;
        let number = self.asked;
        let unit = &mut self.units[n];
        unit.asked = Some(number);
        let wish = Wish { number, who: vec![n as u32], net: unit.net, ..wish };
        self.lanes[usize::from(!unit.kind.walks)].queue.push_back(wish);
    }
    /// Wants to get round what is right before it, and then back onto the way it has: much less to search.
    pub(crate) fn ask_round(&mut self, n: usize) {
        let unit = &self.units[n];
        let steps = &unit.way.steps;
        let far = if unit.kind.walks { 12.0 } else { 22.0 };
        let behind = steps.get(unit.on).and_then(|here| {
            let good = |step: &Step| here.rest - step.rest > far && !step.back && !step.tight && step.rest > far * 0.5;
            (unit.on..steps.len()).find(|k| good(&steps[*k]))
        });
        let Some(k) = behind else { return self.ask(n, true) };
        let after = steps[k..].iter().map(|step| (step.at, step.back)).collect();
        let wish = Wish { goal: steps[k].at, looks: Some(steps[k].dir), hard: true, after, ..Wish::default() };
        self.ask_for(n, wish);
    }
    /// The way of its group ends where its own place cannot be seen: from the last metres to there.
    fn ask_from(&mut self, n: usize, corners: &[(V2, bool)]) {
        let far = if self.units[n].kind.walks { 8.0 } else { 16.0 };
        let mut left = far;
        for piece in (0..corners.len().saturating_sub(1)).rev() {
            let ((from, back), (to, _)) = (corners[piece], corners[piece + 1]);
            if back {
                break;
            }
            let long = from.dist(to);
            if long >= left {
                let p = to.lerp(from, left / long);
                let mut before = corners[..=piece].to_vec();
                before.push((p, false));
                let Some(goal) = self.target(n) else { return };
                let from = Some((p, (to - from).angle()));
                let lines = self.has_to_stand(n, true);
                return self.ask_for(n, Wish { goal, from, before, lines, ..Wish::default() });
            }
            left -= long;
        }
        self.ask(n, false);
    }

    fn find_ways(&mut self, dt: f32) {
        // The longer there has been somebody who waits for a way, the more is looked at.
        let waits = self.lanes.iter().any(|lane| lane.job.is_some() || !lane.queue.is_empty());
        self.late = if waits { self.late + dt } else { 0.0 };
        let more = 1.0 + (self.late - 0.2).clamp(0.0, 0.7);
        let whole = self.work as f32 * more;
        // What was spent on helping in the last step is missing here.
        let mut whole = (whole - std::mem::take(&mut self.heavy) as f32 * 1.5).max(whole * 0.25).max(200.0) as i32;
        if let Some(net) = self.ground.nets.iter_mut().find(|net| net.counting()) {
            // What is connected to what, a little in every step.
            let part = whole / 3;
            let mut left = part;
            net.count(&mut left);
            whole -= part - left;
        }
        // Both kinds get their share; what one leaves the other may use.
        let first = (self.tick % 2) as usize;
        let mut work = whole / 2;
        self.search_lane(first, &mut work);
        work += whole - whole / 2;
        self.search_lane(1 - first, &mut work);
        if work > 0 {
            self.search_lane(first, &mut work);
        }
    }

    fn search_lane(&mut self, lane: usize, work: &mut i32) {
        while *work > 0 {
            if self.lanes[lane].job.is_none() {
                let Some(wish) = self.lanes[lane].queue.pop_front() else { return };
                self.begin(lane, wish, work);
                continue;
            }
            let lane = &mut self.lanes[lane];
            let Some(job) = &mut lane.job else { return };
            if !job.ready {
                job.ready = lane.search.go_on(&self.ground, work);
                if !job.ready {
                    return;
                }
            }
            let walks = self.ground.nets[lane.search.net].walks;
            let Some(asker) = lane.search.askers.get(job.traced).copied() else {
                if let Some(Job { wish, behind, .. }) = lane.job.take().filter(|job| !job.behind.is_empty()) {
                    // The first one got no way: the next one tries.
                    lane.queue.push_front(Wish { who: behind, ..wish });
                }
                continue;
            };
            job.traced += 1;
            let n = asker.who as usize;
            if !self.units[n].alive || self.units[n].asked != Some(job.wish.number) {
                continue;
            }
            if !asker.reached() {
                self.units[n].asked = None;
                if job.wish.piece() {
                    self.ask(n, true);
                } else {
                    if !asker.caught {
                        self.ground.nets[job.wish.net].no_link();
                    }
                    self.no_way(n);
                }
                continue;
            }
            *work -= if walks { 400 } else { 2_000 };
            let mut asker = asker;
            if job.wish.from.is_none() {
                // It has gone on a little meanwhile.
                asker.at = self.units[n].at;
                asker.head = self.units[n].head;
            }
            let mut corners = lane.search.trace(&self.ground, &asker, job.wish.goal);
            *work -= lane.search.pulled();
            if !job.wish.before.is_empty() {
                corners.splice(..1, job.wish.before.iter().copied());
            }
            corners.extend_from_slice(&job.wish.after);
            let rail = if walks || job.wish.from.is_some() { Vec::new() } else { lane.search.rail(&self.ground, &asker) };
            let (behind, hard) = (std::mem::take(&mut job.behind), job.wish.hard);
            let piece = job.wish.from.is_some();
            for other in behind {
                self.join_way(other as usize, &corners, hard);
            }
            self.set_way(n, corners, piece);
            // To see how much room there is beside each metre of it is work too.
            *work -= self.units[n].way.steps.len() as i32 * 12;
            self.units[n].way.rail = rail;
            if !walks && self.units[n].vel.len() < 0.5 && self.cannot_begin(n) {
                // Too near to a wall to turn there: it is led to where its way begins.
                self.begin_rail(n, 4);
            }
        }
    }

    /// Many vehicles go to the same goal and one of them has a way: another one from near by drives onto it.
    fn join_way(&mut self, n: usize, corners: &[(V2, bool)], hard: bool) {
        let Some(number) = self.units[n].asked.filter(|_| self.units[n].alive) else { return };
        let at = self.units[n].at;
        let mut rest: f32 = corners.windows(2).map(|two| two[0].0.dist(two[1].0)).sum();
        let mut best: Option<(f32, usize, V2, V2)> = None;
        for (piece, two) in corners.windows(2).enumerate() {
            let ((from, back), (to, _)) = (two[0], two[1]);
            let long = from.dist(to);
            let dir = (to - from).norm_or(v2(0.0, 1.0));
            let parts = (long / 3.0).ceil().max(1.0) as usize;
            for part in (0..parts).filter(|_| !back) {
                let p = from.lerp(to, part as f32 / parts as f32);
                let far = p.dist(at);
                let price = far * 1.3 + rest - from.dist(p);
                if (10.0..60.0).contains(&far) && best.is_none_or(|best| price < best.0) {
                    best = Some((price, piece, p, dir));
                }
            }
            rest -= long;
        }
        let Some((_, piece, goal, looks)) = best else { return self.ask(n, hard) };
        let mut after = vec![(goal, false)];
        after.extend_from_slice(&corners[piece + 1..]);
        let wish = Wish { number, who: vec![n as u32], goal, looks: Some(looks), hard, after, ..Wish::default() };
        self.ask_for(n, wish);
    }

    /// Those who see their goal go there; for the others a search begins.
    fn begin(&mut self, lane: usize, wish: Wish, work: &mut i32) {
        let standers = self.standers(&wish);
        *work -= 20 + standers.len() as i32 / 2;
        let mut left: Vec<Asker> = Vec::new();
        for n in &wish.who {
            let n = *n as usize;
            if !self.units[n].alive || self.units[n].asked != Some(wish.number) {
                continue;
            }
            *work -= 40;
            if let Some((at, head)) = wish.from {
                left.push(Asker::new(n as u32, at, head));
                continue;
            }
            let Some(target) = self.target(n) else { continue };
            if self.straight(n, target, &standers) {
                let at = self.units[n].at;
                self.set_way(n, vec![(at, false), (target, false)], false);
            } else {
                let unit = &self.units[n];
                left.push(Asker::new(n as u32, unit.at, unit.head));
            }
        }
        let Some(first) = left.first().copied() else { return };
        // Those who stand far from the first one search by themselves.
        let (near, far): (Vec<Asker>, Vec<Asker>) = left.iter().partition(|one| one.at.dist(first.at) < 30.0);
        if !far.is_empty() {
            let who = far.iter().map(|one| one.who).collect();
            let rest = Wish { who, number: wish.number, net: wish.net, goal: wish.goal, hard: wish.hard, lines: wish.lines, ..Wish::default() };
            self.lanes[lane].queue.push_front(rest);
        }
        let mut near = near;
        let mut behind = Vec::new();
        if !self.ground.nets[wish.net].walks && near.len() > 1 {
            // Only for the last of them a whole way is searched; the others drive onto it.
            let last = (0..near.len()).max_by(|a, b| near[*a].at.dist(wish.goal).total_cmp(&near[*b].at.dist(wish.goal)));
            let last = near.swap_remove(last.unwrap_or(0));
            behind = near.iter().map(|one| one.who).collect();
            near = vec![last];
        }
        let lane = &mut self.lanes[lane];
        *work -= 300;
        // A piece is near; when it takes much there is no way right here.
        let most = if wish.piece() { 6_000 } else { usize::MAX };
        if lane.search.begin(&self.ground, wish.net, wish.goal, wish.looks, wish.lines, near.clone(), &standers, most) {
            lane.job = Some(Job { wish, traced: 0, ready: false, behind });
        } else {
            if !behind.is_empty() {
                let again = Wish { who: behind, number: wish.number, net: wish.net, goal: wish.goal, hard: wish.hard, ..Wish::default() };
                lane.queue.push_front(again);
            }
            for one in near {
                let n = one.who as usize;
                self.units[n].asked = None;
                if wish.piece() {
                    self.ask(n, true);
                } else {
                    self.no_way(n);
                }
            }
        }
    }

    /// Everybody who stands around and does not belong to those who ask.
    fn standers(&self, wish: &Wish) -> Vec<Stander> {
        let net = &self.ground.nets[wish.net];
        let side = wish.who.first().map_or(0, |n| self.units[*n as usize].side);
        let mut out = Vec::new();
        for n in &self.live {
            let other = &self.units[*n as usize];
            let seen = &self.seen[*n as usize];
            let stands = other.vel.len() < 0.4;
            if !stands || other.drives() && !wish.hard || wish.who.contains(n) {
                continue;
            }
            let friend = other.side == side;
            // How many metres one would rather go round than through.
            let price = match (net.walks, seen.walks) {
                (true, true) => 1.0,
                (true, false) => 40.0,
                (false, true) => 2.0,
                (false, false) if !friend => 90.0,
                (false, false) if other.drives() => 25.0,
                (false, false) => 14.0,
            };
            let radius = net.radius + seen.half + if !net.walks { 0.35 } else if seen.walks { 0.05 } else { 0.15 };
            out.push(Stander { from: seen.tail(), to: seen.nose(), radius, price });
        }
        if let [one] = wish.who[..] {
            for (at, _) in self.units[one as usize].shut.iter().filter(|(_, until)| self.now < *until) {
                out.push(Stander { from: *at, to: *at, radius: if net.walks { 0.55 } else { 1.2 }, price: SHUT });
            }
        }
        out
    }

    /// The straight line is free, not dear, and it can turn into it.
    fn straight(&self, n: usize, to: V2, standers: &[Stander]) -> bool {
        let unit = &self.units[n];
        let net = &self.ground.nets[unit.net];
        let (from, far) = (unit.at, unit.at.dist(to));
        if far < 0.05 {
            return true;
        }
        let dir = (to - from) * (1.0 / far);
        if standers.iter().any(|one| pieces_apart(from, to, one.from, one.to) < one.radius) {
            return false;
        }
        if self.arrival(n, to).is_some_and(|arrival| !arrival.good(&self.ground, net, from, to)) {
            return false;
        }
        let steps = (far / (net.size * 0.7)).ceil() as usize;
        let mut sum = 0u32;
        for step in 0..=steps {
            let p = from.lerp(to, step as f32 / steps as f32);
            let cost = net.cost_at(p);
            if cost == 0 || !self.ground.open(net, p) {
                return false;
            }
            sum += cost as u32;
        }
        // Dear ground on the way: perhaps there is a better one round it.
        if sum as f32 > (steps + 1) as f32 * 16.0 * 1.25 {
            return false;
        }
        if unit.kind.walks {
            return true;
        }
        if !self.ground.lane_free(net, from, to) {
            return false;
        }
        let looks = V2::from_angle(unit.head);
        if net.circle <= 0.0 {
            return swings(&self.ground, net, from, looks, dir);
        }
        // On wheels: the goal lies outside of its turning circles, and there is room to swing round.
        let angle = looks.cross(dir).atan2(looks.dot(dir)).abs();
        let side = if looks.cross(dir) > 0.0 { looks.left() } else { looks.right() };
        let hub = from + side * net.circle;
        angle < 0.35
            || to.dist(hub) > net.circle * 1.1
                && self.ground.clear_at(from + side * net.circle * 0.7) > (net.circle * angle.min(1.6)).min(FAR - 0.1)
    }

    /// A new way is there. At its end it leads to the place of its own.
    /// `piece`: it was searched only from the last metres of a way that ended beside its place.
    fn set_way(&mut self, n: usize, mut corners: Vec<(V2, bool)>, piece: bool) {
        let Some(target) = self.target(n) else { return };
        self.units[n].asked = None;
        let number = self.units[n].net;
        let end = corners.last().map_or(target, |last| last.0);
        if end.dist(target) > 0.05 {
            // The way leads to the middle of the group: leave it where the own place is in sight.
            let net = &self.ground.nets[number];
            let arrival = self.arrival(n, target);
            let sees = |from: V2, looks: V2| {
                if net.walks {
                    let far = from.dist(target);
                    let steps = (far / (net.size * 0.7)).ceil().max(1.0) as usize;
                    (0..=steps).all(|step| self.ground.open(net, from.lerp(target, step as f32 / steps as f32)))
                } else {
                    self.ground.lane_free(net, from, target)
                        && swings(&self.ground, net, from, looks, (target - from).norm_or(looks))
                        && arrival.as_ref().is_none_or(|arrival| arrival.good(&self.ground, net, from, target))
                }
            };
            let mut cut: Option<(usize, V2)> = None;
            'back: for piece in (0..corners.len() - 1).rev() {
                let ((from, back), (to, _)) = (corners[piece], corners[piece + 1]);
                if back {
                    break;
                }
                let long = from.dist(to);
                let looks = (to - from).norm_or(v2(0.0, 1.0));
                let parts = (long / 1.5).ceil().max(1.0) as usize;
                for part in (0..=parts).rev() {
                    let p = from.lerp(to, part as f32 / parts as f32);
                    if sees(p, looks) {
                        // Leaving earlier is only better while it makes the way shorter.
                        cut = Some((piece, p));
                    } else if cut.is_some() || end.dist(p) > 40.0 {
                        break 'back;
                    }
                }
            }
            match cut {
                Some((piece, p)) => {
                    corners.truncate(piece + 1);
                    corners.push((p, false));
                    corners.push((target, false));
                }
                None if end.dist(target) > self.ground.nets[number].size * 1.5 => {
                    if piece || !self.ground.open(&self.ground.nets[number], target) {
                        // Nobody can stand there any more, or no way leads to it.
                        self.another_place(n);
                        return;
                    }
                    // Not in sight from the way: a search of its own.
                    self.ask_from(n, &corners);
                    return;
                }
                None => {}
            }
        }
        let unit = &mut self.units[n];
        let lane = usize::from(!unit.kind.walks);
        self.claims[lane].give_all(&mut unit.way, self.now);
        unit.way = Way::new(&self.ground, number, &corners, unit.kind.half(), unit.kind.length);
        (unit.on, unit.run, unit.lost, unit.best) = (0, 0, 0.0, f32::MAX);
        unit.think = 0.0;
        if matches!(unit.state, State::Stuck(Reason::NoWay)) {
            unit.state = State::Going;
        }
        // Who is in the middle of a narrow piece claims it before anybody else can.
        if let Some(run) = unit.way.runs.first_mut().filter(|run| run.inside) {
            self.claims[lane].force(run, self.now);
        }
    }

    /// No way leads there.
    fn no_way(&mut self, n: usize) {
        if let Some(aside) = self.units[n].aside.take() {
            self.drop_way(n);
            // It cannot steer into the place beside the way: then out by whatever way there is.
            if !self.units[n].kind.walks && self.begin_out(n, aside.whom as usize) {
                return;
            }
            if self.units[n].under_way {
                self.ask(n, false);
            }
            return;
        }
        if !self.units[n].kind.walks && (self.off_the_net(n) || self.off_the_land(n)) && self.begin_free(n, 5.8) {
            // Perhaps there is one from half a metre further on.
            return;
        }
        if self.ground.nets[self.units[n].net].counting() {
            // It is being found out what is still connected: then it asks again.
            self.drop_way(n);
            self.units[n].again = self.now + 0.3;
            return;
        }
        // From inside of something no way leads anywhere: first it comes out.
        if self.stuck_in(n) {
            self.drop_way(n);
            self.units[n].again = self.now + 0.5;
            if self.units[n].free_to.is_none() {
                self.begin_free(n, 16.0);
            }
            return;
        }
        if !self.units[n].kind.walks && self.drive_back(n) {
            return;
        }
        // A corner nobody can turn into, though it looked good: another place near by.
        if self.next_place(n) {
            return;
        }
        if matches!(self.units[n].duty, Duty::Wander { .. }) {
            self.halt(n, State::Arrived);
            return;
        }
        self.drop_way(n);
        let unit = &mut self.units[n];
        unit.again = self.now + 3.0;
        unit.state = State::Stuck(Reason::NoWay);
        if !unit.told {
            unit.told = true;
            let id = Id(n as u32, unit.age);
            self.news.push(News::Stuck(id, Reason::NoWay));
        }
    }

    /// Its place is no good any more: the next best one near by, and when there is none the game is told.
    fn another_place(&mut self, n: usize) {
        if self.units[n].aside.is_some() || !self.next_place(n) {
            self.no_way(n);
        }
    }
    /// Everything built or taken away since it chose its place may have changed that: it chooses again.
    pub(crate) fn choose_again(&mut self, n: usize) {
        if self.units[n].chosen >= self.changed {
            return;
        }
        self.units[n].chosen = self.now;
        self.units[n].bad.clear();
        if let Some(place) = self.other_place(n, self.units[n].wish) {
            self.take_place(n, place);
        }
    }
    /// Since it was sent others have come and gone: a place on its own side of the crowd may be free now.
    pub(crate) fn choose_nearer(&mut self, n: usize) {
        let unit = &self.units[n];
        let (at, wish) = (unit.at, unit.wish);
        let Some(post) = unit.post.filter(|_| unit.common.is_some()) else { return };
        let Some(spot) = self.other_place(n, wish) else { return };
        let place = spot.at;
        if place.dist(at) + self.room_of(n) < post.dist(at) && place.dist(wish) < post.dist(wish) + self.room_of(n) * 2.0 {
            self.take_place(n, spot);
        }
    }
    pub(crate) fn next_place(&mut self, n: usize) -> bool {
        let Some(post) = self.units[n].post.filter(|_| self.units[n].bad.len() < 4) else { return false };
        self.units[n].bad.push(post);
        let Some(other) = self.other_place(n, post).filter(|other| other.at.dist(post) < 60.0) else { return false };
        self.drop_way(n);
        self.take_place(n, other);
        self.ask(n, false);
        true
    }

    /// Metres to the end of its way.
    pub(crate) fn rest_of(&self, n: usize) -> f32 {
        let unit = &self.units[n];
        let steps = &unit.way.steps;
        // It may have passed a step or two since it last looked where it is on its way.
        let mut on = unit.on;
        while let (Some(here), Some(next), Some(_)) = (steps.get(on), steps.get(on + 1), steps.get(on + 2)) {
            if on > unit.on + 3 || (next.at - unit.at).dot(here.dir) > 0.0 {
                break;
            }
            on += 1;
        }
        match (steps.get(on), steps.get(on + 1)) {
            (Some(here), Some(next)) => next.rest + (next.at - unit.at).dot(here.dir).max(0.0),
            (Some(here), None) => here.at.dist(unit.at),
            _ => self.target(n).map_or(0.0, |target| target.dist(unit.at)),
        }
    }
}

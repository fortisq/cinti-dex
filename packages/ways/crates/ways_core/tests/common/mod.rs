//! Runs a simulation and measures it: who arrives, how long anybody stands still, who stands in what, how
//! long a step takes. With WAYS_FILM=<folder> it also writes down where everybody was, for pictures.
#![allow(dead_code)]
pub mod orders;
pub mod overhead;
pub mod scenes;
pub mod village;

use std::fmt::Write as _;
use std::time::Instant;
use ways_core::*;

pub const FRAME: f32 = 1.0 / 60.0;

#[derive(Default, Debug, Clone)]
pub struct Report {
    pub name: String,
    pub sent: usize,
    pub arrived: usize,
    /// Seconds until the last one arrived.
    pub last: f32,
    /// The longest time somebody under way stayed in one place (1 m, vehicles 1.5 m and not turning either)
    /// without a reason, and with the reason that it was a queue.
    pub still: f32,
    pub queue: f32,
    /// The longest time somebody under way stood on a bridge, whatever the reason: a queue belongs before it.
    pub on_bridge: f32,
    /// The longest time in which nobody at all moved although several were under way: "after you" on both sides.
    pub frozen: f32,
    /// The same as `still`, but only as long as the game had not been told that it is stuck.
    pub silent: f32,
    /// The deepest anybody stood in something solid, in a vehicle (vehicles), in a vehicle (people), in each
    /// other (people), in metres.
    pub in_solid: f32,
    pub in_wheels: f32,
    /// The same for vehicles as they are drawn, with their corners: a corner in something solid, two in each other.
    pub corner: f32,
    pub hulls: f32,
    /// Metres a vehicle outside of anything solid went sideways, and the longest shivering of anybody: how often
    /// it turned the other way within eight seconds.
    pub sideways: f32,
    pub shivers: usize,
    pub run_over: f32,
    /// Somebody stood on ground that is closed for its kind.
    pub wet: usize,
    pub crushed: f32,
    /// How often the game was told that somebody is stuck.
    pub told: usize,
    pub mean_ms: f32,
    pub worst_ms: f32,
    pub first_ms: f32,
    /// Steps that took longer than 4 ms.
    pub over_4: usize,
    /// Times of all steps, sorted.
    pub times: Vec<f32>,
    pub missing: Vec<String>,
    /// People who are further from their place than two steps: closer than that they stand beside a vehicle and wait for it.
    pub on_foot: usize,
    /// What else is not as it should be.
    pub bad: Vec<String>,
    /// Who stood about, and what it said about that.
    pub notes: Vec<String>,
}

impl Report {
    pub fn say(&self) {
        println!(
            "{:<34} {:>3}/{:<3} arrived, last {:>5.1} s | still {:>4.1} s ({:.1} silent), queue {:>4.1} s, on a bridge {:>4.1} s, all {:>3.1} s | in solid {:.2} m (corner {:.2}), wheels {:.2} m (hulls {:.2}), sideways {:.1} m, shivers {}, people {:.2}/{:.2} m | wet {} told {} | {:.3} ms mean, {:.2} ms worst, {} of {} above 4, first {:.0}",
            self.name, self.arrived, self.sent, self.last, self.still, self.silent, self.queue, self.on_bridge, self.frozen, self.in_solid, self.corner, self.in_wheels, self.hulls, self.sideways, self.shivers,
            self.run_over, self.crushed, self.wet, self.told, self.mean_ms, self.worst_ms, self.over_4, self.times.len(), self.first_ms
        );
        for line in self.notes.iter().filter(|note| note.starts_with("SILENT")).chain(self.notes.iter().take(6)).chain(self.missing.iter().take(8)) {
            println!("      {line}");
        }
    }
    /// Everybody is there, nobody stood in anything, nobody stood about without a reason.
    pub fn check(&self) {
        self.check_but(3.0);
    }
    pub fn check_but(&self, still: f32) {
        assert!(self.bad.is_empty(), "{}: {}", self.name, self.bad.join(", "));
        assert_eq!(self.arrived, self.sent, "{}: not everybody arrived", self.name);
        assert!(self.in_solid < 0.12, "{}: {} m deep in something solid", self.name, self.in_solid);
        assert_eq!(self.wet, 0, "{}: in water", self.name);
        assert!(self.in_wheels < 0.12, "{}: vehicles {} m in each other", self.name, self.in_wheels);
        assert!(self.corner < 0.12, "{}: a corner {} m deep in something solid", self.name, self.corner);
        assert!(self.hulls < 0.12, "{}: two vehicles {} m in each other", self.name, self.hulls);
        assert!(self.silent < 12.0, "{}: stuck {} s without a word", self.name, self.silent);
        assert!(self.still <= still, "{}: stood {} s without a reason", self.name, self.still);
    }
}

struct Watch {
    anchor: V2,
    head: f32,
    since: f32,
    excused: f32,
    silent: f32,
    reason: f32,
    bridge: f32,
    arrived: bool,
    /// Where it was a frame ago, which way it turned then, and when it turned the other way.
    last: V2,
    turns: f32,
    flips: Vec<f32>,
}

pub struct Run {
    pub ways: Ways,
    pub report: Report,
    watch: std::collections::BTreeMap<Id, Watch>,
    clock: f32,
    frozen: f32,
    begun: Vec<f32>,
    film: Option<String>,
    frame: u32,
    rounds: Vec<String>,
}

impl Run {
    pub fn new(name: &str, ways: Ways) -> Run {
        let film = std::env::var("WAYS_FILM").ok().map(|_| String::new());
        Run {
            ways,
            report: Report { name: name.into(), ..Default::default() },
            watch: Default::default(),
            clock: 0.0,
            frozen: 0.0,
            begun: Vec::new(),
            film,
            frame: 0,
            rounds: Vec::new(),
        }
    }
    pub fn expect(&mut self, good: bool, text: &str) {
        if !good {
            self.report.bad.push(text.into());
        }
    }
    pub fn clock(&self) -> f32 {
        self.clock
    }

    /// Lets time go on until everybody has arrived, `seconds` at most.
    pub fn go(&mut self, seconds: f32) {
        let end = self.clock + seconds;
        while self.clock < end {
            self.frame();
            if self.ways.everybody().all(|id| !busy(&self.ways, id)) {
                self.report.last = self.clock;
                break;
            }
        }
    }
    /// Lets time go on for exactly so long.
    pub fn pass(&mut self, seconds: f32) {
        let end = self.clock + seconds;
        while self.clock < end {
            self.frame();
        }
    }

    pub fn frame(&mut self) {
        if self.film.is_some() && self.frame % 6 == 0 {
            self.picture();
        }
        self.frame += 1;
        if self.frame % 60 == 0 {
            // WAYS_TELL=12,14 writes down what those two do.
            if let Ok(list) = std::env::var("WAYS_TELL") {
                for id in self.ways.everybody().filter(|id| list.split(',').any(|n| format!("{id:?}").starts_with(&format!("Id({n},")))) {
                    let way: Vec<String> = self.ways.way(id).iter().step_by(3).take(10)
                        .map(|step| format!("{:.1},{:.1}{}", step.at.x, step.at.z, if step.back { "b" } else { "" })).collect();
                    println!("      {:.0} {id:?} head {:.2} {} | {}", self.clock, self.ways.head(id).unwrap(), self.ways.explain(id), way.join(" "));
                }
            }
        }
        let from = Instant::now();
        self.ways.step(FRAME);
        self.begun.push(from.elapsed().as_secs_f32() * 1000.0);
        self.clock += FRAME;
        for news in self.ways.take_news() {
            if matches!(news, News::Stuck(..)) {
                self.report.told += 1;
            }
        }
        self.measure();
    }

    fn measure(&mut self) {
        let clock = self.clock;
        let ways = &self.ways;
        let mut all: Vec<(V2, V2, V2, f32, bool)> = Vec::new();
        let (mut under_way, mut moving) = (0, 0);
        for id in ways.everybody() {
            let (at, state) = (ways.at(id).unwrap(), ways.state(id).unwrap());
            let kind = ways.kind(id).unwrap();
            let dir = V2::from_angle(ways.head(id).unwrap());
            let half = kind.width * 0.5;
            let long = if kind.walks { 0.0 } else { (kind.length - kind.width) * 0.5 };
            all.push((at, at - dir * long, at + dir * long, half, kind.walks));
            let near = if kind.walks { 1.0 } else { 1.5 };
            let watch = self.watch.entry(id).or_insert(Watch { anchor: at, head: 0.0, since: 0.0, excused: 0.0, silent: 0.0, reason: 0.0, bridge: 0.0, arrived: true, last: at, turns: 0.0, flips: Vec::new() });
            let head = ways.head(id).unwrap();
            let turns = !kind.walks && wrap(watch.head - head).abs() > 0.4;
            let slip = (at - watch.last).dot(dir.right()).abs();
            if !kind.walks && slip > 0.3 * FRAME && slip < 0.2 && corner_in(ways, id) < 0.05 {
                self.report.sideways += slip;
            }
            let rate = ways.motion(id).1;
            if rate.abs() > 0.5 {
                if rate * watch.turns < 0.0 {
                    watch.flips.push(clock);
                    watch.flips.retain(|then| clock - then < 8.0);
                    if watch.flips.len() > self.report.shivers.max(24) {
                        self.report.notes.push(format!("shivers {clock:.1} s: {id:?} {}", ways.explain(id)));
                    }
                    self.report.shivers = self.report.shivers.max(watch.flips.len());
                }
                watch.turns = rate;
            }
            watch.last = at;
            // It says itself that no way leads there or an enemy stands there: that is a reason.
            let told = matches!(state, State::Stuck(Reason::NoWay | Reason::Enemy));
            under_way += usize::from(busy(ways, id) && !told);
            moving += usize::from(busy(ways, id) && ways.velocity(id).len() > 0.1);
            let moves = !matches!(state, State::Going | State::Waiting | State::Stuck(_)) || watch.anchor.dist(at) > near || turns || told;
            watch.bridge = if moves || ways.ground.surface(at) != BRIDGE { 0.0 } else { watch.bridge + FRAME };
            self.report.on_bridge = self.report.on_bridge.max(watch.bridge);
            if moves {
                (watch.anchor, watch.head, watch.since, watch.excused) = (at, head, 0.0, 0.0);
            } else if state == State::Waiting {
                watch.excused += FRAME;
                watch.reason += FRAME;
                if watch.reason > 0.3 {
                    watch.since = 0.0;
                }
            } else {
                watch.reason = 0.0;
                watch.since += FRAME;
                if watch.since >= 3.0 && watch.since < 3.0 + FRAME {
                    self.report.notes.push(format!("{clock:.1} s: {id:?} {}", ways.explain(id)));
                }
            }
            watch.silent = if watch.since == 0.0 || matches!(state, State::Stuck(_)) { 0.0 } else { watch.silent + FRAME };
            if watch.silent >= 9.0 && watch.silent < 9.0 + FRAME {
                self.report.notes.push(format!("SILENT {clock:.1} s: {id:?} {}", ways.explain(id)));
            }
            self.report.silent = self.report.silent.max(watch.silent);
            self.report.still = self.report.still.max(watch.since);
            self.report.queue = self.report.queue.max(watch.excused);
            watch.arrived = !busy(ways, id);
        }
        self.frozen = if under_way > 1 && moving == 0 { self.frozen + FRAME } else { 0.0 };
        self.report.frozen = self.report.frozen.max(self.frozen);
        if self.frozen >= 6.0 && self.frozen < 6.0 + FRAME {
            for id in ways.everybody().filter(|id| busy(ways, *id)) {
                self.report.notes.push(format!("SILENT all {clock:.1} s: {id:?} {}", ways.explain(id)));
            }
        }
        // Vehicles as they are drawn, in every step.
        if self.frame >= 30 {
            let vehicles: Vec<([V2; 4], V2, f32)> = ways
                .everybody()
                .filter(|id| !ways.kind(*id).unwrap().walks)
                .map(|id| {
                    self.report.corner = self.report.corner.max(corner_in(ways, id));
                    let kind = ways.kind(id).unwrap();
                    (corners(ways, id), ways.at(id).unwrap(), v2(kind.width, kind.length).len() * 0.5)
                })
                .collect();
            for (n, (one, at, far)) in vehicles.iter().enumerate() {
                for (other, there, more) in &vehicles[n + 1..] {
                    if at.dist(*there) < far + more {
                        self.report.hulls = self.report.hulls.max(overlap(one, other));
                    }
                }
            }
        }
        // Not in every step: it takes longer than the step itself. Who is put into a wall has a moment to get out.
        if self.frame % 5 != 0 || self.frame < 30 {
            return;
        }
        for id in ways.everybody() {
            let surface = ways.ground.surface(ways.at(id).unwrap());
            self.report.wet += usize::from(!ways.kind(id).unwrap().dear[surface as usize].is_finite());
        }
        for (n, (at, tail, nose, half, walks)) in all.iter().enumerate() {
            for part in 0..=8 {
                let p = tail.lerp(*nose, part as f32 / 8.0);
                let deep = half - ways.ground.gap(p).0;
                self.report.in_solid = self.report.in_solid.max(deep);
                if *walks {
                    break;
                }
            }
            for (other, t2, n2, h2, w2) in &all[n + 1..] {
                if at.dist(*other) > half + h2 + tail.dist(*at) + t2.dist(*other) {
                    continue;
                }
                let deep = half + h2 - apart(*tail, *nose, *t2, *n2);
                let most = match (walks, w2) {
                    (true, true) => &mut self.report.crushed,
                    (false, false) => &mut self.report.in_wheels,
                    _ => &mut self.report.run_over,
                };
                *most = most.max(deep);
            }
        }

    }

    /// One round of orders: counts who arrives within these seconds.
    pub fn round(&mut self, name: &str, seconds: f32) {
        let begin = self.clock;
        self.report.last = begin + seconds;
        let before = self.report.arrived;
        let ids: Vec<Id> = self.ways.everybody().filter(|id| busy(&self.ways, *id)).collect();
        self.go(seconds);
        self.count(ids.clone(), name);
        self.rounds.push(format!("{name}: {} of {} after {:.0} s", self.report.arrived - before, ids.len(), self.clock - begin));
    }

    /// The same for these only; the others, strollers for example, never have an end.
    pub fn round_of(&mut self, name: &str, who: &[Id], seconds: f32) {
        let begin = self.clock;
        while self.clock < begin + seconds && who.iter().any(|id| busy(&self.ways, *id)) {
            self.frame();
        }
        self.report.last = self.clock;
        let before = self.report.arrived;
        self.count(who.to_vec(), name);
        self.rounds.push(format!("{name}: {} of {} after {:.0} s", self.report.arrived - before, who.len(), self.clock - begin));
    }

    /// Counts everybody and gives the report.
    pub fn done(mut self) -> Report {
        if self.rounds.is_empty() {
            self.count(self.ways.everybody().collect(), "");
        }
        if LUCK.get() == 0 || std::env::var("WAYS_LUCK").is_ok() {
            for round in &self.rounds {
                println!("      {}, {round}", self.report.name);
            }
        }
        let mut times = std::mem::take(&mut self.begun);
        // The first one builds the whole net; that happens while the game loads.
        self.report.first_ms = times.first().copied().unwrap_or(0.0);
        times.drain(..1.min(times.len()));
        self.report.over_4 = times.iter().filter(|time| **time > 4.0).count();
        self.report.mean_ms = times.iter().sum::<f32>() / times.len().max(1) as f32;
        times.sort_by(f32::total_cmp);
        self.report.worst_ms = times.last().copied().unwrap_or(0.0);
        self.report.times = times;
        if let (Some(film), Ok(folder)) = (&self.film, std::env::var("WAYS_FILM")) {
            let mut text = String::new();
            let field = &self.ways.ground;
            let (low, high) = field.edge();
            writeln!(text, "field {} {} {} {}", low.x, low.z, high.x, high.z).unwrap();
            for (body, surface) in field.areas() {
                writeln!(text, "area {surface} {}", outline(body)).unwrap();
            }
            text += film;
            let name: String = self.report.name.chars().map(|c| if c.is_alphanumeric() { c } else { '-' }).collect();
            std::fs::write(format!("{folder}/{name}.txt"), text).unwrap();
        }
        if LUCK.get() == 0 || std::env::var("WAYS_LUCK").is_ok() {
            self.report.say();
        }
        self.report
    }

    fn count(&mut self, ids: Vec<Id>, name: &str) {
        self.report.sent += ids.len();
        for id in ids {
            let there = !busy(&self.ways, id);
            self.report.arrived += usize::from(there);
            if !there {
                let kind = self.ways.kind(id).unwrap();
                let far = self.ways.goal(id).map_or(f32::MAX, |goal| goal.dist(self.ways.at(id).unwrap()));
                self.report.on_foot += usize::from(kind.walks && far > 3.0);
                self.report.missing.push(format!(
                    "not there: {name} {:?} {} {}, goal {:?}",
                    id,
                    if kind.walks { "on foot" } else { "vehicle" },
                    self.ways.explain(id),
                    self.ways.goal(id).map(|goal| (goal.x.round(), goal.z.round())),
                ));
            }
        }
    }

    fn picture(&mut self) {
        let Some(film) = &mut self.film else { return };
        writeln!(film, "frame {:.2}", self.clock).unwrap();
        for body in self.ways.ground.solids() {
            writeln!(film, "solid {}", outline(body)).unwrap();
        }
        for id in self.ways.everybody() {
            let kind = self.ways.kind(id).unwrap();
            let at = self.ways.at(id).unwrap();
            let state = match self.ways.state(id).unwrap() {
                State::Idle => 0,
                State::Going => 1,
                State::Waiting => 2,
                State::Aside => 3,
                State::Arrived => 4,
                State::Stuck(_) => 5,
            };
            let goal = self.ways.goal(id).unwrap_or(at);
            writeln!(
                film,
                "unit {:.2} {:.2} {:.2} {} {} {} {state} {:.1} {:.1} {}",
                at.x, at.z, self.ways.head(id).unwrap(), kind.width, kind.length, u8::from(kind.walks), goal.x, goal.z,
                self.ways.side(id).unwrap_or(0)
            )
            .unwrap();
        }
    }
}

/// The corners of a vehicle as it is drawn.
pub fn corners(ways: &Ways, id: Id) -> [V2; 4] {
    let (at, kind) = (ways.at(id).unwrap(), ways.kind(id).unwrap());
    let dir = V2::from_angle(ways.head(id).unwrap());
    let (l, w) = (dir * (kind.length * 0.5), dir.right() * (kind.width * 0.5));
    [at + l + w, at + l - w, at - l - w, at - l + w]
}
/// How deep the outline of a vehicle is in something solid.
pub fn corner_in(ways: &Ways, id: Id) -> f32 {
    let (at, kind) = (ways.at(id).unwrap(), ways.kind(id).unwrap());
    if ways.ground.gap(at).0 > v2(kind.width, kind.length).len() * 0.5 && kind.length < 6.0 {
        return 0.0;
    }
    let corners = corners(ways, id);
    let mut deep = 0.0f32;
    for n in 0..4 {
        let (from, to) = (corners[n], corners[(n + 1) % 4]);
        let parts = (from.dist(to) / 0.4).ceil() as i32;
        for part in 0..parts {
            deep = deep.max(-ways.ground.gap(from.lerp(to, part as f32 / parts as f32)).0);
        }
    }
    deep
}
/// How deep two rectangles are in each other.
pub fn overlap(a: &[V2; 4], b: &[V2; 4]) -> f32 {
    let mut least = f32::MAX;
    for corners in [a, b] {
        for n in 0..2 {
            let axis = (corners[n + 1] - corners[n]).norm_or(v2(1.0, 0.0));
            let span = |points: &[V2; 4]| points.iter().map(|p| p.dot(axis)).fold((f32::MAX, f32::MIN), |span, x| (span.0.min(x), span.1.max(x)));
            let (one, two) = (span(a), span(b));
            least = least.min(one.1.min(two.1) - one.0.max(two.0));
        }
    }
    least.max(0.0)
}

pub fn busy(ways: &Ways, id: Id) -> bool {
    ways.under_way(id)
}

pub fn outline(body: &Body) -> String {
    let mut out = String::new();
    let mut put = |p: V2| {
        let p = body.at + p.turned(body.turn);
        write!(out, "{:.2} {:.2} ", p.x, p.z).unwrap();
    };
    match &body.shape {
        Shape::Box { half } => {
            for (x, z) in [(-1.0, -1.0), (1.0, -1.0), (1.0, 1.0), (-1.0, 1.0)] {
                put(v2(half.x * x, half.z * z));
            }
        }
        Shape::Round { radius } => (0..16).for_each(|n| put(V2::from_angle(n as f32 * 0.3927) * *radius)),
        Shape::Poly { points } => points.iter().for_each(|p| put(*p)),
        Shape::Line { points, half } => {
            let side = |n: usize| {
                let (a, b) = (points[n.saturating_sub(1)], points[(n + 1).min(points.len() - 1)]);
                (b - a).norm_or(v2(0.0, 1.0)).right() * *half
            };
            (0..points.len()).for_each(|n| put(points[n] + side(n)));
            (0..points.len()).rev().for_each(|n| put(points[n] - side(n)));
        }
    }
    out
}

fn apart(a: V2, b: V2, c: V2, d: V2) -> f32 {
    let mut least = f32::MAX;
    for n in 0..=16 {
        let t = n as f32 / 16.0;
        least = least.min(near(a.lerp(b, t), c, d)).min(near(c.lerp(d, t), a, b));
    }
    least
}
fn near(p: V2, a: V2, b: V2) -> f32 {
    let way = b - a;
    let t = if way.len2() > 0.0 { ((p - a).dot(way) / way.len2()).clamp(0.0, 1.0) } else { 0.0 };
    p.dist(a + way * t)
}

thread_local! {
    /// Another number moves everybody a little at the start: another run of the same scene.
    pub static LUCK: std::cell::Cell<u32> =
        std::cell::Cell::new(std::env::var("WAYS_LUCK").ok().and_then(|text| text.parse().ok()).unwrap_or(0));
}
pub fn shaken(at: V2, by: f32) -> V2 {
    let luck = LUCK.get();
    if luck == 0 {
        return at;
    }
    let spin = (at.x * 12.9 + at.z * 78.2 + luck as f32 * 37.7).sin() * 43758.5;
    at + V2::from_angle(spin) * (by * (spin.abs() * 1.37).fract())
}

/// So many in rows round a point.
pub fn block(ways: &mut Ways, kind: &Kind, side: u8, count: usize, middle: V2, head: f32, gap: f32) -> Vec<Id> {
    let wide = (count as f32).sqrt().ceil() as usize;
    (0..count)
        .map(|n| {
            let (x, z) = ((n % wide) as f32 - (wide - 1) as f32 * 0.5, (n / wide) as f32 - (wide - 1) as f32 * 0.5);
            ways.join(kind.clone(), side, shaken(middle + v2(x * gap, z * gap).turned(head), gap * 0.2), head)
        })
        .collect()
}

pub fn wall(ways: &mut Ways, from: V2, to: V2, thick: f32) -> SolidId {
    let way = to - from;
    let half = v2(thick * 0.5, way.len() * 0.5);
    ways.ground.add(Shape::Box { half }, from.lerp(to, 0.5), way.angle())
}

/// One of the three maps of Example Game.
pub fn overhead(map: &overhead::Map) -> Ways {
    let mut ways = Ways::square(150.0);
    for (x, z, wide, long, turn) in map.solids {
        ways.ground.add(Shape::Box { half: v2(*wide, *long) }, v2(*x, *z), *turn);
    }
    if !map.river.is_empty() {
        let points = map.river.iter().map(|(x, z)| v2(*x, *z)).collect();
        ways.ground.lay(ICE, Shape::Line { points, half: 8.0 }, V2::ZERO, 0.0);
    }
    for (x, z, turn) in map.bridges {
        ways.ground.lay(BRIDGE, Shape::Box { half: v2(4.0, 9.0) }, v2(*x, *z), *turn);
    }
    ways
}
/// The kinds of that game.
pub fn battle_tank() -> Kind {
    Kind::tank(4.04, 9.98).speed(8.0).gain(3.5).brake(5.0).turn(1.7)
}
pub fn soldier() -> Kind {
    Kind::person().speed(3.0).gain(5.0).brake(7.0).turn(8.0)
}
pub fn carrier() -> Kind {
    Kind::tank(3.4, 7.6).speed(5.0).gain(2.8).brake(5.0).turn(1.8)
}

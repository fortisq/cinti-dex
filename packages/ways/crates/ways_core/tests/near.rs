//! The player clicks on a point and the vehicles go right there: how far from it they come to stand, one alone, four and eight of
//! them, on the three maps of Example Game, to every hotspot and to twenty other points. Sent in two ways: the package
//! chooses the places, or the game chooses them itself with `fits` and sends everybody for himself, as that one does.
//! The limits stand between what version 0.2.0 did and what is reached since: 11.0 and about 8.5 m for four, 25.5 and 17 in a fight.
//! WAYS_SAY=1 tells every leg.
mod common;
use common::overhead::*;
use common::*;
use ways_core::*;

/// Seconds a leg takes at most.
const LEG: f32 = 75.0;
/// The room round a tank as that game keeps it, as a radius.
const ROOM: f32 = 5.0;

#[derive(Default, Clone, Debug)]
struct Sum {
    /// Metres from the point, for every tank and leg; at points where nobody can stand those to the nearest free ground are
    /// taken off.
    far: Vec<f32>,
    /// The nearest one of each group.
    first: Vec<f32>,
    sent: usize,
    there: usize,
    /// Seconds a tank stood on its way, all together, and the longest one.
    stood: f32,
    worst: f32,
    took: f32,
    /// Of the seconds under way those within 12 metres of where it set off, and within 15 of its place.
    leaves: f32,
    parks: f32,
    /// Seconds in which two of them were nearer to each other than a hand, and how deep in each other.
    touched: f32,
    deep: f32,
    corner: f32,
    /// Still on the way at the end.
    lost: usize,
}
impl Sum {
    fn mean(&self) -> f32 {
        self.far.iter().sum::<f32>() / self.far.len().max(1) as f32
    }
    /// So many of a hundred came to stand within this.
    fn within(&self, metres: f32) -> f32 {
        self.far.iter().filter(|far| **far < metres).count() as f32 * 100.0 / self.far.len().max(1) as f32
    }
    fn say(&self, name: &str) {
        let mut far = self.far.clone();
        far.sort_by(f32::total_cmp);
        let first = self.first.iter().sum::<f32>() / self.first.len().max(1) as f32;
        println!(
            "NEAR {name:<26} there {:>3}/{:<3} | mean {:>4.1} m, middle {:>4.1}, 9 of 10 {:>4.1}, worst {:>4.1}, first {:>4.1} | within 12 m {:>3.0}, 32 m {:>3.0} of 100 | stood {:>4.1} s, longest {:>4.1}, way {:>4.1} s, leaving {:>4.1}, parking {:>4.1} | touched {:>5.1} s, {:.2} m deep, corner {:.2}",
            self.there, self.sent, self.mean(), far[far.len() / 2], far[far.len() * 9 / 10], far[far.len() - 1], first, self.within(12.0), self.within(32.0),
            self.stood / self.sent as f32, self.worst, self.took / self.sent as f32, self.leaves / self.sent as f32, self.parks / self.sent as f32, self.touched, self.deep, self.corner
        );
    }
    fn add(&mut self, other: &Sum) {
        self.far.extend(&other.far);
        self.first.extend(&other.first);
        (self.sent, self.there, self.lost) = (self.sent + other.sent, self.there + other.there, self.lost + other.lost);
        (self.leaves, self.parks) = (self.leaves + other.leaves, self.parks + other.parks);
        (self.stood, self.took, self.touched) = (self.stood + other.stood, self.took + other.took, self.touched + other.touched);
        (self.worst, self.deep, self.corner) = (self.worst.max(other.worst), self.deep.max(other.deep), self.corner.max(other.corner));
    }
}

/// A tank has room here in some direction, worked out without the package.
fn free_ground(ways: &Ways, at: V2) -> bool {
    let inside = at.x.abs() < 70.0 && at.z.abs() < 70.0;
    inside && (0..16).any(|turn| {
        let dir = V2::from_angle(turn as f32 * std::f32::consts::PI / 16.0);
        (-6..=6).all(|part| {
            let p = at + dir * (part as f32 * 0.5);
            ways.ground.gap(p).0 > 2.15 && ways.ground.surface(p) != ICE
        })
    })
}
/// Points round a point, nearer ones first: as that game looks for its places.
fn spiral(at: V2, far: f32) -> impl Iterator<Item = V2> {
    (0..5000).map(|n| (n, 0.9 * (n as f32).sqrt())).take_while(move |(_, out)| *out < far).map(move |(n, out)| at + V2::from_angle(n as f32 * 2.4) * out)
}

/// The three hotspots and twenty points anywhere on the map: also in houses and on the ice.
fn points(map: &Map) -> Vec<V2> {
    let mut chance = Chance::new(77);
    let mut out: Vec<V2> = map.goals.iter().map(|(x, z)| v2(*x, *z)).collect();
    out.extend((0..20).map(|_| v2(chance.range(-66.0, 66.0).round(), chance.range(-66.0, 66.0).round())));
    out
}

/// On a bridge or on the strip before it that game parks nobody.
fn blocks_bridge(map: &Map, at: V2) -> bool {
    map.bridges.iter().any(|(x, z, turn)| {
        let to = (at - v2(*x, *z)).turned(-turn);
        to.x.abs() < 6.0 && to.z.abs() < 18.0
    })
}

fn send(ways: &mut Ways, map: &Map, who: &[Id], to: V2, own: bool) {
    if !own {
        ways.send(who, to);
        return;
    }
    // The nearest one takes the middle.
    let mut order = who.to_vec();
    order.sort_by(|a, b| ways.at(*a).unwrap().dist(to).total_cmp(&ways.at(*b).unwrap().dist(to)));
    let kind = battle_tank();
    let mut taken: Vec<V2> = Vec::new();
    for id in order {
        let from = ways.at(id).unwrap();
        let spot = spiral(to, 32.0).find(|p| {
            p.x.abs() < 72.0 && p.z.abs() < 72.0 && taken.iter().all(|other| other.dist(*p) > ROOM * 2.0) && !blocks_bridge(map, *p) && ways.fits(&kind, *p) && ways.reaches(&kind, from, *p)
        });
        let Some(spot) = spot else { continue };
        taken.push(spot);
        ways.send(&[id], spot);
    }
}

/// Lets time go on until all of them are there, and writes down how they drive.
fn watch(run: &mut Run, who: &[Id], most: f32, sum: &mut Sum) {
    let mut still = vec![0.0f32; who.len()];
    let begun: Vec<V2> = who.iter().map(|id| run.ways.at(*id).unwrap()).collect();
    let until = run.clock() + most;
    while run.clock() < until && who.iter().any(|id| busy(&run.ways, *id)) {
        run.frame();
        let ways = &run.ways;
        for (n, id) in who.iter().enumerate().filter(|(_, id)| busy(ways, **id)) {
            sum.took += FRAME;
            let at = ways.at(*id).unwrap();
            if at.dist(begun[n]) < 12.0 {
                sum.leaves += FRAME;
            } else if ways.goal(*id).is_some_and(|goal| goal.dist(at) < 15.0) {
                sum.parks += FRAME;
            }
            let slow = ways.velocity(*id).len() < 0.15 && ways.motion(*id).1.abs() < 0.1;
            still[n] = if slow { still[n] + FRAME } else { 0.0 };
            // The moment in which its way is searched is no standing.
            if still[n] > 0.25 {
                sum.stood += FRAME;
            }
            sum.worst = sum.worst.max(still[n]);
        }
        let hulls: Vec<[V2; 4]> = who.iter().map(|id| corners(ways, *id)).collect();
        for (n, id) in who.iter().enumerate() {
            sum.corner = sum.corner.max(corner_in(ways, *id));
            for other in n + 1..who.len() {
                if ways.at(*id).unwrap().dist(ways.at(who[other]).unwrap()) > 11.0 {
                    continue;
                }
                let deep = overlap(&hulls[n], &hulls[other]);
                sum.deep = sum.deep.max(deep);
                if (busy(ways, *id) || busy(ways, who[other])) && gap(&hulls[n], &hulls[other]) < 0.1 {
                    sum.touched += FRAME;
                }
            }
        }
    }
}

fn play(map: &Map, count: usize, own: bool) -> Sum {
    let mut ways = overhead(map);
    let kind = battle_tank();
    let mut taken: Vec<(V2, f32)> = Vec::new();
    let mut who: Vec<Id> = Vec::new();
    for n in 0..count {
        let (x, z) = map.tanks[n % map.tanks.len()];
        let at = ways.place(&kind, v2(x, z), v2(x, z), &taken).unwrap();
        taken.push((at, 5.0));
        who.push(ways.join(kind.clone(), 1, shaken(at, 0.4), 0.0));
    }
    let mut sum = Sum::default();
    let name = format!("{} {count}{}", map.name, if own { " own places" } else { "" });
    let mut run = Run::new(&format!("near {name}"), ways);
    run.pass(0.5);
    for (leg, to) in points(map).into_iter().enumerate() {
        let off = spiral(to, 60.0).find(|p| free_ground(&run.ways, *p)).map_or(0.0, |p| p.dist(to));
        send(&mut run.ways, map, &who, to, own);
        let before = sum.clone();
        let begun = run.clock();
        watch(&mut run, &who, LEG, &mut sum);
        let ways = &run.ways;
        let far: Vec<f32> = who.iter().map(|id| (ways.at(*id).unwrap().dist(to) - off).max(0.0)).collect();
        if std::env::var("WAYS_SAY").is_ok() {
            println!("   {name} leg {leg} at {begun:.0} s to {:.0},{:.0} (off {off:.0}), stood {:.0}, leaving {:.0}, parking {:.0}, touched {:.0}: {:?}", to.x, to.z, sum.stood - before.stood, sum.leaves - before.leaves, sum.parks - before.parks, sum.touched - before.touched, far.iter().map(|far| far.round()).collect::<Vec<_>>());
            for id in who.iter().filter(|id| busy(ways, **id)) {
                println!("      not there: {id:?} {}", ways.explain(*id));
            }
        }
        sum.sent += who.len();
        sum.there += who.iter().filter(|id| !busy(ways, **id)).count();
        sum.first.push(far.iter().copied().fold(f32::MAX, f32::min));
        sum.far.extend(far);
    }
    if std::env::var("WAYS_FILM").is_ok() {
        run.done();
    }
    sum
}

/// Metres between two outlines, 0 when they are in each other.
fn gap(a: &[V2; 4], b: &[V2; 4]) -> f32 {
    if overlap(a, b) > 0.0 {
        return 0.0;
    }
    let near = |p: V2, one: V2, two: V2| {
        let way = two - one;
        p.dist(one + way * ((p - one).dot(way) / way.len2().max(1e-6)).clamp(0.0, 1.0))
    };
    let mut least = f32::MAX;
    for n in 0..4 {
        for m in 0..4 {
            least = least.min(near(a[n], b[m], b[(m + 1) % 4])).min(near(b[n], a[m], a[(m + 1) % 4]));
        }
    }
    least
}

/// So many tanks on all three maps.
fn maps(count: usize, own: bool) -> Sum {
    let mut all = Sum::default();
    for map in [&CITY, &RIVER, &AIRFIELD] {
        let sum = play(map, count, own);
        sum.say(&format!("{} {count}{}", map.name, if own { " own places" } else { "" }));
        all.add(&sum);
    }
    all.say(&format!("all {count}{}", if own { " own places" } else { "" }));
    all
}

#[test]
fn one_goes_right_to_the_point() {
    let sum = maps(1, false);
    assert_eq!(sum.there, sum.sent, "somebody is still on the way");
    assert!(sum.mean() < 2.3 && sum.within(12.0) == 100.0, "{} m from the point", sum.mean());
    assert!(sum.touched == 0.0 && sum.corner < 0.12);
}
#[test]
fn four_stand_side_by_side_at_the_point() {
    let sum = maps(4, false);
    assert!(sum.there * 100 >= sum.sent * 91, "only {} of {} were there in time", sum.there, sum.sent);
    assert!(sum.mean() < 9.8 && sum.within(12.0) > 77.0 && sum.within(32.0) > 96.0, "{} m from the point", sum.mean());
    assert!(sum.stood < sum.sent as f32 * 5.0, "stood {} s", sum.stood / sum.sent as f32);
    assert!(sum.deep < 0.12 && sum.corner < 0.12);
}
#[test]
fn eight_stand_round_the_point() {
    let sum = maps(8, false);
    assert!(sum.mean() < 16.8 && sum.within(12.0) > 36.0 && sum.within(32.0) > 91.0, "{} m from the point", sum.mean());
    assert!(sum.deep < 0.12 && sum.corner < 0.12);
}
#[test]
fn a_game_that_chooses_the_places_itself() {
    let one = maps(1, true);
    assert_eq!(one.there, one.sent, "somebody is still on the way");
    assert!(one.mean() < 2.3 && one.within(12.0) == 100.0, "{} m from the point", one.mean());
    let four = maps(4, true);
    assert!(four.there * 100 >= four.sent * 92, "only {} of {} were there in time", four.there, four.sent);
    assert!(four.mean() < 10.2 && four.within(12.0) > 77.0 && four.within(32.0) > 96.0, "{} m from the point", four.mean());
    assert!(four.stood < four.sent as f32 * 4.0, "stood {} s", four.stood / four.sent as f32);
}

/// Tanks that stand close together, side by side and behind each other, are sent off: nobody drives into anybody, and it does not
/// take for ever.
fn leaving(name: &str, walls: bool, head: f32, to: V2) -> Sum {
    let mut all = Sum::default();
    for luck in 0..3 {
        LUCK.set(luck);
        let mut ways = Ways::square(200.0);
        if walls {
            // A street of 13 metres between two rows of houses.
            for side in [-1.0, 1.0] {
                for part in 0..4 {
                    ways.ground.add(Shape::Box { half: v2(6.0, 9.5) }, v2(side * 12.5, -30.0 + 20.0 * part as f32), 0.0);
                }
            }
        }
        let kind = battle_tank();
        let mut who = Vec::new();
        for n in 0..4 {
            let at = v2((n % 2) as f32 * 5.4 - 2.7, (n / 2) as f32 * 11.4 - 5.7);
            who.push(ways.join(kind.clone(), 1, shaken(at, 0.12), head));
        }
        let mut run = Run::new(name, ways);
        run.pass(0.5);
        run.ways.send(&who, to);
        let mut sum = Sum::default();
        watch(&mut run, &who, 90.0, &mut sum);
        sum.far = who.iter().map(|id| run.ways.at(*id).unwrap().dist(to)).collect();
        (sum.sent, sum.there) = (4, who.iter().filter(|id| !busy(&run.ways, **id)).count());
        sum.first.push(sum.far.iter().copied().fold(f32::MAX, f32::min));
        if std::env::var("WAYS_FILM").is_ok() && luck == 0 {
            run.done();
        }
        all.add(&sum);
    }
    LUCK.set(0);
    all.say(name);
    all
}
#[test]
fn who_stands_close_together_leaves_one_after_the_other() {
    let half = std::f32::consts::FRAC_PI_2;
    let mut all = Sum::default();
    for sum in [
        leaving("start street ahead", true, 0.0, v2(0.0, 75.0)),
        leaving("start street back", true, 0.0, v2(0.0, -75.0)),
        leaving("start field ahead", false, 0.0, v2(10.0, 75.0)),
        leaving("start field aside", false, 0.0, v2(75.0, 5.0)),
        leaving("start field other side", false, 0.0, v2(-75.0, 15.0)),
        leaving("start field back", false, 0.0, v2(-5.0, -75.0)),
        leaving("start across the street", true, half, v2(0.0, 75.0)),
    ] {
        assert_eq!(sum.there, sum.sent, "somebody does not get away");
        all.add(&sum);
    }
    // With 0.2.0 it was 139 seconds in all.
    assert!(all.touched < 125.0 && all.deep < 0.12, "they touched each other for {} s", all.touched);
}
/// Between two walls a tank can stand in one direction only: that is a place, it drives in, and it gets out again.
#[test]
fn a_lane_between_two_walls_is_a_place() {
    let mut ways = Ways::square(100.0);
    wall(&mut ways, v2(-2.9, -8.0), v2(-2.9, 8.0), 0.6);
    wall(&mut ways, v2(2.9, -8.0), v2(2.9, 8.0), 0.6);
    let kind = battle_tank();
    assert!(ways.fits(&kind, V2::ZERO), "there is room in one direction");
    assert!(!ways.fits(&kind, v2(1.2, 0.0)), "this near to the wall there is none");
    let from = v2(-30.0, 3.0);
    assert!(ways.reaches(&kind, from, V2::ZERO));
    let place = ways.place(&kind, V2::ZERO, from, &[]).unwrap();
    assert!(place.len() < 0.6, "{place:?}");
    let tank = ways.join(kind, 1, from, 0.0);
    let mut run = Run::new("a lane", ways);
    run.ways.send(&[tank], V2::ZERO);
    run.go(40.0);
    let (at, head) = (run.ways.at(tank).unwrap(), run.ways.head(tank).unwrap());
    assert!(!busy(&run.ways, tank) && at.len() < 1.0, "it stands at {at:?}");
    assert!(V2::from_angle(head).x.abs() < 0.1, "it stands across: {head}");
    run.ways.send(&[tank], from);
    run.go(40.0);
    assert!(run.ways.at(tank).unwrap().dist(from) < 1.0, "it does not come out");
}

/// Somebody has parked right at the point: the next one takes the place beside him and does not queue for that one.
#[test]
fn whoever_finds_the_place_taken_takes_the_one_beside_it() {
    let mut ways = Ways::square(100.0);
    let kind = battle_tank();
    let parked = ways.join(kind.clone(), 1, V2::ZERO, 0.0);
    let tank = ways.join(kind, 1, v2(0.0, -40.0), 0.0);
    ways.send(&[tank], V2::ZERO);
    let mut run = Run::new("taken", ways);
    run.go(30.0);
    let far = run.ways.at(tank).unwrap().len();
    assert!(!busy(&run.ways, tank) && (4.0..14.0).contains(&far), "{far} m from the point: {}", run.ways.explain(tank));
    assert!(run.ways.at(parked).unwrap().len() < 6.0, "the parked one was sent away");
}

/// A fight as in the drone game: four tanks, three squads and their three carriers go together from hotspot to hotspot, stop now
/// and then to shoot, and find the enemy there, on foot and in tanks that become wrecks. The game chooses the places of the tanks.
fn fight(map: &Map, sum: &mut Sum) {
    for tour in 0..3 {
        let mut ways = overhead(map);
        let mut chance = Chance::new(9 + tour as u64 + LUCK.get() as u64 * 31);
        let foes: Vec<(Id, bool)> = map
            .foe_tanks
            .iter()
            .map(|at| (*at, true))
            .chain(map.foe_squads.iter().map(|at| (*at, false)))
            .flat_map(|((x, z), tank)| {
                let kind = if tank { battle_tank() } else { soldier() };
                let at = ways.place(&kind, v2(x, z), v2(x, z), &[]).unwrap_or(v2(x, z));
                block(&mut ways, &kind, 2, if tank { 1 } else { 5 }, at, chance.range(-3.0, 3.0), 1.6).into_iter().map(move |id| (id, tank)).collect::<Vec<_>>()
            })
            .collect();
        let tanks: Vec<Id> = map.tanks.iter().map(|(x, z)| ways.join(battle_tank(), 1, shaken(v2(*x, *z), 0.3), 0.0)).collect();
        let squads: Vec<Vec<Id>> = map.squads.iter().map(|(x, z)| block(&mut ways, &soldier(), 1, 7, v2(*x, *z), 0.0, 1.4)).collect();
        let carriers: Vec<Id> = map.carriers.iter().map(|(x, z)| ways.join(carrier(), 1, shaken(v2(*x, *z), 0.3), 0.0)).collect();
        // Foes alive, and wrecks: where, and seconds until one of the enemy's tanks is hit.
        let mut alive = foes;
        let mut wrecks: Vec<V2> = Vec::new();
        let mut run = Run::new("fight", ways);
        run.pass(1.0);
        for goal in [tour, (tour + 1) % 3] {
            let to = v2(map.goals[goal].0, map.goals[goal].1);
            // As that game does it: the nearest tank first, ten metres between two middles, not into a wreck, nobody at a bridge. The
            // carriers stop twelve metres before the point, let their people out and drive off to the side.
            let (tank, small) = (battle_tank(), carrier());
            let mut order = tanks.clone();
            order.sort_by(|a, b| run.ways.at(*a).unwrap().dist(to).total_cmp(&run.ways.at(*b).unwrap().dist(to)));
            let mut taken = wrecks.clone();
            for (id, kind) in order.iter().map(|id| (*id, &tank)).chain(carriers.iter().map(|id| (*id, &small))) {
                let ways = &mut run.ways;
                let near = if tanks.contains(&id) { to } else { to + (ways.at(id).unwrap() - to).norm_or(v2(0.0, 1.0)) * 12.0 };
                let spot = spiral(near, if tanks.contains(&id) { 32.0 } else { 24.0 }).find(|p| p.x.abs() < 72.0 && p.z.abs() < 72.0 && taken.iter().all(|other| other.dist(*p) > ROOM * 2.0) && !blocks_bridge(map, *p) && ways.fits(kind, *p));
                if let Some(spot) = spot {
                    taken.push(spot);
                    ways.send(&[id], spot);
                }
            }
            for squad in &squads {
                run.ways.send(squad, to + v2(chance.range(-6.0, 6.0), chance.range(-6.0, 6.0)));
            }
            let mut pause: Vec<(f32, f32)> = tanks.iter().map(|_| (chance.range(4.0, 14.0), 0.0)).collect();
            let mut unloads: Vec<f32> = carriers.iter().map(|_| 8.0).collect();
            let mut hit = 5.0;
            let (mut still, mut calm) = (vec![0.0f32; tanks.len()], 0.0);
            let until = run.clock() + 130.0;
            while run.clock() < until && calm < 3.0 {
                run.frame();
                let all = tanks.iter().chain(&carriers).chain(squads.iter().flatten());
                calm = if all.clone().any(|id| busy(&run.ways, *id)) { 0.0 } else { calm + FRAME };
                // They stop to shoot, now and then.
                for (id, pause) in tanks.iter().zip(&mut pause) {
                    pause.0 -= FRAME;
                    if pause.0 < 0.0 {
                        pause.1 = if pause.1 > 0.0 { 0.0 } else { 1.0 };
                        pause.0 = if pause.1 > 0.0 { chance.range(1.5, 3.5) } else { chance.range(8.0, 20.0) };
                        run.ways.pace(*id, (pause.1 > 0.0).then_some(0.0));
                    }
                }
                for (id, rest) in carriers.iter().zip(&mut unloads) {
                    if *rest <= 0.0 || busy(&run.ways, *id) {
                        continue;
                    }
                    *rest -= FRAME;
                    if *rest <= 0.0 {
                        let ways = &mut run.ways;
                        let away = to + (ways.at(*id).unwrap() - to).norm_or(v2(0.0, 1.0)) * 30.0;
                        let near: Vec<V2> = tanks.iter().chain(&carriers).filter(|other| *other != id).map(|other| ways.goal(*other).or(ways.at(*other)).unwrap()).collect();
                        let spot = spiral(away, 24.0).find(|p| p.x.abs() < 72.0 && p.z.abs() < 72.0 && near.iter().all(|other| other.dist(*p) > ROOM * 2.0) && !blocks_bridge(map, *p) && ways.fits(&small, *p));
                        if let Some(spot) = spot {
                            ways.send(&[*id], spot);
                        }
                    }
                }
                // Who comes near to one of the enemy's gets him after a while.
                hit -= FRAME;
                if hit < 0.0 {
                    hit = 3.0;
                    let near = alive.iter().position(|(foe, _)| {
                        let at = run.ways.at(*foe).unwrap();
                        tanks.iter().any(|id| run.ways.at(*id).unwrap().dist(at) < 34.0)
                    });
                    if let Some(near) = near {
                        let (foe, tank) = alive.remove(near);
                        let (at, head) = (run.ways.at(foe).unwrap(), run.ways.head(foe).unwrap());
                        run.ways.leave(foe);
                        if tank {
                            run.ways.ground.add(Shape::Box { half: v2(1.62, 3.99) }, at, head);
                            wrecks.push(at);
                        }
                    }
                }
                for (n, id) in tanks.iter().enumerate().filter(|(n, id)| busy(&run.ways, **id) && pause[*n].1 <= 0.0) {
                    sum.took += FRAME;
                    let slow = run.ways.velocity(*id).len() < 0.2;
                    still[n] = if slow { still[n] + FRAME } else { 0.0 };
                    sum.stood += if slow { FRAME } else { 0.0 };
                    sum.worst = sum.worst.max(still[n]);
                }
            }
            let ways = &run.ways;
            let far: Vec<f32> = tanks.iter().map(|id| ways.at(*id).unwrap().dist(to)).collect();
            if std::env::var("WAYS_SAY").is_ok() {
                println!("   fight {} tour {tour} to {goal} {:.0} s: {:?}", map.name, run.clock() - until + 130.0, far.iter().map(|far| far.round()).collect::<Vec<_>>());
                for id in tanks.iter().chain(&carriers) {
                    let (at, post) = (ways.at(*id).unwrap(), ways.goal(*id).unwrap_or_default());
                    println!("      {:.0} m from the point, {:.0} from its place, the place {:.0}: {}", at.dist(to), at.dist(post), post.dist(to), ways.explain(*id));
                }
            }
            sum.sent += tanks.len();
            sum.there += tanks.iter().zip(&far).filter(|(id, far)| !busy(ways, **id) && **far < 32.0).count();
            sum.lost += tanks.iter().filter(|id| busy(ways, **id)).count();
            sum.first.push(far.iter().copied().fold(f32::MAX, f32::min));
            sum.far.extend(far);
            tanks.iter().for_each(|id| run.ways.pace(*id, None));
        }
        if std::env::var("WAYS_FILM").is_ok() {
            run.done();
        }
    }
}
#[test]
fn a_fight_like_that_of_the_game() {
    let mut all = Sum::default();
    for map in [&CITY, &RIVER, &AIRFIELD] {
        let mut sum = Sum::default();
        // Two starts for each map were too few: how many hold there in the end went from 82 to 94 of 100 by chance alone.
        let sums: Vec<Sum> = std::thread::scope(|scope| {
            let play = |luck: u32| {
                LUCK.set(luck);
                let mut sum = Sum::default();
                fight(map, &mut sum);
                sum
            };
            let all: Vec<_> = (0..8).map(|luck| scope.spawn(move || play(luck))).collect();
            all.into_iter().map(|one| one.join().unwrap()).collect()
        });
        sums.iter().for_each(|one| sum.add(one));
        sum.say(&format!("fight {} (on the way {})", map.name, sum.lost));
        all.add(&sum);
    }
    all.say(&format!("fight all (on the way {})", all.lost));
    assert!(all.there * 100 >= all.sent * 84, "only {} of {} hold there", all.there, all.sent);
    assert!(all.mean() < 19.0 && all.within(32.0) > 91.0, "{} m from the point", all.mean());
}

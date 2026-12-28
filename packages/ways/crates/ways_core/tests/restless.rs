//! A game that does not leave the ways in peace: it stops its people to let them shoot, sends them on again, and has a patience
//! of its own after which it sends the same order once more. That must not take longer than one good order each.
mod common;
use common::orders::*;
use common::overhead::*;
use common::*;
use ways_core::*;

#[derive(Clone, Copy, PartialEq, Debug)]
enum Game {
    /// One order for each goal; whoever is to stand for a moment is slowed down to nothing.
    Calm,
    /// `stop` for each pause and the order again after it.
    Stops,
    /// That, and the order again whenever somebody has come no metre nearer for three seconds.
    Hasty,
}

struct One {
    id: Id,
    goal: V2,
    tank: bool,
    /// Seconds until the next pause, and until this one ends.
    next: f32,
    pause: f32,
    best: f32,
    vain: f32,
    there: bool,
    anchor: V2,
    still: f32,
    longest: f32,
    stood: f32,
    end: f32,
}

#[derive(Default, Debug)]
struct Sum {
    sent: usize,
    there: usize,
    /// Vehicles: seconds all together stood about the same place after the first six, how many stood longer than ten, and seconds
    /// until the last one of a run was there.
    stood: f32,
    long: usize,
    last: f32,
}

fn fight(map: &Map, game: Game, seconds: f32) -> Sum {
    let mut ways = overhead(map);
    let mut chance = Chance::new(11);
    let mut all: Vec<One> = Vec::new();
    for (who, (x, z)) in armies(map) {
        let foe = matches!(who, Who::FoeTank(_) | Who::FoeSquad(_));
        let (kind, count, gap) = match who {
            Who::Tank(_) | Who::FoeTank(_) => (battle_tank(), 1, 1.0),
            Who::Carrier(_) => (carrier(), 1, 1.0),
            _ => (soldier(), SQUAD, 1.4),
        };
        let ids = block(&mut ways, &kind, if foe { 2 } else { 1 }, count, v2(x, z), 0.0, gap);
        let goal = match who {
            Who::Tank(n) | Who::Squad(n) | Who::Carrier(n) => map.goals[n % 3],
            Who::FoeTank(n) => map.goals[(n + 1) % 3],
            Who::FoeSquad(n) => map.goals[n % 3],
        };
        for id in ids {
            let at = ways.at(id).unwrap();
            all.push(One {
                id, goal: v2(goal.0, goal.1), tank: !kind.walks, next: chance.range(2.0, 9.0), pause: 0.0, best: f32::MAX, vain: 0.0,
                there: false, anchor: at, still: 0.0, longest: 0.0, stood: 0.0, end: seconds,
            });
        }
    }
    (0..60).for_each(|_| ways.step(FRAME));
    for one in &mut all {
        ways.send(&[one.id], one.goal);
    }
    let mut clock = 0.0;
    while clock < seconds {
        clock += FRAME;
        for one in all.iter_mut().filter(|one| !one.there) {
            if one.pause > 0.0 {
                one.pause -= FRAME;
                if one.pause <= 0.0 {
                    if game == Game::Calm {
                        ways.pace(one.id, None);
                    } else {
                        ways.send(&[one.id], one.goal);
                    }
                    (one.best, one.vain) = (f32::MAX, 0.0);
                }
                continue;
            }
            one.next -= FRAME;
            if one.next < 0.0 && clock < 60.0 {
                (one.next, one.pause) = (chance.range(5.0, 11.0), chance.range(1.5, 3.6));
                if game == Game::Calm {
                    ways.pace(one.id, Some(0.0));
                } else {
                    ways.stop(&[one.id]);
                }
                continue;
            }
            let rest = ways.rest(one.id);
            if game == Game::Hasty {
                if rest > 0.0 && (rest < one.best - 1.0 || rest > one.best + 4.0) {
                    (one.best, one.vain) = (rest, 0.0);
                } else {
                    one.vain += FRAME;
                    if one.vain >= 3.0 {
                        one.vain = 0.0;
                        ways.send(&[one.id], one.goal);
                    }
                }
            }
        }
        ways.step(FRAME);
        for news in ways.take_news() {
            if let News::Arrived(id) = news {
                if let Some(one) = all.iter_mut().find(|one| one.id == id) {
                    (one.there, one.end) = (true, clock);
                }
            }
        }
        for one in all.iter_mut().filter(|one| one.tank && !one.there) {
            let at = ways.at(one.id).unwrap();
            if at.dist(one.anchor) > 1.5 {
                (one.anchor, one.still) = (at, 0.0);
            } else if one.pause <= 0.0 {
                one.still += FRAME;
                one.longest = one.longest.max(one.still);
                one.stood += if one.still > 6.0 { FRAME } else { 0.0 };
            }
        }
        if all.iter().all(|one| one.there) {
            break;
        }
    }
    let tanks: Vec<&One> = all.iter().filter(|one| one.tank).collect();
    let sum = Sum {
        sent: all.len(),
        there: all.iter().filter(|one| one.there).count(),
        stood: tanks.iter().map(|one| one.stood).sum(),
        long: tanks.iter().filter(|one| one.longest > 10.0).count(),
        last: all.iter().map(|one| one.end).fold(0.0, f32::max),
    };
    println!("{:<18} {:<8} {sum:?}", map.name, format!("{game:?}"));
    sum
}

/// The three games one after the other, over all maps and some starts.
fn check(game: Game) {
    let mut whole = Sum::default();
    for map in [&CITY, &RIVER, &AIRFIELD] {
        for start in 0..6 {
            LUCK.set(start);
            let one = fight(map, game, 240.0);
            whole = Sum {
                sent: whole.sent + one.sent, there: whole.there + one.there, stood: whole.stood + one.stood, long: whole.long + one.long,
                last: whole.last + one.last,
            };
        }
    }
    println!("{game:?}: {whole:?}");
    assert!(whole.there * 1000 >= whole.sent * 994, "{game:?}: {} of {} there", whole.there, whole.sent);
    assert!(whole.stood < 420.0 && whole.long <= 20, "{game:?}: stood {} s, {} longer than ten", whole.stood, whole.long);
}

/// A pause in which somebody is slowed down to nothing kept every narrow street he was going to closed for all others: 976 s, 47
/// vehicles longer than ten.
#[test]
fn slowed_down_to_nothing_for_a_pause() {
    check(Game::Calm);
}
#[test]
fn stopped_and_sent_on() {
    check(Game::Stops);
}
#[test]
fn sent_again_and_again() {
    check(Game::Hasty);
}

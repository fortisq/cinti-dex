//! Once in a frame: takes in what is new, carries out the orders, lets time go on, moves the entities.
use crate::orders::*;
use crate::parts::*;
use bevy::ecs::lifecycle::RemovedComponents;
use bevy::prelude::*;
use bevy::transform::helper::TransformHelper;
use std::collections::{HashMap, HashSet};
use ways_core::{wrap, News, State as Doing};

/// An order for somebody who is not there is kept for so many frames.
const KEEP: u8 = 3;

type NewSolids<'w, 's> = Query<
    'w,
    's,
    (Entity, &'static Solid, Has<Mover>),
    Or<(Changed<Solid>, Changed<Transform>, Changed<GlobalTransform>, Changed<Mover>)>,
>;

/// The angle about y in which the front (+z) of something points.
fn yaw(turn: Quat) -> f32 {
    let front = turn * Vec3::Z;
    if front.x.abs() + front.z.abs() < 1e-4 { 0.0 } else { front.x.atan2(front.z) }
}

pub(crate) fn take_solids(
    time: Res<Time>,
    mut ways: ResMut<Ways>,
    new: NewSolids,
    all: Query<(Entity, &Solid, Has<Mover>)>,
    places: TransformHelper,
    mut gone: RemovedComponents<Solid>,
) {
    let ways = &mut *ways;
    let now = time.elapsed_secs();
    for who in gone.read() {
        if all.contains(who) {
            continue;
        }
        if let Some(lies) = ways.solids.remove(&who) {
            ways.core.ground.remove(lies.id);
        }
    }
    let late = std::mem::take(&mut ways.late);
    let mut take = |who: Entity, solid: &Solid, moves: bool| {
        if moves {
            // Whoever moves is no obstacle: the others know it anyway.
            if let Some(lies) = ways.solids.remove(&who) {
                ways.core.ground.remove(lies.id);
            }
            return;
        }
        let Ok(place) = places.compute_global_transform(who) else { return };
        let (scale, turn, at) = place.to_scale_rotation_translation();
        if !at.is_finite() || !scale.is_finite() {
            return;
        }
        let (shape, at, turn) = (solid.scaled(scale), flat(at), yaw(turn));
        if let Some(lies) = ways.solids.get(&who) {
            // What only trembles does not make the ground new.
            if lies.at.dist(at) < 0.1 && wrap(lies.turn - turn).abs() < 0.03 && lies.shape == shape {
                return;
            }
            // Neither does a gate that slides, in every frame: a few times a second is enough.
            if now - lies.since < 0.25 && lies.at.dist(at) < 1.0 {
                ways.late.push(who);
                return;
            }
            ways.core.ground.remove(lies.id);
        }
        let id = ways.core.ground.add(shape.clone(), at, turn);
        ways.solids.insert(who, Lies { id, shape, at, turn, since: now });
    };
    if ways.again {
        ways.again = false;
        all.iter().for_each(|(who, solid, moves)| take(who, solid, moves));
    } else {
        all.iter_many(late).flatten().for_each(|(who, solid, moves)| take(who, solid, moves));
        new.iter().for_each(|(who, solid, moves)| take(who, solid, moves));
    }
}

pub(crate) fn go(
    time: Res<Time>,
    mut ways: ResMut<Ways>,
    mut movers: Query<(Entity, &mut Transform, &mut Mover, Option<&ChildOf>)>,
    mut news: MessageWriter<WaysNews>,
) {
    let ways = &mut *ways;
    ways.turn = ways.turn.wrapping_add(1);
    let turn = ways.turn;
    for (who, place, mover, parent) in &movers {
        // Whoever rides on something else is not on the ground.
        if !mover.active || parent.is_some() || !place.translation.is_finite() {
            continue;
        }
        let (at, head) = (flat(place.translation), yaw(place.rotation));
        if let Some(known) = ways.who.get_mut(&who) {
            if known.kind == mover.kind && known.side == mover.side {
                known.seen = turn;
                ways.core.pace(known.id, mover.pace);
                ways.core.fear(known.id, mover.fears);
                ways.core.by_hand(known.id, mover.by_hand);
                // The game has put it somewhere else, or turned it.
                if known.at.dist(at) > 0.001 || wrap(known.head - head).abs() > 0.002 {
                    ways.core.put(known.id, at, head);
                    known.sent = None;
                }
                continue;
            }
            // It is something else now: the old one goes, the new one takes over its goal.
            let (old, goal) = (known.id, ways.core.goal(known.id).filter(|_| ways.core.under_way(known.id)));
            ways.names.remove(&old);
            ways.core.leave(old);
            if let Some(goal) = goal {
                let order = Order::Go { who: vec![who], to: goal, face: None, together: false };
                ways.orders.insert(0, (order, 0));
            }
        }
        let id = ways.core.join(mover.kind.clone(), mover.side, at, head);
        ways.core.pace(id, mover.pace);
        ways.core.fear(id, mover.fears);
        ways.core.by_hand(id, mover.by_hand);
        ways.names.insert(id, who);
        ways.who.insert(who, Known { id, kind: mover.kind.clone(), side: mover.side, at, head, seen: turn, sent: None });
    }
    // Despawned, without a Mover, not active, or on board of something. In a fixed order, so that everything
    // comes out the same every time.
    let mut left: Vec<_> = ways.who.iter().filter(|(_, known)| known.seen != turn).map(|(who, known)| (known.id, *who)).collect();
    left.sort_unstable_by_key(|(id, _)| *id);
    for (id, who) in left {
        ways.names.remove(&id);
        ways.who.remove(&who);
        ways.core.leave(id);
    }
    ways.count.movers = ways.count.movers.max(ways.who.len());
    carry_out(ways);
    if !ways.paused {
        ways.core.step(time.delta_secs());
        ways.clock += time.delta_secs();
    }
    for one in ways.core.take_news() {
        let name = |id| ways.names.get(&id).copied();
        match one {
            News::Arrived(_) => ways.count.arrived += 1,
            News::Stuck(..) => ways.count.stuck += 1,
            News::Free(_) => {}
        }
        let told = match one {
            News::Arrived(id) => name(id).map(WaysNews::Arrived),
            News::Stuck(id, reason) => name(id).map(|who| WaysNews::Stuck(who, reason)),
            News::Free(id) => name(id).map(WaysNews::Free),
        };
        if let Some(told) = told {
            news.write(told);
        }
    }
    for (who, mut place, mut mover, _) in &mut movers {
        let Some(known) = ways.who.get_mut(&who) else {
            // It does nothing by itself; only what differs is written.
            if mover.doing != Doing::Idle || mover.speed != 0.0 {
                let mover = &mut *mover;
                (mover.doing, mover.speed, mover.turning) = (Doing::Idle, 0.0, 0.0);
                (mover.velocity, mover.rest, mover.goal) = (Vec3::ZERO, 0.0, None);
            }
            continue;
        };
        let (Some(at), Some(head)) = (ways.core.at(known.id), ways.core.head(known.id)) else { continue };
        if at.dist(known.at) > 0.0 {
            (place.translation.x, place.translation.z) = (at.x, at.z);
        }
        if head != known.head {
            place.rotation = Quat::from_rotation_y(head);
        }
        (known.at, known.head) = (at, head);
        if let Some(height) = ways.height {
            let y = height(at.x, at.z);
            if y != place.translation.y {
                place.translation.y = y;
            }
        }
        let (speed, turning) = ways.core.motion(known.id);
        let velocity = ways.core.velocity(known.id);
        let mover = &mut *mover;
        mover.doing = ways.core.state(known.id).unwrap_or(Doing::Idle);
        (mover.speed, mover.turning) = (speed, turning);
        mover.velocity = Vec3::new(velocity.x, 0.0, velocity.z);
        mover.rest = ways.core.rest(known.id);
        mover.goal = ways.core.goal(known.id).filter(|_| ways.core.under_way(known.id)).map(|p| Vec3::new(p.x, 0.0, p.z));
    }
}

/// In a test only, every two seconds when something is new: one line of the log that says how much the game does with the ways.
/// DEX reads it there: whether a game uses what it took from the shelf is counted and not believed.
pub(crate) fn tell(ways: Res<Ways>, mut told: Local<Option<Count>>, mut next: Local<f32>, time: Res<Time<Real>>) {
    let now = time.elapsed_secs();
    let count = ways.counted();
    if now >= *next && *told != Some(count) {
        (*told, *next) = (Some(count), now + 2.0);
        let Count { movers, sent, arrived, stuck, asked } = count;
        info!("DEX_USED ways movers={movers} sent={sent} arrived={arrived} stuck={stuck} asked={asked}");
    }
}

/// Milliseconds of work that orders may make in a frame, roughly; the rest waits for the next frames.
const MOST: f32 = 1.5;

/// Orders in the order in which they were given, but what a newer one replaces falls out, and many who are sent to the same
/// place one by one go there as a group.
fn tidy(orders: Vec<(Order, u8)>, side: impl Fn(&Entity) -> Option<u8>) -> Vec<(Order, u8)> {
    let mut out: Vec<(Order, u8)> = Vec::with_capacity(orders.len());
    // Where the last order for somebody lies.
    let mut last: HashMap<Entity, usize> = HashMap::new();
    for (order, age) in orders {
        let who = order.who();
        // One before it that is only for the same ones: this one takes its place, so that who is sent anew in every frame
        // has a turn too.
        let place = who.first().and_then(|one| last.get(one)).copied().filter(|place| out[*place].0.who() == who);
        if let Some(place) = place.filter(|place| who.iter().all(|one| last.get(one) == Some(place))) {
            out[place] = (order, age.min(out[place].1));
            continue;
        }
        if let (Order::Go { who, to, face, together: false }, Some((Order::Go { who: many, to: there, face: look, together: false }, _))) =
            (&order, out.last_mut())
        {
            let friends = many.first().and_then(&side).is_some_and(|first| who.iter().all(|one| side(one) == Some(first)));
            if friends && to == there && face == look && who.iter().all(|one| !last.contains_key(one)) {
                many.extend(who);
                let place = out.len() - 1;
                last.extend(who.iter().map(|one| (*one, place)));
                continue;
            }
        }
        last.extend(who.iter().map(|one| (*one, out.len())));
        out.push((order, age));
    }
    out
}

fn carry_out(ways: &mut Ways) {
    let mut later = Vec::new();
    // Whoever has an order that waits: the newer ones for him wait behind it.
    let mut held: HashSet<Entity> = HashSet::new();
    let mut work = 0.0;
    for (order, age) in tidy(std::mem::take(&mut ways.orders), |who| ways.who.get(who).map(|known| known.side)) {
        let known = |who: &Entity| ways.who.get(who).map(|known| known.id);
        let missing = match &order {
            Order::Follow { who, whom, .. } | Order::Avoid { who, whom, .. } => who.iter().chain([whom]).any(|who| known(who).is_none()),
            other => other.who().iter().any(|who| known(who).is_none()),
        };
        // It may have been spawned by commands that are not carried out yet.
        let new = missing && age < KEEP;
        let full = matches!(order, Order::Go { .. }) && work >= MOST;
        if new || full || !held.is_empty() && order.who().iter().any(|who| held.contains(who)) {
            held.extend(order.who());
            later.push((order, age + u8::from(new)));
            continue;
        }
        if !matches!(order, Order::Go { .. }) {
            for who in order.who() {
                if let Some(known) = ways.who.get_mut(who) {
                    known.sent = None;
                }
            }
        }
        let known = |who: &Entity| ways.who.get(who).map(|known| known.id);
        match order {
            Order::Go { who, to, face, together } => {
                // The very same order again, perhaps in every frame: whoever is on the way or there needs no new one.
                let (what, now) = ((to, face, together), ways.clock);
                let core = &ways.core;
                let same = who.iter().filter_map(|who| ways.who.get(who)).all(|known| {
                    known.sent.is_some_and(|sent| {
                        let state = core.state(known.id);
                        let runs = core.under_way(known.id) && (now - sent.at < 3.0 || !matches!(state, Some(Doing::Stuck(_))));
                        sent.what == what && (runs || state == Some(Doing::Arrived) && now - sent.again < 0.5)
                    })
                });
                for who in &who {
                    if let Some(known) = ways.who.get_mut(who) {
                        let at = known.sent.filter(|_| same).map_or(now, |sent| sent.at);
                        known.sent = Some(Sent { what, at, again: now });
                    }
                }
                if same {
                    continue;
                }
                let ids: Vec<_> = who.iter().filter_map(|who| ways.who.get(who).map(|known| known.id)).collect();
                work += 0.3 + 0.03 * ids.len() as f32;
                if together {
                    ways.core.send_together(&ids, to);
                } else {
                    ways.core.send_facing(&ids, to, face);
                }
            }
            Order::Stop(who) => {
                let ids: Vec<_> = who.iter().filter_map(known).collect();
                ways.core.stop(&ids);
            }
            Order::Follow { who, whom, metres } => {
                let ids: Vec<_> = who.iter().filter_map(known).collect();
                if let Some(whom) = known(&whom) {
                    ids.iter().for_each(|who| ways.core.follow(*who, whom, metres));
                }
            }
            Order::Avoid { who, whom, metres } => {
                let ids: Vec<_> = who.iter().filter_map(known).collect();
                if let Some(whom) = known(&whom) {
                    ids.iter().for_each(|who| ways.core.avoid(*who, whom, metres));
                }
            }
            Order::Duty { who, duty } => {
                let ids: Vec<_> = who.iter().filter_map(known).collect();
                ids.iter().for_each(|who| ways.core.give(*who, duty.clone()));
            }
        }
    }
    ways.orders = later;
}

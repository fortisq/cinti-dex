//! Large maps: the same door is still a door there, and standing about costs nothing.
mod common;
use common::FRAME;
use std::time::Instant;
use ways_core::*;

/// A wall right across the map with one opening; `n` shifts everything a little against the net.
fn through(size: f32, kind: &Kind, wide: f32, n: usize) -> (bool, String) {
    let mut ways = Ways::square(size);
    let middle = v2(size * 0.21 + n as f32 * 0.37, -size * 0.13 + n as f32 * 0.29);
    for side in [-1.0f32, 1.0] {
        ways.ground.add(Shape::Box { half: v2(size, 0.2) }, middle + v2(side * (wide * 0.5 + size), 0.0), 0.0);
    }
    let who = ways.join(kind.clone(), 1, middle + v2(-9.0, -18.0), 0.0);
    ways.send(&[who], middle + v2(6.0, 20.0));
    for _ in 0..(40.0 / FRAME) as usize {
        ways.step(FRAME);
        if !ways.under_way(who) {
            break;
        }
    }
    (ways.at(who).unwrap().z > middle.z + 10.0, ways.explain(who))
}

#[test]
fn doors_on_large_maps() {
    let mut bad = Vec::new();
    for size in [500.0f32, 1000.0, 1500.0] {
        // Above 1,000 metres the net is coarser, and a door has to be a little wider: the card says so.
        let door = if size > 1000.0 { 1.5 } else { 1.2 };
        for (name, kind, wide) in [("person", Kind::person(), door), ("tank of 3.5 m, gap 5 m", Kind::tank(3.5, 7.0), 5.0)] {
            for n in 0..3 {
                let (good, text) = through(size, &kind, wide, n);
                if !good {
                    bad.push(format!("map {size}, {name}, {n}: {text}"));
                }
            }
        }
    }
    assert!(bad.is_empty(), "{} do not get through:\n{}", bad.len(), bad.join("\n"));
}

/// A step in which nobody does anything costs the same on a map of 2,000 metres as on one of 200.
#[test]
fn a_large_map_costs_nothing_in_peace() {
    let step = |size: f32| {
        let mut ways = Ways::square(size);
        for n in 0..20 {
            ways.join(Kind::person(), 1, v2(n as f32 * 2.0, 0.0), 0.0);
        }
        (0..60).for_each(|_| ways.step(FRAME));
        (0..200).map(|_| {
            let from = Instant::now();
            ways.step(FRAME);
            from.elapsed().as_secs_f32() * 1000.0
        }).fold(f32::MAX, f32::min)
    };
    let (small, large) = (step(200.0), step(2000.0));
    println!("a step in peace: {small:.3} ms on 200 m, {large:.3} ms on 2,000 m");
    assert!(large < small * 3.0 + 0.05, "{small} ms and {large} ms");
}

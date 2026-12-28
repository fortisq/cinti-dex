//! The same scenes with other starting places: what holds only by luck shows here.
//! Longer and with numbers: WAYS_RUNS=20 cargo test --test many -- --nocapture
//! Only scenes with a word in their name: WAYS_ONLY=bridge
mod common;
use common::{LUCK, scenes};

#[test]
fn other_starts() {
    let runs: u32 = std::env::var("WAYS_RUNS").ok().and_then(|text| text.parse().ok()).unwrap_or(2);
    let (mut sent, mut arrived) = (0, 0);
    let mut worst = Vec::new();
    let only = std::env::var("WAYS_ONLY").unwrap_or_default();
    for (name, play) in scenes::ALL.into_iter().filter(|(name, _)| name.contains(&only)) {
        let lanes: Vec<_> = (0..4)
            .map(|lane| {
                std::thread::spawn(move || {
                    let mut out = Vec::new();
                    for luck in (1..=runs).filter(|luck| luck % 4 == lane) {
                        LUCK.set(luck);
                        out.push((luck, play()));
                    }
                    out
                })
            })
            .collect();
        let mut all: Vec<_> = lanes.into_iter().flat_map(|lane| lane.join().unwrap()).collect();
        all.sort_by_key(|(luck, _)| *luck);
        let (s, a) = all.iter().fold((0, 0), |sum, (_, one)| (sum.0 + one.sent, sum.1 + one.arrived));
        let mut still: Vec<f32> = all.iter().map(|(_, one)| one.still).collect();
        still.sort_by(f32::total_cmp);
        let most = |pick: fn(&common::Report) -> f32| all.iter().map(|(_, one)| pick(one)).fold(0.0, f32::max);
        println!(
            "{name:<38} {a:>5}/{s:<5} still {:>4.1} middle {:>5.1} worst, last {:>5.1} s, told {}, solid {:.2} wheels {:.2} under {:.2}, wet {}",
            still[still.len() / 2], still[still.len() - 1], most(|one| one.last),
            all.iter().map(|(_, one)| one.told).sum::<usize>(), most(|one| one.in_solid), most(|one| one.in_wheels),
            most(|one| one.run_over), all.iter().map(|(_, one)| one.wet).sum::<usize>(),
        );
        println!("{:<38} longest queue {:.1} s, longest on a bridge {:.1} s, nobody moved for {:.1} s", "", most(|one| one.queue), most(|one| one.on_bridge), most(|one| one.frozen));
        println!("{:<38} longest stops: {:?}", "", still.iter().rev().take(8).map(|one| one.round()).collect::<Vec<_>>());
        for (luck, one) in &all {
            for text in one.bad.iter().chain(one.missing.iter().take(2)) {
                println!("      {luck}: {text}");
            }
        }
        sent += s;
        arrived += a;
        worst.push(still[still.len() - 1]);
        // Ten-metre tanks that are led out of a knot in a street full of things may graze a corner.
        let graze = if name.contains("street") { 0.25 } else { 0.12 };
        assert!(most(|one| one.in_solid) < graze && most(|one| one.in_wheels) < 0.15, "{name}: somebody stood in something");
    }
    println!("altogether {arrived} of {sent}");
    assert!(arrived as f32 >= sent as f32 * 0.995, "{arrived} of {sent} arrived");
}

//! How long a step takes with many. Every run is exactly the same, so of each step the quickest of three runs
//! counts: what the computer did besides falls out.
mod common;
use common::*;
use ways_core::*;

/// The processor time of this thread, in milliseconds. Other programs that take the processor away for a while
/// do not count, as they would with a clock on the wall.
#[cfg(windows)]
fn busy_ms() -> f64 {
    unsafe extern "system" {
        fn GetCurrentThread() -> isize;
        fn QueryThreadCycleTime(thread: isize, cycles: *mut u64) -> i32;
    }
    static RATE: std::sync::OnceLock<f64> = std::sync::OnceLock::new();
    let cycles = || {
        let mut cycles = 0;
        unsafe { QueryThreadCycleTime(GetCurrentThread(), &mut cycles) };
        cycles as f64
    };
    // Cycles in a millisecond: the largest number seen in short spells is one without an interruption.
    let rate = RATE.get_or_init(|| {
        (0..200).map(|_| {
            let (from, clock) = (cycles(), std::time::Instant::now());
            while clock.elapsed().as_micros() < 500 {}
            (cycles() - from) / (clock.elapsed().as_secs_f64() * 1000.0)
        }).fold(1.0, f64::max)
    });
    cycles() / rate
}
#[cfg(not(windows))]
fn busy_ms() -> f64 {
    static BEGIN: std::sync::OnceLock<std::time::Instant> = std::sync::OnceLock::new();
    BEGIN.get_or_init(std::time::Instant::now).elapsed().as_secs_f64() * 1000.0
}

/// 300 who move and 400 obstacles on 200 metres; every four seconds a third of them is sent elsewhere, and
/// every ten seconds a wreck is added or an old one goes.
fn play(seconds: f32) -> (Vec<f32>, usize) {
    let mut chance = Chance::new(5);
    let mut ways = Ways::square(200.0);
    let mut spots: Vec<V2> = Vec::new();
    while spots.len() < 400 {
        let at = v2(chance.range(-95.0, 95.0), chance.range(-95.0, 95.0));
        if spots.iter().all(|spot| spot.dist(at) > 6.5) || spots.len() > 330 {
            let half = v2(chance.range(0.5, 2.2), chance.range(0.5, 2.6));
            ways.ground.add(Shape::Box { half }, at, chance.range(0.0, 3.1));
            spots.push(at);
        }
    }
    let kinds = [Kind::person(), Kind::person(), Kind::person(), Kind::zombie(), Kind::car(1.9, 4.4), Kind::tank(3.0, 6.0)];
    let mut groups: Vec<Vec<Id>> = Vec::new();
    for group in 0..30 {
        let kind = &kinds[group % 6];
        let at = v2(chance.range(-80.0, 80.0), chance.range(-80.0, 80.0));
        groups.push(block(&mut ways, kind, 1 + (group % 2) as u8, 10, at, 0.0, if kind.walks { 1.3 } else { 8.0 }));
    }
    let mut times = Vec::new();
    let mut wrecks = Vec::new();
    let mut moving = 0;
    for step in 0..(seconds * 60.0) as usize {
        let from = busy_ms();
        if step % 240 == 0 {
            for group in groups.iter().skip(step / 240 % 3).step_by(3) {
                ways.send(group, v2(chance.range(-85.0, 85.0), chance.range(-85.0, 85.0)));
            }
        }
        if step % 600 == 300 {
            wrecks.push(ways.ground.add(Shape::Box { half: v2(1.5, 3.0) }, v2(chance.range(-80.0, 80.0), chance.range(-80.0, 80.0)), 1.0));
            if wrecks.len() > 2 {
                ways.ground.remove(wrecks.remove(0));
            }
        }
        ways.step(FRAME);
        times.push((busy_ms() - from) as f32);
        moving += ways.everybody().filter(|id| ways.velocity(*id).len() > 0.2).count();
    }
    (times, moving / (seconds * 60.0) as usize)
}

#[test]
fn three_hundred_and_four_hundred() {
    let (mut best, mut moving) = play(40.0);
    for _ in 0..2 {
        let (times, again) = play(40.0);
        assert_eq!(moving, again, "the same numbers gave another result");
        moving = again;
        best.iter_mut().zip(times).for_each(|(best, time)| *best = best.min(time));
    }
    let first = best.remove(0);
    let mean = best.iter().sum::<f32>() / best.len() as f32;
    let orders: Vec<f32> = best.iter().enumerate().filter(|(n, _)| (n + 1) % 240 == 0).map(|(_, time)| *time).collect();
    let mut rest: Vec<f32> = best.iter().enumerate().filter(|(n, _)| (n + 1) % 240 != 0).map(|(_, time)| *time).collect();
    rest.sort_by(f32::total_cmp);
    let most = orders.iter().copied().fold(0.0, f32::max);
    println!(
        "300 units, {moving} of them moving on average, 400 obstacles: {mean:.2} ms mean, {:.2} ms in 99 of 100, {:.2} ms worst; steps with ten orders {most:.2} ms worst; the first {first:.0} ms",
        rest[rest.len() * 99 / 100], rest[rest.len() - 1]
    );
    // On a quiet computer it is 1.2 to 1.5 ms (Xeon E5-2690 of 2012); others may be at work besides.
    assert!(mean < 3.0, "{mean} ms on average");
}

/// A town of 150 metres with 60 people and 20 vehicles who are sent about all the time, and what `what` does to it.
/// Of every step the quickest of three runs.
fn town(steps: usize, what: impl Fn(usize, &mut Ways, &mut Chance)) -> Vec<f32> {
    let mut best: Vec<f32> = Vec::new();
    for run in 0..3 {
        let mut chance = Chance::new(11);
        let mut ways = Ways::square(150.0);
        for _ in 0..150 {
            let at = v2(chance.range(-70.0, 70.0), chance.range(-70.0, 70.0));
            ways.ground.add(Shape::Box { half: v2(chance.range(0.5, 3.0), chance.range(0.5, 3.0)) }, at, chance.range(0.0, 3.1));
        }
        let mut groups: Vec<Vec<Id>> = Vec::new();
        for group in 0..8 {
            let kind = [Kind::person(), Kind::tank(3.5, 7.0), Kind::person(), Kind::car(1.9, 4.5)][group % 4].clone();
            let at = v2(chance.range(-55.0, 55.0), chance.range(-55.0, 55.0));
            let (count, apart) = if kind.walks { (15, 1.4) } else { (5, 9.0) };
            groups.push(block(&mut ways, &kind, 1, count, at, 0.0, apart));
        }
        for step in 0..steps {
            let from = busy_ms();
            if step % 120 == 0 {
                ways.send(&groups[step / 120 % 8], v2(chance.range(-60.0, 60.0), chance.range(-60.0, 60.0)));
            }
            what(step, &mut ways, &mut chance);
            ways.step(FRAME);
            let time = (busy_ms() - from) as f32;
            if run == 0 {
                best.push(time);
            } else {
                best[step] = best[step].min(time);
            }
        }
    }
    // The first two steps belong to the loading of the game.
    best.split_off(2)
}

/// Whatever the game changes while it runs, no single step takes long.
#[test]
fn no_step_takes_long() {
    let mut bad = Vec::new();
    let mut look = |name: &str, times: Vec<f32>| {
        let worst = times.iter().copied().fold(0.0, f32::max);
        println!("{name:<44} {:.2} ms mean, {worst:.2} ms worst", times.iter().sum::<f32>() / times.len() as f32);
        // On a quiet computer the worst is 3 to 5 ms.
        if worst > 9.0 {
            bad.push(format!("{name}: {worst:.1} ms"));
        }
    };
    look("a box comes or goes every ten steps", town(900, |step, ways, chance| {
        if step % 10 == 5 {
            let old = ways.ground.solids().count() > 150 && step % 20 == 5;
            if old {
                ways.ground.remove(LAST.with(|last| last.get()).unwrap());
            } else {
                let at = v2(chance.range(-60.0, 60.0), chance.range(-60.0, 60.0));
                let id = ways.ground.add(Shape::Box { half: v2(1.5, 3.0) }, at, chance.range(0.0, 3.0));
                LAST.with(|last| last.set(Some(id)));
            }
        }
    }));
    look("a hall of thirty metres comes and goes", town(900, |step, ways, _| {
        if step % 120 == 30 {
            let id = ways.ground.add(Shape::Box { half: v2(15.0, 15.0) }, v2(10.0, -20.0), 0.3);
            LAST.with(|last| last.set(Some(id)));
        } else if step % 120 == 90 {
            ways.ground.remove(LAST.with(|last| last.get()).unwrap());
        }
    }));
    look("a pool is laid", town(600, |step, ways, chance| {
        if step % 120 == 30 {
            ways.ground.lay(WATER, Shape::Round { radius: 8.0 }, v2(chance.range(-50.0, 50.0), chance.range(-50.0, 50.0)), 0.0);
        }
    }));
    look("a new size of vehicle joins and is sent at once", town(900, |step, ways, chance| {
        if step % 150 == 100 {
            let id = ways.join(Kind::tank(2.4 + step as f32 * 0.001, 6.0), 1, v2(chance.range(-60.0, 60.0), chance.range(-60.0, 60.0)), 0.0);
            ways.send(&[id], v2(chance.range(-60.0, 60.0), chance.range(-60.0, 60.0)));
        }
    }));
    assert!(bad.is_empty(), "{}", bad.join("; "));
}
thread_local!(static LAST: std::cell::Cell<Option<SolidId>> = const { std::cell::Cell::new(None) });

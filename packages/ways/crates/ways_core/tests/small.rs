//! Small things that have to be right before anything large can be.
mod common;
use common::*;
use ways_core::*;

#[test]
fn one_walks_round_a_house() {
    let mut ways = Ways::square(60.0);
    ways.ground.add(Shape::Box { half: v2(6.0, 4.0) }, V2::ZERO, 0.4);
    let who = ways.join(Kind::person(), 1, v2(-20.0, 0.0), 0.0);
    let answer = ways.send(&[who], v2(20.0, 0.0));
    assert_eq!(answer.sent, 1);
    let mut run = Run::new("one round a house", ways);
    run.go(30.0);
    let report = run.done();
    report.check();
    assert!(report.last < 17.0, "{}", report.last);
}

#[test]
fn a_tank_and_a_car_drive_round_houses() {
    for kind in [Kind::tank(3.6, 7.0), Kind::car(2.0, 4.6)] {
        let mut ways = Ways::square(100.0);
        for (x, z) in [(0.0, 0.0), (0.0, 18.0), (0.0, -18.0), (18.0, 8.0), (18.0, -10.0)] {
            ways.ground.add(Shape::Box { half: v2(5.0, 5.0) }, v2(x, z), 0.2 * x);
        }
        // It looks away from where it has to go.
        let who = ways.join(kind.clone(), 1, v2(-30.0, 3.0), -1.4);
        ways.send(&[who], v2(35.0, 0.0));
        let mut run = Run::new(if kind.circle > 0.0 { "car round houses" } else { "tank round houses" }, ways);
        run.go(60.0);
        run.done().check();
    }
}

#[test]
fn a_goal_in_a_house_in_water_and_off_the_map_is_moved() {
    let mut ways = Ways::square(80.0);
    ways.ground.add(Shape::Box { half: v2(6.0, 6.0) }, v2(20.0, 0.0), 0.0);
    ways.ground.lay(WATER, Shape::Round { radius: 8.0 }, v2(0.0, 25.0), 0.0);
    let who = block(&mut ways, &Kind::person(), 1, 6, v2(-20.0, 0.0), 0.0, 1.2);
    let mut run = Run::new("goals nobody can stand on", ways);
    for (goal, far) in [(v2(20.0, 0.0), 10.0), (v2(0.0, 25.0), 11.5), (v2(200.0, 0.0), 170.0)] {
        let answer = run.ways.send(&who, goal);
        assert_eq!(answer.sent, 6);
        assert!(answer.off < far, "{answer:?}");
        run.go(60.0);
        for id in &who {
            let at = run.ways.at(*id).unwrap();
            assert!(at.dist(goal) < far + 3.0, "{at:?} {goal:?}");
            assert_ne!(run.ways.ground.surface(at), WATER);
        }
    }
    run.done().check();
}

#[test]
fn the_same_numbers_give_the_same_result() {
    let play = || {
        let mut ways = overhead(&overhead::CITY);
        let who = block(&mut ways, &soldier(), 1, 12, v2(0.0, -57.0), 0.0, 1.3);
        let tanks = block(&mut ways, &battle_tank(), 1, 3, v2(0.0, -40.0), 0.0, 12.0);
        ways.send(&who, v2(0.0, 10.0));
        ways.send(&tanks, v2(-48.0, -6.0));
        for _ in 0..900 {
            ways.step(FRAME);
        }
        ways.everybody().map(|id| ways.at(id).unwrap()).map(|at| (at.x.to_bits(), at.z.to_bits())).collect::<Vec<_>>()
    };
    assert_eq!(play(), play());
}

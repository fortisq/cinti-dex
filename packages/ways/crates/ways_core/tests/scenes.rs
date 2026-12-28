//! The situations in which movers get stuck, each one played through and measured.
mod common;
use common::scenes;

#[test]
fn bridge_for_one_20_against_20() {
    let report = scenes::bridge_for_one_20_against_20();
    report.check();
    // The queue stands before the bridge, not on it.
    assert!(report.on_bridge < 3.0, "stood on the bridge for {} s", report.on_bridge);
}
#[test]
fn bridge_for_one_with_tanks_6_against_6() {
    // Who gets over first is a matter of luck, and so is how long another one stands: from 25 starts 1 to 22 s, half of them above 5.
    let mut still: Vec<f32> = (0..9)
        .map(|start| {
            common::LUCK.set(start);
            let report = scenes::bridge_for_one_with_tanks_6_against_6();
            report.check_but(25.0);
            report.still
        })
        .collect();
    still.sort_by(f32::total_cmp);
    assert!(still[4] < 7.0, "stood {still:?}");
}
#[test]
fn door_60_people() {
    scenes::door_60_people().check();
}
#[test]
fn door_from_both_sides() {
    scenes::door_from_both_sides().check_but(4.0);
}
#[test]
fn crowd_crossing_a_square() {
    scenes::crowd_crossing_a_square().check_but(6.0);
}
#[test]
fn dead_end() {
    scenes::dead_end().check_but(4.0);
}
#[test]
fn spiral() {
    scenes::spiral().check();
}
#[test]
fn everybody_to_one_point() {
    // How long somebody stands in such a crowd is a matter of luck: 1 start of 15 is above six seconds.
    let mut still: Vec<f32> = (0..5)
        .map(|start| {
            common::LUCK.set(start);
            let report = scenes::everybody_to_one_point();
            report.check_but(9.0);
            report.still
        })
        .collect();
    still.sort_by(f32::total_cmp);
    assert!(still[2] < 5.0, "stood {still:?}");
}
#[test]
fn a_wreck_in_the_way_of_a_convoy() {
    scenes::a_wreck_in_the_way_of_a_convoy().check();
}
#[test]
fn a_gate_that_closes_and_opens() {
    scenes::a_gate_that_closes_and_opens().check_but(4.0);
}
#[test]
fn a_gate_that_closes_for_good() {
    scenes::a_gate_that_closes_for_good().check();
}
#[test]
fn parked_friends_before_the_goal() {
    scenes::parked_friends_before_the_goal().check_but(6.0);
}
#[test]
fn a_goal_inside_a_house() {
    scenes::a_goal_inside_a_house().check();
}
#[test]
fn people_run_from_vehicles() {
    scenes::people_run_from_vehicles().check();
}
#[test]
fn an_enemy_blocks_the_only_way() {
    scenes::an_enemy_blocks_the_only_way().check();
}
#[test]
fn who_is_put_into_a_house_comes_out() {
    scenes::who_is_put_into_a_house_comes_out().check();
}
#[test]
fn a_street_with_a_bridge_and_a_wreck() {
    // The hardest one: ten-metre tanks have to find past each other in a street full of things. How long
    // the longest stop lasts is chance: over 32 starts 15 s in the middle, 25 to 36 s in seven, 90 s in one. The game
    // is told of each. What must hold: everybody arrives, nobody stands in anything, nobody is stuck in silence.
    scenes::a_street_with_a_bridge_and_a_wreck().check_but(90.0);
}
#[test]
fn parked_along_a_wall() {
    scenes::parked_along_a_wall().check_but(5.0);
}

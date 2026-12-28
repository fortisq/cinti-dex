//! The three maps of Example Game with full armies: 15 vehicles and 72 people, six rounds of orders.
mod common;
use common::orders::*;
use common::overhead::*;
use common::*;
use ways_core::*;

/// `war`: the others are enemies, who never step aside and stand in the way of everybody.
fn play(map: &Map, war: bool) -> Report {
    let mut ways = overhead(map);
    let mut groups: Vec<(Who, Vec<Id>)> = Vec::new();
    for (who, (x, z)) in armies(map) {
        let at = v2(x, z);
        let side = if war && matches!(who, Who::FoeTank(_) | Who::FoeSquad(_)) { 2 } else { 1 };
        let ids = match who {
            Who::Tank(_) | Who::FoeTank(_) => block(&mut ways, &battle_tank(), side, 1, at, 0.0, 1.0),
            Who::Carrier(_) => block(&mut ways, &carrier(), side, 1, at, 0.0, 1.0),
            _ => block(&mut ways, &soldier(), side, SQUAD, at, 0.0, 1.4),
        };
        groups.push((who, ids));
    }
    let mut run = Run::new(if war { map.war } else { map.name }, ways);
    run.pass(1.0);
    for (name, orders) in rounds(map) {
        for (who, (x, z)) in &orders {
            let ids = &groups.iter().find(|(one, _)| one == who).unwrap().1;
            run.ways.send(ids, v2(*x, *z));
        }
        run.round(name, ROUND);
    }
    run.done()
}

/// Two of the rounds are more than the maps can hold: seven vehicles of ten metres and 72 people to one point in
/// the town, between vehicles that park. Then a few vehicles may be left, but not without a word. One start says little about
/// so many who are in each other's way, so everything is played from three.
fn check(map: &Map, war: bool) {
    let mut frozen = 0.0;
    for start in 0..3 {
        LUCK.set(start);
        let report = play(map, war);
        frozen += report.frozen / 3.0;
        look(report);
    }
    assert!(frozen < 8.0, "{}: nobody moved for {frozen} s", map.name);
}
fn look(report: Report) {
    assert!(report.frozen < 14.0, "{}: nobody moved for {} s", report.name, report.frozen);
    assert!(report.bad.is_empty(), "{}: {}", report.name, report.bad.join(", "));
    assert!(report.arrived * 100 >= report.sent * 98, "{}: only {} of {} arrived", report.name, report.arrived, report.sent);
    // From twelve starts of all six (72 plays, 32,152 orders) six people on foot were left in all, seven with version 0.2.0.
    assert!(report.on_foot <= 3, "{}: {} on foot are left", report.name, report.on_foot);
    // From twelve starts of all six (72 plays) one is above twelve seconds, 14.3; with version 0.2.0 the longest was 10.1.
    assert!(report.silent < 15.0, "{}: stood {} s and said nothing", report.name, report.silent);
    assert!(report.in_solid < 0.3 && report.in_wheels < 0.2, "{}: in solid {} in vehicles {}", report.name, report.in_solid, report.in_wheels);
    assert_eq!(report.wet, 0, "{}: in water", report.name);
}

#[test]
fn ruined_city() {
    check(&CITY, false);
}
#[test]
fn frozen_river() {
    check(&RIVER, false);
}
#[test]
fn airfield() {
    check(&AIRFIELD, false);
}
#[test]
fn war_ruined_city() {
    check(&CITY, true);
}
#[test]
fn war_frozen_river() {
    check(&RIVER, true);
}
#[test]
fn war_airfield() {
    check(&AIRFIELD, true);
}

//! A game that chooses its places itself asks: does he fit there, does he get there, where is the next free place.
use ways_core::*;

/// A wall right across the map with one door of 3 metres in it: people get through, a tank does not.
fn halves() -> Ways {
    let mut ways = Ways::square(100.0);
    for z in [-1.0, 1.0] {
        ways.ground.add(Shape::Box { half: v2(0.5, 24.25) }, v2(0.0, z * 25.75), 0.0);
    }
    ways
}

#[test]
fn fits_where_there_is_room_for_his_size() {
    let (mut ways, man, tank) = (halves(), Kind::person(), Kind::tank(3.6, 7.0));
    ways.ground.lay(WATER, Shape::Box { half: v2(5.0, 5.0) }, v2(30.0, 30.0), 0.0);
    assert!(ways.fits(&man, v2(1.5, 20.0)) && !ways.fits(&tank, v2(1.5, 20.0)), "beside the wall there is room for one on foot only");
    assert!(ways.fits(&tank, v2(20.0, 0.0)));
    assert!(!ways.fits(&man, v2(0.0, 20.0)), "in the wall");
    assert!(!ways.fits(&man, v2(30.0, 30.0)), "in the water");
    assert!(!ways.fits(&man, v2(80.0, 0.0)), "off the map");
}

#[test]
fn reaches_what_is_connected_for_his_size() {
    let (mut ways, man, tank) = (halves(), Kind::person(), Kind::tank(3.6, 7.0));
    let (west, east) = (v2(-30.0, 10.0), v2(30.0, -10.0));
    assert!(ways.reaches(&man, west, east));
    assert!(!ways.reaches(&tank, west, east), "the door is too narrow for it");
    assert!(ways.reaches(&tank, west, v2(-30.0, -40.0)));
    assert!(ways.land(&tank, west) != ways.land(&tank, east) && ways.land(&man, west) == ways.land(&man, east));
    let gate = ways.ground.add(Shape::Box { half: v2(0.5, 2.0) }, V2::ZERO, 0.0);
    ways.reaches(&man, west, east);
    (0..60).for_each(|_| ways.step(1.0 / 60.0));
    assert!(!ways.reaches(&man, west, east), "the gate is shut now");
    ways.ground.remove(gate);
    assert!(ways.reaches(&man, west, east), "and open again");
}

#[test]
fn gives_the_next_free_place_on_his_side() {
    let (mut ways, tank) = (halves(), Kind::tank(3.6, 7.0));
    let from = v2(-30.0, 0.0);
    let near = v2(-20.0, 10.0);
    let first = ways.place(&tank, near, from, &[]).unwrap();
    assert!(first.dist(near) < 1.0, "{first:?}");
    let mut taken = vec![(near, 4.0)];
    for _ in 0..6 {
        let next = ways.place(&tank, near, from, &taken).unwrap();
        assert!(taken.iter().all(|(at, _)| at.dist(next) > 7.0), "{next:?} among {taken:?}");
        assert!(next.dist(near) < 30.0 && ways.fits(&tank, next));
        taken.push((next, 4.0));
    }
    // The point lies on the other side, where it cannot get to: the nearest place on its own.
    let here = ways.place(&tank, v2(12.0, 10.0), from, &[]).unwrap();
    assert!(here.x < -2.0 && here.dist(v2(0.0, 10.0)) < 8.0, "{here:?}");
    assert!(ways.place(&tank, near, v2(0.0, 30.0), &[]).is_some(), "who stands at the wall is taken for whoever stands beside it");
}

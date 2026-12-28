//! The orders for the maps of Example Game: full armies from everywhere to everywhere. In numbers only,
//! so that the game's own steering can be sent the same way.
use super::overhead::Map;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Who {
    Tank(usize),
    Squad(usize),
    Carrier(usize),
    FoeTank(usize),
    FoeSquad(usize),
}
use Who::*;
pub const SQUAD: usize = 8;
/// Seconds for each round of orders.
pub const ROUND: f32 = 300.0;

pub type Order = (Who, (f32, f32));

/// Everybody, and where they begin.
pub fn armies(map: &Map) -> Vec<Order> {
    let mut out = Vec::new();
    out.extend(map.tanks.iter().enumerate().map(|(n, at)| (Tank(n), *at)));
    out.extend(map.squads.iter().enumerate().map(|(n, at)| (Squad(n), *at)));
    out.extend(map.carriers.iter().enumerate().map(|(n, at)| (Carrier(n), *at)));
    out.extend(map.foe_tanks.iter().enumerate().map(|(n, at)| (FoeTank(n), *at)));
    out.extend(map.foe_squads.iter().enumerate().map(|(n, at)| (FoeSquad(n), *at)));
    out
}

/// Round after round: who is sent where.
pub fn rounds(map: &Map) -> Vec<(&'static str, Vec<Order>)> {
    let all = armies(map);
    let to = |pick: &dyn Fn(Who, (f32, f32)) -> Option<(f32, f32)>| -> Vec<Order> {
        all.iter().filter_map(|(who, home)| pick(*who, *home).map(|goal| (*who, goal))).collect()
    };
    let goal = map.goals;
    vec![
        ("the army takes the three places", to(&|who, _| match who {
            Tank(n) | Squad(n) | Carrier(n) => Some(goal[n % 3]),
            _ => None,
        })),
        ("the army to the second, the others past it", to(&|who, _| match who {
            Tank(_) | Squad(_) | Carrier(_) => Some(goal[1]),
            FoeTank(_) => Some(goal[0]),
            FoeSquad(_) => Some(goal[2]),
        })),
        ("both sides change over", to(&|who, _| match who {
            Tank(n) => Some(map.foe_tanks[n]),
            Squad(n) => Some(map.foe_squads[n * 2]),
            Carrier(n) => Some(goal[n]),
            FoeTank(n) => Some(map.tanks[n]),
            FoeSquad(n) => Some(map.squads[n % 3]),
        })),
        ("everybody back home", to(&|_, home| Some(home))),
        ("everybody to one place", to(&|_, _| Some(goal[2]))),
        ("out to the gates and in", to(&|who, _| match who {
            Tank(n) | Squad(n) | Carrier(n) => Some(map.gates[n % 3]),
            FoeTank(n) | FoeSquad(n) => Some(goal[n % 3]),
        })),
    ]
}

//! The table without a window: time passes, the opponent plays, the picture follows, and everything lies where it should.
use bevy::prelude::*;
use bevy::time::TimeUpdateStrategy;
use dex_table::*;
use std::sync::Mutex;
use std::time::Duration;

#[path = "../../table_core/tests/games/mod.rs"]
mod games;
use games::{Path, Race, OPEN, STOCK};
#[path = "../../table_core/tests/deals.rs"]
mod deals;
#[path = "../../table_core/tests/traps/bag.rs"]
mod bag;
use table_core::Id;

static HEARD: Mutex<Vec<String>> = Mutex::new(Vec::new());

fn app<G: Game>(look: Look) -> App {
    let mut app = App::new();
    app.add_plugins((MinimalPlugins, TablePlugin::<G>::new().look(look)))
        .insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_millis(50)));
    app
}

fn run(app: &mut App, seconds: f32) {
    (0..(seconds * 20.0) as usize).for_each(|_| app.update());
}

fn steady() -> Look {
    Look { steady: true, ..Look::default() }
}

#[test]
fn it_is_dealt_at_a_pace_one_can_follow_and_skip() {
    let mut app = app::<Race>(steady());
    app.world_mut().resource_mut::<Table<Race>>().begin(Start::against(&["Nell"]).seed(3));
    run(&mut app, 0.5);
    let table = app.world().resource::<Table<Race>>();
    assert!(table.busy() && table.lit().is_empty(), "nobody plays while it is dealt");
    assert!(table.picture().count(STOCK) == 24, "it is still being shuffled");
    run(&mut app, 4.0);
    let table = app.world().resource::<Table<Race>>();
    assert!(!table.busy() && !table.lit().is_empty());
    assert_eq!(table.picture().count(Spot::Hand(0)), 3);
    // Behind a title it lies there at once.
    app.world_mut().resource_mut::<Table<Race>>().begin(Start::against(&["Nell"]).seed(3));
    app.world_mut().resource_mut::<Table<Race>>().lie_there();
    let table = app.world().resource::<Table<Race>>();
    assert!(!table.busy() && table.picture().count(Spot::Hand(0)) == 3 && !table.lit().is_empty());
    // The same again, and somebody is in a hurry.
    app.world_mut().resource_mut::<Table<Race>>().begin(Start::against(&["Nell"]).seed(3));
    app.world_mut().write_message(TableOrder::Skip);
    run(&mut app, 0.7);
    assert!(!app.world().resource::<Table<Race>>().busy());
}

#[test]
fn a_whole_round_is_played_and_the_screen_says_so() {
    let mut app = app::<Race>(Look { alone: true, ..steady() });
    app.world_mut().resource_mut::<Table<Race>>().begin(Start::against(&["Nell"]).seed(3));
    let mut lines = Vec::new();
    for _ in 0..6000 {
        app.update();
        lines.push(app.world().resource::<TableScreen>().headline.clone());
        if app.world().resource::<TableScreen>().ended.is_some() {
            break;
        }
    }
    let screen = app.world().resource::<TableScreen>();
    let ended = screen.ended.clone().expect("a round has an end");
    assert!(ended.won.is_some() && screen.headline == ended.line);
    assert!(!screen.can_take_back, "what is over stays over");
    assert!(lines.contains(&"Your turn".to_string()) && lines.contains(&"Nell is thinking".to_string()));
    let table = app.world().resource::<Table<Race>>();
    assert!(table.picture() == table.round().expect("it is there").game().things(), "the picture has caught up");
    // Everything rests where the picture says.
    let pawn = table.round().expect("it is there").game().pawns[0];
    let Spot::Field(field) = table.picture().spot(pawn) else { panic!("a pawn stands on a field") };
    run(&mut app, 3.0);
    let place = app.world().resource::<Place>().clone();
    let mut shown = app.world_mut().query::<(&Shown, &Transform)>();
    let at = shown.iter(app.world()).find(|one| one.0 .0 == pawn).expect("it is shown").1.translation;
    let wanted = place.rest(&Race::board(), Spot::Field(field), 0, 1).at;
    assert!(at.xz().distance(wanted.xz()) < 0.001, "{at} {wanted}");
}

#[test]
fn while_it_is_dealt_it_is_nobodys_turn_and_then_everybody_can_count_the_cards() {
    let mut app = app::<deals::Highest>(steady());
    app.world_mut().resource_mut::<Table<deals::Highest>>().begin(Start::against(&["Mia", "Ben"]).seed(3));
    run(&mut app, 0.5);
    let screen = app.world().resource::<TableScreen>().clone();
    assert!(app.world().resource::<Table<deals::Highest>>().dealing());
    assert_eq!(screen.headline, "Dealing");
    assert!(screen.seats.iter().all(|seat| !seat.turn), "it is nobody's turn yet");
    for _ in 0..200 {
        app.update();
        if !app.world().resource::<Table<deals::Highest>>().busy() {
            break;
        }
    }
    run(&mut app, 0.1);
    let screen = app.world().resource::<TableScreen>().clone();
    assert!(screen.seats.iter().any(|seat| seat.turn) && screen.headline != "Dealing", "{}", screen.headline);
    // One's own cards one sees; how many the others hold is told.
    assert_eq!(screen.seats.iter().map(|seat| seat.cards).collect::<Vec<_>>(), [None, Some(3), Some(3)]);
}

#[test]
fn between_two_deals_the_screen_hears_who_got_what() {
    let mut app = app::<deals::Highest>(steady());
    app.world_mut().resource_mut::<Table<deals::Highest>>().begin(Start::against(&["Mia", "Ben"]).seed(4));
    let mut heard = Vec::new();
    let mut before = [0; 3];
    for _ in 0..8000 {
        app.update();
        let screen = app.world().resource::<TableScreen>().clone();
        if screen.ended.is_some() {
            break;
        }
        let Some(dealt) = screen.dealt else {
            // One's own card, whichever: only the buttons between the deals are of interest.
            let mut table = app.world_mut().resource_mut::<Table<deals::Highest>>();
            if let Some(card) = table.lit().first().cloned() { table.touch(card); }
            continue;
        };
        let now = [0, 1, 2].map(|seat| screen.seats[seat].points.unwrap_or(0));
        let best = (0..3).map(|seat| now[seat] - before[seat]).max().unwrap_or(0);
        let seat = (0..3).find(|seat| now[*seat] - before[*seat] == best).unwrap_or(0);
        assert_eq!((dealt.points, dealt.winner.as_str(), dealt.cards), (best, screen.seats[seat].name.as_str(), 0), "{before:?} {now:?}");
        before = now;
        heard.push(dealt);
        app.world_mut().write_message(TableOrder::Button(screen.buttons[0].clone()));
        run(&mut app, 0.2);
        assert_eq!(app.world().resource::<TableScreen>().dealt, None, "it is dealt anew");
    }
    assert!(!heard.is_empty() && app.world().resource::<TableScreen>().ended.is_some(), "{heard:?}");
}

#[test]
fn clicks_become_moves_and_can_be_taken_back() {
    let mut app = app::<Race>(steady());
    app.world_mut().resource_mut::<Table<Race>>().begin(Start::against(&["Nell"]).seed(3));
    run(&mut app, 5.0);
    let mut table = app.world_mut().resource_mut::<Table<Race>>();
    let card = table.picture().at(Spot::Hand(0))[0];
    let hers = table.picture().at(Spot::Hand(1))[0];
    assert_eq!(table.touch(Touch::Thing(hers)), Picked::No("That card belongs to Nell".into()));
    assert_eq!(table.touch(Touch::Thing(card)), Picked::More);
    assert_eq!(table.touch(Touch::Spot(OPEN)), Picked::Played);
    let news = |app: &mut App| app.world_mut().resource_mut::<Messages<TableNews>>().drain().collect::<Vec<_>>();
    run(&mut app, 0.1);
    let told = news(&mut app);
    assert!(told.contains(&TableNews::Refused("That card belongs to Nell".into())));
    assert!(told.iter().any(|one| matches!(one, TableNews::Moved { seat: 0, who, .. } if who == "you")), "{told:?}");
    run(&mut app, 0.6);
    assert!(app.world().resource::<TableScreen>().can_take_back);
    app.world_mut().write_message(TableOrder::TakeBack);
    run(&mut app, 0.1);
    let table = app.world().resource::<Table<Race>>();
    assert_eq!((table.picture().spot(card), table.round().map(|round| round.count())), (Spot::Hand(0), Some(0)));
    assert!(app.world().resource::<TableScreen>().headline == "Your turn");
}

#[test]
fn a_saved_round_goes_on() {
    let mut app = app::<Race>(Look { alone: true, ..steady() });
    app.world_mut().resource_mut::<Table<Race>>().begin(Start::against(&["Nell"]).seed(3));
    run(&mut app, 9.0);
    let mut table = app.world_mut().resource_mut::<Table<Race>>();
    let (line, count) = (table.save().expect("there is a round"), table.round().map(|round| round.count()));
    assert!(count > Some(0));
    table.begin(Start::against(&["Nell"]).seed(4));
    assert_eq!(table.go_on(&line), Ok(()));
    assert!(!table.busy() && table.round().map(|round| round.count()) == count);
    assert!(table.go_on("nonsense").is_err() && table.round().map(|round| round.count()) == count, "a bad line leaves everything as it is");
}

#[test]
fn everything_sounds_like_what_it_is() {
    let mut app = app::<Race>(Look { alone: true, ..steady() });
    app.insert_resource(Host { sound: |_, name, _| { HEARD.lock().unwrap().push(name.into()); true }, ..Host::default() });
    app.world_mut().resource_mut::<Table<Race>>().begin(Start::against(&["Nell"]).seed(3));
    run(&mut app, 60.0);
    let heard = HEARD.lock().unwrap().clone();
    for name in ["table-shuffle", "table-deal", "table-down", "table-roll"] {
        assert!(heard.iter().any(|one| one == name), "{name} is missing in {heard:?}");
    }
    let mut names: Vec<_> = SOUNDS.iter().map(|sound| sound.name).collect();
    names.dedup();
    assert_eq!(names.len(), 7);
}

#[test]
fn seats_and_fields_lie_as_the_rules_say() {
    let mut place = Place::default();
    let board = Board::Grid(Grid::new(8, 8));
    place.fit(&board, 4);
    // Field a1 is near and left of seat 0, h8 far and right; seat 1 sits to the left.
    let at = |spot| place.rest(&board, spot, 0, 1).at - place.top;
    assert!(at(Spot::Field(0)).x < 0.0 && at(Spot::Field(0)).z > 0.0 && at(Spot::Field(63)).x > 0.0 && at(Spot::Field(63)).z < 0.0);
    assert!(at(Spot::Hand(0)).z > 0.3 && at(Spot::Hand(1)).x < -0.3 && at(Spot::Hand(2)).z < -0.3 && at(Spot::Hand(3)).x > 0.3);
    // The board leaves the hands free, and everything stays on the table.
    assert!(at(Spot::Field(0)).z + place.field * 0.5 < at(Spot::Hand(0)).z - place.card.y * 0.5);
    for spot in [Spot::Pile(0), Spot::Pile(1), Spot::Hand(2), Spot::Front(3, 0), Spot::Side(1)] {
        assert!(at(spot).x.abs() < place.half.x && at(spot).z.abs() < place.half.y, "{spot:?} lies beside the table: {}", at(spot));
    }
    assert!((place.eyes(0).forward().y) < -0.3);
    // A king of two discs is a pile; two tall ones stand side by side.
    let two = |size: Vec2| place.stand(&board, Spot::Field(9), 1, 2, size).at - place.stand(&board, Spot::Field(9), 0, 2, size).at;
    let (discs, towers) = (two(Vec2::new(0.036, 0.009)), two(Vec2::new(0.036, 0.07)));
    assert!(discs.xz().length() < 0.0001 && (discs.y - 0.009).abs() < 0.0001 && towers.y.abs() < 0.0001 && towers.xz().length() > 0.01, "{discs} {towers}");
    // On a round table everything lies on it as well.
    place.round = true;
    place.fit(&board, 4);
    for spot in [Spot::Field(0), Spot::Field(63), Spot::Pile(0), Spot::Hand(2), Spot::Front(3, 0), Spot::Side(1)] {
        let at = place.rest(&board, spot, 0, 1).at - place.top;
        assert!(at.xz().length() < place.half.x, "{spot:?} lies beside the round table: {at}");
    }
}

#[test]
fn what_is_meant_is_taken() {
    let (one, other) = (Touch::Thing(Id(1)), Touch::Thing(Id(2)));
    let (field, next) = (Touch::Spot(Spot::Field(1)), Touch::Spot(Spot::Field(2)));
    let near = |touch, beside, deep| Near { touch, beside, deep };
    let take = |list: &[Near], lit: &[Touch]| choose(list, lit, Reach::default());
    // Of two cards that overlap the upper one, also when only the lower one leads on: then one hears why it does not go.
    assert_eq!(take(&[near(one, 0.0, 1.0), near(other, 0.0, 0.9)], &[one]), Some(other));
    // A field that waits for a piece may have one on it.
    assert_eq!(take(&[near(one, 0.0, 0.9), near(field, 0.0, 1.0)], &[field]), Some(field));
    // Between two cards the nearest one that leads on, and beside everything nothing.
    assert_eq!(take(&[near(one, 0.01, 1.0), near(other, 0.03, 1.0)], &[other]), Some(other));
    assert_eq!(take(&[near(one, 0.01, 1.0), near(other, 0.03, 1.0)], &[]), Some(one));
    assert_eq!(take(&[near(one, 0.5, 1.0)], &[one]), None);
    // The corner of an empty field beside a piece that may move: the piece is meant.
    assert_eq!(take(&[near(field, 0.0, 1.0), near(next, 0.02, 1.0), near(one, 0.012, 1.0)], &[one]), Some(one));
}

#[test]
fn a_hand_is_a_fan_and_a_trick_lies_in_the_middle() {
    let mut place = Place { seats: 4, held: vec![true; 4], ..Place::default() };
    let rest = |place: &Place, spot, number, of| place.rest(&Board::None, spot, number, of);
    let eyes = place.eyes(0).translation;
    let cards: Vec<Resting> = (0..13).map(|number| rest(&place, Spot::Hand(0), number, 13)).collect();
    for pair in cards.windows(2) {
        // From left to right, each a little nearer to the eyes than the one before, and every one shows its corner.
        let step = pair[1].at - pair[0].at;
        assert!(step.x > 0.015 && step.x < 0.05, "{step}");
        assert!(pair[1].at.distance(eyes) < pair[0].at.distance(eyes) + 0.03);
    }
    for card in &cards {
        assert!((card.turn * Vec3::Y).dot((eyes - card.at).normalize()) > 0.9, "it looks at whoever holds it");
        assert!((card.turn * Vec3::NEG_Z).y > 0.5, "it stands upright");
    }
    // The usual size, smaller and larger ones: every card stays in the picture with its lower edge, and larger ones are nearer.
    let low = |hand: f32| {
        let place = Place { hand, ..place.clone() };
        let (eyes, card) = (place.eyes(0), rest(&place, Spot::Hand(0), 6, 13));
        let edge = eyes.rotation.inverse() * (card.at + card.turn * Vec3::Z * place.card.y * 0.5 - eyes.translation);
        (edge.y / -edge.z / (place.sight * 0.5).to_radians().tan(), eyes.translation.distance(card.at))
    };
    for hand in [0.7, 1.0, 1.3] {
        assert!((-0.99..-0.80).contains(&low(hand).0), "{hand}: {}", low(hand).0);
    }
    assert!(low(1.3).1 < low(1.0).1 * 0.8 && low(0.7).1 > low(1.0).1 * 1.3);
    let theirs = rest(&place, Spot::Hand(2), 0, 5);
    assert!((theirs.turn * Vec3::Y).z < -0.7, "whoever sits opposite sees them, not I");
    // Four cards of a trick do not cover each other.
    place.fronts = (0..4).map(|seat| (seat, vec![1])).collect();
    place.trick = true;
    let trick: Vec<Vec3> = (0..4).map(|seat| rest(&place, Spot::Front(seat, 0), 0, 1).at).collect();
    for (one, other) in [(0, 1), (1, 2), (0, 2), (1, 3)] {
        assert!(trick[one].distance(trick[other]) > place.card.y * 1.28 * 1.2, "{} {}", trick[one], trick[other]);
    }
    place.trick = false;
    // Five sets of three in front of one seat stay on the table and beside each other.
    place.fronts = vec![(0, vec![3; 5])];
    let sets: Vec<f32> = (0..5).map(|group| rest(&place, Spot::Front(0, group), 0, 3).at.x).collect();
    assert!(sets.windows(2).all(|pair| pair[1] - pair[0] > place.card.x) && sets[0] > -place.half.x);
}

#[test]
fn a_puzzle_alone_at_the_table() {
    let mut app = app::<Path>(steady());
    app.world_mut().resource_mut::<Table<Path>>().begin(Start::solo().level("o...#...#......x"));
    run(&mut app, 0.5);
    let mut table = app.world_mut().resource_mut::<Table<Path>>();
    let way = solve::<Path>(table.round().expect("it is there").start(), 10_000).expect("there is a way");
    assert!(table.play(way[0]));
    run(&mut app, 1.0);
    assert!(app.world().resource::<TableScreen>().can_take_back);
    assert_eq!(app.world().resource::<TableScreen>().seats.len(), 1);
}

/// A piece of furniture of the game.
#[derive(Component)]
struct Stands;

#[test]
fn the_furniture_comes_back_after_the_host_has_cleared_the_round_away() {
    let mut app = app::<Race>(steady());
    app.insert_resource(Host {
        model: |commands, _, at| Some(commands.spawn((Stands, at)).id()),
        size: |role| match role {
            "table" => Some(Vec3::new(1.2, 0.75, 1.2)),
            "chair" => Some(Vec3::new(0.5, 0.9, 0.5)),
            "player" => Some(Vec3::new(0.6, 1.8, 0.4)),
            _ => None,
        },
        ..default()
    });
    let begin = |app: &mut App| {
        app.world_mut().resource_mut::<Table<Race>>().begin(Start::against(&["Nell", "Olaf"]).seed(3));
        run(app, 1.0);
        let all: Vec<Entity> = app.world_mut().query_filtered::<Entity, With<Stands>>().iter(app.world()).collect();
        all
    };
    let first = begin(&mut app);
    assert_eq!(first.len(), 6, "a table, three chairs, and two who look alike rather than an empty chair");
    assert_eq!(begin(&mut app), first, "a new round at the same table leaves the furniture alone");
    first.iter().for_each(|one| { app.world_mut().despawn(*one); });
    let again = begin(&mut app);
    assert!(again.len() == 6 && again.iter().all(|one| !first.contains(one)), "{again:?}");
}

#[test]
fn nobody_sees_the_cards_of_the_other_one_while_two_change_places() {
    let mut app = app::<Race>(steady());
    app.world_mut().resource_mut::<Table<Race>>().begin(Start::people(&["Ann", "Ben"]).seed(3));
    run(&mut app, 1.0);
    // Short pictures: a card that turns over before the wrong eyes is seen in one of them.
    app.insert_resource(TimeUpdateStrategy::ManualDuration(Duration::from_millis(10)));
    let (mut waited, mut own, mut chairs) = (0, 0, Vec::new());
    for _ in 0..5000 {
        app.update();
        let (place, over) = (app.world().resource::<Place>().clone(), app.world().resource::<TableScreen>().hand_over);
        let seat = place.eyes.expect("the camera sits somewhere");
        let from = place.eyes(seat).translation;
        let mut shown = app.world_mut().query::<(&Shown, &Transform)>();
        let all: Vec<(Id, Transform)> = shown.iter(app.world()).map(|one| (one.0 .0, *one.1)).collect();
        let things = app.world().resource::<Table<Race>>().picture().clone();
        for (id, at) in all.into_iter().filter(|one| matches!(things.spot(one.0), Spot::Hand(_))) {
            let open = (at.rotation * Vec3::Y).dot(from - at.translation) > 0.0;
            assert!(!open || !over && things.sees(seat, id), "a card of {:?} shows its face to seat {seat}, places change: {over}", things.spot(id));
            own += usize::from(open);
        }
        if over {
            waited += 1;
            if waited % 12 == 0 {
                app.world_mut().write_message(TableOrder::Ready);
            }
        } else if !app.world().resource::<Table<Race>>().busy() {
            if chairs.last() != Some(&seat) {
                chairs.push(seat);
            }
            app.world_mut().resource_mut::<Table<Race>>().play(0);
        }
    }
    assert!(own > 0 && chairs.len() > 3 && chairs.windows(2).all(|two| two[0] != two[1]), "{own} {chairs:?}");
}

#[test]
fn whoever_is_in_a_hurry_waits_less_for_the_others() {
    // How long it takes until it is the turn of seat 0 again, after a move.
    #[derive(PartialEq)]
    enum Key { Leaves, Taps, Holds }
    let wait = |space: Key| {
        let mut app = app::<Race>(steady());
        app.world_mut().resource_mut::<Table<Race>>().begin(Start::against(&["Nell", "Olaf", "Pip"]).seed(3));
        run(&mut app, 8.0);
        assert!(app.world_mut().resource_mut::<Table<Race>>().play(0), "it is dealt");
        if space == Key::Taps {
            app.world_mut().write_message(TableOrder::Skip);
        }
        let mut updates = 0;
        while updates < 2000 && (updates == 0 || app.world().resource::<Table<Race>>().busy() || !matches!(app.world().resource::<Table<Race>>().round().expect("it is there").next(), Next::Person(0))) {
            if space == Key::Holds {
                app.world_mut().write_message(TableOrder::Skip);
            }
            app.update();
            updates += 1;
        }
        updates
    };
    let (usual, quick, held) = (wait(Key::Leaves), wait(Key::Taps), wait(Key::Holds));
    assert!(quick * 2 < usual, "{quick} against {usual}");
    assert!(held <= quick, "{held} against {quick}");
}

#[test]
fn the_end_says_who_has_won_at_this_pc() {
    let ended = |start: Start| {
        let mut app = app::<Race>(Look { alone: true, ..steady() });
        app.world_mut().resource_mut::<Table<Race>>().begin(start.seed(5));
        for _ in 0..400 {
            run(&mut app, 2.0);
            let screen = app.world().resource::<TableScreen>().clone();
            if let Some(ended) = screen.ended {
                assert!(screen.lines > 0 && screen.lines <= screen.moves, "{} {}", screen.lines, screen.moves);
                return (screen.persons, ended);
            }
        }
        panic!("the round never ends");
    };
    let (one, two) = (ended(Start::against(&["Nell"])), ended(Start::people(&["Ann", "Ben"])));
    assert!(one.0 == 1 && one.1.won.is_some() && !one.1.draw, "{one:?}");
    assert!(two.0 == 2 && two.1.won.is_none() && !two.1.draw && !two.1.line.is_empty(), "one of the two has won, and the line says who: {two:?}");
}

#[test]
fn a_cup_a_pad_and_a_cat_are_put_out_where_one_sees_them() {
    fn size(role: &str) -> Option<Vec3> {
        Some(match role {
            "tea-cup" => Vec3::new(0.16, 0.07, 0.14),
            "score-sheet" => Vec3::new(0.16, 0.04, 0.25),
            "pencil" => Vec3::new(0.02, 0.02, 0.15),
            "piece" => Vec3::new(0.04, 0.03, 0.04), // a model for the pieces of the game stands on the board and nowhere else
            "cat" => Vec3::new(0.12, 0.38, 0.55),
            "table" => Vec3::new(1.17, 0.75, 1.18),
            _ => return None,
        })
    }
    let mut app = app::<Race>(steady());
    app.insert_resource(Host {
        size,
        things: || vec!["table", "tea-cup", "score-sheet", "piece", "pencil"],
        animals: || vec!["cat"],
        model: |commands, role, at| Some(commands.spawn((Name::new(role.to_string()), at)).id()),
        ..Host::default()
    });
    app.world_mut().resource_mut::<Table<Race>>().begin(Start::against(&["Mia", "Ben"]).seed(3));
    run(&mut app, 6.0);
    let there = |app: &mut App, role: &str| {
        let mut all = app.world_mut().query::<(&Name, &Transform)>();
        let found: Vec<Vec3> = all.iter(app.world()).filter(|one| one.0.as_str() == role).map(|one| one.1.translation).collect();
        found
    };
    let (cup, pad) = (there(&mut app, "tea-cup"), there(&mut app, "score-sheet"));
    // Beside a board two corners are free, and what finds no place is left out.
    assert_eq!((cup.len(), pad.len(), there(&mut app, "pencil").len(), there(&mut app, "cat").len(), there(&mut app, "table").len()), (1, 1, 0, 1, 1));
    let place = app.world().resource::<Place>().clone();
    for at in [cup[0], pad[0]] {
        assert!((at.y - place.top.y).abs() < 0.01 && at.x.abs() < place.half.x - 0.08 && at.z.abs() < place.half.y - 0.08, "it stands on the table: {at}");
    }
    assert!(cup[0].distance(pad[0]) > 0.3, "{cup:?} {pad:?}");
    assert!(there(&mut app, "cat")[0].y < 0.01, "the cat sits on the floor");
    // A new round does not bring a second cup.
    app.world_mut().resource_mut::<Table<Race>>().begin(Start::against(&["Mia", "Ben"]).seed(4));
    run(&mut app, 4.0);
    assert_eq!(there(&mut app, "tea-cup").len(), 1);
}

/// Plays with six at the table and looks in every picture at everything there is: what must stay hidden can be read from no side.
fn nobody_reads<G: Game>(most: usize) -> (usize, usize, usize) {
    let mut app = app::<G>(Look { alone: true, ..steady() });
    app.world_mut().resource_mut::<Table<G>>().begin(Start::against(&["Ann", "Ben", "Cem", "Dora", "Eli"]).seed(3));
    let (mut hidden, mut own, mut opened) = (0, 0, 0);
    let mut closed: Vec<Id> = Vec::new();
    // What everybody has seen keeps its face while it is turned over, and until the picture after that.
    let mut turning: Vec<Id> = Vec::new();
    for _ in 0..most {
        app.update();
        let mut shown = app.world_mut().query::<(&Shown, &Dressed, Has<Gliding>)>();
        let all: Vec<(Id, Option<What>, bool)> = shown.iter(app.world()).map(|one| (one.0 .0, one.1.shows(), one.2)).collect();
        let table = app.world().resource::<Table<G>>();
        let things = table.picture();
        for (id, read, glides) in all {
            if things.hides(Some(0), id) {
                assert!(read.is_none() || (glides || turning.contains(&id)) && !closed.contains(&id), "{:?} of {:?} can be read", things.what(id), things.spot(id));
                hidden += usize::from(matches!(things.spot(id), Spot::Hand(_)));
                if read.is_none() && !closed.contains(&id) { closed.push(id); }
            } else {
                assert_eq!(read, Some(things.what(id)), "{:?}", things.spot(id));
                opened += usize::from(closed.contains(&id));
                closed.retain(|one| *one != id);
                own += usize::from(things.spot(id) == Spot::Hand(0));
            }
            turning.retain(|one| *one != id);
            if glides { turning.push(id); }
        }
    }
    (hidden, own, opened)
}

#[test]
fn with_six_at_the_table_nobody_reads_the_hand_of_his_neighbour() {
    for (hidden, own, opened) in [nobody_reads::<deals::Highest>(1500), nobody_reads::<bag::Rules>(1500)] {
        assert!(hidden > 1000 && own > 100 && opened > 5, "{hidden} {own} {opened}");
    }
}

/// A window that is nowhere, a camera at the seat, and a mouse.
struct Mouse(App);

impl Mouse {
    fn new<G: Game>(start: Start) -> Self {
        let mut app = app::<G>(steady());
        app.init_resource::<ButtonInput<MouseButton>>();
        app.world_mut().spawn((Window { resolution: (1280, 720).into(), ..default() }, bevy::window::PrimaryWindow));
        app.world_mut().resource_mut::<Table<G>>().begin(start);
        run(&mut app, 12.0);
        let place = app.world().resource::<Place>().clone();
        let mut camera = Camera::default();
        camera.computed.clip_from_view = Mat4::perspective_infinite_reverse_rh(place.sight.to_radians(), 1280.0 / 720.0, 0.1);
        camera.computed.target_info = Some(bevy::camera::RenderTargetInfo { physical_size: UVec2::new(1280, 720), scale_factor: 1.0 });
        let eyes = place.eyes(0);
        app.world_mut().spawn((camera, TableCamera, eyes, GlobalTransform::from(eyes)));
        Mouse(app)
    }
    /// Where something of the world is in the picture.
    fn at(&mut self, there: Vec3) -> Vec2 {
        let mut camera = self.0.world_mut().query::<(&Camera, &GlobalTransform)>();
        let (camera, at) = camera.single(self.0.world()).expect("there is one");
        camera.world_to_viewport(at, there).expect("it is in the picture")
    }
    fn go(&mut self, to: Option<Vec2>) {
        let mut window = self.0.world_mut().query::<&mut Window>();
        window.single_mut(self.0.world_mut()).expect("there is one").set_cursor_position(to);
        self.step();
    }
    fn button(&mut self, down: bool) {
        let mut mouse = self.0.world_mut().resource_mut::<ButtonInput<MouseButton>>();
        if down { mouse.press(MouseButton::Left) } else { mouse.release(MouseButton::Left) }
        self.step();
    }
    fn step(&mut self) {
        self.0.update();
        self.0.world_mut().resource_mut::<ButtonInput<MouseButton>>().clear();
    }
    fn count<G: Game>(&self) -> usize {
        self.0.world().resource::<Table<G>>().round().map_or(0, |round| round.count())
    }
}

#[test]
fn a_card_is_played_when_the_button_comes_up() {
    type G = deals::Highest;
    let new = || {
        let mut mouse = Mouse::new::<G>(Start::against(&["Mia"]).seed(3));
        let mut shown = mouse.0.world_mut().query::<(&Shown, &Transform)>();
        let things = mouse.0.world().resource::<Table<G>>().picture().clone();
        let mut cards: Vec<Vec3> = shown.iter(mouse.0.world()).filter(|one| things.spot(one.0 .0) == Spot::Hand(0)).map(|one| one.1.translation).collect();
        cards.sort_by(|one, other| one.x.total_cmp(&other.x));
        let cards: Vec<Vec2> = cards.into_iter().map(|at| mouse.at(at)).collect();
        assert_eq!((cards.len(), mouse.count::<G>()), (3, 0));
        let table = mouse.0.world().resource::<Place>().top;
        let middle = mouse.at(table);
        (mouse, cards, middle)
    };
    // A click: nothing happens while the button is down.
    let (mut mouse, cards, middle) = new();
    mouse.go(Some(cards[2]));
    mouse.button(true);
    assert_eq!(mouse.count::<G>(), 0, "the button is still down");
    mouse.button(false);
    assert_eq!(mouse.count::<G>(), 1);
    // Drawn out onto the table it is played there.
    let (mut mouse, cards, _) = new();
    mouse.go(Some(cards[0]));
    mouse.button(true);
    mouse.go(Some(middle));
    assert!(mouse.0.world().resource::<Pointing>().carried.is_some() && mouse.count::<G>() == 0, "the card follows the hand");
    mouse.button(false);
    assert_eq!(mouse.count::<G>(), 1);
    // Out onto the table and back again, and out of the window: that was only a thought.
    for way in [[Some(middle), Some(cards[1])], [Some(middle), None]] {
        let (mut mouse, cards, _) = new();
        mouse.go(Some(cards[0]));
        mouse.button(true);
        way.into_iter().for_each(|to| mouse.go(to));
        mouse.button(false);
        mouse.go(Some(middle));
        assert_eq!(mouse.count::<G>(), 0, "{way:?}");
        assert!(mouse.0.world().resource::<Pointing>().carried.is_none());
        // And the next click plays as ever.
        mouse.go(Some(cards[2]));
        mouse.button(true);
        mouse.button(false);
        assert_eq!(mouse.count::<G>(), 1);
    }
}

#[test]
fn a_move_is_kept_while_the_card_still_flies() {
    let mut app = app::<deals::Highest>(steady());
    app.world_mut().resource_mut::<Table<deals::Highest>>().begin(Start::against(&["Mia"]).seed(3));
    run(&mut app, 12.0);
    let mut table = app.world_mut().resource_mut::<Table<deals::Highest>>();
    assert_eq!(table.unsaved(0), None, "nothing was played yet");
    assert!(table.play(0) && table.busy());
    let line = table.unsaved(0).expect("the move is made");
    assert_eq!(table.unsaved(1), None);
    table.begin(Start::against(&["Mia"]).seed(9));
    table.go_on(&line).expect("it is a good line");
    assert_eq!(table.round().map(|round| round.count()), Some(1));
}

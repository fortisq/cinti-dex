//! Chess and draughts: the rules against the published numbers, and the opponent that looks ahead.
extern crate table_core as dex_table;
use table_core::*;

#[path = "games/chess.rs"]
mod chess;
#[path = "games/draughts.rs"]
mod draughts;

/// How many lines of so many moves there are.
fn lines<G: Game>(game: &G, depth: usize) -> usize {
    let moves = game.moves();
    if depth < 2 {
        return moves.len();
    }
    moves.iter().map(|mv| {
        let mut then = game.clone();
        then.play(mv, &mut Luck::new(0));
        lines(&then, depth - 1)
    }).sum()
}
fn from<G: Game>(level: &str) -> G {
    let mut game = G::begin(&Start::against(&["Pip"]).level(level), &mut Luck::new(1));
    game.things_mut().note_steps(false);
    game
}

#[test]
fn chess_has_as_many_lines_as_it_should() {
    // The published numbers for the beginning and for the positions everybody tests with: castling, en passant, promotion.
    let known: [(&str, &[usize]); 6] = [
        ("", &[20, 400, 8_902, 197_281]),
        ("r3k2r/p1ppqpb1/bn2pnp1/3PN3/1p2P3/2N2Q1p/PPPBBPPP/R3K2R w KQkq -", &[48, 2_039, 97_862]),
        ("8/2p5/3p4/KP5r/1R3p1k/8/4P1P1/8 w - -", &[14, 191, 2_812, 43_238]),
        ("r3k2r/Pppp1ppp/1b3nbN/nP6/BBP1P3/q4N2/Pp1P2PP/R2Q1RK1 w kq -", &[6, 264, 9_467]),
        ("rnbq1k1r/pp1Pbppp/2p5/8/2B5/8/PPP1NnPP/RNBQK2R w KQ -", &[44, 1_486, 62_379]),
        ("r4rk1/1pp1qppp/p1np1n2/2b1p1B1/2B1P1b1/P1NP1N2/1PP1QPPP/R4RK1 w - -", &[46, 2_079, 89_890]),
    ];
    for (level, numbers) in known {
        let game: chess::Rules = from(level);
        for (depth, number) in numbers.iter().enumerate() {
            assert_eq!(lines(&game, depth + 1), *number, "{level} after {} moves", depth + 1);
        }
    }
}

#[test]
fn draughts_has_as_many_lines_as_it_should() {
    let game: draughts::Rules = from("");
    for (depth, number) in [7, 49, 302, 1_469, 7_361, 36_768, 179_740].into_iter().enumerate() {
        assert_eq!(lines(&game, depth + 1), number, "after {} moves", depth + 1);
    }
}

fn field(name: &str) -> usize {
    (0..64).find(|field| Grid::new(8, 8).name(*field) == name).expect("a field of the board")
}
/// Moves a piece as a hand does it: touch it, touch where it goes.
fn drag<G: Game>(round: &mut Round<G>, from: &str, to: &str) -> Picked {
    round.let_go();
    round.touch(Touch::Spot(Spot::Field(field(from))));
    round.touch(Touch::Spot(Spot::Field(field(to))))
}
fn chess(level: &str) -> Round<chess::Rules> {
    Round::new(Start::people(&["Ann", "Ben"]).level(level))
}

#[test]
fn how_a_game_of_chess_ends() {
    let mut round = chess("");
    for (from, to) in [("f2", "f3"), ("e7", "e5"), ("g2", "g4"), ("d8", "h4")] {
        assert_eq!(drag(&mut round, from, to), Picked::Played);
    }
    assert_eq!((round.end(), round.verdict()), (Some(End::won([1])), Some("Ben wins".into())));
    assert_eq!(round.log().last().map(|line| line.text.as_str()), Some("moved the queen to h4, mate"));
    let over = |level: &str| chess(level).end();
    assert_eq!(over("7k/5Q2/6K1/8/8/8/8/8 b - -"), Some(End::Draw), "no move and no check is a draw");
    assert_eq!(over("4k3/8/8/8/8/8/8/3BK3 w - -"), Some(End::Draw), "nobody can win with a bishop");
    assert_eq!(over("4k3/8/8/8/8/8/P7/4K3 w - -"), None);
    let mut round = chess("4k3/8/8/8/8/8/8/R3K3 w - - 99 80");
    drag(&mut round, "a1", "a2");
    assert_eq!(round.end(), Some(End::Draw), "fifty moves of each without taking anything");
    let mut round = chess("");
    for (from, to) in [("g1", "f3"), ("g8", "f6"), ("f3", "g1"), ("f6", "g8")].repeat(2) {
        assert_eq!(round.end(), None);
        drag(&mut round, from, to);
    }
    assert_eq!(round.end(), Some(End::Draw), "the third time the same position");
}

#[test]
fn castling_and_a_pawn_that_becomes_something() {
    let mut round = chess("r3k2r/8/8/8/8/8/8/R3K2R w KQkq -");
    round.take_steps();
    assert_eq!(drag(&mut round, "e1", "g1"), Picked::Played);
    assert_eq!((round.take_steps().len(), round.log()[0].text.as_str()), (2, "castled"), "the rook goes along");
    assert_eq!(drag(&mut round, "e8", "g8"), Picked::No("That is not possible now".into()), "not across an attacked field");
    assert_eq!(drag(&mut round, "e8", "c8"), Picked::Played);

    let mut round = chess("8/P6k/8/8/8/8/8/K7 w - -");
    assert_eq!(drag(&mut round, "a7", "a8"), Picked::More);
    assert_eq!(round.lit(), ["Queen", "Rook", "Bishop", "Knight"].map(Touch::Button));
    assert_eq!(round.touch(Touch::Button("Knight")), Picked::Played);
    assert_eq!(round.log()[0].text, "moved the pawn to a8, now a knight");

    // Why a click does nothing.
    let mut round = chess("4k3/8/8/8/7b/8/5P2/4K2R w K -");
    assert_eq!(round.touch(Touch::Spot(Spot::Field(field("h4")))), Picked::No("That is not your piece".into()));
    assert_eq!(round.touch(Touch::Spot(Spot::Field(field("f2")))), Picked::No("That piece cannot move now".into()), "the king would be in check");
}

#[test]
fn draughts_takes_all_in_one_go() {
    let mut round = Round::<draughts::Rules>::new(Start::people(&["Ann", "Ben"]));
    for (from, to) in [("c3", "d4"), ("b6", "a5"), ("d4", "c5")] {
        assert_eq!(drag(&mut round, from, to), Picked::Played);
    }
    assert_eq!(round.task(), "You must take");
    assert_eq!(round.touch(Touch::Spot(Spot::Field(field("h6")))), Picked::No("Another piece can take, and it must".into()));
    assert_eq!(drag(&mut round, "d6", "b4"), Picked::Played);
    assert_eq!(round.log().last().map(|line| line.text.as_str()), Some("took 1 on the way to b4"));
    assert_eq!((round.game().points(1), round.moves().len()), (Some(1), 1), "and is taken itself");
}

#[test]
fn taking_back_goes_over_the_answer_of_the_computer() {
    let mut round = Round::<chess::Rules>::new(Start::against(&["Pip"]).strength(Strength::Easy));
    let before = round.game().things().clone();
    drag(&mut round, "e2", "e4");
    assert_eq!(round.next(), Next::Computer(1));
    assert!(round.can_take_back(), "also while the other one thinks");
    let answer = round.thinker().think();
    round.play(answer);
    assert!(round.take_back());
    assert!(round.game().things() == &before && round.next() == Next::Person(0) && round.log().is_empty() && !round.can_take_back());
    drag(&mut round, "d2", "d4");
    let answer = round.thinker().think();
    round.play(answer);
    drag(&mut round, "c2", "c4");
    assert!(round.take_back() && round.count() == 2 && round.take_back() && round.count() == 0, "move by move to the beginning");
}

#[test]
fn it_sees_mate() {
    for (level, moves) in [("6k1/5ppp/8/8/8/8/8/K2R4 w - -", 1), ("r1bq2r1/b4pk1/p1pp1p2/1p2pP2/1P2P1PB/3P4/1PPQ2P1/R3K2R w - -", 3)] {
        let mut round = Round::<chess::Rules>::new(Start::people(&["Ann", "Ben"]).level(level));
        for _ in 0..moves {
            let number = Thinker::new(round.game(), Strength::Strong, 1).think();
            round.play(number);
        }
        assert_eq!(round.end(), Some(End::won([0])), "{level}: {:?}", round.log());
    }
}

#[test]
fn it_thinks_in_small_steps() {
    let round = chess("r1bq1rk1/pp2bppp/2n1pn2/3p4/2PP4/2N1BN2/PP3PPP/R2QKB1R w KQ -");
    let thinker = || Thinker::new(round.game(), Strength::Strong, 5).quick();
    let mut slowly = thinker();
    let mut steps = 1;
    let answer = loop {
        let now = slowly.best();
        assert!(now < round.moves().len(), "somebody who cannot wait gets a legal move at any time");
        if let Some(number) = slowly.step(100) {
            break number;
        }
        steps += 1;
    };
    assert!(steps > 20 && answer == thinker().think(), "small steps or one large one: the same answer after {steps} steps");
}

/// How much a move gives away at once: what the other side can take with its next move and could not before.
fn slips(level: &str, choose: impl Fn(&chess::Rules, u64) -> usize, count: u64) -> (f32, f32) {
    let (mut large, mut sum, mut looked) = (0, 0.0, 0);
    for seed in 0..count {
        let mut luck = Luck::new(seed);
        let mut game: chess::Rules = from(level);
        for _ in 0..8 + luck.below(20) {
            let moves = game.moves();
            if game.end().is_some() { break }
            game.play(&moves[luck.below(moves.len())], &mut luck);
        }
        let moves = game.moves();
        if game.end().is_some() || moves.len() < 5 { continue }
        let me = game.turn();
        // The worst that can come at once, for each move.
        let after: Vec<f32> = moves.iter().map(|mv| {
            let mut then = game.clone();
            then.play(mv, &mut luck);
            if then.end().is_some() { return then.end().map_or(0.0, |end| end.result(me)) }
            then.moves().iter().map(|mv| { let mut last = then.clone(); last.play(mv, &mut Luck::new(0)); last.worth(me) }).fold(1.0, f32::min)
        }).collect();
        let best = after.iter().copied().fold(-1.0, f32::max);
        let lost = (best - after[choose(&game, seed)]) * 40.0; // in pawns
        looked += 1;
        sum += lost.min(10.0);
        large += (lost > 2.5) as usize;
    }
    (sum / looked as f32, large as f32 / looked as f32)
}

#[test]
fn the_weak_one_makes_mistakes_and_no_nonsense() {
    let by = |strength: Strength| slips("", move |game, seed| Thinker::new(game, strength, seed).quick().think(), 150);
    let chance = slips("", |game, seed| Luck::new(seed).below(game.moves().len()), 150);
    let [easy, middle, strong] = Strength::ALL.map(by);
    println!("pawns given away with a move, and how often a whole piece: by chance {chance:?}, easy {easy:?}, middle {middle:?}, strong {strong:?}");
    assert!(easy.0 < 0.5 * chance.0 && easy.1 < 0.4 * chance.1, "easy plays like chance: {easy:?} {chance:?}");
    assert!(middle.0 < easy.0 && strong.0 < easy.0 && strong.1 < easy.1);
}

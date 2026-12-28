# table: a game at a table, from its rules alone

Write one struct with the rules. People, dealing, click and drag, lit moves, opponents, two people at one PC, taking back, saving, the end and the test player come from here: no own screen, camera, `play_rounds` or `flow.won`.

`src/game.rs`:

```rust
use bevy::prelude::*;
use dex_table::*;
mod rules;
pub struct GamePlugin;
impl Plugin for GamePlugin {
    fn build(&self, app: &mut App) {
        dex_table::play_at_table!(app, rules::Rules, |_level| Start::against(&["Pip"]));
    }
}
#[test]
fn the_rules_hold() {
    let report = prove::<rules::Rules>(&Start::against(&["Pip"]), &Proof { most_minutes: 15.0, ..Proof::default() });
    assert!(report.fine(), "{report}");
}
```

Who plays: `Start::solo()` a puzzle, `Start::against(&["Pip", "Nell"])` the computer, `Start::people(&["Ann", "Ben"])` two at one PC, `.house("the bank")` a dealer who only follows the rules (last seat), `.in_turn()` every round somebody else begins (`start.first`). Seed, strength, language and `start.level` (`flow.level().data`) are filled in.

Finished: `chess`, `draughts`, `whist`, `rummy`, `eights`, `old_maid`, `blackjack`, `ludo`. Take one with `#[path = "../systems/table/crates/table_core/tests/games/chess.rs"] mod rules;` in `src/game.rs`.

`src/game/rules.rs`, a whole memory game:

```rust
use dex_table::*;

const GRID: Grid = Grid::new(6, 4);

#[derive(Clone, Copy, Debug, PartialEq)]
enum Part { First, Second(Id), Both(Id, Id) }

#[derive(Clone, Debug, PartialEq)]
pub enum Move { Open(Id), Take, TurnBack }

#[derive(Clone)]
pub struct Rules { things: Things, turns: Turns<Part> }

impl Game for Rules {
    type Move = Move;
    const PICTURES: &'static [&'static str] = &["cat", "dog", "fox", "owl", "bee", "fish", "tree", "sun", "moon", "boat", "key", "bell"];
    const RULES: &'static [&'static str] = &["Turn up two cards.", "Two equal ones are yours, and you go on.", "Whoever has the most pairs wins."];
    fn board() -> Board { Board::Grid(GRID) }

    fn begin(start: &Start, luck: &mut Luck) -> Self {
        let mut things = Things::new();
        things.add_cards((0..24).map(|n| Card::own(n / 2)), Spot::Pile(0));
        things.shuffle(Spot::Pile(0), luck);
        for field in 0..GRID.len() {
            if let Some(id) = things.top(Spot::Pile(0)) { things.go_as(id, Spot::Field(field), Seen::Nobody); }
        }
        Rules { things, turns: Turns::new(start.seats(), start.first, Part::First) }
    }
    fn things(&self) -> &Things { &self.things }
    fn things_mut(&mut self) -> &mut Things { &mut self.things }
    fn turn(&self) -> Seat { self.turns.now() }

    fn moves(&self) -> Vec<Move> {
        let open = match self.turns.part() {
            Part::Both(one, two) if self.things.card(one) == self.things.card(two) => return vec![Move::Take],
            Part::Both(..) => return vec![Move::TurnBack],
            Part::Second(id) => Some(id),
            Part::First => None,
        };
        let lies = |id: &Id| matches!(self.things.spot(*id), Spot::Field(_)) && Some(*id) != open;
        self.things.ids().filter(lies).map(Move::Open).collect()
    }
    fn play(&mut self, mv: &Move, _luck: &mut Luck) {
        match (mv, self.turns.part()) {
            (Move::Open(id), part) => {
                self.things.open(*id);
                self.turns.go(if let Part::Second(one) = part { Part::Both(one, *id) } else { Part::Second(*id) });
            }
            (Move::Take, Part::Both(one, two)) => {
                for id in [one, two] { self.things.go(id, Spot::Side(self.turns.now())); }
                self.turns.go(Part::First);
            }
            (_, Part::Both(one, two)) => {
                for id in [one, two] { self.things.close(id); }
                self.turns.next(Part::First);
            }
            _ => {}
        }
    }
    fn end(&self) -> Option<End> {
        let pairs: Vec<i32> = (0..self.turns.seats()).filter_map(|seat| self.points(seat)).collect();
        let most = pairs.iter().copied().max()?;
        let best: Vec<Seat> = (0..pairs.len()).filter(|seat| pairs[*seat] == most).collect();
        (pairs.iter().sum::<i32>() == 12).then(|| if best.len() == pairs.len() && best.len() > 1 { End::Draw } else { End::won(best) })
    }
    fn gesture(&self, mv: &Move) -> Gesture {
        if let Move::Open(id) = mv { Gesture::click(*id) } else { Gesture::by_itself() }
    }
    fn say(&self, mv: &Move, _after: &Self, _who: &Names) -> String {
        match mv {
            Move::Open(id) => format!("turned up the {}", Self::PICTURES[self.things.card(*id).rank as usize]),
            Move::Take => "took the pair".into(),
            Move::TurnBack => String::new(),
        }
    }
    fn task(&self, _who: &Names) -> String {
        if self.turns.is(Part::First) { "Turn up a card" } else { "Find the other one" }.into()
    }
    fn points(&self, seat: Seat) -> Option<i32> { Some(self.things.count(Spot::Side(seat)) as i32 / 2) }
    fn worth(&self, seat: Seat) -> f32 {
        let others = (0..self.turns.seats()).filter(|one| *one != seat).filter_map(|one| self.points(one)).max().unwrap_or(0);
        (self.points(seat).unwrap_or(0) - others) as f32 / 12.0
    }
}
```

## The parts

- `Things` is all that lies there. Put it out in `begin`: `add_cards(Card::deck(), spot)`, `add_piece(kind, side, spot)` (numbers in `PIECES`, `SIDES`), `add(What::Die(1), spot)`. Move with `go`, `go_as` (says who sees it), `go_under`, `deal`, `deal_hands(from, seats, first, each)`, `gather`; also `open`, `close`, `shuffle`, `roll(die, luck)`, `change`, `pay(from, to, chips)` (`None` is the bank). Ask with `at` (bottom first), `top`, `count`, `card`, `piece(field)`, `die`, `chips`, `spot`.
- `Spot`: `Field(n)`, `Hand(seat)` (only its owner sees it), `Front(seat, group)` open before a seat (trick, set, bet), `Pile(n)` in the middle (0 is the closed stock; dice lie at a pile too), `Side(seat)` (won, own chips), `Away`.
- `Grid`: field 0 is near left, `step(field, right, away)`, `ray` to the edge. `Board::Points(list)` for tracks, `fn paint` for colours.
- `Turns<Part>`: `now`, `part`, `go(part)`, `next(part)`, `next_of(part, |seat| still_plays)`, `give(seat, part)`.
- `Gesture`: `click(id)`, `click_spot(spot)`, `drag(id, spot)`, `path(id, spots)` for jumps, `several(&ids, "Lay down")`, `button("Stand")`, `.then(Touch::Button("Queen"))`. No two legal moves with the same touches. `by_itself()`: what one should see first: a trick is taken.
- `End::won([seat])`, `End::lost([seat])`, `End::Draw`; partners win both.

## What makes it a good game

- `moves` is never empty while `end` is `None`: who can do nothing passes. A round needs a limit.
- Several deals to 50 points are one round: count, then a person deals with `Gesture::button("Next deal")` (see `eights`), and `end` only then.
- All chance comes from `luck`. What is hidden stands only in `things`: opponents get it mixed.
- All choose at once: each lays `go_as(id, Spot::Front(seat, 0), Seen::Nobody)`, then a `by_itself()` move does `open`. Never keep a choice in a field.
- `worth` (how it stands for a seat, -1 to 1, after every move) makes the opponents good. `could_be`: who did not follow hearts has none.
- `fancies(mv)`, -1 to 1, is a manner: Mia saves her eights. Never in `worth` or `moves`; no strength of your own.
- `why_not(seat, touch, who)`: a short sentence, "You must follow hearts".
- `say` fits "you" and "Nell": "rolled a 5", "eine 5 gewürfelt". Never a hidden card.
- Puzzles: what counts lies in `things` or stands in `task`; a line of text a level, each with a test `solve::<Rules>(&start, 200_000)`.
- Pure luck has `duels: 0` in its proof.

## How it looks

There: room, table, boards, two decks, dice, chips, pieces (king, queen, rook, bishop, knight, pawn, man, stone, cross, ring, meeple, block; "7" or "spy" is written on a tile). Your models go first: the cast in order at the seats 1, 2.., `table`, `chair`, `wall`, `window`, `floor`, `board`, `die`, `chip`, pieces as `white-queen` or `queen`. The others stand along the walls, small ones on the table. Draw or place none. `assets/table/<name>.png` for `PICTURES` gets a frame.

Fourth part: `TablePlugin::<rules::Rules>::new().look(Look { cloth: Some(Color::NONE), ..default() })`; also `faces`, `lamp`, `room`, `around`, `pace`.

Moves have their sounds: add none. Filled: `table_turn`, `table_points`, `table_moves`, `table_buttons`, `strength_now`, on the pages of the end `victory_why`, `_moves`, `_time`, `_points`; the button `two_people` and the slider `card_size` work. Space and Z are taken.

Your system reads `Res<Table<rules::Rules>>`; `table.round()` has `game()`, `turn()`, `end()`. `TableNews::Moved` tells every move.

## A game that already has its own

The old rules become `impl Game`; own rounds, camera, hand, opponents, turns and saving go. `kit_card_deck` becomes `Things`, `kit_turn_order` `Turns<Part>`, `kit_hidden_card_bot` `worth` and `could_be`, own clicks `gesture`.

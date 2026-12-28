//! What the host writes on its screen, and what its buttons order. Plain words and numbers: neither knows the rules.
use crate::{Person, Place, Table};
use bevy::prelude::*;
use table_core::{word, Game, Next, Seat, Spot, Things, Touch, What, Who};

/// Something happened. The host shows it once.
#[derive(Message, Clone, Debug, PartialEq)]
pub enum TableNews {
    /// A line for the list of moves.
    Moved { seat: Seat, who: String, text: String },
    /// Why a click did nothing, in one short sentence.
    Refused(String),
    TookBack,
    /// The round is over: `TableScreen::ended` says how.
    Over,
}

/// A button of the host's screen.
#[derive(Message, Clone, Debug, PartialEq)]
pub enum TableOrder {
    /// One of `TableScreen::buttons`.
    Button(String),
    TakeBack,
    /// What moves now goes quickly.
    Skip,
    /// The next person sits there now.
    Ready,
}

/// What stands on the screen now.
#[derive(Resource, Clone, Debug, Default, PartialEq)]
pub struct TableScreen {
    /// Whose turn it is: "Your turn", "Nell is thinking".
    pub headline: String,
    /// What to do now: "Draw a card from Nell".
    pub task: String,
    pub seats: Vec<SeatLine>,
    /// "Stand", "Queen".
    pub buttons: Vec<String>,
    pub can_take_back: bool,
    /// Somebody else sits down: only this question is on the screen until `TableOrder::Ready`.
    pub hand_over: bool,
    /// How many moves were played, and how many of them the list of moves tells: a trick that is taken by itself is none.
    pub moves: usize,
    pub lines: usize,
    /// How many people at this PC play.
    pub persons: usize,
    /// A deal is counted, and somebody at this PC says when it goes on: the only button there is deals the next one.
    pub dealt: Option<DealOver>,
    pub ended: Option<Ended>,
}

/// What a deal has brought, in a round of several.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct DealOver {
    /// Empty when nobody got a point.
    pub winner: String,
    pub points: i32,
    /// How many cards the others still hold.
    pub cards: usize,
}

/// One player beside the table.
#[derive(Clone, Debug, Default, PartialEq)]
pub struct SeatLine {
    pub name: String,
    pub points: Option<i32>,
    pub turn: bool,
    /// How many cards are in his hand when one does not see them: that everybody at a table can count.
    pub cards: Option<usize>,
    /// Above the head, for a name in the world.
    pub at: Vec3,
}

#[derive(Clone, Debug, PartialEq)]
pub struct Ended {
    /// `None`: nobody or everybody at this PC has won, or it was a draw.
    pub won: Option<bool>,
    pub draw: bool,
    pub line: String,
}

pub(crate) fn take_orders<G: Game>(mut orders: MessageReader<TableOrder>, mut table: ResMut<Table<G>>) {
    for order in orders.read() {
        match order {
            TableOrder::Button(words) => {
                let button = table.lit().into_iter().find(|touch| matches!(touch, Touch::Button(one) if one == words));
                if let Some(button) = button {
                    table.touch(button);
                }
            }
            TableOrder::TakeBack => {
                table.take_back();
            }
            TableOrder::Skip => table.skip(),
            TableOrder::Ready => table.ready(),
        }
    }
}

/// The cards in a hand of which the one who looks does not see all.
pub(crate) fn hidden_cards(things: &Things, seat: Seat, eyes: Option<Seat>) -> Option<usize> {
    let cards: Vec<_> = things.at(Spot::Hand(seat)).into_iter().filter(|id| matches!(things.what(*id), What::Card(_))).collect();
    let hidden = eyes != Some(seat) && cards.iter().any(|id| eyes.is_none_or(|eyes| !things.sees(eyes, *id)));
    hidden.then_some(cards.len())
}

/// "you" begins a line of its own here.
fn capital(name: &str) -> String {
    let mut signs = name.chars();
    signs.next().map_or(String::new(), |first| first.to_uppercase().chain(signs).collect())
}

/// A name above a tall head would hang above the picture: it comes down to the upper edge.
fn in_sight(place: &Place, at: Vec3) -> Vec3 {
    let Some(eyes) = place.eyes.map(|seat| place.eyes(seat)) else { return at };
    let seen = eyes.rotation.inverse() * (at - eyes.translation);
    let most = -seen.z * (place.sight * 0.5).to_radians().tan() * 0.93;
    if seen.z > -0.1 || seen.y < most { at } else { eyes.translation + eyes.rotation * seen.with_y(most) }
}

/// "Next deal", "Next round", "Deal again": and not "Pass", which is alone sometimes too.
fn deals(words: &str) -> bool {
    let words = words.to_lowercase();
    ["next", "deal", "nächst", "neu geben", "neue runde"].iter().any(|word| words.contains(word))
}

/// The points at the beginning of this deal, and after how many moves the last one was counted.
#[derive(Default)]
pub(crate) struct Deal {
    points: Vec<i32>,
    counted: Option<usize>,
}

impl Deal {
    fn over<G: Game>(&mut self, table: &Table<G>) -> Option<DealOver> {
        let round = table.round()?;
        let seats = 0..round.start().seats();
        let points: Vec<i32> = seats.clone().map(|seat| round.game().points(seat).unwrap_or(0)).collect();
        if round.count() == 0 || self.points.len() != points.len() {
            *self = Deal { points, counted: None };
            return None;
        }
        if table.busy() || round.end().is_some() || !matches!(&table.lit()[..], [Touch::Button(words)] if deals(words)) {
            // Dealt anew. Whoever took the last move back is still in the same deal.
            if self.counted.take().is_some_and(|moves| round.count() > moves) {
                self.points = points;
            }
            return None;
        }
        self.counted = Some(round.count());
        let gained: Vec<i32> = points.iter().zip(&self.points).map(|(now, before)| now - before).collect();
        let best = (0..gained.len()).rev().max_by_key(|seat| gained[*seat]).filter(|seat| gained[*seat] > 0);
        Some(DealOver {
            winner: best.map_or(String::new(), |seat| capital(round.names().of(seat))),
            points: best.map_or(0, |seat| gained[seat]),
            cards: seats.map(|seat| round.game().things().count(Spot::Hand(seat))).sum(),
        })
    }
}

pub(crate) fn tell<G: Game>(mut table: ResMut<Table<G>>, mut deal: Local<Deal>, place: Res<Place>, people: Query<&Person>, mut screen: ResMut<TableScreen>, mut news: MessageWriter<TableNews>) {
    if !table.news.is_empty() {
        news.write_batch(std::mem::take(&mut table.news));
    }
    let dealt = deal.over(&table);
    let Some(round) = table.round() else { return };
    // The rules are a move ahead of the picture: whose hand still moves is the one who plays.
    let acts = round.log().last().map(|line| line.seat).filter(|seat| table.busy() && round.start().players.get(*seat).is_some_and(|player| player.who != Who::Person));
    let turn = acts.unwrap_or(round.turn());
    let ended = round.end().filter(|_| !table.busy()).map(|end| {
        let won: Vec<bool> = (0..round.start().seats()).filter(|seat| round.start().players[*seat].who == Who::Person).map(|seat| end.result(seat) > 0.5).collect();
        let won = match won[..] {
            _ if end == table_core::End::Draw => None,
            [me] => Some(me),
            // Several people, and the computer has beaten all of them.
            [_, ..] if !won.contains(&true) => Some(false),
            _ => None,
        };
        Ended { won, draw: end == table_core::End::Draw, line: round.verdict().unwrap_or_default() }
    });
    let now = TableScreen {
        headline: match acts {
            _ if round.end().is_some() && ended.is_none() => screen.headline.clone(),
            _ if table.dealing() => word("dealing", round.start().lang).to_string(),
            Some(seat) => word("not_your_turn", round.start().lang).replace("{}", round.names().of(seat)),
            None => round.headline(),
        },
        task: if table.busy() { String::new() } else { round.task() },
        seats: (0..round.start().seats()).map(|seat| SeatLine {
            name: capital(round.names().of(seat)),
            points: round.game().points(seat),
            turn: seat == turn && ended.is_none() && !table.dealing(),
            cards: hidden_cards(table.picture(), seat, place.eyes),
            at: in_sight(&place, people.iter().find(|one| one.seat == seat).and_then(|one| one.crown).unwrap_or(place.edge(seat) + place.turned(seat) * Vec3::new(0.0, 0.69, 0.24))),
        }).collect(),
        buttons: table.lit().into_iter().filter_map(|touch| if let Touch::Button(words) = touch { Some(words.to_string()) } else { None }).collect(),
        can_take_back: !table.busy() && round.end().is_none() && round.can_take_back(),
        hand_over: !table.busy() && matches!(round.next(), Next::HandOver(_)),
        moves: round.count(),
        lines: round.log().len(),
        persons: round.start().persons(),
        dealt,
        ended,
    };
    screen.set_if_neq(now);
}

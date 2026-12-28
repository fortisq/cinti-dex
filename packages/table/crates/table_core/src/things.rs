//! Everything that lies on the table, in one list: cards, pieces, dice, and chips as amounts. A thing lies at a spot.
//! Who may see it follows from the spot. What was done is noted as steps, and the picture shows them one after the other.
use crate::game::bit;
use crate::{Card, Luck, Seat};

/// The number of a thing. It stays the same as long as the thing is on the table and never tells what the thing is.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub struct Id(pub u16);

/// Where a thing lies. Where that is on the picture, the picture knows.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub enum Spot {
    /// A field of the board.
    Field(usize),
    /// In the hand of a seat, or under its cup. Only it sees them: cards, tiles and dice.
    Hand(Seat),
    /// Open in front of a seat, in groups: the card of a trick, a set that was laid down, a bet.
    Front(Seat, usize),
    /// A place in the middle: a pile of cards, a bag of tiles, the dice. Cards and pieces at pile 0, the stock, lie face down, at all others open.
    Pile(usize),
    /// Beside a seat: what it has won or taken, and its chips.
    Side(Seat),
    /// Out of the game, not in the picture.
    Away,
}

impl Spot {
    pub fn owner(self) -> Option<Seat> {
        match self {
            Spot::Hand(seat) | Spot::Front(seat, _) | Spot::Side(seat) => Some(seat),
            _ => None,
        }
    }
}

/// Who sees what a thing is. When the game says nothing else: what is in a hand only its owner, a card or a piece in pile 0
/// nobody, a card that is away nobody, everything else everybody.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub enum Seen {
    All,
    Owner,
    Nobody,
}

/// `kind` is a place in `Game::PIECES`, `side` one in `Game::SIDES`.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub struct Piece {
    pub kind: u8,
    pub side: u8,
}

/// What a thing is.
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, PartialOrd, Ord)]
pub enum What {
    Card(Card),
    Piece(Piece),
    /// A die and the number it shows.
    Die(u8),
}

/// One thing that happened, for the picture and the sounds. `Things::follow` does the same to another table.
#[derive(Clone, Debug, PartialEq)]
pub enum Step {
    /// It was not there before.
    Add { id: Id, what: What, spot: Spot, seen: Seen },
    /// It moved. `under`: to the bottom of the pile.
    Go { id: Id, from: Spot, to: Spot, seen: Seen, under: bool },
    /// It was turned over, or shown to more or fewer.
    Turn { id: Id, seen: Seen },
    /// It is something else now: a pawn became a queen.
    Change { id: Id, what: What },
    Roll { id: Id, shows: u8 },
    /// These were mixed, and this is what they are now.
    Shuffle { spot: Spot, now: Vec<(Id, What)> },
    /// Chips moved. `None`: from or to the bank.
    Pay { from: Option<Spot>, to: Option<Spot>, amount: u32 },
}

/// A spot in one number: a table is copied and searched thousands of times while an opponent thinks.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Place(u32);

impl Place {
    fn of(spot: Spot) -> Self {
        let (kind, seat, number) = match spot {
            Spot::Field(number) => (0, 0, number),
            Spot::Hand(seat) => (1, seat, 0),
            Spot::Front(seat, number) => (2, seat, number),
            Spot::Pile(number) => (3, 0, number),
            Spot::Side(seat) => (4, seat, 0),
            Spot::Away => (5, 0, 0),
        };
        Place(kind << 29 | (seat.min(0xFF) as u32) << 21 | number.min(0x1F_FFFF) as u32)
    }
    fn spot(self) -> Spot {
        let (seat, number) = ((self.0 >> 21 & 0xFF) as usize, (self.0 & 0x1F_FFFF) as usize);
        match self.0 >> 29 {
            0 => Spot::Field(number),
            1 => Spot::Hand(seat),
            2 => Spot::Front(seat, number),
            3 => Spot::Pile(number),
            4 => Spot::Side(seat),
            _ => Spot::Away,
        }
    }
    /// The number of the field, when it is one that has a place in the list of fields.
    fn field(self) -> Option<usize> {
        (self.0 < 4096).then_some(self.0 as usize)
    }
}

#[derive(Clone, Copy, Debug, PartialEq)]
struct Thing {
    place: Place,
    /// The larger, the nearer to the top.
    order: i32,
    /// When somebody touched it last, counted in steps.
    since: u32,
    what: What,
    seen: Seen,
    /// One bit for each seat that knows what this is, also when it is hidden now.
    known: u8,
    /// What was shuffled together has the same number. Hidden things of two decks are never taken for each other.
    deck: u8,
}

/// The table.
#[derive(Clone, Debug, Default)]
pub struct Things {
    all: Vec<Thing>,
    /// The upper thing on each field, and how many there are.
    fields: Vec<(u16, u16)>,
    chips: Vec<(Spot, u32)>,
    top: i32,
    bottom: i32,
    clock: u32,
    /// How often something left the board or became something else.
    loud: u32,
    steps: Option<Vec<Step>>,
}

/// The same things at the same spots in the same order.
impl PartialEq for Things {
    fn eq(&self, other: &Self) -> bool {
        let chips = |things: &Things| {
            let mut chips = things.chips.clone();
            chips.retain(|one| one.1 > 0);
            chips.sort();
            chips
        };
        self.all.len() == other.all.len()
            && self.all.iter().zip(&other.all).all(|(a, b)| (a.what, a.place, a.seen) == (b.what, b.place, b.seen))
            && self.ids().all(|id| self.place(id) == other.place(id))
            && chips(self) == chips(other)
    }
}

impl Things {
    /// An empty table. What is put out and dealt from now on is noted, so the picture can show it.
    pub fn new() -> Self {
        Things { steps: Some(Vec::new()), ..Self::default() }
    }

    // ---- laying them out ----

    /// Puts a new thing on the table.
    pub fn add(&mut self, what: What, spot: Spot) -> Id {
        let id = Id(self.all.len().min(u16::MAX as usize) as u16);
        self.do_step(Step::Add { id, what, spot, seen: usual(what, spot, Seen::All) });
        id
    }
    pub fn add_cards(&mut self, cards: impl IntoIterator<Item = Card>, spot: Spot) {
        for card in cards {
            self.add(What::Card(card), spot);
        }
    }
    pub fn add_piece(&mut self, kind: u8, side: u8, spot: Spot) -> Id {
        self.add(What::Piece(Piece { kind, side }), spot)
    }

    // ---- looking ----

    pub fn ids(&self) -> impl Iterator<Item = Id> + 'static {
        (0..self.all.len() as u16).map(Id)
    }
    pub fn len(&self) -> usize {
        self.all.len()
    }
    pub fn is_empty(&self) -> bool {
        self.all.is_empty()
    }
    /// What lies at a spot, the lowest first and the top one last; a hand from left to right.
    pub fn at(&self, spot: Spot) -> Vec<Id> {
        let place = Place::of(spot);
        let mut found: Vec<(i32, Id)> = self.all.iter().zip(0..).filter(|(thing, _)| thing.place == place).map(|(thing, n)| (thing.order, Id(n))).collect();
        found.sort_unstable();
        found.into_iter().map(|(_, id)| id).collect()
    }
    pub fn count(&self, spot: Spot) -> usize {
        let place = Place::of(spot);
        match place.field() {
            Some(field) => self.fields.get(field).map_or(0, |field| field.1 as usize),
            None => self.all.iter().filter(|thing| thing.place == place).count(),
        }
    }
    /// The one on top: the piece on a field, the open card of a pile.
    pub fn top(&self, spot: Spot) -> Option<Id> {
        let place = Place::of(spot);
        match place.field() {
            Some(field) => self.fields.get(field).filter(|field| field.1 > 0).map(|field| Id(field.0)),
            None => self.upper(place),
        }
    }
    fn upper(&self, place: Place) -> Option<Id> {
        self.all.iter().zip(0..).filter(|(thing, _)| thing.place == place).max_by_key(|(thing, _)| thing.order).map(|(_, n)| Id(n))
    }
    fn thing(&self, id: Id) -> Option<&Thing> {
        self.all.get(id.0 as usize)
    }
    /// The bottom one is 0.
    pub fn place(&self, id: Id) -> usize {
        self.thing(id).map_or(0, |me| self.all.iter().filter(|thing| thing.place == me.place && thing.order < me.order).count())
    }
    /// Where it lies. A thing that does not exist is `Away`.
    pub fn spot(&self, id: Id) -> Spot {
        self.thing(id).map_or(Spot::Away, |thing| thing.place.spot())
    }
    pub fn what(&self, id: Id) -> What {
        self.thing(id).map_or(What::Die(0), |thing| thing.what)
    }
    /// The card a thing is; a joker when it is no card.
    pub fn card(&self, id: Id) -> Card {
        if let What::Card(card) = self.what(id) { card } else { Card::JOKER }
    }
    /// The cards at a spot.
    pub fn cards(&self, spot: Spot) -> Vec<Card> {
        self.at(spot).into_iter().map(|id| self.card(id)).collect()
    }
    /// The piece on a field.
    pub fn piece(&self, field: usize) -> Option<Piece> {
        self.top(Spot::Field(field)).and_then(|id| if let What::Piece(piece) = self.what(id) { Some(piece) } else { None })
    }
    /// What a die shows.
    pub fn die(&self, id: Id) -> u8 {
        if let What::Die(shows) = self.what(id) { shows } else { 0 }
    }
    pub fn find(&self, what: What) -> Option<Id> {
        self.ids().find(|id| self.what(*id) == what)
    }

    // ---- moving them ----

    /// On top of what lies there. Who sees it follows from the spot.
    pub fn go(&mut self, id: Id, to: Spot) {
        self.go_as(id, to, self.usual(id, to));
    }
    /// The same, but seen as the game says: a card laid out face down is `Seen::Nobody`.
    pub fn go_as(&mut self, id: Id, to: Spot, seen: Seen) {
        // Through `Place`, so that what is noted is what is done.
        let to = Place::of(to).spot();
        self.do_step(Step::Go { id, from: self.spot(id), to, seen, under: false });
    }
    /// To the bottom of a pile.
    pub fn go_under(&mut self, id: Id, to: Spot) {
        self.do_step(Step::Go { id, from: self.spot(id), to, seen: self.usual(id, to), under: true });
    }
    fn usual(&self, id: Id, to: Spot) -> Seen {
        usual(self.what(id), to, self.thing(id).map_or(Seen::All, |thing| thing.seen))
    }
    /// The top cards of a pile, one by one. Says how many there were.
    pub fn deal(&mut self, from: Spot, to: Spot, count: usize) -> usize {
        for done in 0..count {
            let Some(id) = self.top(from) else { return done };
            self.go(id, to);
        }
        count
    }
    /// One by one round the table, `each` for everybody, beginning with `first`.
    pub fn deal_hands(&mut self, from: Spot, seats: usize, first: Seat, each: usize) {
        for number in 0..seats * each {
            self.deal(from, Spot::Hand((first + number) % seats.max(1)), 1);
        }
    }
    /// All that lies at one spot goes to another.
    pub fn gather(&mut self, from: Spot, to: Spot) {
        for id in self.at(from) {
            self.go(id, to);
        }
    }
    /// Turns it up for everybody.
    pub fn open(&mut self, id: Id) {
        self.show(id, Seen::All);
    }
    /// Turns it face down. Who has seen it still knows it.
    pub fn close(&mut self, id: Id) {
        self.show(id, Seen::Nobody);
    }
    pub fn show(&mut self, id: Id, seen: Seen) {
        if self.thing(id).is_some_and(|thing| thing.seen != seen) {
            self.do_step(Step::Turn { id, seen });
        }
    }
    /// It becomes something else.
    pub fn change(&mut self, id: Id, what: What) {
        self.do_step(Step::Change { id, what });
    }

    // ---- chance ----

    /// Mixes what lies at a spot: an honest shuffle. Afterwards nobody knows where which card is. With two decks, add and
    /// shuffle one after the other: then no opponent takes a card of the one for a card of the other.
    pub fn shuffle(&mut self, spot: Spot, luck: &mut Luck) {
        let ids = self.at(spot);
        let mut whats: Vec<What> = ids.iter().map(|id| self.what(*id)).collect();
        luck.shuffle(&mut whats);
        self.do_step(Step::Shuffle { spot, now: ids.into_iter().zip(whats).collect() });
    }
    /// Rolls a die with six sides.
    pub fn roll(&mut self, id: Id, luck: &mut Luck) -> u8 {
        let shows = luck.die(6);
        self.do_step(Step::Roll { id, shows });
        shows
    }

    // ---- chips ----

    pub fn chips(&self, spot: Spot) -> u32 {
        self.chips.iter().find(|one| one.0 == spot).map_or(0, |one| one.1)
    }
    /// Chips change their spot; `None` is the bank and has no end. False, and nothing happens, when there are too few.
    pub fn pay(&mut self, from: impl Into<Option<Spot>>, to: impl Into<Option<Spot>>, amount: u32) -> bool {
        let (from, to) = (from.into(), to.into());
        let fine = from.is_none_or(|spot| self.chips(spot) >= amount);
        if fine && amount > 0 {
            self.do_step(Step::Pay { from, to, amount });
        }
        fine
    }

    // ---- who knows what ----

    /// Whether a seat sees what this is now.
    pub fn sees(&self, seat: Seat, id: Id) -> bool {
        self.thing(id).is_some_and(|thing| match thing.seen {
            Seen::All => true,
            Seen::Owner => thing.place.spot().owner() == Some(seat),
            Seen::Nobody => false,
        })
    }
    /// Whether a seat sees it or has seen it and could follow it since.
    pub fn knows(&self, seat: Seat, id: Id) -> bool {
        self.sees(seat, id) || self.thing(id).is_some_and(|thing| thing.known & bit(seat) != 0)
    }
    /// Whether these eyes must not see what this is; `None` are the eyes of nobody. A thing that can be nothing else hides nothing: of
    /// nine white men in a hand everybody knows what they are.
    pub fn hides(&self, seat: Option<Seat>, id: Id) -> bool {
        let Some(thing) = self.thing(id).filter(|_| !seat.is_some_and(|seat| self.sees(seat, id))) else { return false };
        if thing.seen == Seen::All {
            return false;
        }
        let kin = self.kin(id.0 as usize);
        !matches!(thing.what, What::Piece(_)) || (0..self.all.len()).any(|n| self.all[n].what != thing.what && self.kin(n) == kin && matches!(self.all[n].what, What::Piece(_)))
    }
    /// The seat has forgotten what this is.
    pub fn forget(&mut self, seat: Seat, id: Id) {
        if let Some(thing) = self.all.get_mut(id.0 as usize) {
            thing.known &= !bit(seat);
        }
    }
    /// Whether a seat sees something that others must not see.
    pub fn secrets(&self, seat: Seat) -> bool {
        self.ids().any(|id| self.thing(id).is_some_and(|thing| thing.seen == Seen::Owner) && self.sees(seat, id))
    }
    /// The table as it might be, for all this seat knows: everything it does not know is mixed among itself, and hidden
    /// dice are rolled again. What comes out has nothing to do with how the hidden things really lie. An opponent is only
    /// ever given such a table and never the true one. Of a hidden piece everybody sees the side.
    pub fn guess(&mut self, seat: Seat, luck: &mut Luck) {
        let mut unknown = self.unknown(seat);
        unknown.retain(|n| {
            let die = matches!(self.all[*n].what, What::Die(_));
            if die {
                self.all[*n].what = What::Die(luck.die(6));
            }
            !die
        });
        unknown.sort_by_key(|n| (self.kin(*n), *n));
        let kin: Vec<_> = unknown.iter().map(|n| self.kin(*n)).collect();
        let mut from = 0;
        for some in kin.chunk_by(|one, other| one == other) {
            let some = &unknown[from..from + some.len()];
            from += some.len();
            let mut whats: Vec<What> = some.iter().map(|n| self.all[*n].what).collect();
            whats.sort_unstable(); // from here on the true order is lost
            luck.shuffle(&mut whats);
            some.iter().zip(whats).for_each(|(n, what)| self.all[*n].what = what);
        }
    }
    fn unknown(&self, seat: Seat) -> Vec<usize> {
        (0..self.all.len()).filter(|n| !self.knows(seat, Id(*n as u16))).collect()
    }
    /// What could be taken for each other.
    fn kin(&self, n: usize) -> (u8, u8) {
        let side = if let What::Piece(piece) = self.all[n].what { piece.side.saturating_add(1) } else { 0 };
        (side, self.all[n].deck)
    }
    /// Whether this seat knows everything that lies here. What it does not see and what can be nothing else it knows too.
    pub fn open_to(&self, seat: Seat) -> bool {
        self.ids().all(|id| self.knows(seat, id) || matches!(self.what(id), What::Piece(_)) && !self.hides(Some(seat), id))
    }
    /// Two things this seat does not know change places: a small step from one guess to the next.
    pub(crate) fn guess_on(&mut self, seat: Seat, luck: &mut Luck) {
        let unknown = self.unknown(seat);
        if unknown.len() > 1 {
            let (one, other) = (unknown[luck.below(unknown.len())], unknown[luck.below(unknown.len())]);
            if self.kin(one) == self.kin(other) {
                let what = self.all[one].what;
                self.all[one].what = self.all[other].what;
                self.all[other].what = what;
            }
        }
    }
    /// A memory that fades: of what the seat has seen and does not see any more it keeps the last few surely, and nothing
    /// that lies further back than `span`. The same thing stays forgotten until it is seen again.
    pub(crate) fn fade(&mut self, seat: Seat, span: f32) {
        let mut hidden: Vec<usize> = (0..self.all.len()).filter(|n| !self.sees(seat, Id(*n as u16)) && self.knows(seat, Id(*n as u16))).collect();
        hidden.sort_by_key(|n| (std::cmp::Reverse(self.all[*n].since), *n));
        for (back, n) in hidden.into_iter().enumerate() {
            let mut luck = Luck::new((self.all[n].since as u64) << 24 | (n as u64) << 4 | seat as u64);
            if luck.chance(back as f32 / span) {
                self.forget(seat, Id(n as u16));
            }
        }
    }
    /// Makes the hidden things here what they are on another table with the same things.
    pub(crate) fn take_after(&mut self, other: &Self) {
        for (mine, theirs) in self.all.iter_mut().zip(&other.all) {
            mine.what = theirs.what;
        }
    }
    /// A number for how the table lies: the same when the same things lie at the same spots. For positions that come again.
    pub fn key(&self) -> u64 {
        self.all.iter().zip(0..).fold(0u64, |sum, (thing, n)| {
            let alone = thing.place.spot() == Spot::Away || thing.place.field().is_some_and(|field| self.fields[field].1 == 1);
            let order = if alone { 0 } else { self.place(Id(n)) as u64 };
            sum.wrapping_add(crate::luck::mix(number(thing.what) << 40 | (thing.seen as u64) << 32 | thing.place.0 as u64 ^ crate::luck::mix(order)))
        })
    }
    /// For an opponent: what a thing is as somebody at this seat can name it.
    pub(crate) fn mark(&self, seat: Seat, id: Id) -> u64 {
        match self.thing(id) {
            Some(thing) if self.knows(seat, id) => number(thing.what) << 32 | thing.place.0 as u64,
            _ => u64::MAX - id.0 as u64,
        }
    }
    pub(crate) fn mark_spot(spot: Spot) -> u64 {
        Place::of(spot).0 as u64 | 1 << 60
    }
    /// Goes up when something leaves the board or becomes something else.
    pub(crate) fn loud(&self) -> u32 {
        self.loud
    }

    // ---- for the picture ----

    /// From now on what happens is noted. A game never needs this: `Round` does it.
    pub fn note_steps(&mut self, on: bool) {
        self.steps = on.then(Vec::new);
    }
    /// What has happened since the last time, in order.
    pub fn take_steps(&mut self) -> Vec<Step> {
        self.steps.as_mut().map(std::mem::take).unwrap_or_default()
    }
    /// Does to this table what was done to another one: the picture is always one of these, a few steps behind.
    pub fn follow(&mut self, step: &Step) {
        self.clock += 1;
        let clock = self.clock;
        let tell = |thing: &mut Thing| {
            // Whoever sees it now will know it later.
            thing.since = clock;
            thing.known |= match thing.seen {
                Seen::All => u8::MAX,
                Seen::Owner => thing.place.spot().owner().map_or(0, bit),
                Seen::Nobody => 0,
            };
        };
        match step {
            Step::Add { what, spot, seen, .. } => {
                if self.all.len() >= u16::MAX as usize {
                    return;
                }
                self.top += 1;
                let mut thing = Thing { what: *what, place: Place::of(*spot), order: self.top, seen: *seen, known: 0, since: 0, deck: 0 };
                tell(&mut thing);
                self.all.push(thing);
                self.onto(self.all.len() - 1, false);
            }
            Step::Go { id, to, seen, under, .. } => {
                self.top += 1;
                self.bottom -= 1;
                let order = if *under { self.bottom } else { self.top };
                let n = id.0 as usize;
                if n < self.all.len() {
                    let from = self.all[n].place;
                    let thing = &mut self.all[n];
                    (thing.place, thing.seen, thing.order) = (Place::of(*to), *seen, order);
                    tell(thing);
                    if let Some(field) = from.field() {
                        self.loud += self.all[n].place.field().is_none() as u32;
                        self.fields[field].1 -= 1;
                        if self.fields[field].1 > 0 && self.fields[field].0 == id.0 {
                            self.fields[field].0 = self.upper(from).map_or(0, |id| id.0);
                        }
                    }
                    self.onto(n, *under);
                }
            }
            Step::Turn { id, seen } => {
                if let Some(thing) = self.all.get_mut(id.0 as usize) {
                    thing.seen = *seen;
                    tell(thing);
                }
            }
            Step::Change { id, what } => {
                self.loud += 1;
                if let Some(thing) = self.all.get_mut(id.0 as usize) {
                    thing.what = *what;
                    tell(thing);
                }
            }
            Step::Roll { id, shows } => {
                if let Some(thing) = self.all.get_mut(id.0 as usize) {
                    (thing.what, thing.known) = (What::Die(*shows), 0);
                    tell(thing);
                }
            }
            Step::Shuffle { now, .. } => {
                // One new deck. When something in it was not known to everybody, nobody can say which part of its old deck
                // is here and which is elsewhere: then what is hidden elsewhere may be anything of this one too.
                let deck = self.new_deck();
                let mut old: Vec<u8> = now.iter().filter_map(|(id, _)| self.thing(*id)).filter(|thing| thing.known != u8::MAX).map(|thing| thing.deck).collect();
                old.dedup();
                self.all.iter_mut().filter(|thing| thing.known != u8::MAX && old.contains(&thing.deck)).for_each(|thing| thing.deck = deck);
                for (id, what) in now {
                    if let Some(thing) = self.all.get_mut(id.0 as usize) {
                        (thing.what, thing.known, thing.deck) = (*what, 0, deck);
                        tell(thing);
                    }
                }
            }
            Step::Pay { from, to, amount } => {
                for (spot, more) in [(from, false), (to, true)] {
                    let Some(spot) = spot else { continue };
                    if !self.chips.iter().any(|one| one.0 == *spot) {
                        self.chips.push((*spot, 0));
                    }
                    for one in self.chips.iter_mut().filter(|one| one.0 == *spot) {
                        one.1 = if more { one.1 + amount } else { one.1.saturating_sub(*amount) };
                    }
                }
            }
        }
    }
    /// It lies on its field now.
    fn onto(&mut self, n: usize, under: bool) {
        let Some(field) = self.all[n].place.field() else { return };
        if self.fields.len() <= field {
            self.fields.resize(field + 1, (0, 0));
        }
        let there = &mut self.fields[field];
        there.1 += 1;
        if !under || there.1 == 1 {
            there.0 = n as u16;
        }
    }
    fn new_deck(&self) -> u8 {
        (1..u8::MAX).find(|deck| self.all.iter().all(|thing| thing.deck != *deck)).unwrap_or(u8::MAX)
    }
    /// All spots with chips on them.
    pub fn stacks(&self) -> impl Iterator<Item = (Spot, u32)> + '_ {
        self.chips.iter().copied().filter(|one| one.1 > 0)
    }

    fn do_step(&mut self, step: Step) {
        if let Step::Go { id, .. } | Step::Turn { id, .. } | Step::Change { id, .. } | Step::Roll { id, .. } = &step {
            if self.thing(*id).is_none() {
                return;
            }
        }
        self.follow(&step);
        if let Some(steps) = &mut self.steps {
            steps.push(step);
        }
    }
}

/// `was`: who has seen it until now. A piece that was taken from the board is known when it is away, a tile out of the closed bag is not.
fn usual(what: What, spot: Spot, was: Seen) -> Seen {
    match (what, spot) {
        (_, Spot::Hand(_)) => Seen::Owner,
        (What::Card(_) | What::Piece(_), Spot::Pile(0)) | (What::Card(_), Spot::Away) => Seen::Nobody,
        (What::Piece(_), Spot::Away) if was != Seen::All => Seen::Nobody,
        _ => Seen::All,
    }
}

fn number(what: What) -> u64 {
    match what {
        What::Card(card) => 1 << 16 | (card.suit as u64) << 8 | card.rank as u64,
        What::Piece(piece) => 2 << 16 | (piece.side as u64) << 8 | piece.kind as u64,
        What::Die(shows) => 3 << 16 | shows as u64,
    }
}

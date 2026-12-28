//! Where a spot lies: from the size of the table, the number of seats and the board. The game says nothing about it, and
//! changes this resource when it wants something elsewhere.
use bevy::prelude::*;
use std::f32::consts::TAU;
use table_core::{Board, Seat, Spot};

/// Where a thing rests, and which way it faces.
#[derive(Clone, Copy, Debug, PartialEq)]
pub struct Resting {
    pub at: Vec3,
    pub turn: Quat,
}

/// The table in the world. Seat 0 sits at its +Z side and looks to -Z; the next seats follow to the left.
#[derive(Resource, Clone, Debug, PartialEq)]
pub struct Place {
    /// The middle of the table top.
    pub top: Vec3,
    /// How far the top reaches from its middle, to the side and to the front.
    pub half: Vec2,
    /// The table has no corners.
    pub round: bool,
    pub seats: usize,
    /// How wide a field of the board is, in metres.
    pub field: f32,
    pub card: Vec2,
    /// How high the fields of the board lie above the top, and how high the cloth.
    pub board_high: f32,
    pub cloth_high: f32,
    /// Who holds the cards up in front of the eyes, seat by seat. All others lay them down before them.
    pub held: Vec<bool>,
    /// The seat through whose eyes one looks. Its cards are held nearer.
    pub eyes: Option<Seat>,
    /// Cards are played from hands, so the eyes keep more distance.
    pub cards: bool,
    /// How many things lie in front of the seats now, group by group, and how many piles there are.
    pub fronts: Vec<(Seat, Vec<usize>)>,
    pub piles: usize,
    /// The cards in front of the seats are those of a trick: one from each, in the middle, for everybody to read.
    pub trick: bool,
    /// How much one sees from below to above, in degrees: the cards in the own hand keep to the lower edge of the picture.
    pub sight: f32,
    /// How large the cards in the own hand are: they are held nearer or further away.
    pub hand: f32,
    /// What the game wants elsewhere, on the table top: x to the right and z towards seat 0, from the middle.
    pub elsewhere: Vec<(Spot, Vec2)>,
}

impl Default for Place {
    fn default() -> Self {
        Place {
            top: Vec3::new(0.0, 0.75, 0.0), half: Vec2::new(0.6, 0.6), round: false, seats: 2, field: 0.05, card: Vec2::new(0.080, 0.112),
            board_high: 0.0, cloth_high: 0.0, held: Vec::new(), eyes: Some(0), cards: true, fronts: Vec::new(), piles: 2, trick: false, sight: 53.0, hand: 1.0, elsewhere: Vec::new(),
        }
    }
}

/// A little disorder, as when people lay things down: the same every time.
fn untidy(number: usize, salt: u32) -> f32 {
    let mixed = (number as u32).wrapping_mul(0x9E37_79B9) ^ salt.wrapping_mul(0x85EB_CA6B);
    let mixed = (mixed ^ (mixed >> 15)).wrapping_mul(0x2C1B_3C6D);
    ((mixed ^ (mixed >> 12)) & 0xFFFF) as f32 / 32768.0 - 1.0
}

/// How far one card of a fan lies before the next one.
pub(crate) const FANNED: f32 = 0.0011;
/// How thick a card in a pile is.
const LAYER: f32 = 0.00042;

impl Place {
    /// The largest fields that leave room for the hands around the board.
    pub fn fit(&mut self, board: &Board, seats: usize) {
        self.seats = seats.max(1);
        let size = Vec2::from(board.size());
        if !board.is_empty() {
            let half = if self.round { self.half * 0.80 } else { self.half };
            let room = (half * 2.0 - Vec2::splat(self.card.y * 2.6)).max(half);
            self.field = (room / size.max(Vec2::ONE)).min_element().min(0.060);
        }
    }
    /// Cards that lie on the fields: as large as there is room.
    pub(crate) fn fit_cards(&mut self, board: &Board) {
        let size = Vec2::from(board.size()).max(Vec2::ONE);
        let room = self.half * 2.0 * if self.round { 0.74 } else { 0.86 };
        self.field = (room / size).min_element().min(self.card.y * 1.14);
    }
    /// How large a card on a field is, against its usual size.
    pub fn shrink(&self) -> f32 {
        (self.field / (self.card.y * 1.08)).min(1.0)
    }
    /// How large a card is where it lies, against one in the hand. What everybody has to read lies far away, so it is larger.
    pub fn large(&self, spot: Spot) -> f32 {
        match spot {
            Spot::Field(_) => self.shrink(),
            Spot::Front(..) if self.trick => 1.28,
            // A few cards before each, as in blackjack; many sets need the room.
            Spot::Front(seat, _) if self.cards && self.fronts.iter().find(|one| one.0 == seat).is_none_or(|one| one.1.len() <= 2 && one.1.iter().sum::<usize>() <= 8) => 1.28,
            Spot::Pile(_) if self.cards && self.piles <= 6 => 1.28,
            _ => 1.0,
        }
    }
    /// Which way a seat looks, as an angle around the table: 0 is seat 0.
    pub fn angle(&self, seat: Seat) -> f32 {
        -TAU * seat as f32 / self.seats.max(1) as f32
    }
    /// Turns what lies for seat 0 so that it lies for this seat.
    pub fn turned(&self, seat: Seat) -> Quat {
        Quat::from_rotation_y(self.angle(seat))
    }
    /// How far the edge of the table before a seat is from its middle.
    pub fn reach(&self, seat: Seat) -> f32 {
        self.reach_to(self.turned(seat) * Vec3::Z)
    }
    /// The same in any direction.
    pub(crate) fn reach_to(&self, out: Vec3) -> f32 {
        if self.round {
            return 1.0 / ((out.x / self.half.x).powi(2) + (out.z / self.half.y).powi(2)).sqrt().max(0.001);
        }
        (self.half.x / out.x.abs().max(0.001)).min(self.half.y / out.z.abs().max(0.001))
    }
    /// The edge of the table before a seat.
    pub fn edge(&self, seat: Seat) -> Vec3 {
        self.top + self.turned(seat) * Vec3::Z * self.reach(seat)
    }
    /// How far the table goes to the side of a seat.
    pub(crate) fn wide(&self, seat: Seat) -> f32 {
        let side = self.turned(seat) * Vec3::X;
        (self.half.x * side.x.abs() + self.half.y * side.z.abs()).max(0.2)
    }
    /// A point on the table as a seat sees it: to its right and away from its edge. It stays on the table.
    fn before(&self, seat: Seat, right: f32, inwards: f32) -> Vec3 {
        let mut flat = Vec2::new(right, self.reach(seat) - inwards);
        if self.round {
            // On the cloth, and not half on the wood around it.
            let rim = if self.cloth_high > 0.0 { 0.075 + self.card.y * 0.55 } else { self.card.x * 0.6 };
            flat = flat.clamp_length_max((self.reach(seat) - rim).max(0.1));
        }
        self.top + self.turned(seat) * Vec3::new(flat.x, 0.0, flat.y)
    }
    /// Half of the board with its frame; nothing when there is none.
    pub(crate) fn board_half(&self, board: &Board) -> Vec2 {
        if self.board_high <= 0.0 { Vec2::ZERO } else { Vec2::from(board.size()) * self.field * 0.5 + crate::shapes::frame_width(self.field) }
    }

    /// Where the `number`th of `of` things at a spot rests. The bottom one is 0.
    pub fn rest(&self, board: &Board, spot: Spot, number: usize, of: usize) -> Resting {
        let (n, middle) = (number as f32, number as f32 - (of.max(1) as f32 - 1.0) * 0.5);
        let up = Vec3::Y * (self.cloth_high + 0.0002 + n * LAYER);
        if let Some((_, at)) = self.elsewhere.iter().find(|one| one.0 == spot) {
            return Resting { at: self.top + Vec3::new(at.x, 0.0, at.y) + up, turn: Quat::IDENTITY };
        }
        // Whoever lays a card down never lays it down quite straight.
        let loose = |most: f32| Quat::from_rotation_y(untidy(number, 7) * most);
        match spot {
            Spot::Field(field) => {
                let [x, away] = board.place(field);
                let high = if self.board_high > 0.0 { self.board_high } else { self.cloth_high } + 0.0002 + n * LAYER;
                Resting { at: self.top + Vec3::new(x * self.field, high, -away * self.field), turn: Quat::IDENTITY }
            }
            Spot::Pile(pile) => {
                let half = self.board_half(board);
                let place = if half == Vec2::ZERO {
                    let per_row = 6;
                    let rows = self.piles.div_ceil(per_row).max(1);
                    let (row, column) = (pile / per_row, pile % per_row);
                    let in_row = if row + 1 < rows { per_row } else { self.piles.max(2) - row * per_row };
                    let card = self.card * self.large(spot);
                    Vec2::new((column as f32 - (in_row as f32 - 1.0) * 0.5) * card.x * 1.22, (row as f32 - (rows as f32 - 1.0) * 0.5) * card.y * 1.14)
                } else {
                    // Beside the board, at the left hand of seat 0.
                    let side = (half.x + self.card.x * 0.72).min(self.half.x - self.card.x * 0.56);
                    Vec2::new(-side, (pile as f32 - (self.piles.max(2) as f32 - 1.0) * 0.5) * self.card.y * 1.14)
                };
                // The stock is neat, what is thrown away is not.
                let (slip, turn) = if pile == 0 { (0.0002, 0.004) } else { (0.0028, 0.085) };
                let slip = Vec3::new(untidy(number, 1), 0.0, untidy(number, 2)) * slip;
                Resting { at: self.top + Vec3::new(place.x, 0.0, place.y) + slip + up, turn: loose(turn) }
            }
            Spot::Hand(seat) if self.held.get(seat).copied().unwrap_or(false) => self.fan(seat, number, of),
            Spot::Hand(seat) => {
                let step = (self.card.x * 0.80).min(self.wide(seat) * 1.35 / of.max(1) as f32);
                Resting { at: self.before(seat, middle * step, self.card.y * 0.66) + up, turn: self.turned(seat) * loose(0.02) }
            }
            Spot::Front(seat, _) if self.trick => {
                // The right way up for whoever looks, and only leaning towards whoever played it.
                let eyes = self.turned(self.eyes.unwrap_or(0));
                let aside = self.angle(seat) - self.angle(self.eyes.unwrap_or(0));
                // A little further away than the middle, or the own hand would cover the card one has just played.
                let away = Vec3::new(0.0, 0.0, self.card.y * 1.50);
                let at = self.top + self.turned(seat) * away - eyes * Vec3::new(0.0, 0.0, self.card.y * 0.50);
                Resting { at: at + up, turn: eyes * Quat::from_rotation_y(aside.sin() * 0.20) * loose(0.05) }
            }
            Spot::Front(seat, group) => {
                let card = self.card * self.large(spot);
                let groups = self.fronts.iter().find(|one| one.0 == seat).map_or(&[][..], |one| &one.1);
                let count = groups.len().max(group + 1);
                let size_of = |group: usize| groups.get(group).copied().unwrap_or(1).max(1);
                let gap = card.x * 0.30;
                let total = |step: f32| (0..count).map(|g| card.x + (size_of(g) - 1) as f32 * step).sum::<f32>() + gap * (count - 1) as f32;
                let room = self.wide(seat) * 1.7;
                let widest = if (0..count).all(|g| size_of(g) <= 3) && count == 1 { 0.70 } else { 0.38 };
                let step = [widest, 0.38, 0.30, 0.22, 0.15].map(|part| part * card.x).into_iter().find(|step| total(*step) <= room).unwrap_or(card.x * 0.1);
                let left = (0..group).map(|g| card.x + (size_of(g) - 1) as f32 * step + gap).sum::<f32>() - total(step) * 0.5 + card.x * 0.5;
                let reach = self.reach(seat);
                let part = if count > 1 { 0.52 } else { 0.42 };
                let half = self.board_half(board);
                let far = if half == Vec2::ZERO { (reach * part).max(card.y * 1.12) } else { reach - self.card.y * 0.62 };
                // One reads cards best the right way up: what lies opposite is turned to the eyes.
                let eyes = self.eyes.unwrap_or(seat);
                let opposite = (self.angle(seat) - self.angle(eyes)).cos() < -0.7;
                let along = if opposite { -(left + n * step) } else { left + n * step };
                Resting { at: self.before(seat, along, reach - far) + up, turn: self.turned(if opposite { eyes } else { seat }) * loose(if of == 1 { 0.05 } else { 0.012 }) }
            }
            Spot::Side(seat) => {
                let at = self.before(seat, self.wide(seat) * 0.58, self.card.y * 0.86);
                Resting { at: at + up, turn: self.turned(seat) * loose(0.03) }
            }
            Spot::Away => Resting { at: self.top - Vec3::Y * 5.0, turn: Quat::IDENTITY },
        }
    }

    /// The same for what stands: pieces and dice lie side by side and not on top of each other. `size`: how wide and how high one of them is.
    pub fn stand(&self, board: &Board, spot: Spot, number: usize, of: usize, size: Vec2) -> Resting {
        let wide = size.x;
        let step = wide * 1.22;
        let flat = self.rest(board, spot, 0, 1);
        let block = |columns: usize| {
            let rows = of.div_ceil(columns).max(1);
            let at = Vec2::new((number % columns) as f32, (number / columns) as f32);
            (at - Vec2::new(columns.min(of).max(1) as f32 - 1.0, rows as f32 - 1.0) * 0.5) * step
        };
        match spot {
            // Two flat ones on one square are a king of draughts: one lies on the other.
            Spot::Field(_) if of > 1 && size.y < wide * 0.6 && matches!(board, Board::Grid(_)) => Resting { at: flat.at + Vec3::Y * size.y * number as f32, ..flat },
            // Several on one field: a ring, as large as the field allows.
            Spot::Field(_) if of > 1 => {
                let way = Quat::from_rotation_y(TAU * number as f32 / of as f32 + 0.6) * Vec3::X;
                Resting { at: flat.at + way * (self.field * 0.24), ..flat }
            }
            Spot::Field(_) => flat,
            Spot::Side(seat) => {
                let half = self.board_half(board);
                let turned = self.turned(seat);
                let at = if half == Vec2::ZERO {
                    flat.at + turned * Vec3::new(block(4).x, 0.0, block(4).y)
                } else {
                    // Beside the board, from the near corner away, in as many columns as fit.
                    let side = (turned.inverse() * Vec3::new(half.x, 0.0, half.y)).abs();
                    let free = self.wide(seat) - side.x;
                    let columns = ((free / step) as usize).clamp(1, 3);
                    let rows = 6;
                    let (column, row) = (number / rows, number % rows);
                    let x = side.x + step * (0.75 + (column % columns) as f32);
                    let z = side.z * 0.86 - row as f32 * step - (column / columns) as f32 * step * 0.5;
                    self.top + turned * Vec3::new(x, 0.0, z) + Vec3::Y * self.cloth_high
                };
                Resting { at, turn: turned }
            }
            Spot::Hand(seat) | Spot::Front(seat, _) => {
                let block = block(8);
                let turned = self.turned(seat);
                let at = self.before(seat, 0.0, self.card.y * 0.8) + turned * Vec3::new(block.x, 0.0, block.y);
                Resting { at: at + Vec3::Y * self.cloth_high, turn: turned }
            }
            Spot::Pile(_) => {
                let block = block(3);
                Resting { at: flat.at + Vec3::new(block.x + untidy(number, 3) * wide * 0.1, 0.0, block.y + untidy(number, 4) * wide * 0.1), turn: Quat::from_rotation_y(untidy(number, 5) * 0.5) }
            }
            Spot::Away => flat,
        }
    }

    /// Where a column of chips stands.
    pub fn chips(&self, board: &Board, spot: Spot, column: usize, of: usize) -> Vec3 {
        let across = (column as f32 - (of.max(1) as f32 - 1.0) * 0.5) * 0.044;
        let up = Vec3::Y * self.cloth_high;
        match spot {
            Spot::Side(seat) | Spot::Hand(seat) => self.before(seat, -self.wide(seat) * 0.52 + across, self.card.y * 1.45) + up,
            Spot::Front(seat, _) => {
                let cards = self.rest(board, spot, 0, 1).at;
                let turned = self.turned(seat);
                cards.with_y(self.top.y) + turned * Vec3::new(across, 0.0, -self.card.y * 0.82 * self.large(spot)) + up
            }
            other => self.rest(board, other, 0, 1).at.with_y(self.top.y) + Vec3::new(across, 0.0, self.card.y * 0.82 * self.large(other)) + up,
        }
    }

    /// Cards held in a hand: an arc of cards that turn to whoever holds them.
    fn fan(&self, seat: Seat, number: usize, of: usize) -> Resting {
        let mine = self.eyes == Some(seat);
        let turned = self.turned(seat);
        let middle = number as f32 - (of.max(1) as f32 - 1.0) * 0.5;
        let gaps = (of.max(2) - 1) as f32;
        let (from, looks, far, step) = if mine {
            // At the lower edge of the picture, however wide one sees.
            let eyes = self.eyes(seat);
            let large = self.hand.clamp(0.6, 1.4);
            let far = self.card.x * 7.4 / large;
            // Larger cards grow upwards: their lower edge stays in the picture.
            let from = eyes.transform_point(Vec3::new(0.0, (0.19 * large - 0.90) * far * (self.sight * 0.5).to_radians().tan(), -far));
            (from, (eyes.translation - from).normalize(), self.card.x * 6.6, (0.62 / gaps).min(0.108))
        } else {
            // Before the chest and over the edge of the table, or a broad person would sit in the own cards.
            let from = self.edge(seat) + turned * Vec3::new(0.0, 0.160, -0.030);
            (from, (turned * Vec3::new(0.0, 0.42, 1.0)).normalize(), 0.24, (0.95 / gaps).min(0.15))
        };
        let right = turned * Vec3::X;
        let upwards = looks.cross(right).normalize();
        let angle = middle * step;
        let at = from + right * (far * angle.sin()) + upwards * (far * (angle.cos() - 1.0)) + looks * (number as f32 * FANNED);
        Resting { at, turn: Quat::from_mat3(&Mat3::from_cols(right, looks, right.cross(looks))) * Quat::from_rotation_y(-angle) }
    }

    /// Where a seat has its eyes, and what it looks at: a camera there sees the whole table and whoever sits opposite.
    pub fn eyes(&self, seat: Seat) -> Transform {
        let out = self.turned(seat) * Vec3::Z;
        // As far from the middle at every table: what lies there is as large at a small one as at a wide one.
        let (far, least, high, down) = if self.cards { (1.20, 0.50, 0.70, 24.0_f32) }
            // Whoever sits at the sides belongs into the picture.
            else if self.seats > 2 { (1.04, 0.35, 0.74, 28.0) } else { (0.92, 0.28, 0.72, 27.5) };
        let back = (far - self.reach(seat)).max(least);
        let at = self.edge(seat) + out * back + Vec3::Y * high;
        let down = down.to_radians();
        Transform::from_translation(at).looking_to(-out * down.cos() - Vec3::Y * down.sin(), Vec3::Y)
    }
    /// Where whoever sits there has the head.
    pub fn head(&self, seat: Seat) -> Vec3 {
        self.edge(seat) + self.turned(seat) * Vec3::new(0.0, 0.48, 0.24)
    }
}

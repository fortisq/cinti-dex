//! Shapes that depend on the game and so cannot come out of a file: a board with any number of fields, a card with its
//! bend, a cloth. Everything has the edges, the thickness and the grain a real one has. What always looks the same (pieces,
//! dice, chips, furniture) is a finished model instead, see `kit`.
use bevy::asset::RenderAssetUsages;
use bevy::mesh::{Indices, PrimitiveTopology};
use bevy::prelude::*;
use std::f32::consts::{FRAC_PI_2, TAU};
use table_core::{Board, Paint};

/// A shape while it is being made.
#[derive(Default, Clone)]
pub(crate) struct Shape {
    at: Vec<[f32; 3]>,
    normal: Vec<[f32; 3]>,
    uv: Vec<[f32; 2]>,
    /// A second picture position, for the weave of paper: how many metres one is along.
    fine: Vec<[f32; 2]>,
    corners: Vec<u32>,
}

impl Shape {
    fn point(&mut self, at: Vec3, normal: Vec3, uv: Vec2) -> u32 {
        self.at.push(at.into());
        self.normal.push(normal.normalize_or(Vec3::Y).into());
        self.uv.push(uv.into());
        self.at.len() as u32 - 1
    }
    /// Three corners, seen from the side their normals look to, whichever way round they come.
    fn face(&mut self, a: u32, b: u32, c: u32) {
        let [p, q, r] = [a, b, c].map(|n| Vec3::from(self.at[n as usize]));
        let out = Vec3::from(self.normal[a as usize]) + Vec3::from(self.normal[b as usize]) + Vec3::from(self.normal[c as usize]);
        let turned = (q - p).cross(r - p).dot(out) < 0.0;
        self.corners.extend(if turned { [a, c, b] } else { [a, b, c] });
    }
    fn quad(&mut self, points: [(Vec3, Vec3, Vec2); 4]) {
        let [a, b, c, d] = points.map(|(at, normal, uv)| self.point(at, normal, uv));
        self.face(a, b, c);
        self.face(a, c, d);
    }
    pub fn is_empty(&self) -> bool {
        self.corners.is_empty()
    }
    /// The grain needs to know which way it runs: without that a surface has no bumps.
    pub fn mesh(self) -> Mesh {
        let mut mesh = Mesh::new(PrimitiveTopology::TriangleList, RenderAssetUsages::default())
            .with_inserted_attribute(Mesh::ATTRIBUTE_POSITION, self.at)
            .with_inserted_attribute(Mesh::ATTRIBUTE_NORMAL, self.normal)
            .with_inserted_attribute(Mesh::ATTRIBUTE_UV_0, self.uv)
            .with_inserted_indices(Indices::U32(self.corners));
        if !self.fine.is_empty() {
            mesh.insert_attribute(Mesh::ATTRIBUTE_UV_1, self.fine);
        }
        mesh.clone().with_generated_tangents().unwrap_or(mesh)
    }

    /// A flat plate with this outline, looking up.
    fn plate(&mut self, outline: &[Vec2], high: f32, grain: f32) {
        let middle = outline.iter().sum::<Vec2>() / outline.len().max(1) as f32;
        let mut put = |at: Vec2| self.point(Vec3::new(at.x, high, at.y), Vec3::Y, at / grain);
        let centre = put(middle);
        let rim: Vec<u32> = outline.iter().map(|at| put(*at)).collect();
        for n in 0..rim.len() {
            self.face(centre, rim[n], rim[(n + 1) % rim.len()]);
        }
    }

    /// A moulding along a closed outline: `profile` is (outwards, up), from the inside to the outside. `soft`: the outline is a
    /// curve and shines like one; else every side is a strip of its own with its own piece of the grain, mitred at the corners.
    fn moulding(&mut self, outline: &[Vec2], profile: &[Vec2], grain: f32, soft: bool) {
        let count = outline.len();
        let turned = (0..count).map(|n| outline[n].perp_dot(outline[(n + 1) % count])).sum::<f32>().signum();
        let side_out = |n: usize| -(outline[(n + 1) % count] - outline[n]).normalize_or(Vec2::X).perp() * turned;
        let corner = |n: usize| {
            let (one, other) = (side_out((n + count - 1) % count), side_out(n));
            let both = (one + other).normalize_or(other);
            both / both.dot(other).max(0.3)
        };
        let mut run = 0.0;
        for n in 0..count {
            let next = (n + 1) % count;
            let (from, to) = (outline[n], outline[next]);
            let long = from.distance(to);
            let start = if soft { run } else { n as f32 * 0.37 };
            run += long;
            let mut across = 0.0;
            for piece in profile.windows(2) {
                let (one, other) = (piece[0], piece[1]);
                let step = other - one;
                let way = step.length();
                let normal = |corner_out: Vec2| {
                    let out = if soft { corner_out.normalize_or(side_out(n)) } else { side_out(n) };
                    Vec3::new(out.x * -step.y, step.x, out.y * -step.y)
                };
                let put = |at: Vec2, out: Vec2, high: Vec2| {
                    let flat = at + out * high.x;
                    Vec3::new(flat.x, high.y, flat.y)
                };
                let (a, b) = (corner(n), corner(next));
                // The grain runs along the strip, also where the mitre cuts it.
                let along = |at: Vec3| start + (at.xz() - from).dot((to - from).normalize_or(Vec2::X)) / grain;
                let corners = [(put(from, a, one), a, across), (put(to, b, one), b, across), (put(to, b, other), b, across + way), (put(from, a, other), a, across + way)];
                self.quad(corners.map(|(at, out, v)| (at, normal(out), Vec2::new(along(at), v / grain))));
                across += way;
            }
        }
    }

    /// Turned on a lathe: `profile` is (radius, up), from the middle of the top to the outside.
    fn turned(&mut self, middle: Vec2, profile: &[Vec2], sides: usize, grain: f32) {
        for piece in profile.windows(2) {
            let (one, other) = (piece[0], piece[1]);
            let step = other - one;
            for side in 0..sides {
                let [from, to] = [side, side + 1].map(|n| Vec2::from_angle(TAU * n as f32 / sides as f32));
                let normal = |way: Vec2| Vec3::new(way.x * -step.y, step.x, way.y * -step.y);
                let put = |way: Vec2, at: Vec2| {
                    let flat = middle + way * at.x;
                    (Vec3::new(flat.x, at.y, flat.y), normal(way), flat / grain)
                };
                if one.x < 1e-6 {
                    let [a, b, c] = [put(from, one), put(from, other), put(to, other)].map(|(at, normal, uv)| self.point(at, normal, uv));
                    self.face(a, b, c);
                } else {
                    self.quad([put(from, one), put(to, one), put(to, other), put(from, other)]);
                }
            }
        }
    }
}

/// A rectangle with round corners, from its middle.
pub(crate) fn round_outline(half: Vec2, round: f32, steps: usize) -> Vec<Vec2> {
    let round = round.min(half.min_element() - 0.0005).max(0.0005);
    (0..4).flat_map(|corner| {
        let turn = corner as f32 * FRAC_PI_2;
        let sign = [Vec2::ONE, Vec2::new(-1.0, 1.0), Vec2::NEG_ONE, Vec2::new(1.0, -1.0)][corner];
        (0..=steps).map(move |step| (half - round) * sign + Vec2::from_angle(turn + FRAC_PI_2 * step as f32 / steps as f32) * round)
    }).collect()
}

/// Luck for the grain that is the same every time.
fn chance(number: usize) -> f32 {
    let mixed = (number as u32).wrapping_add(0x9E37_79B9).wrapping_mul(0x85EB_CA6B);
    let mixed = (mixed ^ (mixed >> 13)).wrapping_mul(0xC2B2_AE35);
    ((mixed ^ (mixed >> 16)) & 0xFFFF) as f32 / 65536.0
}

/// A board, taken apart by what its parts are made of.
pub(crate) struct BoardShape {
    pub fields: Vec<(Paint, Shape)>,
    /// The panel under the fields of a track.
    pub panel: Shape,
    pub frame: Shape,
    /// The thin light line between the fields and the frame.
    pub line: Shape,
}

/// How high the fields of a board lie above the table.
pub(crate) const BOARD_HIGH: f32 = 0.016;
/// How far one picture of wood reaches, in metres.
const GRAIN: f32 = 0.42;

/// The frame beside the fields, in metres.
pub(crate) fn frame_width(field: f32) -> f32 {
    (field * 0.55).clamp(0.02, 0.042)
}

/// Fields that lie as a honeycomb does, each beside six others: how far apart they are and in which direction the next one lies.
fn honeycomb(board: &Board) -> Option<(f32, f32)> {
    let Board::Points(points) = board else { return None };
    let ways = |from: usize| (0..points.len()).filter(move |to| *to != from).map(move |to| Vec2::from(points[to]) - Vec2::from(points[from]));
    let near = (0..points.len()).flat_map(ways).map(|way| way.length()).fold(f32::MAX, f32::min);
    let beside = |from: usize| ways(from).filter(|way| way.length() < near * 1.03).map(|way| way.to_angle());
    let first = (0..points.len()).flat_map(beside).next().filter(|_| (0.8..1.3).contains(&near))?;
    let sixth = TAU / 6.0;
    let fits = |angle: f32| ((angle - first) / sixth - ((angle - first) / sixth).round()).abs() < 0.04;
    ((0..points.len()).flat_map(beside).all(fits) && (0..points.len()).any(|from| beside(from).count() > 2)).then_some((near, first))
}

const UNDER_COMB: f32 = 0.0012;

/// A board for exactly these fields. The top of the fields is at `BOARD_HIGH`, its middle at 0.
pub(crate) fn board(board: &Board, paint: impl Fn(usize) -> Paint, field: f32, soft: bool) -> BoardShape {
    let mut out = BoardShape { fields: Vec::new(), panel: Shape::default(), frame: Shape::default(), line: Shape::default() };
    // A simple game has thicker edges: one sees them from the seat.
    let (gap, bevel, down) = if soft { (0.0006, 0.0022, 0.0014) } else { (0.00012, 0.0005, 0.0003) };
    let top = BOARD_HIGH;
    let comb = honeycomb(board);
    for number in 0..board.len() {
        let kind = paint(number);
        if kind == Paint::Hole {
            continue;
        }
        let at = Vec2::from(board.place(number)) * Vec2::new(field, -field);
        let slot = out.fields.iter().position(|one| one.0 == kind).unwrap_or_else(|| {
            out.fields.push((kind, Shape::default()));
            out.fields.len() - 1
        });
        let shape = &mut out.fields[slot].1;
        let from = Vec2::new(chance(number * 2), chance(number * 2 + 1));
        if matches!(board, Board::Grid(_)) {
            let (outer, inner) = (Vec2::splat(field * 0.5 - gap), Vec2::splat(field * 0.5 - gap - bevel));
            let signs = [Vec2::new(-1.0, -1.0), Vec2::new(1.0, -1.0), Vec2::ONE, Vec2::new(-1.0, 1.0)];
            let uv = |local: Vec2| from + Vec2::new(local.y, local.x) / GRAIN;
            shape.quad(signs.map(|sign| {
                let local = inner * sign;
                (Vec3::new(at.x + local.x, top, at.y + local.y), Vec3::Y, uv(local))
            }));
            for n in 0..4 {
                let (one, other) = (signs[n], signs[(n + 1) % 4]);
                let out_way = (one + other) * 0.5;
                let normal = Vec3::new(out_way.x * down, bevel, out_way.y * down);
                let put = |local: Vec2, high: f32| (Vec3::new(at.x + local.x, high, at.y + local.y), normal, uv(local));
                shape.quad([put(inner * one, top), put(inner * other, top), put(outer * other, top - down), put(outer * one, top - down)]);
            }
        } else if let Some((apart, way)) = comb {
            // Edge to edge with the next ones. The board turns away into -Z, and so do the angles.
            let six = |inner: f32| (0..6).map(|n| at + Vec2::from_angle(-way + TAU * (n as f32 + 0.5) / 6.0) * (apart * field * 0.5 - inner) / (TAU / 12.0).cos()).collect::<Vec<_>>();
            shape.plate(&six(gap * 2.0 + bevel), top, GRAIN);
            shape.moulding(&six(gap * 2.0), &[Vec2::new(-bevel, top), Vec2::new(0.0, top - down * 1.6)], GRAIN, false);
        } else {
            // A turned place, a little hollow, so that a pawn stands in it.
            let wide = field * 0.40;
            let rim = [(0.0, -0.0010), (0.78, -0.0010), (0.86, -0.0002), (0.93, 0.0008), (0.99, 0.0006), (1.0, -0.0010)];
            let profile = rim.map(|(part, high)| Vec2::new(part * wide, top + 0.0012 + high));
            shape.turned(at, &profile, if soft { 20 } else { 40 }, GRAIN);
        }
    }
    let size = Vec2::from(board.size()) * field * 0.5;
    let track = !matches!(board, Board::Grid(_));
    let half = size + if track { field * 0.12 } else { 0.0 };
    let wide = frame_width(field);
    let line = if soft { 0.0 } else { 0.0016 };
    let outline = if track {
        round_outline(half, field * 0.5, 10)
    } else {
        vec![Vec2::new(half.x, half.y), Vec2::new(-half.x, half.y), Vec2::new(-half.x, -half.y), Vec2::new(half.x, -half.y)]
    };
    // Under a honeycomb the wood lies a little lower: at the same height the two would flicker through each other.
    let floor = top - if comb.is_some() { UNDER_COMB } else { 0.0 };
    if track {
        out.panel.plate(&outline, floor, GRAIN);
    }
    let up = if soft { 0.0045 } else { 0.0022 };
    let edge = |far: f32, high: f32| Vec2::new(line + far * wide, high);
    if line > 0.0 {
        out.line.moulding(&outline, &[Vec2::new(0.0, floor), Vec2::new(line, floor)], GRAIN, track);
    }
    let profile = [edge(0.0, floor - 0.001), edge(0.02, top + up * 0.55), edge(0.07, top + up), edge(0.80, top + up), edge(0.90, top + up * 0.72),
                   edge(0.97, top - 0.001), edge(1.0, top - 0.004), edge(1.0, 0.0015), edge(0.985, 0.0)];
    out.frame.moulding(&outline, &profile, GRAIN, track);
    out
}

/// A playing mat: cloth with a sewn edge, its top at `CLOTH_HIGH`.
pub(crate) const CLOTH_HIGH: f32 = 0.0022;

fn mat(half: Vec2, round: f32) -> Vec<Vec2> {
    if round < 0.0 { (0..72).map(|n| Vec2::from_angle(TAU * n as f32 / 72.0) * half).collect() } else { round_outline(half, round, 10) }
}

/// The two lines stitched along the edge of the cloth.
pub(crate) fn cloth_lines(half: Vec2, round: f32) -> Shape {
    let (outline, high) = (mat(half, round), CLOTH_HIGH + 0.0002);
    let mut shape = Shape::default();
    for (from, to) in [(-0.0300, -0.0268), (-0.0236, -0.0226)] {
        shape.moulding(&outline, &[Vec2::new(from, high), Vec2::new(to, high)], 0.25, true);
    }
    shape
}

pub(crate) fn cloth(half: Vec2, round: f32) -> Shape {
    let outline = mat(half, round);
    let mut shape = Shape::default();
    shape.plate(&outline, CLOTH_HIGH, 0.25);
    shape.moulding(&outline, &[Vec2::new(0.0, CLOTH_HIGH), Vec2::new(0.0012, CLOTH_HIGH * 0.8), Vec2::new(0.002, 0.0)], 0.25, true);
    shape
}

/// What a card is made of: where its face, its back and its plain paper are on the sheet.
pub(crate) struct CardCut {
    pub size: Vec2,
    pub thick: f32,
    /// How far the long edges come up, in metres.
    pub bend: f32,
    pub face: Rect,
    pub back: Rect,
    pub paper: Vec2,
}

const COLUMNS: usize = 10;
const CORNER_ROWS: usize = 6;
const MIDDLE_ROWS: usize = 8;

/// The surface of a bent card: how high it is there and which way it looks.
fn bent(at: Vec2, size: Vec2, bend: f32) -> (f32, Vec3) {
    let part = at / (size * 0.5);
    let high = bend * (part.x * part.x * 0.75 + part.y * part.y * 0.25);
    let slope = bend * Vec2::new(part.x * 1.5, part.y * 0.5) / (size * 0.5);
    (high, Vec3::new(-slope.x, 1.0, -slope.y).normalize())
}

/// One card, lying on its back: its face looks up, its upper edge points away (-Z).
pub(crate) fn card(cut: &CardCut) -> Mesh {
    let (half, round) = (cut.size * 0.5, cut.size.x * 0.052);
    let mut rows = Vec::new();
    for step in 0..=CORNER_ROWS {
        rows.push(-half.y + round - round * (FRAC_PI_2 * step as f32 / CORNER_ROWS as f32).cos());
    }
    let straight = half.y - round;
    for step in 1..MIDDLE_ROWS {
        rows.push(-straight + 2.0 * straight * step as f32 / MIDDLE_ROWS as f32);
    }
    rows.extend((0..=CORNER_ROWS).rev().map(|step| half.y - round + round * (FRAC_PI_2 * step as f32 / CORNER_ROWS as f32).cos()));
    let wide = |z: f32| {
        let into = (z.abs() - straight).max(0.0).min(round);
        half.x - round + (round * round - into * into).max(0.0).sqrt()
    };
    let mut shape = Shape::default();
    for up in [true, false] {
        let sheet = if up { cut.face } else { cut.back };
        let first = shape.at.len() as u32;
        for z in &rows {
            for column in 0..=COLUMNS {
                let x = wide(*z) * (column as f32 / COLUMNS as f32 * 2.0 - 1.0);
                let (high, normal) = bent(Vec2::new(x, *z), cut.size, cut.bend);
                // The back is seen from below: left and right change places.
                let part = Vec2::new(if up { x } else { -x } / cut.size.x + 0.5, z / cut.size.y + 0.5);
                let uv = sheet.min + part * sheet.size();
                shape.point(Vec3::new(x, high + if up { cut.thick } else { 0.0 }, *z), if up { normal } else { -normal }, uv);
            }
        }
        let across = COLUMNS as u32 + 1;
        for row in 0..rows.len() as u32 - 1 {
            for column in 0..COLUMNS as u32 {
                let a = first + row * across + column;
                shape.face(a, a + 1, a + across + 1);
                shape.face(a, a + across + 1, a + across);
            }
        }
    }
    // The edge all round.
    let rim: Vec<Vec2> = rows.iter().map(|z| Vec2::new(wide(*z), *z)).chain(rows.iter().rev().map(|z| Vec2::new(-wide(*z), *z))).collect();
    for n in 0..rim.len() {
        let (one, other) = (rim[n], rim[(n + 1) % rim.len()]);
        if one.distance_squared(other) < 1e-12 {
            continue;
        }
        let way = (other - one).normalize().perp();
        let out = if way.dot(one + other) < 0.0 { -way } else { way };
        let put = |at: Vec2, up: bool| {
            (Vec3::new(at.x, bent(at, cut.size, cut.bend).0 + if up { cut.thick } else { 0.0 }, at.y), Vec3::new(out.x, 0.0, out.y), cut.paper)
        };
        shape.quad([put(one, true), put(other, true), put(other, false), put(one, false)]);
    }
    shape.fine = shape.at.iter().map(|at| [at[0] / WEAVE, at[2] / WEAVE]).collect();
    shape.mesh()
}

/// How far one picture of the weave of paper reaches, in metres.
const WEAVE: f32 = 0.03;

/// A flat picture that lies on a card with this bend, `size` large, a hair above its face.
pub(crate) fn inlay(size: Vec2, cut: &CardCut) -> Mesh {
    let mut shape = Shape::default();
    let count = COLUMNS as u32;
    for row in 0..=count {
        for column in 0..=count {
            let part = Vec2::new(column as f32, row as f32) / count as f32;
            let at = (part - 0.5) * size;
            let (high, normal) = bent(at, cut.size, cut.bend);
            shape.point(Vec3::new(at.x, high + cut.thick + 0.00012, at.y), normal, part);
        }
    }
    for row in 0..count {
        for column in 0..count {
            let a = row * (count + 1) + column;
            shape.face(a, a + 1, a + count + 2);
            shape.face(a, a + count + 2, a + count + 1);
        }
    }
    shape.mesh()
}

/// Words on a tile this wide: they lie flat, look up and are read from +Z. As high as there is room, a long name small.
pub(crate) fn signs(words: &str, wide: f32) -> Shape {
    use crate::signs::{COLUMNS as ACROSS, HIGH, ORDER, ROWS, WIDTHS};
    const GAP: f32 = 0.07;
    let mut shape = Shape::default();
    let all: Vec<usize> = words.chars().filter_map(|sign| ORDER.find(sign)).collect();
    let long: f32 = all.iter().map(|n| WIDTHS[*n] + GAP).sum::<f32>() - GAP;
    // How large a cell of the sheet is on the tile.
    let cell = (wide * 0.62 / HIGH).min(wide * 0.80 / long.max(0.01));
    let mut left = -long * 0.5;
    for number in all {
        let at = Vec2::new(left + WIDTHS[number] * 0.5, 0.0) * cell;
        let from = Vec2::new((number % ACROSS) as f32, (number / ACROSS) as f32);
        // Only as much of the cell as the sign is wide, and a hair more.
        let part = Vec2::new((WIDTHS[number] + 0.04).min(1.0), HIGH + 0.06);
        let signs = [Vec2::new(-0.5, -0.5), Vec2::new(0.5, -0.5), Vec2::new(0.5, 0.5), Vec2::new(-0.5, 0.5)];
        shape.quad(signs.map(|sign| {
            let flat = at + sign * part * cell;
            (Vec3::new(flat.x, 0.0, flat.y), Vec3::Y, (from + 0.5 + sign * part) / Vec2::new(ACROSS as f32, ROWS as f32))
        }));
        left += WIDTHS[number] + GAP;
    }
    shape
}

/// A square of one metre that lies flat and looks up, for soft light and soft shade.
pub(crate) fn sheet() -> Mesh {
    let mut shape = Shape::default();
    let signs = [Vec2::new(-0.5, -0.5), Vec2::new(0.5, -0.5), Vec2::new(0.5, 0.5), Vec2::new(-0.5, 0.5)];
    shape.quad(signs.map(|at| (Vec3::new(at.x, 0.0, at.y), Vec3::Y, at + 0.5)));
    shape.mesh()
}

/// A floor or a ceiling that looks up, its boards along the room.
pub(crate) fn floor(half: Vec2) -> Mesh {
    let mut shape = Shape::default();
    let signs = [Vec2::NEG_ONE, Vec2::new(1.0, -1.0), Vec2::ONE, Vec2::new(-1.0, 1.0)];
    shape.quad(signs.map(|sign| (Vec3::new(sign.x * half.x, 0.0, sign.y * half.y), Vec3::Y, sign * half / 1.9)));
    shape.mesh()
}

/// Something round and soft in the middle of a picture: 0 to 1 from how far it is from the edge of a rounded square.
pub(crate) fn rounded(at: Vec2, half: Vec2, round: f32) -> f32 {
    let far = at.abs() - half + round;
    far.max(Vec2::ZERO).length() + far.max_element().min(0.0) - round
}

#[cfg(test)]
mod tests {
    use super::*;
    use table_core::Grid;

    fn whole(shape: &Shape) -> bool {
        shape.corners.iter().all(|n| (*n as usize) < shape.at.len()) && shape.at.iter().flatten().chain(shape.normal.iter().flatten()).all(|v| v.is_finite())
    }

    #[test]
    fn a_board_has_every_field_and_a_frame() {
        let eight = Board::Grid(Grid::new(8, 8));
        let made = board(&eight, |field| if Grid::new(8, 8).dark(field) { Paint::Dark } else { Paint::Light }, 0.05, false);
        assert_eq!(made.fields.len(), 2);
        // Five quads for each of 32 fields.
        assert!(made.fields.iter().all(|(_, shape)| shape.corners.len() == 32 * 5 * 6 && whole(shape)));
        assert!(whole(&made.frame) && !made.frame.is_empty() && !made.line.is_empty() && made.panel.is_empty());
        let wide = made.frame.at.iter().map(|at| at[0]).fold(0.0, f32::max);
        assert!((wide - (0.2 + 0.0016 + frame_width(0.05))).abs() < 0.0001, "{wide}");
        // Everything looks up or outwards.
        assert!(made.frame.normal.iter().all(|normal| normal[1] > -0.8));
        let track = Board::Points((0..12).map(|n| [n as f32 - 5.5, 0.0]).collect());
        let made = board(&track, |field| if field == 0 { Paint::Side(1) } else { Paint::Light }, 0.05, true);
        assert!(made.fields.len() == 2 && whole(&made.panel) && !made.panel.is_empty());
    }

    #[test]
    fn a_honeycomb_has_fields_with_six_corners() {
        let comb = |side: f32| Board::Points((0..12).map(|n| [((n % 4) as f32 + (n / 4) as f32 * 0.5) * side, (n / 4) as f32 * 0.75_f32.sqrt() * side]).collect());
        assert!(honeycomb(&comb(1.0)).is_some() && honeycomb(&comb(1.1)).is_some());
        let made = board(&comb(1.0), |_| Paint::Light, 0.05, false);
        // Six corners around a middle and six edges with two each; and no two fields lie over each other.
        assert!(made.fields[0].1.corners.len() == 12 * (6 + 12) * 3 && whole(&made.fields[0].1));
        let far = made.fields[0].1.at[..7].iter().map(|at| Vec2::new(at[0], at[2]).length()).fold(0.0, f32::max);
        assert!((0.027..0.0289).contains(&far), "{far}");
        // The wood below lies clearly lower than the fields, in both looks: at the same height one shines through the other in stripes.
        for soft in [false, true] {
            let made = board(&comb(1.0), |_| Paint::Light, 0.05, soft);
            let highest = |shape: &Shape| shape.at.iter().map(|at| at[1]).fold(f32::MIN, f32::max);
            assert!(highest(&made.fields[0].1) - highest(&made.panel) > 0.001);
        }
        // A track, a square and a mill are none.
        let line = Board::Points((0..6).map(|n| [n as f32, 0.0]).collect());
        let square = Board::Points((0..9).map(|n| [(n % 3) as f32, (n / 3) as f32]).collect());
        assert!(honeycomb(&line).is_none() && honeycomb(&square).is_none() && honeycomb(&Board::None).is_none());
    }

    #[test]
    fn what_is_written_stays_on_its_tile() {
        for (words, count) in [("7", 1), ("13", 2), ("LIEUTENAN", 9), ("", 0)] {
            let made = signs(words, 0.037);
            assert!(whole(&made) && made.corners.len() == count * 6, "{words}");
            assert!(made.at.iter().all(|at| at[0].abs() < 0.0170 && at[2].abs() < 0.0170), "{words}");
        }
    }

    #[test]
    fn a_card_is_thin_round_and_bent() {
        let cut = CardCut { size: Vec2::new(0.063, 0.088), thick: 0.0003, bend: 0.002, face: Rect::new(0.0, 0.0, 0.5, 1.0), back: Rect::new(0.5, 0.0, 1.0, 1.0), paper: Vec2::splat(0.01) };
        let mesh = card(&cut);
        let Some(at) = mesh.attribute(Mesh::ATTRIBUTE_POSITION).and_then(|list| list.as_float3()) else { panic!("it has points") };
        let high = at.iter().map(|at| at[1]).fold(0.0, f32::max);
        assert!((0.0015..0.0024).contains(&high), "{high}");
        assert!(at.iter().all(|at| at[0].abs() <= 0.03151 && at[2].abs() <= 0.04401));
        assert!(!at.iter().any(|at| at[0].abs() > 0.031 && at[2].abs() > 0.0435), "the corners are round");
        assert!(mesh.attribute(Mesh::ATTRIBUTE_TANGENT).is_some());
    }
}

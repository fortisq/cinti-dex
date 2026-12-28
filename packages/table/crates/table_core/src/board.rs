//! The fields of a board: where they are and what they are called.

/// A board of columns and rows. Field 0 is in the near left corner as seat 0 sees it, the next one is to its right.
/// It is `Copy`, so keep it as a constant: `const BOARD: Grid = Grid::new(8, 8);`
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Grid {
    pub cols: usize,
    pub rows: usize,
}

impl Grid {
    pub const fn new(cols: usize, rows: usize) -> Self {
        Grid { cols, rows }
    }
    pub const fn len(self) -> usize {
        self.cols * self.rows
    }
    pub const fn is_empty(self) -> bool {
        self.len() == 0
    }
    pub const fn field(self, col: usize, row: usize) -> usize {
        row * self.cols + col
    }
    /// (column, row).
    pub const fn at(self, field: usize) -> (usize, usize) {
        (field % self.cols, field / self.cols)
    }
    /// The field so many columns to the right and rows away; `None`: beside the board.
    pub fn step(self, field: usize, right: isize, away: isize) -> Option<usize> {
        let (col, row) = self.at(field);
        let (col, row) = (col.checked_add_signed(right)?, row.checked_add_signed(away)?);
        (col < self.cols && row < self.rows).then(|| self.field(col, row))
    }
    /// All fields in one direction until the edge.
    pub fn ray(self, field: usize, right: isize, away: isize) -> impl Iterator<Item = usize> {
        std::iter::successors(self.step(field, right, away), move |at| self.step(*at, right, away))
    }
    /// "e4".
    pub fn name(self, field: usize) -> String {
        let (col, row) = self.at(field);
        format!("{}{}", (b'a' + (col % 26) as u8) as char, row + 1)
    }
    /// Light and dark in turn; the near left corner is dark.
    pub fn dark(self, field: usize) -> bool {
        let (col, row) = self.at(field);
        (col + row) % 2 == 0
    }
}

/// The colour of a field.
#[derive(Clone, Copy, Debug, Default, PartialEq, Eq)]
pub enum Paint {
    #[default]
    Light,
    Dark,
    /// The colour of a side: its house, its beginning.
    Side(u8),
    /// No field at all: a hole in the board.
    Hole,
}

/// What a game says about its board.
#[derive(Clone, Debug, Default, PartialEq)]
pub enum Board {
    /// Cards on a bare table.
    #[default]
    None,
    Grid(Grid),
    /// The middle of every field, in widths of a field, from the middle of the board: x to the right, y away from seat 0.
    /// A track, a mill, a star.
    Points(Vec<[f32; 2]>),
}

impl Board {
    pub fn len(&self) -> usize {
        match self {
            Board::None => 0,
            Board::Grid(grid) => grid.len(),
            Board::Points(points) => points.len(),
        }
    }
    pub fn is_empty(&self) -> bool {
        self.len() == 0
    }
    /// Where a field is, in widths of a field from the middle of the board.
    pub fn place(&self, field: usize) -> [f32; 2] {
        match self {
            Board::None => [0.0, 0.0],
            Board::Grid(grid) => {
                let (col, row) = grid.at(field);
                [col as f32 - (grid.cols as f32 - 1.0) * 0.5, row as f32 - (grid.rows as f32 - 1.0) * 0.5]
            }
            Board::Points(points) => points.get(field).copied().unwrap_or_default(),
        }
    }
    /// How far it reaches from edge to edge, in widths of a field.
    pub fn size(&self) -> [f32; 2] {
        (0..self.len()).map(|field| self.place(field)).fold([0.0, 0.0], |most: [f32; 2], at| {
            [most[0].max(at[0].abs() * 2.0 + 1.0), most[1].max(at[1].abs() * 2.0 + 1.0)]
        })
    }
}

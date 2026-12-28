//! Written by tools/table/make_signs.py: which sign stands where on `signs.png`, and how wide it is in parts of its cell.
pub(crate) const ORDER: &str = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ+-!?";
pub(crate) const COLUMNS: usize = 8;
pub(crate) const ROWS: usize = 5;
/// How much of its cell a sign is high.
pub(crate) const HIGH: f32 = 0.74;
pub(crate) const WIDTHS: [f32; 40] = [0.432, 0.266, 0.432, 0.432, 0.471, 0.432, 0.432, 0.432, 0.432, 0.432, 0.497, 0.432, 0.458, 0.458, 0.394, 0.381, 0.484, 0.445, 0.099, 0.343, 0.445, 0.381, 0.548, 0.458, 0.509, 0.420, 0.509, 0.432, 0.420, 0.458, 0.445, 0.484, 0.650, 0.458, 0.471, 0.432, 0.420, 0.317, 0.099, 0.381];

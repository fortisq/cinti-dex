//! Who is near: everybody sorted into squares, anew in every step.
use crate::geo::V2;

/// Squares along one side at most. A larger map is folded: far places share a square, and who is far is left out. So a
/// step costs the same on a map of any size.
const MOST: i32 = 128;

#[derive(Default)]
pub(crate) struct Bins {
    low: V2,
    size: f32,
    /// Squares of the whole map.
    wide: i32,
    deep: i32,
    /// Those there really are.
    nx: i32,
    nz: i32,
    start: Vec<u32>,
    items: Vec<(u32, V2)>,
}

impl Bins {
    pub fn new(low: V2, high: V2, size: f32) -> Bins {
        let wide = ((high.x - low.x) / size).ceil().max(1.0) as i32;
        let deep = ((high.z - low.z) / size).ceil().max(1.0) as i32;
        let (nx, nz) = (wide.min(MOST), deep.min(MOST));
        Bins { low, size, wide, deep, nx, nz, start: vec![0; (nx * nz) as usize + 1], items: Vec::new() }
    }
    fn place(&self, p: V2) -> (i32, i32) {
        (
            (((p.x - self.low.x) / self.size) as i32).clamp(0, self.wide - 1),
            (((p.z - self.low.z) / self.size) as i32).clamp(0, self.deep - 1),
        )
    }
    fn bin(&self, p: V2) -> usize {
        let (x, z) = self.place(p);
        ((z % self.nz) * self.nx + x % self.nx) as usize
    }
    pub fn fill(&mut self, who: impl Iterator<Item = (u32, V2)> + Clone) {
        self.start.iter_mut().for_each(|start| *start = 0);
        let mut count = 0;
        for (_, p) in who.clone() {
            let bin = self.bin(p);
            self.start[bin] += 1;
            count += 1;
        }
        let mut sum = 0;
        for start in &mut self.start {
            sum += *start;
            *start = sum;
        }
        self.items.resize(count, (0, V2::ZERO));
        for (number, p) in who {
            let bin = self.bin(p);
            self.start[bin] -= 1;
            self.items[self.start[bin] as usize] = (number, p);
        }
    }
    /// Everybody whose square is touched by the circle; the caller looks how near they really are.
    pub fn near(&self, p: V2, reach: f32) -> impl Iterator<Item = u32> + '_ {
        let (x0, z0) = self.place(V2 { x: p.x - reach, z: p.z - reach });
        let (x1, z1) = self.place(V2 { x: p.x + reach, z: p.z + reach });
        let (z1, folded) = (z1.min(z0 + self.nz - 1), self.wide > self.nx || self.deep > self.nz);
        // A row is one piece, or two where the map is folded.
        let (from, to) = if x1 - x0 + 1 >= self.nx { (0, self.nx - 1) } else { (x0 % self.nx, x1 % self.nx) };
        let pieces = if from <= to { [(from, to), (1, 0)] } else { [(from, self.nx - 1), (0, to)] };
        let far = reach + 2.0 * self.size;
        (z0..=z1).flat_map(move |z| {
            let row = z % self.nz * self.nx;
            pieces.into_iter().filter(|piece| piece.0 <= piece.1).flat_map(move |(from, to)| {
                let from = self.start[(row + from) as usize] as usize;
                let to = self.start[(row + to) as usize + 1] as usize;
                self.items[from..to].iter().filter(move |(_, at)| !folded || (at.x - p.x).abs() < far && (at.z - p.z).abs() < far).map(|item| item.0)
            })
        })
    }
}

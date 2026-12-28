//! What is connected with what: squares (for vehicles: poses) with the same number can be reached from each
//! other, so nobody is sent to, or searches for a way to, a place he can never get to.
//!
//! The numbers may be too hopeful, never too gloomy: when something is opened, lands grow together at once,
//! right there; when something is closed nothing happens until a search fails. Then all of it is counted
//! again, a little in every step.
use crate::geo::*;
use crate::ground::*;

#[derive(Default)]
pub(crate) struct Land {
    /// How many belong to each number.
    size: Vec<u32>,
    /// The largest of them.
    most: u32,
    /// The numbers can be relied on; before the first count and after a new map they cannot.
    pub known: bool,
    /// Something was closed since they were counted.
    doubt: bool,
    /// Has to be counted again.
    stale: bool,
    // The count that goes on.
    busy: bool,
    next: Vec<u16>,
    next_size: Vec<u32>,
    todo: Vec<u32>,
    at: usize,
}

type Beside = [(usize, f32, u8); 8];

impl Net {
    fn nodes(&self) -> usize {
        self.cost.len() * if self.walks { 1 } else { 8 }
    }
    fn is_open(&self, node: usize) -> bool {
        if self.walks {
            self.cost[node] != 0
        } else {
            self.may(node)
        }
    }
    fn beside_node(&self, node: usize, out: &mut Beside) -> usize {
        if !self.walks {
            return self.beside_pose(node, out);
        }
        let mut count = 0;
        for (number, step) in [(2, (1, 0)), (6, (-1, 0)), (0, (0, 1)), (4, (0, -1))] {
            if let Some(other) = self.beside(node, step).filter(|other| self.cost[*other] != 0 && self.joined(node, number, *other)) {
                out[count].0 = other;
                count += 1;
            }
        }
        count
    }
    /// The number of a node; 0 when it has none.
    pub fn number_of(&self, node: usize) -> u16 {
        let all = if self.walks { &self.label } else { &self.pose };
        all.get(node).copied().unwrap_or(0)
    }
    /// The square belongs to this land, as far as is known.
    pub fn on_land(&self, square: usize, land: u16) -> bool {
        self.cost[square] != 0 && (!self.land.known || self.label[square] == land)
    }
    /// It is not a small pocket somewhere: one gets about from there.
    pub fn is_large(&self, square: usize) -> bool {
        let size = |land: u16| self.land.size.get(land as usize).copied().unwrap_or(0);
        !self.land.known || size(self.label[square]) as u64 * 10 > self.land.most as u64
    }
    /// From this pose of a vehicle one gets to that land, as far as is known. 0: to any that is no small pocket.
    pub fn leads_to(&self, node: usize, land: u16) -> bool {
        let mine = self.number_of(node);
        let size = |land: u16| self.land.size.get(land as usize).copied().unwrap_or(0);
        !self.land.known || if land == 0 { size(mine) as u64 * 10 > self.land.most as u64 } else { mine == land }
    }
    /// Whether one can get from one node to another, as far as is known.
    pub fn linked(&self, a: usize, b: usize) -> bool {
        let (a, b) = (self.number_of(a), self.number_of(b));
        !self.land.known || a == b || a == 0 || b == 0
    }

    pub fn counting(&self) -> bool {
        self.land.stale || self.land.busy
    }
    /// Everything has changed.
    pub fn count_anew(&mut self) {
        self.land.stale = true;
        self.land.busy = false;
        self.land.known = false;
    }
    /// It is worked out, and what is connected with what is counted: somebody can be sent.
    pub fn usable(&self) -> bool {
        self.ready && !self.land.size.is_empty()
    }
    /// For the first time, all at once.
    pub fn count_first(&mut self) {
        if self.land.size.is_empty() && self.ready {
            self.count_anew();
            let mut all = i32::MAX;
            self.count(&mut all);
        }
    }
    pub fn closed(&mut self) {
        self.land.doubt = true;
    }
    /// A search has found no way where the numbers said there is one.
    pub fn no_link(&mut self) {
        if self.land.doubt && !self.counting() {
            self.land.stale = true;
        }
    }

    /// Counts on.
    pub fn count(&mut self, work: &mut i32) {
        let mut land = std::mem::take(&mut self.land);
        if !land.busy && land.stale {
            (land.stale, land.doubt, land.busy, land.at) = (false, false, true, 0);
            land.next.clear();
            land.next.resize(self.nodes(), 0);
            land.next_size = vec![0];
            land.todo.clear();
        }
        let mut beside: Beside = [(0, 0.0, 0); 8];
        // Much less to do for each than in a search.
        let each = if self.walks { 12 } else { 4 };
        while land.busy && *work > 0 {
            *work -= 1;
            for _ in 0..each {
                let Some(node) = land.todo.pop() else { break };
                let number = land.next[node as usize];
                land.next_size[number as usize] += 1;
                let many = self.beside_node(node as usize, &mut beside);
                for (other, ..) in &beside[..many] {
                    if land.next[*other] == 0 {
                        land.next[*other] = number;
                        land.todo.push(*other as u32);
                    }
                }
            }
            if !land.todo.is_empty() {
                continue;
            }
            // The next one that has no number yet.
            while land.at < land.next.len() && (land.next[land.at] != 0 || !self.is_open(land.at)) {
                land.at += 1;
            }
            if land.at < land.next.len() {
                // More lands than anybody needs: the last ones share a number.
                if land.next_size.len() < 60_000 {
                    land.next_size.push(0);
                }
                land.next[land.at] = (land.next_size.len() - 1) as u16;
                land.todo.push(land.at as u32);
                continue;
            }
            land.busy = false;
            land.known = true;
            std::mem::swap(&mut land.size, &mut land.next_size);
            land.most = land.size.iter().copied().max().unwrap_or(0);
            if self.walks {
                std::mem::swap(&mut self.label, &mut land.next);
            } else {
                std::mem::swap(&mut self.pose, &mut land.next);
                for square in 0..self.cost.len() {
                    self.label[square] = self.main_land(square, &land.size);
                }
            }
        }
        self.land = land;
    }

    /// Of all directions in which a vehicle can stand on a square, those that belong to the largest land count.
    fn main_land(&self, square: usize, size: &[u32]) -> u16 {
        let here = &self.pose[square * 8..square * 8 + 8];
        here.iter().copied().max_by_key(|one| size[*one as usize]).unwrap_or(0)
    }

    /// The land somebody at this point belongs to. A long vehicle right beside a wall stands on a little island of its
    /// own, from which it can only go to and fro along the wall: then it is the large land beside it.
    pub fn home(&self, p: V2) -> u16 {
        let here = self.land(p);
        if self.walks || here == 0 || !self.land.known {
            return here;
        }
        let size = |land: u16| self.land.size.get(land as usize).copied().unwrap_or(0);
        let reach = 5.5;
        let sees = |square: usize| {
            let to = self.middle(square);
            let parts = (p.dist(to) / (self.size * 0.7)).ceil().max(1.0) as i32;
            p.dist(to) < reach && (1..=parts).all(|k| self.cost_at(p.lerp(to, k as f32 / parts as f32)) != 0)
        };
        let better = |square: usize| size(self.label[square]) / 4 > size(here) && sees(square);
        self.nearest(p, (reach / self.size).ceil() as i32, better).map_or(here, |square| self.label[square])
    }

    /// Something was opened between these squares: what touches there now is one land.
    pub fn opened(&mut self, x: std::ops::Range<usize>, z: std::ops::Range<usize>) {
        if self.land.size.is_empty() || !self.land.known {
            self.land.stale = true;
            self.land.busy = false;
            return;
        }
        if self.counting() {
            // It has looked at some of it before.
            (self.land.busy, self.land.stale) = (false, true);
        }
        let mut land = std::mem::take(&mut self.land);
        let mut numbers = std::mem::take(if self.walks { &mut self.label } else { &mut self.pose });
        let per = if self.walks { 1 } else { 8 };
        let nx = self.nx;
        let nodes: Vec<usize> = z
            .clone()
            .flat_map(|z| x.clone().map(move |x| z * nx + x))
            .flat_map(|square| (0..per).map(move |dir| square * per + dir))
            .collect();
        let mut beside: Beside = [(0, 0.0, 0); 8];
        // What is new gets a number of its own first.
        let mut todo: Vec<usize> = Vec::new();
        for &node in &nodes {
            if !self.is_open(node) {
                numbers[node] = 0;
            } else if numbers[node] == 0 {
                if land.size.len() < 60_000 {
                    land.size.push(0);
                } else {
                    land.stale = true;
                }
                let number = (land.size.len() - 1) as u16;
                numbers[node] = number;
                todo.push(node);
                while let Some(node) = todo.pop() {
                    land.size[number as usize] += 1;
                    let many = self.beside_node(node, &mut beside);
                    for (other, ..) in &beside[..many] {
                        if numbers[*other] == 0 {
                            numbers[*other] = number;
                            todo.push(*other);
                        }
                    }
                }
            }
        }
        // Then those that touch become one: the larger one keeps its number.
        let mut root: Vec<u16> = (0..land.size.len()).map(|n| n as u16).collect();
        let find = |root: &[u16], mut n: u16| {
            while root[n as usize] != n {
                n = root[n as usize];
            }
            n
        };
        let mut joined = false;
        for &node in nodes.iter().filter(|node| self.is_open(**node)) {
            let many = self.beside_node(node, &mut beside);
            for (other, ..) in &beside[..many] {
                if numbers[*other] == numbers[node] {
                    continue;
                }
                let (a, b) = (find(&root, numbers[node]), find(&root, numbers[*other]));
                if a != b {
                    let (big, small) = if land.size[a as usize] >= land.size[b as usize] { (a, b) } else { (b, a) };
                    root[small as usize] = big;
                    land.size[big as usize] += land.size[small as usize];
                    joined = true;
                }
            }
        }
        if joined {
            let last: Vec<u16> = (0..root.len()).map(|n| find(&root, n as u16)).collect();
            numbers.iter_mut().for_each(|number| *number = last[*number as usize]);
        }
        if self.walks {
            self.label = numbers;
        } else {
            self.pose = numbers;
            if joined {
                for square in 0..self.cost.len() {
                    self.label[square] = self.main_land(square, &land.size);
                }
            } else {
                for z in z {
                    for x in x.clone() {
                        self.label[z * self.nx + x] = self.main_land(z * self.nx + x, &land.size);
                    }
                }
            }
        }
        self.land = land;
    }
}

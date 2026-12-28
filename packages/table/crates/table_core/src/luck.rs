//! All chance of a round, from one seed: the same seed and the same moves give the same round.

/// Only a move uses it. The opponents think with another one, so nobody can peek at the next card.
#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Luck {
    state: u64,
    used: u32,
}

impl Luck {
    pub fn new(seed: u64) -> Self {
        Luck { state: seed.wrapping_mul(0x9E37_79B9_7F4A_7C15) ^ 0x2545_F491_4F6C_DD1D, used: 0 }
    }
    /// Any number.
    pub fn next(&mut self) -> u64 {
        self.used += 1;
        self.state = self.state.wrapping_add(0x9E37_79B9_7F4A_7C15);
        mix(self.state)
    }
    /// 0 to `count` - 1, every one equally likely. 0 when `count` is 0.
    pub fn below(&mut self, count: usize) -> usize {
        if count < 2 {
            return 0;
        }
        let count = count as u64;
        let fair = u64::MAX - u64::MAX % count; // what is above it would make the small numbers likelier
        loop {
            let value = self.next();
            if value < fair {
                return (value % count) as usize;
            }
        }
    }
    /// 1 to `sides`.
    pub fn die(&mut self, sides: u8) -> u8 {
        self.below(sides.max(1) as usize) as u8 + 1
    }
    /// True in this part of all cases: `luck.chance(0.3)`.
    pub fn chance(&mut self, part: f32) -> bool {
        (self.next() >> 40) as f32 / (1u32 << 24) as f32 <= part && part > 0.0
    }
    /// Every order is equally likely (Fisher and Yates).
    pub fn shuffle<T>(&mut self, list: &mut [T]) {
        for last in (1..list.len()).rev() {
            let other = self.below(last + 1);
            list.swap(last, other);
        }
    }
    /// How often it was asked. Whoever compares two of these numbers knows whether a move had to do with chance.
    pub fn used(&self) -> u32 {
        self.used
    }
}

/// Stirs the bits of a number (SplitMix64).
pub(crate) fn mix(mut z: u64) -> u64 {
    z = (z ^ (z >> 30)).wrapping_mul(0xBF58_476D_1CE4_E5B9);
    z = (z ^ (z >> 27)).wrapping_mul(0x94D0_49BB_1331_11EB);
    z ^ (z >> 31)
}

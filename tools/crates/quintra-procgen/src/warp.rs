//! Warp Zones (#1926): where a run's rifts are, what the witnesses say, and
//! where each rift leads. The reference for `src/game/warp_plan.c`; spec
//! `docs/superpowers/specs/2026-12-28-warp-zones.md`.
//!
//! A pure function of the run seed, on a stream of its own. Every rift ahead
//! is the ONLY room of its dungeon that fits its three hints; the way back
//! fails exactly one of them. A dungeon that cannot do that has no rift.

use crate::law_lock::{self, Input};
use crate::rng::Xorshift32;
use crate::topology::{Maze, LANDMARKS, NONE};

/// The kinds of hint, in `Facts` order.
pub const KINDS: usize = 9;
pub const DOORS: usize = 0;
pub const HEIGHT: usize = 1;
pub const SIDE: usize = 2;
pub const WARDEN: usize = 3;
pub const WITNESS: usize = 4;
pub const EDGE: usize = 5;
pub const FAR: usize = 6;
pub const NORTH: usize = 7;
pub const SOUTH: usize = 8;

/// 0-based dungeons a rift ahead may be in: the first way, then the second.
pub const PAIRS: [[u8; 2]; 2] = [[2, 3], [4, 5]];
/// No way ahead leads past this dungeon (0-based): two bosses are left.
pub const LAST_TARGET: u8 = 7;
/// Of 16: a rift leads three stages ahead, not two.
pub const LEAP_IN_16: u8 = 4;
/// Of 16: the way back is in the first pair, if there is room for it.
pub const BACK_FIRST_IN_16: u8 = 4;
/// Provisional (Carmelo): of 16, one stage back; half the way; else stage 1.
pub const BACK_ONE_IN_16: u8 = 8;
pub const BACK_HALF_IN_16: u8 = 5;
/// Rooms between the entrance and a rift, at least.
pub const MIN_STEPS: u8 = 3;
/// Steps from the entrance that count as far.
pub const FAR_STEPS: u8 = 8;
const SALT: u32 = 0x5741_5250; // "WARP"
const WITNESSES: [u8; 4] = [5, 11, 17, 23];

pub type Facts = [u8; KINDS];

/// One dungeon as the hints see it.
pub struct Floor {
    pub size: u8,
    pub entry: u8,
    pub facts: Vec<Facts>,
    /// Rooms with no job, far enough in: a rift may be here.
    pub free: Vec<bool>,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Rift {
    pub bb: u8,
    pub cell: u8,
    /// The dungeon it leads to, 0-based.
    pub target: u8,
}

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Zone {
    pub ahead: Rift,
    /// The three kinds of hint, for the first, second and third witness.
    pub hints: [u8; 3],
    pub back: Option<Rift>,
    /// 1: what turns with the clock leads ahead; 0: it leads back.
    pub clockwise_ahead: u8,
}

fn veil_host(run_seed: u32, bb: u8, m: &Maze, inp: &Input) -> u8 {
    const GOLDEN: [u32; 9] = [
        0x0000_0000, 0x9E37_79B9, 0x3C6E_F372, 0xDAA6_6D2B, 0x78DD_E6E4,
        0x1715_609D, 0xB54C_DA56, 0x5384_540F, 0xF1BB_CDC8,
    ];
    let mut h = run_seed ^ GOLDEN[bb as usize] ^ 0x5645_494C;
    if h == 0 {
        h = 0x2545_F491;
    }
    h ^= h << 13;
    h ^= h >> 17;
    h ^= h << 5;
    let start = (h >> 8) as u8 % m.size;
    for dead_end in [true, false] {
        for i in 0..m.size {
            let c = (start + i) % m.size;
            if LANDMARKS.contains(&c) || c == inp.entry || c == inp.cache || c + 3 >= m.size
                || inp.roles.contains(&c) || (dead_end && m.degree(c) != 1)
            {
                continue;
            }
            return c;
        }
    }
    NONE
}

/// The rooms this stage's puzzle chamber (and the Kite Kennel) take.
fn chambers(bb: u8, m: &Maze, inp: &Input, host: u8) -> [u8; 2] {
    let free = |c: &u8| {
        !(*c == inp.entry || *c == inp.cache || *c == host || LANDMARKS.contains(c)
            || c % 6 == 0 || inp.roles.contains(c))
    };
    match bb {
        2 | 5 | 6 => {
            [(3..=m.size - 4).find(free).or_else(|| Some(1).filter(free)).unwrap_or(NONE), NONE]
        }
        0 => [NONE, NONE],
        _ => {
            let mut it = (1..=m.size - 4).rev().filter(free);
            let first = it.next().unwrap_or(NONE);
            [first, if bb == 3 { it.next().unwrap_or(NONE) } else { NONE }]
        }
    }
}

pub fn floor(run_seed: u32, bb: u8) -> Floor {
    let m = Maze::new(run_seed, bb);
    let (inp, _) = Input::for_seed(run_seed, bb);
    let altars = law_lock::generate(&inp).altars;
    let host = veil_host(run_seed, bb, &m, &inp);
    let rooms = chambers(bb, &m, &inp, host);
    let steps = m.distances(inp.entry);
    let witness = |c: u8| WITNESSES.contains(&c) && c < m.size - 3;
    let facts = (0..m.size)
        .map(|c| {
            let (row, off) = (c / 6, c % 6);
            let col = if row & 1 == 1 { 5 - off } else { off };
            let nb = m.nb[c as usize];
            let beside = |f: &dyn Fn(u8) -> bool| nb.iter().any(|&n| n != NONE && f(n)) as u8;
            [
                m.degree(c),
                if row < 2 { 0 } else { (row != 2) as u8 + 1 },
                (col >= 3) as u8,
                beside(&|n| n == inp.roles[2] || n == inp.roles[4]),
                beside(&witness),
                (col == 0 || col == 5) as u8,
                (steps[c as usize] >= FAR_STEPS) as u8,
                (nb[0] != NONE) as u8,
                (nb[2] != NONE) as u8,
            ]
        })
        .collect();
    let free = (0..m.size)
        .map(|c| {
            !(c == inp.entry || c >= m.size - 3 || matches!(c, 2 | 8 | 15) || WITNESSES.contains(&c)
                || c == inp.cache || c == host || rooms.contains(&c) || inp.roles.contains(&c)
                || altars.contains(&c) || steps[c as usize] < MIN_STEPS || steps[c as usize] == NONE)
        })
        .collect();
    Floor { size: m.size, entry: inp.entry, facts, free }
}

impl Floor {
    fn misses(&self, a: u8, b: u8, hints: &[u8; 3]) -> usize {
        let (a, b) = (&self.facts[a as usize], &self.facts[b as usize]);
        hints.iter().filter(|&&k| a[k as usize] != b[k as usize]).count()
    }

    /// Rooms (never the entrance) that fit all three hints about `cell`.
    pub fn fits(&self, cell: u8, hints: &[u8; 3]) -> usize {
        (0..self.size).filter(|&c| c != self.entry && self.misses(c, cell, hints) == 0).count()
    }

    /// The first room and hint set, from seeded starts, that leave one room
    /// (and, with `back`, a second free room that fails exactly one hint).
    fn pick(&self, room_at: u8, set_at: u8, back: bool) -> Option<(u8, [u8; 3], u8)> {
        let sets = hint_sets();
        for i in 0..self.size {
            let cell = (room_at + i) % self.size;
            if !self.free[cell as usize] {
                continue;
            }
            for j in 0..sets.len() {
                let h = sets[(set_at as usize + j) % sets.len()];
                if self.fits(cell, &h) != 1 {
                    continue;
                }
                if !back {
                    return Some((cell, h, NONE));
                }
                let other = (1..self.size)
                    .map(|k| (cell + k) % self.size)
                    .find(|&c| self.free[c as usize] && self.misses(c, cell, &h) == 1);
                if let Some(o) = other {
                    return Some((cell, h, o));
                }
            }
        }
        None
    }
}

/// All 84 sets of three kinds, in counting order.
pub fn hint_sets() -> Vec<[u8; 3]> {
    let n = KINDS as u8;
    (0..n).flat_map(|a| (a + 1..n).flat_map(move |b| (b + 1..n).map(move |c| [a, b, c]))).collect()
}

/// The run's rifts: the first pair's, then the second's.
pub fn plan(run_seed: u32) -> [Option<Zone>; 2] {
    let mut r = Xorshift32::new(run_seed ^ SALT);
    // Fixed draws, whatever is used: a rule that changes moves nothing else.
    let mut b = [0u8; 12];
    for v in &mut b {
        *v = (r.next_u32() >> 8) as u8;
    }
    let host = |pair: usize, back: bool| -> Option<(u8, u8, [u8; 3], u8)> {
        let first = (b[pair] & 1) as usize;
        [PAIRS[pair][first], PAIRS[pair][1 - first]].into_iter().find_map(|bb| {
            let f = floor(run_seed, bb);
            f.pick(b[2 + pair] % f.size, b[4 + pair] % 84, back).map(|(c, h, o)| (bb, c, h, o))
        })
    };
    let zone = |pair: usize, (bb, cell, hints, other): (u8, u8, [u8; 3], u8)| {
        let leap = 2 + (b[6 + pair] & 15 < LEAP_IN_16) as u8;
        Zone {
            ahead: Rift { bb, cell, target: (bb + leap).min(LAST_TARGET) },
            hints,
            back: (other != NONE).then(|| {
                let v = b[10] & 15;
                let target = if v < BACK_ONE_IN_16 {
                    bb - 1
                } else if v < BACK_ONE_IN_16 + BACK_HALF_IN_16 {
                    bb / 2
                } else {
                    0
                };
                Rift { bb, cell: other, target }
            }),
            clockwise_ahead: b[8 + pair] & 1,
        }
    };
    let early = (b[11] & 15 < BACK_FIRST_IN_16).then(|| host(0, true)).flatten();
    let first = early.or_else(|| host(0, false));
    let second = if early.is_some() { host(1, false) } else { host(1, true).or_else(|| host(1, false)) };
    [first.map(|h| zone(0, h)), second.map(|h| zone(1, h))]
}

#[cfg(test)]
mod tests {
    use super::*;

    fn seeds() -> impl Iterator<Item = u32> {
        let mut r = Xorshift32::new(0x1926_0001);
        (0..6000).map(move |_| r.next_u32())
    }

    #[test]
    fn every_rift_can_be_worked_out_and_shares_no_job() {
        let (mut n, mut ways, mut backs, mut none, mut early) = (0, [0; 2], 0, 0, 0);
        let mut targets = [0; 9];
        for s in seeds() {
            n += 1;
            let p = plan(s);
            none += p.iter().all(Option::is_none) as u32;
            let mut back = 0;
            for (i, z) in p.iter().enumerate() {
                let Some(z) = z else { continue };
                ways[i] += 1;
                let f = floor(s, z.ahead.bb);
                assert!(PAIRS[i].contains(&z.ahead.bb));
                assert_eq!(f.fits(z.ahead.cell, &z.hints), 1, "{s:08X}: not the only room");
                assert!(z.ahead.target > z.ahead.bb && z.ahead.target <= LAST_TARGET);
                let mut rooms = vec![z.ahead.cell];
                if let Some(b) = z.back {
                    back += 1;
                    early += (i == 0) as u32;
                    targets[b.target as usize] += 1;
                    assert_eq!(b.bb, z.ahead.bb);
                    assert!(b.target < b.bb, "{s:08X}: the way back leads on");
                    assert_ne!(b.cell, z.ahead.cell);
                    assert_eq!(f.misses(b.cell, z.ahead.cell, &z.hints), 1, "{s:08X}");
                    rooms.push(b.cell);
                }
                // The rules again, from the maps themselves and not from `free`.
                let m = Maze::new(s, z.ahead.bb);
                let (inp, _) = Input::for_seed(s, z.ahead.bb);
                let altars = law_lock::generate(&inp).altars;
                for c in rooms {
                    assert!(c < m.size - 3, "{s:08X}: merchant, sanctuary or Colossus");
                    assert!(!inp.roles.contains(&c), "{s:08X}: a mission room or a mini-boss");
                    assert!(!altars.contains(&c) && c != inp.cache && c != inp.entry);
                    assert!(![2, 5, 8, 11, 15, 17, 23].contains(&c));
                    assert!(m.distances(inp.entry)[c as usize] >= MIN_STEPS);
                }
            }
            assert!(back <= 1, "{s:08X}: two ways back");
            backs += back;
        }
        println!("{n} seeds: first way {ways:?}, a way back {backs} ({early} early), none at all {none}, back to {targets:?}");
        assert!(ways[0] * 100 >= n * 85 && ways[1] * 100 >= n * 97 && backs * 100 >= n * 97);
    }

    #[test]
    fn the_same_seed_is_the_same_plan() {
        for s in seeds().take(300) {
            assert_eq!(plan(s), plan(s));
        }
    }
}

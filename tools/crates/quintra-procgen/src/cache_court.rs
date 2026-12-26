//! The Farfold Cache's corner and framing (#1820): mirrors
//! `src/game/cache_court.c`.
//!
//! The room is 31 x 31 with a cross of open lanes at x 9..10 and y 8..9. The
//! relic lies in one of the four corners, inside one of six framings drawn
//! for the north-west corner and mirrored to the others. Both choices come
//! from the run seed and the stage, never from the room's RNG stream.

use crate::room::{room_seed, STAGE_START};
use crate::topology::{cache_cell, mission_graph, Maze};

pub const FRAMES: usize = 6;
/// Framing size; `u` counts from the side wall, `v` from the top or bottom one.
pub const FRAME_W: usize = 8;
pub const FRAME_H: usize = 7;
/// Floor kept open on the two inner sides, so no framing leaves a slit.
pub const APRON: usize = 2;
const SIDE: u8 = 29;

const FLOOR: u8 = 1;
const PILLAR: u8 = 21;
const CRYSTAL: u8 = 22;
const RUBBLE: u8 = 23;
const SPIKES: u8 = 31;
const SWITCH: u8 = 33;

/// `#` pillar, `c` crystal, `x` the stage's accent, `r` rubble under the
/// relic, `s` a lit tile, `.` floor.
pub const FRAME: [[&str; FRAME_H]; FRAMES] = [
    // Four crystals round an open altar.
    ["c....c..", "........", "..rr....", ".srrs...", "........", "c....c..", "........"],
    // A vault with one wide gate.
    [".......#", ".......#", "..rr....", ".srrs...", "........", "########", "........"],
    // Blocks of cover at three sides.
    [".....##.", ".....##.", "..rr....", ".srrs...", "........", "##...##.", "........"],
    // A keep with two gates.
    [".......#", ".......#", ".rr.....", "srrs....", "........", "###..###", "........"],
    // A low wall and a band of the stage's accent.
    ["....x..#", "....x..#", ".rr....#", "srrs...#", "........", "xxxx....", "........"],
    // Two blocks stand between the relic and the room.
    ["........", "........", ".rr..##.", "srrs.##.", "........", "..##....", "........"],
];
/// The relic's upper left tile.
pub const RELIC: [(u8, u8); FRAMES] = [(2, 2), (2, 2), (2, 2), (1, 2), (1, 2), (1, 2)];
/// Where the guards stand: upper left tile of a 2 x 2 body.
pub const POCKET: [[(u8, u8); 3]; FRAMES] = [
    [(5, 2), (2, 5), (0, 2)],
    [(5, 0), (5, 2), (2, 0)],
    [(3, 0), (3, 5), (0, 2)],
    [(4, 0), (5, 2), (3, 5)],
    [(5, 0), (5, 3), (4, 5)],
    [(3, 0), (4, 5), (0, 5)],
];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Court {
    /// Bit 0: east, bit 1: south.
    pub corner: u8,
    pub frame: u8,
}

fn mix32(a: u32, b: u32) -> u32 {
    let mut x = a ^ b.wrapping_mul(0x9E37_79B9);
    x ^= x >> 16;
    x = x.wrapping_mul(0x7FEB_352D);
    x ^= x >> 15;
    x = x.wrapping_mul(0x846C_A68B);
    x ^ (x >> 16)
}

/// The choice at the head of `cache_court_stamp`. A room that may hold a
/// disguised secret keeps the north-west free for it.
pub fn pick(run_seed: u32, bosses_beaten: u8, room_counter: u8) -> Court {
    let h = mix32(run_seed, 0x4641_5246 ^ bosses_beaten as u32);
    let mut corner = (h & 3) as u8;
    if corner == 0 && (room_seed(run_seed, 0, room_counter) >> 16) & 31 <= 2 {
        corner = 1;
    }
    Court { corner, frame: ((h >> 8) as u8) % FRAMES as u8 }
}

/// The cache room of a seeded stage.
pub fn of_stage(run_seed: u32, bosses_beaten: u8) -> Court {
    let maze = Maze::new(run_seed, bosses_beaten);
    let cell = cache_cell(&maze, &mission_graph(&maze, maze.entry_cell()));
    pick(run_seed, bosses_beaten, STAGE_START[bosses_beaten as usize] + cell)
}

impl Court {
    /// World tile of a local cell; `size` 2 gives the upper left tile of a
    /// mirrored 2 x 2 body.
    pub fn at(&self, u: u8, v: u8, size: u8) -> (u8, u8) {
        let m = |far: bool, k: u8| if far { SIDE + 1 - k - size } else { 1 + k };
        (m(self.corner & 1 != 0, u), m(self.corner & 2 != 0, v))
    }

    pub fn relic(&self) -> (u8, u8) {
        let (u, v) = RELIC[self.frame as usize];
        self.at(u, v, 2)
    }

    /// Every tile the framing writes, apron first.
    pub fn tiles(&self, bosses_beaten: u8) -> Vec<(u8, u8, u8)> {
        let accent = if matches!(bosses_beaten % 9, 2 | 4 | 7) { SPIKES } else { RUBBLE };
        let mut out = Vec::new();
        for v in 0..FRAME_H + APRON {
            for u in 0..FRAME_W + APRON {
                let c = if u < FRAME_W && v < FRAME_H {
                    FRAME[self.frame as usize][v].as_bytes()[u]
                } else {
                    b'.'
                };
                let t = match c {
                    b'#' => PILLAR,
                    b'c' => CRYSTAL,
                    b'x' => accent,
                    b'r' => RUBBLE,
                    b's' => SWITCH,
                    _ => FLOOR,
                };
                let (x, y) = self.at(u as u8, v as u8, 1);
                out.push((x, y, t));
            }
        }
        out
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn all() -> impl Iterator<Item = Court> {
        (0..4).flat_map(|corner| (0..FRAMES as u8).map(move |frame| Court { corner, frame }))
    }

    /// The box alone, everything outside it floor, the outer wall solid.
    fn field(c: Court) -> Vec<Vec<u8>> {
        let mut m = vec![vec![FLOOR; 31]; 31];
        for i in 0..31 {
            m[0][i] = 2;
            m[30][i] = 2;
            m[i][0] = 2;
            m[i][30] = 2;
        }
        for (x, y, t) in c.tiles(2) {
            m[y as usize][x as usize] = t;
        }
        m
    }

    fn hard(t: u8) -> bool {
        matches!(t, 2 | PILLAR | CRYSTAL)
    }

    /// The hero's strict body: a clear 2 x 2 with no pillar above it.
    fn stands(m: &[Vec<u8>], x: usize, y: usize) -> bool {
        (0..2).all(|j| (0..2).all(|i| !hard(m[y + j][x + i])))
            && (0..2).all(|i| m[y - 1][x + i] != PILLAR)
    }

    #[test]
    fn relic_and_pockets_are_reached_in_every_corner() {
        for c in all() {
            let m = field(c);
            let mut seen = vec![vec![false; 31]; 31];
            let mut todo = vec![(9usize, 8usize)];
            while let Some((x, y)) = todo.pop() {
                if seen[y][x] || !stands(&m, x, y) {
                    continue;
                }
                seen[y][x] = true;
                todo.extend([(x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)]);
                todo.retain(|&(x, y)| (1..29).contains(&x) && (1..29).contains(&y));
            }
            let (rx, ry) = c.relic();
            assert!(seen[ry as usize][rx as usize], "{c:?}: relic");
            for &(u, v) in &POCKET[c.frame as usize] {
                let (x, y) = c.at(u, v, 2);
                assert!(seen[y as usize][x as usize], "{c:?}: pocket {u},{v}");
            }
        }
    }

    /// The hero walks the door lanes at y 60, four pixels up into row 7.
    #[test]
    fn no_pillar_over_the_door_lane() {
        for art in FRAME {
            assert!(!art[FRAME_H - 1].contains('#'), "{art:?}");
        }
    }

    #[test]
    fn no_one_tile_slits() {
        for c in all() {
            let m = field(c);
            for y in 1..30 {
                for x in 1..30 {
                    assert!(
                        hard(m[y][x])
                            || !(hard(m[y][x - 1]) && hard(m[y][x + 1])
                                || hard(m[y - 1][x]) && hard(m[y + 1][x])),
                        "{c:?}: slit at {x},{y}"
                    );
                }
            }
        }
    }

    #[test]
    fn clear_of_every_door() {
        for c in all() {
            let (x, y) = c.relic();
            let (x, y) = (x as i32 * 8, y as i32 * 8);
            // Upper left pixel of the hero in each door.
            for (dx, dy) in [(72, 0), (232, 60), (72, 232), (0, 60)] {
                assert!((x - dx).abs().max((y - dy).abs()) >= 32, "{c:?}");
            }
        }
    }

    #[test]
    fn corners_and_framings_are_even() {
        let mut corners = [0u32; 4];
        let mut frames = [0u32; FRAMES];
        let mut pairs = std::collections::HashSet::new();
        for s in 0..400u32 {
            let seed = s.wrapping_mul(2_654_435_761) ^ 0x1820;
            let run: Vec<Court> = (0..9).map(|bb| of_stage(seed, bb)).collect();
            assert!(run.iter().any(|c| c.corner != run[0].corner), "{seed:08x}");
            for c in run {
                corners[c.corner as usize] += 1;
                frames[c.frame as usize] += 1;
                pairs.insert((c.corner, c.frame));
            }
        }
        for n in corners {
            assert!((756..=1044).contains(&n), "{corners:?}");
        }
        for n in frames {
            assert!((500..=700).contains(&n), "{frames:?}");
        }
        assert_eq!(pairs.len(), 24);
    }
}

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

/// Large walls of a cache's own: blocks of pillars, `(x, y, width, height)`.
/// The stage's silhouette covers columns 1..18 of rows 1..15 afterwards.
pub const PLANS: usize = 5;
pub const PLAN: [&[(u8, u8, u8, u8)]; PLANS - 1] = [
    // Island: one great block, four small ones.
    &[(14, 12, 9, 6), (24, 3, 3, 3), (25, 20, 3, 4), (14, 22, 4, 3), (3, 20, 4, 3)],
    // Weave: long walls to walk round.
    &[(13, 12, 2, 10), (18, 17, 2, 13), (23, 12, 2, 11), (20, 1, 2, 5), (25, 3, 2, 5),
      (3, 19, 6, 2), (4, 25, 6, 2)],
    // Cloister: two galleries with offset gates.
    &[(12, 12, 7, 2), (22, 12, 8, 2), (1, 18, 6, 2), (12, 18, 3, 2), (18, 18, 12, 2),
      (13, 23, 2, 2), (18, 23, 2, 2), (23, 23, 2, 2), (21, 3, 2, 2), (26, 3, 2, 2),
      (4, 23, 2, 2)],
    // Diamond: a ring of stones round an open court.
    &[(19, 12, 3, 2), (14, 14, 3, 2), (24, 14, 3, 2), (12, 18, 2, 4), (27, 18, 3, 4),
      (14, 24, 3, 2), (24, 24, 3, 2), (19, 26, 3, 2), (22, 1, 2, 5), (27, 3, 3, 2),
      (3, 19, 3, 3), (5, 25, 3, 3)],
];

#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Court {
    /// Bit 0: east, bit 1: south.
    pub corner: u8,
    pub frame: u8,
    /// Bit 0: the inside swapped left to right, bit 1: top to bottom.
    pub turn: u8,
    /// 0: the walls every large room has. 1..4: `PLAN`.
    pub plan: u8,
}

fn mix32(a: u32, b: u32) -> u32 {
    let mut x = a ^ b.wrapping_mul(0x9E37_79B9);
    x ^= x >> 16;
    x = x.wrapping_mul(0x7FEB_352D);
    x ^= x >> 15;
    x = x.wrapping_mul(0x846C_A68B);
    x ^ (x >> 16)
}

/// `cache_court_plan`'s choice. A room that may hold a disguised secret keeps
/// the north-west free for it, and the walls every large room has.
pub fn pick(run_seed: u32, bosses_beaten: u8, room_counter: u8) -> Court {
    let h = mix32(run_seed, 0x4641_5246 ^ bosses_beaten as u32);
    // Twenty shapes, walked in steps that share no factor with 20: a run never
    // repeats one, and walls and turn both change from stage to stage.
    let s = mix32(run_seed, 0x5741_4C4C);
    let step = [1u32, 3, 7, 9, 11, 13, 17, 19][(s >> 8 & 7) as usize];
    let shape = (((s & 0xFF) % 20 + (bosses_beaten % 9) as u32 * step) % 20) as u8;
    let mut c = Court {
        corner: (h & 3) as u8,
        frame: ((h >> 8) as u8) % FRAMES as u8,
        turn: shape & 3,
        plan: shape % PLANS as u8,
    };
    if (room_seed(run_seed, 0, room_counter) >> 16) & 31 <= 2 {
        c.corner = c.corner.max(1);
        c.turn = 0;
        c.plan = 0;
    }
    c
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

    /// Pillars of the room's own large walls, turned, where neither a lane nor
    /// the framing went over them.
    pub fn walls(&self) -> Vec<(u8, u8)> {
        let framing: Vec<(u8, u8)> =
            self.tiles(0).iter().map(|&(x, y, _)| (x, y)).collect();
        let mut out = Vec::new();
        if self.plan == 0 {
            return out;
        }
        for &(x0, y0, w, h) in PLAN[self.plan as usize - 1] {
            for y in y0..y0 + h {
                for x in x0..x0 + w {
                    let x = if self.turn & 1 != 0 { SIDE + 1 - x } else { x };
                    let y = if self.turn & 2 != 0 { SIDE + 1 - y } else { y };
                    let lane = matches!(x, 9 | 10) || matches!(y, 7..=9);
                    if !lane && !framing.contains(&(x, y)) {
                        out.push((x, y));
                    }
                }
            }
        }
        out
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
        (0..4).flat_map(|corner| {
            (0..FRAMES as u8).map(move |frame| Court { corner, frame, turn: 0, plan: 0 })
        })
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
        for (x, y) in c.walls() {
            m[y as usize][x as usize] = PILLAR;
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

    /// The new plans alone: in every corner, framing and turn all floor hangs
    /// together, and nothing leaves a slit of its own.
    #[test]
    fn plans_have_no_pockets_and_no_slits() {
        for c in all() {
            for turn in 0..4 {
                for plan in 1..PLANS as u8 {
                    let c = Court { turn, plan, ..c };
                    let m = field(c);
                    let clear = |x: usize, y: usize| {
                        (0..2).all(|j| (0..2).all(|i| !hard(m[y + j][x + i])))
                    };
                    // A stage may begin in this room, the hero at (72, 60).
                    for (x, y) in [(9, 7), (10, 7), (9, 8), (10, 8), (9, 9), (10, 9)] {
                        assert!(!hard(m[y][x]), "{c:?}: the start is walled in");
                    }
                    let mut seen = vec![vec![false; 31]; 31];
                    let mut todo = vec![(9usize, 8usize)];
                    while let Some((x, y)) = todo.pop() {
                        if x < 1 || y < 1 || x > 28 || y > 28 || seen[y][x] || !clear(x, y) {
                            continue;
                        }
                        seen[y][x] = true;
                        todo.extend([(x - 1, y), (x + 1, y), (x, y - 1), (x, y + 1)]);
                    }
                    for y in 1..30 {
                        for x in 1..30 {
                            if x < 29 && y < 29 {
                                assert!(!clear(x, y) || seen[y][x], "{c:?}: pocket {x},{y}");
                            }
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
        let mut shapes = std::collections::HashSet::new();
        for s in 0..400u32 {
            let seed = s.wrapping_mul(2_654_435_761) ^ 0x1820;
            let run: Vec<Court> = (0..9).map(|bb| of_stage(seed, bb)).collect();
            assert!(run.iter().any(|c| c.corner != run[0].corner), "{seed:08x}");
            for c in run {
                corners[c.corner as usize] += 1;
                frames[c.frame as usize] += 1;
                pairs.insert((c.corner, c.frame));
                shapes.insert((c.turn, c.plan));
            }
        }
        for n in corners {
            assert!((756..=1044).contains(&n), "{corners:?}");
        }
        for n in frames {
            assert!((500..=700).contains(&n), "{frames:?}");
        }
        assert_eq!(pairs.len(), 24);
        assert_eq!(shapes.len(), 20);
    }
}

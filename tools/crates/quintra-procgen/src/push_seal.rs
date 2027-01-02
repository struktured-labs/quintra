//! Push Seal (crate onto socket) reference model, mirroring
//! `src/game/push_seal.c`, `prepare_push` in `src/game/puzzle.c` and the
//! crate rules in `src/game/room.c`.
//!
//! #2065: a route is one of sixteen shapes (eight for stage 1, 14 shoves;
//! eight for stage 2, 18 shoves), mirrored by two seed bits. It heads away
//! from the gold first, crosses its own path and ends 4 to 7 tiles from the
//! start, off its row and column. The crate may be shoved anywhere in its
//! field (#1770). The room opens when it reaches the socket after standing on
//! every tile of the route in order; reaching it any other way, or spending
//! twice the route's shoves, puts it back at the start.
//!
//! The tests check SHAPES against push_seal.c, then search every state a
//! player can shove the crate into. They prove that every route works from
//! any hero position, that a shove is always left to make (so the budget
//! always runs out and no crate can be wedged), and that the walls stay two
//! tiles away from every crate.

use std::collections::{HashSet, VecDeque};

/// The cleared floor, in tiles: the core inside its walls.
pub const FLOOR: (i32, i32, i32, i32) = (1, 1, 18, 15);
/// The crate's field, by its top-left tile (PUSH_SEAL_MIN / MAX in puzzle.h).
pub const FIELD: (i32, i32, i32, i32) = (3, 3, 15, 12);

const DIRS: [(i32, i32); 4] = [(1, 0), (-1, 0), (0, 1), (0, -1)];

/// push_seal.c `shapes`: shove count, unmirrored start, and the ways, two
/// bits each (0 right, 1 left, 2 down, 3 up), first shove lowest.
pub const SHAPES: [(u8, u8, u8, [u8; 5]); 16] = [
    (14, 9, 7, [0xD5, 0x03, 0xAA, 0x02, 0x00]),
    (14, 9, 7, [0xA0, 0xF5, 0x7F, 0x09, 0x00]),
    (14, 9, 7, [0xF5, 0x83, 0x0A, 0x0F, 0x00]),
    (14, 9, 7, [0x2A, 0xFC, 0x55, 0x0F, 0x00]),
    (14, 9, 7, [0x80, 0x56, 0x7F, 0x05, 0x00]),
    (14, 9, 7, [0x0F, 0x5A, 0x55, 0x09, 0x00]),
    (14, 9, 7, [0x0A, 0x5F, 0x7D, 0x05, 0x00]),
    (14, 9, 7, [0x5F, 0x0A, 0x80, 0x02, 0x00]),
    (18, 9, 7, [0x00, 0x6A, 0xD5, 0x5F, 0x0A]),
    (18, 9, 7, [0x95, 0x02, 0x3F, 0xA8, 0x06]),
    (18, 9, 7, [0xC0, 0x5F, 0xA9, 0x55, 0x0F]),
    (18, 9, 9, [0x3F, 0xF0, 0xA5, 0x0A, 0x0A]),
    (18, 9, 8, [0xF0, 0x5F, 0xAA, 0xF5, 0x0F]),
    (18, 9, 7, [0xF5, 0x03, 0x6A, 0xA9, 0x00]),
    (18, 9, 7, [0x55, 0x0F, 0xA8, 0x00, 0x0F]),
    (18, 9, 7, [0xAA, 0xF5, 0x0F, 0x7F, 0x09]),
];

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct PushRoom {
    pub shape: usize,
    pub mirror_x: bool,
    pub mirror_y: bool,
    pub crate_x: i32,
    pub crate_y: i32,
}

/// push_seal_prepare: the low seed byte picks the shape (bits 0-2) and the
/// mirrors (bits 3 and 4); `stage` 0 or 1 picks the shape set.
pub fn push_room(seed: u32, stage: u32) -> PushRoom {
    let shape = (seed & 7) as usize + if stage > 0 { 8 } else { 0 };
    let (mirror_x, mirror_y) = (seed & 8 != 0, seed & 16 != 0);
    let (_, sx, sy, _) = SHAPES[shape];
    let x = if mirror_x { 18 - sx as i32 } else { sx as i32 };
    let y = if mirror_y { 15 - sy as i32 } else { sy as i32 };
    PushRoom { shape, mirror_x, mirror_y, crate_x: x, crate_y: y }
}

/// The cart refuses shoves out of the crate's field and into a doorway's
/// approach.
pub fn crate_pos_forbidden(nx: i32, ny: i32) -> bool {
    nx < FIELD.0 || nx > FIELD.2 || ny < FIELD.1 || ny > FIELD.3
        || ((nx <= 3 || nx >= 15) && ny <= 10 && ny + 1 >= 7)
        || ((ny <= 3 || ny >= 12) && nx <= 12 && nx + 1 >= 7)
}

/// A 2x2 hero body on the floor, clear of the crate.
fn body_free(x: i32, y: i32, cx: i32, cy: i32) -> bool {
    x >= FLOOR.0 && x < FLOOR.2 && y >= FLOOR.1 && y < FLOOR.3
        && ((x - cx).abs() >= 2 || (y - cy).abs() >= 2)
}

/// Flush against the crate's face and leaning into it.
fn touching(x: i32, y: i32, cx: i32, cy: i32, d: (i32, i32)) -> bool {
    match d {
        (1, 0) => x + 2 == cx && (y - cy).abs() <= 1,
        (-1, 0) => x == cx + 2 && (y - cy).abs() <= 1,
        (0, 1) => y + 2 == cy && (x - cx).abs() <= 1,
        _ => y == cy + 2 && (x - cx).abs() <= 1,
    }
}

/// Every hero tile reachable on foot from (hx, hy) round a crate.
fn walk(hx: i32, hy: i32, cx: i32, cy: i32) -> HashSet<(i32, i32)> {
    let mut seen = HashSet::from([(hx, hy)]);
    let mut q = VecDeque::from([(hx, hy)]);
    while let Some((x, y)) = q.pop_front() {
        for (dx, dy) in DIRS {
            let n = (x + dx, y + dy);
            if body_free(n.0, n.1, cx, cy) && seen.insert(n) {
                q.push_back(n);
            }
        }
    }
    seen
}

impl PushRoom {
    /// The way of each shove, mirrored, as a step.
    pub fn ways(&self) -> Vec<(i32, i32)> {
        let (n, _, _, packed) = SHAPES[self.shape];
        (0..n as usize)
            .map(|k| {
                let mut w = (packed[k / 4] >> (2 * (k % 4))) & 3;
                if w < 2 && self.mirror_x || w >= 2 && self.mirror_y {
                    w ^= 1;
                }
                DIRS[w as usize]
            })
            .collect()
    }
    /// The crate tiles of the route after the start, the socket last.
    pub fn route(&self) -> Vec<(i32, i32)> {
        let (mut x, mut y) = (self.crate_x, self.crate_y);
        self.ways()
            .into_iter()
            .map(|(dx, dy)| {
                x += dx;
                y += dy;
                (x, y)
            })
            .collect()
    }
    pub fn socket(&self) -> (i32, i32) {
        *self.route().last().unwrap()
    }
    /// Shoves before the crate goes back.
    pub fn budget(&self) -> usize {
        2 * self.route().len()
    }
    /// Can a hero at (hx, hy) play the route's shoves one after another?
    pub fn solves_from(&self, hx: i32, hy: i32) -> bool {
        let (mut x, mut y, mut hero) = (self.crate_x, self.crate_y, (hx, hy));
        for (nx, ny) in self.route() {
            let d = (nx - x, ny - y);
            if crate_pos_forbidden(nx, ny) {
                return false;
            }
            let from = walk(hero.0, hero.1, x, y);
            match from.iter().find(|h| touching(h.0, h.1, x, y, d)) {
                Some(&h) => hero = h,
                None => return false,
            }
            x = nx;
            y = ny;
        }
        true
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn rooms() -> HashSet<PushRoom> {
        (0..2u32).flat_map(|stage| (0..32u32).map(move |s| push_room(s, stage))).collect()
    }

    fn hero_tiles(cx: i32, cy: i32) -> impl Iterator<Item = (i32, i32)> {
        (FLOOR.1..FLOOR.3)
            .flat_map(|y| (FLOOR.0..FLOOR.2).map(move |x| (x, y)))
            .filter(move |&(x, y)| body_free(x, y, cx, cy))
    }

    /// SHAPES is push_seal.c's table, row for row.
    #[test]
    fn shapes_match_the_cart() {
        let path = concat!(env!("CARGO_MANIFEST_DIR"), "/../../../src/game/push_seal.c");
        let text = std::fs::read_to_string(path).expect("push_seal.c");
        let body = text.split("// PUSH_SEAL_SHAPES_BEGIN").nth(1).unwrap()
            .split("// PUSH_SEAL_SHAPES_END").next().unwrap();
        let rows: Vec<Vec<u8>> = body.lines()
            .map(|l| l.split("//").next().unwrap())
            .filter(|l| l.contains('{'))
            .map(|l| l.replace(['{', '}'], " ").split(',')
                .map(str::trim).filter(|t| !t.is_empty())
                .map(|t| match t.strip_prefix("0x") {
                    Some(h) => u8::from_str_radix(h, 16).unwrap(),
                    None => t.parse().unwrap(),
                })
                .collect())
            .collect();
        assert_eq!(rows.len(), SHAPES.len());
        for (row, &(n, x, y, w)) in rows.iter().zip(SHAPES.iter()) {
            assert_eq!(row[..], [n, x, y, w[0], w[1], w[2], w[3], w[4]]);
        }
    }

    #[test]
    fn every_push_seal_is_long_wrong_way_first_and_solvable_from_anywhere() {
        let all = rooms();
        assert_eq!(all.len(), 64, "a seed bit does nothing");
        for r in all {
            let route = r.route();
            let want = if r.shape < 8 { 14 } else { 18 };
            assert_eq!(route.len(), want, "{r:?}");
            let (sx, sy) = r.socket();
            let (dx, dy) = (sx - r.crate_x, sy - r.crate_y);
            // The gold looks near: 4 to 7 tiles, off the start's row and
            // column. The first shove never heads toward it.
            assert!((4..=7).contains(&(dx.abs() + dy.abs())) && dx != 0 && dy != 0, "{r:?}");
            let (wx, wy) = r.ways()[0];
            assert!(wx * dx + wy * dy <= 0, "{r:?} starts toward the gold");
            // It loops: the crate stands on some tile twice.
            let mut tiles = vec![(r.crate_x, r.crate_y)];
            tiles.extend(&route);
            let distinct: HashSet<_> = tiles.iter().collect();
            assert!(distinct.len() < tiles.len(), "{r:?} never crosses itself");
            // The gold is touched only at the end, and never by the start.
            assert!(!tiles[..tiles.len() - 1].contains(&(sx, sy)), "{r:?}");
            // The floor round the crate is one piece, so one hero stands
            // for all of them.
            let (hx, hy) = hero_tiles(r.crate_x, r.crate_y).next().unwrap();
            assert_eq!(walk(hx, hy, r.crate_x, r.crate_y),
                hero_tiles(r.crate_x, r.crate_y).collect(), "{r:?} splits the floor");
            assert!(r.solves_from(hx, hy), "{r:?}");
        }
    }

    /// Whatever has been shoved where, the hero can walk to a face of the
    /// crate that still moves. So every room is solved or runs its budget
    /// out, and a reset is the start state the test above solves.
    #[test]
    fn no_shove_can_wedge_a_crate() {
        // A state is a crate and the piece of floor the hero stands on.
        let mut seen: HashSet<((i32, i32), (i32, i32))> = HashSet::new();
        let mut q = VecDeque::new();
        for r in rooms() {
            let c = (r.crate_x, r.crate_y);
            for h in hero_tiles(c.0, c.1).take(1) {
                q.push_back((h, c));
            }
        }
        let mut crates = HashSet::new();
        while let Some((h, c)) = q.pop_front() {
            let floor = walk(h.0, h.1, c.0, c.1);
            if !seen.insert((*floor.iter().min().unwrap(), c)) {
                continue;
            }
            crates.insert(c);
            let mut shoves = 0;
            for &(x, y) in &floor {
                for d in DIRS {
                    let n = (c.0 + d.0, c.1 + d.1);
                    if touching(x, y, c.0, c.1, d) && !crate_pos_forbidden(n.0, n.1) {
                        shoves += 1;
                        q.push_back(((x, y), n));
                    }
                }
            }
            assert!(shoves > 0, "crate {c:?} is wedged with the hero at {h:?}");
        }
        // Free pushing: every tile the rules allow can be reached.
        let field = (FIELD.1..=FIELD.3)
            .flat_map(|y| (FIELD.0..=FIELD.2).map(move |x| (x, y)))
            .filter(|&(x, y)| !crate_pos_forbidden(x, y))
            .collect::<HashSet<_>>();
        assert_eq!(crates, field);
        assert!(field.len() >= 100, "only {} crate tiles", field.len());
    }
}

//! Push Seal (crate onto socket) reference model, mirroring
//! `prepare_push` in `src/game/puzzle.c`, push_seal.c and the crate rules in
//! `src/game/room.c`.
//!
//! The cart clears the 20x17 core and paints a crate, a pebbled turn mark and
//! a 2x2 gold socket on an L-shaped route. The crate may be shoved anywhere
//! in its field (#1770). The room opens when it reaches the socket after
//! standing on every tile of the route in order; reaching it any other way,
//! or spending twice the route's shoves, puts it back at the start.
//!
//! The tests search every state a player can shove the crate into. They prove
//! that the route works from any hero position, that a shove is always left
//! to make (so the budget always runs out and no crate can be wedged), and
//! that the walls stay two tiles away from every crate.

use std::collections::{HashSet, VecDeque};

/// The cleared floor, in tiles: the core inside its walls.
pub const FLOOR: (i32, i32, i32, i32) = (1, 1, 18, 15);
/// The crate's field, by its top-left tile (PUSH_SEAL_MIN / MAX in puzzle.h).
pub const FIELD: (i32, i32, i32, i32) = (3, 3, 15, 12);

const DIRS: [(i32, i32); 4] = [(1, 0), (-1, 0), (0, 1), (0, -1)];

#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash)]
pub struct PushRoom {
    pub vertical_first: bool,
    pub crate_x: i32,
    pub crate_y: i32,
    pub socket_x: i32,
    pub socket_y: i32,
}

pub fn push_room(seed: u32) -> PushRoom {
    let bit = |n: u32| ((seed >> n) & 1) as i32;
    let (mut x, mut y) = (4 + bit(4), 4 + bit(5));
    let (mut sx, mut sy) = (x + 5 + bit(2), y + 3 + bit(3));
    if bit(0) == 0 {
        x = 18 - x;
        sx = 18 - sx;
    }
    if bit(1) == 0 {
        y = 15 - y;
        sy = 15 - sy;
    }
    PushRoom { vertical_first: bit(6) != 0, crate_x: x, crate_y: y, socket_x: sx, socket_y: sy }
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
    /// The crate tiles of the route after the start, the socket last.
    pub fn route(&self) -> Vec<(i32, i32)> {
        let turn = if self.vertical_first {
            (self.crate_x, self.socket_y)
        } else {
            (self.socket_x, self.crate_y)
        };
        let (mut x, mut y) = (self.crate_x, self.crate_y);
        let mut out = Vec::new();
        for (tx, ty) in [turn, (self.socket_x, self.socket_y)] {
            while (x, y) != (tx, ty) {
                x += (tx - x).signum();
                y += (ty - y).signum();
                out.push((x, y));
            }
        }
        out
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
        (0..128u32).map(push_room).collect()
    }

    fn hero_tiles(cx: i32, cy: i32) -> impl Iterator<Item = (i32, i32)> {
        (FLOOR.1..FLOOR.3)
            .flat_map(|y| (FLOOR.0..FLOOR.2).map(move |x| (x, y)))
            .filter(move |&(x, y)| body_free(x, y, cx, cy))
    }

    #[test]
    fn every_push_seal_is_far_and_solvable_from_anywhere() {
        let all = rooms();
        assert_eq!(all.len(), 128, "a seed bit does nothing");
        for r in all {
            let route = r.route();
            assert!((8..=10).contains(&route.len()), "{r:?}: {} shoves", route.len());
            assert!((r.crate_x - r.socket_x).abs() >= 5 && (r.crate_y - r.socket_y).abs() >= 3);
            // Neither the socket nor the turn mark touches the crate.
            assert_eq!(*route.last().unwrap(), (r.socket_x, r.socket_y));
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

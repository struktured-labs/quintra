//! Prism Toggle (coupled switch-and-gate room) reference model and solver.
//!
//! The chamber templates and their gate wiring live in exactly one place,
//! the cart source `src/game/prism_layout.c`, between the
//! `PRISM-TEMPLATES-BEGIN/END` markers. This module parses them, applies the
//! seed transform of the cart (`prism_variant`), lays the chamber into the
//! 31x31 wide court and searches every variant over
//! (2x2 body position, bitmask of raised gates):
//!
//! * solvable from the outer ring with base movement + melee strikes only;
//! * the shortest solution has the strike count of its stage band, and no
//!   solution at all does with fewer return trips than the band asks for
//!   (`Band`): a return trip is a strike on a switch already struck, after
//!   another switch was struck in between (1 -> 2 -> 1 is one);
//! * the same holds for a hero whose shots reach every orb in a straight line;
//! * no softlock: from every state a hero can reach, even when shots, bombs
//!   or a boomerang flip switches from range, the goal stays reachable with
//!   melee alone (the seal then lowers every gate, so the ring is too);
//! * a strike that would raise a gate under the hero does nothing, as on the
//!   cart (`strike_blocked`);
//! * the solid spawn burrows (`BURROWS`) are walls in every one of these;
//! * the strike clock is at least twice the longest leg of the shortest
//!   solution, three times on Stage 1; a leg is the slowest hero's walk to the
//!   next switch (or the seal) plus the strike and the gates' pulse
//!   (`walks_fit_the_strike_clock`, #2071).

use std::collections::VecDeque;

pub const SRC: &str = include_str!("../../../../src/game/prism_layout.c");
pub const HDR: &str = include_str!("../../../../src/game/prism_toggle.h");
pub const W: usize = 31;
pub const H: usize = 31;
pub const TW: usize = 12;
pub const TH: usize = 11;
pub const OX: usize = 3;
pub const OY: usize = 4;
/// Bomb / Morningstar / splash reach used for the conservative range model.
pub const RANGE: i32 = 3;
pub const MAX_GATES: usize = 5;
const MASKS: usize = 1 << MAX_GATES;

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Cell {
    Floor,
    Wall,
    /// Gate group 0..MAX_GATES.
    Gate(u8),
    /// Switch 0..3.
    Orb(u8),
    Goal,
}

#[derive(Clone, Debug)]
pub struct Template {
    pub tier: u8,
    pub rows: Vec<String>,
    /// Switches (bitmask) that toggle each gate group; 0 = group unused.
    pub gate_sw: [u8; MAX_GATES],
    /// Gate groups raised on arrival.
    pub gate_up: u8,
}

/// What a stage band demands of its chambers.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub struct Band {
    pub switches: u8,
    pub strikes: u32,
    pub returns: u32,
}

/// Stage 1; Stages 2-3; Stages 4-6; Stages 7-9.
pub const BANDS: [Band; 4] = [
    Band { switches: 2, strikes: 2, returns: 0 },
    Band { switches: 2, strikes: 3, returns: 1 },
    Band { switches: 3, strikes: 4, returns: 1 },
    Band { switches: 3, strikes: 5, returns: 2 },
];

/// `#define NAME value` out of prism_toggle.h.
pub fn header(name: &str) -> i32 {
    HDR.lines()
        .find_map(|l| l.strip_prefix(&format!("#define {name} ")))
        .and_then(|v| v.split_whitespace().next())
        .and_then(|v| v.parse().ok())
        .unwrap_or_else(|| panic!("{name} missing from prism_toggle.h"))
}

/// The spawn burrows' tiles: one per room, at the spine crossing, then two
/// corners of the ring. The cart skips the goal room's.
pub fn burrows(mirror: bool) -> Vec<(i32, i32)> {
    let row = |name: &str| -> Vec<i32> {
        let line = HDR.lines().find(|l| l.contains(name)).expect("burrow table");
        let body = &line[line.find('{').unwrap() + 1..line.find('}').unwrap()];
        body.split(',').map(|v| v.trim().parse().unwrap()).collect()
    };
    // The room burrows turn with the chamber; the ring's stay put.
    let turn = |(i, x): (usize, i32)| {
        if mirror && i < 4 { (2 * OX + 2 * TW) as i32 - 1 - x } else { x }
    };
    row("PRISM_BURROW_X").into_iter().enumerate().map(turn).zip(row("PRISM_BURROW_Y")).collect()
}

fn numbers(line: &str) -> Vec<u8> {
    let line = line.split("//").next().unwrap();
    line.split(|c: char| !c.is_ascii_alphanumeric())
        .filter(|t| t.starts_with("0x"))
        .map(|t| u8::from_str_radix(&t[2..], 16).unwrap())
        .collect()
}

/// Parse the chamber templates and their wiring out of the cart source.
pub fn templates() -> Vec<Template> {
    let begin = SRC.find("PRISM-TEMPLATES-BEGIN").expect("begin marker");
    let end = SRC.find("PRISM-TEMPLATES-END").expect("end marker");
    let body = &SRC[begin..end];
    let mut out: Vec<Template> = Vec::new();
    let mut cur: Vec<String> = Vec::new();
    let mut wiring: Vec<Vec<u8>> = Vec::new();
    let mut up: Vec<u8> = Vec::new();
    let mut mode = 0;
    for line in body.lines() {
        let line = line.trim();
        if let Some(rest) = line.strip_prefix("/* tier ") {
            let tier: u8 = rest.split_whitespace().next().unwrap().parse().unwrap();
            out.push(Template { tier, rows: Vec::new(), gate_sw: [0; MAX_GATES], gate_up: 0 });
        } else if line.contains("prism_gate_sw[") {
            mode = 1;
        } else if line.contains("prism_gate_up[") {
            mode = 2;
        } else if mode == 1 && line.starts_with('{') {
            wiring.push(numbers(line));
        } else if mode == 2 && line.starts_with("0x") {
            up.extend(numbers(line));
        } else if let Some(start) = line.find('"') {
            let stop = line[start + 1..].find('"').unwrap() + start + 1;
            cur.push(line[start + 1..stop].to_string());
            if cur.len() == TH {
                out.last_mut().expect("tier comment precedes rows").rows =
                    std::mem::take(&mut cur);
            }
        }
    }
    assert_eq!((wiring.len(), up.len()), (out.len(), out.len()), "one wiring row per template");
    for (i, t) in out.iter_mut().enumerate() {
        assert_eq!(t.rows.len(), TH);
        for r in &t.rows {
            assert_eq!(r.len(), TW, "template row {r:?}");
        }
        t.gate_sw.copy_from_slice(&wiring[i]);
        t.gate_up = up[i];
    }
    out
}

pub fn tier_for_stage(bosses_beaten: u8) -> u8 {
    match bosses_beaten {
        0 => 0,
        1 | 2 => 1,
        3..=5 => 2,
        _ => 3,
    }
}

/// Seed transform shared with `prism_prepare` on the cart.
/// Returns (template index, mirror, colour swap). The swap exchanges the
/// colours of switches 1 and 2 and nothing else.
pub fn prism_variant(seed: u32, bosses_beaten: u8) -> (usize, bool, bool) {
    let tier = tier_for_stage(bosses_beaten);
    let all = templates();
    let ids: Vec<usize> = (0..all.len()).filter(|&i| all[i].tier == tier).collect();
    let pick = ((seed >> 8) as u8 as usize) % ids.len();
    (ids[pick], seed & 0x10 != 0, seed & 0x20 != 0)
}

/// Lay one variant into a 31x31 wide court. Border = wall, ring = floor.
pub fn layout(t: &Template, mirror: bool) -> Vec<Cell> {
    let mut g = vec![Cell::Floor; W * H];
    for y in 0..H {
        for x in 0..W {
            if x == 0 || y == 0 || x == W - 1 || y == H - 1 {
                g[y * W + x] = Cell::Wall;
            }
        }
    }
    for (ty, row) in t.rows.iter().enumerate() {
        for (tx, ch) in row.bytes().enumerate() {
            let sx = if mirror { TW - 1 - tx } else { tx };
            let c = match ch {
                b'#' => Cell::Wall,
                b'.' => Cell::Floor,
                b'a'..=b'e' => Cell::Gate(ch - b'a'),
                b'1'..=b'3' => Cell::Orb(ch - b'1'),
                b'G' => Cell::Goal,
                other => panic!("bad template byte {}", other as char),
            };
            for dy in 0..2 {
                for dx in 0..2 {
                    g[(OY + ty * 2 + dy) * W + OX + sx * 2 + dx] = c;
                }
            }
        }
    }
    g
}

#[derive(Clone, Copy, PartialEq, Eq, Debug)]
pub enum Reach {
    Melee,
    /// Melee or a straight unobstructed line (shots, boomerang, Hookshot).
    Sight,
    /// Sight, or anything within `RANGE` tiles (bombs, Morningstar, splash).
    Any,
}

pub struct Model {
    pub grid: Vec<Cell>,
    pub start_up: u8,
    /// Gate groups each switch flips.
    pub flips: [u8; 3],
    pub switches: u8,
}

type Body = (i32, i32);

impl Model {
    pub fn new(t: &Template, mirror: bool) -> Self {
        let mut grid = layout(t, mirror);
        let mut flips = [0u8; 3];
        for (g, sw) in t.gate_sw.iter().enumerate() {
            for (s, f) in flips.iter_mut().enumerate() {
                if sw >> s & 1 != 0 {
                    *f |= 1 << g;
                }
            }
        }
        // Every burrow is solid while the room is locked; the cart leaves
        // out only the goal room's, which no walk here needs.
        for (x, y) in burrows(mirror) {
            let at = y as usize * W + x as usize;
            assert_eq!(grid[at], Cell::Floor, "burrow {x},{y} is not on floor");
            grid[at] = Cell::Wall;
        }
        let switches = flips.iter().filter(|&&f| f != 0).count() as u8;
        Model { grid, start_up: t.gate_up, flips, switches }
    }
    pub fn at(&self, x: i32, y: i32) -> Cell {
        if x < 0 || y < 0 || x >= W as i32 || y >= H as i32 {
            return Cell::Wall;
        }
        self.grid[y as usize * W + x as usize]
    }
    fn walkable(&self, x: i32, y: i32, up: u8) -> bool {
        match self.at(x, y) {
            Cell::Floor | Cell::Goal => true,
            Cell::Gate(g) => up >> g & 1 == 0,
            _ => false,
        }
    }
    pub fn body_ok(&self, x: i32, y: i32, up: u8) -> bool {
        (0..2).all(|dy| (0..2).all(|dx| self.walkable(x + dx, y + dy, up)))
    }
    fn body_tiles(x: i32, y: i32) -> [Body; 4] {
        [(x, y), (x + 1, y), (x, y + 1), (x + 1, y + 1)]
    }
    fn on_goal(&self, x: i32, y: i32) -> bool {
        Self::body_tiles(x, y).iter().any(|&(a, b)| self.at(a, b) == Cell::Goal)
    }
    /// Switches (bitmask) a hero at (x, y) can strike.
    pub fn strikes(&self, x: i32, y: i32, up: u8, reach: Reach) -> u8 {
        let mut out = 0;
        let mut see = |c: Cell| {
            if let Cell::Orb(s) = c {
                out |= 1 << s;
            }
        };
        for (a, b) in [
            (x - 1, y), (x - 1, y + 1), (x + 2, y), (x + 2, y + 1),
            (x, y - 1), (x + 1, y - 1), (x, y + 2), (x + 1, y + 2),
        ] {
            see(self.at(a, b));
        }
        if reach == Reach::Melee {
            return out;
        }
        for (bx, by) in Self::body_tiles(x, y) {
            for (dx, dy) in [(1, 0), (-1, 0), (0, 1), (0, -1)] {
                let (mut cx, mut cy) = (bx + dx, by + dy);
                loop {
                    match self.at(cx, cy) {
                        Cell::Orb(s) => {
                            out |= 1 << s;
                            break;
                        }
                        Cell::Wall => break,
                        // The splash model shoots through raised gates too.
                        Cell::Gate(g) if up >> g & 1 != 0 && reach == Reach::Sight => break,
                        _ => {}
                    }
                    cx += dx;
                    cy += dy;
                }
            }
            if reach == Reach::Any {
                for oy in by - RANGE..=by + RANGE {
                    for ox in bx - RANGE..=bx + RANGE {
                        if let Cell::Orb(s) = self.at(ox, oy) {
                            out |= 1 << s;
                        }
                    }
                }
            }
        }
        out
    }
    /// Does the cart take a strike that turns the gates into `n` from
    /// (x, y)? Not when it would raise one under the hero.
    fn accepts(&self, x: i32, y: i32, n: u8) -> bool {
        self.body_ok(x, y, n)
    }
    fn idx(x: i32, y: i32, up: u8) -> usize {
        (y as usize * W + x as usize) * MASKS + up as usize
    }
    fn ring_start() -> Body {
        (1, 1)
    }
    /// Every (body, gates) state reachable from the ring.
    fn reachable(&self, reach: Reach) -> Vec<(i32, i32, u8)> {
        let (sx, sy) = Self::ring_start();
        let mut seen = vec![false; W * H * MASKS];
        let mut order = vec![(sx, sy, self.start_up)];
        seen[Self::idx(sx, sy, self.start_up)] = true;
        let mut head = 0;
        while head < order.len() {
            let (x, y, up) = order[head];
            head += 1;
            for n in self.successors(x, y, up, reach) {
                if !seen[Self::idx(n.0, n.1, n.2)] {
                    seen[Self::idx(n.0, n.1, n.2)] = true;
                    order.push(n);
                }
            }
        }
        order
    }
    fn successors(&self, x: i32, y: i32, up: u8, reach: Reach) -> Vec<(i32, i32, u8)> {
        let mut out = Vec::new();
        for (dx, dy) in [(1, 0), (-1, 0), (0, 1), (0, -1)] {
            if self.body_ok(x + dx, y + dy, up) {
                out.push((x + dx, y + dy, up));
            }
        }
        let hit = self.strikes(x, y, up, reach);
        for s in 0..3 {
            if hit >> s & 1 != 0 {
                let n = up ^ self.flips[s];
                if self.accepts(x, y, n) {
                    out.push((x, y, n));
                }
            }
        }
        out
    }
    /// 0-1 search that minimises `cost(switch, struck, last)` per strike.
    /// Returns the cheapest total at the goal.
    fn cheapest(&self, reach: Reach, cost: impl Fn(usize, u8, usize) -> u32) -> Option<u32> {
        let key = |x: i32, y: i32, up: u8, struck: u8, last: usize| {
            (Self::idx(x, y, up) * 8 + struck as usize) * 4 + last
        };
        let (sx, sy) = Self::ring_start();
        let mut dist = vec![u32::MAX; W * H * MASKS * 32];
        let mut q = VecDeque::new();
        dist[key(sx, sy, self.start_up, 0, 3)] = 0;
        q.push_back((sx, sy, self.start_up, 0u8, 3usize, 0u32));
        let mut best = None;
        while let Some((x, y, up, struck, last, d)) = q.pop_front() {
            if d > dist[key(x, y, up, struck, last)] {
                continue;
            }
            if self.on_goal(x, y) {
                best = Some(best.map_or(d, |b: u32| b.min(d)));
                continue;
            }
            for (dx, dy) in [(1, 0), (-1, 0), (0, 1), (0, -1)] {
                let (nx, ny) = (x + dx, y + dy);
                if self.body_ok(nx, ny, up) && dist[key(nx, ny, up, struck, last)] > d {
                    dist[key(nx, ny, up, struck, last)] = d;
                    q.push_front((nx, ny, up, struck, last, d));
                }
            }
            let hit = self.strikes(x, y, up, reach);
            for s in 0..3 {
                if hit >> s & 1 == 0 {
                    continue;
                }
                let n = up ^ self.flips[s];
                let nd = d + cost(s, struck, last);
                let ns = struck | 1 << s;
                if self.accepts(x, y, n) && dist[key(x, y, n, ns, s)] > nd {
                    dist[key(x, y, n, ns, s)] = nd;
                    if nd == d {
                        q.push_front((x, y, n, ns, s, nd));
                    } else {
                        q.push_back((x, y, n, ns, s, nd));
                    }
                }
            }
        }
        best
    }
    /// Fewest strikes from the ring to the goal, if solvable.
    pub fn min_flips(&self, reach: Reach) -> Option<u32> {
        self.cheapest(reach, |_, _, _| 1)
    }
    /// Fewest return trips any solution can do with, however many strikes
    /// it spends: strikes on a switch already struck, coming from another.
    pub fn min_returns(&self, reach: Reach) -> Option<u32> {
        self.cheapest(reach, |s, struck, last| u32::from(struck >> s & 1 != 0 && last != s))
    }
    /// Every shortest melee solution as switch numbers ("12321"), each with
    /// its longest walk in tiles from one strike to the next (or the goal).
    pub fn solutions(&self) -> Vec<(String, u32)> {
        let Some(n) = self.min_flips(Reach::Melee) else { return Vec::new() };
        let mut out = Vec::new();
        let (sx, sy) = Self::ring_start();
        self.extend(&[(sx, sy)], self.start_up, String::new(), 0, n, &mut out);
        out
    }
    fn extend(&self, from: &[Body], up: u8, seq: String, longest: u32, left: u32,
              out: &mut Vec<(String, u32)>) {
        let walk = self.walk(from, up);
        if left == 0 {
            let best = (0..H as i32)
                .flat_map(|y| (0..W as i32).map(move |x| (x, y)))
                .filter(|&(x, y)| self.on_goal(x, y))
                .filter_map(|(x, y)| walk[y as usize * W + x as usize])
                .min();
            if let Some(b) = best {
                out.push((seq, longest.max(b)));
            }
            return;
        }
        for s in 0..3 {
            let mut near = u32::MAX;
            let mut to: Vec<Body> = Vec::new();
            let n = up ^ self.flips[s];
            for y in 0..H as i32 {
                for x in 0..W as i32 {
                    let Some(d) = walk[y as usize * W + x as usize] else { continue };
                    if self.strikes(x, y, up, Reach::Melee) >> s & 1 == 0 || d > near
                        || !self.accepts(x, y, n)
                    {
                        continue;
                    }
                    if d < near {
                        near = d;
                        to.clear();
                    }
                    to.push((x, y));
                }
            }
            if near != u32::MAX {
                // The first walk has no clock: nothing was struck yet.
                let l = if seq.is_empty() { 0 } else { longest.max(near) };
                self.extend(&to, n, format!("{seq}{}", s + 1), l, left - 1, out);
            }
        }
    }
    fn walk(&self, from: &[Body], up: u8) -> Vec<Option<u32>> {
        let mut d = vec![None; W * H];
        let mut q = VecDeque::new();
        for &(x, y) in from {
            d[y as usize * W + x as usize] = Some(0);
            q.push_back((x, y));
        }
        while let Some((x, y)) = q.pop_front() {
            let k = d[y as usize * W + x as usize].unwrap();
            for (dx, dy) in [(1, 0), (-1, 0), (0, 1), (0, -1)] {
                let (nx, ny) = (x + dx, y + dy);
                if self.body_ok(nx, ny, up) && d[ny as usize * W + nx as usize].is_none() {
                    d[ny as usize * W + nx as usize] = Some(k + 1);
                    q.push_back((nx, ny));
                }
            }
        }
        d
    }
    /// Every problem found; empty means the variant is proven for its band.
    pub fn validate(&self, band: Band) -> Vec<String> {
        let mut errs = Vec::new();
        if self.switches != band.switches {
            errs.push(format!("{} switches, want {}", self.switches, band.switches));
        }
        for reach in [Reach::Melee, Reach::Sight] {
            let f = self.min_flips(reach);
            if f != Some(band.strikes) {
                errs.push(format!("{reach:?}: {f:?} strikes, want {}", band.strikes));
            }
            let r = self.min_returns(reach);
            if r != Some(band.returns) {
                errs.push(format!("{reach:?}: {r:?} return trips, want {}", band.returns));
            }
        }
        // No softlock. Walk the melee moves backwards from the goal over
        // every state that shots and bombs can bring about.
        let states = self.reachable(Reach::Any);
        let mut back: Vec<Vec<u32>> = vec![Vec::new(); W * H * MASKS];
        let mut safe = vec![false; W * H * MASKS];
        let mut q = VecDeque::new();
        for (i, &(x, y, up)) in states.iter().enumerate() {
            for n in self.successors(x, y, up, Reach::Melee) {
                back[Self::idx(n.0, n.1, n.2)].push(i as u32);
            }
            if self.on_goal(x, y) {
                safe[Self::idx(x, y, up)] = true;
                q.push_back(Self::idx(x, y, up));
            }
        }
        while let Some(k) = q.pop_front() {
            for &i in &back[k] {
                let (x, y, up) = states[i as usize];
                if !safe[Self::idx(x, y, up)] {
                    safe[Self::idx(x, y, up)] = true;
                    q.push_back(Self::idx(x, y, up));
                }
            }
        }
        for &(x, y, up) in &states {
            if !safe[Self::idx(x, y, up)] {
                errs.push(format!("softlock at body {x},{y} gates {up:#07b}"));
            }
        }
        errs.truncate(12);
        errs
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    fn variants() -> Vec<(usize, Template, bool, Model)> {
        let mut out = Vec::new();
        for (i, t) in templates().into_iter().enumerate() {
            for mirror in [false, true] {
                let m = Model::new(&t, mirror);
                out.push((i, t.clone(), mirror, m));
            }
        }
        out
    }

    #[test]
    fn every_chamber_is_solvable_at_its_band_depth_without_softlocks() {
        let all = templates();
        for tier in 0..BANDS.len() as u8 {
            assert!(all.iter().filter(|t| t.tier == tier).count() >= 2, "tier {tier} is thin");
        }
        let mut failures = Vec::new();
        for (i, t, mirror, m) in variants() {
            let errs = m.validate(BANDS[t.tier as usize]);
            if !errs.is_empty() {
                failures.push(format!("template {i} tier {} mirror {mirror}: {errs:?}", t.tier));
            }
        }
        assert!(failures.is_empty(), "{}", failures.join("\n"));
    }

    #[test]
    fn the_band_sequences_are_the_only_shortest_solutions() {
        let want = ["12", "121", "1213", "12321"];
        for (i, t, mirror, m) in variants() {
            let seqs: Vec<String> = m.solutions().into_iter().map(|s| s.0).collect();
            assert_eq!(seqs, [want[t.tier as usize]], "template {i} mirror {mirror}");
        }
    }

    #[test]
    fn switches_share_gates() {
        // Coupled: some gate answers to two switches, and no more than two,
        // so one post in each switch's colour can show the wiring.
        for (i, t) in templates().iter().enumerate() {
            let used = t.gate_sw.iter().filter(|s| **s != 0);
            assert!(used.clone().all(|s| s.count_ones() <= 2), "template {i}");
            assert!(used.clone().any(|s| s.count_ones() == 2), "template {i} is not coupled");
            for (g, sw) in t.gate_sw.iter().enumerate() {
                let cells: usize = t.rows.iter()
                    .map(|r| r.bytes().filter(|&c| c == b'a' + g as u8).count()).sum();
                assert_eq!(cells, if *sw == 0 { 0 } else { 2 }, "template {i} gate {g}");
                assert!(*sw != 0 || t.gate_up >> g & 1 == 0, "template {i} raises no gate {g}");
            }
        }
    }

    #[test]
    fn switch_faces_have_room_for_a_whole_hero() {
        for (i, _, _, m) in variants() {
            for y in (OY as i32..(OY + TH * 2) as i32).step_by(2) {
                for x in (OX as i32..(OX + TW * 2) as i32).step_by(2) {
                    let Cell::Orb(s) = m.at(x, y) else { continue };
                    let left = x == OX as i32;
                    let outer = left || x == (OX + 2 * TW - 2) as i32;
                    for (dx, dy) in [(-2, 0), (2, 0), (0, -2), (0, 2)] {
                        // A border switch needs its ring face only.
                        if outer && (dy != 0 || (dx < 0) != left) {
                            continue;
                        }
                        for up in [0, 0x1F] {
                            assert!(m.body_ok(x + dx, y + dy, up), "template {i}: face at {x},{y}");
                            assert_eq!(m.strikes(x + dx, y + dy, up, Reach::Melee), 1 << s);
                        }
                    }
                }
            }
        }
    }

    /// Frames one leg of a solution takes a comfortable player: the walk at
    /// the slowest hero's base speed (SPD 4, 0.8 px a frame; measured on the
    /// cart at 0.84 along the live path, #2071), then the turn and swing at
    /// the next switch (30 frames) and the 64-frame pulse that shows which
    /// gates it moved (`PRISM_PULSE` in prism_toggle.c).
    pub(crate) fn leg_frames(tiles: u32) -> f32 {
        tiles as f32 * 8.0 / 0.8 + 30.0 + 64.0
    }

    /// The clock a template's stage band gets, in frames (Normal), and the
    /// margin it owes its longest leg.
    pub(crate) fn clock_and_margin(tier: u8) -> (f32, f32) {
        let secs = match tier {
            0 => header("PRISM_SECONDS_STAGE1"),
            1 => header("PRISM_SECONDS_EARLY"),
            _ => header("PRISM_SECONDS_LATE"),
        };
        (secs as f32 * 60.0, if tier == 0 { 3.0 } else { 2.0 })
    }

    #[test]
    fn walks_fit_the_strike_clock() {
        // #2071: a clock that only fit a known route at full speed felt like
        // a sprint in play. The margin is for finding the way across the wide
        // court and for the ring guards. Every seed of a stage band lands on
        // one of these variants (template x mirror; the colour swap moves
        // nothing), so this covers every chamber the cart can build.
        let mut short = Vec::new();
        for (i, t, mirror, m) in variants() {
            let longest = m.solutions().iter().map(|s| s.1).max().unwrap();
            let (clock, margin) = clock_and_margin(t.tier);
            let need = leg_frames(longest) * margin;
            if need > clock {
                short.push(format!(
                    "template {i} (tier {}) mirror {mirror}: longest leg {longest} tiles \
                     needs {need:.0} frames ({margin}x), clock {clock:.0}", t.tier));
            }
        }
        assert!(short.is_empty(), "strike clocks too short:\n{}", short.join("\n"));
    }

    #[test]
    fn variant_is_stable_and_covers_every_template() {
        let all = templates();
        let mut seen = vec![false; all.len()];
        for s in 0..4096u32 {
            for bb in 0..9u8 {
                let (i, _, _) = prism_variant(s.wrapping_mul(2654435761), bb);
                assert_eq!(all[i].tier, tier_for_stage(bb));
                seen[i] = true;
            }
        }
        assert!(seen.iter().all(|&s| s));
    }

    #[test]
    fn the_proof_catches_a_broken_chamber() {
        let mut t = templates().into_iter().find(|t| t.tier == 3).unwrap();
        // Uncoupled: every gate on its own first switch.
        let whole = t.clone();
        for sw in t.gate_sw.iter_mut() {
            *sw &= sw.wrapping_neg();
        }
        assert!(!Model::new(&t, false).validate(BANDS[3]).is_empty());
        // A gate no switch opens is a dead end.
        let mut t = whole;
        let last = t.gate_sw.iter().rposition(|s| *s != 0).unwrap();
        t.gate_sw[last] = 0;
        t.gate_up |= 1 << last;
        assert!(!Model::new(&t, false).validate(BANDS[3]).is_empty());
    }
}

//! cache-dump: the Farfold Cache's corner, framing and written tiles.
//!
//! Usage: cache-dump <run_seed> <bosses_beaten>
//! Output: `corner frame relic_x relic_y turn plan`, then one `x y tile` per
//! line: the framing, then the pillars of the room's own large walls.
//! Consumed by scripts/test_procgen_parity.py.

use quintra_procgen::cache_court::of_stage;

fn main() {
    let a: Vec<String> = std::env::args().collect();
    if a.len() != 3 {
        eprintln!("usage: cache-dump <run_seed> <bosses_beaten>");
        std::process::exit(2);
    }
    let seed: u32 = a[1].parse().expect("run_seed");
    let bosses: u8 = a[2].parse().expect("bosses_beaten");
    let c = of_stage(seed, bosses);
    let (x, y) = c.relic();
    println!("{} {} {x} {y} {} {}", c.corner, c.frame, c.turn, c.plan);
    for (x, y, t) in c.tiles(bosses) {
        println!("{x} {y} {t}");
    }
    for (x, y) in c.walls() {
        println!("{x} {y} 21");
    }
}

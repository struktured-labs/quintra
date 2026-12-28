//! Print the reference rift plan (#1926) for run seeds, one line each:
//! seed, then per way ahead "bb cell h1,h2,h3 target back back_target cw" or "-".
//! Usage: warp-dump <hex-seed>...
use quintra_procgen::warp::plan;

fn main() {
    for a in std::env::args().skip(1) {
        let seed = u32::from_str_radix(a.trim_start_matches("0x"), 16).expect("a hex seed");
        let ways: Vec<String> = plan(seed)
            .iter()
            .map(|z| match z {
                None => "-".into(),
                Some(z) => format!(
                    "{} {} {},{},{} {} {} {} {}",
                    z.ahead.bb, z.ahead.cell, z.hints[0], z.hints[1], z.hints[2], z.ahead.target,
                    z.back.map_or(255, |b| b.cell), z.back.map_or(0, |b| b.target), z.clockwise_ahead
                ),
            })
            .collect();
        println!("{seed:08X}|{}", ways.join("|"));
    }
}

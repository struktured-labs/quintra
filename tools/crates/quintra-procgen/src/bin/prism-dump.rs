//! Print the Rust reference Prism Toggle chamber for one room seed.
//! Usage: prism-dump <room-seed> <bosses-beaten>
//! Output: "tpl mirror swap strikes returns raised flip1 flip2 flip3
//! solution", then 31 rows of the 31x31 court using the template legend
//! ('#', '.', gate 'a'..'e', switch '1'..'3', 'G'), then the burrows as "x y".
use quintra_procgen::prism_toggle::{burrows, layout, prism_variant, templates, Cell, Model, Reach, H, W};

fn main() {
    let args: Vec<String> = std::env::args().collect();
    let parse = |s: &str| -> u32 {
        s.strip_prefix("0x").map_or_else(|| s.parse().unwrap(), |h| u32::from_str_radix(h, 16).unwrap())
    };
    let seed = parse(&args[1]);
    let bb = parse(&args[2]) as u8;
    let (i, mirror, swap) = prism_variant(seed, bb);
    let t = &templates()[i];
    let m = Model::new(t, mirror);
    println!("{} {} {} {} {} {} {} {} {} {}", i, mirror as u8, swap as u8,
        m.min_flips(Reach::Melee).unwrap(), m.min_returns(Reach::Melee).unwrap(),
        m.start_up, m.flips[0], m.flips[1], m.flips[2], m.solutions()[0].0);
    let grid = layout(t, mirror);
    for y in 0..H {
        let row: String = (0..W)
            .map(|x| match grid[y * W + x] {
                Cell::Floor => '.',
                Cell::Wall => '#',
                Cell::Gate(g) => (b'a' + g) as char,
                Cell::Orb(s) => (b'1' + s) as char,
                Cell::Goal => 'G',
            })
            .collect();
        println!("{row}");
    }
    for (x, y) in burrows(mirror) {
        println!("{x} {y}");
    }
}

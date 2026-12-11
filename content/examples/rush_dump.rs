//! Boss Rush reference dumps (host only).
//!
//!   rush_dump door <seed-hex> [class 0-4|-] [easy 0|1]
//!       One JSON object per boss door for the "First" draft policy (always
//!       take the top card, the hero at 1 HP after each kill), which is what
//!       scripts/test_rush_parity.py drives on the ROM.
//!   rush_dump curve
//!       Per-boss ATK and ideal time-to-kill bands over every cart seed, for
//!       balance work.

use quintra_game_content::registry;
use quintra_game_content::rush_ref::*;

fn hero_json(h: &Hero) -> String {
    let w = match h.weapon { Weapon::Starter => 0, Weapon::Flail => 1, Weapon::Spear => 2 };
    let mut inv = h.inventory.clone();
    inv.sort_unstable();
    format!(
        "\"class\":{},\"hp_max\":{},\"mp_max\":{},\"atk\":{},\"def\":{},\"spd\":{},\"lck\":{},\"weapon\":{},\"keys\":{},\"inventory\":{:?}",
        h.class_id, h.hp_max, h.mp_max, h.atk, h.def, h.spd, h.lck, w, h.keys, inv
    )
}

fn main() {
    let args: Vec<String> = std::env::args().skip(1).collect();
    let c = RushContent::from_registry(&registry());
    match args.first().map(String::as_str) {
        Some("door") => {
            let seed = u32::from_str_radix(&args[1], 16).expect("seed hex");
            let pick = args.get(2).filter(|s| *s != "-").map(|s| s.parse::<u8>().unwrap());
            let easy = args.get(3).map(|s| s == "1").unwrap_or(false);
            let run = simulate(&c, seed, pick, easy, Policy::First, 1);
            for d in &run.doors {
                let offers = d.offers.map(|o| format!("{o:?}")).unwrap_or("null".into());
                println!("{{\"k\":{},{},\"offers\":{}}}", d.k, hero_json(&d.hero), offers);
            }
        }
        Some("curve") => {
            println!("policy     boss  atk(min/med/max over floor)  ttk s (min/med/max)");
            for policy in [Policy::GreedyAtk, Policy::First, Policy::Worst] {
                let runs: Vec<RushRun> = (0..=u16::MAX)
                    .map(|f| simulate(&c, seed_from_frame(f), None, false, policy, 1))
                    .collect();
                for k in 0..9 {
                    let mut over: Vec<u8> = runs.iter().map(|r| {
                        let floor = (r.base_atk + k as u8).min(ATK_CAP);
                        r.doors[k].hero.atk - floor
                    }).collect();
                    let mut ttk: Vec<u16> = runs.iter()
                        .map(|r| ideal_ttk_frames(&c, &r.doors[k].hero, k)).collect();
                    over.sort_unstable();
                    ttk.sort_unstable();
                    let n = over.len();
                    let s = |f: u16| f as f32 / 60.0;
                    println!("{:<10} {:>4}  +{}/+{}/+{}  {:>21.1}/{:.1}/{:.1}",
                        format!("{policy:?}"), k, over[0], over[n / 2], over[n - 1],
                        s(ttk[0]), s(ttk[n / 2]), s(ttk[n - 1]));
                }
            }
        }
        _ => eprintln!("usage: rush_dump door <seed-hex> [class|-] [easy] | rush_dump curve"),
    }
}

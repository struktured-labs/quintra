//! Host-side reference model of BOSS RUSH's seeded draws and power curve.
//!
//! Mirrors `src/game/boss_rush.c` (hero roll, starting kit, 3-card draft,
//! between-fight ATK floor and heal) and `src/game/pickup_stat_relic.c` (the
//! build-aware stat-relic weights) draw for draw, using the content registry
//! for class stats and relic effects. Nothing here ships on the cart: it backs
//! the cargo power-curve tests below and `examples/rush_dump.rs`, which
//! `scripts/test_rush_parity.py` diffs against the real ROM.
//!
//! If the C changes its RNG call order or a rule, change this file in the same
//! commit; the parity script fails otherwise.

use quintra_content::{Effect, ItemKind, Registry, Stat};

use crate::stages;

/// 9 Colossi + Hexa Dragmar.
pub const RUSH_BOSSES: usize = 10;
pub const KEY_ITEM_FIRST: u8 = 45;
pub const KEY_ITEM_COUNT: u8 = 4;
pub const ID_FLAIL: u8 = 30;
pub const ID_SPEAR: u8 = 31;
pub const ID_BLOOD_SIGIL: u8 = 29;
pub const INVENTORY_SLOTS: usize = 16;

// Caps from hud.h / player.h / pickup.c.
pub const HP_CAP: u8 = 16;
/// #757: every rush kit starts on at least this many half-hearts
/// (boss_rush.c RUSH_HP_FLOOR).
pub const RUSH_HP_FLOOR: u8 = 10;
/// The between-fight ATK floor counts from at least this
/// (boss_rush.c RUSH_ATK_BASE_MIN, #757).
pub const RUSH_ATK_BASE_MIN: u8 = 2;

/// `next_fight()`'s stage-warp ATK floor before fight `k`.
pub fn atk_floor(base_atk: u8, k: u8) -> u8 {
    (base_atk.max(RUSH_ATK_BASE_MIN) + k).min(ATK_CAP)
}
pub const MP_CAP: u8 = 20;
pub const ATK_CAP: u8 = 15;
pub const DEF_CAP: u8 = 10;
pub const SPD_CAP: u8 = 12;
pub const LCK_CAP: u8 = 10;
// run_state.h
pub const EASY_HP_MAX: u8 = 16;
pub const EASY_ATK_BONUS: u8 = 4;
pub const EASY_DEF_BONUS: u8 = 2;

/// Every id the rush can grant (the C `rush_cards[]` table).
pub const CARD_IDS: [u8; 21] = [
    20, 21, 22, 23, 24, 25, 26, 27, 28, 29, 30, 31, 45, 46, 47, 48,
    40, 41, 42, 43, 44,
];
/// The special card's pool, in `rush_specials[]` order (boss_rush.c): the
/// two weapons, the four key B tools, three Pack tools, two Worldglass relics.
pub const SPECIALS: [u8; 11] = [
    ID_FLAIL, ID_SPEAR, 45, 46, 47, 48, 40, 41, 42, 43, 44,
];
/// Rift Bomb, Echo Chime, Mirror Shard: consumable Pack charges, never owned.
pub fn is_tool(id: u8) -> bool { (40..43).contains(&id) }
/// Charges one tool card grants (Rift Bomb and Echo Chime come as two).
pub fn tool_charges(id: u8) -> u8 { if id == 40 || id == 41 { 2 } else { 1 } }

/// The seed the cart derives from the frame counter at the B press (#758):
/// an odd multiplier spreads the 16-bit counter over all 32 bits.
pub fn seed_from_frame(frame: u16) -> u32 {
    let rs = (frame as u32).wrapping_mul(0x9E37_79B1) ^ 0x5EED_1A2B;
    if rs == 0 { 0x5EED_1A2B } else { rs }
}

/// `rnext()` / `rmod()` in boss_rush.c: xorshift32, result = bits 8..15.
#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub struct RushRng(pub u32);

impl RushRng {
    pub fn next_byte(&mut self) -> u8 {
        let mut x = self.0;
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        self.0 = x;
        (x >> 8) as u8
    }
    pub fn rmod(&mut self, n: u8) -> u8 { self.next_byte() % n }
}

#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub enum Weapon { Starter, Flail, Spear }

#[derive(Clone, Debug, PartialEq, Eq)]
pub struct Hero {
    pub class_id: u8,
    pub easy: bool,
    pub hp_max: u8,
    pub hp: u8,
    pub mp_max: u8,
    pub mp: u8,
    pub atk: u8,
    pub def: u8,
    pub spd: u8,
    pub lck: u8,
    pub weapon: Weapon,
    pub keys: u8,            // bit n = key tool KEY_ITEM_FIRST + n
    pub had: u16,            // unique specials held this rush, bit = SPECIALS index (#1735)
    pub inventory: Vec<u8>,  // relic ids deduplicated, one entry per tool charge (as the cart)
}

fn add_capped(v: u8, d: u8, cap: u8) -> u8 {
    if v >= cap || d >= cap - v { cap } else { v + d }
}

/// The content the model reads, pulled from the registry once.
pub struct RushContent {
    /// (hp_max, mp_max, atk, def, spd) per class id.
    pub class_base: Vec<[u8; 5]>,
    pub class_wolfkin_speed: Vec<bool>,
    /// StatBoost effects by item id.
    pub boosts: Vec<(u8, Vec<(Stat, u8)>)>,
    /// (damage, fire_rate) of each class starter, then Flail, then Spear.
    pub starter_weapon: Vec<(u8, u8)>,
    pub flail: (u8, u8),
    pub spear: (u8, u8),
}

fn weapon_stats(r: &Registry, id: u16) -> (u8, u8) {
    let it = r.items.iter().find(|i| i.id.raw() == id)
        .unwrap_or_else(|| panic!("weapon item {id} not registered"));
    match it.kind {
        ItemKind::Weapon { damage, fire_rate, .. } => (damage, fire_rate),
        _ => panic!("item {id} is not a weapon"),
    }
}

impl RushContent {
    pub fn from_registry(r: &Registry) -> Self {
        let mut class_base = Vec::new();
        let mut class_wolfkin_speed = Vec::new();
        let mut starter_weapon = Vec::new();
        for (i, c) in r.classes.iter().enumerate() {
            assert_eq!(c.id.raw() as usize, i, "class table order != class id");
            let b = &c.base_stats;
            class_base.push([b.hp_max, b.mp_max, b.atk, b.def, b.spd]);
            // player_apply_class: passive_perk 1 (Wolfkin) is +1 SPD.
            class_wolfkin_speed.push(i == 0);
            starter_weapon.push(weapon_stats(r, c.starter_weapon.raw()));
        }
        let mut boosts = Vec::new();
        for id in CARD_IDS {
            let mut v = Vec::new();
            if let Some(it) = r.items.iter().find(|i| i.id.raw() == id as u16) {
                for e in it.effects {
                    if let Effect::StatBoost { stat, delta } = *e {
                        assert!(delta > 0, "rush card {id} has a negative stat");
                        v.push((stat, delta as u8));
                    }
                }
            }
            boosts.push((id, v));
        }
        Self {
            class_base,
            class_wolfkin_speed,
            boosts,
            starter_weapon,
            flail: weapon_stats(r, ID_FLAIL as u16),
            spear: weapon_stats(r, ID_SPEAR as u16),
        }
    }

    pub fn hero(&self, class_id: u8, easy: bool) -> Hero {
        let b = self.class_base[class_id as usize];
        let mut h = Hero {
            class_id, easy,
            hp_max: b[0], hp: b[0], mp_max: b[1], mp: b[1],
            atk: b[2], def: b[3], spd: b[4], lck: 0,
            weapon: Weapon::Starter, keys: 0, had: 0, inventory: Vec::new(),
        };
        if self.class_wolfkin_speed[class_id as usize] && h.spd < SPD_CAP { h.spd += 1; }
        if easy {
            // run_init.c
            if h.hp_max < EASY_HP_MAX { h.hp_max = EASY_HP_MAX; }
            h.hp = h.hp_max;
            h.atk += EASY_ATK_BONUS;
            h.def += EASY_DEF_BONUS;
        }
        h
    }

    /// `pickup_map_stat_relic(r)`: returns the item *index* 10..19.
    pub fn map_stat_relic(&self, h: &Hero, r: u8) -> u8 {
        const W_FULL: u16 = 4;
        const W_MID: u16 = 2;
        const W_HIGH: u16 = 1;
        let b = self.class_base[h.class_id as usize];
        let mut base_atk = b[2];
        let mut base_spd = b[4];
        if h.class_id == 0 && base_spd < SPD_CAP { base_spd += 1; }
        if h.easy { base_atk += EASY_ATK_BONUS; }
        let atk_r = h.atk.saturating_sub(base_atk);
        let spd_r = h.spd.saturating_sub(base_spd);
        let atk_w = if atk_r >= 5 { W_HIGH } else if atk_r >= 2 { W_MID } else { W_FULL };
        let spd_w = if h.spd >= 8 { W_HIGH } else if spd_r >= 1 { W_MID } else { W_FULL };
        let lck_w = if h.lck >= 6 { W_HIGH } else { W_FULL };
        let mut w = [W_FULL; 10];
        w[1] = spd_w;
        w[2] = atk_w;
        w[4] = lck_w;
        w[8] = lck_w;
        w[9] = atk_w;
        w[7] = if atk_w <= W_HIGH || spd_w <= W_HIGH { 0 } else { atk_w.min(spd_w) };
        let total: u16 = w.iter().sum();
        if total == 40 { return 10 + r % 10; }
        let slot = (r as u16 * total) >> 8;
        let mut acc = 0;
        for (i, wi) in w.iter().enumerate() {
            acc += wi;
            if slot < acc { return 10 + i as u8; }
        }
        10
    }

    /// `note_uniques()`: a unique gift stays "had" for the whole rush, even
    /// once another weapon replaces it or it leaves the Pack.
    fn note_uniques(&self, h: &mut Hero) {
        for (i, &id) in SPECIALS.iter().enumerate() {
            if self.owns(h, id) { h.had |= 1 << i; }
        }
    }

    /// `special_ok()`: may SPECIALS[i] be offered?
    pub fn special_ok(&self, h: &Hero, i: usize) -> bool {
        let id = SPECIALS[i];
        if is_tool(id) { return true; }
        if h.had & (1 << i) != 0 { return false; }
        // The Worldglass relics need a Pack slot; weapons and keys do not.
        !(id == 43 || id == 44) || h.inventory.len() < INVENTORY_SLOTS
    }

    /// `holds_id()`, never true for a Pack tool.
    pub fn owns(&self, h: &Hero, id: u8) -> bool {
        if is_tool(id) { return false; }
        if (KEY_ITEM_FIRST..KEY_ITEM_FIRST + KEY_ITEM_COUNT).contains(&id) {
            return h.keys & (1 << (id - KEY_ITEM_FIRST)) != 0;
        }
        match id {
            ID_FLAIL => h.weapon == Weapon::Flail,
            ID_SPEAR => h.weapon == Weapon::Spear,
            _ => h.inventory.contains(&id),
        }
    }

    /// `grant()` → `pickup_regrant()` → `apply_item_effects()`.
    pub fn grant(&self, h: &mut Hero, id: u8) {
        self.note_uniques(h);
        self.apply(h, id);
        self.note_uniques(h);
    }

    fn apply(&self, h: &mut Hero, id: u8) {
        match id {
            ID_FLAIL => { h.weapon = Weapon::Flail; return; }
            ID_SPEAR => { h.weapon = Weapon::Spear; return; }
            _ => {}
        }
        if is_tool(id) {
            // apply_item_effects(): each charge takes a free Pack slot.
            for _ in 0..tool_charges(id) {
                if h.inventory.len() < INVENTORY_SLOTS { h.inventory.push(id); }
            }
            return;
        }
        if (KEY_ITEM_FIRST..KEY_ITEM_FIRST + KEY_ITEM_COUNT).contains(&id) {
            h.keys |= 1 << (id - KEY_ITEM_FIRST);
        } else if !h.inventory.contains(&id) {
            if h.inventory.len() < INVENTORY_SLOTS { h.inventory.push(id); }
            else if id == ID_BLOOD_SIGIL { return; }
        }
        let boosts = &self.boosts.iter().find(|(i, _)| *i == id)
            .unwrap_or_else(|| panic!("rush granted unknown card {id}")).1;
        for &(stat, d) in boosts {
            match stat {
                Stat::Hp => {
                    h.hp_max = add_capped(h.hp_max, d, HP_CAP);
                    h.hp = add_capped(h.hp, d, h.hp_max);
                }
                Stat::Mp => {
                    h.mp_max = add_capped(h.mp_max, d, MP_CAP);
                    h.mp = add_capped(h.mp, d, h.mp_max);
                }
                Stat::Atk => h.atk = add_capped(h.atk, d, ATK_CAP),
                Stat::Def => h.def = add_capped(h.def, d, DEF_CAP),
                Stat::Spd => h.spd = add_capped(h.spd, d, SPD_CAP),
                Stat::Lck => h.lck = add_capped(h.lck, d, LCK_CAP),
            }
        }
    }

    /// (damage, fire_rate) of the hero's current A weapon.
    pub fn weapon(&self, h: &Hero) -> (u8, u8) {
        match h.weapon {
            Weapon::Starter => self.starter_weapon[h.class_id as usize],
            Weapon::Flail => self.flail,
            Weapon::Spear => self.spear,
        }
    }
}

/// How the model answers the draft.
#[derive(Copy, Clone, Debug, PartialEq, Eq)]
pub enum Policy {
    /// Always the top card (what the parity script presses).
    First,
    /// Always the bottom ("special") card.
    Last,
    /// The card that adds the most ATK (ties: top-most).
    GreedyAtk,
    /// The card that adds the least of anything (ties: top-most).
    Worst,
}

pub const POLICIES: [Policy; 4] = [Policy::First, Policy::Last, Policy::GreedyAtk, Policy::Worst];

/// The hero at one boss door, after the draft, floor and heal.
#[derive(Clone, Debug)]
pub struct Door {
    pub k: usize,
    pub hero: Hero,
    /// Offers shown before this door (none before the first fight).
    pub offers: Option<[u8; 3]>,
    pub picked: Option<u8>,
}

#[derive(Clone, Debug)]
pub struct RushRun {
    pub seed: u32,
    pub base_atk: u8,
    pub doors: Vec<Door>,
}

pub struct RushSim<'a> {
    pub c: &'a RushContent,
    pub rng: RushRng,
    pub h: Hero,
    pub k: u8,
    pub base_atk: u8,
}

impl<'a> RushSim<'a> {
    fn roll_relic(&mut self) -> u8 {
        let r = self.rng.next_byte();
        self.c.map_stat_relic(&self.h, r) + 10
    }

    fn roll_special(&mut self) -> u8 {
        self.c.note_uniques(&mut self.h);
        for _ in 0..8 {
            let r = self.rng.rmod(SPECIALS.len() as u8);
            if r < 2 && self.k < 3 { continue; }
            if self.c.special_ok(&self.h, r as usize) { return SPECIALS[r as usize]; }
        }
        self.roll_relic()
    }

    pub fn roll_offers(&mut self) -> [u8; 3] {
        let o0 = self.roll_relic();
        let mut o1;
        let mut tries = 0u8;
        loop {
            o1 = self.roll_relic();
            if !(o1 == o0 && { tries += 1; tries < 8 }) { break; }
        }
        let mut o2 = self.roll_special();
        if o2 == o0 || o2 == o1 {
            o2 = 20;
            while o2 == o0 || o2 == o1 { o2 += 1; }
        }
        [o0, o1, o2]
    }

    fn apply_kit(&mut self) {
        let r = self.rng.next_byte();
        if r >= 216 { self.h.weapon = Weapon::Spear; }
        else if r >= 152 { self.h.weapon = Weapon::Flail; }
        let key = KEY_ITEM_FIRST + self.rng.rmod(KEY_ITEM_COUNT);
        self.c.grant(&mut self.h, key);
        let a = self.roll_relic();
        self.c.grant(&mut self.h, a);
        let b = self.roll_relic();
        self.c.grant(&mut self.h, b);
        if self.h.hp_max < RUSH_HP_FLOOR { self.h.hp_max = RUSH_HP_FLOOR; }
        if self.h.atk < RUSH_ATK_BASE_MIN { self.h.atk = RUSH_ATK_BASE_MIN; }
        self.h.hp = self.h.hp_max;
        self.h.mp = self.h.mp_max;
    }

    fn run_init(&mut self) {
        self.k = 0;
        self.base_atk = self.h.atk;
        self.apply_kit();
    }

    /// `next_fight()`: the stage-warp ATK floor, then the 60% / full heal.
    fn next_fight(&mut self) {
        let floor = atk_floor(self.base_atk, self.k);
        if self.h.atk < floor { self.h.atk = floor; }
        let want = if self.h.easy { self.h.hp_max }
            else { ((self.h.hp_max as u16 * 3 + 4) / 5) as u8 };
        if self.h.hp < want { self.h.hp = want; }
        self.h.mp = self.h.mp_max;
    }
}

fn card_gain(c: &RushContent, h: &Hero, id: u8, stat: Option<Stat>) -> u16 {
    let mut t = h.clone();
    c.grant(&mut t, id);
    let d = |a: u8, b: u8| (a - b) as u16;
    match stat {
        Some(Stat::Atk) => d(t.atk, h.atk),
        _ => d(t.hp_max, h.hp_max) + d(t.mp_max, h.mp_max) + d(t.atk, h.atk)
            + d(t.def, h.def) + d(t.spd, h.spd) + d(t.lck, h.lck)
            + if t.weapon != h.weapon || t.keys != h.keys { 3 } else { 0 },
    }
}

/// One whole rush: `start_body` → `run_init_body` (→ PICK reroll) → nine
/// drafts. `hp_at_kill` is the HP the hero walks off each arena with (1 =
/// barely alive), since the heal floor depends on it.
pub fn simulate(c: &RushContent, seed: u32, pick: Option<u8>, easy: bool,
                policy: Policy, hp_at_kill: u8) -> RushRun {
    let mut rng = RushRng(seed);
    let rolled = rng.rmod(5);
    // The build screen deals (seed, hero, mode) from the top of the stream
    // (#1727): a picked hero spends the seed's own hero draw too.
    let mut sim = RushSim { c, rng, h: c.hero(pick.unwrap_or(rolled), easy), k: 0, base_atk: 0 };
    sim.run_init();
    let mut doors = vec![Door { k: 0, hero: sim.h.clone(), offers: None, picked: None }];
    for k in 1..RUSH_BOSSES {
        sim.h.hp = hp_at_kill.min(sim.h.hp_max);
        sim.k = k as u8;
        let offers = sim.roll_offers();
        let idx = match policy {
            Policy::First => 0,
            Policy::Last => 2,
            Policy::GreedyAtk | Policy::Worst => {
                let stat = if policy == Policy::GreedyAtk { Some(Stat::Atk) } else { None };
                let g: Vec<u16> = offers.iter().map(|&o| card_gain(c, &sim.h, o, stat)).collect();
                let best = if policy == Policy::GreedyAtk { *g.iter().max().unwrap() }
                    else { *g.iter().min().unwrap() };
                g.iter().position(|&x| x == best).unwrap()
            }
        };
        c.grant(&mut sim.h, offers[idx]);
        sim.next_fight();
        doors.push(Door { k, hero: sim.h.clone(), offers: Some(offers), picked: Some(offers[idx]) });
    }
    RushRun { seed, base_atk: sim.base_atk, doors }
}

/// `50 + boss_hp_bonus`, saturated, then the first-run cap (procgen.c), for
/// the nine Colossi. Hexa Dragmar is its own encounter and is not modelled.
pub fn colossus_hp(k: usize) -> u16 {
    let s = &stages::STAGES[k];
    (50u16 + s.boss_hp_bonus as u16).min(255).min(s.boss_hp_cap as u16)
}

/// The content crate's ideal uninterrupted-lane time to kill, in frames:
/// shots × fire_rate with damage = weapon damage + ATK.
pub fn ideal_ttk_frames(c: &RushContent, h: &Hero, k: usize) -> u16 {
    let (dmg, rate) = c.weapon(h);
    let hit = dmg as u16 + h.atk as u16;
    colossus_hp(k).div_ceil(hit) * rate as u16
}

#[cfg(test)]
mod tests {
    use super::*;
    use crate::registry;

    fn content() -> RushContent { RushContent::from_registry(&registry()) }

    /// Every seed the cart can produce (the frame counter is a u16).
    fn all_seeds() -> impl Iterator<Item = u32> { (0..=u16::MAX).map(seed_from_frame) }

    #[test]
    fn stat_relic_indices_are_ids_20_to_29() {
        // boss_rush.c turns pickup_map_stat_relic's items[] index into an
        // id with +10; that only holds while items[10..20] are ids 20..29.
        let r = registry();
        let ids: Vec<u16> = r.items[10..20].iter().map(|i| i.id.raw()).collect();
        assert_eq!(ids, (20..30).collect::<Vec<u16>>());
        for i in &r.items[10..20] {
            assert!(matches!(i.kind, ItemKind::Passive), "{} is not a passive relic", i.name);
        }
    }

    #[test]
    fn golden_run_matches_the_cart() {
        // Observed on the ROM by scripts/test_rush_parity.py with seed
        // 5EED112B (frame 11 under the pre-#758 derivation). simulate() takes
        // the seed itself, so this stays a fixed-seed regression. The offers
        // were re-derived when the special pool grew from 6 to 11 (Pack tools
        // and Worldglass relics); test_rush_parity checks the model on the cart.
        let c = content();
        let run = simulate(&c, 0x5EED_112B, None, false, Policy::First, 1);
        let h = &run.doors[0].hero;
        assert_eq!((h.class_id, h.weapon, h.keys), (0, Weapon::Starter, 1));
        let mut inv = h.inventory.clone();
        inv.sort_unstable();
        assert_eq!(inv, vec![21, 26], "kit relics");
        let offers: Vec<[u8; 3]> = run.doors[1..7].iter().map(|d| d.offers.unwrap()).collect();
        assert_eq!(offers, vec![
            [29, 20, 44], [22, 21, 44], [20, 26, 46],
            [28, 23, 43], [28, 23, 47], [25, 26, 30],
        ]);
        assert_eq!(seed_from_frame(0), 0x5EED_1A2B);
    }

    #[test]
    fn seed_space_is_65536_distinct_codes() {
        let mut s: Vec<u32> = all_seeds().collect();
        s.sort_unstable();
        s.dedup();
        assert_eq!(s.len(), 65_536);
    }

    #[test]
    fn seed_codes_vary_in_every_hex_digit() {
        // #758: the old (frame << 8) ^ k seed fixed the top and bottom bytes,
        // so every code read 5E????2B. Every hex digit must now take all 16
        // values across the seed space.
        for digit in 0..8 {
            let mut seen = [false; 16];
            for s in all_seeds() {
                seen[((s >> (digit * 4)) & 0xF) as usize] = true;
            }
            assert!(seen.iter().all(|&x| x), "hex digit {digit} is stuck");
        }
    }

    #[test]
    fn hero_and_kit_rolls_are_fair_across_the_seed_space() {
        let c = content();
        let mut class = [0u32; 5];
        let mut weapon = [0u32; 3];
        let mut key = [0u32; 4];
        for seed in all_seeds() {
            let run = simulate(&c, seed, None, false, Policy::First, 1);
            let h = &run.doors[0].hero;
            class[h.class_id as usize] += 1;
            weapon[h.weapon as usize] += 1;
            assert_eq!(h.keys.count_ones(), 1, "kit must hold exactly one B tool");
            key[h.keys.trailing_zeros() as usize] += 1;
        }
        let pct = |n: u32| n as f64 * 100.0 / 65_536.0;
        for (i, &n) in class.iter().enumerate() {
            assert!((18.0..22.0).contains(&pct(n)), "class {i} rolled {:.1}%", pct(n));
        }
        // Starter 60 / Flail 25 / Spear 15 (152/256, 64/256, 40/256).
        for (i, (&n, want)) in weapon.iter().zip([59.375, 25.0, 15.625]).enumerate() {
            assert!((pct(n) - want).abs() < 1.5, "weapon {i} rolled {:.1}%", pct(n));
        }
        for (i, &n) in key.iter().enumerate() {
            assert!((23.0..27.0).contains(&pct(n)), "key tool {i} rolled {:.1}%", pct(n));
        }
    }

    #[test]
    fn starting_kit_never_drops_below_the_class_line() {
        let c = content();
        for seed in all_seeds() {
            for pick in [None, Some(0), Some(1), Some(2), Some(3), Some(4)] {
                for easy in [false, true] {
                    if easy && pick.is_none() { continue; } // Easy needs PICK
                    let run = simulate(&c, seed, pick, easy, Policy::First, 1);
                    let h = &run.doors[0].hero;
                    let base = c.hero(h.class_id, easy);
                    assert!(h.hp_max >= base.hp_max && h.atk >= base.atk
                        && h.def >= base.def && h.mp_max >= base.mp_max,
                        "seed {seed:08X} kit lowered a stat: {h:?}");
                    assert_eq!((h.hp, h.mp), (h.hp_max, h.mp_max), "kit must start full");
                    assert_eq!(h.keys.count_ones(), 1, "kit must hold one B tool");
                    // Two relic rolls; a duplicate stacks into one slot.
                    assert!((1..=2).contains(&h.inventory.len()),
                        "seed {seed:08X} kit relics: {:?}", h.inventory);
                }
            }
        }
    }

    #[test]
    fn every_draft_offers_three_distinct_eligible_cards() {
        let c = content();
        let mut dup = 0u32;
        let mut example = None;
        for seed in all_seeds() {
            for policy in POLICIES {
                let run = simulate(&c, seed, None, false, policy, 1);
                // Every special held at any door so far (#1735): a weapon
                // put down for another still counts.
                let mut had: Vec<u8> = Vec::new();
                for w in run.doors.windows(2) {
                    let (before, door) = (&w[0].hero, &w[1]);
                    had.extend(SPECIALS.iter().filter(|&&id| c.owns(before, id)));
                    let o = door.offers.unwrap();
                    for id in o {
                        assert!(CARD_IDS.contains(&id), "seed {seed:08X} offered unknown {id}");
                    }
                    // Weapons are vault loot: never before three fights are won.
                    if door.k < 3 {
                        assert!(!o.contains(&ID_FLAIL) && !o.contains(&ID_SPEAR),
                            "seed {seed:08X} offered a weapon after {} fights", door.k);
                    }
                    // No card re-offers a unique gift this rush has had.
                    for id in o {
                        assert!(!had.contains(&id), "seed {seed:08X} re-offered {id}");
                    }
                    if o[2] == 43 || o[2] == 44 {
                        assert!(before.inventory.len() < INVENTORY_SLOTS,
                            "seed {seed:08X} offered {} with no slot for it", o[2]);
                    }
                    if o[0] == o[1] || o[0] == o[2] || o[1] == o[2] {
                        dup += 1;
                        example.get_or_insert((seed, door.k, o));
                    }
                }
            }
        }
        assert_eq!(dup, 0, "{dup} drafts repeat a card, e.g. {example:X?}");
    }

    #[test]
    fn atk_never_falls_below_the_stage_warp_floor() {
        // "As if you played the level": +1 ATK per fight won over the
        // champion's starting ATK, the same floor the stage warp grants.
        let c = content();
        for seed in all_seeds() {
            for policy in POLICIES {
                for (pick, easy) in [(None, false), (Some(3), false), (Some(3), true)] {
                    let run = simulate(&c, seed, pick, easy, policy, 1);
                    for d in &run.doors {
                        let floor = atk_floor(run.base_atk, d.k as u8);
                        assert!(d.hero.atk >= floor,
                            "seed {seed:08X} {policy:?} door {}: ATK {} < floor {floor}",
                            d.k, d.hero.atk);
                    }
                }
            }
        }
    }

    #[test]
    fn heal_floor_holds_at_every_door() {
        let c = content();
        for seed in all_seeds().step_by(7) {
            for hp_at_kill in [1u8, 5, 16] {
                for (pick, easy) in [(None, false), (Some(1), true)] {
                    let run = simulate(&c, seed, pick, easy, Policy::Worst, hp_at_kill);
                    for d in &run.doors[1..] {
                        let h = &d.hero;
                        let want = if easy { h.hp_max } else { (h.hp_max * 3).div_ceil(5) };
                        assert!(h.hp >= want && h.hp <= h.hp_max,
                            "seed {seed:08X} door {}: HP {}/{}", d.k, h.hp, h.hp_max);
                        assert_eq!(h.mp, h.mp_max, "MP must refill between fights");
                    }
                }
            }
        }
    }

    #[test]
    fn atk_stays_inside_the_power_band() {
        // Ceiling: what a greedy ATK drafter can reach over the floor. The
        // design's first-cut band is floor..floor+3 (§4). The cart enforces
        // no ceiling; the relic weights' ATK taper plus the floor being a max
        // (not a bonus) hold it there. Measured: +2 at most, over all seeds.
        let c = content();
        let mut worst = (0u8, 0u32, 0usize);
        for seed in all_seeds() {
            let run = simulate(&c, seed, None, false, Policy::GreedyAtk, 1);
            for d in &run.doors {
                let floor = atk_floor(run.base_atk, d.k as u8);
                let over = d.hero.atk - floor;
                if over > worst.0 { worst = (over, seed, d.k); }
            }
        }
        assert!(worst.0 <= RUSH_ATK_OVER_FLOOR_MAX,
            "greedy ATK reaches floor+{} (seed {:08X}, door {})", worst.0, worst.1, worst.2);
    }

    /// The design's ceiling (boss-rush design §4).
    const RUSH_ATK_OVER_FLOOR_MAX: u8 = 3;

    #[test]
    fn colossus_time_to_kill_stays_in_a_finite_band() {
        // Same ideal-lane model as starter_boss_time_envelope_stays_tense_but_finite,
        // applied to every rush build at every Colossus door. The floor keeps a
        // juiced late build from deleting a boss before its patterns show; the
        // ceiling keeps the weakest kit able to finish. Measured over all
        // seeds: 3.7 s (Hydra, 150-HP cap, greedy ATK) to 37.0 s (Harkstone,
        // weakest starter). `cargo run --example rush_dump -- curve` prints
        // the per-boss table.
        let c = content();
        let mut lo = (u16::MAX, 0u32, 0usize);
        let mut hi = (0u16, 0u32, 0usize);
        for seed in all_seeds() {
            for policy in [Policy::GreedyAtk, Policy::Worst] {
                let run = simulate(&c, seed, None, false, policy, 1);
                for d in &run.doors[..9] {
                    let f = ideal_ttk_frames(&c, &d.hero, d.k);
                    if f < lo.0 { lo = (f, seed, d.k); }
                    if f > hi.0 { hi = (f, seed, d.k); }
                }
            }
        }
        assert!(lo.0 >= RUSH_TTK_MIN_FRAMES,
            "fastest rush kill {:.1}s (seed {:08X}, boss {})", lo.0 as f32 / 60.0, lo.1, lo.2);
        assert!(hi.0 <= RUSH_TTK_MAX_FRAMES,
            "slowest rush kill {:.1}s (seed {:08X}, boss {})", hi.0 as f32 / 60.0, hi.1, hi.2);
    }

    /// 3.5 s and 40 s: just outside today's measured extremes.
    const RUSH_TTK_MIN_FRAMES: u16 = 210;
    const RUSH_TTK_MAX_FRAMES: u16 = 2_400;
}

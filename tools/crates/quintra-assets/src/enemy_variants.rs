//! Per-dungeon looks for the enemies that repeat across dungeons.
//!
//! Rift Cantor walks six dungeons, Fold Star and Veil Magus four each. Two
//! of them already take the stage's boss palette, so only their shape can
//! tell the dungeons apart. Each variant keeps the parts a player reads the
//! enemy by (the Cantor's chanting mouth, the Star's face and the Magus's
//! robe and staff hand) and changes the crown, hood or rim. The original art
//! stays in one dungeon each, and everywhere else the enemy can appear.
//!
//! `generate_enemy_anim` appends these frames to the animation atlas and
//! emits a per-stage unit table that the tick and the spawn prime read.

use crate::grids;

pub struct StageVariant {
    pub eid: u8,
    pub stage: u8,
    pub name: &'static str,
    pub a: &'static [&'static str],
    pub b: &'static [&'static str],
}

const fn v(eid: u8, stage: u8, name: &'static str, a: &'static [&'static str],
           b: &'static [&'static str]) -> StageVariant {
    StageVariant { eid, stage, name, a, b }
}

pub const RIFT_CANTOR: u8 = 32;
pub const FOLD_STAR: u8 = 11;
pub const VEIL_MAGUS: u8 = 35;

// ----- Rift Cantor (stages 3-8). Rows 3..6 are the chanting face; frame B
// opens the mouth exactly as the original does. Shadow Keep keeps the
// original antlered mask.

const CANTOR_FROST: [&str; 8] = [ // icicle crown, dripping chin
    "3..33..3",
    "33.22.33",
    ".322223.",
    ".211112.",
    "21311312",
    ".213312.",
    "..2332..",
    "..3..3..",
];
const CANTOR_FROST_B: [&str; 8] = [
    "3..33..3",
    "33.22.33",
    ".322223.",
    ".211112.",
    "21311312",
    ".233332.",
    "..2112..",
    "..3..3..",
];
const CANTOR_MIRE: [&str; 8] = [ // spotted mushroom cap
    "..2222..",
    ".233332.",
    "23233232",
    ".211112.",
    "21311312",
    ".213312.",
    "..2332..",
    ".2.22.2.",
];
const CANTOR_MIRE_B: [&str; 8] = [
    "..2222..",
    ".233332.",
    "23233232",
    ".211112.",
    "21311312",
    ".233332.",
    "..2112..",
    ".2.22.2.",
];
const CANTOR_GOLDEN: [&str; 8] = [ // sunburst crown
    ".3.33.3.",
    "..3333..",
    "33222233",
    ".211112.",
    "21311312",
    ".213312.",
    "..2332..",
    ".3.22.3.",
];
const CANTOR_GOLDEN_B: [&str; 8] = [
    ".3.33.3.",
    "..3333..",
    "33222233",
    ".211112.",
    "21311312",
    ".233332.",
    "..2112..",
    ".3.22.3.",
];
const CANTOR_BLOODMOON: [&str; 8] = [ // curled horns, bared teeth
    "3......3",
    "23....32",
    ".322223.",
    ".211112.",
    "21311312",
    ".213312.",
    "..2332..",
    "..3333..",
];
const CANTOR_BLOODMOON_B: [&str; 8] = [
    "3......3",
    "23....32",
    ".322223.",
    ".211112.",
    "21311312",
    ".233332.",
    "..2112..",
    "..3333..",
];
const CANTOR_VOID: [&str; 8] = [ // third eye under a star
    "...33...",
    ".3.33.3.",
    "3.2132.3",
    ".211112.",
    "21311312",
    ".213312.",
    "..2332..",
    ".3....3.",
];
const CANTOR_VOID_B: [&str; 8] = [
    "...33...",
    ".3.33.3.",
    "3.2132.3",
    ".211112.",
    "21311312",
    ".233332.",
    "..2112..",
    ".3....3.",
];

// ----- Fold Star (stages 2, 5, 7, 8). Rows 2..5 are the face; frame B
// lights the eyes' top row, as the original's blink does. Ember Depths
// keeps the sprite-eval winner.

const STAR_SHADOW: [&str; 8] = [ // iron spikes at the four corners
    "2..22..2",
    ".221112.",
    ".2333332",
    "21323231",
    "21323231",
    ".2133312",
    ".221112.",
    "2..22..2",
];
const STAR_SHADOW_B: [&str; 8] = [
    "2..22..2",
    ".221112.",
    ".2333332",
    "21333331",
    "21323231",
    ".2133312",
    ".221112.",
    "2..22..2",
];
const STAR_BLOODMOON: [&str; 8] = [ // eclipsed: a dark crescent on the right
    "...222..",
    "..21111.",
    ".2333311",
    "21323211",
    "21323211",
    ".2133311",
    "..21111.",
    "...222..",
];
const STAR_BLOODMOON_B: [&str; 8] = [
    "...222..",
    "..21111.",
    ".2333311",
    "21333311",
    "21323211",
    ".2133311",
    "..21111.",
    "...222..",
];
const STAR_VOID: [&str; 8] = [ // hollow brow, four motes around it
    "3..222.3",
    "..21112.",
    ".2311132",
    "21323231",
    "21323231",
    ".2133312",
    "..21112.",
    "3..222.3",
];
const STAR_VOID_B: [&str; 8] = [
    "3..222.3",
    "..21112.",
    ".2311132",
    "21333331",
    "21323231",
    ".2133312",
    "..21112.",
    "3..222.3",
];

// ----- Veil Magus (stages 3, 5, 7, 8). Only the head (rows 0..5) changes;
// rows 6..15 are the original robe, so frame B's hem sway is unchanged.
// Shadow Keep keeps the original pointed hood.

const MAGUS_FROST: [&str; 16] = [ // icicle crown over the hood
    "....3..3..3.....",
    "....3.212.3.....",
    "....3221223.....",
    "....2111112.....",
    "...21113112.....",
    "...21133312..2..",
    "...233222312232.",
    "...232...232232.",
    "...2322.2.2232..",
    "...2233232232...",
    "..21212312132...",
    ".231211311132...",
    ".23311131122....",
    "..22113311112...",
    "..23333233332...",
    "...2222.2222....",
];
const MAGUS_FROST_B: [&str; 16] = [
    "....3..3..3.....",
    "....3.212.3.....",
    "....3221223.....",
    "....2111112.....",
    "...21113112.....",
    "...21133312..2..",
    "...233222312232.",
    "...232...232232.",
    "...2322.2.2232..",
    "...2233232232...",
    "..21212312132...",
    ".231211311132...",
    "..23311131122...",
    "...22113311112..",
    "...23333233332..",
    "....2222.2222...",
];
const MAGUS_BLOODMOON: [&str; 16] = [ // ram horns through the hood
    "..3....2....3...",
    "..23..212..32...",
    "...2322122232...",
    "....2111112.....",
    "...21113112.....",
    "...21133312..2..",
    "...233222312232.",
    "...232...232232.",
    "...2322.2.2232..",
    "...2233232232...",
    "..21212312132...",
    ".231211311132...",
    ".23311131122....",
    "..22113311112...",
    "..23333233332...",
    "...2222.2222....",
];
const MAGUS_BLOODMOON_B: [&str; 16] = [
    "..3....2....3...",
    "..23..212..32...",
    "...2322122232...",
    "....2111112.....",
    "...21113112.....",
    "...21133312..2..",
    "...233222312232.",
    "...232...232232.",
    "...2322.2.2232..",
    "...2233232232...",
    "..21212312132...",
    ".231211311132...",
    "..23311131122...",
    "...22113311112..",
    "...23333233332..",
    "....2222.2222...",
];
const MAGUS_VOID: [&str; 16] = [ // a halo of void light above the hood
    "....233332......",
    "......212.......",
    ".....22122......",
    "....2111112.....",
    "...21113112.....",
    "...21133312..2..",
    "...233222312232.",
    "...232...232232.",
    "...2322.2.2232..",
    "...2233232232...",
    "..21212312132...",
    ".231211311132...",
    ".23311131122....",
    "..22113311112...",
    "..23333233332...",
    "...2222.2222....",
];
const MAGUS_VOID_B: [&str; 16] = [
    "....233332......",
    "......212.......",
    ".....22122......",
    "....2111112.....",
    "...21113112.....",
    "...21133312..2..",
    "...233222312232.",
    "...232...232232.",
    "...2322.2.2232..",
    "...2233232232...",
    "..21212312132...",
    ".231211311132...",
    "..23311131122...",
    "...22113311112..",
    "...23333233332..",
    "....2222.2222...",
];

/// Every per-dungeon variant, grouped by enemy in VARIANT_EIDS order.
pub const VARIANTS: [StageVariant; 11] = [
    v(RIFT_CANTOR, 3, "frost_vault", &CANTOR_FROST, &CANTOR_FROST_B),
    v(RIFT_CANTOR, 4, "toxic_mire", &CANTOR_MIRE, &CANTOR_MIRE_B),
    v(RIFT_CANTOR, 6, "golden_temple", &CANTOR_GOLDEN, &CANTOR_GOLDEN_B),
    v(RIFT_CANTOR, 7, "bloodmoon", &CANTOR_BLOODMOON, &CANTOR_BLOODMOON_B),
    v(RIFT_CANTOR, 8, "void_sanctum", &CANTOR_VOID, &CANTOR_VOID_B),
    v(FOLD_STAR, 5, "shadow_keep", &STAR_SHADOW, &STAR_SHADOW_B),
    v(FOLD_STAR, 7, "bloodmoon", &STAR_BLOODMOON, &STAR_BLOODMOON_B),
    v(FOLD_STAR, 8, "void_sanctum", &STAR_VOID, &STAR_VOID_B),
    v(VEIL_MAGUS, 3, "frost_vault", &MAGUS_FROST, &MAGUS_FROST_B),
    v(VEIL_MAGUS, 7, "bloodmoon", &MAGUS_BLOODMOON, &MAGUS_BLOODMOON_B),
    v(VEIL_MAGUS, 8, "void_sanctum", &MAGUS_VOID, &MAGUS_VOID_B),
];

/// Enemies with per-dungeon looks; row r of the stage table is VARIANT_EIDS[r].
pub const VARIANT_EIDS: [u8; 3] = [RIFT_CANTOR, FOLD_STAR, VEIL_MAGUS];

/// The original frames of `eid`, from the shared animation table.
#[cfg(test)]
pub fn base_frames(eid: u8) -> (&'static [&'static str], &'static [&'static str]) {
    let e = grids::ENEMY_ANIM.iter().find(|e| e.eid == eid).expect("enemy in ENEMY_ANIM");
    (e.a, e.b.expect("variant enemies animate with an authored frame B"))
}

#[cfg(test)]
mod tests {
    use super::*;

    fn diff(a: &[&str], b: &[&str]) -> usize {
        a.iter().zip(b).map(|(x, y)| x.bytes().zip(y.bytes()).filter(|(p, q)| p != q).count()).sum()
    }

    #[test]
    fn variants_are_well_formed() {
        let mut seen = std::collections::HashSet::new();
        for v in VARIANTS.iter() {
            assert!(VARIANT_EIDS.contains(&v.eid), "{} has no stage row", v.name);
            assert!(v.stage < 9, "{} stage {}", v.name, v.stage);
            assert!(seen.insert((v.eid, v.stage)), "enemy {} stage {} twice", v.eid, v.stage);
            let (a, _) = base_frames(v.eid);
            for g in [v.a, v.b] {
                assert_eq!(g.len(), a.len(), "{} {} size", v.eid, v.name);
                assert!(g.iter().all(|r| r.len() == a.len()
                    && r.bytes().all(|c| b".123".contains(&c))),
                    "{} {} is not a square of .123", v.eid, v.name);
            }
            assert_ne!(v.a, v.b, "{} {} frame B equals A", v.eid, v.name);
        }
    }

    #[test]
    fn each_variant_differs_from_the_original_and_from_its_siblings() {
        for v in VARIANTS.iter() {
            let (a, _) = base_frames(v.eid);
            assert!(diff(v.a, a) >= 6, "{} {} is too close to the original", v.eid, v.name);
            for w in VARIANTS.iter().filter(|w| w.eid == v.eid && w.stage != v.stage) {
                assert!(diff(v.a, w.a) >= 6, "{} {} is too close to {}", v.eid, v.name, w.name);
            }
        }
    }

    #[test]
    fn variants_keep_what_the_player_reads() {
        for v in VARIANTS.iter() {
            let (a, b) = base_frames(v.eid);
            let face: std::ops::Range<usize> = match v.eid {
                RIFT_CANTOR => 3..7,   // mask and chanting mouth
                FOLD_STAR => 3..5,     // eyes
                _ => 6..16,            // robe, staff hand and hem
            };
            for r in face.clone() {
                if v.eid == FOLD_STAR {
                    // The eclipse darkens the right two columns only.
                    assert_eq!(&v.a[r][..6], &a[r][..6], "{} {} face row {r}", v.eid, v.name);
                } else if v.eid == RIFT_CANTOR {
                    assert_eq!(v.a[r], a[r], "{} {} face row {r}", v.eid, v.name);
                    assert_eq!(v.b[r], b[r], "{} {} chant row {r}", v.eid, v.name);
                } else {
                    assert_eq!(v.a[r], a[r], "{} {} robe row {r}", v.eid, v.name);
                    assert_eq!(v.b[r], b[r], "{} {} sway row {r}", v.eid, v.name);
                }
            }
            // Frame B changes the same rows as the original's frame B does.
            let changed = |x: &[&str], y: &[&str]| -> Vec<usize> {
                (0..x.len()).filter(|&r| x[r] != y[r]).collect()
            };
            let base_rows = changed(a, b);
            for r in changed(v.a, v.b) {
                assert!(base_rows.contains(&r), "{} {} frame B moves row {r}", v.eid, v.name);
            }
        }
    }
}

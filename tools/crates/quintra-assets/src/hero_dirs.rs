//! Directional walk sets for the five heroes (hero-walk plan, steps B-D).
//!
//! Each hero's existing art in `grids.rs` is its *native* view: Wolfkin,
//! Picsean and Vespine face the camera (down), while Sauran and Corvin are
//! drawn in right profile (side). This module supplies the other two views
//! of each hero. Side frames face right; the runtime mirrors them for west.
//!
//! In rooms only the active hero is on screen, so its two extra views are
//! loaded into the slots that the four inactive heroes use in the idle,
//! stride, and Convergence bands (`src/game/hero_dir.c`).

use crate::grids::*;

/// One view of a hero: the three walk poses plus the Convergence body and
/// the Convergence lower-strip stride (only its bottom two tiles are used).
pub struct HeroView {
    pub dir: &'static str,
    pub idle: &'static [&'static str; 16],
    pub walk_a: &'static [&'static str; 16],
    pub walk_b: &'static [&'static str; 16],
    pub ascended: &'static [&'static str; 16],
    pub ascended_step: &'static [&'static str; 16],
}

const fn view(
    dir: &'static str,
    idle: &'static [&'static str; 16],
    walk_a: &'static [&'static str; 16],
    walk_b: &'static [&'static str; 16],
    ascended: &'static [&'static str; 16],
    ascended_step: &'static [&'static str; 16],
) -> HeroView {
    HeroView { dir, idle, walk_a, walk_b, ascended, ascended_step }
}

// Placeholders: until the GPT Image 2 views land, the extra views repeat the
// native art, so routing every pose through the atlas changes no pixels.
const WOLFKIN_PLACEHOLDER: HeroView = view("x", &WOLFKIN, &WOLFKIN_WALK_A, &WOLFKIN_WALK_B,
    &WOLFKIN_ASCENDED, &WOLFKIN_ASCENDED_STEP);
const SAURAN_PLACEHOLDER: HeroView = view("x", &SAURAN, &SAURAN_WALK_A, &SAURAN_WALK_B,
    &SAURAN_ASCENDED, &SAURAN_ASCENDED_STEP);
const CORVIN_PLACEHOLDER: HeroView = view("x", &CORVIN, &CORVIN_WALK_A, &CORVIN_WALK_B,
    &CORVIN_ASCENDED, &CORVIN_ASCENDED_STEP);
const PICSEAN_PLACEHOLDER: HeroView = view("x", &PICSEAN, &PICSEAN_WALK_A, &PICSEAN_WALK_B,
    &PICSEAN_ASCENDED, &PICSEAN_ASCENDED_STEP);
const VESPINE_PLACEHOLDER: HeroView = view("x", &VESPINE, &VESPINE_WALK_A, &VESPINE_WALK_B,
    &VESPINE_ASCENDED, &VESPINE_ASCENDED_STEP);

const fn named(dir: &'static str, v: HeroView) -> HeroView {
    HeroView { dir, ..v }
}

/// Per class (FormTheme order): the rank-1 and rank-2 views. Front heroes
/// add side then up; profile heroes add down then up. Must agree with
/// `hero_dir_rank()` in src/game/hero_dir.c.
pub const HERO_EXTRA_VIEWS: [(&str, [HeroView; 2]); 5] = [
    ("wolfkin", [named("side", WOLFKIN_PLACEHOLDER), named("up", WOLFKIN_PLACEHOLDER)]),
    ("sauran", [named("down", SAURAN_PLACEHOLDER), named("up", SAURAN_PLACEHOLDER)]),
    ("corvin", [named("down", CORVIN_PLACEHOLDER), named("up", CORVIN_PLACEHOLDER)]),
    ("picsean", [named("side", PICSEAN_PLACEHOLDER), named("up", PICSEAN_PLACEHOLDER)]),
    ("vespine", [named("side", VESPINE_PLACEHOLDER), named("up", VESPINE_PLACEHOLDER)]),
];

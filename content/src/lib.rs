//! Quintra game content — hand-authored entries assembled into a Registry
//! at codegen time. The build's source of truth for all classes, items,
//! enemies, biomes, and room templates.
//!
//! Add a new entry by:
//!   1. Defining the `Class` / `Item` / `Enemy` / `Biome` / `RoomTemplate`
//!      const in the corresponding module
//!   2. Adding it to that module's `register(reg)` function
//!   3. `cargo run -p quintra-codegen` — validation runs first

#![forbid(unsafe_code)]

pub mod ids;
pub mod classes;
pub mod items;
pub mod enemies;
pub mod biomes;
pub mod rooms;
pub mod stages;
pub mod zelda_overworld;
pub mod rush_ref;   // host-only Boss Rush reference (tests + parity dump)

use quintra_content::Registry;

pub fn registry() -> Registry {
    let mut r = Registry::new();
    items::register(&mut r);          // items first — classes reference items
    classes::register(&mut r);
    rooms::register(&mut r);          // rooms before biomes (biomes reference rooms)
    enemies::register(&mut r);        // enemies before biomes
    biomes::register(&mut r);
    zelda_overworld::register(&mut r);
    stages::register(&mut r);         // the 9 themed stages (order = progression)
    r
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn registry_validates() {
        let r = registry();
        if let Err(errs) = r.validate() {
            panic!("content validation failed:\n  {}", errs.join("\n  "));
        }
    }

    #[test]
    fn fold_depth_follows_the_263_spec() {
        // Carmelo's call for #263 slice 2 (2026-12-11), which replaces the
        // spec §3.1 table: Normal N=2 on stages 3-5 and N=3 from stage 6;
        // Easy stays at the base form everywhere.
        let want: [[u8; 2]; 9] = [[1, 1], [1, 1], [2, 1], [2, 1], [2, 1],
                                  [3, 1], [3, 1], [3, 1], [3, 1]];
        let got: Vec<[u8; 2]> = stages::STAGES.iter().map(|s| s.fold_depth).collect();
        assert_eq!(got, want);
        let mut bad = stages::STAGES[0].clone();
        bad.fold_depth = [1, 2];
        assert!(bad.validate().is_err(), "Easy deeper than Normal must not validate");
        bad.fold_depth = [4, 1];
        assert!(bad.validate().is_err(), "N=4 must not validate");
    }

    #[test]
    fn registry_counts() {
        let r = registry();
        assert_eq!(r.n_classes(),        5);   // Wolfkin/Sauran/Corvin/Picsean/Vespine
        assert_eq!(r.n_items(),         28);   // + merchant Boomerang
        assert_eq!(r.n_enemies(),       52);   // + lane-13 odd bodies (45..50), Hue Mimic (51)
        assert_eq!(r.n_biomes(),         1);
        assert_eq!(r.n_zelda_overworlds(), 1);
        assert_eq!(r.n_room_templates(), 1);
        assert_eq!(r.n_stages(),         9);   // the whole run, in order
    }

    #[test]
    fn only_the_heart_container_raises_max_hp() {
        // #1276: max HP comes from secrets, and the Iron Heart is the heart
        // container they pay out. No other item (the Blood Sigil lost its
        // +1) may grant max HP; docs/balance/heart-sources.md is the table.
        use quintra_content::{Effect, Stat};
        let r = registry();
        let raisers: Vec<&str> = r.items.iter()
            .filter(|it| it.effects.iter().any(|e| matches!(e,
                Effect::StatBoost { stat: Stat::Hp, delta } if *delta > 0)))
            .map(|it| it.name)
            .collect();
        assert_eq!(raisers, vec!["Iron Heart"]);
    }

    #[test]
    fn specialist_windows_never_share_a_stage() {
        // OBJ 208..223 holds 16x16 specialists in four 2x2 windows, each
        // streamed by enemy_anim_tick into the species' canonical slot (#502).
        // Two species on one window in the same room would overwrite each
        // other's art, so no stage pool may hold two of them.
        let r = registry();
        for stage in &r.stages {
            let mut seen: Vec<(u8, u8)> = Vec::new();   // (window, enemy id)
            for &(id, _) in stage.enemy_pool {
                let e = r.enemies.iter().find(|e| e.id.raw() == id).expect("pool id");
                let tile = e.sprite_set.raw();
                if !(208..224).contains(&tile) { continue; }
                let window = tile & !3;
                if let Some(&(_, other)) = seen.iter().find(|&&(w, o)| w == window && o != id) {
                    // The basilisks share their blank core tile; it is never streamed.
                    let core = |i: u8| r.enemies.iter().any(|e| e.id.raw() == i && e.sprite_set.raw() == 219);
                    assert!(core(id) && core(other),
                        "stage {}: enemies {other} and {id} share OBJ window {window}", stage.name);
                }
                seen.push((window, id));
            }
        }
    }

    #[test]
    fn enemy_machine_symbols_are_unique_and_validated() {
        let mut r = registry();
        r.enemies[1].symbol = r.enemies[0].symbol;
        let errors = r.validate().expect_err("duplicate enemy symbol was accepted");
        assert!(errors.iter().any(|e| e.contains("duplicate enemy symbol")));
    }

    #[test]
    fn enemy_runtime_identity_respects_obj_hardware_ranges() {
        use quintra_content::{PaletteRef, SpriteRef};
        let mut high_tile = registry();
        high_tile.enemies[0].sprite_set = SpriteRef::new(255);
        high_tile.validate().expect("full 8x8 OBJ tile byte was rejected");

        let mut bad_palette = registry();
        bad_palette.enemies[0].palette = PaletteRef::new(8);
        let errors = bad_palette.validate().expect_err("out-of-range OBJ palette was accepted");
        assert!(errors.iter().any(|e| e.contains("OBJ palette is outside")));
    }

    #[test]
    fn sauran_scaled_hide_includes_promised_hp_bonus() {
        // player.c defines the passive contract as pre-baked into his base:
        // one heart above the other vessels (#207); keep it from drifting.
        assert_eq!(classes::SAURAN.base_stats.hp_max, 10);
    }

    #[test]
    fn champion_endurance_survival_floors_do_not_drift() {
        // #207: about half the old starts, all even (no trailing half
        // container, #261); each Colossus heart grows them toward HP_CAP 16.
        assert_eq!(classes::WOLFKIN.base_stats.hp_max, 8); // four hearts, true melee
        assert_eq!(classes::CORVIN.base_stats.hp_max, 6);  // three hearts, glass cannon (#214)
        assert_eq!(classes::PICSEAN.base_stats.hp_max, 8); // four hearts, defensive caster
        assert_eq!(classes::VESPINE.base_stats.hp_max, 8); // four hearts (#710)
    }

    #[test]
    fn wolfkin_melee_power_is_spatial_not_a_one_shot_floor() {
        use quintra_content::ItemKind;

        // Claw Sword already reaches through a lane and cleaves two bodies.
        // Its ordinary opener must not also one-tap the 7-10 HP early roster.
        assert_eq!(classes::WOLFKIN.base_stats.atk, 2);
        let r = registry();
        let fang = r.items.iter()
            .find(|item| item.id == classes::WOLFKIN.starter_weapon)
            .expect("registered Claw Sword");
        let ItemKind::Weapon { damage, .. } = fang.kind else {
            panic!("Claw Sword is not a weapon");
        };
        assert_eq!(damage + classes::WOLFKIN.base_stats.atk, 3);
    }

    #[test]
    fn starter_speed_tiers_vespine_then_wolfkin_then_the_rest() {
        // SPD is fifths of a pixel per frame. Starters were lowered by one
        // (2026-11-15) so run-earned speed toward the cap of 12 is felt.
        // #214 (supersedes #98's "Wolfkin stays fastest"): Vespine alone is
        // fastest at 7 (1.4 px/f). Wolfkin's FAST MOVEMENT adds +1 at init,
        // so he moves at 6 (1.2), still ahead of the tank and casters (0.8).
        assert_eq!(classes::WOLFKIN.base_stats.spd, 5);
        assert_eq!(classes::SAURAN.base_stats.spd, 4);
        assert_eq!(classes::CORVIN.base_stats.spd, 4);
        assert_eq!(classes::PICSEAN.base_stats.spd, 4);
        assert_eq!(classes::VESPINE.base_stats.spd, 7);
        let wolfkin = classes::WOLFKIN.base_stats.spd + 1;
        for c in [&classes::SAURAN, &classes::CORVIN, &classes::PICSEAN] {
            assert!(wolfkin > c.base_stats.spd, "{} caught Wolfkin", c.name);
        }
        assert!(classes::VESPINE.base_stats.spd > wolfkin, "Wolfkin caught Vespine");
    }

    #[test]
    fn starter_cadence_leaves_room_for_run_earned_speed() {
        use quintra_content::ItemKind;

        // A held A button remains turbo-friendly, but the opening kit must
        // not erase the first room before SPD relics have a chance to matter.
        // Keep Featherbarb and the deliberately close-range Stinger at their
        // proven survival cadences; BubbleBolt starts two frames slower and
        // speed upgrades subtract two frames in player.c. Wolfkin's melee-only
        // Fang Claw swings at 20 f to pay for having no reach (2026-11-17
        // elemental magic spec, Carbon balance review).
        let expected = [
            (classes::WOLFKIN.starter_weapon, 20),
            (classes::SAURAN.starter_weapon, 28),
            (classes::CORVIN.starter_weapon, 22),
            (classes::PICSEAN.starter_weapon, 30),
            (classes::VESPINE.starter_weapon, 20),
        ];
        let r = registry();
        for (id, cadence) in expected {
            let item = r.items.iter().find(|item| item.id == id)
                .expect("registered champion starter weapon");
            let ItemKind::Weapon { fire_rate, .. } = item.kind else {
                panic!("starter item is not a weapon");
            };
            assert_eq!(fire_rate, cadence, "starter cadence drifted for {}", item.name);
        }
    }

    #[test]
    fn starter_boss_time_envelope_stays_tense_but_finite() {
        use quintra_content::ItemKind;

        // Mirror procgen.c's one-byte boss construction: a 50-HP Sentinel
        // receives its stage bonus, saturates at 255, then takes the authored
        // per-pattern cap. This is an *ideal uninterrupted lane* estimate;
        // real bullet patterns, crits, signatures, and run upgrades make a
        // fight more dynamic than this floor, but it catches accidental
        // content edits that make starter bosses a five-second joke or an
        // unreasonably long no-upgrade check.
        let boss_hp = |stage: usize| -> u16 {
            let mut hp = 50u16 + stages::STAGES[stage].boss_hp_bonus as u16;
            hp = hp.min(255);
            hp.min(stages::STAGES[stage].boss_hp_cap as u16)
        };

        assert_eq!(
            stages::STAGES.map(|stage| stage.boss_hp_cap),
            [220, 240, 240, 150, 255, 255, 230, 150, 220],
            "first-run boss windows drifted from the authored pacing contract",
        );
        assert_eq!(
            stages::STAGES.map(|stage| stage.endless_boss_hp_cap),
            [255, 255, 240, 255, 255, 255, 230, 150, 220],
            "endless boss windows drifted from the authored pacing contract",
        );
        // #1523/#1545: the post-win descent's first lap, measured per
        // silhouette with descent_hit_pct and descent_dealt_pct below
        // (average tier wins ~3-6 in 10, bot tier ~6-10 in 10, stage-9 kits,
        // median average-tier wins of 2-3.5 min).
        assert_eq!(
            stages::STAGES.map(|stage| stage.descent_boss_hp),
            [36, 90, 110, 255, 200, 140, 230, 118, 220],
            "descent boss HP drifted from the measured #1545 table",
        );
        // #1545: the share of each raw hit a descent Colossus costs the hero,
        // and the share of each hero hit it loses HP to, per silhouette.
        // Silhouettes 3-7 (the fourth to eighth) fall at 190-340 HP a minute
        // at full damage, so their u8 HP ceiling lasted about a minute: they
        // take a third or less of the hero's damage and pay back a hit share
        // cut as far, for 2-3 min fights at average-tier wins 3-6 in 10. The
        // Frost Wyrm (silhouette 3) is armoured outside its open head and
        // takes two thirds: about 4 min, average tier 7 in 10.
        assert_eq!(
            stages::STAGES.map(|stage| stage.descent_hit_pct),
            [30, 30, 30, 8, 6, 8, 20, 18, 20],
            "descent hit share drifted from the measured #1545 table",
        );
        assert_eq!(
            stages::STAGES.map(|stage| stage.descent_dealt_pct),
            [100, 100, 100, 67, 33, 33, 25, 22, 100],
            "descent damage-dealt share drifted from the measured #1545 table",
        );

        // The first colossus is deliberately the run's pattern tutorial.
        // Keep it below the later attrition ramp: input-only starter runs
        // should have enough recovery budget to clear it before relics.
        assert_eq!(boss_hp(0), 220, "starter Colossus pacing drifted");

        let r = registry();
        for champion in &r.classes {
            let weapon = r.items.iter()
                .find(|item| item.id == champion.starter_weapon)
                .expect("registered champion starter weapon");
            let ItemKind::Weapon { fire_rate, damage, .. } = weapon.kind else {
                panic!("{} starter is not a weapon", champion.name);
            };
            for stage in 0..stages::STAGES.len() {
                // Runtime damage is weapon damage plus champion ATK. The old
                // estimate omitted ATK and therefore overstated every boss's
                // ideal survival window, allowing a nominal ten-second
                // contract to conceal five- and seven-second fights.
                let hit = damage as u16 + champion.base_stats.atk as u16;
                let shots = (boss_hp(stage) + hit - 1) / hit;
                let ideal_frames = shots * fire_rate as u16;
                // Crystal and Verdant must retain a ten-second uninterrupted
                // floor before signatures/crit variance. Pattern-first later
                // bosses may be shorter, but never below eight seconds: that
                // keeps their large-form movement visible without turning
                // every mechanically sharp fight into a 255-HP attrition wall.
                let min_frames = if stage < 2 { 600 } else { 480 };
                assert!(ideal_frames >= min_frames,
                    "{} stage {} boss is a trivial {:.1}s starter kill",
                    champion.name, stage, ideal_frames as f32 / 60.0);
                assert!(ideal_frames <= 5_760,
                    "{} stage {} boss is an excessive {:.1}s starter kill",
                    champion.name, stage, ideal_frames as f32 / 60.0);
            }
        }
    }

    #[test]
    fn stage_bgr555_encoding_matches_hardware_layout() {
        use quintra_content::Rgb5;
        // BGR555: red in bits 0-4, green 5-9, blue 10-14
        assert_eq!(Rgb5(31, 0, 0).to_bgr555(), 0x001F);
        assert_eq!(Rgb5(0, 31, 0).to_bgr555(), 0x03E0);
        assert_eq!(Rgb5(0, 0, 31).to_bgr555(), 0x7C00);
    }

    #[test]
    fn frost_vault_authors_the_mirror_moth_without_weight_inflation() {
        let frost = &stages::STAGES[3];
        assert!(frost.enemy_pool.iter().any(|&(id, _)| id == 16));
        assert_eq!(frost.enemy_pool.iter().map(|&(_, w)| w as u16).sum::<u16>(), 100);
    }

    #[test]
    fn late_stages_author_one_bounded_rift_cantor_slice() {
        for stage in &stages::STAGES[3..] {
            assert!(stage.enemy_pool.iter()
                .any(|&(id, w)| id == 32 && w == 6));
            assert_eq!(stage.enemy_pool.iter()
                .map(|&(_, w)| w as u16).sum::<u16>(), 100);
        }
        assert_eq!(enemies::RIFT_CANTOR.ai_script,
            quintra_content::AiScriptId::Summoner {
                sight_radius: 88, tell_ticks: 48
            });
    }

    #[test]
    fn crystal_caverns_authors_shard_crab_without_weight_inflation() {
        let crystal = &stages::STAGES[0];
        assert!(crystal.enemy_pool.iter().any(|&(id, w)| id == 30 && w == 6));
        assert_eq!(crystal.enemy_pool.iter().map(|&(_, w)| w as u16).sum::<u16>(), 100);
        assert_eq!(enemies::SHARD_CRAB.ai_script,
            quintra_content::AiScriptId::CounterGuard { guard_cooldown: 96, rush_ticks: 18 });
    }

    #[test]
    fn new_specialists_author_into_stage_pools_without_weight_inflation() {
        // Veil Magus 35, Hex Walker 36, Vault Hand 37, Bane Brute 38,
        // Zag Dart 39, Leybeam 40, Fuse Hurler 41. Every stage table still sums to 100.
        assert!(stages::STAGES[3].enemy_pool.iter().any(|&(id, _)| id == 35));
        assert!(stages::STAGES[1].enemy_pool.iter().any(|&(id, _)| id == 36));
        assert!(stages::STAGES[5].enemy_pool.iter().any(|&(id, _)| id == 37));
        assert!(stages::STAGES[4].enemy_pool.iter().any(|&(id, _)| id == 38));
        // Crystal Caverns stays identical to main so the opening-district
        // performance fixture is not knocked out of phase by a Zag Dart roll.
        assert!(stages::STAGES[1].enemy_pool.iter().any(|&(id, _)| id == 39));
        assert!(stages::STAGES[0].enemy_pool.iter().all(|&(id, _)| id < 35));
        // Basilisk tiers by depth: Ley (40) Ember, Sun (42) Temple, Nox (43) Void.
        assert!(stages::STAGES[2].enemy_pool.iter().any(|&(id, _)| id == 40));
        assert!(stages::STAGES[6].enemy_pool.iter().any(|&(id, _)| id == 42));
        assert!(stages::STAGES[8].enemy_pool.iter().any(|&(id, _)| id == 43));
        assert!(stages::STAGES[2].enemy_pool.iter().any(|&(id, _)| id == 41));
        for stage in &stages::STAGES {
            assert_eq!(stage.enemy_pool.iter().map(|&(_, w)| w as u16).sum::<u16>(), 100);
        }
    }

    #[test]
    fn lane13_odd_bodies_live_in_their_stages_only() {
        // id -> stages that may roll it (2026-12-07 odd-monster spec).
        let homes: [(u8, &[usize]); 6] = [
            (45, &[2]), (46, &[3]), (47, &[5]), (48, &[7]), (49, &[6]), (50, &[8]),
        ];
        for (id, want) in homes {
            for (s, stage) in stages::STAGES.iter().enumerate() {
                let has = stage.enemy_pool.iter().any(|&(e, w)| e == id && w > 0);
                assert_eq!(has, want.contains(&s), "enemy {id} in stage {s}");
            }
        }
        // Two odd bodies that share an OBJ slot must never share a stage.
        for stage in &stages::STAGES {
            let n = stage.enemy_pool.iter().filter(|&&(e, _)| (45..=50).contains(&e)).count();
            assert!(n <= 1, "stage {} rolls {} slot-A odd bodies", stage.id, n);
        }
    }

    #[test]
    fn void_sanctum_authors_void_halo_without_weight_inflation() {
        let void_sanctum = &stages::STAGES[8];
        assert!(void_sanctum.enemy_pool.iter().any(|&(id, w)| id == 31 && w == 8));
        // Ten authored bands plus the lane-13 odd band (Rune Weaver).
        assert_eq!(void_sanctum.enemy_pool.len(), 11);
        assert_eq!(void_sanctum.enemy_pool.iter().map(|&(_, w)| w as u16).sum::<u16>(), 100);
        assert_eq!(enemies::VOID_HALO.ai_script,
            quintra_content::AiScriptId::Spinner { radius: 52, fire_rate: 150 });
    }

    #[test]
    fn verdant_hollow_authors_vine_coil_without_weight_inflation() {
        let verdant = &stages::STAGES[1];
        assert!(verdant.enemy_pool.iter().any(|&(id, w)| id == 29 && w == 8));
        assert_eq!(verdant.enemy_pool.iter().map(|&(_, w)| w as u16).sum::<u16>(), 100);
        assert_eq!(enemies::VINE_COIL.ai_script,
            quintra_content::AiScriptId::Spinner { radius: 32, fire_rate: 124 });
    }

    #[test]
    fn shadow_keep_adds_bramble_sprite_without_weight_inflation() {
        let keep = &stages::STAGES[5];
        assert!(keep.enemy_pool.iter().any(|&(id, w)| id == 27 && w == 5));
        assert_eq!(keep.enemy_pool.iter().map(|&(_, w)| w as u16).sum::<u16>(), 100);
        assert_eq!(enemies::BRAMBLE_SPRITE.ai_script,
            quintra_content::AiScriptId::Spinner { radius: 44, fire_rate: 132 });
    }

    #[test]
    fn toxic_mire_authors_mine_and_pounce_without_weight_inflation() {
        let mire = &stages::STAGES[4];
        assert!(mire.enemy_pool.iter().any(|&(id, _)| id == 17));
        assert!(mire.enemy_pool.iter().any(|&(id, _)| id == 26));
        assert_eq!(mire.enemy_pool.iter().map(|&(_, w)| w as u16).sum::<u16>(), 100);
        assert_eq!(enemies::MIRE_SPORE.ai_script,
            quintra_content::AiScriptId::SporeMine { trigger_radius: 40, fuse_ticks: 36 });
        assert_eq!(enemies::BOG_TOAD.ai_script,
            quintra_content::AiScriptId::Charger { telegraph_ticks: 28, charge_speed: 120 });
    }

    #[test]
    fn golden_temple_authors_the_echo_guard_without_weight_inflation() {
        let temple = &stages::STAGES[6];
        assert!(temple.enemy_pool.iter().any(|&(id, _)| id == 18));
        assert_eq!(temple.enemy_pool.iter().map(|&(_, w)| w as u16).sum::<u16>(), 100);
        assert_eq!(enemies::ECHO_GUARD.ai_script,
            quintra_content::AiScriptId::CounterGuard { guard_cooldown: 100, rush_ticks: 24 });
    }

    #[test]
    fn late_stages_author_the_dread_bell_without_weight_inflation() {
        for stage in [&stages::STAGES[6], &stages::STAGES[7], &stages::STAGES[8]] {
            assert!(stage.enemy_pool.iter().any(|&(id, _)| id == 20));
            assert_eq!(stage.enemy_pool.iter().map(|&(_, w)| w as u16).sum::<u16>(), 100);
        }
        assert_eq!(enemies::DREAD_BELL.ai_script,
            quintra_content::AiScriptId::Shooter {
                fire_rate: 108,
                projectile: quintra_content::ProjectileKind::Bullet,
                pattern: quintra_content::ShotPattern::Ring(8),
            });
    }

    #[test]
    fn rift_warden_adds_late_fan_pressure_without_weight_inflation() {
        for stage in [&stages::STAGES[6], &stages::STAGES[7], &stages::STAGES[8]] {
            assert!(stage.enemy_pool.iter().any(|&(id, _)| id == 21));
            assert_eq!(stage.enemy_pool.iter().map(|&(_, w)| w as u16).sum::<u16>(), 100);
        }
        assert_eq!(enemies::RIFT_WARDEN.ai_script,
            quintra_content::AiScriptId::Shooter {
                fire_rate: 92,
                projectile: quintra_content::ProjectileKind::Bullet,
                pattern: quintra_content::ShotPattern::Fan(5),
            });
    }

    #[test]
    fn shadow_and_void_author_the_rune_lantern_without_weight_inflation() {
        for stage in [&stages::STAGES[5], &stages::STAGES[8]] {
            assert!(stage.enemy_pool.iter().any(|&(id, _)| id == 19));
            assert_eq!(stage.enemy_pool.iter().map(|&(_, w)| w as u16).sum::<u16>(), 100);
        }
        assert_eq!(enemies::RUNE_LANTERN.ai_script,
            quintra_content::AiScriptId::Shooter {
                fire_rate: 84,
                projectile: quintra_content::ProjectileKind::Bullet,
                pattern: quintra_content::ShotPattern::Ring(4),
            });
    }

    #[test]
    fn shadow_keep_adds_prism_skitter_without_weight_inflation() {
        let stage = &stages::STAGES[5];
        assert!(stage.enemy_pool.iter().any(|&(id, w)| id == 22 && w == 10));
        assert_eq!(stage.enemy_pool.iter().map(|&(_, w)| w as u16).sum::<u16>(), 100);
        assert_eq!(enemies::PRISM_SKITTER.ai_script,
            quintra_content::AiScriptId::Spinner { radius: 40, fire_rate: 84 });
    }

    #[test]
    fn bloodmoon_keeps_dusk_midge_without_weight_inflation() {
        let stage = &stages::STAGES[7];
        assert!(stage.enemy_pool.iter().any(|&(id, w)| id == 23 && w == 7));
        assert_eq!(stage.enemy_pool.iter().map(|&(_, w)| w as u16).sum::<u16>(), 100);
        assert_eq!(enemies::DUSK_MIDGE.ai_script,
            quintra_content::AiScriptId::Shooter {
                fire_rate: 96,
                projectile: quintra_content::ProjectileKind::Bullet,
                pattern: quintra_content::ShotPattern::Fan(3),
            });
    }

    #[test]
    fn golden_temple_adds_sunwheel_without_weight_inflation() {
        let stage = &stages::STAGES[6];
        assert!(stage.enemy_pool.iter().any(|&(id, w)| id == 24 && w == 10));
        assert_eq!(stage.enemy_pool.iter().map(|&(_, w)| w as u16).sum::<u16>(), 100);
        assert_eq!(enemies::SUNWHEEL.ai_script,
            quintra_content::AiScriptId::Spinner { radius: 36, fire_rate: 112 });
    }

    #[test]
    fn frost_vault_authors_the_stationary_sentry_without_weight_inflation() {
        let stage = &stages::STAGES[3];
        assert!(stage.enemy_pool.iter().any(|&(id, _)| id == 10));
        assert_eq!(stage.enemy_pool.iter().map(|&(_, w)| w as u16).sum::<u16>(), 100);
        assert_eq!(enemies::SENTRY.ai_script,
            quintra_content::AiScriptId::Turret { rotation: 1, fire_rate: 70 });
    }

    #[test]
    fn every_non_boss_enemy_is_reachable_from_a_procedural_stage_pool() {
        let r = registry();
        let pooled = |id| stages::STAGES.iter()
            .any(|stage| stage.enemy_pool.iter().any(|&(enemy, _)| enemy == id));
        for enemy in &r.enemies {
            let id = enemy.id.raw();
            // The Hue Mimic joins no pool: src/game/hue_mimic.c turns one
            // pooled body into it in about 1 room in 4 of stages 5-9
            // (scripts/test_hue_mimic.py checks the placement).
            if id != ids::ENEMY_STONE_SENTINEL.raw()
                && id != ids::ENEMY_STAGE_REAPER.raw()
                && id != ids::ENEMY_HUE_MIMIC.raw()
            {
                assert!(pooled(id), "enemy {} ({}) is unreachable from every stage pool",
                    id, enemy.name);
            }
        }
        assert!(!pooled(ids::ENEMY_STAGE_REAPER.raw()),
            "the fixed once-per-stage Reaper leaked into a random pool");
    }
}

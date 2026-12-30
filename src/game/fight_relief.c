#pragma bank 71   /* #1997: bank 42 filled up (it had 34 before, #1593); pinned */
#include "game/fight_relief.h"
#include "game/boss_pace.h"
#include "game/enemy_ai.h"
#include "game/player.h"
#include "game/run_state.h"
#include "game/boss_rush.h"
#include "game/hexa_boss.h"
#include "game/sram.h"
#include "content.h"
#include "audio/sfx.h"
#include "render/hud.h"

u8 fight_soak_quiet;
static u8 block_sfx_at;

void fight_block_sfx(void) BANKED {
    u8 now = (u8)sys_time;
    if ((u8)(now - block_sfx_at) < FIGHT_BLOCK_SFX_GAP) return;
    block_sfx_at = now;
    sfx_play(SFX_BLOCK);
}

u8 fight_hurt_feedback(u8 taken, u8 hurt_sfx) BANKED {
    if (taken) {
        fight_soak_quiet = 0;
        hud_redraw_hp();
        sfx_play(hurt_sfx);
        return 1;
    }
    fight_soak_quiet = player.iframes;
    fight_block_sfx();
    return 0;
}

// Stop was the top status killer: the frozen hero was hit as it thawed.
// Normal and Easy both get the grace; it never shortens existing i-frames.
void fight_stop_thaw(void) BANKED {
    if (player.iframes < STOP_END_IFRAMES) {
        player.iframes = STOP_END_IFRAMES;
    }
}

// Normal's first three Colossus fights cost this percent of their raw hits
// (#661: the average-tier pilot could not survive them long enough to win).
// #1038: Easy takes the same share of its one-half-heart hit. Easy skipped
// the cut, so once #951/#957 took Normal's stage-2 hit to 27% (16% for
// Picsean) a flat half-heart made Easy's Verdant Colossus deadlier than
// Normal's: average-tier Corvin and Picsean died in 32 and 36 of 48. Now an
// Easy hit never costs more than the Normal one. Ember covers every Cinder
// phase: projectiles, body, Kilnbacks and floor brands alike. Damage comes
// in whole half-hearts, so the cut is carried as a remainder.
// #202: one slot per stage; 100 leaves that Colossus's hits unchanged.
// #951: the stage-2 Colossus keeps 27 (at 50 it killed 73% of seeded
// average-tier fights; 25 gave 39%, 30 gave 53%).
// #943: the stage-7 Sun Golem keeps 80 (at 100 it killed 70% of seeded
// average-tier fights for every hero; the other Colossi median 45%).
// #1079/#1080 (grokbot: each boss alone, at most ~40% average-tier deaths on
// Normal, 48 seeds): stage 6 keeps 42 (was 50: Wolfkin/Sauran/Corvin/
// Picsean/Vespine died 12/27/13/27/36; now 4/19/6/11/9) and stage 7 keeps
// 68 (was 80: 11/16/23/40/20; now 3/15/11/12/15), with the per-hero entries
// in fight_colossus_soak. A boss share alone flattened the strong heroes
// before the outlier came down (stage 6 at 40: Vespine 25, Wolfkin 1).
// #1354 (after #1311's slower stats and #1276's lower max HP): stage 5's
// Mire Heart keeps 40 (was 50). It had become the curve's spike: 88.8% of
// average-tier fights lost (balance_arena, 16 seeds a hero) against 61.2%
// at stage 4 and 63.8% / 66.2% at stages 6 and 8, and the QA sweep pilot
// died in 10 of 10. At 40: 61.2%, level with stage 4, QA 7 of 10. Stage 6
// stays 42: it sits between its neighbours, and 30 took it to 33.8%,
// under stage 5.
// #1369: the stage-7 Sun Golem costs 120% of its raw hits on Normal (was
// 68), with its full HP (procgen.c): 1.2% -> 55.0% average-tier deaths,
// level with stage 6. 130 gave 57.5% and added only Corvin and Vespine
// deaths; Wolfkin's frontal guard wins it at any share. A share over 100
// is an extra cost, carried like the cut. Easy and Boss Rush keep 68.
#define EASY_SUN_GOLEM_PCT 68
// #1642: Boss Rush fight 1 (stage-1 Harkstone) takes its own share. At the
// campaign's 17 (#1445) a 1-damage Harkstone hit is soaked to 0 five times
// in six, yet still flashes, sounds and grants i-frames: a playtester took
// "tons of damage" and lost half a heart. The campaign fight keeps 17.
// Swept with HK_BREATH_EVERY_RUSH (balance_rush.py fight 1, average tier,
// 5 heroes x 8 seeds, --seed-base 1): at 25 with the stone open one
// landing in 3, 31 clears / 6 deaths / 3 timeouts and 3.3 HP lost a
// minute; main's 17 at one in 7 gave 7 / 3 / 30 and 2.2. 33 gave 11
// deaths, 50 gave 27, 100 37. On fresh seeds (--seed-base 101) 25 cost
// more: 28 / 11 / 1 and 3.4 (17 at one in 7: 10 / 2 / 28 and 2.1), so
// fight 1 of a one-life rush now loses about one average run in four.
#ifndef RUSH_HARKSTONE_PCT
#define RUSH_HARKSTONE_PCT 25
#endif
#define COLOSSUS_HIT_STAGES 9
#define PICSEAN_FROST_PCT 85
#define VESPINE_KEEP_PCT 80
#define PICSEAN_SUN_PCT 70
#define CORVIN_SUN_PCT 85
// #1823: Normal's Sun Golem has its own rows (stage SUN_NORMAL); Easy and Boss
// Rush keep the ones above. With a pilot that has a human reaction time, once
// his slam could be dodged on sight, Sauran won 51 of 56 fights and Wolfkin 2,
// and Picsean's old cut (PICSEAN_SUN_PCT) was a gift: there is none here.
#define SUN_NORMAL 9
#define SAURAN_SUN_NORMAL_PCT 150
#define WOLFKIN_SUN_NORMAL_PCT 60
// Normal's Blood Hydra too (stage HYDRA_NORMAL). At the plain share the average
// tier's Wolfkin lived 94% as long as a kill takes and won 15 of 24; Sauran,
// 83%, 4 of 24; Picsean 70%, Vespine 64% and Corvin 61%, 2 of 72 together.
// These bring the three up to about Sauran's. Bites are not cut (boss_touch.c).
#define HYDRA_NORMAL 10
#define WOLFKIN_HYDRA_PCT 40
#define SAURAN_HYDRA_PCT 50
#define CORVIN_HYDRA_PCT 32
#define PICSEAN_HYDRA_PCT 34
#define VESPINE_HYDRA_PCT 35
// #1872: and so does The Unnamer. Sauran's 3/4 (#1260, below) is from a fight of
// half a minute and a weaker pilot: with it they won 13 of 16, Vespine 3.
#define UNNAMER_NORMAL 12
// #1910: 160 (was 133), since he gives himself less health back against Sauran
// (UB_PHASE_HP_SAURAN): at 133 they won 8 of 16 at average skill, 14 at skilled.
#define SAURAN_UNNAMER_PCT 160
#define VESPINE_UNNAMER_PCT 85
#ifndef HARKSTONE_PCT
#define HARKSTONE_PCT 19   // #1657: was 17 (spec §13)
#endif
// #1872: The Unnamer on Normal, in his full fight. Easy keeps his
// 100; Boss Rush has its own (#1910).
#ifndef UNNAMER_RUSH_PCT
#define UNNAMER_RUSH_PCT 70          // #1910
#endif
#ifndef UNNAMER_NORMAL_PCT
#define UNNAMER_NORMAL_PCT 53
#endif
static const u8 boss_shot_hurt[COLOSSUS_HIT_STAGES] = BOSS_SHOT_HURT;   // #1997
static const u8 colossus_hit_pct[COLOSSUS_HIT_STAGES] = {
    HARKSTONE_PCT, 27, 50,  32, 40, 42,  120, 100, 100 };   // #1445: Harkstone 17; #1480: Kiln 50; Wyrm 32 (15 before it opened after every bite); #1575: Bogheart 40
// #1480: Sauran's guard and Tail Spike won 8 of 10 average-tier Kiln King
// fights at the 50 share (Wolfkin 0, Corvin 1, Picsean 3, Vespine 1); it
// takes the whole hit there.
#define SAURAN_KILN_PCT 150
// #1480: at 158 HP Vespine brought the kiln under half in 6 of 20 fights
// (Corvin 15, Picsean 14); she keeps 75% of her 3/4 share there.
#define VESPINE_KILN_PCT 75
#define CORVIN_CRYSTAL_PCT 80
#define CORVIN_FROST_PCT 45    // #1904: was 62. 8 half-hearts against 10 or 12: he won 3 of 32 at average
#define WOLFKIN_FROST_PCT 80   // #1904: 4 of 16 at average against 7 or 8; he deals a quarter less than the bows
#define VESPINE_FROST_PCT 60   // #1823: was 85. She deals the least here, so the longer fight cost her most
// #1575: Bogheart's per-hero shares of its 40 (balance_arena, 8 seeds a
// hero and tier, with the drain cap and the pilots' pool/spore dodges).
// Before any cut Wolfkin and Sauran won 7 and 8 of 8 while the ranged three
// won 1 of 24; once the drains were capped the spread turned over (Corvin 11
// and Picsean 8 of 16, Wolfkin 1 and Vespine 0: dead in Act IV to the spore
// rows at the valve). The cuts are steep: a 60/130 swap flipped Wolfkin and
// Vespine to 9 and 12 of 16. Sauran pays 140%, Corvin 115% (Picsean at 115
// won 0 of 8 skilled: it takes the share plain), Wolfkin and Vespine keep
// 60%. Average tier 3 of 40, every hero winning skilled.
#define SAURAN_MIRE_PCT 140
#define WOLFKIN_BOG_PCT 60
#define VESPINE_BOG_PCT 60
#define CORVIN_BOG_PCT 115
// #1823: Normal's Bogheart has its own rows (stage BOG_NORMAL); Easy and Boss
// Rush keep the ones above.
#define BOG_NORMAL 11
#define WOLFKIN_BOG_NORMAL_PCT 66
#define SAURAN_BOG_NORMAL_PCT 130
#define CORVIN_BOG_NORMAL_PCT 88
#define PICSEAN_BOG_NORMAL_PCT 130
#define VESPINE_BOG_NORMAL_PCT 62
// { stage, class_id, percent of the share }: the per-hero Colossus cuts.
// #1445: Harkstone at 17 (one winning average-tier attempt lasts minutes):
// Sauran's ten hearts won 4 of 10 against 1 of 40 for the rest (balance_arena,
// 10 seeds); it pays 130% of the share there (115: 5 of 12; 130: 0 of 10).
#define SAURAN_HARK_PCT 130
// Wolfkin has to stand at the stone: 0 of 24 average-tier wins on main, and
// still 0 at 180 HP. At 70% it wins like the rest (spec, same section).
#define WOLFKIN_HARK_PCT 70
#if SUN_NORMAL == HYDRA_NORMAL || BOG_NORMAL == SUN_NORMAL || BOG_NORMAL == HYDRA_NORMAL \
    || UNNAMER_NORMAL == SUN_NORMAL || UNNAMER_NORMAL == HYDRA_NORMAL || UNNAMER_NORMAL == BOG_NORMAL
#error "two fights share a row number for Normal"
#endif
#define HERO_STAGE_CUTS (sizeof(hero_stage_cut) / 3u)
static const u8 hero_stage_cut[][3] = {
    { 2, 1, SAURAN_KILN_PCT },      // #1480
    { 2, 4, VESPINE_KILN_PCT },     // #1480
    { 0, 2, CORVIN_CRYSTAL_PCT },   // #1095
    { 0, 1, SAURAN_HARK_PCT },      // #1445
    { 0, 0, WOLFKIN_HARK_PCT },
    { 3, 0, WOLFKIN_FROST_PCT },    // #1904
    { 3, 3, PICSEAN_FROST_PCT },    // #1030
    { 3, 2, CORVIN_FROST_PCT },     // #1095
    { 3, 4, VESPINE_FROST_PCT },    // #1095
    { 4, 1, SAURAN_MIRE_PCT },      // #1095, #1575
    { 4, 0, WOLFKIN_BOG_PCT },      // #1575
    { 4, 4, VESPINE_BOG_PCT },      // #1575
    { 4, 2, CORVIN_BOG_PCT },       // #1575
    { 5, 4, VESPINE_KEEP_PCT },     // #1079
    { 6, 3, PICSEAN_SUN_PCT },      // #1080
    { 6, 2, CORVIN_SUN_PCT },       // #1080
    { SUN_NORMAL, 0, WOLFKIN_SUN_NORMAL_PCT },   // #1823
    { SUN_NORMAL, 1, SAURAN_SUN_NORMAL_PCT },
    { SUN_NORMAL, 2, CORVIN_SUN_PCT },
    { HYDRA_NORMAL, 0, WOLFKIN_HYDRA_PCT },      // #1823
    { HYDRA_NORMAL, 1, SAURAN_HYDRA_PCT },
    { HYDRA_NORMAL, 2, CORVIN_HYDRA_PCT },
    { HYDRA_NORMAL, 3, PICSEAN_HYDRA_PCT },
    { HYDRA_NORMAL, 4, VESPINE_HYDRA_PCT },
    { BOG_NORMAL, 0, WOLFKIN_BOG_NORMAL_PCT },   // #1823
    { BOG_NORMAL, 1, SAURAN_BOG_NORMAL_PCT },
    { BOG_NORMAL, 2, CORVIN_BOG_NORMAL_PCT },
    { BOG_NORMAL, 3, PICSEAN_BOG_NORMAL_PCT },
    { BOG_NORMAL, 4, VESPINE_BOG_NORMAL_PCT },
    { UNNAMER_NORMAL, 1, SAURAN_UNNAMER_PCT },
    { UNNAMER_NORMAL, 4, VESPINE_UNNAMER_PCT },
};
// Not static: PyBoy mechanics tests write FIGHT_SOAK_OFF to drive the
// authored fight (authored_fight() in scripts/test_boss_identity.py). A real
// carry is always under 100.
u8 colossus_soak_carry;

// #1545: the post-win descent's Colossi (bosses_beaten >= 9, outside Boss
// Rush and Hexa Dragmar's sanctum) cost content's descent_hit_pct of their
// raw hits (stage_boss_descent_hit_pct, one slot per silhouette =
// bosses_beaten % 9), on every difficulty. The descent hits at its full
// damage tier, so with #1523's HP the first lap's fights were over in 10-90
// s. Tuned with descent_boss_hp and, for silhouettes 3-7 whose u8 HP fell in
// a minute, descent_dealt_pct (combat_shot_hit.c): balance_arena, stage-9
// kits, 5 heroes x 2 seeds a Colossus, median average-tier wins of 2-3.5 min
// at 3-6 in 10. The registry test and test_descent_colossus_hit.py pin it.

// The share with its carried remainder, so 1-damage hits are cut too.
static u8 soak(u16 v, u8 taken) {
    v = (u16)((u16)taken * v + colossus_soak_carry);
    colossus_soak_carry = (u8)(v % 100);
    return (u8)(v / 100);
}

u8 fight_colossus_soak(u8 taken) BANKED {
    u16 v;
    u8 stage = run_state.bosses_beaten;
    if (colossus_soak_carry == FIGHT_SOAK_OFF || !run_state_is_boss_room())
        return taken;
    if (stage >= COLOSSUS_HIT_STAGES) {
        if (rush_active || hexa_boss_active) return taken;
        return soak(stage_boss_descent_hit_pct[(u8)(stage % N_STAGES)], taken);
    }
    v = colossus_hit_pct[stage];
    if (stage == 6 && (RUN_IS_EASY() || rush_active))   // #1369
        v = EASY_SUN_GOLEM_PCT;
    if (stage == 8 && !RUN_IS_EASY())
        v = rush_active ? UNNAMER_RUSH_PCT : UNNAMER_NORMAL_PCT;   // #1872, #1910
    if (stage == 0 && rush_active)                       // #1642
        v = RUSH_HARKSTONE_PCT;
    // #815: Corvin's three hearts (#214) stretch to four in a Colossus fight;
    // rooms keep the glass cannon's price. #936: Vespine too, whose stinger
    // must close to a Colossus that her room relief (fight_body_share) skips.
    // #1260: Sauran too at the Void Lord (stage 9) only: its Tail Spike lane
    // holds it beside the 36 px body: 3 of 8 Normal deaths against the
    // pack's 0-1, 17 touches at 2.59 HP (#1253, after the pilot fix #1258).
    if (player.class_id == 2 || player.class_id == 4
        || (player.class_id == 1 && stage == 8)) v = (u16)((v * 3u) >> 2);
    // #957: Corvin and Picsean lose the stage-2 serpent's damage race (43 and
    // 45 of 48 seeded fights at 27); there they keep 67% and 60% of it.
    if (stage == 1 && (player.class_id == 2 || player.class_id == 3))
        v = (u16)((v * (player.class_id == 2 ? 67u : 60u)) / 100u);
    // #1030: Picsean is the stage-4 (Frost) outlier: 34 of 48 average-tier
    // fights lost at 60, against Corvin 20 and Vespine 26 (hero_stage_cut).
    // #1049: and the stage-5 (Mire Heart) outlier on Normal: 41 of 48
    // average-tier fights lost at 50, against Wolfkin 14, Sauran 28, Corvin 14
    // and Vespine 23. At 80% of the share: 18 (70%: 11, 85%: 19; the cliff is
    // past 85). Easy keeps the plain share: no Easy Picsean died there.
    // (#1575: the Mire Heart's Picsean cut, PICSEAN_MIRE_PCT, went with it:
    // Picsean won 4 of 4 average-tier Bogheart fights at the plain share.)
    // #1079: Vespine at the stage-6 (Shadow Keep) Colossus keeps 80% of her
    // 3/4 share; #1080: at the stage-7 Sun Golem Picsean keeps 70% and
    // Corvin 85% of his 3/4 (hero_stage_cut). Easy takes the same shares of
    // its half-heart.
    // #1095 (main 1ed2d85b, average tier, Normal, 48 seeds): Corvin at the
    // stage-1 Colossus (31 deaths), Corvin and Vespine at Frost (22, 28) and
    // Sauran at the Mire Heart (23) were still over the ~40% bar. These and
    // the single-hero cuts above share one table: each (stage, class) pair
    // appears once, so the order is the old one.
    {
        u8 i;
        // The fights with rows of their own on Normal: 6 -> 9, 7 -> 10
        // (9 and up left above).
        if (!RUN_IS_EASY() && !rush_active) {
            if (stage == 4) stage = BOG_NORMAL;
            else if (stage == 8) stage = UNNAMER_NORMAL;
            else if (stage >= 6) stage += 3;
        }
        for (i = 0; i < HERO_STAGE_CUTS; ++i)
            if (hero_stage_cut[i][0] == stage
                && hero_stage_cut[i][1] == player.class_id) {
                v = (u16)((v * hero_stage_cut[i][2]) / 100u);
                break;
            }
    }
    // #1997. Not `stage`: the table above renumbers it.
    if (!RUN_IS_EASY()) v = (u16)((v * boss_shot_hurt[run_state.bosses_beaten]) >> 2);
    return soak(v, taken);
}

// #710: Vespine 25 (was 50): with 8 HP and 75% shots she still died in 48%
// of stage-3 Normal rooms, mostly to Fold Star contact; 25 brings her to 40%.
static const u8 body_hit_pct[5] = { 100, 50, 100, 100, 25 };
// grokbot call on #710: Vespine also takes a share of enemy shots: 50
// (#906; was 75), once shots were her top killer in stages 1 and 3.
static const u8 shot_hit_pct[5] = { 100, 100, 100, 100, 50 };
#define WOLFKIN_VERDANT_WARDEN_PCT 70
// #1300 (grokbot call): Hexa Dragmar is outside the Colossus table, and a
// run reaches the sanctum from the Void Lord's room, so it still counts as the
// boss room and no share runs there: every hero pays the whole hit. Sauran won
// 9 of 24 average-tier Hexa fights on Normal (main c2195bb67) against about
// 1 in 10 for the rest. In the sanctum she pays this percent of every hit,
// shots and bodies, on this share's carry. 48 seeds, average / bot tier wins:
// 130 8/24 / 11/24 (24 seeds), 160 6/48 / 25/48, 180 5/48 / 23/48, the
// others' 10% / 17-83%. Easy, Boss Rush's Hexa (#840) and the other heroes
// are unchanged.
#define SAURAN_HEXA_PCT 180
// No WRAM of its own (the stack floor has no byte to spare): it shares
// colossus_soak_carry. The two never touch the same hit, since this skips
// boss rooms, where the soak runs; Sauran's Hexa share runs in the sanctum,
// where the soak stands aside (#1545 skips Hexa).

u8 fight_body_share(u8 idx, u8 taken) BANKED {
    entity_t *e = &entities[idx];
    u16 v;
    u8 pct;
    // Ahead of the boss-room test: the sanctum is one on a run and not on a
    // fixture, and Sauran pays the same there either way.
    if (hexa_boss_active && player.class_id == 1 && !RUN_IS_EASY()
        && !rush_active && colossus_soak_carry != FIGHT_SOAK_OFF) {
        pct = SAURAN_HEXA_PCT;
        goto share;
    }
    if (RUN_IS_EASY() || run_state.world_mode
        || player.class_id >= 5 || colossus_soak_carry == FIGHT_SOAK_OFF
        || run_state_is_boss_room()) return taken;
    // #1095: Wolfkin in the stage-2 (Verdant) mini-boss rooms keeps this
    // share of every hit, the giant Warden's body included. Average tier,
    // Normal, 48 seeds on main 1ed2d85b: Warden 24 and deep Warden 27
    // deaths; his other mini-boss rooms, stages 1-7, were 15 or fewer.
    if (player.class_id == 0 && run_state.bosses_beaten == 1
        && run_state_is_miniboss()) pct = WOLFKIN_VERDANT_WARDEN_PCT;
    else if (e->type == ENT_PROJECTILE) pct = shot_hit_pct[player.class_id];
    else if (e->type == ENT_ENEMY
             && !(e->ai_data[0] == ENEMY_STONE_SENTINEL && e->ai_data[3]))
        pct = body_hit_pct[player.class_id];
    else return taken;
    // Rounds up: the byte holds 99 minus the remainder, so a fresh carry of
    // 0 always lands the hit: one-damage shots at 75% go hit, hit, hit,
    // absorbed, and the first touch after the reset is never free.
share:
    v = (u16)((u16)taken * pct + (u8)(99u - colossus_soak_carry));
    colossus_soak_carry = (u8)(99u - (u8)(v % 100));
    return (u8)(v / 100);
}

void fight_contact_recover(u8 idx) BANKED {
    entity_t *e = &entities[idx];
    i8 kx, ky;
    u8 n;
    if (e->type != ENT_ENEMY || e->ai_data[0] != ENEMY_FOLD_STAR) return;
    if (player.iframes < FOLD_STAR_CONTACT_IFRAMES)
        player.iframes = FOLD_STAR_CONTACT_IFRAMES;
    kx = (e->x > player.x) ? 1 : (e->x < player.x) ? -1 : 0;
    ky = (e->y > player.y) ? 1 : (e->y < player.y) ? -1 : 0;
    for (n = 0; n < 8; ++n) enemy_try_step(e, kx, ky);
}

u8 fight_gameover_record(void) BANKED {
    // The death beat never leaves the room, so the boss-room test still says
    // where the hero fell; it is false once the Colossus is beaten. Every
    // room entry writes the suspend save and nothing saves mid-fight, so the
    // kept save is the arena door (Normal and Easy).
    // Hexa Dragmar's sanctum is the same kind of fight (#1300): its entry
    // writes the suspend save with RUN_HEXA_SANCTUM_BIT set, and room_enter
    // rebuilds the sanctum from exactly this condition, so CONTINUE retries
    // the fight instead of the whole run ending with it.
    if (run_state_is_boss_room()
        || ((run_state.dungeon_puzzles & RUN_HEXA_SANCTUM_BIT)
            && run_state.bosses_beaten == BOSSES_TO_WIN))
        return FIGHT_CHECKPOINT;
    sram_clear_run();   // run over -> suspend save dies with it
    return sram_meta_record(run_state.score, 0, run_state.run_timer);
}

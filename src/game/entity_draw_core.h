// Shared entity OAM allocator body.
//
// The includer supplies ENTITY_DRAW_SX(e), ENTITY_DRAW_SY(e), and
// enemy_is_big16(e), plus locals `u8 i` and `u8 oam = 4`. This deliberately
// lives as one source fragment so the zero-cost one-screen renderer and the
// banked two-axis world renderer cannot drift apart.
entity_anim_counter++;
// The 48x32 Cinder Rex owns the OAM tail (16..39) so a crowded scanline drops
// a boss edge, never a shot. Every generic writer respects this cap.
// entity_oam_top is 40, or 34 while a pendulum blade (#1375) owns 34..39.
entity_oam_cap = cinder_pack_active ? cinder_oam_limit : entity_oam_top;
// #1990: keep back the cells last pass's on-screen enemies took; each one
// gives its share back when the walk reaches it (entity_draw_cells.h).
entity_shot_cap = entity_oam_cap > entity_enemy_cells
    ? (u8)(entity_oam_cap - entity_enemy_cells) : 0;
entity_enemy_cells = 0;
// Two-frame enemy animation replaces the old whole-sprite X flip: on each
// 16-frame beat the present enemy types stream their frame into OBJ VRAM.
// Rooms with no hostiles (shops, towns) and the Hexa sanctum, which runs on a
// measured frame budget, skip the call entirely.
if (!(entity_anim_counter & 15) && entity_enemy_count && !hexa_boss_active)
    enemy_anim_tick();
oam_cap_gen_lo = 0;   // #1991: golem_cells_first may set it, with the bar drawn
if (large_boss_index != 255) oam = large_boss_draw(oam);
/* Hexa's cues and markers own OAM 4..9 (hexa_boss.h), her death beat's debris
   4..23. They are written after this pass, so a projectile hide cannot punch
   a hole. */
if (hexa_boss_active && oam < HEXA_OAM_END) oam = hexa_fall_t ? HEXA_FALL_OAM_END : HEXA_OAM_END;
// The (mini)boss HP overlay (#314) takes the first generic cells, so a
// crowded frame rotates bullets, never the bar.
// oam_cap (#1145): OBJs this pass writes from here may flicker on a crowded
// line, except a Colossus body (the boss range below). The art before this
// cell (large boss, Hexa limbs, the bar) and the hero are never hidden. The
// Sun Golem's fists are not such art: golem_cells_first drew the bar ahead
// of them and set the range's start (#1991).
if (!oam_cap_gen_lo) {
    if (boss_bar_on) oam = boss_bar_draw(oam);
    oam_cap_gen_lo = oam;
}
oam_cap_boss_hi = 0;
// #1294: a Blind hero sees about half the enemies only when they wink back
// in. They are taken off screen for this pass alone, so both the C body and
// the SM83 run scan skip them like asleep bodies with no per-enemy test;
// blind_hide_end puts the flag back before anything else reads it.
if (player_status_kind == QSTATUS_BLIND) blind_hide_begin();
#ifdef ENTITY_DRAW_RUN
edr_rot = (u8)(entity_anim_counter >> 1);
#endif
for (i = 0; i < MAX_ENTITIES; ++i) {
    // Locals first (#553): the run-scan prologue below is statements.
    u8 slot;
    entity_t *e;
    u8 sx, sy, pal, flash, big;
#ifdef ENTITY_DRAW_RUN
    // Plain sprites are placed by the register-only scan; it stops at the
    // next slot that needs this general body (game/entity_draw_run.c).
    edr_i = i; edr_oam = oam;
    entity_draw_run();
    oam = edr_oam; i = edr_i;
    if (i >= MAX_ENTITIES) break;
#endif
    // Rotate the 32 logical slots through the 36 non-player OAM entries.
    // When a crowded scanline or several 16x16 bodies exceed hardware OAM,
    // every entity receives display priority on following frames instead of
    // later-spawned bullets/enemies becoming permanently invisible.
    // A pointer step here was measured slower than this multiply on the
    // inactive-slot scan, so the index stays.
    slot = (u8)((i + (entity_anim_counter >> 1))
        & (MAX_ENTITIES - 1));
    e = &entities[slot];
    if (!(e->flags & EF_ACTIVE)) continue;
    // The route-following Serpent owns fixed OAM 4..31 through its dedicated
    // renderer. Leaving its head in this generic pass would recreate the old
    // sprite-swapped Colossus and overwrite the articulated body.
    if (serpent_tail_active && slot == serpent_head_index) continue;
    // The Ember boss likewise owns five 16x16 pack bodies or one 48x32 Rex.
    // Its logical entity remains the current armor/vent collision anchor but
    // must never leak the legacy generic 32x32 picture into the formation.
    if (cinder_pack_active && slot == cinder_boss_index) continue;
    // EF_ON_SCREEN is authoritative in compact rooms, streaming fields, and
    // Shade limbo alike. Every enemy spawns with it; only camera streaming or
    // an authored vanish phase clears it.
    if (e->type == ENT_ENEMY && !(e->flags & EF_ON_SCREEN)) continue;
    sx = ENTITY_DRAW_SX(e);
    sy = ENTITY_DRAW_SY(e);
    pal = e->palette;
    if (e->type == ENT_PROJECTILE && ((e->flags & EF_BOSS_PROJECTILE)
        || e->ai_data[6] >= PROJ_AUX_HOOKSHOT)) {
        oam = boss_projectile_draw(e, oam, sx, sy);
        continue;
    }
    if (e->type == ENT_ENEMY && enemy_status_kind[slot] != QSTATUS_NONE
        && (entity_anim_counter & 0x08))
        pal = status_enemy_palette_prop(slot);
    flash = (e->type == ENT_ENEMY && e->ai_data[7]) ? 1 : 0;

    // Return champions use a 24x24 cloak around their 14x14 collision body.
    if (e->type == ENT_ENEMY
        && ((e->ai_data[0] == ENEMY_STONE_SENTINEL && e->ai_data[3])
            || (room_return_echo_kind >= 4 && slot == room_encounter_target))) {
        u8 side, tile;
        if (slot == large_boss_index) continue;
        if (hexa_boss_active && e->ai_data[2] == HEXA_STAGE) continue;
        side = e->ai_data[0] == ENEMY_STONE_SENTINEL ? 4 : 3;
        tile = side == 3 ? SPR_BOSS_BIG : e->sprite_tile;
        if (side == 3) { sx -= 4; sy -= 8; }
        if (flash) e->ai_data[7]--;
        enemy_cells(side == 3 ? 9 : 16);
        if (oam + (side == 3 ? 9 : 16) > entity_oam_cap) continue;
        oam_cap_boss_lo = oam;
        oam = colossus_oam_draw(oam, sx, sy, tile, pal, side, e,
            (u8)(flash && (e->ai_data[7] & 1)));
        oam_cap_boss_hi = oam;
        continue;
    }

    // 16x16 — civic resident, mini-boss, or bruiser; 2x2 tiles. Residents
    // grow around their old 8x8 feet-anchor, so authored town positions and
    // proximity dialogue remain stable while the silhouette doubles in size.
    if ((big = enemy_is_big16(e))) {
        u8 t = e->sprite_tile;
        u8 bx = sx, by = sy;
        // Lane-13 odd bodies read VRAM bank 1 whatever tint (alpha, elite,
        // status) last wrote their palette.
        if (e->type == ENT_ENEMY && e->ai_data[0] >= ENEMY_CINDER_HOPPER)
            pal |= 0x08;
        if (e->type == ENT_PICKUP) {
            bx = (u8)(bx - 4);
            by = (u8)(by - 8);
        } else if (big == 2) {
            // The 16x16 body grows around the old 8x8 one: same centre, the
            // 6x6 hitbox unchanged (#502).
            bx = (u8)(bx - 4);
            by = (u8)(by - 4);
        }
        if (e->type == ENT_ENEMY) enemy_cells(4);
        if (oam + 4 > entity_oam_cap) continue;
        if (e->type == ENT_ENEMY && e->ai_data[0] == ENEMY_FACET_RAM) {
            facet_ram_draw(e, oam, bx, by, pal);
            oam += 4;
            continue;
        }
        if (flash) e->ai_data[7]--;
        if (flash && (e->ai_data[7] & 1)) {
            // move_sprite(n, 0, 0) writes Y and X only.
            OAM_item_t *it = &shadow_OAM[oam];
            it[0].y = 0; it[0].x = 0;
            it[1].y = 0; it[1].x = 0;
            it[2].y = 0; it[2].x = 0;
            it[3].y = 0; it[3].x = 0;
        } else {
            OAM_item_t *it = &shadow_OAM[oam];
            u8 bx8 = (u8)(bx + 8);
            u8 by8 = (u8)(by + 8);
            it->y = by;  it->x = bx;  it->tile = t;           it->prop = pal; ++it;
            it->y = by;  it->x = bx8; it->tile = (u8)(t + 1); it->prop = pal; ++it;
            it->y = by8; it->x = bx;  it->tile = (u8)(t + 2); it->prop = pal; ++it;
            it->y = by8; it->x = bx8; it->tile = (u8)(t + 3); it->prop = pal;
        }
        oam += 4;
        continue;
    }

    // 8x8 — everything else (small enemies, projectiles, pickups, fx)
    if (e->type == ENT_ENEMY) enemy_cells(1);
    // #1990: a shot, effect or pickup yields to the bodies still to come.
    if (oam >= (e->type == ENT_ENEMY ? entity_oam_cap : entity_shot_cap)) continue;
    if (flash) {
        e->ai_data[7]--;
        if (e->ai_data[7] & 0x01) continue;
    }
    {
        OAM_item_t *it = &shadow_OAM[oam];
        u8 prop = pal;
        if (e->type == ENT_PROJECTILE) {
            if (e->ai_data[4] & PROJ_VIS_FLIP_X) prop |= S_FLIPX;
            if (e->ai_data[4] & PROJ_VIS_FLIP_Y) prop |= S_FLIPY;
        }
        it->y = sy;
        it->x = sx;
        it->tile = e->sprite_tile;
        it->prop = prop;
    }
    oam++;
    if (e->type == ENT_PICKUP && e->ai_data[0] == PICKUP_ROULETTE)
        oam = powerup_roulette_decorate(oam, sx, sy);
}
// Park only sprites that were occupied on the preceding frame. Room entry
// already clears slots 4..39, and active slots are overwritten above; hiding
// the entire unused tail every frame was 20-35 redundant OAM writes.
i = oam;
while (i < entity_oam_high) {
    move_sprite(i, 0, 0);
    i++;
}
entity_oam_high = oam;
if (player_status_kind == QSTATUS_BLIND) blind_hide_end();
if (hexa_boss_active) hexa_boss_draw(4);

#pragma bank 70   /* pinned: banks 1-63 are full or nearly so (#1899) */
// Warp Zones' plan (#1926). See warp_plan.h; the reference is warp.rs.
#include <gb/gb.h>
#include <string.h>

#include "core/types.h"
#include "game/law_lock.h"
#include "game/mission_graph.h"
#include "game/run_state.h"
#include "game/secret_merchant.h"
#include "game/spawn_reach.h"
#include "game/warp_plan.h"

// 0-based dungeons a rift ahead may be in: the first way, then the second.
static const u8 pairs[2][2] = { { 2, 3 }, { 4, 5 } };
#define LAST_TARGET      7       // no way ahead leads past stage 8
#define LEAP_IN_16       4       // three stages ahead, not two
#define BACK_FIRST_IN_16 4       // the way back is in the first pair, if it fits
// Provisional (Carmelo): one stage back; half the way; the rest: stage 1.
#define BACK_ONE_IN_16   8
#define BACK_HALF_IN_16  5
#define MIN_STEPS        3
#define FAR_STEPS        8
#define SALT             0x57415250UL    // "WARP"
#define SETS             84              // three of nine

warp_zone_t warp_zone;
u8 warp_zones_on = 1;

// One word a room, in the Law Lock generator's CAND and COMP scratch (spawn_reach.h):
// 30 words. Law Lock is done with it when survey() has its maze, and no Law
// Lock call comes between a survey and the picks that read it. This file runs
// only where the generator itself may. A room's nine facts are in bits 0..10,
// its steps from the entrance in 11..14, and OPEN.
#define rooms ((u16 *)((u8 *)reach_queue + LL_SCRATCH_CAND))
#if LL_SCRATCH_COMP != LL_SCRATCH_CAND + LL_CELLS
#error "rooms[] is CAND and COMP in one piece"
#endif
#define STEP_SHIFT 11
#define STEP_UNSET 15u           // or 15 and more: every room can be reached
#define OPEN       0x8000u       // a room with no job, far enough in
#define STEPS(c)   ((u8)((u8)(rooms[c] >> 8) >> 3) & 15u)

// The facts a kind of hint speaks of. Doors and height take two bits.
static const u16 kind_mask[WARP_KINDS] = {
    0x0003, 0x000C, 0x0010, 0x0020, 0x0040, 0x0080, 0x0100, 0x0200, 0x0400
};
// All sets of three kinds, in counting order.
static const u8 hint_sets[SETS][3] = {
    { 0, 1, 2 }, { 0, 1, 3 }, { 0, 1, 4 }, { 0, 1, 5 }, { 0, 1, 6 }, { 0, 1, 7 },
    { 0, 1, 8 }, { 0, 2, 3 }, { 0, 2, 4 }, { 0, 2, 5 }, { 0, 2, 6 }, { 0, 2, 7 },
    { 0, 2, 8 }, { 0, 3, 4 }, { 0, 3, 5 }, { 0, 3, 6 }, { 0, 3, 7 }, { 0, 3, 8 },
    { 0, 4, 5 }, { 0, 4, 6 }, { 0, 4, 7 }, { 0, 4, 8 }, { 0, 5, 6 }, { 0, 5, 7 },
    { 0, 5, 8 }, { 0, 6, 7 }, { 0, 6, 8 }, { 0, 7, 8 }, { 1, 2, 3 }, { 1, 2, 4 },
    { 1, 2, 5 }, { 1, 2, 6 }, { 1, 2, 7 }, { 1, 2, 8 }, { 1, 3, 4 }, { 1, 3, 5 },
    { 1, 3, 6 }, { 1, 3, 7 }, { 1, 3, 8 }, { 1, 4, 5 }, { 1, 4, 6 }, { 1, 4, 7 },
    { 1, 4, 8 }, { 1, 5, 6 }, { 1, 5, 7 }, { 1, 5, 8 }, { 1, 6, 7 }, { 1, 6, 8 },
    { 1, 7, 8 }, { 2, 3, 4 }, { 2, 3, 5 }, { 2, 3, 6 }, { 2, 3, 7 }, { 2, 3, 8 },
    { 2, 4, 5 }, { 2, 4, 6 }, { 2, 4, 7 }, { 2, 4, 8 }, { 2, 5, 6 }, { 2, 5, 7 },
    { 2, 5, 8 }, { 2, 6, 7 }, { 2, 6, 8 }, { 2, 7, 8 }, { 3, 4, 5 }, { 3, 4, 6 },
    { 3, 4, 7 }, { 3, 4, 8 }, { 3, 5, 6 }, { 3, 5, 7 }, { 3, 5, 8 }, { 3, 6, 7 },
    { 3, 6, 8 }, { 3, 7, 8 }, { 4, 5, 6 }, { 4, 5, 7 }, { 4, 5, 8 }, { 4, 6, 7 },
    { 4, 6, 8 }, { 4, 7, 8 }, { 5, 6, 7 }, { 5, 6, 8 }, { 5, 7, 8 }, { 6, 7, 8 },
};
static u8 b[12];
static u8 found_bb, found_cell, found_back, found_hint[3];
static u16 found_facts;

static u8 role(u8 c) {
    u8 i;
    for (i = 0; i < 7; ++i) if (ll_role[i] == c) return 1;
    return 0;
}

static u8 altar(u8 c) {
    u8 i;
    for (i = 0; i < ll_altar_n; ++i) if (ll_altar[i] == c) return 1;
    return 0;
}

static u8 witness(u8 c) {
    return (c == 5 || c == 11 || c == 17 || c == 23) && c < (u8)(ll_size - 3);
}

// The rule a stage's puzzle chamber takes its room by (rime_room.c).
static u8 chamber_free(u8 c, u8 host) {
    return !(c == ll_entry || c == ll_cache || c == host || c == 2 || c == 5
        || c == 8 || c == 11 || c == 15 || c == 17 || c == 23
        || c == 0 || c == 6 || c == 12 || c == 18 || c == 24 || role(c));
}

static void survey(u8 bb) {
    u8 c, d, n, head, tail, row, col, host, room[2];
    u16 f;
    run_state.bosses_beaten = bb;
    run_state.mission_ready = 0;
    mission_graph_ensure();
    law_lock_ensure();                   // ll_nb, ll_role, ll_entry, altars
    host = secret_merchant_host_cell();
    room[0] = room[1] = WARP_NONE;
    if (bb == 2 || bb == 5) {
        for (c = 3; c <= (u8)(ll_size - 4); ++c)
            if (chamber_free(c, host)) { room[0] = c; break; }
        if (room[0] == WARP_NONE && chamber_free(1, host)) room[0] = 1;
    } else {
        for (c = (u8)(ll_size - 4), n = 0; c && n < (bb == 3 ? 2 : 1); --c)
            if (chamber_free(c, host)) room[n++] = c;
    }
    // Outward ring by ring: no queue to keep.
    for (c = 0; c < ll_size; ++c) rooms[c] = STEP_UNSET << STEP_SHIFT;
    rooms[ll_entry] = 0;
    for (tail = 0, head = 1; head && tail < STEP_UNSET - 1; ++tail)
        for (c = 0, head = 0; c < ll_size; ++c) {
            if (STEPS(c) != tail) continue;
            for (d = 0; d < 4; ++d) {
                n = ll_nb[c][d];
                if (n == WARP_NONE || STEPS(n) != STEP_UNSET) continue;
                rooms[n] = (u16)(tail + 1) << STEP_SHIFT;
                head = 1;
            }
        }
    for (c = 0, row = 0, col = 0; c < ll_size; ++c) {
        u8 doors = 0;
        f = 0;
        for (d = 0; d < 4; ++d) {
            n = ll_nb[c][d];
            if (n == WARP_NONE) continue;
            ++doors;
            if (n == ll_role[2] || n == ll_role[4]) f |= 0x0020;
            if (witness(n)) f |= 0x0040;
            if (d == 0) f |= 0x0200;
            if (d == 2) f |= 0x0400;
        }
        f |= (u8)(doors & 3);
        if (row == 2) f |= 0x0004;
        else if (row > 2) f |= 0x0008;
        d = (row & 1) ? (u8)(5 - col) : col;
        if (d >= 3) f |= 0x0010;
        if (d == 0 || d == 5) f |= 0x0080;
        n = STEPS(c);
        if (n >= FAR_STEPS) f |= 0x0100;
        if (!(c == ll_entry || c >= (u8)(ll_size - 3) || c == 2 || c == 8
            || c == 15 || c == 5 || c == 11 || c == 17 || c == 23 || c == ll_cache
            || c == host || c == room[0] || c == room[1] || role(c) || altar(c)
            || n < MIN_STEPS)) f |= OPEN;
        rooms[c] = f;             // its own steps are done with
        if (++col == 6) { col = 0; ++row; }
    }
}

static u8 pick(u8 room_at, u8 set_at, u8 back) {
    u8 i, j, c, k, x, misses;
    const u8 *h;
    u16 mask, mine, diff;
    for (i = 0; i < ll_size; ++i) {
        c = (u8)(room_at + i);
        if (c >= ll_size) c = (u8)(c - ll_size);
        mine = rooms[c];
        if (!(mine & OPEN)) continue;
        for (j = 0; j < SETS; ++j) {
            k = (u8)(set_at + j);
            if (k >= SETS) k = (u8)(k - SETS);
            h = hint_sets[k];
            mask = kind_mask[h[0]];
            mask |= kind_mask[h[1]];
            mask |= kind_mask[h[2]];
            for (x = 0; x < ll_size; ++x) {
                diff = rooms[x] ^ mine;
                if (x != c && x != ll_entry && !(diff & mask)) break;
            }
            if (x < ll_size) continue;          // another room fits too
            found_cell = c;
            found_facts = mine;
            found_back = WARP_NONE;
            found_hint[0] = h[0]; found_hint[1] = h[1]; found_hint[2] = h[2];
            if (!back) return 1;
            for (k = 1; k < ll_size; ++k) {
                x = (u8)(c + k);
                if (x >= ll_size) x = (u8)(x - ll_size);
                diff = rooms[x];
                if (!(diff & OPEN)) continue;
                diff ^= mine;
                misses = (diff & kind_mask[h[0]]) ? 1 : 0;
                if (diff & kind_mask[h[1]]) ++misses;
                if (diff & kind_mask[h[2]]) ++misses;
                if (misses == 1) { found_back = x; return 1; }
            }
        }
    }
    return 0;
}

// The dungeon of a pair that holds its rift: the seed's own, else the other.
// With `back`, a room for the way back is wanted too; without one anywhere, the
// first rift that stands alone. Each dungeon is surveyed once.
static u8 host_of(u8 pair, u8 back) {
    u8 k, bb, first = (u8)(b[pair] & 1), plain = 0;
    u8 plain_cell = 0, h0 = 0, h1 = 0, h2 = 0, room_at, set_at;
    u16 plain_facts = 0;
    for (k = 0; k < 2; ++k) {
        bb = pairs[pair][k ? (u8)(first ^ 1) : first];
        survey(bb);
        room_at = (u8)(b[(u8)(2 + pair)] % ll_size);
        set_at = (u8)(b[(u8)(4 + pair)] % SETS);
        found_bb = bb;
        if (pick(room_at, set_at, back)) return 1;
        if (!back || plain || !pick(room_at, set_at, 0)) continue;
        plain = bb;
        plain_cell = found_cell;
        plain_facts = found_facts;
        h0 = found_hint[0]; h1 = found_hint[1]; h2 = found_hint[2];
    }
    if (!plain) return 0;
    found_bb = plain;
    found_cell = plain_cell;
    found_facts = plain_facts;
    found_back = WARP_NONE;
    found_hint[0] = h0; found_hint[1] = h1; found_hint[2] = h2;
    return 1;
}

static void store(u8 pair) {
    warp_zone_t *z = &run_state.warp.zone[pair];
    u8 i;
    run_state.warp.bb[pair] = found_bb;
    z->ahead = found_cell;
    z->facts = found_facts;
    z->back = found_back;
    for (i = 0; i < 3; ++i) z->hint[i] = found_hint[i];
    i = (u8)(found_bb + 2 + ((b[(u8)(6 + pair)] & 15) < LEAP_IN_16));
    z->target = i > LAST_TARGET ? LAST_TARGET : i;
    i = b[10] & 15;
    z->back_target = i < BACK_ONE_IN_16 ? (u8)(found_bb - 1)
        : i < BACK_ONE_IN_16 + BACK_HALF_IN_16 ? (u8)(found_bb >> 1) : 0;
    z->clockwise_ahead = b[(u8)(8 + pair)] & 1;
}

static void stream(void) {
    u8 i;
    u32 r;
    r = run_state.run_seed ^ SALT;
    if (!r) r = 0xDEADBEEFUL;
    for (i = 0; i < 12; ++i) {
        r ^= r << 13;
        r ^= r >> 17;
        r ^= r << 5;
        b[i] = (u8)(r >> 8);
    }
}

// Pair 0's dungeon also says whether the way back is there: pair 1 asks.
static void solve(u8 pair) {
    u8 i;
    if (run_state.warp.solved & (u8)(1u << pair)) return;
    stream();
    run_state.warp.bb[pair] = WARP_NONE;
    i = (b[11] & 15) < BACK_FIRST_IN_16;
    if (pair && i) {
        solve(0);
        i = run_state.warp.bb[0] != WARP_NONE && run_state.warp.zone[0].back != WARP_NONE;
    }
    if (host_of(pair, pair ? !i : i)) store(pair);
    run_state.warp.solved |= (u8)(1u << pair);
}

void warp_plan_ensure(void) BANKED {
    u8 bb = run_state.bosses_beaten, pair, world;
    u8 mission[9];                       // mission_ready .. mission_deep_gate_cell
    warp_zone.ahead = warp_zone.back = WARP_NONE;
    if (bb < 2 || bb > 5) return;
    pair = bb >= 4;
    if (!(run_state.warp.solved & (u8)(1u << pair))) {
        memcpy(mission, &run_state.mission_ready, sizeof(mission));
        world = run_state.world_mode;    // the gate asks from the Riftwild
        run_state.world_mode = 0;
        solve(pair);
        run_state.world_mode = world;
        // Another dungeon was surveyed: put this one's graph back, and let Law
        // Lock solve its maze again unless it was the last one asked.
        run_state.bosses_beaten = bb;
        memcpy(&run_state.mission_ready, mission, sizeof(mission));
        mission_graph_ensure();
        law_lock_ensure();
    }
    if (run_state.warp.bb[pair] == bb) warp_zone = run_state.warp.zone[pair];
}

// run_state's roles still describe the dungeon just cleared: put them back, as
// a hero who turns away keeps them.
u8 warp_plan_gate(void) BANKED {
    u8 roles[9];
    // Up to a second and more goes by: nobody polls the pad. With the buttons
    // selected the hardware notes a press in IF, whether or not the interrupt is
    // taken, so a quick tap is not lost. Select first: a held button is an edge.
    P1_REG = 0x10;
    IF_REG &= (u8)~JOY_IFLAG;
    memcpy(roles, &run_state.mission_ready, sizeof(roles));
    run_state.mission_ready = 0;
    warp_plan_ensure();
    law_lock_ensure();
    memcpy(&run_state.mission_ready, roles, sizeof(roles));
    // Still down: the loop's next poll sees it, and must not count it twice.
    return (IF_REG & JOY_IFLAG) && !(joypad() & (J_A | J_B | J_START | J_SELECT));
}

// A suspend was loaded. An older one knows no rifts: the dungeon it stands in
// gets none, for finding them out would be felt at its door. So does a record
// whose bytes make no sense.
void warp_plan_loaded(void) BANKED {
    u8 p, bb = run_state.bosses_beaten;
    warp_zone_t *z;
    if (bb >= 2 && bb <= 5 && !run_state.world_mode
        && !RUN_ROOM_IS_TOWN(run_state.room_counter)) {
        p = bb >= 4;
        if (!(run_state.warp.solved & (u8)(1u << p))) {
            run_state.warp.solved |= (u8)(1u << p);
            run_state.warp.bb[p] = WARP_NONE;
        }
    }
    if (run_state.warp.paid > BOSSES_TO_WIN) run_state.warp.paid = 0;
    for (p = 0; p < 2; ++p) {
        z = &run_state.warp.zone[p];
        bb = run_state.warp.bb[p];
        if ((bb != pairs[p][0] && bb != pairs[p][1]) || z->ahead >= LL_CELLS
            || (z->back != WARP_NONE && z->back >= LL_CELLS)
            || z->target <= bb || z->target > LAST_TARGET || z->back_target >= bb
            || z->hint[0] >= WARP_KINDS || z->hint[1] >= WARP_KINDS
            || z->hint[2] >= WARP_KINDS)
            run_state.warp.bb[p] = WARP_NONE;
    }
}

// What the Riftwild's witnesses and a village's storyteller know of the next two
// dungeons' rift: which way the hand of the good one goes. The seed alone says
// it, so nothing is surveyed. 0: nothing to tell.
u8 warp_plan_rumor(void) BANKED {
    u8 p, bb = run_state.bosses_beaten;
    if (!warp_zones_on || bb < 2 || bb > 5) return 0;
    p = bb >= 4;
    if (run_state.warp.solved & (u8)(1u << p)) {
        if (run_state.warp.bb[p] == WARP_NONE || run_state.warp.bb[p] < bb
            || (run_state.warp.solved & (p ? WARP_USED_SECOND : WARP_USED_FIRST))) return 0;
    }
    stream();
    return (b[(u8)(8 + p)] & 1) ? WARP_RUMOR_WITH : WARP_RUMOR_AGAINST;
}

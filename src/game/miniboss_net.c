#pragma bank 68   /* roomy; banks 1-63 are full or nearly so */
// Mini-bosses that cannot be cheesed (#1928). See miniboss_net.h.
#include <gb/gb.h>

#include "core/types.h"
#include "game/enemy_ai.h"
#include "game/entity.h"
#include "game/miniboss_net.h"
#include "game/player.h"

BANKREF(miniboss_chase)

// ---------------------------------------------------------------- the walk

// A blocked body used to slide sideways and turn back as soon as the slide made
// the other axis the farther one, into the same spot: it shuttled a pixel or two
// behind any wall wider than itself. Now it keeps one hand on the wall, whatever
// way that leads, until it is nearer the hero than where it was stopped
// and the way it was going is open. A hero who moves off starts it afresh.
//
// entity.state: the heading (0 up, 1 right, 2 down, 3 left), which hand is on the
// wall, and whether it is going round one. entity.vy: half its distance to
// the hero where it was stopped (vx is miniboss_anim.c's).
#define W_HEAD   0x03
#define W_RIGHT  0x04        // the right hand
#define W_ROUND  0x08
#define W_VERT   0x10        // it was stopped going up or down

static u8 goal_x, goal_y;    // where the hero stood when it was stopped

static const i8 head_x[4] = { 0, 1, 0, -1 };
static const i8 head_y[4] = { -1, 0, 1, 0 };

static u8 step(entity_t *e, u8 head) {
    head &= W_HEAD;
    return enemy_try_step(e, head_x[head], head_y[head]);
}

void miniboss_chase(entity_t *e) BANKED {
    i16 dx, dy;
    u8 ax, ay, dist, want, other, turn, head;
    if (++e->state_timer < 3) return;
    e->state_timer = 0;
    dx = (i16)player.x - FIX8_TO_INT(e->x);
    dy = (i16)player.y - FIX8_TO_INT(e->y);
    ax = (u8)(dx < 0 ? -dx : dx);
    ay = (u8)(dy < 0 ? -dy : dy);
    dist = (u8)((ax >> 1) + (ay >> 1));
    want = dx < 0 ? 3u : 1u;                 // the farther axis first
    other = dy < 0 ? 0u : 2u;
    if (ax < ay) { turn = want; want = other; other = turn; }
    // The way round was for a hero who stood there.
    if ((u8)((u8)player.x - goal_x + 12u) > 24u || (u8)((u8)player.y - goal_y + 12u) > 24u)
        e->state = 0;
    if (!(e->state & W_ROUND)) {
        goal_x = (u8)player.x;
        goal_y = (u8)player.y;
        if (!(ax | ay) || step(e, want)) return;
        // Met something: along it, the hero's way.
        e->vy = (i8)dist;
        e->state = (u8)(other | W_ROUND | (want == ((other + 1u) & 3u) ? W_RIGHT : 0)
            | (want & 1u ? 0 : W_VERT));
    } else {
        // The way it was going, and well past what stopped it.
        if ((want & 1u) == ((e->state & W_VERT) ? 1u : 0u)) want = other;
        if ((u8)(dist + 2u) < (u8)e->vy && step(e, want)) {
            e->state = 0;
            return;
        }
    }
    head = e->state & W_HEAD;
    turn = (e->state & W_RIGHT) ? 1u : 3u;   // toward the wall it has a hand on
    if (step(e, (u8)(head + turn))) head += turn;
    else if (step(e, head)) return;
    else if (step(e, (u8)(head - turn))) head -= turn;
    else if (step(e, (u8)(head + 2u))) head += 2u;
    e->state = (u8)((e->state & (u8)~W_HEAD) | (head & W_HEAD));
}

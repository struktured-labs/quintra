-- Read-only heuristic play agent for real-ROM balance sampling.
-- It never edits HP, entities, RNG, or progression: only controller input.

local KEY_A, KEY_B = 0x01, 0x02
KEY_SELECT = 0x04
local KEY_START = 0x08
local KEY_RIGHT, KEY_LEFT, KEY_UP, KEY_DOWN = 0x10, 0x20, 0x40, 0x80
local CARD_DX, CARD_DY = {0, 1, 0, -1}, {-1, 0, 1, 0}
local CARD_KEYS = {KEY_UP, KEY_RIGHT, KEY_DOWN, KEY_LEFT}
local VOID_SAFE_X, VOID_SAFE_Y = {20, 188, 20, 188}, {20, 20, 100, 100}
-- Per-screen shortest authored exits toward each regional Warden or gate;
-- 4 means use the central threshold rather than a boundary door. A single
-- Riftwild persists for three dungeons, waking gates 8, 21, then 34 in the
-- expanded 6x6 expedition graph.
local WORLD_ROUTES = {
    [8] = {
        1,1,2,3,3,3, 1,1,4,0,2,0, 0,1,0,3,3,3,
        0,0,0,3,0,0, 1,0,0,0,0,0, 0,0,0,0,3,0,
    },
    [21] = {
        1,1,2,2,3,2, 1,1,2,2,2,2, 2,1,2,3,2,2,
        1,1,1,4,2,2, 1,0,0,0,3,3, 0,0,0,0,3,0,
    },
    [34] = {
        1,1,2,1,1,2, 1,1,2,1,1,2, 2,1,2,1,1,2,
        1,1,1,2,1,2, 1,2,1,2,1,2, 1,1,1,1,4,3,
    },
    [3] = {
        1,1,1,4,3,3, 0,0,0,0,3,0, 0,1,0,0,0,0,
        0,0,0,3,0,0, 1,0,0,0,0,0, 0,0,0,0,1,0,
    },
    [17] = {
        1,1,1,1,1,2, 1,1,2,1,1,2, 0,1,1,1,1,4,
        1,0,0,2,0,0, 1,0,0,1,0,0, 0,0,0,0,1,0,
    },
    [29] = {
        1,1,1,1,1,2, 1,1,2,1,1,2, 2,1,1,1,1,2,
        1,1,1,2,1,2, 1,0,1,1,1,4, 1,1,0,0,1,0,
    },
}
local WORLD_GUARDS = {3, 17, 29}
local WORLD_GUARD_BITS = {4, 8, 16}
local STAGE_START = {0, 20, 41, 64, 87, 111, 137, 163, 191}
local STAGE_BOSS = {19, 40, 62, 86, 110, 135, 162, 190, 220}
-- Controller-side mirror of the cartridge's runtime world extents. Stage
-- all Colossus arenas are 224x136; Riftwild cells and dungeon districts are
-- 248x248.
QUINTRA_ARENA_W = 160
QUINTRA_ARENA_H = 136
DASH_SELFTEST = os.getenv("QUINTRA_BOT_DASH_SELFTEST") == "1"
-- Declare linker-resolved addresses before the maze helpers. Lua's lexical
-- scope begins at the declaration, so defining those helpers first would
-- bind their RS reference to a nil global instead of this cartridge address.
local RS = tonumber(os.getenv("QUINTRA_RS_ADDR") or "0") or 0
local PL = tonumber(os.getenv("QUINTRA_PL_ADDR") or "0") or 0
local EN = tonumber(os.getenv("QUINTRA_EN_ADDR") or "0") or 0
local TM = tonumber(os.getenv("QUINTRA_TM_ADDR") or "0") or 0
local WX = tonumber(os.getenv("QUINTRA_WORLD_EXT_ADDR") or "0") or 0
local WB = tonumber(os.getenv("QUINTRA_WORLD_BOTTOM_ADDR") or "0") or 0
WW = tonumber(os.getenv("QUINTRA_WORLD_WIDTH_ADDR") or "0") or 0
WH = tonumber(os.getenv("QUINTRA_WORLD_HEIGHT_ADDR") or "0") or 0
CAMX = tonumber(os.getenv("QUINTRA_CAMERA_X_ADDR") or "0") or 0
CAMY = tonumber(os.getenv("QUINTRA_CAMERA_Y_ADDR") or "0") or 0
local LS = tonumber(os.getenv("QUINTRA_SCREEN_ADDR") or "0") or 0
local FC = tonumber(os.getenv("QUINTRA_FRAME_ADDR") or "0") or 0

function world_gate_screen()
    if RS == 0 then return 8 end
    local cleared = emu:read8(RS + 11)
    local step = (math.max(cleared, 1) - 1) % 3
    return ({8, 21, 34})[step + 1]
end

function world_region_step()
    if RS == 0 then return 0 end
    local cleared = emu:read8(RS + 11)
    return (math.max(cleared, 1) - 1) % 3
end

function world_guard_screen()
    return WORLD_GUARDS[world_region_step() + 1]
end

function world_guard_cleared()
    if RS == 0 then return false end
    local bit = WORLD_GUARD_BITS[world_region_step() + 1]
    return math.floor(emu:read8(RS + 47) / bit) % 2 == 1
end

function world_guard_active(screen)
    return screen == world_guard_screen() and not world_guard_cleared()
end

function world_route_dir(screen)
    local goal = world_guard_cleared() and world_gate_screen()
        or world_guard_screen()
    return WORLD_ROUTES[goal][screen + 1]
end

function dungeon_local(room, stage)
    local index = math.min(stage, 8) + 1
    return math.max(0, math.min(room - STAGE_START[index],
        STAGE_BOSS[index] - STAGE_START[index]))
end

function dungeon_size(stage)
    local index = math.min(stage, 8) + 1
    return STAGE_BOSS[index] - STAGE_START[index] + 1
end

local DUNGEON_FOLD_COLS = {
    2,0,5,0, 0,5,5,0, 0,0,5,0, 5,5,5,0,
    2,5,5,0, 0,5,4,0, 0,4,5,0, 0,1,5,0
}

local function xor_low3(a, b)
    local result, bit = 0, 1
    for _ = 1, 3 do
        if a % 2 ~= b % 2 then result = result + bit end
        a, b, bit = math.floor(a / 2), math.floor(b / 2), bit * 2
    end
    return result
end

function dungeon_fold_col(size, stage, upper)
    local fold = xor_low3(emu:read8(RS + 2), emu:read8(RS + 3))
    fold = xor_low3(fold, emu:read8(RS + 4))
    fold = xor_low3(fold, emu:read8(RS + 5))
    fold = xor_low3(fold, stage * 3)
    local col = DUNGEON_FOLD_COLS[fold * 4 + upper + 1]
    local lower_first = (upper + 1) * 6
    local lower_count = math.min(6, size - lower_first)
    local service_first = size - 3
    if lower_first < service_first then
        lower_count = math.min(lower_count, service_first - lower_first)
    end
    if (upper + 1) % 2 == 1 then
        col = math.max(col, 6 - lower_count)
    else
        col = math.min(col, lower_count - 1)
    end
    return col
end

function dungeon_neighbor_local(cell, size, dir, stage)
    local row, offset = math.floor(cell / 6), cell % 6
    local col = (row % 2 == 1) and (5 - offset) or offset
    local old_row = row
    if dir == 0 then row = row - 1
    elseif dir == 1 then col = col + 1
    elseif dir == 2 then row = row + 1
    elseif dir == 3 then col = col - 1 end
    if row < 0 or row > 4 or col < 0 or col > 5 then return nil end
    local next_cell = row * 6 + ((row % 2 == 1) and (5 - col) or col)
    if next_cell >= size then return nil end
    if dir == 0 or dir == 2 then
        local upper = (dir == 0) and row or old_row
        if upper == 0 and col == 1 then return next_cell end
        if col ~= dungeon_fold_col(size, stage, upper) then return nil end
    end
    return next_cell
end

function dungeon_route_len(start, goal, size, stage)
    if start == goal then return 0 end
    local queue, head, dist = {start}, 1, {[start] = 0}
    while head <= #queue do
        local cell = queue[head]; head = head + 1
        for dir = 0, 3 do
            local next_cell = dungeon_neighbor_local(cell, size, dir, stage)
            if next_cell ~= nil and dist[next_cell] == nil then
                dist[next_cell] = dist[cell] + 1
                if next_cell == goal then return dist[next_cell] end
                queue[#queue + 1] = next_cell
            end
        end
    end
    return nil
end

-- The local 2 <-> 8 rift well costs one step.
function portal_shortens_route(stage)
    local size = dungeon_size(stage)
    local goal = mission_goal_cell()
    local walk = dungeon_route_len(2, goal, size, stage)
    local via = dungeon_route_len(8, goal, size, stage)
    if via == nil then return false end
    return walk == nil or via + 1 < walk
end

function dungeon_route_dir(start, goal, size, stage)
    if start == goal then return nil end
    local queue, head, seen, first = {start}, 1, {[start]=true}, {}
    while head <= #queue do
        local cell = queue[head]; head = head + 1
        for dir = 0, 3 do
            local next_cell = dungeon_neighbor_local(cell, size, dir, stage)
            if next_cell ~= nil and not seen[next_cell] then
                seen[next_cell] = true
                first[next_cell] = (cell == start) and dir or first[cell]
                if next_cell == goal then return first[next_cell] end
                queue[#queue + 1] = next_cell
            end
        end
    end
    return nil
end

-- #603: dungeon_route_dir() treats every graph edge as open, so a closed
-- Law gate (a pillar pair in the doorway) held Sauran against the north
-- wall of Frost room 81 for the rest of the run. law_route_dir() searches
-- (cell, Law state) like the cart's ll_route_first(): a gated edge is open
-- only in the state that opens it, and standing in an altar cell lets the
-- route flip the state for one step. It returns a direction, or
-- LAW_ROUTE_FLIP when this room's altar comes first, or nil when the Law
-- tables are not readable (then the plain route is used).
function law_tables_ready()
    if LL_GATE_N == 0 or LAW_TAG == 0 or RS == 0 then return false end
    -- The ll_* tables sit in switchable WRAM; #512's OAM guard can leave
    -- SVBK on bank 2 at a frame boundary (see prism_wram_readable).
    if emu:read8(0xFF70) % 8 == 2 then return false end
    return emu:read8(LAW_TAG) == emu:read8(RS + 11) + 1
        and emu:read8(LL_GATE_N) > 0
end

function law_state()
    return math.floor(emu:read8(RS + 36) / 128) % 2
end

function law_edge_open(cell, dir, state)
    for g = 0, math.min(emu:read8(LL_GATE_N), 3) - 1 do
        local a, b = emu:read8(LL_GATE_A + g), emu:read8(LL_GATE_B + g)
        local d = emu:read8(LL_GATE_DIR + g)
        if (a == cell and d == dir) or (b == cell and (d + 2) % 4 == dir) then
            return emu:read8(LL_GATE_OPEN + g) == state
        end
    end
    return true
end

function law_is_altar(cell)
    for i = 0, math.min(emu:read8(LL_ALTAR_N), 4) - 1 do
        if emu:read8(LL_ALTAR + i) == cell then return true end
    end
    return false
end

function law_route_dir(start, goal, size, stage)
    if not law_tables_ready() then return nil end
    local s0 = law_state()
    local key0 = start * 2 + s0
    local queue, head, seen, first = {key0}, 1, {[key0] = true}, {}
    while head <= #queue do
        local key = queue[head]; head = head + 1
        local cell, state = math.floor(key / 2), key % 2
        if cell == goal and key ~= key0 then return first[key] end
        local moves = {}
        for dir = 0, 3 do
            local next_cell = dungeon_neighbor_local(cell, size, dir, stage)
            if next_cell ~= nil and law_edge_open(cell, dir, state) then
                moves[#moves + 1] = {next_cell * 2 + state, dir}
            end
        end
        if law_is_altar(cell) then
            moves[#moves + 1] = {cell * 2 + (1 - state), LAW_ROUTE_FLIP}
        end
        for _, m in ipairs(moves) do
            if not seen[m[1]] then
                seen[m[1]] = true
                first[m[1]] = (key == key0) and m[2] or first[key]
                queue[#queue + 1] = m[1]
            end
        end
    end
    return nil
end

-- Stand on this room's altar (feet centre on its tile, as
-- dungeon_law_player_at_switch() tests) and press A to flip the Law.
function law_altar_step(px, py)
    if LAW_HAS_ALTAR == 0 or emu:read8(LAW_HAS_ALTAR) == 0 then return nil end
    local ax, ay = emu:read8(LAW_ALTAR_X), emu:read8(LAW_ALTAR_Y)
    if DEBUG and emu:currentFrame() % 60 == 0 then
        debug_log(string.format("BOTLAW f=%d pos=%d,%d altar=%d,%d state=%d",
            emu:currentFrame(), px, py, ax, ay, law_state()))
    end
    if math.floor((px + 8) / 8) == ax and math.floor((py + 12) / 8) == ay then
        return (emu:currentFrame() % 16 < 4) and KEY_A or 0
    end
    local step = body_goal_step(px, py, ax * 8 - 4, ay * 8 - 8)
    return step or 0
end

function is_town_room(room)
    return room == 63 or room == 136
end

HITSTOP = tonumber(os.getenv("QUINTRA_HITSTOP_ADDR") or "0") or 0
-- A public cartridge flag: read it so the controller only retreats through
-- rooms the player is actually allowed to flee. It is never written.
SEALED = tonumber(os.getenv("QUINTRA_SEALED_ADDR") or "0") or 0
-- Puzzle rooms are controller objectives, not empty route stalls. Read their
-- public runtime role so the pilot can solve the visible cairn/rune/switch
-- fixtures through ordinary D-pad input. These addresses are never written.
PUZZLE_KIND = tonumber(os.getenv("QUINTRA_PUZZLE_KIND_ADDR") or "0") or 0
PUZZLE_LOCKED = tonumber(os.getenv("QUINTRA_PUZZLE_LOCKED_ADDR") or "0") or 0
-- The run_state.dungeon_phase bit this room's phase switch earns.
PUZZLE_PHASE_BIT = tonumber(os.getenv("QUINTRA_PUZZLE_PHASE_BIT_ADDR") or "0") or 0
-- Sun Lattice fixture arrays (src/game/sun_lattice.h), SL_MAX_FIX each.
local function sl_addr(name)
    return tonumber(os.getenv("QUINTRA_SL_" .. name .. "_ADDR") or "0") or 0
end
SL_N, SL_X, SL_Y = sl_addr("N"), sl_addr("X"), sl_addr("Y")
SL_KIND, SL_ANG, SL_SOLVED = sl_addr("KIND"), sl_addr("ANG"), sl_addr("SOLVED")
SL_CRYSTAL_X, SL_CRYSTAL_Y = sl_addr("CRYSTAL_X"), sl_addr("CRYSTAL_Y")
-- Law Lock (src/game/law_lock.h): gated doorways on the dungeon graph that
-- open in one Law state (run_state.dungeon_law bit 7: 0 WAX, 1 WANE), and
-- altar cells whose altar flips the state on an A press. The ll_* tables
-- live in switchable WRAM and are valid while law_lock_tag == bosses + 1.
local function law_addr(name)
    return tonumber(os.getenv("QUINTRA_" .. name .. "_ADDR") or "0") or 0
end
LL_GATE_N, LL_GATE_A = law_addr("LL_GATE_N"), law_addr("LL_GATE_A")
LL_GATE_B, LL_GATE_DIR = law_addr("LL_GATE_B"), law_addr("LL_GATE_DIR")
LL_GATE_OPEN, LL_ALTAR_N = law_addr("LL_GATE_OPEN"), law_addr("LL_ALTAR_N")
LL_ALTAR, LAW_TAG = law_addr("LL_ALTAR"), law_addr("LAW_LOCK_TAG")
LAW_HAS_ALTAR = law_addr("LAW_LOCK_HAS_ALTAR")
LAW_ALTAR_X, LAW_ALTAR_Y = law_addr("LAW_LOCK_ALTAR_X"), law_addr("LAW_LOCK_ALTAR_Y")
LAW_ROUTE_FLIP = 4
-- magic.c charge and ward state (switchable WRAM, like the ll_* tables).
MAGIC_HOLD, MAGIC_WARD_TICKS = law_addr("MAGIC_HOLD"), law_addr("MAGIC_WARD_TICKS")
MAGIC_WARD_CD = law_addr("MAGIC_WARD_CD")
-- The Push Seal's gold 2x2 socket (visible dais; 0xFF when the room has none).
SOCKET_X = tonumber(os.getenv("QUINTRA_SOCKET_X_ADDR") or "0") or 0
SOCKET_Y = tonumber(os.getenv("QUINTRA_SOCKET_Y_ADDR") or "0") or 0
-- #2065: the Push Seal's route bytes (puzzle.c rune_order: start x, start y,
-- shape, preview clock, notes played) and push_seal.c, whose shape table the
-- solver reads rather than copies.
PUSH_ROUTE = tonumber(os.getenv("QUINTRA_ROUTE_ADDR") or "0") or 0
PUSH_SEAL_C = os.getenv("QUINTRA_PUSH_SEAL_C") or ""
PRISM_CLASS_ADDR = tonumber(os.getenv("QUINTRA_PRISM_CLASS_ADDR") or "0") or 0
PRISM_RAISED_ADDR = tonumber(os.getenv("QUINTRA_PRISM_RAISED_ADDR") or "0") or 0
PRISM_FLIPS_ADDR = tonumber(os.getenv("QUINTRA_PRISM_FLIPS_ADDR") or "0") or 0
CINDER_OPEN = tonumber(os.getenv("QUINTRA_CINDER_OPEN_ADDR") or "0") or 0
-- #1505: the Frost Wyrm's state (frost_wyrm.h), 0 when the build lacks it.
WY_MODE = tonumber(os.getenv("QUINTRA_WY_MODE_ADDR") or "") or 0
WY_OPEN = tonumber(os.getenv("QUINTRA_WY_OPEN_ADDR") or "") or 0
WY_DEAD = tonumber(os.getenv("QUINTRA_WY_DEAD_ADDR") or "") or 0
WY_TX = tonumber(os.getenv("QUINTRA_WY_TX_ADDR") or "") or 0
WY_TY = tonumber(os.getenv("QUINTRA_WY_TY_ADDR") or "") or 0
WY_SUNK = tonumber(os.getenv("QUINTRA_WY_SUNK_ADDR") or "") or 0
WY_EYE_X = tonumber(os.getenv("QUINTRA_WY_EYE_X_ADDR") or "") or 0
WY_EYE_Y = tonumber(os.getenv("QUINTRA_WY_EYE_Y_ADDR") or "") or 0
WY_IC_X = tonumber(os.getenv("QUINTRA_WY_IC_X_ADDR") or "") or 0
WY_IC_Y = tonumber(os.getenv("QUINTRA_WY_IC_Y_ADDR") or "") or 0
WY_IC_T = tonumber(os.getenv("QUINTRA_WY_IC_T_ADDR") or "") or 0
-- #1575: Bogheart's state (bogheart.h), 0 when the build lacks it.
BOG_MODE = tonumber(os.getenv("QUINTRA_BOG_MODE_ADDR") or "") or 0
BOG_OPEN = tonumber(os.getenv("QUINTRA_BOG_OPEN_ADDR") or "") or 0
BOG_DEAD = tonumber(os.getenv("QUINTRA_BOG_DEAD_ADDR") or "") or 0
BOG_BL = tonumber(os.getenv("QUINTRA_BOG_BL_ADDR") or "") or 0
BOG_BL_X = tonumber(os.getenv("QUINTRA_BOG_BL_X_ADDR") or "") or 0
BOG_BL_Y = tonumber(os.getenv("QUINTRA_BOG_BL_Y_ADDR") or "") or 0
BOG_SP_X = tonumber(os.getenv("QUINTRA_BOG_SP_X_ADDR") or "") or 0
BOG_SP_Y = tonumber(os.getenv("QUINTRA_BOG_SP_Y_ADDR") or "") or 0
BOG_SP_T = tonumber(os.getenv("QUINTRA_BOG_SP_T_ADDR") or "") or 0
KILN_ON = tonumber(os.getenv("QUINTRA_KILN_ON_ADDR") or "") or 0
KILN_DOOR = tonumber(os.getenv("QUINTRA_KILN_DOOR_ADDR") or "") or 0
KILN_MODE = tonumber(os.getenv("QUINTRA_KILN_MODE_ADDR") or "") or 0
KILN_TX = tonumber(os.getenv("QUINTRA_KILN_TX_ADDR") or "") or 0
KILN_TY = tonumber(os.getenv("QUINTRA_KILN_TY_ADDR") or "") or 0

-- Is the stage-3 Colossus hurtable now? The Kiln King (#1480) takes hits
-- through its open door, or on any brick while a backdraft staggers it
-- (kiln_mode 2); Cinder Rex kept cinder_damage_open.
function cinder_open()
    if KILN_ON ~= 0 and emu:read8(KILN_ON) ~= 0 then
        return emu:read8(KILN_DOOR) ~= 0 or emu:read8(KILN_MODE) == 2
    end
    return CINDER_OPEN ~= 0 and emu:read8(CINDER_OPEN) ~= 0
end
-- #282: stage gates and the village exit hold the hero on "A TWICE" until
-- two A presses; B, START or SELECT cancels. exit_confirm_state & 3 is the
-- phase (0 idle, 1 shown, 2 armed).
EXIT_CONFIRM = tonumber(os.getenv("QUINTRA_EXIT_CONFIRM_ADDR") or "0") or 0
exit_confirm_phase = 0
local CLASS = tonumber(os.getenv("QUINTRA_BOT_CLASS") or "0") or 0
local RUN = tonumber(os.getenv("QUINTRA_BOT_RUN") or "0") or 0
local BOOT_EXTRA = tonumber(os.getenv("QUINTRA_BOT_BOOT_EXTRA") or "0") or 0
-- Frames the hero stands idle after a checkpoint resume (#914). A resumed
-- contract otherwise replays one deterministic trajectory that any cycle
-- change flips; a few small holds give the contract several trajectories.
local RESUME_HOLD = tonumber(os.getenv("QUINTRA_BOT_RESUME_HOLD") or "0") or 0
-- Normal remains the authored balance target. Specific reachability/fixture
-- diagnostics may opt into the cartridge's coarse tester assist so a harder
-- earlier boss cannot prevent them from ever reaching the system under test.
EASY = os.getenv("QUINTRA_BOT_EASY") == "1"
-- Optional exact run-init frame for replayable controller proof. This only
-- waits on the title/class-select screen and then presses the normal A button;
-- it never writes the game's RNG or run state. Without it, long-form balance
-- samples keep their intentional title-idle entropy.
local TARGET_FRAME = tonumber(os.getenv("QUINTRA_BOT_TARGET_FRAME") or "")
if TARGET_FRAME then TARGET_FRAME = TARGET_FRAME % 65536 end
-- Fixed-frame replay proofs must begin from cartridge state, not from an
-- assumed number of host frames spent drawing the first room. Visual-only
-- renderer changes can legitimately move that boundary by a frame or two.
-- The optional lower threshold remains a controller-policy experiment: it
-- only idles after room entry and never writes the hero's invulnerability.
READY_IFRAMES = tonumber(os.getenv("QUINTRA_BOT_READY_IFRAMES") or "56") or 56
if READY_IFRAMES < 0 then READY_IFRAMES = 0 end
if READY_IFRAMES > 60 then READY_IFRAMES = 60 end
local LIMIT = tonumber(os.getenv("QUINTRA_BOT_FRAMES") or "10800") or 10800
local OUT = os.getenv("QUINTRA_BOT_OUT") or ((os.getenv("TMPDIR") or "tmp") .. "/quintra-balance.csv")
local DEBUG = os.getenv("QUINTRA_BOT_DEBUG") == "1"
local DEBUG_OUT = os.getenv("QUINTRA_BOT_DEBUG_OUT")
local DEBUG_SCREEN = os.getenv("QUINTRA_BOT_DEBUG_SCREEN")
-- The bot reads no host clock and no host randomness: it steps the emulator
-- itself (emu:runFrame below), so host speed cannot reach its inputs.
-- scripts/test_balance_bot_determinism.sh checks the sources for it (#1212).
local TRACE_OUT = os.getenv("QUINTRA_BOT_TRACE_OUT")
-- Targeted policy diagnostics may start from one of the native five-minute
-- states emitted below. In that mode the cartridge is already in a stable
-- live room, so title/class/seed input would destroy the reproduction.
local RESUME_STATE = os.getenv("QUINTRA_BOT_RESUME_STATE") == "1"
-- The input trace is exact but intentionally opaque (RLE button masks). The
-- optional observation trace is a compact, read-only state/action dataset for
-- controller review and future offline RL experiments. It samples each eight
-- emulated frames plus meaningful room/HP/target changes, avoiding an
-- unbounded per-frame log during long unattended endurance runs.
OBS_TRACE_OUT = os.getenv("QUINTRA_BOT_OBS_TRACE_OUT")
-- Optional native mGBA training snapshots. Saving an emulator buffer is a
-- host-side observation, just like the CSV/trace outputs: it never edits ROM,
-- SRAM, HP, RNG, or progression. A due snapshot waits for a stable live room
-- instead of serializing a half-streamed transition, then records the small
-- public context needed to verify and choose it later.
STATE_DIR = os.getenv("QUINTRA_BOT_STATE_DIR")
STATE_REPORT = os.getenv("QUINTRA_BOT_STATE_REPORT")
STATE_INTERVAL = tonumber(os.getenv("QUINTRA_BOT_STATE_INTERVAL") or "0") or 0
STATE_NEXT = STATE_INTERVAL
-- Fixed-room A/B harness (scripts/room_harness.py, #203). ROOM_STATES saves
-- one snapshot at the first save-safe frame of every new room (at most
-- ROOM_STATES_MAX per trial) into STATE_DIR; STOP_ON_EXIT ends a resumed
-- trial when the hero leaves the room it started in, so a replay measures
-- exactly one fight.
ROOM_STATES = os.getenv("QUINTRA_BOT_ROOM_STATES") == "1"
ROOM_STATES_MAX = tonumber(os.getenv("QUINTRA_BOT_ROOM_STATES_MAX") or "") or 12
room_states_saved, room_state_key = 0, nil
STOP_ON_EXIT = os.getenv("QUINTRA_BOT_STOP_ON_EXIT") == "1"
stop_exit_key = nil

function room_key()
    if RS == 0 then return nil end
    return string.format("%d/%d/%d/%d", emu:read8(RS + 1), emu:read8(RS + 17),
        emu:read8(RS + 18), emu:read8(RS + 19))
end
-- A class-aware default uses measured pulse lanes for close/short-range
-- champions while Picsean's slow piercing bubbles use independently measured
-- orbit-and-fire spacing. A late-phase fallback below changes only the final
-- few giant HP, where that orbit otherwise risks never taking a cardinal hit.
local GIANT_POLICY = os.getenv("QUINTRA_BOT_GIANT_POLICY") or "classwise"
if GIANT_POLICY ~= "baseline" and GIANT_POLICY ~= "orbit"
    and GIANT_POLICY ~= "orbit_fire" and GIANT_POLICY ~= "pulse_fire"
    and GIANT_POLICY ~= "classwise" then
    GIANT_POLICY = "classwise"
end
-- This is only the generic giant-range initializer. Wolfkin's authored
-- Fang-Stab branch below pins the pilot to a 24px giant buffer beneath the
-- cartridge's 64px physical lane; the ranged and
-- tank kits retain their distinct defaults. An explicit environment value
-- always wins for offline policy search.
local GIANT_RETREAT_RANGE_ENV = os.getenv("QUINTRA_BOT_GIANT_RETREAT_RANGE")
local GIANT_RETREAT_RANGE = tonumber(GIANT_RETREAT_RANGE_ENV
    or ((GIANT_POLICY == "classwise" and (CLASS == 0 or CLASS == 4))
        and (CLASS == 4 and "36" or "32") or "28")) or 28
if GIANT_RETREAT_RANGE < 16 then GIANT_RETREAT_RANGE = 16 end
if GIANT_RETREAT_RANGE > 56 then GIANT_RETREAT_RANGE = 56 end
-- Orbit-fire is deliberately not continuous point-blank DPS. Expose its
-- aimed beat cadence so offline controller research can compare pressure
-- against body-contact safety without changing combat code or save state.
local GIANT_FIRE_CADENCE = tonumber(os.getenv("QUINTRA_BOT_GIANT_FIRE_CADENCE")
    or "3") or 3
if GIANT_FIRE_CADENCE < 2 then GIANT_FIRE_CADENCE = 2 end
if GIANT_FIRE_CADENCE > 8 then GIANT_FIRE_CADENCE = 8 end
-- Optional research guard for a blind projectile dodge during a boss fight.
-- The normal dodge logic chooses the direction furthest from the incoming
-- shot, which can still step a short-range champion toward the Colossus.
-- Keep shipping behavior at zero; a matched policy trial may request a
-- minimum giant clearance and compare it without touching cartridge state.
local GIANT_DODGE_FLOOR = tonumber(os.getenv("QUINTRA_BOT_GIANT_DODGE_FLOOR")
    or "0") or 0
if GIANT_DODGE_FLOOR < 0 then GIANT_DODGE_FLOOR = 0 end
if GIANT_DODGE_FLOOR > 56 then GIANT_DODGE_FLOOR = 56 end
-- Keep the established controller behavior as the default, but expose an
-- explicit no-signature control.  This lets a balance experiment distinguish
-- the value of real B ability use from unrelated navigation/aim changes.
local ABILITY_POLICY = os.getenv("QUINTRA_BOT_ABILITY_POLICY") or "smart"
if ABILITY_POLICY ~= "off" and ABILITY_POLICY ~= "smart" then
    ABILITY_POLICY = "smart"
end
-- The legacy proximity detector treats any nearby, generally approaching
-- bullet as a dodge emergency. Collision prediction instead asks whether a
-- shot reaches the actual 6x6 hero hurtbox within eight frames. Wolfkin's
-- close physical lane needs the earlier proximity response against Frost's
-- slow dense rings, while Corvin/Picsean retain collision prediction; the
-- normal profile is deliberately class-specific rather than globally softer.
THREAT_POLICY = os.getenv("QUINTRA_BOT_THREAT_POLICY") or "adaptive"
if THREAT_POLICY ~= "proximity" and THREAT_POLICY ~= "collision"
    and THREAT_POLICY ~= "classwise" and THREAT_POLICY ~= "adaptive" then
    THREAT_POLICY = "adaptive"
end
-- Optional final-stage edge-recovery probe for controller research. It is
-- disabled in normal balance runs: the experiment only replaces a repeated
-- blocked route input with one ordinary inward D-pad press, never RAM state.
FINAL_EDGE_RECOVERY = os.getenv("QUINTRA_BOT_FINAL_EDGE_RECOVERY") == "1"
-- Close-range weapons need a separate body-safety rule from their generic
-- combat policy. Matched three-seed runs improved both Tail Spike and Stinger
-- routes at 16px with no combat or route stalls, so that is the controller
-- baseline. An environment override still permits a clean A/B comparison
-- without changing cartridge balance or conflating it with boss-orbit policy.
local LUNGE_PANIC_RANGE = tonumber(os.getenv("QUINTRA_BOT_LUNGE_PANIC_RANGE")
    or "16") or 16
if LUNGE_PANIC_RANGE < 0 then LUNGE_PANIC_RANGE = 0 end
if LUNGE_PANIC_RANGE > 24 then LUNGE_PANIC_RANGE = 24 end
-- Stoneskin is Sauran's authored answer to body contact as well as bullets,
-- but the established pilot only raised it for a projectile threat. Keep the
-- shipped policy at zero and expose a matched-seed research knob for a boss
-- entering a measured body-danger radius. This still sends only B through
-- the controller; it never alters the shield timer, HP, or entity state.
local SAURAN_BODY_SHIELD_RANGE = tonumber(os.getenv("QUINTRA_BOT_SAURAN_BODY_SHIELD_RANGE")
    or "0") or 0
if SAURAN_BODY_SHIELD_RANGE < 0 then SAURAN_BODY_SHIELD_RANGE = 0 end
if SAURAN_BODY_SHIELD_RANGE > 64 then SAURAN_BODY_SHIELD_RANGE = 64 end
-- Separate from body range: this measured cadence raises Sauran's real
-- projectile-breaking shield during an active giant fight. With Sauran's
-- collision-predicted dodge policy, the fixed deep route clears its second
-- giant at 60 frames. Longer 65--90 frame beats lose the same run during
-- that encounter; shorter 45--50 frame beats exhaust the guard timing in
-- the fourth giant. This remains ordinary B input, never a cartridge buff.
local SAURAN_GIANT_SHIELD_PERIOD = tonumber(os.getenv("QUINTRA_BOT_SAURAN_GIANT_SHIELD_PERIOD")
    or "60") or 0
if SAURAN_GIANT_SHIELD_PERIOD < 0 then SAURAN_GIANT_SHIELD_PERIOD = 0 end
if SAURAN_GIANT_SHIELD_PERIOD > 240 then SAURAN_GIANT_SHIELD_PERIOD = 240 end
-- Sauran's Tail Spike should reset out of an actual boss-body overlap before
-- relying on its timed Stoneskin. Expose the floor for matched controller
-- sweeps; this has no effect on cartridge movement, shielding, or damage.
SAURAN_GIANT_ESCAPE_RANGE = tonumber(os.getenv("QUINTRA_BOT_SAURAN_GIANT_ESCAPE_RANGE")
    or "20") or 20
if SAURAN_GIANT_ESCAPE_RANGE < 16 then SAURAN_GIANT_ESCAPE_RANGE = 16 end
if SAURAN_GIANT_ESCAPE_RANGE > 40 then SAURAN_GIANT_ESCAPE_RANGE = 40 end
-- At close range the Tail Spike pilot alternates a strike with a reset step.
-- Make that bounded beat explicit for matched-seed research: it is an input
-- policy only, never an attack-rate or invulnerability change in the ROM.
local SAURAN_GIANT_PULSE_PERIOD = tonumber(os.getenv("QUINTRA_BOT_SAURAN_GIANT_PULSE_PERIOD")
    or "2") or 2
if SAURAN_GIANT_PULSE_PERIOD < 2 then SAURAN_GIANT_PULSE_PERIOD = 2 end
if SAURAN_GIANT_PULSE_PERIOD > 8 then SAURAN_GIANT_PULSE_PERIOD = 8 end
-- Picsean's Undertow guard is a controller-search parameter, not an enemy or
-- player stat. Keep it bounded around the visible 32px giant body so sampled
-- policies cannot turn a normal ranged lane into blind full-room casting.
PICSEAN_GIANT_GUARD_RANGE = tonumber(os.getenv("QUINTRA_BOT_PICSEAN_GIANT_GUARD_RANGE")
    or "44") or 44
if PICSEAN_GIANT_GUARD_RANGE < 32 then PICSEAN_GIANT_GUARD_RANGE = 32 end
if PICSEAN_GIANT_GUARD_RANGE > 64 then PICSEAN_GIANT_GUARD_RANGE = 64 end
local trace_last, trace_count, trace_rows, trace_frames = nil, 0, {}, 0
-- #1475: an opt-in progress line, rewritten every PROGRESS_EVERY emulated
-- frames, so a run killed by a host timeout still says how far it got. It
-- only reads memory. Globals, not locals: the main chunk is near Lua's
-- 200-local limit.
PROGRESS_OUT = os.getenv("QUINTRA_BOT_PROGRESS_OUT")
PROGRESS_EVERY = 1800
progress_frames = 0
obs_rows, obs_last_room, obs_last_hp, obs_last_kind, obs_last_slot = {}, -1, -1, -1, -1
obs_last_charge, obs_last_shield, obs_last_iframes, obs_last_weapon = -1, -1, -1, -1
obs_last_threat, obs_last_threat_eta = -1, -1
-- A+B is edge-triggered by the cartridge: both buttons must become newly
-- pressed in the same poll.  The pilot ordinarily holds A to attack, so keep
-- this tiny input-only release state outside the dense rollout loop.
local convergence_prime = 0
local enemy_mask, enemy_seen = 0, {}
-- Host-only accumulation: frames spent inside the giant's 32px safety
-- envelope.  It complements collision-confirmed giant_overlap_damage so a
-- controller experiment can distinguish "too close often" from "too close
-- and actually pinned" without consuming cartridge RAM.
enemy_seen.giant_close_frames = 0
-- Merchant and wayfarer conversations are real full-screen states. The
-- controller may legitimately open one while attacking or approaching shop
-- wares, so finish that conversation with ordinary release/A/release/B edges
-- instead of continuing to route against a paused room behind the text.
-- SCREEN_DIALOG is 10 in the cartridge's public screen enum.
local dialog_input_phase = 0

function debug_log(line)
    console:log(line)
    if DEBUG_OUT then
        local df = io.open(DEBUG_OUT, "a")
        if df then df:write(line .. "\n"); df:close() end
    end
end

function debug_entity_summary(frame, room)
    if not DEBUG or EN == 0 then return end
    local enemies, player_shots, hostile_shots, pickups, effects = 0, 0, 0, 0, 0
    local shot = "-"
    for i = 0, 31 do
        local p = EN + i * 28
        local kind, flags = emu:read8(p), emu:read8(p + 1)
        if flags % 2 == 1 then
            if kind == 2 then enemies = enemies + 1
            elseif kind == 1 and math.floor(flags / 16) % 2 == 1 then
                player_shots = player_shots + 1
                if shot == "-" then
                    shot = string.format("%d,%d:%d,%d/t%d", emu:read8(p + 3),
                        emu:read8(p + 7), emu:read8(p + 10), emu:read8(p + 11),
                        emu:read8(p + 15))
                end
            elseif kind == 1 then hostile_shots = hostile_shots + 1
            elseif kind == 3 then pickups = pickups + 1
            elseif kind == 4 then effects = effects + 1 end
        end
    end
    debug_log(string.format(
        "BOTENTS f=%d room=%d enemy=%d pshot=%d hshot=%d pickup=%d fx=%d first=%s",
        frame, room, enemies, player_shots, hostile_shots, pickups, effects, shot))
end

function tick(keys)
    keys = keys or 0
    -- Optional human-skill filter (scripts/quintra_human_model.lua). Absent
    -- unless QUINTRA_BOT_SKILL/QUINTRA_STAGELOG_OUT loaded the module.
    if QH_FILTER then keys = QH_FILTER(keys) end
    if LS ~= 0 and emu:read8(LS) == 10 then
        dialog_input_phase = dialog_input_phase + 1
        -- #603 (corvin_spore_policy): repeat release/A/release/B in 4-frame
        -- beats for as long as the dialog is open. dialog_enter paints for
        -- about 7 frames without polling, so a 2-frame A pulse could land
        -- entirely inside it; and when B was already held in the room, the
        -- first poll after enter saw B with no new edge. Holding B after one
        -- pass then left a Mire reward dialog open for the rest of the run.
        local beat = (dialog_input_phase - 1) % 16
        if beat < 4 or (beat >= 8 and beat < 12) then
            keys = 0
        elseif beat < 8 then
            keys = KEY_A
        else
            keys = KEY_B
        end
    else
        dialog_input_phase = 0
    end
    -- Answer the #282 exit prompt like a player: A pulses only, 4 frames
    -- down and 4 up so a lagging loop still reads each edge, and nothing
    -- that would cancel it. Without this the pilot stood on the Riftwild
    -- gate for the rest of the run (#603).
    if EXIT_CONFIRM ~= 0 and emu:read8(EXIT_CONFIRM) % 4 ~= 0 then
        exit_confirm_phase = exit_confirm_phase + 1
        keys = (exit_confirm_phase % 8 < 4) and KEY_A or 0
    else
        exit_confirm_phase = 0
    end
    if TRACE_OUT then
        if trace_last == nil then
            trace_last, trace_count = keys, 1
        elseif keys == trace_last then
            trace_count = trace_count + 1
        else
            trace_rows[#trace_rows + 1] = string.format("%d,%d", trace_count, trace_last)
            trace_last, trace_count = keys, 1
        end
        trace_frames = trace_frames + 1
    end
    emu:setKeys(keys)
    emu:runFrame()
    tile_cache, puzzle_kind_cache, rune_layout_cache = {}, nil, nil
    if PROGRESS_OUT then
        progress_frames = progress_frames + 1
        if progress_frames % PROGRESS_EVERY == 0 then
            local pf = io.open(PROGRESS_OUT, "w")
            if pf then
                pf:write(string.format(
                    "frame=%d room=%d bosses=%d screen=%d hp=%d\n",
                    progress_frames, emu:read8(RS + 1), emu:read8(RS + 11),
                    LS ~= 0 and emu:read8(LS) or -1, emu:read8(PL + 2)))
                pf:close()
            end
        end
    end
end

function periodic_state(frame)
    local room_mode = ROOM_STATES and room_states_saved < ROOM_STATES_MAX
        and room_key() ~= room_state_key
    if not STATE_DIR or not STATE_REPORT
        or (not room_mode and (STATE_INTERVAL <= 0 or frame < STATE_NEXT))
        or RS == 0 or PL == 0 or LS == 0
        or emu:read8(LS) ~= 5 or emu:read8(PL + 2) == 0 then return end
    -- Generated room tiles use only 0..127. A high scratch bit proves the
    -- procgen/streaming transaction has not reached a save-safe frame yet.
    if TM ~= 0 then
        for i = 0, 339 do
            if emu:read8(TM + i) >= 128 then return end
        end
    end
    local scheduled, name = STATE_NEXT, nil
    if room_mode then
        scheduled, room_state_key = frame, room_key()
        room_states_saved = room_states_saved + 1
        name = string.format("room-r%d-c%d-f%06d.ss0", RUN, CLASS, frame)
    else
        while STATE_NEXT <= frame do STATE_NEXT = STATE_NEXT + STATE_INTERVAL end
        name = string.format("quintra-training-%04dm.ss0",
            math.floor(scheduled / 3600))
    end
    local path = STATE_DIR .. "/" .. name
    emu:setKeys(0)
    local state = emu:saveStateBuffer(0)
    if not state then error("mGBA could not serialize " .. path) end
    local sf = assert(io.open(path, "wb"))
    sf:write(state)
    sf:close()
    local report = assert(io.open(STATE_REPORT, "a"))
    report:write(string.format(
        "%s\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\t%d\n",
        name, scheduled, frame, emu:read8(RS + 1), emu:read8(RS + 11),
        emu:read8(PL + 2), emu:read8(RS + 17), emu:read8(RS + 18),
        emu:read8(LS), emu:read8(RS + 26), emu:read8(PL), read16(RS + 7)))
    report:close()
end

function finish_periodic_states()
    if not STATE_REPORT then return end
    local report = assert(io.open(STATE_REPORT, "a"))
    report:write("DONE\n")
    report:close()
end

function observe_trace(frame, room, world_mode, world_screen, px, py,
    hp, hp_max, mp, mp_max, target, threat, keys, room_age,
    weapon, active_charge, shield_timer, iframes)
    if not OBS_TRACE_OUT then return end
    local kind = target and target.kind or 255
    local slot = target and target.slot or 255
    local projectile = quintra_nearest_hostile_projectile(px, py)
    -- Fixed-rate rows make frame-skip learning deterministic; state changes
    -- ensure a transition, weapon swap, cooldown edge, recovery window, or
    -- health loss is never hidden between beats. Timers are bucketed to the
    -- same eight-frame observation beat so their per-frame countdown cannot
    -- accidentally turn a long endurance trace into a raw frame dump.
    if frame % 8 ~= 0 and room == obs_last_room and hp == obs_last_hp
        and kind == obs_last_kind and slot == obs_last_slot
        and math.floor(active_charge / 8) == obs_last_charge
        and math.floor(shield_timer / 8) == obs_last_shield
        and math.floor(iframes / 8) == obs_last_iframes
        and weapon == obs_last_weapon
        and (threat and 1 or 0) == obs_last_threat
        and (threat and threat.hit_in or 255) == obs_last_threat_eta
        -- Preserve the short approach itself. A fast shot can be born and
        -- collide between ordinary eight-frame samples; once it is near the
        -- hero, each frame is useful diagnostic/RL state rather than noise.
        and (not projectile or projectile.d > 40) then return end
    obs_rows[#obs_rows + 1] = string.format(
        "%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d",
        frame, room, world_mode, world_screen, px, py, hp, hp_max, mp, mp_max,
        kind, target and target.hp or 255, target and target.x or 255,
        target and target.y or 255, target and target.giant or 0,
        target and target.pattern or 0, threat and 1 or 0,
        threat and threat.hit_in or 255, threat and threat.x or 255,
        -- Whole pixels: a bullet-kit shot flies at a fraction (#1766), and
        -- %d on one raises in Lua 5.4, which ended every traced run.
        threat and threat.y or 255, threat and math.floor(threat.vx) or 0,
        threat and math.floor(threat.vy) or 0,
        projectile and projectile.x or 255, projectile and projectile.y or 255,
        projectile and math.floor(projectile.vx) or 0,
        projectile and math.floor(projectile.vy) or 0,
        projectile and projectile.d or 255, keys,
        room_age, weapon, active_charge, shield_timer, iframes)
    obs_last_room, obs_last_hp, obs_last_kind, obs_last_slot = room, hp, kind, slot
    obs_last_charge = math.floor(active_charge / 8)
    obs_last_shield = math.floor(shield_timer / 8)
    obs_last_iframes = math.floor(iframes / 8)
    obs_last_weapon = weapon
    obs_last_threat = threat and 1 or 0
    obs_last_threat_eta = threat and threat.hit_in or 255
end

function tap(key)
    tick(key); tick(key); tick(0); tick(0)
end

function read16(address)
    return emu:read8(address) + emu:read8(address + 1) * 256
end

-- The stage objectives are real progression gates. Reading their public run
-- state lets this controller follow the same generated quest chain shown by
-- the Compass instead of assuming obsolete fixed room numbers.
function stage_trial_missing()
    if RS == 0 then return false end
    return emu:read8(RS + 27) % 2 == 0
end

function stage_sigil_missing()
    if RS == 0 then return false end
    local stage = emu:read8(RS + 11) % 9
    local bit = 2 ^ stage
    return math.floor(read16(RS + 23) / bit) % 2 == 0
end

function stage_warden_missing()
    if RS == 0 then return false end
    return math.floor(emu:read8(RS + 27) / 8) % 2 == 0
end

function stage_waystone_missing()
    if RS == 0 then return false end
    local size = dungeon_size(emu:read8(RS + 11))
    return size >= 12 and math.floor(emu:read8(RS + 27) / 128) % 2 == 0
end

function stage_deep_warden_missing()
    if RS == 0 then return false end
    local size = dungeon_size(emu:read8(RS + 11))
    return size >= 14 and math.floor(emu:read8(RS + 28) / 128) % 2 == 0
end

function stage_deep_phase_missing()
    if RS == 0 then return false end
    local size = dungeon_size(emu:read8(RS + 11))
    return size >= 20 and math.floor(emu:read8(RS + 28) / 4) % 2 == 0
end

function stage_deep_gate_missing()
    if RS == 0 then return false end
    return math.floor(emu:read8(RS + 27) / 64) % 2 == 0
end

function mission_goal_cell()
    if stage_trial_missing() then return emu:read8(RS + 39) end
    local order = emu:read8(RS + 38) % 2
    if order == 1 then
        if stage_warden_missing() then return emu:read8(RS + 41) end
        if stage_sigil_missing() then return emu:read8(RS + 40) end
    else
        if stage_sigil_missing() then return emu:read8(RS + 40) end
        if stage_warden_missing() then return emu:read8(RS + 41) end
    end
    if stage_waystone_missing() then return emu:read8(RS + 42) end
    if stage_deep_warden_missing() then return emu:read8(RS + 43) end
    if stage_deep_phase_missing() then return emu:read8(RS + 44) end
    if stage_deep_gate_missing() then return emu:read8(RS + 45) end
    return dungeon_size(emu:read8(RS + 11)) - 1
end

function current_room_is_warden()
    if RS == 0 then return false end
    local local_room = dungeon_local(emu:read8(RS + 1), emu:read8(RS + 11))
    return local_room == emu:read8(RS + 41)
        or local_room == emu:read8(RS + 43)
        or (dungeon_size(emu:read8(RS + 11)) >= 19 and local_room == 15)
end

function read_i16(address)
    local value = read16(address)
    return value >= 0x8000 and value - 0x10000 or value
end

-- #203: a generated pocket can strand an ordinary enemy where no body-valid
-- position has a firing lane to it (Picsean, Easy run 4: a Rope at 80,32
-- behind blocks while the reachable floor covered 27,957 positions). The
-- capped lane search could never say "unreachable", so a required trial
-- room held the pilot for 78k of 80k frames and its puzzle was never tried.
-- After a long stall on a stationary target, flood the whole reachable floor
-- once; if no position can hit the target, ignore that slot until it moves
-- or the room changes.
unreachable_targets = {}
-- #962: progress toward a sleeping (streamed, off-camera) target. Walking
-- at it is the only way to wake it, and nothing watched that walk: Sauran
-- dithered 18 px for 5,000 frames toward a Blue Crawler in run-two room 7
-- (RIGHT+A, then DOWN, every few frames). With no step closer in
-- SLEEPER_PROGRESS_FRAMES it is stranded for the room like an unreachable
-- awake target, and the bot fights or routes on.
SLEEPER_PROGRESS_FRAMES = tonumber(os.getenv("QUINTRA_BOT_SLEEPER_PROGRESS") or "") or 600
SLEEPER_WATCH_GAP = 60
sleeper_watch = {slot=-1, best=0, since=0, last=-1}

function sleeper_stalled(target, px, py, now)
    local d = math.abs(target.x - px) + math.abs(target.y - py)
    -- Inside target_step's 8-tile approach the walk is done: a body that
    -- reads asleep there is mid-blink (a Stage Reaper between casts, 15 px
    -- away), not out of reach. Stranding it lost the mini-boss route on two
    -- of six escort holds.
    if math.max(math.abs(target.x - px), math.abs(target.y - py)) <= 64 then
        sleeper_watch = {slot=-1, best=0, since=0, last=-1}
        return false
    end
    -- A real break restarts the watch: the bot turns to awake bodies in
    -- between (a 300-frame Facet Ram fight 116 px south of a blinking
    -- Reaper, escort hold 5), and that is not a failed approach. Short
    -- gaps are part of the dither itself (the room-7 walk alternated with
    -- other branches every few frames), so they do not.
    if sleeper_watch.slot ~= target.slot
        or now - sleeper_watch.last > SLEEPER_WATCH_GAP then
        sleeper_watch = {slot=target.slot, best=d, since=now, last=now}
        return false
    end
    sleeper_watch.last = now
    if d + 2 <= sleeper_watch.best then
        sleeper_watch.best, sleeper_watch.since = d, now
        return false
    end
    return now - sleeper_watch.since >= SLEEPER_PROGRESS_FRAMES
end
function target_has_reachable_lane(px, py, ex, ey, range)
    local stride = QUINTRA_ARENA_W
    local max_x, max_y = QUINTRA_ARENA_W - 14, QUINTRA_ARENA_H - 16
    local qx, qy, head, tail = {px}, {py}, 1, 1
    local seen = {[py * stride + px] = true}
    while head <= tail do
        local x, y = qx[head], qy[head]; head = head + 1
        if fold_star_shot_lane(x, y, ex, ey, range) then return true end
        for d = 1, 4 do
            local nx, ny = x + CARD_DX[d], y + CARD_DY[d]
            local nk = ny * stride + nx
            if nx >= 0 and nx <= max_x and ny >= 0 and ny <= max_y
                and not seen[nk] and can_step(x, y, CARD_KEYS[d]) then
                seen[nk] = true
                tail = tail + 1; qx[tail], qy[tail] = nx, ny
            end
        end
    end
    return false
end

ENEMY_KIND_BUBBLE = 44           -- enemies.h ENEMY_BUBBLE
ENEMY_AUX_BUBBLE_IMMORTAL = 0xB7 -- entity.h
function enemy_target(px, py, preferred_kind)
    local best, bestd = nil, 65535
    local sleeper, sleeperd = nil, 65535
    local streamed_court = QUINTRA_ARENA_W > 160 or QUINTRA_ARENA_H > 136
    if EN == 0 then return nil end
    for i = 0, 31 do
        local p = EN + i * 28
        if emu:read8(p) == 2 and emu:read8(p + 1) % 2 == 1 then
            local kind = emu:read8(p + 17)
            if kind < 31 and not enemy_seen[kind] then
                enemy_seen[kind] = true
                enemy_mask = enemy_mask + 2 ^ kind
            end
            -- fix8_t is signed 24.8 here; byte +1 is the on-screen integer.
            local ex, ey = emu:read8(p + 3), emu:read8(p + 7)
            local stranded = unreachable_targets[i]
            if stranded and (math.abs(stranded.x - ex) > 8
                    or math.abs(stranded.y - ey) > 8) then
                unreachable_targets[i], stranded = nil, nil
            end
            -- An immortal Bubble (ENEMY_BUBBLE tagged ENEMY_AUX_BUBBLE_IMMORTAL
            -- in ai_data[2], entity.h) rejects every hit and never holds a
            -- room's clear. Chasing it as the nearest target kept Picsean in
            -- a Void Sanctum room for 4,400 frames, chipped to death, once
            -- #903's knockback clamp moved her route (#899). The PyBoy
            -- pilot skips it the same way (#902).
            local immortal = kind == ENEMY_KIND_BUBBLE
                and emu:read8(p + 19) == ENEMY_AUX_BUBBLE_IMMORTAL
            if (preferred_kind == nil or kind == preferred_kind)
                and not stranded and not immortal then
                local d = math.abs(ex - px) + math.abs(ey - py)
                local visible = math.floor(emu:read8(p + 1) / 4) % 2 == 1
                local candidate = {
                    x=ex, y=ey, slot=i, hp=emu:read8(p + 14),
                    kind=kind, state=emu:read8(p + 15),
                    clock=emu:read8(p + 18), state6=emu:read8(p + 23),
                    giant=(kind == 1) and emu:read8(p + 20) or 0,
                    pattern=emu:read8(p + 19),
                    collapse=emu:read8(p + 21),
                    safe_slot=emu:read8(p + 22),
                    -- Cinder Rex deliberately clears EF_ON_SCREEN while its
                    -- furnace armor is closed; that bit is targetability for
                    -- this boss, not camera sleep. Treating it like a distant
                    -- streamed enemy made the pilot charge into all five
                    -- bodies throughout every armored formation.
                    asleep=streamed_court and not visible
                        and not (kind == 1 and emu:read8(p + 19) == 2)
                }
                -- Wide Riftwild courts stream entities with the camera. Fight
                -- an awake body before choosing a nearer off-camera sleeper;
                -- otherwise ranged standoff can halt just outside the wake
                -- sector forever. If only sleepers remain, return the nearest
                -- one explicitly so the controller can approach and wake it.
                if candidate.asleep then
                    if d < sleeperd then
                        sleeper, sleeperd = candidate, d
                    end
                elseif d < bestd then
                    best, bestd = candidate, d
                end
            end
        end
    end
    return best or sleeper
end

-- A class signature is not always a single-target attack.  The Wolfkin's
-- eight-way Howl is best spent into a crowd (or a boss at claw range), so the
-- observer needs a small, read-only local population count rather than waiting
-- for an arbitrary global timer to happen during a fight.
function hostile_count_near(px, py, radius)
    local count = 0
    if EN == 0 then return 0 end
    for i = 0, 31 do
        local p = EN + i * 28
        if emu:read8(p) == 2 and emu:read8(p + 1) % 2 == 1 then
            local ex, ey = emu:read8(p + 3), emu:read8(p + 7)
            if math.max(math.abs(ex - px), math.abs(ey - py)) <= radius then
                count = count + 1
            end
        end
    end
    return count
end

-- Boss timing must not depend on aim selection: a minion, a temporary target
-- loss while navigating cover, or a player shot can make enemy_target nil for
-- a frame even though the large boss is still alive.  The giant marker lives
-- in ai_data[3] at entity byte +20.
function giant_active()
    if EN == 0 then return false end
    for i = 0, 31 do
        local p = EN + i * 28
        if emu:read8(p) == 2 and emu:read8(p + 1) % 2 == 1
            and emu:read8(p + 17) == 1 and emu:read8(p + 20) ~= 0 then
            return true
        end
    end
    return false
end

function leech_attached()
    if EN == 0 then return false end
    for i = 0, 31 do
        local p = EN + i * 28
        if emu:read8(p) == 2 and emu:read8(p + 1) % 2 == 1
            and emu:read8(p + 17) == 13 and emu:read8(p + 23) ~= 0 then
            return true
        end
    end
    return false
end

-- The bullet kit's shots (#1766, bullet_kit.h) fly at 8.8 speeds: the
-- fraction is in the pad bytes, and ai_data[6] says so. Without it a
-- 2.25 px needle reads as 2.
function quintra_kit_velocity(p, vx, vy)
    if emu:read8(p + 23) ~= 0xD1 or emu:read8(p + 1) < 128 then return vx, vy end
    return vx + emu:read8(p + 5) / 256, vy + emu:read8(p + 9) / 256
end

function projectile_threat(px, py)
    local best, bestd = nil, 33
    local collision_mode = THREAT_POLICY == "collision"
        or ((THREAT_POLICY == "adaptive" or THREAT_POLICY == "classwise")
            and (CLASS == 1 or CLASS == 2 or CLASS == 3))
    if EN == 0 then return nil end
    for i = 0, 31 do
        local p = EN + i * 28
        local flags = emu:read8(p + 1)
        if emu:read8(p) == 1 and flags % 2 == 1
            and math.floor(flags / 16) % 2 == 0 then
            local ex, ey = emu:read8(p + 3), emu:read8(p + 7)
            local vx, vy = emu:read8(p + 10), emu:read8(p + 11)
            if vx >= 128 then vx = vx - 256 end
            if vy >= 128 then vy = vy - 256 end
            vx, vy = quintra_kit_velocity(p, vx, vy)
            local d = math.abs(ex - px) + math.abs(ey - py)
            local approaching = (px - ex) * vx + (py - ey) * vy > 0
            -- Match combat.c's hero hurtbox: x+5..x+11, y+9..y+15.
            -- Always retain the short collision forecast, even for the
            -- broad proximity selector: Picsean uses a near warning to
            -- raise Undertow, but should only spend a movement-dodge on a
            -- shot that actually intersects the hero's feet box.
            -- Projectiles advance before combat resolves, so inspect the
            -- same next-frame positions. Eight frames covers the full dash
            -- setup without reacting to distant fire forever.
            -- The Reaper's mortal scythe (reaper_cast.c, aux 0xE1) cuts the
            -- hero to one heart. It is aimed when it leaves the blade, flies
            -- 2 px a frame, and is larger than an ordinary bullet (hitbox
            -- 0xAA). Predict it for every kit, with its real size and a
            -- 16-frame horizon, so the dash starts while the lane is still
            -- open: Wolfkin's proximity rule let it land on two cadence
            -- seeds (#603).
            local mortal = emu:read8(p + 23) == 0xE1
            local size, horizon = 6, 8
            if mortal then
                size, horizon = math.max(6, math.floor(emu:read8(p + 25) / 16)), 16
            end
            local hit_in = nil
            for step = 1, horizon do
                local bx, by = ex + vx * step, ey + vy * step
                if bx + size > px + 5 and bx < px + 11
                    and by + size > py + 9 and by < py + 15 then
                    hit_in = step
                    break
                end
            end
            if mortal and DEBUG then
                debug_log(string.format("BOTSCYTHE f=%d shot=%d,%d v=%d,%d hero=%d,%d hit_in=%s size=%d",
                    emu:currentFrame(), ex, ey, vx, vy, px, py, tostring(hit_in), size))
            end
            if mortal and hit_in ~= nil then
                -- Always the first answer, ahead of any nearer bullet.
                return {x=ex, y=ey, vx=vx, vy=vy, hit_in=hit_in, mortal=true}
            end
            if ((collision_mode and hit_in ~= nil)
                    or (not collision_mode and approaching))
                and d < bestd then
                best, bestd = {x=ex, y=ey, vx=vx, vy=vy, hit_in=hit_in}, d
            end
        end
    end
    return best
end

-- The kit's pearl (#1766, bullet_bat.c): a big slow orb any hero bats back
-- with A. The Unnamer's Refusal (#1910) opens to nothing else. As one comes in
-- the bot plants its feet and lets A go, then presses it once within reach (14
-- px between centres; 20 on Easy): a press swings for 8 passes and rests 20.
QuintraPearl = {held = 0}
function QuintraPearl.filter(px, py, keys)
    local P = QuintraPearl
    if P.held > 0 then P.held = P.held - 1 return KEY_A end
    if EN == 0 then return keys end
    local near = nil
    for i = 0, 31 do
        local p = EN + i * 28
        local flags = emu:read8(p + 1)
        if emu:read8(p) == 1 and flags % 2 == 1 and flags % 32 < 16
            and emu:read8(p + 23) == 0xD1 and emu:read8(p + 15) == 8 then
            local dx = emu:read8(p + 3) - px
            local dy = emu:read8(p + 7) - 4 - py
            local vx, vy = emu:read8(p + 10), emu:read8(p + 11)
            if vx >= 128 then vx = vx - 256 end
            if vy >= 128 then vy = vy - 256 end
            local d = math.max(math.abs(dx), math.abs(dy))
            if d <= 60 and dx * vx + dy * vy <= 0 and (near == nil or d < near) then near = d end
        end
    end
    if near == nil then return keys end
    if near <= 12 then P.held = 2 return KEY_A end
    return 0
end

-- Keep raw hostile-projectile context alongside the policy's stricter
-- collision prediction. A nil `projectile_threat` can mean either that the
-- lane is genuinely safe or that the heuristic failed to classify a live
-- shot. This nearest sample makes the distinction visible in offline replay
-- and RL data without writing cartridge memory or changing controller input.
function quintra_nearest_hostile_projectile(px, py)
    local best, bestd = nil, 65535
    if EN == 0 then return nil end
    for i = 0, 31 do
        local p = EN + i * 28
        local flags = emu:read8(p + 1)
        if emu:read8(p) == 1 and flags % 2 == 1
            and math.floor(flags / 16) % 2 == 0 then
            local ex, ey = emu:read8(p + 3), emu:read8(p + 7)
            local vx, vy = emu:read8(p + 10), emu:read8(p + 11)
            local d = math.abs(ex - px) + math.abs(ey - py)
            if vx >= 128 then vx = vx - 256 end
            if vy >= 128 then vy = vy - 256 end
            vx, vy = quintra_kit_velocity(p, vx, vy)
            if d < bestd then
                best, bestd = {x=ex, y=ey, vx=vx, vy=vy, d=d}, d
            end
        end
    end
    return best
end

-- Hearts, currency, passive relics, and MP are part of the run economy.
-- Weapon swaps remain outside the comparable class policy; shops are handled
-- separately below so purchases can be measured without treating wares as
-- free loot.
-- Pickups the cart keeps refusing. A capped or no-room item
-- (pickup.c: refuse_capped_item, apply_item_effects) stays on the floor
-- under the hero with a refusal cue, and the generic loot route then
-- pressed into it for the rest of the run (wolfkin_shop_exit after #801:
-- 5,000 frames on item 10 in the Ember boss room, #603). Once the hero's
-- 16x16 body has overlapped one pickup for a second without collecting
-- it, skip it for the rest of that room.
pickup_refused, pickup_refused_room, pickup_overlap = {}, -1, {}
function pickup_note_overlap(i, ex, ey, px, py, kind)
    local room_now = RS ~= 0 and emu:read8(RS + 1) or 0
    if room_now ~= pickup_refused_room then
        pickup_refused, pickup_refused_room, pickup_overlap = {}, room_now, {}
    end
    local key = i * 65536 + ex * 256 + ey
    if pickup_refused[key] then return true end
    if kind == 11 then return false end
    if px + 16 > ex and ex + 6 > px and py + 16 > ey and ey + 6 > py then
        pickup_overlap[key] = (pickup_overlap[key] or 0) + 1
        if pickup_overlap[key] >= 60 then
            pickup_refused[key] = true
            if DEBUG then
                debug_log(string.format("BOTREFUSED room=%d slot=%d kind=%d at=%d,%d",
                    room_now, i, kind, ex, ey))
            end
            return true
        end
    end
    return false
end

-- #1546: a drop the route can never reach. target_step plans in 8px body
-- cells from the drop's own cell, (ey + 4) / 8; a drop against the north
-- wall sits in row 1, which no body cell can occupy, so the route stops on
-- the nearest cell and dithers UP/DOWN beside it for the rest of the run
-- (vespine-rope, room 16: hero (55,11), coin (75,11), 20,000 frames), though
-- the cart's pickup box is five pixels away. When the hero's distance to the
-- loot it is walking to has not improved for LOOT_GIVE_UP_FRAMES, that drop
-- joins pickup_refused for the rest of the room, as a refused one does.
-- Rift Sigils and Colossus relics keep their own routes and are not judged.
LOOT_GIVE_UP_FRAMES = 600
LOOT_PURSUIT_GAP = 30     -- a pursuit interrupted this long starts over
loot_pursuit = nil
function loot_pursuit_stale(loot, px, py, now)
    if loot.key == nil then return false end
    local room_now = RS ~= 0 and emu:read8(RS + 1) or 0
    local d = math.abs(loot.x - px) + math.abs(loot.y - py)
    local p = loot_pursuit
    if p == nil or p.room ~= room_now or p.key ~= loot.key
        or now - p.seen > LOOT_PURSUIT_GAP then
        loot_pursuit = {room=room_now, key=loot.key, best=d, since=now, seen=now}
        return false
    end
    p.seen = now
    if d < p.best then
        p.best, p.since = d, now
        return false
    end
    if now - p.since < LOOT_GIVE_UP_FRAMES then return false end
    if room_now ~= pickup_refused_room then
        pickup_refused, pickup_refused_room, pickup_overlap = {}, room_now, {}
    end
    pickup_refused[loot.key] = true
    loot_pursuit = nil
    if DEBUG then
        debug_log(string.format("BOTLOOTGIVEUP room=%d pos=%d,%d loot=%d,%d best=%d",
            room_now, px, py, loot.x, loot.y, p.best))
    end
    return true
end

function pickup_target(px, py, hp, hp_max, coins, hearts_only)
    local best, bestd = nil, 65535
    local sigil, sigild = nil, 65535
    if EN == 0 then return nil end
    for i = 0, 31 do
        local p = EN + i * 28
        local kind = emu:read8(p + 17)
        if emu:read8(p) == 3 and emu:read8(p + 1) % 2 == 1
            -- Rift Sigils are a hard progression objective, not ordinary
            -- loot: skipping one makes the sanctuary gate correctly refuse
            -- the boss. The controller-only agent must seek it just like a
            -- heart or relic before it can make a meaningful balance claim.
            and (kind <= 3 or kind == 6 or kind == 11 or kind == 14)
            and (not hearts_only or kind == 0)
            -- Full-health hearts intentionally remain on the floor: the
            -- cartridge preserves their value rather than consuming them
            -- with a misleading chime. Do not route an agent forever toward
            -- a reward that the real collision rule will correctly refuse.
            and (kind ~= 0 or hp < hp_max)
            -- Capped coins deliberately remain visible and chime on contact
            -- without being consumed. Do not let an endurance pilot orbit
            -- that valid player-facing contract forever after reaching 999.
            and (kind ~= 1 and kind ~= 2 or coins < 999)
            -- Likewise an MP wisp stays put while MP is full (pickup.c,
            -- PICKUP_MP). After Cinder Rex the pilot stood beside one for
            -- 130k frames and never left the arena (#603, town_continuation).
            and (kind ~= 6 or PL == 0 or emu:read8(PL + 4) < emu:read8(PL + 3)) then
            local ex, ey = emu:read8(p + 3), emu:read8(p + 7)
            -- Byte values above the visible bounds represent negative/off-map
            -- drops (for example, an enemy dying against the north wall).
            local boundary_drop = (ey < 24 and (ex < 64 or ex > 88))
                or (ey > 104 and (ex < 64 or ex > 88))
                or (ex < 24 and (ey < 52 or ey > 76))
                or (ex > QUINTRA_ARENA_W - 24 and (ey < 52 or ey > 76))
            -- A relic the cart refused (see BOTRELICREFUSED) stays where it
            -- lay; ordinary loot routing must not camp on it either.
            local refused = kind == 3 and boss_relic_ignore ~= nil
                and RS ~= 0 and boss_relic_ignore.room == emu:read8(RS + 1)
                and boss_relic_ignore.x == ex and boss_relic_ignore.y == ey
            if ex <= QUINTRA_ARENA_W - 8 and ey <= 128 and not boundary_drop
                and not refused
                and not pickup_note_overlap(i, ex, ey, px, py, kind) then
                local d = math.abs(ex - px) + math.abs(ey - py)
                -- Player coordinates are feet-anchored; ordinary drops drift
                -- into that box, but a persistent Rift Sigil does not. Aim
                -- its contact point eight pixels above the sprite origin so
                -- the controller actually overlaps it instead of camping one
                -- pixel below forever.
                local target_y = (kind == 11) and (ey - 8) or ey
                -- A Sigil is a hard gate, not just high-value loot.  Choose
                -- it before any nearby coin/heart so the bot cannot leave
                -- its fixture room and later mistake the sanctuary lock for
                -- a navigation failure.
                if kind == 11 then
                    if d < sigild then
                        sigil, sigild = {x=ex, y=target_y, kind=kind}, d
                    end
                elseif d < bestd then
                    best, bestd = {x=ex, y=target_y,
                        key=i * 65536 + ex * 256 + ey}, d
                end
            end
        end
    end
    return sigil or best
end

-- A colossus reward is the guaranteed build step between boss rooms. Generic
-- loot routing may choose a nearer coin or heart and then immediately take
-- the newly unsealed door; make the observed boss orb an explicit priority so
-- the pilot proves that its recorded power curve was actually collected.
-- This reads the same public pickup state as normal loot routing and still
-- reaches it only through ordinary D-pad input.
function quintra_boss_relic_target()
    local p
    if EN == 0 or boss_relic_pending == 0 or boss_relic_slot == nil
        or boss_relic_slot < 0 then return nil end
    p = EN + boss_relic_slot * 28
    if emu:read8(p) ~= 3 or emu:read8(p + 1) % 2 == 0
        or emu:read8(p + 17) ~= 3 then return nil end
    return {x=emu:read8(p + 3), y=emu:read8(p + 7), kind=3}
end

-- Loose weapon orbs are an explicit build choice. The comparable class pilot
-- does not route toward them, but combat movement can still cross one. Report
-- that overlap to the final input stage so a fresh attack edge cannot
-- accidentally confirm a trade; navigation itself remains untouched.
function quintra_on_weapon_orb(px, py, margin)
    margin = margin or 0
    if EN == 0 then return false end
    for i = 0, 31 do
        local p = EN + i * 28
        if emu:read8(p) == 3 and emu:read8(p + 1) % 2 == 1
            and emu:read8(p + 17) == 5 then
            local ex, ey = emu:read8(p + 3), emu:read8(p + 7)
            -- Mirror aabb_overlap_player_wide(): harmless loot follows the
            -- complete visible 16x16 champion, including shoulders beside
            -- walls where the feet cannot move any closer.
            if px + 16 + margin > ex and ex + 6 + margin > px
                and py + 16 + margin > ey and ey + 6 + margin > py then
                return true
            end
        end
    end
    return false
end

-- Village weapon shelves sell on contact, unlike loose A-confirmed orbs.
-- Return the shelf coordinates when a prospective feet box enters its
-- approach margin so generic diagonal/stuck recovery cannot silently choose
-- a different build while crossing the market.
function quintra_weapon_shop_overlap(px, py, margin)
    margin = margin or 0
    if EN == 0 then return nil end
    for i = 0, 31 do
        local p = EN + i * 28
        if emu:read8(p) == 3 and emu:read8(p + 1) % 2 == 1
            and emu:read8(p + 17) == 4 and emu:read8(p + 18) == 8 then
            local ex, ey = emu:read8(p + 3), emu:read8(p + 7)
            if px + 16 + margin > ex and ex + 6 + margin > px
                and py + 16 + margin > ey and ey + 6 + margin > py then
                return ex, ey
            end
        end
    end
    return nil
end

-- Riftwild is intentionally not a loot-clear arena: ordinary drops there
-- would make controller telemetry depend on optional fights.  Its one
-- authored exception is the Riftwell, a visible once-per-region recovery
-- landmark.  Seeking it when a resource is genuinely missing exercises the
-- same walk-into interaction a player uses, rather than falsely treating
-- every post-boss crossing as a no-healing gauntlet.
-- A well the route never closes on is given up like any other drop
-- (loot_pursuit_stale, #1892's CI). A Hex Walker stood by the first one: the
-- well drew a hurt hero in, the 56 px flee step turned him back to the exit,
-- and he paced between the two for 10,000 frames, two rooms into the run.
function riftwell_target(px, py, hp, hp_max, mp, mp_max)
    local best, bestd = nil, 65535
    if EN == 0 or (hp >= hp_max and mp >= mp_max) then return nil end
    local given_up = RS ~= 0 and pickup_refused_room == emu:read8(RS + 1)
        and pickup_refused or {}
    for i = 0, 31 do
        local p = EN + i * 28
        if emu:read8(p) == 3 and emu:read8(p + 1) % 2 == 1
            and emu:read8(p + 17) == 16 then
            local ex, ey = emu:read8(p + 3), emu:read8(p + 7)
            local d = math.abs(ex - px) + math.abs(ey - py)
            local key = i * 65536 + ex * 256 + ey
            if ex <= 152 and ey <= 128 and d < bestd and not given_up[key] then
                best, bestd = {x=ex, y=ey, kind=16, key=key}, d
            end
        end
    end
    return best
end

-- Choose an affordable ware through the public walk-into purchase mechanic.
-- Missing health wins; otherwise prefer a deterministic build-changing offer
-- over the sealed general relic. This reads state to decide, but—as with aim
-- and routing—changes the cartridge only through controller input.
function shop_target(px, py, hp, hp_max, mp_max, coins)
    local best, best_score, bestd = nil, -1, 65535
    if EN == 0 then return nil end
    for i = 0, 31 do
        local p = EN + i * 28
        if emu:read8(p) == 3 and emu:read8(p + 1) % 2 == 1
            and emu:read8(p + 17) == 4 then
            local ware, price = emu:read8(p + 18), emu:read8(p + 19)
            if coins >= price then
                local score = (ware == 0 and hp + 1 < hp_max) and 100
                    or (ware == 3 and 90)
                    -- The village Vampiric Sigil is a sustain build choice,
                    -- not decorative shop stock the controller always skips.
                    or (ware == 6 and hp + 2 < hp_max and 92)
                    or (ware == 6 and 82)
                    or (ware == 4 and mp_max < 20 and 85)
                    or (ware == 2 and hp_max < 16 and 80)
                    or (ware == 8 and 88)
                    -- v0.18.88 specialty shelves: accept Glass only when the
                    -- run can pay its permanent heart stake, value a Phoenix
                    -- more highly while wounded, and exercise Echo/Draught
                    -- as real build choices rather than invisible stock.
                    or (ware == 9 and hp_max >= 8 and 86)
                    or (ware == 10 and hp * 2 <= hp_max and 94)
                    or (ware == 10 and 84)
                    or (ware == 11 and mp_max < 20 and 78)
                    or (ware == 11 and 74)
                    or (ware == 12 and 89)
                    or (ware == 13 and 88)
                    or (ware == 14 and 86)
                    or (ware == 15 and 91)
                    or (ware == 16 and mp_max > 4 and 82)
                    or (ware == 16 and 76)
                    or (ware == 5 and 75)
                    or (ware == 7 and 60)
                    or (ware == 1 and 70) or -1
                local ex, ey = emu:read8(p + 3), emu:read8(p + 7)
                local d = math.abs(ex - px) + math.abs(ey - py)
                -- A score of -1 means "not part of this comparable build",
                -- not a weak preference. Letting it tie the initial sentinel
                -- made a full-health pilot auto-buy the nearest unselected
                -- shelf and then walk through the weapon counter.
                if score >= 0
                    and (score > best_score or (score == best_score and d < bestd)) then
                    best, best_score, bestd = {x=ex, y=ey}, score, d
                end
            end
        end
    end
    return best
end

-- Record whether the controller actually reached a stocked shop, independent
-- of whether it can yet afford (or needs) an item there. Purchases remain a
-- separate outcome so the endurance gate measures shop reachability rather
-- than a particular class's economy preference.
function room_has_shop_ware()
    if EN == 0 then return false end
    for i = 0, 31 do
        local p = EN + i * 28
        if emu:read8(p) == 3 and emu:read8(p + 1) % 2 == 1
            and emu:read8(p + 17) == 4 then
            return true
        end
    end
    return false
end

function walkable(tile)
    -- Procgen temporarily uses bit 7 to mark the champion-reachable body
    -- component while placing enemies.  Cartridge collision and the authored
    -- terrain vocabulary concern the low seven bits; tolerate that private
    -- marker in a live observation too so a delayed/visible cleanup frame
    -- cannot invert the controller's navigation graph.
    tile = tile % 128
    return tile == 1 or tile == 3 or tile == 19 or tile == 20
        or tile == 23 or tile == 31 or tile == 33 or tile == 34
        or tile == 7 or (tile >= 9 and tile <= 18)
        -- Match room_tile_walkable() in the actual ROM: villages/Riftwild
        -- use the outdoor surfaces and 55..63 are traversable colossal
        -- projection art. Omitting the latter made the input agent believe
        -- the opening giant was an impassable wall while humans crossed it.
        or tile == 35 or tile == 36 or (tile >= 55 and tile <= 63)
        -- Seed-stable Riftwild flower patches are meadow floor.  The other
        -- landmark families (water, standing stones, and stumps) remain
        -- deliberately solid in both the cartridge and this input pilot.
        or tile == 96
        -- Ranges room_tile_walkable() gained after this mirror was written
        -- (#603): HEXA_BG_TILE 40..54, the Riftwild worn-earth trails
        -- BGT_WILD_MUD..BGT_WILD_SNOW 105..107 (#133), the rune note plates
        -- BGT_NOTE_0..BGT_NOTE_FLASH 111..121 and BGT_SWITCH_PRESSED 122.
        -- Treating trails as walls left the pilot on its first outdoor
        -- screen.
        or (tile >= 40 and tile <= 54)
        or (tile >= 105 and tile <= 107)
        -- note plates, the pressed switch and a dormant spawn source (#1337)
        or (tile >= 111 and tile <= 123)
end

-- Strategic routes avoid known floor hazards when a safe lane exists. Pixel
-- collision still treats spikes as physically walkable, so an emergency
-- dodge or a hero already standing on one can always escape.
-- route_spikes_ok lifts that preference for one wide door route that has
-- no safe lane at all (see wide_cardinal_route_step).
route_spikes_ok = false
-- #1536: set for the frame when a door route had no spike-free lane and was
-- planned across spikes (wide_cardinal_route_step). The general hazard
-- sanitizer then lets that step onto the spikes: stripping it pinned Sauran
-- for 25k frames in a stage-1 court whose only exit from a spike-ringed
-- pocket was up through the spikes the Stage Reaper fight left (fixed seed
-- 2064128163, room 10).
door_spike_crossing = false
function path_walkable(tile)
    return (tile ~= 31 or route_spikes_ok) and walkable(tile)
end

function navigation_walkable(tile)
    return path_walkable(tile)
end

function body_walkable(cx, cy)
    local cols = math.floor(QUINTRA_ARENA_W / 8)
    local rows = math.floor(QUINTRA_ARENA_H / 8)
    if cx < 1 or cx > cols - 1 or cy < 1 or cy > rows - 1 then return false end
    return navigation_walkable(tile_at_px((cx - 1) * 8, (cy - 1) * 8))
        and navigation_walkable(tile_at_px(cx * 8, (cy - 1) * 8))
        and navigation_walkable(tile_at_px((cx - 1) * 8, cy * 8))
        and navigation_walkable(tile_at_px(cx * 8, cy * 8))
end

-- Stock headless mGBA writes an empty screenshot and can then crash (#206);
-- scripts/build_mgba_headless.sh builds the patched binary CI uses. For any controller
-- repro, a compact tile snapshot is more useful anyway: it records the actual
-- collision vocabulary the next policy must respect, without writing ROM/RAM
-- or requiring a frontend.
function debug_tilemap(frame, room, px, py, target)
    local rows = {}
    if not DEBUG or TM == 0 then return end
    for y = 0, 16 do
        local row = {}
        for x = 0, 19 do
            row[#row + 1] = string.format("%02X", emu:read8(TM + y * 20 + x))
        end
        rows[#rows + 1] = table.concat(row, "")
    end
    debug_log(string.format(
        "BOTTILES f=%d room=%d p=%d,%d cell=%d,%d target=%s map=%s",
        frame, room, px, py, math.floor((px + 8) / 8), math.floor((py + 12) / 8),
        target and string.format("%d@%d,%d cell=%d,%d", target.kind, target.x, target.y,
            math.floor((target.x + 4) / 8), math.floor((target.y + 4) / 8)) or "none",
        table.concat(rows, "/")))
    if QUINTRA_ARENA_H > 136 or QUINTRA_ARENA_W > 160 then
        -- Scrolling rooms: the full court through tile_at_px.
        local full = {}
        for y = 0, math.floor(QUINTRA_ARENA_H / 8) - 1 do
            local row = {}
            for x = 0, math.floor(QUINTRA_ARENA_W / 8) - 1 do
                row[#row + 1] = string.format("%02X", tile_at_px(x * 8, y * 8))
            end
            full[#full + 1] = table.concat(row, "")
        end
        debug_log(string.format("BOTTILESX f=%d room=%d w=%d h=%d map=%s",
            frame, room, QUINTRA_ARENA_W, QUINTRA_ARENA_H,
            table.concat(full, "/")))
    end
end

function world_body_walkable(cx, cy)
    return body_walkable(cx, cy)
end

-- Mirror room.c's feet-anchored collision box for one prospective pixel.
-- Tile BFS plans globally; this answers whether its immediate controller
-- input is physically possible from the body's current sub-tile offset.
function pixel_walkable(x, y)
    return walkable(tile_at_px(x, y))
end

function pixel_full_body_obstacle(x, y)
    if x < 0 or x >= QUINTRA_ARENA_W or y < 0 or y >= QUINTRA_ARENA_H then return true end
    local tile = tile_at_px(x, y) % 128
    return tile == 21 or tile == 25 or tile == 28 or tile == 29 or tile == 30
end

function pixel_feet_blocked(px, py)
    local n = 0
    if not pixel_walkable(px + 2, py + 8) then n = n + 1 end
    if not pixel_walkable(px + 8, py + 8) then n = n + 1 end
    if not pixel_walkable(px + 13, py + 8) then n = n + 1 end
    if not pixel_walkable(px + 2, py + 15) then n = n + 1 end
    if not pixel_walkable(px + 8, py + 15) then n = n + 1 end
    if not pixel_walkable(px + 13, py + 15) then n = n + 1 end
    return n
end

function pixel_body_obstacles(px, py)
    local n = 0
    if pixel_full_body_obstacle(px + 2, py) then n = n + 1 end
    if pixel_full_body_obstacle(px + 8, py) then n = n + 1 end
    if pixel_full_body_obstacle(px + 13, py) then n = n + 1 end
    if pixel_full_body_obstacle(px + 2, py + 7) then n = n + 1 end
    if pixel_full_body_obstacle(px + 8, py + 7) then n = n + 1 end
    if pixel_full_body_obstacle(px + 13, py + 7) then n = n + 1 end
    return n
end

function can_step(px, py, key)
    local nx, ny = px, py
    if key == KEY_RIGHT then nx = nx + 1
    elseif key == KEY_LEFT then nx = nx - 1
    elseif key == KEY_DOWN then ny = ny + 1
    elseif key == KEY_UP then ny = ny - 1
    else return true end
    -- room.c bounds the complete 16x16 champion before applying its
    -- exceptional scenery-overlap recovery. Keep the controller's physical
    -- model identical: treating the narrower 12px feet box as the field
    -- extent lets a cached route target x=233/234 even though the cartridge
    -- correctly stops at x=232.
    if nx < 0 or ny < 0
        or nx > QUINTRA_ARENA_W - 16
        or ny > QUINTRA_ARENA_H - 16 then
        return false
    end
    local next_blocked = pixel_feet_blocked(nx, ny)
    -- room.c applies the full visible-body obstacle rule to both horizontal
    -- and vertical walking. The controller formerly checked it only for
    -- vertical input, so a lower-court pillar could look Right-walkable here
    -- while the cartridge correctly held the champion still forever.
    next_blocked = next_blocked + pixel_body_obstacles(nx, ny)
    -- Damage knockback now uses the exact same complete-body contract, so a
    -- legal run cannot begin a controller frame embedded in scenery. Never
    -- model an overlap escape: that was the source of one-pixel wall tunnels.
    if next_blocked == 0 and kiln_hot(nx, ny) and not kiln_hot(px, py) then
        return false
    end
    return next_blocked == 0
end

-- #1480: the Kiln King's brick is floor to room.c but burns on touch
-- (kiln.c body_touches_player: the hero centre x+8, y+12 inside the body's
-- x+4..x+60, y+12..y+46), so a step into it is never a legal plan. A 2px
-- margin keeps the walk off its edge.
function kiln_hot(x, y)
    if KILN_ON == 0 or emu:read8(KILN_ON) == 0 then return false end
    local kx, ky = emu:read8(KILN_TX) * 8, emu:read8(KILN_TY) * 8
    local cx, cy = x + 8, y + 12
    return cx >= kx + 2 and cx < kx + 62 and cy >= ky + 10 and cy < ky + 48
end

-- #1577 (boss bar v2) / #1623: a Doom Strike's omen and Briar Crown's
-- Bramble Creep, the two boss tells that hold the whole floor to a rule.
-- Mirrors the PyBoy pilot's #1621 rules (run_pyboy_checkpoints doom_action,
-- thorn_escape, onto_thorn). Every name lives in the global DoomPilot table:
-- the main chunk is at Lua's 200-local limit.
--
-- boss_doom.c keeps the omen in reach_queue 614..640 (SCRATCH_DOOM): state
-- (1 omen), ticks left, length, N, then N safe rectangles (tx, ty, w, h in
-- tiles). Outside them the strike leaves one heart, or kills on one. Nothing
-- clears those bytes on a boss-room build and other rooms borrow them (the
-- Kite Kennel, the Riftwild fit maps, Hexa's sanctum), so an omen is believed
-- only in a boss room that is not Hexa's, with every field one
-- boss_doom_begin_len can write.
DOOM = tonumber(os.getenv("QUINTRA_DOOM_ADDR") or "") or 0
DoomPilot = {
    REACH = tonumber(os.getenv("QUINTRA_REACH_QUEUE_ADDR") or "") or 0,
    BOSS = tonumber(os.getenv("QUINTRA_BOSS_ROOM_ADDR") or "") or 0,
    HEXA = tonumber(os.getenv("QUINTRA_HEXA_ACTIVE_ADDR") or "") or 0,
    LARGE = tonumber(os.getenv("QUINTRA_LARGE_BOSS_ADDR") or "") or 0,
    SUN = tonumber(os.getenv("QUINTRA_SUN_STATE_ADDR") or "") or 0,
    BB_PHASE = tonumber(os.getenv("QUINTRA_BB_PHASE_ADDR") or "") or 0,
    BB_SIDE = tonumber(os.getenv("QUINTRA_BB_SIDE_ADDR") or "") or 0,
    TAIL = tonumber(os.getenv("QUINTRA_SERPENT_TAIL_ADDR") or "") or 0,
    GUARDS = tonumber(os.getenv("QUINTRA_SENTRY_COUNT_ADDR") or "") or 0,
    GUARD_OFS = 627, GUARD_RADIUS = 12, GUARD_HALF = 8,   -- trap_sentry.h
    OMEN_TICKS = 150,   -- boss_doom_begin_len's shortest omen
    SAFE_MAX = 3,
    SAFE_SIDE = 7,
    PX_PER_FRAME = 0.8, -- a walk, with a margin for turns and pushes
    ARRIVE_SPARE = 16,  -- frames kept in hand at the safe cell
    TAP_PASSES = 16,    -- room.c: room_tap_age <= 12 passes, with a margin
    TAP_ORDER = {0x20, 0x10, 0x40, 0x80},   -- room.c's td priority: L, R, U, D
    DASH_REACH = 28,    -- a dash's ~20 px lunge, with a margin
    DASH_DIAG = 18,     -- per axis, a diagonal dash's ~14 px
    CREEP_ALONG = 10, CREEP_DEEP = 6,
    key = nil, target = nil,
    bands = {}, idle = {false, false},
    held = 0, tap_dir = nil, tap_frame = 0,
    cache = nil,
}
if DOOM == 0 and DoomPilot.REACH ~= 0 then DOOM = DoomPilot.REACH + 614 end
if DoomPilot.REACH == 0 and DOOM ~= 0 then DoomPilot.REACH = DOOM - 614 end

function DoomPilot.room_tiles()
    -- The frame loop's own extents (224 wide in a boss arena) when the
    -- launcher passed no WW/WH: 160 would throw out every far-side rect.
    local w = (WW ~= 0 and emu:read8(WW) or 0)
    local h = (WH ~= 0 and emu:read8(WH) or 0)
    if w == 0 then w = QUINTRA_ARENA_W end
    if h == 0 then h = QUINTRA_ARENA_H end
    return math.floor(w / 8), math.floor(h / 8)
end

function DoomPilot.in_boss_room()
    return DoomPilot.BOSS ~= 0 and emu:read8(DoomPilot.BOSS) ~= 0
end

-- The omen, or nil: {left, length, rects = {{tx, ty, w, h}, ...}}.
function DoomPilot.omen()
    if DOOM == 0 or not DoomPilot.in_boss_room() then return nil end
    if DoomPilot.HEXA ~= 0 and emu:read8(DoomPilot.HEXA) ~= 0 then return nil end
    if emu:read8(DOOM) ~= 1 then return nil end
    local left, length, n = emu:read8(DOOM + 1), emu:read8(DOOM + 2), emu:read8(DOOM + 3)
    if n < 1 or n > DoomPilot.SAFE_MAX or length < DoomPilot.OMEN_TICKS
        or left < 1 or left > length then
        return nil
    end
    local rw, rh = DoomPilot.room_tiles()
    local rects = {}
    for k = 0, n - 1 do
        local a = DOOM + 4 + k * 4
        local tx, ty, w, h = emu:read8(a), emu:read8(a + 1), emu:read8(a + 2), emu:read8(a + 3)
        if w < 1 or w > DoomPilot.SAFE_SIDE or h < 1 or h > DoomPilot.SAFE_SIDE
            or tx + w > rw or ty + h > rh then
            return nil
        end
        rects[#rects + 1] = {tx, ty, w, h}
    end
    return {left = left, length = length, rects = rects}
end

-- golem_huge.h's GOLEM_STATUE_BOX (#1595): while a huge boss stands, the
-- cart refuses any hero whose feet box meets its statue, which is drawn
-- straight to VRAM, so the room tilemap shows floor there. In pixels, or nil.
function DoomPilot.statue_box()
    local R = DoomPilot.REACH
    if R == 0 or DoomPilot.LARGE == 0 or EN == 0 or not DoomPilot.in_boss_room() then
        return nil
    end
    local g = R + 646                                   -- SCRATCH_GOLEM
    if emu:read8(g + 12) ~= 0xA5 then return nil end    -- GH_STATUE_UP
    local boss = emu:read8(DoomPilot.LARGE)
    if boss >= 32 then return nil end
    local base = EN + boss * 28
    if emu:read8(base + 1) % 2 == 0 or emu:read8(base + 19) ~= emu:read8(g + 14) then
        return nil                                      -- EF_ACTIVE, the skin
    end
    local w, h = emu:read8(g + 17), emu:read8(g + 18)
    if w == 0 or h == 0 then return nil end
    return {emu:read8(g + 15) * 8, emu:read8(g + 16) * 8, w * 8, h * 8}
end

-- #1741: the Sun Golem's standing pillars are walls beside its statue, drawn
-- to VRAM too (sun_golem.h SG_PIL_X0 / X1 / Y; sun_state + 36 == 2: standing).
function DoomPilot.in_pillar(x, y)
    local S, R = DoomPilot.SUN, DoomPilot.REACH
    if S == 0 or R == 0 or y + 15 < 96 or y + 8 >= 112 then return false end
    if not ((x + 13 >= 64 and x + 2 < 80) or (x + 13 >= 144 and x + 2 < 160)) then
        return false
    end
    return DoomPilot.statue_box() ~= nil and emu:read8(R + 646 + 14) == 6
        and emu:read8(S + 36) == 2
end

-- The hero's pose (player.x, y) for feet cell (cx, cy), and back.
function DoomPilot.pose(cx, cy) return cx * 8 - 2, cy * 8 - 8 end
function DoomPilot.feet(px, py)
    return math.floor(((px + 8) % 256) / 8), math.floor(((py + 12) % 256) / 8)
end

-- A pose the cart lets the hero stand on: the walls, the statue, the Sun
-- Golem's pillars and the Kiln King's hot brick.
function DoomPilot.pose_free(x, y, box)
    if x < 0 or y < 0 or x > QUINTRA_ARENA_W - 16 or y > QUINTRA_ARENA_H - 16 then
        return false
    end
    if pixel_feet_blocked(x, y) > 0 or pixel_body_obstacles(x, y) > 0 then return false end
    if box and x + 13 >= box[1] and x + 2 < box[1] + box[3]
        and y + 15 >= box[2] and y + 8 < box[2] + box[4] then
        return false
    end
    return not kiln_hot(x, y) and not DoomPilot.in_pillar(x, y)
end

-- Breadth-first over feet cells from the hero's nearest cell. A step between
-- two neighbouring cells needs both poses and the one between them clear.
function DoomPilot.walk(px, py, box, blocked)
    local rw, rh = DoomPilot.room_tiles()
    local sx = math.max(1, math.min(rw - 2, math.floor((px + 2) / 8)))
    local sy = math.max(1, math.min(rh - 2, math.floor((py + 8) / 8)))
    local start = sy * 64 + sx
    local dist, parent, queue, head = {[start] = 0}, {}, {start}, 1
    local free = {}
    local function ok(cx, cy)
        local c = cy * 64 + cx
        if free[c] == nil then
            local x, y = DoomPilot.pose(cx, cy)
            free[c] = DoomPilot.pose_free(x, y, box)
        end
        return free[c]
    end
    while head <= #queue do
        local cur = queue[head]; head = head + 1
        local cx, cy = cur % 64, math.floor(cur / 64)
        for n = 1, 4 do
            local nx, ny = cx + CARD_DX[n], cy + CARD_DY[n]
            local nk = ny * 64 + nx
            if dist[nk] == nil and nx >= 1 and ny >= 1 and nx <= rw - 2 and ny <= rh - 2
                and ok(nx, ny) and not (blocked and blocked(nx, ny)) then
                local x0, y0 = DoomPilot.pose(cx, cy)
                if DoomPilot.pose_free(x0 + CARD_DX[n] * 4, y0 + CARD_DY[n] * 4, box) then
                    dist[nk], parent[nk] = dist[cur] + 1, cur
                    queue[#queue + 1] = nk
                end
            end
        end
    end
    return dist, parent, start, ok
end

-- The pad toward cell `goal` along the walk: line up on the next cell's
-- pose across the travel axis (a 1 px offset still fits), then go.
function DoomPilot.step(px, py, dist, parent, start, goal)
    local nxt = goal
    while parent[nxt] and parent[nxt] ~= start do nxt = parent[nxt] end
    local gx, gy = DoomPilot.pose(nxt % 64, math.floor(nxt / 64))
    local dx, dy = gx - px, gy - py
    local hk = (dx > 0 and KEY_RIGHT) or (dx < 0 and KEY_LEFT) or nil
    local vk = (dy > 0 and KEY_DOWN) or (dy < 0 and KEY_UP) or nil
    local first, second = vk, hk                  -- a vertical cell step
    if nxt % 64 ~= start % 64 then first, second = hk, vk end
    if first == hk and vk and math.abs(dy) > 1 then first, second = vk, hk
    elseif first == vk and hk and math.abs(dx) > 1 then first, second = hk, vk end
    if first and can_step(px, py, first) then return first end
    if second and can_step(px, py, second) then return second end
    return first or second or 0
end

-- The pad for this frame of an omen: 0 on the chosen safe cell, a step on
-- the way, nil when no omen runs.
function DoomPilot.doom_pad(px, py)
    local om = DoomPilot.omen()
    if not om then
        DoomPilot.key, DoomPilot.target, DoomPilot.cache = nil, nil, nil
        return nil
    end
    local key = om.length
    for _, r in ipairs(om.rects) do
        key = key .. ":" .. r[1] .. "," .. r[2] .. "," .. r[3] .. "," .. r[4]
    end
    -- One walk per omen and start cell: the BFS is ~1.5k pose checks.
    local box = DoomPilot.statue_box()
    local bkey = key .. (box and (":" .. box[1] .. "," .. box[2]) or "")
    local C = DoomPilot.cache
    local rw, rh = DoomPilot.room_tiles()
    local sx = math.max(1, math.min(rw - 2, math.floor((px + 2) / 8)))
    local sy = math.max(1, math.min(rh - 2, math.floor((py + 8) / 8)))
    if not (C and C.key == bkey and C.start == sy * 64 + sx) then
        local d, par, st, ok = DoomPilot.walk(px, py, box, nil)
        C = {key = bkey, start = st, dist = d, parent = par, ok = ok}
        DoomPilot.cache = C
    end
    local dist, parent, start, ok = C.dist, C.parent, C.start, C.ok
    local cells = {}
    for _, r in ipairs(om.rects) do
        for cy = r[2], r[2] + r[4] - 1 do
            for cx = r[1], r[1] + r[3] - 1 do
                local c = cy * 64 + cx
                -- The start cell is in the walk whatever its pose; it is
                -- a shelter only if the cart lets the hero stand there.
                if dist[c] and (c ~= start or ok(cx, cy)) then
                    local depth = math.min(cx - r[1], r[1] + r[3] - 1 - cx,
                        cy - r[2], r[2] + r[4] - 1 - cy)
                    if (cells[c] or -1) < depth then cells[c] = depth end
                end
            end
        end
    end
    if next(cells) == nil then return nil end
    local fx, fy = DoomPilot.feet(px, py)
    local here = fy * 64 + fx
    local budget = math.max(0, om.left - DoomPilot.ARRIVE_SPARE) * DoomPilot.PX_PER_FRAME
    local t = DoomPilot.key == key and DoomPilot.target or nil
    if t == nil or cells[t] == nil or (dist[t] * 8 > budget and here ~= t) then
        -- A new omen, or the kept cell is out of time now (a knock-back):
        -- the deepest cell in time, else the nearest.
        local best, bd, bdist = nil, -1, nil
        for c, depth in pairs(cells) do
            local d = dist[c]
            -- One cell in from the edge is enough (#1622's hedge lash); a
            -- deeper cell is a longer walk off the fight (fewer boss wins
            -- over 150 holds on rbm-train-2, #1623).
            if depth > 1 then depth = 1 end
            if d * 8 <= budget and (depth > bd or (depth == bd and d < bdist)
                or (depth == bd and d == bdist and c < best)) then
                best, bd, bdist = c, depth, d
            end
        end
        if not best then
            for c, _ in pairs(cells) do
                local d = dist[c]
                if not best or d < bdist or (d == bdist and c < best) then
                    best, bdist = c, d
                end
            end
        end
        t = best
        DoomPilot.key, DoomPilot.target = key, t
    end
    if here == t then return 0 end
    if start == t then
        local gx, gy = DoomPilot.pose(t % 64, math.floor(t / 64))
        local hk = (gx > px and KEY_RIGHT) or (gx < px and KEY_LEFT) or nil
        local vk = (gy > py and KEY_DOWN) or (gy < py and KEY_UP) or nil
        if vk and can_step(px, py, vk) then return vk end
        return hk or vk or 0
    end
    return DoomPilot.step(px, py, dist, parent, start, t)
end

-- Briar Crown's Bramble Creep (briar_bar.c): a band grows from a wall, ten
-- cells along it and up to six deep, as dry twigs and then as live thorn
-- that bites the hero whose feet cell is in it. Its first cell and depth are
-- static in the cart, so they are rebuilt as creep_start does, from bb_side
-- and the hero's feet when the band starts (one cell of slack all round); a
-- band already running when the bot first saw it is the whole wall strip at
-- full depth. A warned band is kept off at once, a little earlier than the
-- PyBoy pilot's 40-frame hazard warning. Returns feet-cell boxes
-- {x0, y0, x1, y1}, ends exclusive.
-- #1923: the stone guardians' marks as feet-cell boxes, from the frame they
-- show: Glarestone's line and Cragmortar's ring (trap_sentry.h: two bytes a
-- field: tile x, y, heading or mark x, phase, timer, line length or mark y).
function DoomPilot.guardian_boxes()
    local P = DoomPilot
    if P.GUARDS == 0 or P.REACH == 0 or RS == 0 or P.in_boss_room() then return {} end
    local n = math.min(emu:read8(P.GUARDS), 2)
    if n == 0 or emu:read8(RS + 17) ~= 0 then return {} end
    local q, out = P.REACH + P.GUARD_OFS, {}
    local lob = emu:read8(RS + 11) >= 4 and math.floor(emu:read8(q) / 2) % 2 == 1
    local function box(cx, cy, r)
        out[#out + 1] = {math.floor((cx - r) / 8), math.floor((cy - r) / 8),
                         math.floor((cx + r) / 8) + 1, math.floor((cy + r) / 8) + 1}
    end
    for i = 0, n - 1 do
        local phase = emu:read8(q + 6 + i)
        if phase == 1 or phase == 3 then
            local head, aim = emu:read8(q + 4 + i), emu:read8(q + 10 + i)
            if lob then box(head, aim, P.GUARD_RADIUS)
            else
                local cx, cy = emu:read8(q + i) * 8 + 8, emu:read8(q + 2 + i) * 8 + 8
                local turn = head * math.pi / 128
                for d = 8, aim + 4, 8 do
                    box(cx + d * math.cos(turn), cy + d * math.sin(turn), P.GUARD_HALF)
                end
            end
        end
    end
    return out
end

function DoomPilot.thorn_boxes(px, py)
    local P = DoomPilot
    if P.BB_PHASE == 0 or P.BB_SIDE == 0 or not P.in_boss_room()
        or P.TAIL == 0 or emu:read8(P.TAIL) == 0 then
        P.bands, P.idle = {}, {false, false}
        return P.guardian_boxes()
    end
    local aw, ah = P.room_tiles()
    local hx, hy = P.feet(px, py)
    local out = {}
    for k = 1, 2 do
        local ph = emu:read8(P.BB_PHASE + k - 1)
        local side = emu:read8(P.BB_SIDE + k - 1) % 4
        local band = P.bands[k]
        if ph == 0 then
            P.bands[k] = nil
        else
            if band == nil or band.side ~= side then
                local along_n = side < 2 and aw or ah
                local deep, lo, hi
                if ph == 1 and band == nil and P.idle[k] then
                    local h = side < 2 and hx or hy
                    local d = ({hy - 1, ah - 2 - hy, hx - 1, aw - 2 - hx})[side + 1]
                    deep = math.max(3, math.min(P.CREEP_DEEP, d + 2))
                    local half = math.floor(P.CREEP_ALONG / 2)
                    local a0 = 1
                    if h > half + 1 then a0 = h - half end
                    if a0 + P.CREEP_ALONG > along_n - 1 then a0 = along_n - 1 - P.CREEP_ALONG end
                    lo, hi, deep = a0 - 1, a0 + P.CREEP_ALONG + 1, deep + 1
                else
                    deep, lo, hi = P.CREEP_DEEP, 1, along_n - 1
                end
                band = {side = side, deep = deep, lo = lo, hi = hi}
                P.bands[k] = band
            end
            if ph >= 1 and ph <= 3 then              -- WARN, GROW, HOLD
                local d, lo, hi = band.deep, band.lo, band.hi
                if side == 0 then out[#out + 1] = {lo, 1, hi, 1 + d}
                elseif side == 1 then out[#out + 1] = {lo, ah - 1 - d, hi, ah - 1}
                elseif side == 2 then out[#out + 1] = {1, lo, 1 + d, hi}
                else out[#out + 1] = {aw - 1 - d, lo, aw - 1, hi} end
            end
        end
    end
    for k = 1, 2 do P.idle[k] = emu:read8(P.BB_PHASE + k - 1) == 0 end
    return out
end

function DoomPilot.in_boxes(boxes, cx, cy)
    for _, b in ipairs(boxes) do
        if cx >= b[1] and cx < b[3] and cy >= b[2] and cy < b[4] then return true end
    end
    return false
end

-- Would `travel` px of pad `pad` (one direction or a diagonal) put the feet
-- in a band?
function DoomPilot.onto(boxes, px, py, pad, travel)
    local x, y = px, py
    if pad % 0x20 >= 0x10 then x = x + travel end              -- RIGHT
    if pad % 0x40 >= 0x20 then x = x - travel end              -- LEFT
    if pad % 0x80 >= 0x40 then y = y - travel end              -- UP
    if pad >= 0x80 then y = y + travel end                     -- DOWN
    if x == px and y == py then return false end
    local fx, fy = DoomPilot.feet(px, py)
    if DoomPilot.in_boxes(boxes, fx, fy) then return false end -- escaping
    return DoomPilot.in_boxes(boxes, DoomPilot.feet(x, y))
end

-- The whole rule set on this frame's keys. `frame` counts bot frames.
function DoomPilot.filter(px, py, keys, frame)
    local P = DoomPilot
    local pad = keys - keys % 16
    local doom = P.doom_pad(px, py)
    local boxes = P.thorn_boxes(px, py)
    if doom ~= nil then
        -- The omen outranks every goal. On the way to the safe cell walk (no
        -- A: Wolfkin's held stab roots it; B stays held, as a Stoneskin ward
        -- let go early casts Thunder instead). On the cell stand with no key:
        -- the plan's own keys there (A+B is the Oath chord) cost 17 of 48
        -- Harkstone wins over 150 holds, standing still none (#1623).
        if doom == 0 then keys = 0 else keys = doom + keys % 4 - keys % 2 end
        pad = keys - keys % 16
    elseif #boxes > 0 then
        local fx, fy = P.feet(px, py)
        if P.in_boxes(boxes, fx, fy) then
            -- In a band: out the shortest way, still casting (B).
            local dist, parent, start = P.walk(px, py, P.statue_box(), nil)
            local best, bd = nil, nil
            for c, d in pairs(dist) do
                if not P.in_boxes(boxes, c % 64, math.floor(c / 64))
                    and (not bd or d < bd or (d == bd and c < best)) then
                    best, bd = c, d
                end
            end
            if best then
                pad = P.step(px, py, dist, parent, start, best)
                keys = pad + keys % 4 - keys % 2
            end
        else
            for _, bit in ipairs(CARD_KEYS) do
                if pad % (bit * 2) >= bit and P.onto(boxes, px, py, bit, 4) then
                    pad = pad - bit
                end
            end
            if pad ~= 0 and P.onto(boxes, px, py, pad, 4) then pad = 0 end
            keys = pad + keys % 16
        end
    end
    -- room.c's dodge-dash: the frame's fresh press (priority L, R, U, D) is
    -- the same cardinal as the last fresh press, within 12 loop passes. It
    -- lunges ~20 px (diagonal with the perpendicular held): off a shelter,
    -- or into a band. Only that press is dropped; a turn (L, U, L) is a new
    -- tap each time and costs nothing.
    while true do
        local td = nil
        for _, bit in ipairs(P.TAP_ORDER) do
            if pad % (bit * 2) >= bit and P.held % (bit * 2) < bit then td = bit; break end
        end
        if not td then break end
        local again = td == P.tap_dir and frame >= P.tap_frame
            and frame - P.tap_frame <= P.TAP_PASSES
        if again and (doom ~= nil or (#boxes > 0
                and (P.onto(boxes, px, py, td, P.DASH_REACH)
                     or P.onto(boxes, px, py, pad, P.DASH_DIAG)))) then
            pad, keys = pad - td, keys - td     -- no fresh press: no tap
        else
            if again then P.tap_dir = nil       -- the cart dashes
            else P.tap_dir, P.tap_frame = td, frame end
            break
        end
    end
    P.held = pad
    return keys
end

-- #1480: the kiln's door is in its south face, and only a shot from below
-- reaches it (kiln.c armor). Each lurch steps toward the champion, so a
-- pilot that retreats straight away from the anchor is chased into a strip
-- between a wall and the brick, where no shot lands (test_wolfkin_shop_exit
-- after the #1464 merge: 6,450 frames at 4 HP, the door opening every
-- cycle). The way round: out sideways from over the brick, down beside it,
-- then under the door. nil at the door itself (the claw route) and once
-- lined up under it, where the caller's approach takes over.
function kiln_round_step(px, py)
    if KILN_ON == 0 or emu:read8(KILN_ON) == 0 then return nil end
    local kx, ky = emu:read8(KILN_TX) * 8, emu:read8(KILN_TY) * 8
    local cx, cy = px + 8, py + 12
    if cy >= ky + 48 then
        local gx = kx + 24
        if px < gx - 4 and can_step(px, py, KEY_RIGHT) then return KEY_RIGHT end
        if px > gx + 4 and can_step(px, py, KEY_LEFT) then return KEY_LEFT end
        return nil
    end
    if cx >= kx - 2 and cx < kx + 66 then
        if cy >= ky + 10 then return nil end
        local near = cx < kx + 32 and KEY_LEFT or KEY_RIGHT
        local far = near == KEY_LEFT and KEY_RIGHT or KEY_LEFT
        if can_step(px, py, near) then return near end
        if can_step(px, py, far) then return far end
        return nil
    end
    if can_step(px, py, KEY_DOWN) then return KEY_DOWN end
    return nil
end

-- A tile node can be feet-valid while the hero's upper body is tucked under
-- a pillar. Horizontal movement is intentionally feet-anchored, but turning
-- north/south from that node may still be impossible. Validate the complete
-- canonical eight-pixel vertical edge so dungeon BFS never plans a turn that
-- the cartridge's full-body obstacle rule rejects on its first pixel.
function dungeon_vertical_edge_walkable(cx, cy, direction)
    if direction ~= 1 and direction ~= 3 then return true end
    -- Door targets live on the first/last feet row. Their canonical tile
    -- centres intentionally put part of the 16px sprite beyond the room
    -- border; the pixel-precise centring/crossing code below the BFS owns
    -- those final few pixels. Running the ordinary eight-pixel body proof
    -- here rejects every N/S threshold (cy 2->1 or 15->16), which can leave
    -- a controller at the opposite wall even though the visible route is
    -- completely open.
    if (direction == 1 and cy <= 2) or (direction == 3 and cy >= 15) then
        return true
    end
    local px, py = cx * 8 - 9, cy * 8 - 11
    -- Boundary doorway nodes deliberately use off-center canonical values;
    -- their dedicated final-approach code handles the screen lip.
    if px < 0 or px > 146 or py < 0 or py > 120 then return true end
    local key = CARD_KEYS[direction]
    local dy = direction == 1 and -1 or 1
    for _ = 1, 8 do
        if not can_step(px, py, key) then return false end
        py = py + dy
    end
    return true
end

-- A body-hit recovery is a full double-tap dash, not a single walking pixel.
-- Near a wall, the naive "away" direction can be legal for one frame yet
-- consume the whole dash into the boundary while a 32px giant keeps contact.
-- Score the complete eight-pixel lane and choose the legal endpoint furthest
-- from the live giant. This is still ordinary D-pad input; it only prevents
-- the controller from selecting a visibly doomed wall dash.
function quintra_giant_body_dash_dir(px, py, target, fallback)
    local best_key, best_clearance, best_spread = nil, -1, -1
    for _, key in ipairs({fallback, KEY_UP, KEY_RIGHT, KEY_DOWN, KEY_LEFT}) do
        local dx = key == KEY_RIGHT and 1 or key == KEY_LEFT and -1 or 0
        local dy = key == KEY_DOWN and 1 or key == KEY_UP and -1 or 0
        local legal = not ((key == KEY_UP and py <= 7)
            or (key == KEY_DOWN and py >= QUINTRA_ARENA_H - 16)
            or (key == KEY_LEFT and px <= 7)
            or (key == KEY_RIGHT and px >= QUINTRA_ARENA_W - 24))
        for step = 0, 7 do
            if not can_step(px + dx * step, py + dy * step, key) then
                legal = false
                break
            end
        end
        if legal then
            local gx = math.abs(px + dx * 8 - target.x)
            local gy = math.abs(py + dy * 8 - target.y)
            local clearance = math.max(gx, gy)
            -- On a wall the major-axis gap usually decides, so both sidesteps
            -- tie and key order picked one: at #1551's north-wall pin it was
            -- RIGHT, ending one pixel off the Rope's column (#1561). Break
            -- the tie by the other gap too, so the sidestep opens it.
            local spread = gx + gy
            if clearance > best_clearance
                or (clearance == best_clearance and spread > best_spread) then
                best_key, best_clearance, best_spread = key, clearance, spread
            end
        end
    end
    if best_key then return best_key end

    -- A giant can pin every complete eight-pixel lane. In that emergency,
    -- never preserve a fallback that points through the visible screen edge:
    -- take the first legal one-pixel release and let the next recovery beat
    -- rescore the room. This affects controller input only.
    for _, key in ipairs({fallback, KEY_RIGHT, KEY_DOWN, KEY_LEFT, KEY_UP}) do
        local crosses_edge = (key == KEY_UP and py <= 7)
            or (key == KEY_DOWN and py >= QUINTRA_ARENA_H - 16)
            or (key == KEY_LEFT and px <= 7)
            or (key == KEY_RIGHT and px >= QUINTRA_ARENA_W - 24)
        if not crosses_edge and can_step(px, py, key) then return key end
    end
    if py <= 7 then return KEY_DOWN end
    if py >= QUINTRA_ARENA_H - 16 then return KEY_UP end
    if px <= 7 then return KEY_RIGHT end
    if px >= QUINTRA_ARENA_W - 24 then return KEY_LEFT end
    return fallback
end

-- The body-pin dash's direction (#1561). Every body, not only the giants
-- (kind 1), goes through the eight-pixel lane check above. The old choice,
-- away along the major axis and turned aside when one pixel of that is
-- walled, is its fallback: it wins ties, and it is the first one-pixel
-- release tried when no whole lane is open. A Rope pinning Vespine to the north wall at y=3 got a
-- one-pixel-legal UP that spent the whole dash in the wall. In the open the
-- away lane already has the most clearance, so the answer there is unchanged.
function body_dash_dir(px, py, target)
    local dx, dy = px - target.x, py - target.y
    local dir
    if math.abs(dx) >= math.abs(dy) then
        dir = dx >= 0 and KEY_RIGHT or KEY_LEFT
        if not can_step(px, py, dir) then
            dir = can_step(px, py, KEY_UP) and KEY_UP or KEY_DOWN
        end
    else
        dir = dy >= 0 and KEY_DOWN or KEY_UP
        if not can_step(px, py, dir) then
            dir = can_step(px, py, KEY_LEFT) and KEY_LEFT or KEY_RIGHT
        end
    end
    return quintra_giant_body_dash_dir(px, py, target, dir)
end

-- Projectile dodges use the same ordinary eight-pixel double tap as a body
-- dash.  A one-pixel-legal UP at y=6 is not a real escape: the remaining
-- seven input beats run into the ceiling and leave the player in the shot
-- lane.  Keep this choice in one helper so every caller evaluates the whole
-- authored dash before committing it.
-- Frames until the Stage Reaper releases its mortal scythe, or nil.
-- enemy_patrol.c stage_reaper_update: ai_data[2] == 1 is the 42-frame
-- wind-up (palette flash, two ticks), and the cast leaves when ai_data[3]
-- reaches 0. The scythe is aimed at release and cuts the hero to one heart
-- unless i-frames are up, so the dodge-dash has to be under way by then.
function reaper_release_in(target)
    if EN == 0 or not target or target.kind ~= 34 or not target.slot then
        return nil
    end
    local p = EN + target.slot * 28
    if emu:read8(p + 19) ~= 1 then return nil end
    -- A streamed court sleeps an off-camera body, so its wind-up does not
    -- count down. Backing away from that pending cast kept the Reaper off
    -- camera for good: Picsean bobbed at the south edge of room 201 for
    -- 58,000 frames under a frozen cut (stage 9, once #897's timing moved
    -- the route). Asleep, there is no cast to time: walk in and wake it.
    if target.asleep then return nil end
    return emu:read8(p + 20)
end

-- The awake Stage Reaper in its wind-up, as a target table, or nil. The
-- cast is timed off this body whatever the hero is fighting: timed only
-- while the Reaper was the target, a Hornet beside it took the target, the
-- route walked under the Reaper, and the scythe left point-blank with five
-- frames' warning (16 -> 2, Vespine stage-4 court, #603).
function reaper_windup_body()
    if EN == 0 then return nil end
    local streamed = QUINTRA_ARENA_W > 160 or QUINTRA_ARENA_H > 136
    for i = 0, 31 do
        local p = EN + i * 28
        local flags = emu:read8(p + 1)
        if emu:read8(p) == 2 and flags % 2 == 1 and emu:read8(p + 17) == 34
            and emu:read8(p + 19) == 1
            and not (streamed and math.floor(flags / 4) % 2 == 0) then
            return {x=emu:read8(p + 3), y=emu:read8(p + 7), slot=i, kind=34,
                asleep=false}
        end
    end
    return nil
end

-- The Stage Reaper's 14x14 body deals contact damage in every phase, and a
-- hunt room stays sealed until it dies. On Normal the stage-1 hunts killed
-- 5 of 15 whole-run trials by contact while it stalked (#203): the route or
-- firing lane walked the hero straight into the body. Keep the hero's
-- hurtbox (x+5..x+11, y+9..y+15, entity.c aabb_overlap_player) four pixels
-- outside that box: close enough for every kit's strike or lane, far enough
-- that the Reaper's 1-px steps cannot close the gap between decisions.
-- (A 12-px stand-off for ranged kits fled the hero across the court, where
-- the off-camera Reaper slept and the pilot dithered for 85,000 frames.)
-- Returns the key that widens the gap, or nil when the hero is clear (or no
-- step widens it).
REAPER_BODY_MARGIN = tonumber(os.getenv("QUINTRA_BOT_REAPER_MARGIN") or "") or 4
-- #1088: Bombers (kind 6) are slow Walkers with 2-damage contact. The
-- ranged kits' approach-and-fire loop walked into them in the Ember entry
-- room (20 of 30 Normal holds died there, 108 of 129 contact hits with the
-- hero closing faster than the Bomber). Same stand-off as the Reaper.
BOMBER_BODY_MARGIN = tonumber(os.getenv("QUINTRA_BOT_BOMBER_MARGIN") or "") or 4
function reaper_body_away(px, py)
    if EN == 0 then return nil end
    for i = 0, 31 do
        local p = EN + i * 28
        local kind = emu:read8(p + 17)
        local margin = kind == 34 and REAPER_BODY_MARGIN
            or kind == 6 and BOMBER_BODY_MARGIN or 0
        if margin > 0 and emu:read8(p) == 2 and emu:read8(p + 1) % 2 == 1 then
            local rx, ry = emu:read8(p + 3), emu:read8(p + 7)
            local hb = emu:read8(p + 25)
            local w, h = math.floor(hb / 16), hb % 16
            local sepx = math.max(rx - (px + 11), (px + 5) - (rx + w))
            local sepy = math.max(ry - (py + 15), (py + 9) - (ry + h))
            if math.max(sepx, sepy) < margin then
                local hx, hy = px + 8, py + 12
                local cx, cy = rx + w / 2, ry + h / 2
                local ax = hx < cx and KEY_LEFT or KEY_RIGHT
                local ay = hy < cy and KEY_UP or KEY_DOWN
                local order
                if sepx >= sepy then
                    order = {ax, ay, ay == KEY_UP and KEY_DOWN or KEY_UP}
                else
                    order = {ay, ax, ax == KEY_LEFT and KEY_RIGHT or KEY_LEFT}
                end
                for _, key in ipairs(order) do
                    if can_step(px, py, key) then return key end
                end
                return nil
            end
        end
    end
    return nil
end

-- The key across the Reaper's scythe lane that keeps the hero out of it.
-- "Away from the shot" ran along its line, ahead of a 2 px/frame scythe and
-- into a wall (#603). The side the hero leaned to could be a wall too, and
-- flipping sides each frame in a corner never cleared the lane; and a
-- diagonal scythe drifts sideways, so a side that looked clear at the cast
-- was where it landed (Vespine stage-4 court). Walk each side out a pixel a
-- frame with can_step while the scythe flies on, and take the side it hits
-- latest (never, ideally); a tie goes to the side that clears in fewer
-- pixels from where the scythe will cross.
SCYTHE_SIZE = 10
function mortal_side_key(px, py, t)
    local horiz = math.abs(t.vx) >= math.abs(t.vy)
    local keys = horiz and {KEY_UP, KEY_DOWN} or {KEY_LEFT, KEY_RIGHT}
    local n = (t.hit_in or 8)
    local cx, cy = t.x + t.vx * n, t.y + t.vy * n
    local best, best_hit, best_need = nil, -1, 99
    for _, key in ipairs(keys) do
        local x, y, hit_at = px, py, 99
        for f = 1, 32 do
            if can_step(x, y, key) then
                if key == KEY_UP then y = y - 1 elseif key == KEY_DOWN then y = y + 1
                elseif key == KEY_LEFT then x = x - 1 else x = x + 1 end
            end
            local bx, by = t.x + t.vx * f, t.y + t.vy * f
            -- hero hurtbox x+5..x+11, y+9..y+15, as the threat predictor
            if bx + SCYTHE_SIZE > x + 5 and bx < x + 11
                and by + SCYTHE_SIZE > y + 9 and by < y + 15 then
                hit_at = f
                break
            end
        end
        local need
        if key == KEY_UP then need = (py + 15) - cy
        elseif key == KEY_DOWN then need = (cy + SCYTHE_SIZE) - (py + 9)
        elseif key == KEY_LEFT then need = (px + 11) - cx
        else need = (cx + SCYTHE_SIZE) - (px + 5) end
        need = math.max(0, need)
        local wx, wy = px, py
        for _ = 1, need do
            if not can_step(wx, wy, key) then need = 99; break end
            if key == KEY_UP then wy = wy - 1 elseif key == KEY_DOWN then wy = wy + 1
            elseif key == KEY_LEFT then wx = wx - 1 else wx = wx + 1 end
        end
        if hit_at > best_hit or (hit_at == best_hit and need < best_need) then
            best, best_hit, best_need = key, hit_at, need
        end
    end
    return best
end

-- Mortal scythe planner (#928). The scythe's physics are exact and in WRAM:
-- it leaves the blade aimed at the hero (reaper_cast.c aim16, sixteen ways,
-- two pixels a tick on the major axis), keeps that velocity, and its 10x10
-- box cuts the hero to 2 HP on any overlap with the x+5..x+11, y+9..y+15
-- hurtbox (entity.c aabb_overlap_player). The hero walks by room.c's SPD
-- accumulator (acc += spd, one pixel per 5, each axis wall-checked). So
-- instead of timing a dash off the Reaper's noisy tick rate, simulate the
-- next few dozen ticks: which held inputs keep the hurtbox off the scythe?
-- Every court dip on #928 was one of three shapes this answers: the route
-- walked into the band of a live scythe, both perpendicular sidesteps were
-- boxed in by scenery (escape runs along the lane first), or the hero stood
-- close enough at the release that no walk escapes. The wind-up keeps the
-- hero where a walking escape exists. QUINTRA_BOT_SCYTHE_PLAN=0 turns it off.
SCYTHE_PLAN = os.getenv("QUINTRA_BOT_SCYTHE_PLAN") ~= "0"
SCYTHE_PLAN_HORIZON = 40
-- Clearance the live plan keeps from the scythe box. It replans every frame,
-- so a one-pixel margin follows the scythe closely (3 px failed more holds:
-- fewer plans survive, and the tap dodge took over).
SCYTHE_PLAN_MARGIN = tonumber(os.getenv("QUINTRA_BOT_SCYTHE_MARGIN") or "") or 1
-- The wind-up judges a spot with no such feedback, and the game can run two
-- ticks in one bot frame (or none), so hero and scythe do not stay in
-- lockstep. A spot counts as escapable only against a scythe given this many
-- ticks' head start: borderline spots (a 9-tick escape from an 8-tick
-- arrival at the top wall) flipped the verdict and the cast landed.
SCYTHE_WINDUP_SLACK = tonumber(os.getenv("QUINTRA_BOT_SCYTHE_SLACK") or "") or 3
PLAN_DIRS = {
    {0, 0}, {0, -1}, {0, 1}, {-1, 0}, {1, 0},
    {-1, -1}, {1, -1}, {-1, 1}, {1, 1},
}
PLAN_V16X = { 0, 1, 2, 2, 2, 2, 2, 1, 0, -1, -2, -2, -2, -2, -2, -1 }
PLAN_V16Y = { -2, -2, -2, -1, 0, 1, 2, 2, 2, 2, 2, 1, 0, -1, -2, -2 }
plan_step_cache = {}

function plan_dir_keys(d)
    local k = 0
    if d[1] < 0 then k = k + KEY_LEFT elseif d[1] > 0 then k = k + KEY_RIGHT end
    if d[2] < 0 then k = k + KEY_UP elseif d[2] > 0 then k = k + KEY_DOWN end
    return k
end

function plan_keys_dir(keys)
    local dx = (math.floor(keys / KEY_LEFT) % 2 == 1) and -1
        or ((math.floor(keys / KEY_RIGHT) % 2 == 1) and 1 or 0)
    local dy = (math.floor(keys / KEY_UP) % 2 == 1) and -1
        or ((math.floor(keys / KEY_DOWN) % 2 == 1) and 1 or 0)
    for _, d in ipairs(PLAN_DIRS) do
        if d[1] == dx and d[2] == dy then return d end
    end
    return PLAN_DIRS[1]
end

-- One pixel along one axis, as room.c's step loop takes it (spikes count as
-- walls here: the input sanitizer cancels a step onto one).
function plan_can_step(x, y, key, dx, dy)
    local id = (x * 512 + y) * 4 + (key == KEY_LEFT and 0 or key == KEY_RIGHT and 1
        or key == KEY_UP and 2 or 3)
    local ok = plan_step_cache[id]
    if ok == nil then
        ok = can_step(x, y, key) and not body_on_spike(x + dx, y + dy)
        plan_step_cache[id] = ok
    end
    return ok
end

function plan_step(x, y, acc, d, spd)
    if d[1] == 0 and d[2] == 0 then return x, y, acc end
    acc = acc + spd
    while acc >= 5 do
        acc = acc - 5
        if d[1] ~= 0 and plan_can_step(x, y, d[1] < 0 and KEY_LEFT or KEY_RIGHT, d[1], 0) then
            x = x + d[1]
        end
        if d[2] ~= 0 and plan_can_step(x, y, d[2] < 0 and KEY_UP or KEY_DOWN, 0, d[2]) then
            y = y + d[2]
        end
    end
    return x, y, acc
end

-- First tick the hero (following d1 for n ticks, then d2) comes within
-- SCYTHE_PLAN_MARGIN of the scythe; 999 when it never does in the horizon.
function plan_eval(px, py, acc, spd, sc, d1, n, d2)
    local x, y, a = px, py, acc
    for k = 1, SCYTHE_PLAN_HORIZON do
        x, y, a = plan_step(x, y, a, k <= n and d1 or d2, spd)
        local bx, by = sc.x + sc.vx * k, sc.y + sc.vy * k
        local m = SCYTHE_PLAN_MARGIN
        if bx + sc.w + m > x + 5 and bx - m < x + 11
            and by + sc.h + m > y + 9 and by - m < y + 15 then
            return k
        end
    end
    return 999
end

function live_mortal_scythe()
    if EN == 0 then return nil end
    for i = 0, 31 do
        local p = EN + i * 28
        local flags = emu:read8(p + 1)
        if emu:read8(p) == 1 and flags % 2 == 1
            and math.floor(flags / 16) % 2 == 0 and emu:read8(p + 23) == 0xE1 then
            local vx, vy = emu:read8(p + 10), emu:read8(p + 11)
            if vx >= 128 then vx = vx - 256 end
            if vy >= 128 then vy = vy - 256 end
            local hb = emu:read8(p + 25)
            return {x=emu:read8(p + 3), y=emu:read8(p + 7), vx=vx, vy=vy,
                w=math.floor(hb / 16), h=hb % 16}
        end
    end
    return nil
end

-- The scythe a Reaper at (rx, ry) would release at a hero standing at
-- (hx, hy): reaper_cast.c stage_reaper_release / aim16, exactly.
function scythe_from_reaper(rx, ry, hx, hy)
    local dx, dy = hx + 8 - (rx + 5), hy + 8 - (ry + 6)
    local ax, ay = math.abs(dx), math.abs(dy)
    local function lean(minor, major)
        if minor * 4 < major then return 0 end
        if minor * 4 < major * 3 then return 1 end
        return 2
    end
    local a
    if ax >= ay then
        local f = lean(ay, ax)
        if dy < 0 then f = -f end
        a = (dx >= 0 and 4 + f or 12 - f) % 16
    else
        local f = lean(ax, ay)
        if dx < 0 then f = -f end
        a = (dy >= 0 and 8 - f or f) % 16
    end
    return {x=rx + 4, y=ry + 5, vx=PLAN_V16X[a + 1], vy=PLAN_V16Y[a + 1], w=10, h=10}
end

-- The held input that keeps the hero off `sc`: `prefer` (the route's own
-- direction) when it already survives, else standing still, else the other
-- straight lines, else a two-leg path (along the lane, then out). Returns
-- the direction and its first-hit tick (999 = clear).
function scythe_escape_plan(px, py, sc, prefer)
    plan_step_cache = {}
    local spd = math.max(1, emu:read8(PL + 7))
    local acc = emu:read8(PL + 23) % 5
    local best, best_hit = PLAN_DIRS[1], -1
    local function try(d1, n, d2)
        local hit = plan_eval(px, py, acc, spd, sc, d1, n, d2)
        if hit > best_hit then best, best_hit = d1, hit end
        return hit == 999
    end
    if prefer and try(prefer, SCYTHE_PLAN_HORIZON, prefer) then return prefer, 999 end
    for _, d in ipairs(PLAN_DIRS) do
        if try(d, SCYTHE_PLAN_HORIZON, d) then return d, 999 end
    end
    for _, n in ipairs({3, 6, 10, 15, 21}) do
        for i = 2, #PLAN_DIRS do
            for j = 2, #PLAN_DIRS do
                if i ~= j and try(PLAN_DIRS[i], n, PLAN_DIRS[j]) then
                    return PLAN_DIRS[i], 999
                end
            end
        end
    end
    return best, best_hit
end

-- Wind-up policy: "keep" when the route's own input leaves the hero
-- somewhere a release still has a walking escape; else the D-pad keys toward
-- the farthest such spot; nil when none is in reach (the dash decides).
function scythe_windup_steer(px, py, keys, body, eta)
    local rx, ry = body.x, body.y
    local horizon = math.max(2, math.min(12, math.floor(eta or 12)))
    local spd = math.max(1, emu:read8(PL + 7))
    local acc0 = emu:read8(PL + 23) % 5
    local function after(d)
        plan_step_cache = {}
        local x, y, a = px, py, acc0
        for _ = 1, horizon do x, y, a = plan_step(x, y, a, d, spd) end
        return x, y
    end
    -- Judge the spot the route's input reaches and the spot the hero holds
    -- now: the input can be blocked, and room 79 held a Sauran at x=208
    -- (13 px from the Reaper) for a whole wind-up while its RIGHT predicted
    -- an escapable x=220.
    local hx, hy = after(plan_keys_dir(keys))
    if scythe_escapable(px, py, rx, ry) and scythe_escapable(hx, hy, rx, ry) then
        return "keep"
    end
    local best_d, best_far = nil, -1
    for i = 2, #PLAN_DIRS do
        local x, y = after(PLAN_DIRS[i])
        local far = math.max(math.abs(x - rx), math.abs(y - ry))
        if far > best_far and scythe_escapable(x, y, rx, ry) then
            best_d, best_far = PLAN_DIRS[i], far
        end
    end
    return best_d and plan_dir_keys(best_d) or nil
end

-- Live-scythe policy: the D-pad keys to hold instead of `keys`, or nil to
-- leave them (their walk survives, or no walk does).
function scythe_live_keys(px, py, keys, frame, room)
    local sc = live_mortal_scythe()
    if not sc then return nil end
    local prefer = plan_keys_dir(keys)
    local d, hit = scythe_escape_plan(px, py, sc, prefer)
    local out = nil
    if hit == 999 and d ~= prefer then out = plan_dir_keys(d) end
    if DEBUG then
        debug_log(string.format("BOTSCYTHEPLAN f=%d room=%d pos=%d,%d shot=%d,%d v=%d,%d keys=%02X dir=%d,%d hit=%d",
            frame, room, px, py, sc.x, sc.y, sc.vx, sc.vy, out or keys, d[1], d[2], hit))
    end
    return out
end

-- Would a release right now, aimed where the hero stands, leave a walking
-- escape?
function scythe_escapable(px, py, rx, ry)
    local sc = scythe_from_reaper(rx, ry, px, py)
    sc.x = sc.x + sc.vx * SCYTHE_WINDUP_SLACK
    sc.y = sc.y + sc.vy * SCYTHE_WINDUP_SLACK
    plan_step_cache = {}
    local spd = math.max(1, emu:read8(PL + 7))
    local acc = emu:read8(PL + 23) % 5
    for i = 2, #PLAN_DIRS do
        if plan_eval(px, py, acc, spd, sc, PLAN_DIRS[i], SCYTHE_PLAN_HORIZON,
                PLAN_DIRS[i]) == 999 then
            return true
        end
    end
    return false
end


-- A dodge that could not move the hero (#960): Vespine pinned on a
-- Skeleton at a room's top edge picked UP 216 times running, never moved,
-- and the bones took a heart every ~205 frames until she died. Every
-- dodge branch picks its own direction, so the sequence itself checks it
-- before the first press: a direction that cannot step, or that already
-- failed to move the hero from this spot, falls back to the laterals and
-- then the opposite. After the sequence, a dodge that moved the hero less
-- than 2 px marks its direction dead at that spot for 300 frames. Reaper
-- and mortal-scythe dodges are left to their own planner.
dead_dodges = {}
dodge_start_x, dodge_start_y, dodge_start_dir = -1, -1, 0

function dodge_is_dead(px, py, dir, frame)
    for _, d in ipairs(dead_dodges) do
        if d.dir == dir and d.until_frame > frame
            and math.abs(d.x - px) <= 4 and math.abs(d.y - py) <= 4 then
            return true
        end
    end
    return false
end

function dodge_live_dir(px, py, dir, frame)
    if dir == 0 or (can_step(px, py, dir)
        and not dodge_is_dead(px, py, dir, frame)) then
        return dir
    end
    local options
    if dir == KEY_UP or dir == KEY_DOWN then
        options = {KEY_LEFT, KEY_RIGHT, dir == KEY_UP and KEY_DOWN or KEY_UP}
    else
        options = {KEY_UP, KEY_DOWN, dir == KEY_LEFT and KEY_RIGHT or KEY_LEFT}
    end
    for _, key in ipairs(options) do
        if can_step(px, py, key) and not dodge_is_dead(px, py, key, frame) then
            return key
        end
    end
    return dir
end

function dodge_note_result(px, py, frame)
    if dodge_start_dir == 0 then return end
    if math.max(math.abs(px - dodge_start_x), math.abs(py - dodge_start_y)) < 2 then
        local kept = {}
        for _, d in ipairs(dead_dodges) do
            if d.until_frame > frame then kept[#kept + 1] = d end
        end
        kept[#kept + 1] = {x = dodge_start_x, y = dodge_start_y,
            dir = dodge_start_dir, until_frame = frame + 300}
        dead_dodges = kept
        if DEBUG then
            debug_log(string.format("BOTDEADDODGE f=%d pos=%d,%d dir=%02X",
                frame, dodge_start_x, dodge_start_y, dodge_start_dir))
        end
    end
    dodge_start_dir = 0
end

function quintra_projectile_dash_dir(px, py, shot_x, shot_y)
    local dx, dy = px - shot_x, py - shot_y
    local primary = math.abs(dx) >= math.abs(dy)
        and (dx >= 0 and KEY_RIGHT or KEY_LEFT)
        or (dy >= 0 and KEY_DOWN or KEY_UP)
    local candidates
    if primary == KEY_LEFT or primary == KEY_RIGHT then
        candidates = {primary, KEY_UP, KEY_DOWN,
            primary == KEY_LEFT and KEY_RIGHT or KEY_LEFT}
    else
        candidates = {primary, KEY_LEFT, KEY_RIGHT,
            primary == KEY_UP and KEY_DOWN or KEY_UP}
    end
    for _, key in ipairs(candidates) do
        local step_x = key == KEY_RIGHT and 1 or key == KEY_LEFT and -1 or 0
        local step_y = key == KEY_DOWN and 1 or key == KEY_UP and -1 or 0
        local legal = true
        for step = 0, 7 do
            if not can_step(px + step_x * step, py + step_y * step, key) then
                legal = false
                break
            end
        end
        if legal then return key end
    end
    -- A generated nook can make every complete dash illegal. Preserve the
    -- old immediate-step fallback so the pilot can still walk out instead of
    -- freezing and treating a collision corner as an impossible state.
    for _, key in ipairs(candidates) do
        if can_step(px, py, key) then return key end
    end
    return primary
end

-- Keep this helper outside the controller's large top-level loop: mGBA's Lua
-- has a strict local-variable limit for that loop, while the helper gets its
-- own small local scope.
function quintra_leech_shake_dir(px, py, cycle)
    local shake_dirs = {KEY_LEFT, KEY_UP, KEY_DOWN, KEY_RIGHT}
    local direction = shake_dirs[(cycle % #shake_dirs) + 1]
    for offset = 0, #shake_dirs - 1 do
        local candidate = shake_dirs[((cycle + offset) % #shake_dirs) + 1]
        if can_step(px, py, candidate) then
            return candidate
        end
    end
    return direction
end

function quintra_body_overlap_escape(px, py, ex, ey)
    local primary
    if math.abs(px - ex) >= math.abs(py - ey)
        and math.abs(px - ex) > 0 then
        primary = px >= ex and KEY_RIGHT or KEY_LEFT
    elseif math.abs(py - ey) > 0 then
        primary = py >= ey and KEY_DOWN or KEY_UP
    else
        -- Exact centers provide no geometric "away" vector. Bias toward the
        -- room interior, then try every other physical lane.
        primary = px < 72 and KEY_RIGHT or KEY_LEFT
    end
    local opposite = primary == KEY_LEFT and KEY_RIGHT
        or primary == KEY_RIGHT and KEY_LEFT
        or primary == KEY_UP and KEY_DOWN or KEY_UP
    local side_a = (primary == KEY_LEFT or primary == KEY_RIGHT)
        and (py < 60 and KEY_DOWN or KEY_UP)
        or (px < 72 and KEY_RIGHT or KEY_LEFT)
    local side_b = side_a == KEY_LEFT and KEY_RIGHT
        or side_a == KEY_RIGHT and KEY_LEFT
        or side_a == KEY_UP and KEY_DOWN or KEY_UP
    for _, direction in ipairs({primary, side_a, side_b, opposite}) do
        if can_step(px, py, direction) then return direction end
    end
    return primary
end

-- The exact pixel routes (exact_body_goal_step's BFS, the firing-lane
-- searches) ask tile_at_px a dozen times per node, and every answer was an
-- emu:read8. In room 213 that was ~25 ms of host time a frame, and the
-- stage-9 victory contracts timed out at CI's 900 s (#1001). Memory only
-- changes in emu:runFrame, and inside the arena the answer depends only on
-- the 8x8 cell (every branch below splits on a multiple of 8), so cache it
-- per cell until the next frame. step() drops the cache after runFrame; a
-- change of arena size drops it too.
tile_cache, tile_cache_w, tile_cache_h = {}, -1, -1
function tile_at_px(x, y)
    if x < 0 or x >= QUINTRA_ARENA_W or y < 0 or y >= QUINTRA_ARENA_H then return 0 end
    if tile_cache_w ~= QUINTRA_ARENA_W or tile_cache_h ~= QUINTRA_ARENA_H then
        tile_cache, tile_cache_w, tile_cache_h = {}, QUINTRA_ARENA_W, QUINTRA_ARENA_H
    end
    local cell = math.floor(y / 8) * 64 + math.floor(x / 8)
    local tile = tile_cache[cell]
    if tile == nil then
        tile = tile_at_px_read(x, y)
        tile_cache[cell] = tile
    end
    return tile
end

function tile_at_px_read(x, y)
    if y >= 136 then
        if QUINTRA_ARENA_H > 136 and WB ~= 0 then
            local tx, ty = math.floor(x / 8), math.floor(y / 8)
            return emu:read8(WB + (ty - 17) * 31 + tx)
        end
        return 0
    end
    if x >= 160 then
        -- Riftwild and Crystal keep their extensions out of the compact
        -- 20x17 WRAM map. Outdoor columns are real generated terrain exposed
        -- through a second public strip; Crystal retains its authored floor
        -- and post-clear far-door contract.
        if QUINTRA_ARENA_H > 136 and WX ~= 0 then
            local tx, ty = math.floor(x / 8), math.floor(y / 8)
            return emu:read8(WX + ty * 11 + (tx - 20))
        end
        if x >= 216 then
            if y >= 64 and y < 80 and RS ~= 0 and emu:read8(RS + 11) > 0 then
                return 3
            end
            return 0
        end
        return (y >= 8 and y < 128) and 1 or 0
    end
    return emu:read8(TM + math.floor(y / 8) * 20 + math.floor(x / 8))
end

-- Player shots originate at +2 with a 7px hitbox. A direction that looks
-- cardinal from sprite origins can still start inside a wall seam (or sail
-- beside an 8px foe), so use the projectile's real centerline before asking
-- a short weapon to commit to a shot. Spikes are walkable hazard floor, not
-- projectile cover: body routing avoids them, but a bolt may correctly cross
-- a Toxic Mire pool to punish a mine planted inside it.
function projectile_lane_clear(px, py, ex, ey, aim)
    local sx, sy = px + 6, py + 6
    local gx, gy = ex + 4, ey + 4
    if aim == KEY_LEFT or aim == KEY_RIGHT then
        -- Most 8px enemy sprites deliberately use a 6x6 gameplay hitbox.
        -- Planning against the art's full eight pixels can approve a one-pixel
        -- "lane" where every 7px player shot misses the real body forever.
        if py + 9 <= ey or ey + 6 <= py + 2 then return false end
        local x, hi = math.min(sx, gx), math.max(sx, gx)
        while x <= hi do
            if not walkable(tile_at_px(x, sy)) then return false end
            x = lane_next_px(x, QUINTRA_ARENA_W)
        end
        return true
    end
    if px + 9 <= ex or ex + 6 <= px + 2 then return false end
    local y, hi = math.min(sy, gy), math.max(sy, gy)
    while y <= hi do
        if not walkable(tile_at_px(sx, y)) then return false end
        y = lane_next_px(y, QUINTRA_ARENA_H)
    end
    return true
end

-- The next coordinate along a lane where tile_at_px can answer differently:
-- the next 8px tile boundary, or the arena edge if that comes first (#1001).
-- tile_at_px is constant inside a tile, so projectile_lane_clear samples one
-- pixel per tile and gives the same answer as walking every pixel. A firing
-- lane search calls it per BFS node, and the per-pixel walk was most of the
-- host time of the stage-9 victory contracts.
function lane_next_px(v, edge)
    local n = v - v % 8 + 8
    if v < edge and edge < n then return edge end
    return n
end

function body_on_spike(px, py)
    -- Mirror room.c's hazard test exactly: spikes use the feet-box center,
    -- whereas ordinary wall collision probes four corners.
    return tile_at_px(px + 8, py + 12) == 31
end

-- Edge-strip recovery must respect the same hazard floor as the later input
-- sanitizer.  If the obvious inward pixel is a spike, choose a collision-safe
-- tangent and walk around it; blindly returning the inward key only lets the
-- sanitizer cancel that key back to zero forever.
edge_hazard_crossing = false
function safe_edge_step(px, py, inward, side_a, side_b)
    local ix = inward == KEY_RIGHT and 1 or inward == KEY_LEFT and -1 or 0
    local iy = inward == KEY_DOWN and 1 or inward == KEY_UP and -1 or 0
    if can_step(px, py, inward)
        and not body_on_spike(px + ix, py + iy) then
        return inward
    end
    -- Do not choose a merely safe adjacent tangent: a one-pixel nook can
    -- make the next frame prefer the opposite direction and ping-pong. Scan
    -- each complete edge lane for a point where the inward step really opens.
    for _, side in ipairs({side_a, side_b}) do
        local sx = side == KEY_RIGHT and 1 or side == KEY_LEFT and -1 or 0
        local sy = side == KEY_DOWN and 1 or side == KEY_UP and -1 or 0
        local x, y = px, py
        for _ = 1, 64 do
            if not can_step(x, y, side)
                or body_on_spike(x + sx, y + sy) then break end
            x, y = x + sx, y + sy
            if can_step(x, y, inward)
                and not body_on_spike(x + ix, y + iy) then
                return side
            end
        end
    end
    -- Some generated sealed rooms deliberately leave spikes as the only
    -- walkable release from a border pocket. Authorize this one intentional
    -- inward step so the general hazard sanitizer below does not turn it
    -- back into neutral input; once standing on the pool, its normal full-
    -- lane escape logic takes over.
    if can_step(px, py, inward) then edge_hazard_crossing = true end
    return inward
end

-- Mandatory fixtures deserve the same exact body route the cartridge uses,
-- rather than a coarse tile plan plus an unrelated recovery nudge.  Cache a
-- one-pixel route for the current Sigil and rebuild only if the real pickup
-- moves toward the hero.  First seek a wholly safe path; only use spikes if
-- the level genuinely leaves no other physical route to progression.
local sigil_pixel_route = nil
function sigil_pixel_step(room, px, py, ex, ey)
    local goal_x, goal_y = ex - 2, ey - 1
    local start = py * 160 + px
    if px == goal_x and py == goal_y then return 0 end
    if sigil_pixel_route and sigil_pixel_route.room == room
        and sigil_pixel_route.goal_x == goal_x and sigil_pixel_route.goal_y == goal_y
        and sigil_pixel_route.dirs[start] then
        return sigil_pixel_route.dirs[start]
    end
    local function build(allow_spikes)
        local qx, qy, head, tail = {px}, {py}, 1, 1
        local seen, previous, step = {[start] = true}, {}, {}
        local found = nil
        while head <= tail do
            local x, y = qx[head], qy[head]; head = head + 1
            local key = y * 160 + x
            if x == goal_x and y == goal_y then found = key; break end
            for d = 1, 4 do
                local dir = CARD_KEYS[d]
                local nx, ny = x + CARD_DX[d], y + CARD_DY[d]
                local next_key = ny * 160 + nx
                if nx >= 0 and nx <= 146 and ny >= 0 and ny <= 120
                    and not seen[next_key] and can_step(x, y, dir)
                    and (allow_spikes or not body_on_spike(nx, ny)) then
                    seen[next_key], previous[next_key], step[next_key] = true, key, dir
                    tail = tail + 1; qx[tail], qy[tail] = nx, ny
                end
            end
        end
        if not found then return nil end
        local dirs, node = {}, found
        while previous[node] do
            dirs[previous[node]] = step[node]
            node = previous[node]
        end
        return dirs
    end
    local dirs = build(false) or build(true)
    if not dirs then return nil end
    sigil_pixel_route = {room=room, goal_x=goal_x, goal_y=goal_y, dirs=dirs}
    return dirs[start]
end

-- Candidate policy used only by offline search. Its mode is selected through
-- an environment variable, never by ROM state or test writes; the default
-- remains the proven baseline below.
function giant_orbit_step(px, py, aim, retreat)
    local primary, secondary
    if aim == KEY_LEFT or aim == KEY_RIGHT then
        primary = py > 64 and KEY_UP or KEY_DOWN
        secondary = primary == KEY_UP and KEY_DOWN or KEY_UP
    else
        primary = px > (QUINTRA_ARENA_W / 2 - 8) and KEY_LEFT or KEY_RIGHT
        secondary = primary == KEY_LEFT and KEY_RIGHT or KEY_LEFT
    end
    if can_step(px, py, primary) then return primary end
    if can_step(px, py, secondary) then return secondary end
    return retreat
end

-- #1115: a Fold Star of depth 2-3 blooms tendrils in BG tiles (fold_bloom.c,
-- #263). A hot cell costs a half-heart, never the last. The bot had no model
-- of it, and in the Ember room 54 a stand-off that flipped UP/DOWN on the
-- midline stood on an arm for the whole bloom and took a hit every i-frame
-- cycle. The bloom is a timed window like the Star's damage window, so the
-- bot plans across the whole bloom, not frame by frame: input that keeps the
-- hero clear until the bloom ends passes unchanged; input that would step
-- onto a cell that goes hot before the end is held; a hero standing on such
-- a cell walks to the nearest spot that stays clear and holds there. Frame-
-- by-frame sidesteps moved the hero more and added deaths (lane6's #1115
-- attempts). Cell timing, arm stagger and the vein band mirror fold_bloom.c
-- exactly; wall clipping is ignored, which only costs a little room.
BLOOM_GUARD = os.getenv("QUINTRA_BOT_BLOOM_GUARD") ~= "0"
BLOOM_ARM_LEVEL = {1, 1, 1, 2, 2, 2, 2, 3, 3, 3, 3}
BLOOM_ARM_STEP = {1, 2, 3, 1, 2, 1, 2, 1, 1, 1, 1}
BLOOM_ARM_KIND = {4, 4, 4, 3, 3, 3, 3, 4, 4, 4, 4}
-- fold_bloom.c cell_lookup: [|dx| * 8 + |dy|] -> 1-based cell index.
BLOOM_CELL = {}
do
    local dx = {1, 2, 3, 2, 1, 4, 5, 0, 2, 6, 4}
    local dy = {1, 2, 3, 4, 5, 2, 1, 4, 6, 2, 0}
    for c = 1, 11 do BLOOM_CELL[dx[c] * 8 + dy[c]] = c end
end
BLOOM_PLANS = {
    [2] = {grow={28, 60}, retract={100, 92}, total=112},
    [3] = {grow={28, 60, 88}, retract={132, 124, 116}, total=144},
}
BLOOM_HURT = {{8, 12}, {5, 10}, {11, 10}, {5, 14}, {11, 14}}
BLOOM_ESCAPE_PX = 32

function bloom_arm_time(arm, u)
    if u < arm then return 0 end
    return u - arm - (u - arm) % 4
end

-- Blooming stars whose arms can reach the hero: {cx, cy, depth, plan, u}.
function bloom_stars(px, py)
    local out = {}
    if EN == 0 or not BLOOM_GUARD then return out end
    for i = 0, 31 do
        local p = EN + i * 28
        if emu:read8(p) == 2 and emu:read8(p + 1) % 2 == 1
            and emu:read8(p + 17) == 11 then
            local flags = emu:read8(p + 22)
            local depth = math.floor(flags / 2) % 4
            local plan = BLOOM_PLANS[depth]
            local cx, cy = emu:read8(p + 19), emu:read8(p + 20)
            if math.floor(flags / 64) % 2 == 1 and plan
                and math.abs(math.floor((px + 8) / 8) - cx) <= 9
                and math.abs(math.floor((py + 12) / 8) - cy) <= 9 then
                local u = plan.total - 1 - emu:read8(p + 18)
                -- Hits stop when level 1 retracts (fold_bloom_tick).
                if u < plan.retract[1] then
                    out[#out + 1] = {cx=cx, cy=cy, depth=depth, plan=plan, u=u}
                end
            end
        end
    end
    return out
end

-- Is pixel (x, y) hot at some frame in [u0, u1] (fold_bloom.c sample_hot)?
function bloom_point_hot(star, x, y, u0, u1)
    local dx = math.floor(x / 8) - star.cx
    local dy = math.floor(y / 8) - star.cy
    local arm, kind = 0
    if dx < 0 then arm = arm + 1; dx = -dx end
    if dy > 0 then arm = arm + 2 else dy = -dy end
    if dx > 6 or dy > 6 then return false end
    local c = BLOOM_CELL[dx * 8 + dy]
    if not c or BLOOM_ARM_LEVEL[c] > star.depth then return false end
    local l = BLOOM_ARM_LEVEL[c]
    local hot0 = star.plan.grow[l] + (BLOOM_ARM_STEP[c] - 1) * 4
    local hot1 = star.plan.retract[l] - 1
    -- arm_time never decreases, so its range over [u0, u1] is its ends.
    if bloom_arm_time(arm, u1) < hot0 or bloom_arm_time(arm, u0) > hot1 then
        return false
    end
    kind = BLOOM_ARM_KIND[c]
    if arm == 1 or arm == 2 then kind = 7 - kind end
    local rx, ry = x % 8, y % 8
    local d = kind == 3 and (rx - ry) or (rx + ry - 7)
    return math.abs(d) <= 1
end

-- Does any hurt point of a hero at (x, y) touch a hot cell between `ahead`
-- frames from now and the end of every bloom's hit window?
function bloom_spot_hit(stars, x, y, ahead)
    for _, s in ipairs(stars) do
        local u0 = s.u + ahead
        local u1 = s.plan.retract[1] - 1
        if u0 <= u1 then
            for _, o in ipairs(BLOOM_HURT) do
                if bloom_point_hot(s, x + o[1], y + o[2], u0, u1) then
                    return true
                end
            end
        end
    end
    return false
end

BLOOM_DIRS = {{KEY_RIGHT, 1, 0}, {KEY_LEFT, -1, 0},
              {KEY_DOWN, 0, 1}, {KEY_UP, 0, -1}}

function bloom_keys(px, py, keys)
    local stars = bloom_stars(px, py)
    if #stars == 0 then return keys end
    local function held(key) return math.floor(keys / key) % 2 == 1 end
    local nx, ny = px, py
    if held(KEY_RIGHT) then nx = nx + 1 elseif held(KEY_LEFT) then nx = nx - 1 end
    if held(KEY_DOWN) then ny = ny + 1 elseif held(KEY_UP) then ny = ny - 1 end
    local ab = keys % 4  -- A and B only: a lined-up shot still fires
    -- A step is judged from this frame on: whether the cart moves the hero
    -- before or after the bloom's tick, the new spot is clear either way.
    if not bloom_spot_hit(stars, nx, ny, 0) then return keys end
    if not bloom_spot_hit(stars, px, py, 0) then
        -- Keep the clear axis of a diagonal input, else hold the spot.
        if nx ~= px and not bloom_spot_hit(stars, nx, py, 0) then
            return ab + (nx > px and KEY_RIGHT or KEY_LEFT)
        end
        if ny ~= py and not bloom_spot_hit(stars, px, ny, 0) then
            return ab + (ny > py and KEY_DOWN or KEY_UP)
        end
        return ab
    end
    -- On a cell that goes hot before the end: walk to the nearest spot clear
    -- for the rest of the bloom. Prefer the input's own direction on a tie.
    local best, best_n = nil, BLOOM_ESCAPE_PX + 1
    for _, d in ipairs(BLOOM_DIRS) do
        local x, y = px, py
        for n = 1, best_n - 1 do
            if not can_step(x, y, d[1]) then break end
            x, y = x + d[2], y + d[3]
            if body_on_spike(x, y) then break end
            if not bloom_spot_hit(stars, x, y, n - 1) then
                if n < best_n or (n == best_n and held(d[1])) then
                    best, best_n = d[1], n
                end
                break
            end
        end
    end
    return best and (ab + best) or keys
end

-- Fold Stars are hazardous even while another enemy sorts as the primary
-- target. Their expanded core is invulnerable and sheds echo pressure, so a
-- player controller needs to yield space before that core reaches contact
-- range, then may resume normal targeting for the contracted punish window.
function fold_star_guard(px, py)
    local star = enemy_target(px, py, 11)
    local range, aim, retreat
    if not star or star.state == 0 then return nil end
    range = math.max(math.abs(star.x - px), math.abs(star.y - py))
    if range >= 56 then return nil end
    if math.abs(star.x - px) >= math.abs(star.y - py) then
        aim = star.x > px and KEY_RIGHT or KEY_LEFT
    else
        aim = star.y > py and KEY_DOWN or KEY_UP
    end
    retreat = (aim == KEY_UP and KEY_DOWN)
        or (aim == KEY_DOWN and KEY_UP)
        or (aim == KEY_LEFT and KEY_RIGHT) or KEY_LEFT
    return giant_orbit_step(px, py, aim, retreat)
end

-- A flying enemy can occupy an isolated side of generated cover: there is no
-- body-valid route to its current tile, so a tile BFS correctly has no answer
-- but an aimed fallback would keep firing into the same wall. After the normal
-- no-damage watchdog has proved that this is not a brief alignment issue,
-- step sideways to expose a new cardinal lane. This remains ordinary D-pad
-- input and never assumes the enemy will stay at its sampled position.
function cover_recovery_step(px, py, aim, phase)
    local first, second, retreat
    if aim == KEY_UP or aim == KEY_DOWN then
        first = (phase % 2 == 0) and KEY_LEFT or KEY_RIGHT
        second = (first == KEY_LEFT) and KEY_RIGHT or KEY_LEFT
        retreat = (aim == KEY_UP) and KEY_DOWN or KEY_UP
    else
        first = (phase % 2 == 0) and KEY_UP or KEY_DOWN
        second = (first == KEY_UP) and KEY_DOWN or KEY_UP
        retreat = (aim == KEY_LEFT) and KEY_RIGHT or KEY_LEFT
    end
    if can_step(px, py, first) then return first end
    if can_step(px, py, second) then return second end
    if can_step(px, py, retreat) then return retreat end
    return aim
end

function direction_from_keys(keys)
    if keys % 0x20 >= KEY_RIGHT then return KEY_RIGHT end
    if keys % 0x40 >= KEY_LEFT then return KEY_LEFT end
    if keys % 0x80 >= KEY_UP then return KEY_UP end
    if keys >= KEY_DOWN then return KEY_DOWN end
    return 0
end

-- Convert a tile-BFS direction into collision-safe pixel input. A 12px body
-- can occupy the same nominal tile cell at several offsets; before moving
-- through a narrow gap, center the perpendicular axis on the cell represented
-- by BFS. This closes the tile-vs-pixel mismatch without touching game state.
function aligned_step(d, sx, sy, px, py, fallback)
    if not d then return fallback end
    -- Late-run speed upgrades can move the champion several pixels between
    -- controller observations. Requiring a one-pixel centerline makes the
    -- pilot overshoot and reverse forever beside long cover runs. A four-
    -- pixel lane still keeps the 12px body inside a two-tile doorway while
    -- allowing every authored movement tier to commit to the BFS step.
    local lane_tolerance = 4
    if d == 1 or d == 3 then
        -- Direction indices are N/E/S/W, so vertical travel centers the
        -- horizontal body span before crossing a wall seam.
        local want_x = sx * 8 - 9
        if px < want_x - lane_tolerance then return KEY_RIGHT end
        if px > want_x + lane_tolerance then return KEY_LEFT end
        local travel = CARD_KEYS[d]
        if not can_step(px, py, travel) then
            -- Do not re-center until the intended lane is actually open.
            -- A pillar may require several pixels of continuous side travel;
            -- choosing "toward center" again after the first correction
            -- creates a two-pixel oscillation beside that same corner.
            local left_open, right_open = true, true
            for offset = 1, 40 do
                if left_open then
                    left_open = can_step(px - offset + 1, py, KEY_LEFT)
                    if left_open and can_step(px - offset, py, travel) then
                        return KEY_LEFT
                    end
                end
                if right_open then
                    right_open = can_step(px + offset - 1, py, KEY_RIGHT)
                    if right_open and can_step(px + offset, py, travel) then
                        return KEY_RIGHT
                    end
                end
            end
        end
    else
        -- Mirrored rule for east/west travel.
        local want_y = sy * 8 - 11
        if want_y < 0 then want_y = 0
        elseif want_y > QUINTRA_ARENA_H - 16 then
            want_y = QUINTRA_ARENA_H - 16
        end
        if py < want_y - lane_tolerance then return KEY_DOWN end
        if py > want_y + lane_tolerance then return KEY_UP end
        local travel = CARD_KEYS[d]
        if not can_step(px, py, travel) then
            local up_open, down_open = true, true
            for offset = 1, 40 do
                if up_open then
                    up_open = can_step(px, py - offset + 1, KEY_UP)
                    if up_open and can_step(px, py - offset, travel) then
                        return KEY_UP
                    end
                end
                if down_open then
                    down_open = can_step(px, py + offset - 1, KEY_DOWN)
                    if down_open and can_step(px, py + offset, travel) then
                        return KEY_DOWN
                    end
                end
            end
        end
    end
    return CARD_KEYS[d] or fallback
end

function clear_cardinal_lane(x, y, gx, gy)
    if x == gx then
        local lo, hi = math.min(y, gy) + 1, math.max(y, gy) - 1
        for ty = lo, hi do
            -- Spikes constrain feet routes, not a weapon's line of fire.
            if not walkable(tile_at_px(x * 8, ty * 8)) then return false end
        end
        return true
    end
    if y == gy then
        local lo, hi = math.min(x, gx) + 1, math.max(x, gx) - 1
        for tx = lo, hi do
            if not walkable(tile_at_px(tx * 8, y * 8)) then return false end
        end
        return true
    end
    return false
end

-- Lane-aware approach (#203). The pilot took most stage-1 hits standing in
-- a fire lane it had already seen: it fought from the first attack cell BFS
-- reached. With this mode, target_step keeps searching LANE_AWARE_EXTRA
-- tiles past that cell, scores every attack cell by its exposure, and takes
-- the cheapest. Equal scores keep the first cell, so with no hazards in the
-- room the route is unchanged.
-- On the fixed-room harness (docs/balance/room-harness.md) it helped only
-- Corvin, the frail ranged kit, and cost Sauran, so it is on for Corvin by
-- default. QUINTRA_BOT_LANE_AWARE=1 turns it on for every kit, =0 off.
local lane_aware_env = os.getenv("QUINTRA_BOT_LANE_AWARE")
LANE_AWARE = lane_aware_env == "1"
    or (lane_aware_env ~= "0" and CLASS == 2)
LANE_AWARE_EXTRA = tonumber(os.getenv("QUINTRA_BOT_LANE_AWARE_EXTRA") or "") or 4
LANE_AWARE_SHOT_COST = 6
LANE_AWARE_LINE_COST = 3

-- Hostile shots in flight and the other live bodies: everything but the
-- body at (ex, ey) that target_step is routing to.
function lane_hazards(ex, ey)
    local shots, bodies = {}, {}
    if EN == 0 then return shots, bodies end
    for i = 0, 31 do
        local p = EN + i * 28
        local kind, flags = emu:read8(p), emu:read8(p + 1)
        if flags % 2 == 1 then
            local x, y = emu:read8(p + 3), emu:read8(p + 7)
            if kind == 1 and math.floor(flags / 16) % 2 == 0 then
                local vx, vy = emu:read8(p + 10), emu:read8(p + 11)
                if vx >= 128 then vx = vx - 256 end
                if vy >= 128 then vy = vy - 256 end
                vx, vy = quintra_kit_velocity(p, vx, vy)
                if vx ~= 0 or vy ~= 0 then
                    shots[#shots + 1] = {x=x, y=y, vx=vx, vy=vy}
                end
            elseif kind == 2 and (math.abs(x - ex) > 8 or math.abs(y - ey) > 8) then
                bodies[#bodies + 1] = {x=x, y=y}
            end
        end
    end
    return shots, bodies
end

-- Exposure of the hero standing on BFS cell (cx, cy): a shot whose path
-- crosses the feet box within 24 frames, and another body sharing the cell's
-- row or column with open floor between (it aims along that line).
function lane_exposure(cx, cy, shots, bodies)
    local hx, hy = cx * 8 - 1, cy * 8 + 1
    local cost = 0
    for _, s in ipairs(shots) do
        for t = 0, 24 do
            local bx, by = s.x + 3 + s.vx * t, s.y + 3 + s.vy * t
            if math.abs(bx - hx) <= 7 and math.abs(by - hy) <= 7 then
                cost = cost + LANE_AWARE_SHOT_COST
                break
            end
        end
    end
    for _, b in ipairs(bodies) do
        local bx, by = b.x + 4, b.y + 4
        local d = math.abs(bx - hx) + math.abs(by - hy)
        if d <= 80 and (math.abs(bx - hx) <= 6 or math.abs(by - hy) <= 6)
            and clear_cardinal_lane(cx, cy, math.floor(bx / 8), math.floor(by / 8)) then
            cost = cost + LANE_AWARE_LINE_COST
        end
    end
    return cost
end

-- Controller-only melee pursuit around procgen cover. Ranged champions can
-- fire over a useful standoff distance, but short weapons must first route to
-- a body-valid cell near the target instead of clawing into the intervening
-- pillar forever.
local target_step_cache = nil
function target_step(px, py, ex, ey, fallback, near_tiles)
    if TM == 0 then return fallback end
    local reach = near_tiles or 1
    local sx, sy = math.floor((px + 13) / 8), math.floor((py + 15) / 8)
    local gx, gy = math.floor((ex + 4) / 8), math.floor((ey + 4) / 8)
    local same_pixel_lane = math.abs(ex - px) <= 5 or math.abs(ey - py) <= 5
    local route_room = RS ~= 0 and emu:read8(RS + 1) or 255
    local route_world = RS ~= 0 and emu:read8(RS + 17) or 0
    local route_screen = RS ~= 0 and (route_world == 1
        and emu:read8(RS + 18) or emu:read8(RS + 19)) or 255
    local lane_shots, lane_bodies = nil, nil
    if LANE_AWARE then
        lane_shots, lane_bodies = lane_hazards(ex, ey)
        if #lane_shots == 0 and #lane_bodies == 0 then
            lane_shots, lane_bodies = nil, nil
        end
    end
    if not lane_shots and target_step_cache
        and target_step_cache.sx == sx and target_step_cache.sy == sy
        and target_step_cache.gx == gx and target_step_cache.gy == gy
        and target_step_cache.reach == reach
        and target_step_cache.fallback == fallback
        and target_step_cache.same_pixel_lane == same_pixel_lane
        and target_step_cache.room == route_room
        and target_step_cache.world == route_world
        and target_step_cache.screen == route_screen
        and target_step_cache.spikes == route_spikes_ok then
        target_step_reached = target_step_cache.reached
        return aligned_step(target_step_cache.dir, sx, sy, px, py, fallback)
    end
    local qx, qy, head, tail = {sx}, {sy}, 1, 1
    local seen, prev, prevkey = {}, {}, {}
    local cols = math.floor(QUINTRA_ARENA_W / 8)
    local rows = math.floor(QUINTRA_ARENA_H / 8)
    local start = sy * cols + sx
    seen[start] = true
    local target, best, best_dist = nil, nil, 0x7FFF
    local depth = {[start] = 0}
    local lane_limit, lane_score = nil, nil
    while head <= tail do
        local x, y = qx[head], qy[head]; head = head + 1
        local here = y * cols + x
        if lane_limit and depth[here] > lane_limit then break end
        -- A moving enemy can temporarily have no body-valid cardinal firing
        -- lane. Retain the closest reachable approach cell instead of
        -- discarding the entire BFS and blindly walking the fallback into a
        -- wall. The next frame recomputes against the enemy's live position.
        local dist = math.abs(x - gx) + math.abs(y - gy)
        if dist < best_dist then
            best, best_dist = y * cols + x, dist
        end
        -- Cardinal weapons cannot connect from a diagonal stopping cell.
        -- Finish on the target's row or column, within two tiles, so the
        -- subsequent aim input describes a real melee line instead of
        -- repeatedly slashing past one corner of the enemy hitbox.
        -- Stop within one tile: Sauran's Tail Spike and Vespine's Stinger
        -- cannot connect from the old two-tile stopping cell.
        if ((x == gx and math.abs(y - gy) <= reach)
            or (y == gy and math.abs(x - gx) <= reach))
            and clear_cardinal_lane(x, y, gx, gy)
            -- Sharing a coarse 8px tile is not a firing lane: the hero's
            -- body can be on the opposite side of a pillar seam, with the
            -- target still diagonally offset by a full hurtbox. Continue BFS
            -- to a neighboring body-valid lane until pixel aim can finish.
            and (x ~= sx or y ~= sy or same_pixel_lane) then
            if not lane_shots then
                target = y * cols + x
                break
            end
            -- Score = tiles walked + exposure; the cell the hero already
            -- stands on gets one tile of hysteresis so passing shots do not
            -- make it hop between two equal cells.
            local score = depth[here]
                + lane_exposure(x, y, lane_shots, lane_bodies)
                - (here == start and 1 or 0)
            if not lane_score or score < lane_score then
                target, lane_score = here, score
            end
            lane_limit = lane_limit or (depth[here] + LANE_AWARE_EXTRA)
        end
        for d = 1, 4 do
            local nx, ny = x + CARD_DX[d], y + CARD_DY[d]
            local nk = ny * cols + nx
            if nx >= 1 and nx <= cols - 1 and ny >= 1 and ny <= rows - 1
                and not seen[nk] and body_walkable(nx, ny) then
                seen[nk], prev[nk], prevkey[nk] = true, y * cols + x, d
                depth[nk] = depth[here] + 1
                tail = tail + 1; qx[tail], qy[tail] = nx, ny
            end
        end
    end
    -- Whether the goal itself was reached, or only the closest cell to it.
    target_step_reached = target ~= nil
    if lane_shots then
        -- A hazard-scored route is only good for this frame.
        local dir = nil
        if not target then target = best end
        if target and target ~= start then
            while prev[target] and prev[target] ~= start do target = prev[target] end
            dir = prevkey[target]
        end
        target_step_cache = nil
        if not dir then return fallback end
        return aligned_step(dir, sx, sy, px, py, fallback)
    end
    if not target then target = best end
    if not target or target == start then
        target_step_cache = {
            sx=sx, sy=sy, gx=gx, gy=gy, reach=reach, fallback=fallback,
            same_pixel_lane=same_pixel_lane, room=route_room,
            world=route_world, screen=route_screen, dir=nil,
            spikes=route_spikes_ok, reached=target_step_reached
        }
        return fallback
    end
    while prev[target] and prev[target] ~= start do target = prev[target] end
    local route_dir = prevkey[target]
    target_step_cache = {
        sx=sx, sy=sy, gx=gx, gy=gy, reach=reach, fallback=fallback,
        same_pixel_lane=same_pixel_lane, room=route_room,
        world=route_world, screen=route_screen, dir=route_dir,
        spikes=route_spikes_ok, reached=target_step_reached
    }
    return aligned_step(route_dir, sx, sy, px, py, fallback)
end

-- Route the champion's real 12px feet box to one exact top-left coordinate.
-- Puzzle interactions care about a specific side of a cairn or the center of
-- a floor rune, so the combat helper's "any cardinal firing lane" endpoint is
-- intentionally too loose here.
-- Keyed by goal + room/world/screen. A rune approach alternates between the
-- note and its step-off tile, and a single-entry cache then re-ran the
-- full-field pixel BFS (~0.4 s of host time) on every emulator frame: an
-- endurance trial crawled at ~2 fps and never wrote its CSV row.
local body_goal_pixel_routes, body_goal_pixel_route_count = {}, 0
-- #1316: room/goal keys the quantum search could not reach (see
-- exact_body_goal_step). Bounded with the route cache.
local body_goal_quantum_misses = {}

-- Rune plates are pitch-coloured note tiles (#115): idle BGT_NOTE_0..4
-- (111..115), lit BGT_NOTE_LIT_0..4 (116..120), and the reset flash
-- BGT_NOTE_FLASH (121). They are no longer BGT_SWITCH (33); treating "not
-- 33" as lit made the controller believe every note was already played and
-- park on a step-off goal forever (#601).
local RUNE_NOTE_IDLE_LO, RUNE_NOTE_LIT_LO, RUNE_NOTE_LIT_HI, RUNE_NOTE_FLASH =
    111, 116, 120, 121
function rune_tile_is_plate(tile)
    return tile >= RUNE_NOTE_IDLE_LO and tile <= RUNE_NOTE_FLASH
end
function rune_tile_is_lit(tile)
    return tile >= RUNE_NOTE_LIT_LO and tile <= RUNE_NOTE_LIT_HI
end

-- The cart's accepted-plate mask (room_rune_lit_mask, bit = plate index).
-- Re-stepping on an accepted plate flashes it (BGT_NOTE_FLASH, 8 frames),
-- which the tile test reads as unlit: the pilot then took that plate as
-- next, stood on it, and re-flashed it on every jittered contact for
-- 30,000 frames (#603, wolfkin_cadence_policy run 2). Prefer the mask.
RUNE_LIT_ADDR = tonumber(os.getenv("QUINTRA_RUNE_LIT_ADDR") or "0") or 0
function rune_plate_is_lit(rune, x, y)
    if RUNE_LIT_ADDR ~= 0 then
        return (emu:read8(RUNE_LIT_ADDR) & (1 << (rune - 1))) ~= 0
    end
    return rune_tile_is_lit(emu:read8(TM + y * 20 + x))
end

-- The visible Waystone layout: three notes on the first dungeon, four corner
-- notes on the second, and the corners plus a centre pivot after that. The
-- cartridge chooses by bosses beaten, not by stage index, so read which
-- fixtures are actually drawn instead of guessing from the stage.
-- Plate positions come from the cart's own room_rune_x/y when the launcher
-- passes their addresses: the Rune Sequence court and the phase row are
-- mirrored per seed (deep-puzzles PR), so the authored tables below are the
-- unmirrored layouts and the fallback when no address is known.
RUNE_N_ADDR = tonumber(os.getenv("QUINTRA_RUNE_N_ADDR") or "0") or 0
RUNE_X_ADDR = tonumber(os.getenv("QUINTRA_RUNE_X_ADDR") or "0") or 0
RUNE_Y_ADDR = tonumber(os.getenv("QUINTRA_RUNE_Y_ADDR") or "0") or 0
-- #1299: a Rune court's corrupted decoy plates borrow room_row_phrase:
-- bytes 0-2 packed cells ((y - 3) * 16 + (x - 2)), byte 3 the armed mask.
-- The pilot never steps on one (a status, mostly Confusion).
GLITCH_ADDR = tonumber(os.getenv("QUINTRA_GLITCH_ADDR") or "0") or 0
-- #1346: the Aether Lattice row's decoys live in the rune arrays' spare
-- slot 4: cells at room_rune_x[4] / room_rune_y[4], the armed mask in bits
-- 0-1 of room_rune_pitch[4]. Read only in a Phase Switch room (kind 3).
RUNE_PITCH_ADDR = tonumber(os.getenv("QUINTRA_RUNE_PITCH_ADDR") or "0") or 0
-- Read once a frame, like puzzle_kind_cache: the rune and phase fixture
-- tests run in route searches, and re-reading the plates per call made a
-- stage 9 Rune court cost minutes of host CPU.
rune_layout_cache = nil
function rune_layout_from_wram()
    if RUNE_N_ADDR == 0 or RUNE_X_ADDR == 0 or RUNE_Y_ADDR == 0 then return nil end
    if rune_layout_cache == nil then
        rune_layout_cache = false
        local n = emu:read8(RUNE_N_ADDR)
        if n >= 3 and n <= 5 then
            local xs, ys = {}, {}
            for i = 1, n do
                xs[i] = emu:read8(RUNE_X_ADDR + i - 1)
                ys[i] = emu:read8(RUNE_Y_ADDR + i - 1)
            end
            rune_layout_cache = {n, xs, ys, {}, {}}
            if n == 4 and RUNE_PITCH_ADDR ~= 0 and puzzle_kind_now() == 3 then
                local meta = emu:read8(RUNE_PITCH_ADDR + 4)
                for i = 0, 1 do
                    if meta & (1 << i) ~= 0 then
                        local c = emu:read8((i == 0 and RUNE_X_ADDR or RUNE_Y_ADDR) + 4)
                        rune_layout_cache[5][(3 + (c >> 4)) * 32 + 2 + (c & 15)] = true
                    end
                end
            end
            if GLITCH_ADDR ~= 0 then
                local live = emu:read8(GLITCH_ADDR + 3)
                for i = 0, 2 do
                    if live & (1 << i) ~= 0 then
                        local c = emu:read8(GLITCH_ADDR + i)
                        rune_layout_cache[4][(3 + (c >> 4)) * 32 + 2 + (c & 15)] = true
                    end
                end
            end
        end
    end
    if not rune_layout_cache then return nil end
    return rune_layout_cache[1], rune_layout_cache[2], rune_layout_cache[3]
end

function puzzle_rune_layout()
    if TM == 0 then return nil end
    local wn, wxs, wys = rune_layout_from_wram()
    if wn then return wn, wxs, wys end
    local function plate(x, y) return rune_tile_is_plate(emu:read8(TM + y * 20 + x)) end
    if plate(3, 4) and plate(16, 4) and plate(4, 12) and plate(15, 12) then
        if plate(10, 8) then
            return 5, {3, 16, 4, 15, 10}, {4, 4, 12, 12, 8}
        end
        return 4, {3, 16, 4, 15}, {4, 4, 12, 12}
    end
    if plate(5, 8) and plate(10, 5) and plate(14, 10) then
        return 3, {5, 10, 14}, {8, 5, 10}
    end
    return nil
end

-- The puzzle kind, read once a frame: the fixture tests below run per node
-- of exact_body_goal_step's pixel BFS (#1001). nil when there is no address.
puzzle_kind_cache = nil
function puzzle_kind_now()
    if PUZZLE_KIND == 0 then return nil end
    if puzzle_kind_cache == nil then puzzle_kind_cache = emu:read8(PUZZLE_KIND) end
    return puzzle_kind_cache
end

-- Retaining the visible fixture coordinates keeps the controller from
-- accidentally pressing an unconfirmed rune while routing to its intended
-- target. Confirmed notes may be crossed, but avoiding them costs nothing.
function puzzle_rune_fixture_at(tx, ty)
    if puzzle_kind_now() ~= 2 then return false end
    local count, xs, ys = puzzle_rune_layout()
    if not count then return false end
    for i = 1, count do
        if xs[i] == tx and ys[i] == ty then return true end
    end
    return rune_layout_cache and rune_layout_cache[4]
        and rune_layout_cache[4][ty * 32 + tx] or false
end

-- The phase switch's call-and-response row (rune_row.c): four note plates
-- staggered across the centre road.
PHASE_PLATE_X, PHASE_PLATE_Y = {4, 8, 12, 16}, {7, 9, 7, 9}
-- The row is mirrored per seed; take the live plates from WRAM when the
-- launcher passes the addresses (room_rune_count is 4 in a phase room).
function phase_plates_refresh()
    local n, xs, ys = rune_layout_from_wram()
    if n == 4 then
        for i = 1, 4 do PHASE_PLATE_X[i], PHASE_PLATE_Y[i] = xs[i], ys[i] end
    end
end
function puzzle_phase_fixture_at(tx, ty)
    if puzzle_kind_now() ~= 3 then return false end
    phase_plates_refresh()
    for i = 1, 4 do
        if tx == PHASE_PLATE_X[i] and ty == PHASE_PLATE_Y[i] then return true end
    end
    return rune_layout_cache and rune_layout_cache[5]
        and rune_layout_cache[5][ty * 32 + tx] or false
end

-- The farthest the hero's feet move in one frame (#1161).
FIXTURE_STEP_MARGIN = 2
function exact_body_goal_step(px, py, goal_x, goal_y)
    local stride = QUINTRA_ARENA_W
    local max_player_x = QUINTRA_ARENA_W - 16
    local max_player_y = QUINTRA_ARENA_H - 16
    local start = py * stride + px
    local start_feet_tx = math.floor((px + 8) / 8)
    local start_feet_ty = math.floor((py + 12) / 8)
    local goal_feet_tx = math.floor((goal_x + 8) / 8)
    local goal_feet_ty = math.floor((goal_y + 12) / 8)
    local route_room = emu:read8(RS + 1)
    local route_world = emu:read8(RS + 17)
    local route_screen = route_world == 1 and emu:read8(RS + 18)
        or emu:read8(RS + 19)
    if px == goal_x and py == goal_y then return 0 end
    local route_key = string.format("%d,%d,%d,%d,%d",
        goal_x, goal_y, route_room, route_world, route_screen)
    local body_goal_pixel_route = body_goal_pixel_routes[route_key]
    if body_goal_pixel_route then
        if body_goal_pixel_route.dirs[start] then
            return body_goal_pixel_route.dirs[start]
        end
        -- A blocked exact endpoint used to repeat a 50k-node pixel BFS every
        -- emulator frame. Cache that negative result for this room/goal and
        -- let the cheap tile route below make progress instead.
        if body_goal_pixel_route.unreachable then return nil end
    end
    -- The fixture tiles this route must not cross, built once per search: the
    -- per-node calls into puzzle_rune_fixture_at/puzzle_phase_fixture_at
    -- dominated host time in a five-note Rune court (stage 9, PR 1116).
    local fixture = {}
    local fixture_kind = puzzle_kind_now()
    if fixture_kind == 2 then
        local count, xs, ys = puzzle_rune_layout()
        for i = 1, count or 0 do fixture[ys[i] * 64 + xs[i]] = true end
    elseif fixture_kind == 3 then
        phase_plates_refresh()
        for i = 1, 4 do fixture[PHASE_PLATE_Y[i] * 64 + PHASE_PLATE_X[i]] = true end
        -- #1346: armed Lattice decoys (a status on contact).
        if rune_layout_cache and rune_layout_cache[5] then
            for k in pairs(rune_layout_cache[5]) do
                fixture[(k >> 5) * 64 + (k & 31)] = true
            end
        end
    end
    fixture[goal_feet_ty * 64 + goal_feet_tx] = nil
    fixture[start_feet_ty * 64 + start_feet_tx] = nil
    -- #1316: the cart moves the hero floor(move_acc / 5) one-pixel steps a
    -- frame and stops at the first blocked pixel (room.c). At SPD 10 that is
    -- exactly 2 px every frame whatever the accumulator holds, so walking
    -- never changes the hero's parity. A 1-px search routed a stage-7 rune
    -- through a lane at an odd y (83) that only a stop against scenery can
    -- reach; from 84 the route said UP and the hero landed on 82, from 82
    -- it said DOWN and it landed on 84, for 6,400 frames. So search one
    -- frame of travel per edge first, stopping where the cart stops, and
    -- accept the goal within the quantum. Speeds that are not a multiple of
    -- 5 vary the step frame to frame and keep the 1-px search. A quantum
    -- search that finds nothing falls back to the 1-px one, so no goal the
    -- old route reached is lost.
    local function search(q)
        local qx, qy, head, tail = {px}, {py}, 1, 1
        local seen, previous, step = {[start] = true}, {}, {}
        local found = nil
        while head <= tail do
            local x, y = qx[head], qy[head]; head = head + 1
            local key = y * stride + x
            -- Not the start: a hero already inside the quantum keeps the
            -- old answer (a step toward the exact pixel), never "no route".
            if (x == goal_x and y == goal_y) or (key ~= start
                and math.abs(x - goal_x) < q and math.abs(y - goal_y) < q) then
                found = key
                break
            end
            for d = 1, 4 do
                local dir = CARD_KEYS[d]
                local nx, ny, moved, legal = x, y, 0, true
                for s = 1, q do
                    local sx, sy = nx + CARD_DX[d], ny + CARD_DY[d]
                    if sx < 0 or sx > max_player_x or sy < 0 or sy > max_player_y then
                        break
                    end
                    -- A last step onto a seen node is skipped before the
                    -- costly can_step, as the 1-px search always did: it
                    -- lands on that seen node or, blocked, stops here.
                    if s == q and seen[sy * stride + sx] then
                        if q == 1 or can_step(nx, ny, dir) then legal = false end
                        break
                    end
                    -- The cart stops at the first blocked pixel.
                    if not can_step(nx, ny, dir) then break end
                    -- #1161: a step may not head into another fixture within
                    -- one frame's travel. Only the heading is probed: a margin
                    -- all round hemmed in a hero standing beside a plate, and
                    -- the room-wide "unreachable" cache then froze the route.
                    -- A spike or fixture is not a wall: the cart walks onto it.
                    for probe = 0, FIXTURE_STEP_MARGIN, FIXTURE_STEP_MARGIN do
                        local feet_tx = math.floor((sx + CARD_DX[d] * probe + 8) / 8)
                        local feet_ty = math.floor((sy + CARD_DY[d] * probe + 12) / 8)
                        -- fixture (built above) already leaves out the start
                        -- and goal feet tiles.
                        if fixture[feet_ty * 64 + feet_tx] then legal = false; break end
                    end
                    if not legal or body_on_spike(sx, sy) then legal = false; break end
                    nx, ny, moved = sx, sy, moved + 1
                end
                local next_key = ny * stride + nx
                if legal and moved > 0 and not seen[next_key] then
                    seen[next_key], previous[next_key], step[next_key] = true, key, dir
                    tail = tail + 1
                    qx[tail], qy[tail] = nx, ny
                end
            end
        end
        return found, previous, step
    end
    local spd = PL ~= 0 and emu:read8(PL + 7) or 0
    local quantum = (spd >= 10 and spd % 5 == 0) and math.floor(spd / 5) or 1
    -- A goal the quantum search cannot reach stays unreachable to it for
    -- this room: replanning floods the field once, not twice, a frame.
    local found, previous, step = nil, nil, nil
    if quantum > 1 and not body_goal_quantum_misses[route_key] then
        found, previous, step = search(quantum)
        if not found then body_goal_quantum_misses[route_key] = true end
    end
    local dirs = nil
    if not found then
        -- The Kiln King's brick makes a step's legality depend on where it
        -- starts, and he walks: the field does not cover him.
        if (KILN_ON ~= 0 and emu:read8(KILN_ON) ~= 0)
            or px < 0 or px > max_player_x or py < 0 or py > max_player_y
            or goal_x < 0 or goal_x > max_player_x
            or goal_y < 0 or goal_y > max_player_y then
            found, previous, step = search(1)
        else
            dirs = route_field_dirs(route_key, start, goal_y * stride + goal_x,
                fixture)
            found = dirs and start
        end
    end
    -- Bound the cache: a fresh room or a wandering goal starts over.
    if body_goal_pixel_route_count >= 8 then
        body_goal_pixel_routes, body_goal_pixel_route_count = {}, 0
        body_goal_quantum_misses = {}
    end
    body_goal_pixel_route_count = body_goal_pixel_route_count + 1
    if not found then
        body_goal_pixel_routes[route_key] = {dirs={}, unreachable=true}
        return nil
    end
    if not dirs then
        dirs = {}
        local node = found
        while previous[node] do
            dirs[previous[node]] = step[node]
            node = previous[node]
        end
    end
    body_goal_pixel_routes[route_key] = {dirs=dirs}
    return dirs[start]
end

-- The 1-px search, answered from one distance field per goal. The route cache
-- above keeps only the pixels of the path it found, and a hero who moves two
-- pixels in a frame or is knocked aside is soon off them: in room 192's Rune
-- court that flooded up to 27k pixels again on every frame, 25-90 ms each,
-- and #1857's determinism test ran out of its 840 s on a CI runner.
--
-- The field floods back from the goal, only as far as the start needs, and
-- goes on from there for the next start. The answer is the one search(1)
-- gives, pixel for pixel: a queue that tries directions in CARD_KEYS order
-- finds the shortest path that comes first in that order, which is the first
-- direction, at every pixel, that lowers the distance to the goal.
-- A field is only good for the map it was built on, so the terrain and the
-- fixtures are compared first. scripts/test_bot_route_field.py.
route_fields, route_field_count = {}, 0
route_tile_class = {}

function route_terrain()
    local cells, n = {}, 0
    for y = 0, QUINTRA_ARENA_H - 1, 8 do
        for x = 0, QUINTRA_ARENA_W - 1, 8 do
            local tile = tile_at_px(x, y)
            local class = route_tile_class[tile]
            if not class then
                -- What can_step and body_on_spike tell apart.
                class = (walkable(tile) and "." or "#")
                    .. (pixel_full_body_obstacle(x, y) and "o" or "-")
                    .. (tile == 31 and "s" or "-")
                route_tile_class[tile] = class
            end
            n = n + 1
            cells[n] = class
        end
    end
    return QUINTRA_ARENA_W .. "x" .. QUINTRA_ARENA_H .. table.concat(cells)
end

-- May the hero step from (x, y) in direction d? One edge of search(1).
function route_edge_ok(x, y, d, fixture)
    if not can_step(x, y, CARD_KEYS[d]) then return false end
    local sx, sy = x + CARD_DX[d], y + CARD_DY[d]
    for probe = 0, FIXTURE_STEP_MARGIN, FIXTURE_STEP_MARGIN do
        if fixture[math.floor((sy + CARD_DY[d] * probe + 12) / 8) * 64
            + math.floor((sx + CARD_DX[d] * probe + 8) / 8)] then return false end
    end
    return not body_on_spike(sx, sy)
end

function route_field_dirs(route_key, start, goal, fixture)
    local stride = QUINTRA_ARENA_W
    local max_x, max_y = QUINTRA_ARENA_W - 16, QUINTRA_ARENA_H - 16
    local terrain, field = route_terrain(), route_fields[route_key]
    if field then
        local same = field.terrain == terrain
        for k in pairs(fixture) do same = same and field.fixture[k] end
        for k in pairs(field.fixture) do same = same and fixture[k] end
        if not same then field = nil end
    end
    if not field then
        if route_field_count >= 8 then route_fields, route_field_count = {}, 0 end
        route_field_count = route_field_count + 1
        field = {terrain=terrain, fixture=fixture, dist={[goal]=0},
            queue={goal}, head=1, tail=1}
        route_fields[route_key] = field
    end
    local dist, queue = field.dist, field.queue
    while not dist[start] and field.head <= field.tail do
        local node = queue[field.head]
        local x, y, far = node % stride, node // stride, dist[node] + 1
        for d = 1, 4 do
            local bx, by = x - CARD_DX[d], y - CARD_DY[d]
            local back = by * stride + bx
            if bx >= 0 and bx <= max_x and by >= 0 and by <= max_y
                and not dist[back] and route_edge_ok(bx, by, d, fixture) then
                dist[back] = far
                field.tail = field.tail + 1
                queue[field.tail] = back
            end
        end
        field.head = field.head + 1
    end
    if not dist[start] then return nil end
    local dirs, node = {}, start
    while node ~= goal do
        local x, y, from = node % stride, node // stride, node
        for d = 1, 4 do
            local nx, ny = x + CARD_DX[d], y + CARD_DY[d]
            if nx >= 0 and nx <= max_x and ny >= 0 and ny <= max_y
                and dist[ny * stride + nx] == dist[node] - 1
                and route_edge_ok(x, y, d, fixture) then
                dirs[node], node = CARD_KEYS[d], ny * stride + nx
                break
            end
        end
        if node == from then return nil end
    end
    return dirs
end

function body_goal_step(px, py, goal_x, goal_y)
    if px == goal_x and py == goal_y then return 0 end
    -- A generated 248px district can begin more than two hundred pixels from
    -- its compact puzzle fixture. Cross that distance on the 31x31 body-tile
    -- graph, then pay for pixel precision only inside the interaction apron.
    -- This preserves exact cairn/rune contact while avoiding a full-field
    -- 60k-position BFS merely to walk in from a distant doorway.
    if (QUINTRA_ARENA_W > 160 or QUINTRA_ARENA_H > 136)
        -- Five-note district phrases can place an unsolved center rune on the
        -- coarse shortest path between two distant notes. The phase switch's
        -- note row likewise needs an exact approach that treats its other
        -- plates as contact hazards; a coarse route can oscillate at a
        -- colonnade forever. Keep the fixture-aware pixel route across the
        -- whole field for both authored roles.
        and not (PUZZLE_KIND ~= 0
            and (emu:read8(PUZZLE_KIND) == 2
                or emu:read8(PUZZLE_KIND) == 3))
        and math.abs(px - goal_x) + math.abs(py - goal_y) > 40 then
        local fallback = math.abs(px - goal_x) >= math.abs(py - goal_y)
            and (px < goal_x and KEY_RIGHT or KEY_LEFT)
            or (py < goal_y and KEY_DOWN or KEY_UP)
        return target_step(px, py, goal_x + 4, goal_y + 8, fallback, 0)
    end
    -- Full-height scenery uses stricter upward/downward collision than the
    -- ordinary feet box. A tile-cell route can therefore oscillate forever
    -- beneath a pillar while trying to reach a rune. Prefer the same
    -- one-pixel physical search used for mandatory Sigils; retain the coarse
    -- fallback only for a malformed/unreachable fixture.
    local exact = exact_body_goal_step(px, py, goal_x, goal_y)
    if exact ~= nil then return exact end
    local sx, sy = math.floor((px + 13) / 8), math.floor((py + 15) / 8)
    local gx, gy = math.floor((goal_x + 13) / 8), math.floor((goal_y + 15) / 8)
    if sx == gx and sy == gy then
        local key = math.abs(px - goal_x) >= math.abs(py - goal_y)
            and (px < goal_x and KEY_RIGHT or KEY_LEFT)
            or (py < goal_y and KEY_DOWN or KEY_UP)
        if can_step(px, py, key) then return key end
        key = (key == KEY_LEFT or key == KEY_RIGHT)
            and (py < goal_y and KEY_DOWN or KEY_UP)
            or (px < goal_x and KEY_RIGHT or KEY_LEFT)
        return can_step(px, py, key) and key or 0
    end
    -- #1316: the tile graph spans the live arena. It was a fixed 20x17, so
    -- in a 248px district a hero past x=152 had no start node at all and
    -- the fallback could only push straight at the goal.
    local cols = math.floor(QUINTRA_ARENA_W / 8)
    local rows = math.floor(QUINTRA_ARENA_H / 8)
    local qx, qy, head, tail = {sx}, {sy}, 1, 1
    local seen, prev, prevkey = {}, {}, {}
    local start = sy * 64 + sx
    local target = gy * 64 + gx
    seen[start] = true
    while head <= tail and not seen[target] do
        local x, y = qx[head], qy[head]
        head = head + 1
        for d = 1, 4 do
            local nx, ny = x + CARD_DX[d], y + CARD_DY[d]
            local nk = ny * 64 + nx
            if nx >= 1 and nx <= cols - 1 and ny >= 1 and ny <= rows - 1
                and not seen[nk] and body_walkable(nx, ny) then
                seen[nk], prev[nk], prevkey[nk] = true, y * 64 + x, d
                tail = tail + 1
                qx[tail], qy[tail] = nx, ny
            end
        end
    end
    if not seen[target] then
        local direct = math.abs(px - goal_x) >= math.abs(py - goal_y)
            and (px < goal_x and KEY_RIGHT or KEY_LEFT)
            or (py < goal_y and KEY_DOWN or KEY_UP)
        return can_step(px, py, direct) and direct or 0
    end
    while prev[target] and prev[target] ~= start do target = prev[target] end
    return aligned_step(prevkey[target], sx, sy, px, py, 0)
end

-- Route the real feet box to the requested wide-field threshold. The 31x31
-- body-tile graph already rejects spikes and full-body scenery, and is the
-- right granularity for a screen edge. Reserve the much costlier pixel graph
-- for cairns, runes, and pickups that truly require an exact interaction
-- point; a blocked edge endpoint once made the observer search ~50k pixels
-- per frame.
function wide_cardinal_route_step(px, py, wanted)
    -- target_step() accepts an entity origin (+4) while its source is the
    -- champion feet center (+13/+15). Supply equivalent pseudo-targets so
    -- the tile route ends at the legal player threshold instead of turning
    -- around four pixels before a wide-room door.
    local goal_x, goal_y = 76, 68
    if wanted == 0 then goal_y = 4
    elseif wanted == 1 then goal_x = QUINTRA_ARENA_W - 12
    elseif wanted == 2 then goal_y = QUINTRA_ARENA_H - 12
    else goal_x = 4 end
    local step = target_step(px, py, goal_x, goal_y, CARD_KEYS[wanted + 1], 0)
    door_spike_crossing = false
    if target_step_reached then return step end
    -- #603: no spike-free lane reaches this door. Ember Depths' room 48 on
    -- the town_continuation seed walls its east half off with a column of
    -- floor spikes; the "closest cell" fallback then led into the Ember
    -- Crucible, onto its reset plate, and back to its entrance for 85k
    -- frames. A player walks over the spikes, so plan across them.
    route_spikes_ok = true
    step = target_step(px, py, goal_x, goal_y, CARD_KEYS[wanted + 1], 0)
    route_spikes_ok = false
    door_spike_crossing = target_step_reached and step ~= nil and step ~= 0
    return step
end

puzzle_policy_room = -1
puzzle_rune_index = 1
puzzle_rune_stepoff = false
-- Phase-switch listener (#608): the phrase heard in the echo, the plate that
-- was flashing last frame, when the last echo note began, how many notes the
-- pilot has played, and the plate its feet were on last frame.
phase_phrase, phase_flash, phase_last_note = {}, 0, -1000
phase_playing, phase_progress, phase_feet = false, 0, 0
phase_provoke, phase_arrive_frame = 1, -1000
push_last_x, push_last_y, push_since = -1, -1, 0
push_vertical_first = false

function xor32(a, b)
    local value, bit = 0, 1
    a, b = a % 4294967296, b % 4294967296
    for _ = 1, 32 do
        local abit, bbit = a % 2, b % 2
        if abit ~= bbit then value = value + bit end
        a, b, bit = math.floor(a / 2), math.floor(b / 2), bit * 2
    end
    return value
end

function puzzle_run_seed(room)
    local seed = emu:read8(RS + 2)
        + emu:read8(RS + 3) * 256
        + emu:read8(RS + 4) * 65536
        + emu:read8(RS + 5) * 16777216
    local biome = emu:read8(RS)
    return xor32(xor32(seed, biome * 65536),
        (room * 0x9E3779B9) % 4294967296)
end

-- Phase switch (#608): a call-and-response row, not the retired XOR panel
-- lattice. On entry (and 40 frames after any wrong press) the room plays its
-- 3-5 note phrase by flashing plates to BGT_NOTE_FLASH, one note every 24
-- frames; presses during that echo are ignored. The hero then walks the
-- plates in that order. A correct press only voices its plate; a wrong one
-- resets progress and replays the echo. The finished phrase paints all four
-- plates lit. The pilot listens to the flashes, plays what it heard, and
-- starts listening again whenever an echo note lands off its own plate.
local PHASE_NOTE_GAP = 30   -- echo notes are 24 frames apart
local PHASE_FLASH_TILE = 121
function phase_plate_under(px, py)
    local tx, ty = math.floor((px + 8) / 8), math.floor((py + 12) / 8)
    for i = 1, 4 do
        if tx == PHASE_PLATE_X[i] and ty == PHASE_PLATE_Y[i] then return i end
    end
    return 0
end

-- Has this room's phase switch earned its dungeon_phase bit? The final
-- note flashes its plate (BGT_NOTE_FLASH) for 8 frames after the solve, so
-- counting lit tiles alone read a solved row as "3 of 4 lit, misheard" and
-- the pilot started pressing plates again (#603).
function phase_switch_solved()
    if (PUZZLE_PHASE_BIT or 0) == 0 or (RS or 0) == 0 then return false end
    local bit = emu:read8(PUZZLE_PHASE_BIT)
    if bit == 0 then return false end
    return math.floor(emu:read8(RS + 28) / bit) % 2 == 1
end

function phase_switch_step(room, px, py, frame)
    if TM == 0 then return nil end
    phase_plates_refresh()
    if phase_switch_solved() then return nil end
    local lit, flash = 0, 0
    for i = 1, 4 do
        local tile = emu:read8(TM + PHASE_PLATE_Y[i] * 20 + PHASE_PLATE_X[i])
        if rune_tile_is_lit(tile) then lit = lit + 1 end
        if tile == PHASE_FLASH_TILE then flash = i end
    end
    if lit == 4 then return nil end
    local feet = phase_plate_under(px, py)
    local arrived = feet ~= 0 and feet ~= phase_feet
    if arrived then phase_arrive_frame = frame end
    phase_feet = feet
    -- A press voices its plate on the frame the feet land. Any other flash
    -- onset is the room's echo.
    local own = flash == feet and frame - phase_arrive_frame <= 3
    if flash ~= 0 and flash ~= phase_flash and not own then
        if phase_playing or frame - phase_last_note > PHASE_NOTE_GAP then
            phase_phrase, phase_playing, phase_progress = {}, false, 0
        end
        phase_phrase[#phase_phrase + 1] = flash
        phase_last_note = frame
    end
    phase_flash = flash
    if not phase_playing and #phase_phrase >= 3
        and frame - phase_last_note > PHASE_NOTE_GAP then
        phase_playing, phase_progress = true, 0
    end
    local plate
    if phase_playing then
        if arrived and feet == phase_phrase[phase_progress + 1] then
            phase_progress = phase_progress + 1
        end
        if phase_progress >= #phase_phrase then
            -- Played it all but the row is not lit: the phrase was misheard.
            -- Press anything; a wrong note replays the echo.
            phase_playing, phase_phrase, phase_progress = false, {}, 0
        else
            plate = phase_phrase[phase_progress + 1]
        end
    end
    if not plate then
        if frame - phase_last_note <= 240 then
            -- Listening (or the echo is about to start): hold still, off
            -- the plates, so no echo note is mistaken for a press.
            if DEBUG and frame % 120 == 0 then
                debug_log(string.format(
                    "BOTPHASE f=%d room=%d mode=listen heard=%d pos=%d,%d",
                    frame, room, #phase_phrase, px, py))
            end
            if feet ~= 0 then
                return PHASE_PLATE_Y[feet] == 7 and KEY_DOWN or KEY_UP
            end
            return 0
        end
        -- Arrived mid-echo or after it: provoke a replay by pressing plates
        -- in turn until one is wrong.
        if arrived and feet == phase_provoke then
            phase_provoke = phase_provoke % 4 + 1
        end
        plate = phase_provoke
    end
    if DEBUG and frame % 120 == 0 then
        debug_log(string.format(
            "BOTPHASE f=%d room=%d mode=%s heard=%d progress=%d plate=%d pos=%d,%d",
            frame, room, phase_playing and "play" or "provoke", #phase_phrase,
            phase_progress, plate, px, py))
    end
    -- Step off a plate before pressing it again (the row latches contact).
    if feet == plate then
        return PHASE_PLATE_Y[plate] == 7 and KEY_DOWN or KEY_UP
    end
    return body_goal_step(px, py,
        PHASE_PLATE_X[plate] * 8 - 8, PHASE_PLATE_Y[plate] * 8 - 12)
end

-- Note crawlers (#316, note_crawler.c) roam an unsolved note-plate room from
-- Stage 3: immortal Bubbles (ai_data[5] tag) that cost a heart on contact,
-- charge along a clear row or column within 96 px, and always move at half
-- the hero's walking speed. They cannot step onto a plate. The puzzle
-- controller walked its plate route straight through them: on stage 9 (two
-- crawlers) a Picsean took ten hits replaying one phrase and died (#927).
-- Because the hero is twice as fast, stepping out of a charge line, or away
-- from a crawler closing in, is enough. Never step onto a plate the puzzle
-- is not already heading for: a wrong note resets the phrase. A cornered
-- standoff must not stall the puzzle: after 90 evasion frames in a
-- 120-frame window the pilot takes the hit and plays its note.
ENEMY_AUX_NOTE_CRAWLER = 0xC5  -- entity.h
-- Contact is two 6x6 boxes overlapping (about 6 px between centres), so a
-- crawler 12 px away and closing is one step from a touch. Reacting at 20 px
-- wedged the pilot against an east wall beside a harmless idle crawler for
-- 37k frames (hold 7).
CRAWLER_NEAR = 12
CRAWLER_CHARGE_REACH = 56      -- how far down a charge line to react
local CRAWL_HEAD_DX = {[0] = 0, 1, 0, -1}
local CRAWL_HEAD_DY = {[0] = -1, 0, 1, 0}
local EVADE_KEYS = {KEY_UP, KEY_DOWN, KEY_LEFT, KEY_RIGHT}

function feet_plate_tile(x, y)
    if TM == 0 then return false end
    local tx, ty = math.floor((x + 8) / 8), math.floor((y + 12) / 8)
    if tx < 0 or tx > 19 or ty < 0 or ty > 16 then return false end
    return rune_tile_is_plate(emu:read8(TM + ty * 20 + tx))
end

-- The most urgent crawler: {dx, dy, charging-at-us} from the hero's centre
-- (the cart's own sight_dir() reference points), or nil when none threatens.
function note_crawler_danger(px, py)
    if EN == 0 then return nil end
    local hx, hy = px + 8, py + 10
    local worst, worst_gap = nil, 65535
    for i = 0, 31 do
        local p = EN + i * 28
        if emu:read8(p) == 2 and emu:read8(p + 1) % 2 == 1
            and emu:read8(p + 17) == ENEMY_KIND_BUBBLE
            and emu:read8(p + 22) == ENEMY_AUX_NOTE_CRAWLER then
            local dx = emu:read8(p + 3) + 3 - hx
            local dy = emu:read8(p + 7) + 3 - hy
            local gap = math.max(math.abs(dx), math.abs(dy))
            local state = emu:read8(p + 15)
            local head = state % 4
            -- Charging toward the hero along its line (the crawler moves by
            -- its heading; the hero is ahead of it on that axis).
            local charging = math.floor(state / 4) % 2 == 1
                and ((CRAWL_HEAD_DX[head] ~= 0 and math.abs(dy) <= 12
                        and -dx * CRAWL_HEAD_DX[head] > 0
                        and math.abs(dx) <= CRAWLER_CHARGE_REACH)
                    or (CRAWL_HEAD_DY[head] ~= 0 and math.abs(dx) <= 12
                        and -dy * CRAWL_HEAD_DY[head] > 0
                        and math.abs(dy) <= CRAWLER_CHARGE_REACH))
            -- Closing: its heading points at the hero on either axis.
            local closing = (CRAWL_HEAD_DX[head] ~= 0
                    and -dx * CRAWL_HEAD_DX[head] > 0)
                or (CRAWL_HEAD_DY[head] ~= 0 and -dy * CRAWL_HEAD_DY[head] > 0)
            if (charging or (closing and gap <= CRAWLER_NEAR))
                and gap < worst_gap then
                worst, worst_gap = {dx=dx, dy=dy, charging=charging}, gap
            end
        end
    end
    return worst
end

-- Replace the puzzle's step with an escape when a crawler threatens.
crawler_evade_window, crawler_evade_frames = -1, 0
crawler_evade_rest_until = -1
function note_crawler_evade(px, py, keys, frame)
    if frame < crawler_evade_rest_until then return keys end
    local c = note_crawler_danger(px, py)
    if not c then return keys end
    if frame - crawler_evade_window >= 120 then
        crawler_evade_window, crawler_evade_frames = frame, 0
    end
    crawler_evade_frames = crawler_evade_frames + 1
    if crawler_evade_frames >= 90 then
        crawler_evade_rest_until = frame + 120
        if DEBUG then
            debug_log(string.format(
                "BOTCRAWL f=%d pos=%d,%d standoff: play through for 120 frames",
                frame, px, py))
        end
        return keys
    end
    local planned = keys % 256 - keys % 16
    local best, best_score = nil, -65535
    for _, key in ipairs(EVADE_KEYS) do
        if can_step(px, py, key) then
            local nx, ny = px, py
            if key == KEY_RIGHT then nx = nx + 1
            elseif key == KEY_LEFT then nx = nx - 1
            elseif key == KEY_DOWN then ny = ny + 1
            else ny = ny - 1 end
            -- Crawler offset after the step (it is half as fast; ignore it).
            local dx, dy = c.dx - (nx - px), c.dy - (ny - py)
            local score = math.max(math.abs(dx), math.abs(dy)) * 4
            -- Leaving its row/column ends (or prevents) a charge.
            if math.abs(dx) > 12 and math.abs(dy) > 12 then
                score = score + 32
            elseif math.abs(dx) > math.abs(c.dx) or math.abs(dy) > math.abs(c.dy) then
                score = score + 8
            end
            if key == planned then score = score + 2 end
            if feet_plate_tile(nx, ny) and not feet_plate_tile(px, py)
                and key ~= planned then
                score = score - 1000
            end
            if score > best_score then best, best_score = key, score end
        end
    end
    if not best or best_score < -500 then return keys end
    if DEBUG and frame % 30 == 0 then
        debug_log(string.format(
            "BOTCRAWL f=%d pos=%d,%d crawler=%+d,%+d charge=%d key=%02x",
            frame, px, py, c.dx, c.dy, c.charging and 1 or 0, best))
    end
    return best
end

-- #2065: push_seal.c's route shapes, read once: {len, ways...} per row, the
-- ways packed two bits each (0 right, 1 left, 2 down, 3 up), first lowest.
push_seal_shapes = nil
function push_seal_shape(row)
    if not push_seal_shapes then
        push_seal_shapes = {}
        local f = PUSH_SEAL_C ~= "" and io.open(PUSH_SEAL_C, "r")
        if f then
            local text = f:read("*a")
            f:close()
            local body = text:match("PUSH_SEAL_SHAPES_BEGIN(.-)PUSH_SEAL_SHAPES_END") or ""
            for line in body:gmatch("[^\n]+") do
                local code = line:gsub("//.*", "")
                if code:find("{") then
                    local ways = {}
                    for t in code:gmatch("0x%x+") do ways[#ways + 1] = tonumber(t) end
                    push_seal_shapes[#push_seal_shapes + 1] =
                        { n = tonumber(code:match("{%s*(%d+)")), ways = ways }
                end
            end
        end
    end
    return push_seal_shapes[row + 1]
end

-- #2065: the key for the crate's next shove along the room's route, from the
-- cart's route bytes: the next way when the crate stands where the notes
-- played so far put it, else the way back toward that tile. Plain
-- arithmetic, no bit operators, so any Lua reads it.
function push_seal_route_key(bx, by)
    if PUSH_ROUTE == 0 then return nil end
    local shape = emu:read8(PUSH_ROUTE + 2)
    local sh = push_seal_shape(shape % 16)
    if not sh or not sh.n then return nil end
    local mirror_x = math.floor(shape / 64) % 2 == 1
    local mirror_y = math.floor(shape / 128) % 2 == 1
    local notes = emu:read8(PUSH_ROUTE + 4)
    local function way(k)
        local w = math.floor(sh.ways[math.floor(k / 4) + 1] / 4 ^ (k % 4)) % 4
        if (w < 2 and mirror_x) or (w >= 2 and mirror_y) then
            w = w + ((w % 2 == 0) and 1 or -1)
        end
        return w
    end
    local tx, ty = emu:read8(PUSH_ROUTE), emu:read8(PUSH_ROUTE + 1)
    for k = 0, notes - 1 do
        local w = way(k)
        if w == 0 then tx = tx + 1 elseif w == 1 then tx = tx - 1
        elseif w == 2 then ty = ty + 1 else ty = ty - 1 end
    end
    local w
    if bx == tx and by == ty then
        if notes >= sh.n then return nil end
        w = way(notes)
    elseif bx ~= tx then
        w = tx > bx and 0 or 1
    else
        w = ty > by and 2 or 3
    end
    return ({ KEY_RIGHT, KEY_LEFT, KEY_DOWN, KEY_UP })[w + 1]
end

-- Solve every authored non-combat room from its visible fixture. The policy
-- has no puzzle-state shortcut: it walks to the cairn and pushes it, follows
-- the seed-stable stage-length rune order one tile at a time, and touches the phase
-- switch before advancing. Reading KIND/LOCKED merely distinguishes an
-- intentional puzzle from an empty cleared room.
function puzzle_controller_step(room, px, py, frame)
    if PUZZLE_KIND == 0 then return nil end
    local kind = emu:read8(PUZZLE_KIND)
    local locked = PUZZLE_LOCKED ~= 0 and emu:read8(PUZZLE_LOCKED) or 0
    if kind == 0 then return nil end
    if room ~= puzzle_policy_room then
        puzzle_policy_room = room
        puzzle_rune_index = 1
        puzzle_rune_stepoff = false
        -- Listen from entry: the echo starts 20 frames after the room is
        -- prepared.
        phase_phrase, phase_flash, phase_last_note = {}, 0, frame
        phase_playing, phase_progress, phase_feet = false, 0, 0
        phase_provoke, phase_arrive_frame = 1, -1000
        push_last_x, push_last_y, push_since = -1, -1, frame
        push_vertical_first = false
    end
    if kind == 1 and locked ~= 0 then
        local bx, by = -1, -1
        for y = 1, 15 do
            for x = 1, 18 do
                if emu:read8(TM + y * 20 + x) == 25 then
                    bx, by = x, y
                    break
                end
            end
            if bx >= 0 then break end
        end
        if bx < 0 then return 0 end
        -- The 2x2 cairn's west face begins at bx*8. The hero's collision
        -- body extends through x+13 and the push probe sits at x+14, so the
        -- actual flush position is bx*8-14. Stopping two pixels earlier made
        -- the policy alternate right/left around its navigation waypoint
        -- instead of maintaining the ten consecutive contact frames.
        local goal_x, goal_y = bx * 8 - 14, by * 8 - 8
        local push_key = KEY_RIGHT
        -- Push Seal (#2065): the crate follows the room's long route (see
        -- push_seal_route_key). Ten frames of flush contact on one axis slide
        -- it one tile (room.c); stand at the face opposite the shove.
        local sx = SOCKET_X ~= 0 and emu:read8(SOCKET_X) or 255
        local sy = SOCKET_Y ~= 0 and emu:read8(SOCKET_Y) or 255
        local want = push_seal_route_key(bx, by)
        if want == KEY_RIGHT then
            goal_x, goal_y, push_key = bx * 8 - 14, by * 8 - 8, KEY_RIGHT
        elseif want == KEY_LEFT then
            goal_x, goal_y, push_key = bx * 8 + 14, by * 8 - 8, KEY_LEFT
        elseif want == KEY_DOWN then
            goal_x, goal_y, push_key = bx * 8, by * 8 - 16, KEY_DOWN
        elseif want == KEY_UP then
            goal_x, goal_y, push_key = bx * 8, by * 8 + 16, KEY_UP
        end
        if DEBUG and frame % 120 == 0 then
            debug_log(string.format(
                "BOTPUSH f=%d room=%d locked=%d block=%d,%d socket=%d,%d pos=%d:%02X,%d:%02X goal=%d,%d key=%d",
                frame, room, locked, bx, by, sx, sy, px, emu:read8(PL + 10),
                py, emu:read8(PL + 12), goal_x, goal_y, push_key))
        end
        if math.abs(px - goal_x) <= 1 and math.abs(py - goal_y) <= 1 then
            return push_key
        end
        return body_goal_step(px, py, goal_x, goal_y)
    elseif kind == 2 and locked ~= 0 then
        local seed = puzzle_run_seed(room)
        local rune_count, rune_x, rune_y = puzzle_rune_layout()
        if not rune_count then return nil end
        local order
        if rune_count == 3 then
            local orders = {
                {0, 1, 2}, {0, 2, 1}, {1, 0, 2},
                {1, 2, 0}, {2, 0, 1}, {2, 1, 0}
            }
            order = orders[(math.floor(seed / 256) % 6) + 1]
        else
            order = {}
            local at = (seed % 256) % rune_count
            local step = rune_count == 4
                and (math.floor(seed / 256) % 2 == 1 and 3 or 1)
                or (1 + (math.floor(seed / 256) % 4))
            for i = 1, rune_count do
                order[i] = at
                at = (at + step) % rune_count
            end
        end
        -- A wrong or high-speed contact visibly resets every rune to its idle
        -- note tile. Keep the controller's objective synchronized with that public
        -- feedback instead of retaining a stale third-rune index forever.
        -- Conversely, a crystal-colored floor tile proves that the expected
        -- prefix was accepted even if the pilot crossed it between samples.
        local visible_progress = 0
        for step_index = 1, rune_count do
            local visible_rune = order[step_index] + 1
            if not rune_plate_is_lit(visible_rune,
                rune_x[visible_rune], rune_y[visible_rune]) then break end
            visible_progress = step_index
        end
        local visible_next = math.min(rune_count, visible_progress + 1)
        if puzzle_rune_index ~= visible_next then
            puzzle_rune_index = visible_next
            puzzle_rune_stepoff = false
        end
        local rune = order[puzzle_rune_index] + 1
        local tx, ty = rune_x[rune], rune_y[rune]
        -- Aim the feet ((px+8)>>3, (py+12)>>3) at the plate's centre. The
        -- old goal put them on its west/top edge, so the 1-2 px settle
        -- wobble stepped on and off the plate every few frames; each entry
        -- re-voiced it and restarted the 8-frame flash (tile 121), the plate
        -- never read lit, and a Wolfkin seed sat there 30,000 frames (#603).
        local goal_x = (puzzle_rune_stepoff and tx + 1 or tx) * 8 - 4
        local goal_y = ty * 8 - 8
        if DEBUG and frame % 120 == 0 then
            debug_log(string.format(
                "BOTRUNE f=%d room=%d index=%d step=%d rune=%d tile=%d pos=%d,%d goal=%d,%d",
                frame, room, puzzle_rune_index, puzzle_rune_stepoff and 1 or 0,
                rune, emu:read8(TM + ty * 20 + tx), px, py, goal_x, goal_y))
        end
        if not puzzle_rune_stepoff and rune_plate_is_lit(rune, tx, ty) then
            puzzle_rune_stepoff = true
            goal_x = (tx + 1) * 8 - 4
        elseif puzzle_rune_stepoff
            and (math.floor((px + 8) / 8) ~= tx
                or math.floor((py + 12) / 8) ~= ty) then
            puzzle_rune_index = math.min(rune_count, puzzle_rune_index + 1)
            puzzle_rune_stepoff = false
            rune = order[puzzle_rune_index] + 1
            tx, ty = rune_x[rune], rune_y[rune]
            goal_x, goal_y = tx * 8 - 4, ty * 8 - 8
        end
        return body_goal_step(px, py, goal_x, goal_y)
    elseif kind == 3 then
        return phase_switch_step(room, px, py, frame)
    elseif kind == 5 and locked ~= 0 then
        return sun_lattice_step(room, px, py, frame)
    elseif kind == 6 and locked ~= 0 then
        return prism_toggle_step(room, px, py, frame)
    end
    return nil
end

-- Sun Lattice (kind 5, #185; Trial and Waystone rooms from Stage 3). Before
-- this the pilot had no controller for it and stood in the goal room for the
-- rest of the run (#603, Wolfkin's Toxic Mire trial). Every rotatable Helio
-- Vane has a 5x5 dry apron, so each one can be struck from a cardinal side.
-- One strike turns a vane 45 degrees. The pilot reads the cart's solved
-- angle for each vane, picks the nearest vane that differs, and strikes it
-- until it matches. Solving the optics itself is a test concern
-- (scripts/sun_lattice_harness.py); this contract is about routing past
-- the room.
--
-- A vane is a pillar, so the enemy lane test (which scans through the
-- target's centre) never passes. The strike cell puts the shot origin
-- (hero + 6, + 6, as projectile_lane_clear assumes) on the vane's row or
-- column 14, 20 or 26 px out, with dry floor up to the vane. A tile-coarse
-- approach worked for Wolfkin's claw but never lined up Sauran's Tail
-- Spike. At the cell the pilot taps the facing direction, then pulses A
-- alone: A held with a direction walks the hero off the cell instead.
local SLK_VANE = 2
local SL_STRIKE_DIST = {14, 20, 26}
sl_strike_cells = {}
-- A cell whose strikes never turn the vane (a class's shot origin or reach
-- does not fit it) is dropped after SL_MISS_LIMIT strikes; the next
-- candidate is tried. When every candidate has failed, the list resets.
local SL_MISS_LIMIT = 6
sl_bad_cells, sl_miss = {}, {key=nil, ang=nil, n=0}

function sun_lattice_lane_ok(gx, gy, vx, vy, face)
    local sx, sy = gx + 6, gy + 6
    if face == KEY_RIGHT or face == KEY_LEFT then
        local lo = face == KEY_RIGHT and sx or vx * 8 + 8
        local hi = face == KEY_RIGHT and vx * 8 - 1 or sx
        for x = lo, hi do
            if not walkable(tile_at_px(x, sy)) then return false end
        end
    else
        local lo = face == KEY_DOWN and sy or vy * 8 + 8
        local hi = face == KEY_DOWN and vy * 8 - 1 or sy
        for y = lo, hi do
            if not walkable(tile_at_px(sx, y)) then return false end
        end
    end
    return true
end

function sun_lattice_strike_cell(room, px, py, vi, vx, vy)
    local key = room * 32 + vi
    local cached = sl_strike_cells[key]
    if cached and cached.vx == vx and cached.vy == vy then return cached end
    local cx, cy = vx * 8 - 2, vy * 8 - 2
    local max_x, max_y = QUINTRA_ARENA_W - 14, QUINTRA_ARENA_H - 16
    for _, d in ipairs(SL_STRIKE_DIST) do
        local ring = {
            {cx - d, cy, KEY_RIGHT}, {cx + d, cy, KEY_LEFT},
            {cx, cy - d, KEY_DOWN}, {cx, cy + d, KEY_UP},
        }
        table.sort(ring, function(a, b)
            return math.abs(a[1] - px) + math.abs(a[2] - py)
                < math.abs(b[1] - px) + math.abs(b[2] - py)
        end)
        for _, c in ipairs(ring) do
            local gx, gy, face = c[1], c[2], c[3]
            local bad = sl_bad_cells[key]
            if gx >= 0 and gy >= 0 and gx <= max_x and gy <= max_y
                and not (bad and bad[gx * 256 + gy])
                and sun_lattice_lane_ok(gx, gy, vx, vy, face)
                and ((px == gx and py == gy)
                    or exact_body_goal_step(px, py, gx, gy) ~= nil) then
                local cell = {x=gx, y=gy, face=face, vx=vx, vy=vy}
                sl_strike_cells[key] = cell
                return cell
            end
        end
    end
    return nil
end

sl_try_vane, sl_try_ang, sl_try_since = -1, -1, 0

-- A crystal can stand across the first beam (one lattice in four from Stage
-- 6). It blocks the light until a strike shatters it, and turning every vane
-- does not open the room: Picsean stood in stage 9 room 192 for 24,000
-- frames with all four vanes right (#1802). It is one more fixture to
-- strike, in slot 31 of the vane tables. Returns its cell while it stands.
SL_CRYSTAL_SLOT = 31
function sun_lattice_crystal()
    if SL_CRYSTAL_X == 0 or SL_CRYSTAL_Y == 0 then return nil end
    local cx, cy = emu:read8(SL_CRYSTAL_X), emu:read8(SL_CRYSTAL_Y)
    if cx >= 20 or cy >= 17 or emu:read8(TM + cy * 20 + cx) ~= 22 then
        return nil
    end
    return cx, cy
end

function sun_lattice_step(room, px, py, frame)
    if SL_N == 0 or SL_X == 0 or SL_Y == 0 or SL_KIND == 0
        or SL_ANG == 0 or SL_SOLVED == 0 then return nil end
    local n = emu:read8(SL_N)
    local sx, sy = math.floor((px + 13) / 8), math.floor((py + 15) / 8)
    local pick, pick_d = nil, 0x7FFF
    for i = 0, math.min(n, 20) - 1 do
        if emu:read8(SL_KIND + i) == SLK_VANE
            and emu:read8(SL_ANG + i) ~= emu:read8(SL_SOLVED + i) then
            local d = math.abs(emu:read8(SL_X + i) - sx)
                + math.abs(emu:read8(SL_Y + i) - sy)
            if d < pick_d then pick, pick_d = i, d end
        end
    end
    local crystal_x, crystal_y = sun_lattice_crystal()
    if crystal_x and math.abs(crystal_x - sx) + math.abs(crystal_y - sy)
        < pick_d then pick = SL_CRYSTAL_SLOT end
    -- Every vane matches: the Obelisks need 12 lit frames. Stand still so a
    -- stray shot cannot turn a vane back.
    if not pick then return 0 end
    local vx, vy, pick_ang = crystal_x, crystal_y, 0
    if pick ~= SL_CRYSTAL_SLOT then
        vx, vy = emu:read8(SL_X + pick), emu:read8(SL_Y + pick)
        pick_ang = emu:read8(SL_ANG + pick)
    end
    local cell = sun_lattice_strike_cell(room, px, py, pick, vx, vy)
    if DEBUG and frame % 120 == 0 then
        debug_log(string.format(
            "BOTLATTICE f=%d room=%d pos=%d,%d vane=%d at=%d,%d ang=%d want=%d cell=%s",
            frame, room, px, py, pick, vx, vy, pick_ang,
            pick == SL_CRYSTAL_SLOT and 0 or emu:read8(SL_SOLVED + pick), cell
                and string.format("%d,%d face=%02X", cell.x, cell.y, cell.face)
                or "none"))
    end
    if not cell then
        -- No cardinal cell with a clear line (should not happen: every vane
        -- has an apron). Fall back to the tile-coarse approach.
        local ex, ey = vx * 8 - 4, vy * 8 - 4
        local aim = math.abs(ex - px) > math.abs(ey - py)
            and (ex > px and KEY_RIGHT or KEY_LEFT)
            or (ey > py and KEY_DOWN or KEY_UP)
        local step = target_step(px, py, ex, ey, aim, 1)
        return (frame % 16 < 4) and (KEY_A + step) or step
    end
    -- 3 px of slack: the facing tap itself moves the hero a pixel, and a
    -- 1 px test routed it straight back, turning it away before A fired.
    if math.abs(px - cell.x) <= 3 and math.abs(py - cell.y) <= 3 then
        -- Only Wolfkin's sword turns a vane in melee (sword_touch_tiles);
        -- the claws have no tile strike, so a claw Wolfkin pressed A at a
        -- vane for 13,000 frames (#603, Bloodmoon trial). If A has not
        -- turned this vane in 3 s, tap B instead: the attack spell is a
        -- projectile, and projectile.c strikes vanes. A tap is a press
        -- shorter than MAGIC_HOLD_FRAMES (24); B casts on release.
        local ang = pick_ang
        if sl_try_vane ~= pick or sl_try_ang ~= ang then
            sl_try_vane, sl_try_ang, sl_try_since = pick, ang, frame
        end
        local strike = (frame - sl_try_since > 180) and KEY_B or KEY_A
        local phase = frame % 16
        if phase == 0 then
            local key = room * 32 + pick
            if sl_miss.key ~= key or sl_miss.ang ~= ang then
                sl_miss.key, sl_miss.ang, sl_miss.n = key, ang, 0
            else
                sl_miss.n = sl_miss.n + 1
                if sl_miss.n >= SL_MISS_LIMIT then
                    local bad = sl_bad_cells[key] or {}
                    bad[cell.x * 256 + cell.y] = true
                    sl_bad_cells[key] = bad
                    sl_strike_cells[key] = nil
                    sl_miss.n = 0
                    if not sun_lattice_strike_cell(room, px, py, pick, vx, vy) then
                        sl_bad_cells[key] = nil
                    end
                    if DEBUG then
                        debug_log(string.format("BOTLATTICEMISS f=%d room=%d vane=%d cell=%d,%d",
                            frame, room, pick, cell.x, cell.y))
                    end
                    return 0
                end
            end
            return cell.face
        end
        -- Wolfkin's A alone is a 360-degree spin (wolfkin_sword_try_fire)
        -- that also turns a neighbouring vane; A with the facing held is a
        -- stab along that line only. One frame of it, then re-centre.
        -- (Sword only: the claws have no tile strike, and the B fallback
        -- above takes over for them after 3 s.)
        if phase >= 4 and phase < 8 then
            if strike == KEY_A and CLASS == 0 then
                return phase == 4 and (KEY_A + cell.face) or 0
            end
            return strike
        end
        -- Re-centre after the strike (#777): each facing tap drifts the hero
        -- a pixel, and inside the 3 px slack it settled where the strike no
        -- longer reached the vane (stage 4 room 78 stall, 18k frames).
        if phase >= 10 and (px ~= cell.x or py ~= cell.y) then
            return exact_body_goal_step(px, py, cell.x, cell.y) or 0
        end
        return 0
    end
    local step = body_goal_step(px, py, cell.x, cell.y)
    return step or 0
end

-- Prism Toggle (kind 6, #203, #1728). Every switch flips its own set of
-- gates, and standing on the gold seal opens the chamber. Before this the pilot had no controller for it: in a trial room
-- it chased the penned inmate (a Rope held on its stand inside the goal
-- pocket) for the whole run. This is a port of the cart-side proof in
-- tools/crates/quintra-procgen/src/prism_toggle.rs: a 2x2-tile body, a 0-1
-- BFS over (body tile, gates raised), and a flip from any cell whose
-- orthogonal neighbour is a switch, unless it would raise a gate under the
-- hero (the cart refuses that strike). The class grid is read from WRAM like the
-- tilemap; the strike itself is an ordinary facing + A input.
PRISM_X0, PRISM_Y0, PRISM_W, PRISM_H = 3, 4, 12, 11
prism_grid_room, prism_grid, prism_raised_seen = nil, nil, 0
prism_strike_until = -1
prism_plan_cache = {}
prism_shot_offset = {h = 2, v = 2}
prism_strike_cell, prism_strike_since = nil, 0
prism_route_active = false
prism_commit = nil
prism_flips = {0, 0, 0}    -- gates (bitmask) each switch flips

function prism_xor(a, b)
    local out, bit = 0, 1
    while a > 0 or b > 0 do
        if a % 2 ~= b % 2 then out = out + bit end
        a, b, bit = math.floor(a / 2), math.floor(b / 2), bit * 2
    end
    return out
end

-- prism_class sits in switchable WRAM (0xD000+); #512's OAM guard can leave
-- SVBK on bank 2 at a frame boundary, where these bytes read as bank 2.
function prism_wram_readable()
    return emu:read8(0xFF70) % 8 ~= 2
end

-- The cart publishes the puzzle kind before prism_prepare has cleared the
-- 31x31 court and laid the chamber, which takes more than a frame. A grid
-- cached in between is the old terrain, and every plan on it was nil for the
-- whole visit. The chamber's solid top row goes down first and its solid
-- bottom row last.
function prism_chamber_ready()
    for x = PRISM_X0, PRISM_X0 + 2 * PRISM_W - 1 do
        for _, y in ipairs({PRISM_Y0, PRISM_Y0 + 2 * PRISM_H - 1}) do
            if walkable(tile_at_px_read(x * 8, y * 8)) then return false end
        end
    end
    return true
end

function prism_build_grid(room)
    if prism_grid_room == room and prism_grid then return prism_grid end
    if PRISM_CLASS_ADDR == 0 or TM == 0 or not prism_wram_readable()
        or not prism_chamber_ready() then
        return nil
    end
    local grid = {}
    for y = 0, 30 do
        for x = 0, 30 do
            local cell
            local cx, cy = math.floor((x - PRISM_X0)/2), math.floor((y - PRISM_Y0)/2)
            local cls = 0
            if cx >= 0 and cx < PRISM_W and cy >= 0 and cy < PRISM_H then
                cls = emu:read8(PRISM_CLASS_ADDR + cy * PRISM_W + cx)
            end
            -- PRISM_KIND in bits 0-1, the gate or switch number in 2-4.
            local kind, index = cls % 4, math.floor(cls / 4) % 8
            if kind == 1 then cell = index     -- a gate, by number
            elseif kind == 2 then cell = "o" .. index
            elseif kind == 3 then cell = "g"
            else
                cell = walkable(tile_at_px_read(x * 8, y * 8)) and "f" or "w"
            end
            grid[y * 31 + x] = cell
        end
    end
    if PRISM_FLIPS_ADDR ~= 0 then
        for i = 1, 3 do prism_flips[i] = emu:read8(PRISM_FLIPS_ADDR + i - 1) end
    end
    prism_grid_room, prism_grid = room, grid
    prism_plan_cache = {}
    prism_failed, prism_strike_cell = {}, nil
    return grid
end

function prism_walk(grid, x, y, c)
    if x < 0 or y < 0 or x > 30 or y > 30 then return false end
    local cell = grid[y * 31 + x]
    if cell == "f" or cell == "g" then return true end
    if type(cell) == "number" then return math.floor(c / 2 ^ cell) % 2 == 0 end
    return false
end

function prism_body_ok(grid, x, y, c)
    return prism_walk(grid, x, y, c) and prism_walk(grid, x + 1, y, c)
        and prism_walk(grid, x, y + 1, c) and prism_walk(grid, x + 1, y + 1, c)
end

-- The switch beside a body cell (switch sw, or any): the key that faces it,
-- the orb tile and the switch number, or nil. These are the Rust proof's
-- eight probes (either row/column beside the 2x2 body). A strike only tests one sample point, and each kit spawns
-- its shot at a different offset (Picsean's bubble at +2/+2, Wolfkin's
-- claw at -8/+4 facing left), so prism_toggle_step learns that offset and
-- lines the sample up with the orb. A face that has produced no flip for
-- five seconds is dropped from planning for the rest of the visit.
prism_failed = {}
function prism_adjacent_orb(grid, x, y, c, sw)
    local probes = {
        {x - 1, y, KEY_LEFT}, {x - 1, y + 1, KEY_LEFT},
        {x + 2, y, KEY_RIGHT}, {x + 2, y + 1, KEY_RIGHT},
        {x, y - 1, KEY_UP}, {x + 1, y - 1, KEY_UP},
        {x, y + 2, KEY_DOWN}, {x + 1, y + 2, KEY_DOWN},
    }
    for _, p in ipairs(probes) do
        local cell = p[1] >= 0 and p[2] >= 0 and p[1] <= 30 and p[2] <= 30
            and grid[p[2] * 31 + p[1]]
        local n = type(cell) == "string" and string.match(cell, "^o(%d)$")
        if n and (sw == nil or tonumber(n) == sw)
            and not prism_failed[string.format("%d,%d,%d,%d,%d",
                x, y, c or 0, p[1], p[2])] then
            return p[3], p[1], p[2], tonumber(n)
        end
    end
    return nil
end

-- Dijkstra from the body cell: a strike costs 1000, a step costs 1, so the
-- plan uses the fewest flips and then the shortest walk. (Zero-cost steps
-- made equal-flip routes tie, and neighbouring cells pointed at each other.)
-- Returns the first action toward the nearest goal state: "move" to a
-- neighbouring body cell or "strike" from the current one (and which switch);
-- nil if unsolvable. Every state on the way is cached with its own first
-- action, so a walk is searched once and not at every cell of it.
function prism_plan(grid, sx, sy, c0)
    local function key(x, y, c) return (y * 31 + x) * 32 + c end
    local ck = key(sx, sy, c0)
    local hit = prism_plan_cache[ck]
    if hit then return hit[1], hit[2], hit[3], hit[4] end
    local dist, parent = {}, {}
    local heap = {}
    local function push(d, x, y, c)
        local h = #heap + 1
        heap[h] = {d, x, y, c}
        while h > 1 do
            local up = math.floor(h / 2)
            if heap[up][1] <= heap[h][1] then break end
            heap[up], heap[h] = heap[h], heap[up]
            h = up
        end
    end
    local function pop()
        local top = heap[1]
        local last = heap[#heap]
        heap[#heap] = nil
        if #heap > 0 then
            heap[1] = last
            local h = 1
            while true do
                local l, r, m = h * 2, h * 2 + 1, h
                if heap[l] and heap[l][1] < heap[m][1] then m = l end
                if heap[r] and heap[r][1] < heap[m][1] then m = r end
                if m == h then break end
                heap[m], heap[h] = heap[h], heap[m]
                h = m
            end
        end
        return top
    end
    local start = key(sx, sy, c0)
    dist[start] = 0
    push(0, sx, sy, c0)
    local goal = nil
    while #heap > 0 do
        local n = pop()
        local d, x, y, c = n[1], n[2], n[3], n[4]
        local k = key(x, y, c)
        if d == dist[k] then
            -- The cart's goal test is the feet point (x+8, y+12): tile (x+1, y+1).
            if grid[(y + 1) * 31 + x + 1] == "g" then goal = k; break end
            for dir = 1, 4 do
                local nx, ny = x + CARD_DX[dir], y + CARD_DY[dir]
                if prism_body_ok(grid, nx, ny, c) then
                    local nk = key(nx, ny, c)
                    if dist[nk] == nil or dist[nk] > d + 1 then
                        dist[nk], parent[nk] = d + 1, {k, "move", nx, ny}
                        push(d + 1, nx, ny, c)
                    end
                end
            end
            for sw = 0, prism_adjacent_orb(grid, x, y, c) and 2 or -1 do
                if prism_adjacent_orb(grid, x, y, c, sw) then
                    local n = prism_xor(c, prism_flips[sw + 1])
                    local nk = key(x, y, n)
                    if n ~= c and prism_body_ok(grid, x, y, n)
                        and (dist[nk] == nil or dist[nk] > d + 1000) then
                        dist[nk], parent[nk] = d + 1000, {k, "strike", x, y, sw}
                        push(d + 1000, x, y, n)
                    end
                end
            end
        end
    end
    local node = goal
    while node and parent[node] do
        local step = parent[node]
        prism_plan_cache[step[1]] = {step[2], step[3], step[4], step[5]}
        node = step[1]
    end
    if not prism_plan_cache[ck] then prism_plan_cache[ck] = {} end
    local result = prism_plan_cache[ck]
    return result[1], result[2], result[3], result[4]
end

function prism_toggle_step(room, px, py, frame)
    prism_route_active = true
    local grid = prism_build_grid(room)
    if not grid then return nil end
    if PRISM_RAISED_ADDR ~= 0 and prism_wram_readable() then
        prism_raised_seen = emu:read8(PRISM_RAISED_ADDR) % 32
    end
    local c = prism_raised_seen
    -- Snap to the body cell the hero occupies (pixel (8x, 8y) is cell x,y).
    local sx, sy = math.floor((px + 4) / 8), math.floor((py + 4) / 8)
    if not prism_body_ok(grid, sx, sy, c) then
        local best, bestd = nil, 99
        for oy = -1, 1 do
            for ox = -1, 1 do
                if prism_body_ok(grid, sx + ox, sy + oy, c)
                    and math.abs(ox) + math.abs(oy) < bestd then
                    best, bestd = {sx + ox, sy + oy}, math.abs(ox) + math.abs(oy)
                end
            end
        end
        if not best then
            -- Outside the compact 20x17 chamber model (a tall or wide
            -- court's streamed terrain). A straight step toward (8,8)
            -- pushed into a wall forever (#603 sauran_edge world, room 9).
            -- Path back with the exact pixel search to the nearest open
            -- ring cells, trying the closest few that are reachable.
            local cands = {}
            for gy = 0, 30 do
                for gx = 0, 30 do
                    if prism_body_ok(grid, gx, gy, c) then
                        cands[#cands + 1] = {gx, gy,
                            math.abs(gx * 8 - px) + math.abs(gy * 8 - py)}
                    end
                end
            end
            table.sort(cands, function(a, b) return a[3] < b[3] end)
            if DEBUG and frame % 120 == 0 then
                debug_log(string.format(
                    "BOTPRISM f=%d room=%d pos=%d,%d off-grid cands=%d",
                    frame, room, px, py, #cands))
            end
            -- #1390: walk back in only toward a cell the model has work
            -- from (a strike or move plan, or a goal cell). A cell whose
            -- plan is empty yields at once on arrival, so pulling the hero
            -- there made the off-grid step and the combat chase take turns,
            -- UP then DOWN across the model's edge, for 8,900 frames while a
            -- Bomber walked the court (vespine-mirror hold 11, room 83).
            local useful = false
            for i = 1, math.min(6, #cands) do
                local gx, gy = cands[i][1], cands[i][2]
                if prism_plan(grid, gx, gy, c)
                    or grid[(gy + 1) * 31 + gx + 1] == "g" then
                    useful = true
                    local key = exact_body_goal_step(px, py, gx * 8, gy * 8)
                    if key ~= nil and key ~= 0 then return key end
                end
            end
            if not useful then return nil end
            return body_goal_step(px, py, 8, 8)
        end
        sx, sy = best[1], best[2]
    end
    local action, tx, ty, sw = prism_plan(grid, sx, sy, c)
    -- A strike's sample alignment can put the hero a few pixels into the
    -- neighbouring snapped cell, whose plan then walks back. Hold the chosen
    -- strike until the gates flip or the face is given up.
    if prism_commit and prism_commit.room == room and prism_commit.c == c then
        action, tx, ty = "strike", prism_commit.x, prism_commit.y
        sw = prism_commit.sw
    else
        prism_commit = nil
    end
    if DEBUG and frame % 120 == 0 then
        debug_log(string.format(
            "BOTPRISM f=%d room=%d pos=%d,%d cell=%d,%d raised=%d plan=%s %s,%s",
            frame, room, px, py, sx, sy, c, tostring(action),
            tostring(tx), tostring(ty)))
    end
    if not action then
        -- Already on a goal cell in the model: the cart tests the feet tile
        -- (px+8, py+12) >> 3, so settle on the exact cell pixel to trip it.
        if grid[(sy + 1) * 31 + sx + 1] == "g" then
            if px == sx * 8 and py == sy * 8 then return 0 end
            return body_goal_step(px, py, sx * 8, sy * 8)
        end
        return nil
    end
    if action == "move" then
        return body_goal_step(px, py, tx * 8, ty * 8)
    end
    -- Strike: settle exactly on the cell, face the orb, then fire. Hold A
    -- for a few frames and release so every kit registers a fresh press.
    local face, ox, oy = prism_adjacent_orb(grid, tx, ty, c, sw)
    if not face then prism_commit = nil; return nil end
    prism_commit = {room = room, c = c, x = tx, y = ty, sw = sw}
    local horiz = face == KEY_LEFT or face == KEY_RIGHT
    -- Learn this kit's shot origin: the perpendicular offset of a fresh
    -- player projectile from the hero, as the cart reports it.
    local axis = horiz and "h" or "v"
    if frame < prism_strike_until + 4 and EN ~= 0 then
        for i = 0, 31 do
            local q = EN + i * 28
            -- Learn only from a shot moving straight along the firing
            -- axis: Sauran's Tail Spike fan (#799) adds two diagonal spikes,
            -- and their offset misaligned every strike after it (#603).
            local svx, svy = emu:read8(q + 10), emu:read8(q + 11)
            local straight = horiz and svy == 0 and svx ~= 0
                or (not horiz and svx == 0 and svy ~= 0)
            -- Only the hero's own shot (EF_PLAYER_PROJ, 0x10), and only one
            -- that starts beside the body: every kit's perpendicular offset
            -- is a few pixels. A hostile shot passing the hero taught a
            -- Sauran seed offsets of 30, 68 and -38, which put the strike
            -- spot outside the chamber; it parked there 86,000 frames (#203).
            local flags = emu:read8(q + 1)
            if emu:read8(q) == 1 and flags % 2 == 1
                and math.floor(flags / 16) % 2 == 1 and straight then
                local sxp, syp = emu:read8(q + 3), emu:read8(q + 7)
                local along = horiz and math.abs(sxp - px) or math.abs(syp - py)
                local perp = horiz and (syp - py) or (sxp - px)
                if along <= 12 and math.abs(perp) <= 8 then
                    prism_shot_offset[axis] = perp
                end
            end
        end
    end
    -- The sample point is the shot origin + 4; centre it on the orb tile.
    local off = prism_shot_offset[axis]
    local goal_x = horiz and tx * 8 or (ox * 8 - off)
    local goal_y = horiz and (oy * 8 - off) or ty * 8
    local drift_along = horiz and math.abs(px - goal_x) or math.abs(py - goal_y)
    local drift_perp = horiz and math.abs(py - goal_y) or math.abs(px - goal_x)
    -- The orb is a whole tile: any stance whose sample point (origin + off
    -- + 4) falls inside it lands the strike. Demanding the 1px-centred spot
    -- stranded Wolfkin (offset -3) at a chamber wall 3px short of it, never
    -- swinging, until the face was given up (#203 weekly seed 3, room 3).
    local sample = (horiz and py or px) + off + 4
    local perp_hits = math.floor(sample / 8) == (horiz and oy or ox)
    if perp_hits then drift_perp = 0 end
    -- No flip from this face in time: plan around it instead. The clock
    -- starts when the strike is chosen, not when the hero arrives: a shot
    -- offset can put the strike pixel where the body cannot stand, and the
    -- pilot then waited with no input for 58,000 frames (#603 sauran_edge
    -- room 9). Ten seconds covers the approach plus five of striking.
    local fk = string.format("%d,%d,%d,%d,%d", tx, ty, c, ox, oy)
    if prism_strike_cell ~= fk then
        prism_strike_cell, prism_strike_since = fk, frame
    elseif frame - prism_strike_since > 600 then
        prism_failed[fk] = true
        prism_plan_cache = {}
        prism_strike_cell, prism_commit = nil, nil
        return face
    end
    -- Only the perpendicular alignment matters to a shot. When the body
    -- route stops short along the firing axis (keys 0 for 55,000 frames on a
    -- Sauran seed, #603), fire from where the hero stands.
    local align_step = nil
    if drift_along > 3 and drift_perp <= 1 and drift_along <= 24 then
        align_step = body_goal_step(px, py, goal_x, goal_y)
        if align_step == nil or align_step == 0 then drift_along = 0 end
    end
    if drift_along > 3 or drift_perp > 1 then
        return align_step or body_goal_step(px, py, goal_x, goal_y)
    end
    if frame >= prism_strike_until + 6 then prism_strike_until = frame + 6 end
    if frame < prism_strike_until then return face + KEY_A end
    return face
end

-- A Mire Spore is a proximity mine, not a pursuer. Find a body-valid
-- cardinal firing lane while treating its 40px arming radius as forbidden
-- space. Seven tile cells give a small human-scale margin (56px) beyond that
-- radius; the projectile kits can still attack from there.
function spore_safe_step(px, py, ex, ey, fallback)
    if TM == 0 then return fallback end
    local sx, sy = math.floor((px + 13) / 8), math.floor((py + 15) / 8)
    local gx, gy = math.floor((ex + 4) / 8), math.floor((ey + 4) / 8)
    local qx, qy, head, tail = {sx}, {sy}, 1, 1
    local seen, prev, prevkey = {}, {}, {}
    local start, target = sy * 20 + sx, nil
    seen[start] = true
    while head <= tail do
        local x, y = qx[head], qy[head]; head = head + 1
        local dist = math.abs(x - gx) + math.abs(y - gy)
        if dist >= 7 and dist <= 15 and (x == gx or y == gy)
            and clear_cardinal_lane(x, y, gx, gy) then
            target = y * 20 + x
            break
        end
        for d = 1, 4 do
            local nx, ny = x + CARD_DX[d], y + CARD_DY[d]
            local nk = ny * 20 + nx
            local safe = math.abs(nx - gx) + math.abs(ny - gy) >= 6
            if nx >= 1 and nx <= 19 and ny >= 1 and ny <= 16
                and safe and not seen[nk] and body_walkable(nx, ny) then
                seen[nk], prev[nk], prevkey[nk] = true, y * 20 + x, d
                tail = tail + 1; qx[tail], qy[tail] = nx, ny
            end
        end
    end
    if not target or target == start then return fallback end
    while prev[target] and prev[target] ~= start do target = prev[target] end
    return aligned_step(prevkey[target], sx, sy, px, py, fallback)
end

-- Stationary Spores need the same exact feet-box route used for a Rift Sigil.
-- A tile row is not automatically a projectile row: the shot starts at
-- player+2 with a 7px hitbox, so a hero can be "aligned" by tile while every
-- bubble harmlessly travels beside an 8px Spore. Route to a pixel-valid firing
-- lane, keep every Spore's trigger radius out of the path, and only fire once
-- that lane exists. Claws retain the visible post-blast punish policy below.
local spore_pixel_route = nil
function spore_shot_lane(px, py, ex, ey, max_range)
    local sx, sy = px + 6, py + 6 -- player shot's 7px hitbox center
    local gx, gy = ex + 4, ey + 4
    -- Match mire_spore_update's actual trigger origin: player top-left to the
    -- Spore center. Never solve a firing lane by stepping into the fuse.
    if math.abs(px - gx) + math.abs(py - gy) < 48 then return nil end
    -- AABB overlap matches combat.c exactly: [shot, shot+7) against [enemy,
    -- enemy+8). The beam itself may be a few pixels off the Spore center.
    if py + 9 > ey and ey + 6 > py + 2
        and math.abs(gx - sx) <= max_range
        and projectile_lane_clear(px, py, ex, ey, gx > sx and KEY_RIGHT or KEY_LEFT) then
        return gx > sx and KEY_RIGHT or KEY_LEFT
    end
    if px + 9 > ex and ex + 6 > px + 2
        and math.abs(gy - sy) <= max_range
        and projectile_lane_clear(px, py, ex, ey, gy > sy and KEY_DOWN or KEY_UP) then
        return gy > sy and KEY_DOWN or KEY_UP
    end
    return nil
end

-- One-pixel firing-lane searches flood the whole reachable field when the
-- target has no lane (asleep behind a wall, off the live band, inside a
-- seam). On 248x248 scrolling fields that full flood cost ~1 s of host CPU
-- per emulated frame and turned 40k-frame trials into host timeouts. Cap
-- each search and rate-limit retries per coarse target cell. A cached path
-- can still be followed while a new search is on cooldown.
PIXEL_SEARCH_NODE_CAP = 24000
pixel_search_retry_at = {}
function pixel_search_key(kind, room, ex, ey)
    return kind .. ":" .. room .. ":" .. math.floor(ex / 16) .. ":" .. math.floor(ey / 16)
end
function pixel_search_deferred(kind, room, ex, ey)
    local until_frame = pixel_search_retry_at[pixel_search_key(kind, room, ex, ey)]
    return until_frame ~= nil and emu:currentFrame() < until_frame
end
function defer_pixel_search(kind, room, ex, ey)
    pixel_search_retry_at[pixel_search_key(kind, room, ex, ey)] = emu:currentFrame() + 45
end

function spore_pixel_step(room, px, py, ex, ey, fallback, max_range)
    if TM == 0 or EN == 0 then return fallback, true end
    local stride = QUINTRA_ARENA_W
    local max_x, max_y = QUINTRA_ARENA_W - 14, QUINTRA_ARENA_H - 16
    local start = py * stride + px
    if spore_pixel_route and spore_pixel_route.room == room
        and spore_pixel_route.x == ex and spore_pixel_route.y == ey then
        if spore_pixel_route.dirs[start] then
            return spore_pixel_route.dirs[start], false
        end
        if spore_pixel_route.aims[start] then
            return spore_pixel_route.aims[start], true
        end
    end
    if pixel_search_deferred("spore", room, ex, ey) then return fallback, true end
    -- The emulator does not advance during a search. Read the mine centres
    -- once instead of scanning all 32 enemy slots for every candidate pixel.
    local spores = {}
    for i = 0, 31 do
        local p = EN + i * 28
        if emu:read8(p) == 2 and emu:read8(p + 1) % 2 == 1
            and emu:read8(p + 17) == 17 then
            spores[#spores + 1] = {emu:read8(p + 3) + 4, emu:read8(p + 7) + 4}
        end
    end
    local function safely_outside_all_spores(x, y)
        for _, spore in ipairs(spores) do
            if math.abs(x + 8 - spore[1]) + math.abs(y + 12 - spore[2]) < 48 then
                return false
            end
        end
        return true
    end
    local qx, qy, head, tail = {px}, {py}, 1, 1
    local seen, previous, step = {[start] = true}, {}, {}
    local found, found_aim = nil, nil
    while head <= tail do
        local x, y = qx[head], qy[head]; head = head + 1
        local aim = spore_shot_lane(x, y, ex, ey, max_range)
        if aim then
            found = y * stride + x
            found_aim = aim
            break
        end
        for d = 1, 4 do
            local dir = CARD_KEYS[d]
            local nx, ny = x + CARD_DX[d], y + CARD_DY[d]
            local nk = ny * stride + nx
            if nx >= 0 and nx <= max_x and ny >= 0 and ny <= max_y
                and not seen[nk] and can_step(x, y, dir)
                and safely_outside_all_spores(nx, ny) then
                seen[nk], previous[nk], step[nk] = true, y * stride + x, dir
                tail = tail + 1; qx[tail], qy[tail] = nx, ny
            end
        end
        if tail > PIXEL_SEARCH_NODE_CAP then break end
    end
    -- In Mire room 96 movement pulls Sauran off a valid path on consecutive
    -- frames. Throttle replanning too: cached steps and shots above still
    -- win, but displacement cannot trigger a fresh flood every frame.
    defer_pixel_search("spore", room, ex, ey)
    if not found then return fallback, true end
    local dirs, node = {}, found
    while previous[node] do
        dirs[previous[node]] = step[node]
        node = previous[node]
    end
    local aims = {[found] = found_aim}
    spore_pixel_route = {room=room, x=ex, y=ey, dirs=dirs, aims=aims}
    if dirs[start] then return dirs[start], false end
    return aims[start] or fallback, true
end

-- When generated cover offers no safe long firing lane, a human resolves the
-- mine's authored three-beat loop instead: step in to arm it, leave during the
-- audible fuse, then punish its long recovery. Keep this outside the main
-- controller loop to avoid mGBA Lua's tight top-level local-variable limit.
function quintra_spore_pressure_keys(room, px, py, target, aim, routed_reach)
    if target.state == 0 then
        return target_step(px, py, target.x, target.y, aim, routed_reach)
    end
    if target.state == 1 then
        return quintra_projectile_dash_dir(px, py, target.x, target.y)
    end
    return KEY_A + target_step(px, py, target.x, target.y, aim, routed_reach)
end

-- Folding Stars expose a short punish window while their contracted core is
-- moving.  A tile-level route can say that the hero already owns a cardinal
-- lane even when the 12px body is caught on the other side of an 8px pillar
-- seam.  Find the lane in the same one-pixel space as cartridge collision so
-- the controller spends that window attacking instead of oscillating against
-- cover.  Unlike the Mire Spore route, no safety exclusion is needed: the
-- expanded Star is handled by its separate orbit policy below.
fold_star_pixel_route = nil
fold_star_seam_escape_dir, fold_star_seam_escape_ticks = 0, 0
counter_cover_dir, counter_cover_ticks, counter_cover_active = 0, 0, false
mirror_route_active, mirror_route_x, mirror_route_y = false, 0, 0
-- #1513: the band a strike covers across its lane, from the hero's x or y.
-- The shot model is [+2, +9). Wolfkin's Fang Stab is not a shot: its
-- segments sit at the body edge +4, 8 px wide (wolfkin_sword.c body_edge_x/y,
-- hitbox 0x88), so it covers [+4, +12). A hero 3 px below a Rope's 6 px box
-- was a lane to the shot model and a 1 px miss to the cartridge: 3,400
-- frames of stabs under a Rope in stage-1 room 29 (hold 1).
FANG_LANE = false
function fold_star_shot_lane(px, py, ex, ey, max_range)
    local sx, sy = px + 6, py + 6
    local gx, gy = ex + 4, ey + 4
    local lo, hi = 2, 9
    if FANG_LANE then lo, hi = 4, 12 end
    if py + hi > ey and ey + 6 > py + lo
        and math.abs(gx - sx) <= max_range
        and projectile_lane_clear(px, py, ex, ey,
            gx > sx and KEY_RIGHT or KEY_LEFT) then
        return gx > sx and KEY_RIGHT or KEY_LEFT
    end
    if px + hi > ex and ex + 6 > px + lo
        and math.abs(gy - sy) <= max_range
        and projectile_lane_clear(px, py, ex, ey,
            gy > sy and KEY_DOWN or KEY_UP) then
        return gy > sy and KEY_DOWN or KEY_UP
    end
    return nil
end

-- #603: the recovery routes plan through tiles and ignore live enemy
-- bodies, and they press A together with the step. A Hornet wingmate
-- (hornet_swarm_tick) holds station at +12/-8 from the hero, so the pilot
-- walked into its body with A held: A never re-triggered, the claw never
-- connected, and it stalled 20,000+ frames. In another world a Hornet sat
-- on the hero while the contact retreat, rewritten by the signature pass,
-- held B+UP every frame and never re-cast (wolfkin_cadence). Measured from
-- the stalled state: A pulses in place kill it; A with the direction held
-- never does. When the hero, within 32 px of the target, has stayed within
-- 6 px and the target's HP has not changed for 120 frames, take a 180-frame
-- window: face the target, swing in place for 90 frames, then attack from
-- the other axis (walk to the target's column or row 20 px out, leaving its
-- body band first) with the hero spell while MP lasts.
recovery_pin_x, recovery_pin_y, recovery_pin_hp = -1, -1, -1
recovery_pin_frames, recovery_bait_start = 0, -1000
function recovery_unpin_keys(keys, px, py, aim, frame, room, target, mp)
    -- Anchored 6 px box: a pinned pilot often jitters a few pixels against
    -- the body it is pressing into, which an exact-position test misses.
    -- Only a body-to-body freeze counts: holding position against a distant
    -- target is a deliberate wait (it fired 93 px from a Hornet in one world
    -- and sent the run down a different route).
    local near = math.max(math.abs(target.x - px), math.abs(target.y - py)) <= 32
    if near and math.abs(px - recovery_pin_x) <= 6
        and math.abs(py - recovery_pin_y) <= 6
        and target.hp == recovery_pin_hp then
        recovery_pin_frames = recovery_pin_frames + 1
    else
        recovery_pin_x, recovery_pin_y, recovery_pin_frames = px, py, 0
        recovery_pin_hp = target.hp
    end
    local t = frame - recovery_bait_start
    if recovery_pin_frames >= 120 and t >= 180 then
        recovery_pin_frames, recovery_bait_start, t = 0, frame, 0
        if DEBUG then
            debug_log(string.format(
                "BOTUNPIN f=%d room=%d enemy=%d pos=%d,%d target=%d,%d",
                frame, room, target.kind, px, py, target.x, target.y))
        end
    end
    if t >= 180 then return keys end
    if t < 2 then return aim end
    if t < 90 then return (t % 8 < 4) and KEY_A or 0 end
    if mp and mp >= 1 and t % 30 < 4 then return KEY_B + aim end
    local tx, ty = target.x, target.y
    local horizontal = aim == KEY_LEFT or aim == KEY_RIGHT
    local strike, gx, gy, aligned
    if horizontal then
        strike = py > ty and KEY_UP or KEY_DOWN
        gx, gy = tx, ty + (py > ty and 20 or -20)
        aligned = math.abs(px - tx) <= 8
    else
        strike = px > tx and KEY_LEFT or KEY_RIGHT
        gx, gy = tx + (px > tx and 20 or -20), ty
        aligned = math.abs(py - ty) <= 8
    end
    gx = math.max(0, math.min(gx, QUINTRA_ARENA_W - 16))
    gy = math.max(0, math.min(gy, QUINTRA_ARENA_H - 16))
    if aligned then return (t % 8 < 4) and (KEY_A + strike) or strike end
    if horizontal and math.abs(py - gy) > 2 then
        local off = gy > py and KEY_DOWN or KEY_UP
        if can_step(px, py, off) then return off end
    elseif not horizontal and math.abs(px - gx) > 2 then
        local off = gx > px and KEY_RIGHT or KEY_LEFT
        if can_step(px, py, off) then return off end
    end
    local step = body_goal_step(px, py, gx, gy)
    if step ~= nil and step ~= 0 then return step end
    return cover_recovery_step(px, py, aim, math.floor(frame / 30))
end

-- body_goal_step answers 0 both at its goal and when no step leads there.
-- A seam goal can sit under room furniture: Void Sanctum room 206 put a
-- spike wheel's hub pillar on (72,136), so the route was 0 every frame and
-- Picsean stood still for 46k frames, never reaching the no-damage
-- recovery the seam branch sits in front of (#1424). Short of the goal, a
-- 0 hands the chase back (nil) to the ordinary pursuit.
function wide_court_seam_goal(px, py, goal_x, goal_y)
    local step = body_goal_step(px, py, goal_x, goal_y)
    if step == 0 and (px ~= goal_x or py ~= goal_y) then return nil end
    return step
end

-- A scrolling court can put a moving target on the opposite side of the
-- former viewport band. Commit to the authored cardinal cross while crossing
-- that band so a continuously replanned chase does not oscillate between
-- distant sectors before resuming live target pursuit.
function wide_court_seam_step(px, py, ex, ey)
    if QUINTRA_ARENA_W <= 160 and QUINTRA_ARENA_H <= 136 then return nil end
    -- Keep the commitment through the y=121..127 seam band itself. Gated
    -- on py <= 120 / py >= 128 alone, one DOWN step to y=121 handed the
    -- chase back to the Mirror Moth snapshot route, which went UP; the two
    -- alternated every two frames and the Moth, which only moves when the
    -- hero does, never closed (Sauran stage-4 court hold 13, 6,305 frames,
    -- #929).
    if py < 128 and ey >= 128 then
        return wide_court_seam_goal(px, py, 72, 136)
    end
    if py > 120 and ey <= 120 then
        return wide_court_seam_goal(px, py, 72, 112)
    end
    -- The guaranteed east/west seam is the northern y=56..60 cross. Once
    -- both bodies are in the southern extension, forcing the hero back to
    -- that northern lane merely because the target is farther east creates
    -- a north/south loop. Let the full-field body BFS use the southern ruin
    -- openings there; reserve this canonical seam for two northern bodies.
    if py <= 120 and ey <= 120 and px <= 136 and ex >= 152 then
        return wide_court_seam_goal(px, py, 160, 56)
    end
    if py <= 120 and ey <= 120 and px >= 152 and ex <= 144 then
        return wide_court_seam_goal(px, py, 136, 56)
    end
    return nil
end

-- #1412: the Void Halo (kind 31, enemy_spinner.c) stops to fire. For 16
-- ticks it flashes (ai_data[1] counts 16..1), then for 64 ticks
-- (ai_data[4] > 0) it stands still and sends one shot every 8 ticks along
-- one of the eight compass rays through its centre, turning one ray per
-- shot. Each shot lives 110 ticks, so the rays stay live well after the
-- volley ends and the Halo walks on. halo_watch keeps the volley's origin
-- until its last shot is gone: a hero off all eight of its rays cannot be
-- hit by it.
halo_watch = nil
HALO_CLEAR = 3   -- px of clearance the hero keeps from a live ray
function halo_firing(target)
    if EN == 0 or target.slot == nil then return false end
    local p = EN + target.slot * 28
    local volley, clock = emu:read8(p + 21), emu:read8(p + 18)
    return volley > 0 or (clock > 0 and clock <= 16)
end

-- The origin whose rays are live this frame, or nil.
function halo_danger(target, room, frame)
    if EN == 0 or target.slot == nil then return nil end
    local p = EN + target.slot * 28
    local volley, clock = emu:read8(p + 21), emu:read8(p + 18)
    if volley > 0 or (clock > 0 and clock <= 16) then
        local left = volley > 0 and volley or (clock + 64)
        halo_watch = {room=room, slot=target.slot, x=target.x, y=target.y,
            until_frame=frame + left + 116}
    end
    local w = halo_watch
    if w == nil or w.room ~= room or w.slot ~= target.slot
        or frame >= w.until_frame then
        return nil
    end
    return w
end

function halo_ray_gap(hx, hy, ex, ey)
    -- Clearance, in pixels, between the hero's 6x6 hurtbox (x+5..x+11,
    -- y+9..y+15) and the nearest of the eight rays a 6x6 shot sweeps from
    -- (ex+6, ey+6): a cardinal ray touches the hurtbox inside 6 px of its
    -- line, a diagonal one while |dx| and |dy| differ by under 12. A shot
    -- dies after 110 one-pixel ticks, so a hero past that is clear.
    local ax = math.abs((hx + 8) - (ex + 9))
    local ay = math.abs((hy + 12) - (ey + 9))
    if math.max(ax, ay) > 118 then return 99 end
    return math.min(ax - 6, ay - 6, math.abs(ax - ay) - 12)
end

function halo_off_ray_step(px, py, ex, ey)
    local here = halo_ray_gap(px, py, ex, ey)
    if here >= HALO_CLEAR then return 0 end
    local best, best_gap = 0, here
    for d = 1, 4 do
        local key = CARD_KEYS[d]
        if can_step(px, py, key) then
            local gap = halo_ray_gap(px + CARD_DX[d] * 2, py + CARD_DY[d] * 2,
                ex, ey)
            -- Keep some distance as well: point-blank, the rays are close.
            local far = math.abs(px + CARD_DX[d] - ex)
                + math.abs(py + CARD_DY[d] - ey)
            if gap > best_gap or (gap == best_gap and best ~= 0 and far > 40) then
                best, best_gap = key, gap
            end
        end
    end
    return best
end

-- #1412: true while a steering rule is not moving the hero. Only consulted
-- on frames the rule would steer, so a rule that keeps moving makes exactly
-- the calls it made before. `limit` frames with under 12 px of travel bench
-- the rule for 600 frames in that room, so the next branch can take over.
stall_watches = {}
function pos_stalled(name, limit, room, px, py, frame)
    local w = stall_watches[name]
    if w == nil or w.room ~= room or frame - w.last > 30 then
        local blocked = (w ~= nil and w.room == room) and w.blocked or -1
        w = {room=room, x=px, y=py, since=frame, last=frame, blocked=blocked}
        stall_watches[name] = w
    end
    w.last = frame
    if frame < w.blocked then return true end
    if math.abs(px - w.x) + math.abs(py - w.y) > 12 then
        w.x, w.y, w.since = px, py, frame
    end
    if frame - w.since >= limit then
        w.blocked, w.since, w.x, w.y = frame + 600, frame + 600, px, py
        if DEBUG then
            debug_log(string.format("BOTSTALLBENCH f=%d rule=%s room=%d pos=%d,%d",
                frame, name, room, px, py))
        end
        return true
    end
    return false
end

function fold_star_pixel_step(room, px, py, ex, ey, fallback, max_range)
    if TM == 0 then return fallback, false end
    local stride = QUINTRA_ARENA_W
    local max_x, max_y = QUINTRA_ARENA_W - 14, QUINTRA_ARENA_H - 16
    local start = py * stride + px
    -- A moving target used to miss this exact-position cache on every
    -- frame and re-run a pixel flood of up to PIXEL_SEARCH_NODE_CAP nodes
    -- (~1.4M Lua calls); an 80k-frame Picsean trial then ran under 150 fps
    -- and hit its host timeout (#603). Follow a route for up to 20 frames
    -- while the target stays within 4 px, and re-check the lane before firing.
    if fold_star_pixel_route and fold_star_pixel_route.room == room
        and math.abs(fold_star_pixel_route.x - ex) <= 4
        and math.abs(fold_star_pixel_route.y - ey) <= 4
        and emu:currentFrame() - fold_star_pixel_route.frame < 20 then
        if fold_star_pixel_route.dirs[start] then
            return fold_star_pixel_route.dirs[start], false
        end
        if fold_star_pixel_route.aims[start] then
            local aim = fold_star_pixel_route.x == ex and fold_star_pixel_route.y == ey
                and fold_star_pixel_route.aims[start]
                or fold_star_shot_lane(px, py, ex, ey, max_range)
            if aim then return aim, true end
        end
    end
    if pixel_search_deferred("fold", room, ex, ey) then return fallback, false end
    local qx, qy, head, tail = {px}, {py}, 1, 1
    local seen, previous, step = {[start] = true}, {}, {}
    local found, found_aim = nil, nil
    while head <= tail do
        local x, y = qx[head], qy[head]; head = head + 1
        local aim = fold_star_shot_lane(x, y, ex, ey, max_range)
        if aim then
            found, found_aim = y * stride + x, aim
            break
        end
        for d = 1, 4 do
            local dir = CARD_KEYS[d]
            local nx, ny = x + CARD_DX[d], y + CARD_DY[d]
            local nk = ny * stride + nx
            if nx >= 0 and nx <= max_x and ny >= 0 and ny <= max_y
                and not seen[nk] and can_step(x, y, dir) then
                seen[nk], previous[nk], step[nk] = true, y * stride + x, dir
                tail = tail + 1; qx[tail], qy[tail] = nx, ny
            end
        end
        if tail > PIXEL_SEARCH_NODE_CAP then break end
    end
    if not found then
        -- An unreachable lane costs the full PIXEL_SEARCH_NODE_CAP flood. A
        -- target jittering across a 16 px cell edge (79<->81) dodged the
        -- one-cell, 45-frame miss memo and re-flooded every few frames (#603):
        -- remember the 3x3 cell neighbourhood for three seconds instead.
        local until_frame = emu:currentFrame() + 180
        for oy = -16, 16, 16 do
            for ox = -16, 16, 16 do
                pixel_search_retry_at[pixel_search_key("fold", room,
                    ex + ox, ey + oy)] = until_frame
            end
        end
        return fallback, false
    end
    local dirs, node = {}, found
    while previous[node] do
        dirs[previous[node]] = step[node]
        node = previous[node]
    end
    local aims = {[found] = found_aim}
    fold_star_pixel_route = {room=room, x=ex, y=ey, dirs=dirs, aims=aims,
        frame=emu:currentFrame()}
    if dirs[start] then return dirs[start], false end
    return aims[start] or fallback, aims[start] ~= nil
end

-- A procedural weapon orb replaces player.starter_weapon at runtime.  The
-- controller must therefore classify the held A weapon, not infer its reach
-- from the vessel chosen on the title screen.  These are generated-table
-- indices for the seven weapon entries (0..4 starters, 20 Rift Flail, 21
-- Astral Spear); active/passive indices deliberately fall back to ranged if
-- a malformed save ever exposes one.
function weapon_style(index)
    if index == 0 then return "claw" end
    if index == 1 or index == 4 then return "lunge" end
    if index == 20 then return "flail" end
    if index == 21 then return "spear" end
    return "ranged"
end

function weapon_route_tiles(style)
    -- Fang-Stab is the exception to the ordinary close-combat label: the
    -- current cartridge starts its physical blade 20px out and advances it
    -- for another 40px.  Keep the navigation lane inside that authored 60px
    -- reach, rather than teaching the Wolfkin pilot to walk into a body it
    -- can already strike.  It remains a physical melee style everywhere else
    -- (mine safety, Howl, and contact decisions), not a projectile kit.
    if style == "claw" then return 7 end
    if style == "spear" then return 10 end -- 4px * 22 ticks = 88px
    return 6 -- Tail/Stinger, Flail, and projectile kits all clear a lane here
end

-- The Void Lord's World Collapse deliberately covers almost the entire room.
-- Its marker is honest: ai_data[4] is 1 through the long warning and
-- ai_data[5] selects one corner, modulo four. Read that public runtime state
-- and steer only with ordinary D-pad input; the player still has to reach the
-- pocket before the blast and receives no immunity from the controller.
-- 2 and up are the curtains between two Collapses (finale_acts.c, #1766).
-- Taken for a warning they held the pilot still in a corner for most of the
-- fight: 28 of 72 won from its door, and 72 of 72 without them.
function void_safe_pocket_step(px, py, target)
    if not target or target.kind ~= 1 or target.giant == 0
        or target.pattern ~= 8 or target.collapse ~= 1 then
        return nil
    end
    local slot = (target.safe_slot % 4) + 1
    local sx, sy = VOID_SAFE_X[slot], VOID_SAFE_Y[slot]
    local dx, dy = sx - px, sy - py
    if math.abs(dx) + math.abs(dy) <= 16 then return 0 end
    local direct = math.abs(dx) >= math.abs(dy)
        and (dx > 0 and KEY_RIGHT or KEY_LEFT)
        or (dy > 0 and KEY_DOWN or KEY_UP)
    return target_step(px, py, sx, sy, direct, 0)
end

-- Shortest-path step to any boundary door except the door we entered from.
-- Recomputed only in cleared rooms; 340 cells is tiny compared with emulation.
function rift_portal_step(px, py)
    if TM == 0 then return nil end
    for ty = 1, 15 do
        for tx = 1, 18 do
            if emu:read8(TM + ty * 20 + tx) == 34 then -- BGT_PORTAL
                -- room.c tests the feet center at player + (8,12). Aim that
                -- point at the generated portal tile instead of assuming a
                -- central staircase.  A portal can be behind a generated
                -- pillar seam, so use the normal body-aware BFS rather than
                -- repeatedly steering along the largest direct axis.
                local gx, gy = tx * 8 - 8, ty * 8 - 12
                -- The cartridge activates a rift from the exact feet-center
                -- tile, not from a fuzzy pixel radius.  Returning neutral two
                -- pixels early can leave (px+8,py+12) in the northwest tile
                -- forever, especially at a diagonal approach.
                if math.floor((px + 8) / 8) == tx
                    and math.floor((py + 12) / 8) == ty then
                    return 0
                end
                local direct = math.abs(gx - px) >= math.abs(gy - py)
                    and (gx > px and KEY_RIGHT or KEY_LEFT)
                    or (gy > py and KEY_DOWN or KEY_UP)
                -- `target_step`'s coarse location is the bottom-right tile
                -- of the player's feet box.  Its prior portal coordinates
                -- were the hero's top-left target, off by one tile in both
                -- axes, so the BFS stopped beside the rift then fell back to
                -- a wall-bound direct steer.  Route to the footprint whose
                -- bottom-right corner is the actual portal tile.
                return target_step(px, py, tx * 8 - 4, ty * 8 - 4,
                    direct, 0)
            end
        end
    end
    return nil
end

-- These are controller-observed town branches, deliberately separate from
-- cartridge state. The pilot must experience both shops before it can claim
-- a long run considered village build choices.
local town_market_seen, town_quarter_seen = {}, {}
local town_market_visits, town_quarter_visits = 0, 0
local debug_route_room = -1

function door_step(px, py)
    if TM == 0 then return KEY_DOWN end
    -- This helper runs outside the main sampling loop, so it must not capture
    -- that loop's local `room` value (which is out of scope here). Read the
    -- same cartridge byte directly for town topology decisions.
    local room = emu:read8(RS + 1)
    local sx, sy = math.floor((px + 13) / 8), math.floor((py + 15) / 8)
    if sx < 0 then sx = 0 elseif sx > 19 then sx = 19 end
    if sy < 0 then sy = 0 elseif sy > 16 then sy = 16 end
    local entered = emu:read8(RS + 6)
    local back = entered ~= 255 and ((entered + 2) % 4) or 255
    local inside_cache = emu:read8(RS + 13) == 2
    local in_world = emu:read8(RS + 17) == 1
    local world_screen = emu:read8(RS + 18)
    -- Town rooms 63 and 136 are three-screen civic hubs, not a
    -- symmetric dungeon. Visit the market and forge/apothecary quarter once,
    -- then take the north gate; branch screens return west to arrival.
    local in_town = not in_world and is_town_room(room)
    local town_screen = in_town and emu:read8(RS + 19) or 0
    local town_wanted = nil
    if in_town then
        if town_screen == 0 then
            if not town_market_seen[room] then town_wanted = 1
            elseif not town_quarter_seen[room] then town_wanted = 3
            else town_wanted = 0 end
        else
            town_wanted = 3
        end
    end
    local defeated_bosses = emu:read8(RS + 11)
    local defeated_boss_index = math.min(defeated_bosses, 9)
    if not in_world and not in_town and defeated_bosses > 0
        and room == STAGE_BOSS[defeated_boss_index] then
        -- Colossus clears no longer reuse the old x=160 room edge. Route
        -- the full champion body through the authored extension to the real
        -- far door at x=216; scanning the compact 20x17 WRAM map can only
        -- see the obsolete cardinal thresholds and will choose one forever.
        if px >= 207 and py >= 56 and py <= 64 then return KEY_RIGHT end
        local far_step = body_goal_step(px, py, 208, 60)
        if far_step ~= nil and far_step ~= 0 then return far_step end
        if py < 56 then return KEY_DOWN end
        if py > 64 then return KEY_UP end
        return KEY_RIGHT
    end
    local local_room = dungeon_local(room, emu:read8(RS + 11))
    -- Local rooms 2 and 8 retain their confusing paired nonlinear rift. It is
    -- now an optional shortcut rather than the location of a fixed Sigil;
    -- use the forward well only after the early generated branch is complete
    -- and never bounce a portal arrival straight back into a 2<->8 loop.
    -- Take it only when it actually shortens the walk to the mission goal:
    -- with the goal one door east (local 3), the well sent the pilot to
    -- local 8 and the route walked it back round to 2, a loop that ate a
    -- whole Frost run (#603).
    if not in_world and local_room == 2 and entered ~= 255
        and not stage_sigil_missing() and not stage_warden_missing()
        and portal_shortens_route(emu:read8(RS + 11)) then
        local portal = rift_portal_step(px, py)
        if portal ~= nil then return portal end
    end
    local wanted = in_world and world_route_dir(world_screen) or nil
    if not in_world and not in_town and inside_cache then
        -- A discovered cache overlays its parent graph cell, so the room
        -- counter deliberately does not change. The cartridge exposes state
        -- 2 while inside and permits only the threshold opposite the entry
        -- direction. Following the parent maze route here can hold the pilot
        -- against a locked gold frame forever after it shoots open a crack.
        wanted = back ~= 255 and back or nil
    elseif not in_world and not in_town then
        local size = dungeon_size(emu:read8(RS + 11))
        local stage = emu:read8(RS + 11)
        local goal = mission_goal_cell()
        local law_wanted = local_room ~= goal
            and law_route_dir(local_room, goal, size, stage) or nil
        if law_wanted == LAW_ROUTE_FLIP then
            local altar = law_altar_step(px, py)
            if altar ~= nil then return altar end
            law_wanted = nil
        end
        wanted = law_wanted or dungeon_route_dir(local_room, goal, size, stage)
        if DEBUG and debug_route_room ~= room then
            debug_route_room = room
            debug_log(string.format(
                "BOTROUTE room=%d local=%d size=%d goal=%d trial=%d sigil=%d warden=%d waystone=%d deep_warden=%d deep_phase=%d deep_gate=%d wanted=%s doors=%d/%d/%d/%d law=%s",
                room, local_room, size, goal,
                stage_trial_missing() and 1 or 0,
                stage_sigil_missing() and 1 or 0,
                stage_warden_missing() and 1 or 0,
                stage_waystone_missing() and 1 or 0,
                stage_deep_warden_missing() and 1 or 0,
                stage_deep_phase_missing() and 1 or 0,
                stage_deep_gate_missing() and 1 or 0,
                wanted == nil and "nil" or tostring(wanted),
                emu:read8(TM + 10), emu:read8(TM + 8 * 20 + 19),
                emu:read8(TM + 16 * 20 + 10),
                emu:read8(TM + 9 * 20),
                law_tables_ready() and string.format("%d/%d/%d",
                    emu:read8(LL_GATE_N), law_state(), law_wanted or 255)
                    or "off"))
        end
    end
    if in_town then
        -- Town roads are authored lanes, not procgen maze geometry. Using the
        -- generic feet-box BFS here occasionally failed to seed a market
        -- route and fell into its DOWN fallback forever. Centre on the lane
        -- and cross its actual boundary instead. The two return doors are
        -- intentionally asymmetric: market returns west, while the forge /
        -- apothecary quarter returns east.
        if town_screen == 0 then
            if town_wanted == 1 then
                if py < 56 then return KEY_DOWN end
                if py > 64 then return KEY_UP end
                return KEY_RIGHT
            end
            if town_wanted == 3 then
                if py < 56 then return KEY_DOWN end
                if py > 64 then return KEY_UP end
                return KEY_LEFT
            end
            if px < 70 then return KEY_RIGHT end
            if px > 74 then return KEY_LEFT end
            return KEY_UP
        end
        if town_screen == 1 then
            -- The market's weapon shelf sells on contact at (80,72).
            -- Returning on the old y=60 lane made the proof pilot buy it
            -- accidentally while merely crossing the square. Walk the clear
            -- upper aisle; deliberate shop targets still approach a ware
            -- through the ordinary purchase branch.
            if py < 52 then return KEY_DOWN end
            if py > 52 then return KEY_UP end
            return KEY_LEFT
        end
        if py < 56 then return KEY_DOWN end
        if py > 64 then return KEY_UP end
        return KEY_RIGHT
    end
    -- The currently active regional gate and nonlinear cave vault (15) are
    -- central interactable nodes, not boundary exits.  Treating the vault as
    -- a normal world screen made a long-form controller run walk into its
    -- wall forever after the screen-2 cave hop instead of stepping back onto
    -- the return staircase at 72,52.
    if in_world and world_guard_active(world_screen) then return 0 end
    if in_world and ((world_guard_cleared()
            and world_screen == world_gate_screen()) or world_screen == 30) then
        local dx, dy = 72 - px, 52 - py
        if math.abs(dx) <= 2 and math.abs(dy) <= 2 then return 0 end
        local primary = math.abs(dx) >= math.abs(dy)
            and (dx > 0 and KEY_RIGHT or KEY_LEFT)
            or (dy > 0 and KEY_DOWN or KEY_UP)
        local secondary = math.abs(dx) < math.abs(dy)
            and (dx > 0 and KEY_RIGHT or KEY_LEFT)
            or (dy > 0 and KEY_DOWN or KEY_UP)
        if can_step(px, py, primary) then return primary end
        if can_step(px, py, secondary) then return secondary end
        return primary
    end
    if wanted ~= nil and (in_world
        or (not in_town and QUINTRA_ARENA_H > 136)) then
        -- Riftwild cells and dungeon districts are 248x248 fields. Route
        -- the real feet box through generated side/lower terrain to the true
        -- cardinal threshold instead of planning against the old viewport.
        if wanted == 0 and py <= 1 and px >= 70 and px <= 74 then return KEY_UP end
        if wanted == 1 and px >= QUINTRA_ARENA_W - 17
            and py >= 56 and py <= 64 then return KEY_RIGHT end
        if wanted == 2 and py >= QUINTRA_ARENA_H - 17
            and px >= 70 and px <= 74 then return KEY_DOWN end
        if wanted == 3 and px <= 1 and py >= 56 and py <= 64 then return KEY_LEFT end
        local step = wide_cardinal_route_step(px, py, wanted)
        if step ~= nil and step ~= 0 then return step end
        if wanted == 0 or wanted == 2 then
            if px < 70 then return KEY_RIGHT end
            if px > 74 then return KEY_LEFT end
        else
            if py < 56 then return KEY_DOWN end
            if py > 64 then return KEY_UP end
        end
        return CARD_KEYS[wanted + 1]
    end
    -- Outdoor screens use the same small body-aware BFS as a dungeon room.
    -- Holding the coarse cardinal toward an east/west exit works in open
    -- grass, but can strand the controller against a tree line above or
    -- below the two-tile doorway while a Hornet keeps contact pressure on.
    -- The graph target below retains the authored route; its final approach
    -- centers the real feet box before crossing the screen boundary.
    local qx, qy, head, tail = {}, {}, 1, 1
    local seen, prev, prevkey = {}, {}, {}
    local start = sy * 20 + sx
    qx[1], qy[1], seen[start] = sx, sy, true
    local tx, ty, target, target_dir = sx, sy, nil, nil
    while head <= tail do
        local x, y = qx[head], qy[head]; head = head + 1
        if in_world and world_guard_cleared()
            and world_screen == world_gate_screen() and x == 10 and y == 8 then
            target, target_dir, tx, ty = y * 20 + x, 4, x, y
            break
        end
        -- Nodes represent the feet center. Near-side exits trigger at inner
        -- cells (N y=1 / W x=1); verify their boundary tile is a door.
        local dir = (y == 1 and x == 10 and emu:read8(TM + 10) == 3) and 0
            or ((x == 19 and y == 9 and emu:read8(TM + 9 * 20 + 19) == 3) and 1
            or ((y == 16 and x == 10 and emu:read8(TM + 16 * 20 + 10) == 3) and 2
            or ((x == 1 and y == 9 and emu:read8(TM + 9 * 20) == 3) and 3 or 255)))
        if dir ~= 255 and ((in_world and dir == wanted)
            or (in_town and dir == town_wanted)
            or (not in_world and not in_town and dir == wanted)) then
            target, target_dir, tx, ty = y * 20 + x, dir, x, y
            break
        end
        for d = 1, 4 do
            local nx, ny = x + CARD_DX[d], y + CARD_DY[d]
            -- Route nodes represent the champion's feet center, not a raw
            -- background tile.  The actual transition lips are x=1/19 and
            -- y=1/16; admitting row/column zero lets a shortest path choose
            -- an impossible top-left body position beside cover, then hold
            -- UP forever while the visible east/west door remains open.
            if nx >= 1 and nx <= 19 and ny >= 1 and ny <= 16 then
                local nk = ny * 20 + nx
                if not seen[nk] and ((in_world and world_body_walkable(nx, ny))
                    or (not in_world and body_walkable(nx, ny)
                        and dungeon_vertical_edge_walkable(x, y, d))) then
                    seen[nk], prev[nk], prevkey[nk] = true, y * 20 + x, d
                    tail = tail + 1; qx[tail], qy[tail] = nx, ny
                end
            end
        end
    end
    local function immediate_border_escape(fallback)
        local candidates = nil
        if py <= 4 then candidates = {KEY_DOWN, KEY_RIGHT, KEY_LEFT}
        elseif py >= 116 then candidates = {KEY_UP, KEY_RIGHT, KEY_LEFT}
        elseif px <= 4 then candidates = {KEY_RIGHT, KEY_DOWN, KEY_UP}
        elseif px >= 140 then candidates = {KEY_LEFT, KEY_DOWN, KEY_UP} end
        if candidates then
            for _, candidate in ipairs(candidates) do
                if can_step(px, py, candidate) then return candidate end
            end
        end
        -- A legal feet-anchored wall overhang can have no representative in
        -- the conservative tile-center graph without actually overlapping
        -- scenery. Never return a physically blocked fallback from that
        -- state: take one real step toward the arena center so the next frame
        -- can re-enter the authored route. The old unconditional DOWN left a
        -- Wolfkin at (13,8) pressing into the same wall for 8,000 frames.
        if can_step(px, py, fallback) then return fallback end
        local inward_x = px < QUINTRA_ARENA_W / 2 and KEY_RIGHT or KEY_LEFT
        local inward_y = py < QUINTRA_ARENA_H / 2 and KEY_DOWN or KEY_UP
        local recovery = {inward_y, inward_x,
            inward_x == KEY_RIGHT and KEY_LEFT or KEY_RIGHT,
            inward_y == KEY_DOWN and KEY_UP or KEY_DOWN}
        for _, candidate in ipairs(recovery) do
            if can_step(px, py, candidate) then return candidate end
        end
        return fallback
    end
    -- #203: the tile graph needs a free 2x2-tile body cell, but the real
    -- body slips through one-tile gaps. A Farfold Cache's crystal frame has
    -- exactly such gaps: a Wolfkin chasing loot walked inside it, the graph
    -- then saw a 20-cell pocket with no door, and the pilot jittered UP/DOWN
    -- for 87k frames (Endurance, seed 2064128722). When the graph cannot
    -- reach the wanted door of a compact room, walk the exact one-pixel body
    -- route to that door's approach point; the graph takes over once out.
    if not target and wanted ~= nil and not in_world
        and QUINTRA_ARENA_W <= 160 and QUINTRA_ARENA_H <= 136
        and pixel_feet_blocked(px, py) + pixel_body_obstacles(px, py) == 0 then
        local gx = (wanted == 1) and 128 or ((wanted == 3) and 16 or 72)
        local gy = (wanted == 0) and 16 or ((wanted == 2) and 104 or 60)
        local exact = exact_body_goal_step(px, py, gx, gy)
        if exact ~= nil and exact ~= 0 then return exact end
    end
    if not target then
        local route_fallback = wanted ~= nil and CARD_KEYS[wanted + 1]
            or KEY_DOWN
        -- The tile graph deliberately excludes canonical body cells that
        -- overlap scenery. Enemy knockback can nevertheless leave the live
        -- pixel body in exactly that exceptional state; room.c permits
        -- ordinary depenetration until it reaches open floor. Mirror that
        -- recovery before applying the generic DOWN fallback, otherwise a
        -- bottom-edge overlap can oscillate forever outside the BFS graph.
        local overlap = pixel_feet_blocked(px, py)
            + pixel_body_obstacles(px, py)
        if overlap > 0 then
            -- A legal step along the generated mission route is the cleanest
            -- way out of a conservative current-cell overlap. In the stage-3
            -- shop, choosing UP first undid the weapon-shelf guard's one-pixel
            -- DOWN bypass and produced an exact y=64<->65 loop while WEST was
            -- physically open on both frames.
            if can_step(px, py, route_fallback) then return route_fallback end
            local escape = py > 60 and {KEY_UP, KEY_LEFT, KEY_RIGHT, KEY_DOWN}
                or {KEY_DOWN, KEY_LEFT, KEY_RIGHT, KEY_UP}
            for _, candidate in ipairs(escape) do
                if can_step(px, py, candidate) then return candidate end
            end
        end
        -- Corvin's ranged orbit can land in the narrow top-edge cover seam
        -- several pixels at a time; it needs the continuous lookahead below
        -- to avoid reversing across that same seam. Other kits recover more
        -- reliably one legal body step at a time, especially Wolfkin after a
        -- melee knockback at the west edge.
        if CLASS ~= 2 then return immediate_border_escape(route_fallback) end
        -- A knockback/dodge can leave the real 12px body in a legal border
        -- pocket whose coarse feet cell is not part of the BFS graph. Scan
        -- along the border for the nearest continuous path to an inward
        -- step. This lookahead keeps a fast champion committed across the
        -- few-pixel collision seam instead of reversing on the next sample.
        local function border_escape(side_a, side_b, inward)
            local a_open, b_open = true, true
            for offset = 1, 80 do
                local ax = px + (side_a == KEY_RIGHT and offset
                    or side_a == KEY_LEFT and -offset or 0)
                local ay = py + (side_a == KEY_DOWN and offset
                    or side_a == KEY_UP and -offset or 0)
                local bx = px + (side_b == KEY_RIGHT and offset
                    or side_b == KEY_LEFT and -offset or 0)
                local by = py + (side_b == KEY_DOWN and offset
                    or side_b == KEY_UP and -offset or 0)
                if a_open then
                    a_open = can_step(ax - (side_a == KEY_RIGHT and 1
                        or side_a == KEY_LEFT and -1 or 0),
                        ay - (side_a == KEY_DOWN and 1
                        or side_a == KEY_UP and -1 or 0), side_a)
                    if a_open and can_step(ax, ay, inward) then return side_a end
                end
                if b_open then
                    b_open = can_step(bx - (side_b == KEY_RIGHT and 1
                        or side_b == KEY_LEFT and -1 or 0),
                        by - (side_b == KEY_DOWN and 1
                        or side_b == KEY_UP and -1 or 0), side_b)
                    if b_open and can_step(bx, by, inward) then return side_b end
                end
            end
            return inward
        end
        if py <= 4 then return border_escape(KEY_RIGHT, KEY_LEFT, KEY_DOWN) end
        if py >= 116 then return border_escape(KEY_RIGHT, KEY_LEFT, KEY_UP) end
        if px <= 4 then return border_escape(KEY_DOWN, KEY_UP, KEY_RIGHT) end
        if px >= 140 then return border_escape(KEY_DOWN, KEY_UP, KEY_LEFT) end
        return route_fallback
    end
    -- Tile-center BFS is not precise enough at a two-tile door: the player's
    -- 12px body can occupy the correct 8px cell while its shoulder still
    -- clips the adjacent wall. Center on the runtime's known-safe top-left
    -- coordinate before taking the final boundary step.
    if (target_dir == 0 or target_dir == 2) and math.abs(ty - sy) <= 1 then
        -- If we crossed into the doorway lip off-center, the shoulders can
        -- block both horizontal corrections. Back into the room first, then
        -- center and make a clean second approach.
        if target_dir == 0 and (px < 70 or px > 74) and py < 4 then
            return KEY_DOWN
        elseif target_dir == 2 and (px < 70 or px > 74) and py > 116 then
            return KEY_UP
        end
        if px < 70 then return KEY_RIGHT end
        if px > 74 then return KEY_LEFT end
    elseif (target_dir == 1 or target_dir == 3) and math.abs(tx - sx) <= 1 then
        if target_dir == 3 and (py < 56 or py > 64) and px < 4 then
            return KEY_RIGHT
        elseif target_dir == 1 and (py < 56 or py > 64) and px > 140 then
            return KEY_LEFT
        end
        if py < 56 then return KEY_DOWN end
        if py > 64 then return KEY_UP end
    end
    if target == start then
        if target_dir == 4 then return 0 end
        if target_dir == 0 or target_dir == 2 then
            if px < 70 then return KEY_RIGHT end
            if px > 74 then return KEY_LEFT end
        else
            if py < 56 then return KEY_DOWN end
            if py > 64 then return KEY_UP end
        end
        return CARD_KEYS[target_dir + 1]
    end
    while prev[target] and prev[target] ~= start do target = prev[target] end
    local d = prevkey[target]
    local step = aligned_step(d, sx, sy, px, py, KEY_DOWN)
    if not can_step(px, py, step) then return immediate_border_escape(step) end
    return step
end

-- Keep signature choice out of the already dense frame loop.  This is still
-- pure controller policy: it reads the same public observations and returns
-- the same six-bit input mask, but keeps future kit experiments from hitting
-- Lua's 200-local limit in the rollout function.
function quintra_signature_keys(keys, target, aim, dx, dy, mp, mp_max,
    active_charge, waiting_star, frame, px, py, hp, threat)
    local period = (CLASS == 3) and 90 or (CLASS == 4) and 120 or 180
    local nearby = hostile_count_near(px, py, 32)
    local reach = math.max(math.abs(dx), math.abs(dy))

    -- Howl remains a player-facing clutch ward, but a generic agent cannot
    -- value its 30-frame opening better than the held Fang combo it breaks.
    -- Keep Wolfkin on A/Max Strike in comparable balance runs; all other
    -- signatures continue below through their measured threat policies.
    if ABILITY_POLICY == "smart" and CLASS == 0
        -- Howl is Wolfkin's committed answer to a required Sentinel, a
        -- Colossus inside the real Fang lane, or a genuine sealed swarm. A
        -- full-meter opening creates the authored eight-way burst and its
        -- short activation ward before the melee pilot has to establish
        -- sustained pressure. It is never spent in ordinary rooms or from
        -- across a boss arena.
        and (target.kind == 1
            or (SEALED ~= 0 and emu:read8(SEALED) ~= 0 and nearby >= 2
                and reach <= 32))
        and not waiting_star and active_charge == 0 and mp == mp_max
        and reach <= (target.giant ~= 0 and 48 or 64) then
        return KEY_B + aim
    elseif ABILITY_POLICY == "smart" and CLASS == 2
        and not waiting_star and active_charge == 0 and mp >= 2
        and (nearby >= 2 or reach <= 28) then
        return KEY_B + aim
    elseif ABILITY_POLICY == "smart" and CLASS == 1
        -- Stoneskin is not only a giant-fight clock. The fixed long-route
        -- replay can place the room-three Sentinel directly inside Tail
        -- Spike range; withholding Sauran's authored body/shot barrier there
        -- makes the pilot absorb a contact every iframe cycle while it tries
        -- to retreat through the boss. Restrict this extension to that
        -- sentinel's immediate body envelope, so ordinary small enemies do
        -- not consume the two-MP cooldown opportunistically.
        and (target.giant ~= 0 or (target.kind == 1 and reach <= 20))
        and not waiting_star
        and active_charge == 0 and mp >= 2
        and ((SAURAN_BODY_SHIELD_RANGE > 0 and reach <= SAURAN_BODY_SHIELD_RANGE)
            or (SAURAN_GIANT_SHIELD_PERIOD > 0
                and frame % SAURAN_GIANT_SHIELD_PERIOD == 0)) then
        -- B is two spells now (magic.c): a tap is Thunder (1 MP, sure
        -- strike + stun), a hold is Stoneskin (2 MP). The Sentinel's body
        -- envelope and a measured body range want the ward. The giant beat
        -- wants Thunder: spending every 2 MP on Stoneskin left a stage-2
        -- Colossus at 51/76 HP when Sauran died (#603). This beat cleared
        -- it only while a lagging hold happened to release as Thunder.
        b_ward_req = target.giant == 0 or (SAURAN_BODY_SHIELD_RANGE > 0
            and reach <= SAURAN_BODY_SHIELD_RANGE)
        return KEY_B + aim
    elseif ABILITY_POLICY == "smart" and CLASS == 1
        and target.giant == 0 and not waiting_star
        and SEALED ~= 0 and emu:read8(SEALED) ~= 0
        and hp <= 8 and reach <= 24
        and active_charge == 0 and mp >= 2 then
        -- A required mission room can leave the tank at four hearts while
        -- several bodies still own the only route. Spending the real
        -- cooldown shield here is the class-shaped survival choice; the old
        -- pilot conserved every charge for a distant Colossus, escaped the
        -- seal at one half-heart, then died to an optional Rope outside.
        b_ward_req = true; return KEY_B + aim
    -- A full meter is Picsean's authored Spirit Convergence moment.  Spend it
    -- as the first safe answer to a newly engaged giant instead of waiting
    -- for an unrelated global clock boundary; a player can make this same
    -- A+B choice at any point.  An imminent body/shooting lane is handled by
    -- Undertow immediately below.
    elseif ABILITY_POLICY == "smart" and CLASS == 3
        and target.giant ~= 0 and not waiting_star
        and active_charge == 0 and mp == mp_max
        and reach > 20 and threat == nil
        -- Hydra's mixed 1/2/3-speed streams are the one late boss where a
        -- full bar pays for several real Undertows better than an opening
        -- A+B. Every other giant retains the visible convergence opener.
        and target.pattern ~= 7 then
        if convergence_prime < 2 then
            convergence_prime = convergence_prime + 1
            return 0
        end
        convergence_prime = 0
        return KEY_A + KEY_B + aim
    -- Picsean's Tidal Wave is not only three broad bubbles: its authored
    -- Undertow barrier blocks bodies and hostile shots for 100 frames. In an imminent
    -- giant-body collision the controller spends that real B immediately,
    -- including at full MP. Frost Spider (pattern 3) is the exception: its
    -- first nearby blink has no shot yet, so preserve the same barrier for a
    -- real warning or body overlap rather than consuming it on cooldown.
    -- Spirit Convergence remains directly available to the player and is
    -- independently exercised by its cartridge contract.
    elseif ABILITY_POLICY == "smart" and CLASS == 3
        and target.giant ~= 0 and not waiting_star
        and active_charge == 0 and mp >= 2
        and (reach <= PICSEAN_GIANT_GUARD_RANGE
            -- Hydra's five 1/2/3-speed streams threaten the whole ranged
            -- lane before the 32px body is close. Undertow is the authored
            -- defensive answer; allow its visible read out to 72px for that
            -- pattern alone rather than turning every boss into a remote B.
            or (target.pattern == 7 and reach <= 72))
        and (threat ~= nil or reach <= 20)
        and not (target.pattern == 3 and threat == nil and reach > 20) then
        return KEY_B + aim
    -- At four half-hearts or below, use the same temporary barrier to get
    -- out of an ordinary body collision. The required room-3 Warden is the
    -- one proactive exception: its large body plus two escorts is now part
    -- of every critical route, so Picsean should spend its authored guard
    -- when that body actually closes instead of dying with a full meter.
    elseif ABILITY_POLICY == "smart" and CLASS == 3
        and target.giant == 0 and not waiting_star
        and active_charge == 0 and mp >= 2
        and ((hp <= 4 and reach <= 20)
            or (target.kind == 1 and RS ~= 0
                and current_room_is_warden()
                and reach <= 32)) then
        return KEY_B + aim
    elseif ABILITY_POLICY == "smart" and CLASS == 4
        and target.giant ~= 0 and not waiting_star
        and active_charge == 0 and mp >= 2 and reach <= 48 then
        return KEY_B + aim
    -- A charging Rope is the exact pre-Colossus threat where Stinger's
    -- narrow 48px line can fail. Spend Vespine's real fan here instead of
    -- conserving every B charge for the boss room.
    elseif ABILITY_POLICY == "smart" and CLASS == 4
        and target.giant == 0 and target.kind == 9 and not waiting_star
        and active_charge == 0 and mp >= 2 and reach <= 48 then
        return KEY_B + aim
    -- Vespine's repeated fan is valuable after the opening Colossus,
    -- especially in the Rope route, but it drains the meter before the
    -- opening Sentinel. Keep the player kit untouched and delay only this
    -- periodic pilot cadence until that boss has actually fallen.
    elseif ABILITY_POLICY == "smart" and CLASS ~= 1 and CLASS ~= 0
        and (CLASS ~= 4 or (RS ~= 0 and emu:read8(RS + 11) > 0))
        and target.kind ~= 10 and not waiting_star
        and active_charge == 0 and mp >= 2
        and not (target.giant ~= 0 and mp == mp_max)
        and frame % period == 0 then
        return KEY_B + aim
    elseif ABILITY_POLICY == "smart" and CLASS ~= 0
        and (CLASS ~= 4 or (RS ~= 0 and emu:read8(RS + 1) >= 3))
        and not waiting_star and active_charge == 0
        -- At critical health Sauran's last full meter belongs to Stoneskin,
        -- not the generic A+B transformation. A fixed Normal route caught
        -- him transforming at one half-heart in an open room, then dying to
        -- the optional body before he could take the door.
        and not (CLASS == 1 and hp <= 8)
        and mp == mp_max and frame % 600 == 599 then
        return 0
    elseif ABILITY_POLICY == "smart" and CLASS ~= 0
        and (CLASS ~= 4 or (RS ~= 0 and emu:read8(RS + 1) >= 3))
        and not waiting_star and active_charge == 0
        and not (CLASS == 1 and hp <= 8)
        and mp == mp_max and frame % 600 == 0 then
        return KEY_A + KEY_B + aim
    end
    convergence_prime = 0
    return keys
end

-- Giant tactics are isolated from the rollout loop so policy changes do not
-- consume its scarce local-variable budget. This remains a pure input choice:
-- it reads the live target and returns an ordinary button mask.
-- #1511: Harkstone, the stage-1 Colossus (spec 2026-12-16), is stone except
-- in the window after a breath landing, and a breath comes one landing in
-- five on Easy (seven otherwise). The generic giant orbit chased the core it
-- could see: it clanked on the shut stone (every third clank is a noise step;
-- a full meter turns the next jump on the hero), and was most often across
-- the room when a window opened, so one Easy hold spent 4,848 frames between
-- hits. This reads the cartridge's own state (hk_well, hk_window, hk_beat,
-- hk_dead, as CINDER_OPEN reads the Cinder Rex vent), counts the landings to
-- the next breath, waits beside that well out of every Floor Ripple arm, and
-- fires only while the core is open. Input policy only; QUINTRA_BOT_HARK=0
-- restores the generic giant policy.
HK_WELL_ADDR = tonumber(os.getenv("QUINTRA_HK_WELL_ADDR") or "0") or 0
HK_WINDOW_ADDR = tonumber(os.getenv("QUINTRA_HK_WINDOW_ADDR") or "0") or 0
HK_BEAT_ADDR = tonumber(os.getenv("QUINTRA_HK_BEAT_ADDR") or "0") or 0
HK_DEAD_ADDR = tonumber(os.getenv("QUINTRA_HK_DEAD_ADDR") or "0") or 0
HARK_POLICY = os.getenv("QUINTRA_BOT_HARK") ~= "0"
-- harkstone.c's wells: the core's anchor and the 6x6-tile statue box.
HK_ANCHOR_X, HK_ANCHOR_Y = {24, 96, 176}, {48, 32, 72}
HK_TX, HK_TY = {2, 11, 21}, {5, 3, 8}
HK_BODY = 48
HK_GAP = 4
hark_seen_well, hark_land_beat, hark_fields = nil, 0, {}
hark_active = false

-- A hero pose (player.x, player.y) the cartridge lets the hero stand on,
-- with its feet box clear of every well's statue box: an empty well is
-- where a jump lands, and a Choir echo stands in it.
function hark_pose_free(x, y)
    if x < 0 or y < 0 or x > QUINTRA_ARENA_W - 16 or y > QUINTRA_ARENA_H - 16 then
        return false
    end
    if pixel_feet_blocked(x, y) > 0 or pixel_body_obstacles(x, y) > 0 then return false end
    for k = 1, 3 do
        local bx, by = HK_TX[k] * 8, HK_TY[k] * 8
        if x + 13 >= bx - 2 and x + 2 < bx + HK_BODY + 2
            and y + 15 >= by - 2 and y + 8 < by + HK_BODY + 2 then
            return false
        end
    end
    return true
end

-- The Floor Ripple's cells (harkstone.c rip_cell) for every well: a cross,
-- two tiles wide, out to five tiles from the statue box. A pose waits
-- through landings at the other wells too, so it keeps off all of them;
-- a walk may cross them.
hark_rip = nil
function hark_on_ripple(x, y)
    if not hark_rip then
        hark_rip = {}
        for k = 1, 3 do
            local tx, ty = HK_TX[k], HK_TY[k]
            for r = 1, 5 do
                for half = 0, 1 do
                    hark_rip[#hark_rip + 1] = {tx + 2 + half, ty - r}
                    hark_rip[#hark_rip + 1] = {tx + 2 + half, ty + 5 + r}
                    hark_rip[#hark_rip + 1] = {tx - r, ty + 2 + half}
                    hark_rip[#hark_rip + 1] = {tx + 5 + r, ty + 2 + half}
                end
            end
        end
    end
    for _, c in ipairs(hark_rip) do
        if x + 13 >= c[1] * 8 and x + 2 < c[1] * 8 + 8
            and y + 15 >= c[2] * 8 and y + 8 < c[2] * 8 + 8 then
            return true
        end
    end
    return false
end

-- The firing poses beside well k (1-based), HK_GAP px off its statue box and
-- in line with its outer columns or rows: the Floor Ripple's arms are the
-- box's two centre tiles (harkstone.c rip_cell), and rip_touch tests the
-- feet box. The whole box takes a hit (box_hit), so an outer lane is a lane.
function hark_poses(k)
    local bx, by = HK_TX[k] * 8, HK_TY[k] * 8
    local south, north = by + HK_BODY - 8 + HK_GAP, by - 16 - HK_GAP
    local west, east = bx - 14 - HK_GAP, bx + HK_BODY - 1 + HK_GAP
    return {
        {bx + 31, south, KEY_UP}, {bx, south, KEY_UP},
        {bx + 31, north, KEY_DOWN}, {bx, north, KEY_DOWN},
        {west, by, KEY_RIGHT}, {west, by + 26, KEY_RIGHT},
        {east, by, KEY_LEFT}, {east, by + 26, KEY_LEFT},
    }
end

-- Breadth-first distances to (gx, gy) over a 4 px lattice of free poses,
-- cached per goal: the statue boxes are not in the room tilemap, so the
-- tile BFS (target_step) would walk into a standing stone.
function hark_field(gx, gy)
    local key = gx * 1024 + gy
    local field = hark_fields[key]
    if field then return field end
    field = {}
    local qi, qj, head = {0}, {0}, 1
    field[0] = 0
    while head <= #qi do
        local i, j = qi[head], qj[head]; head = head + 1
        local d = field[i * 256 + j]
        for n = 1, 4 do
            local ni, nj = i + CARD_DX[n], j + CARD_DY[n]
            local nk = ni * 256 + nj
            if field[nk] == nil and math.abs(ni) < 64 and math.abs(nj) < 64 then
                local x, y = gx + ni * 4, gy + nj * 4
                if hark_pose_free(x, y)
                    and hark_pose_free(gx + i * 4 + CARD_DX[n] * 2, gy + j * 4 + CARD_DY[n] * 2) then
                    field[nk] = d + 1
                    qi[#qi + 1], qj[#qj + 1] = ni, nj
                else
                    field[nk] = false
                end
            end
        end
    end
    hark_fields[key] = field
    return field
end

-- One step of the hero toward pose (gx, gy) along the cached field. The
-- hero is rarely on a lattice node, so it heads for the nearby node with the
-- shortest way on (steps to the goal plus pixels to the node): the margin
-- round a statue box holds no node, and a hero standing in it still finds one.
function hark_walk(px, py, gx, gy)
    if math.abs(gx - px) <= 1 and math.abs(gy - py) <= 1 then return 0 end
    local field = hark_field(gx, gy)
    local fi, fj = math.floor((px - gx) / 4), math.floor((py - gy) / 4)
    local bi, bj, best = nil, nil, nil
    for r = 1, 6 do
        for i = fi - r, fi + 1 + r do
            for j = fj - r, fj + 1 + r do
                local d = field[i * 256 + j]
                if d then
                    local cost = d * 4 + math.abs(gx + i * 4 - px) + math.abs(gy + j * 4 - py)
                    if not best or cost < best then bi, bj, best = i, j, cost end
                end
            end
        end
        if bi then break end
    end
    local nx, ny = gx, gy
    if bi then
        nx, ny = gx + bi * 4, gy + bj * 4
        local d = field[bi * 256 + bj]
        if nx == px and ny == py and d > 0 then
            -- On the node: on to a neighbour one step nearer.
            for n = 1, 4 do
                local m = field[(bi + CARD_DX[n]) * 256 + (bj + CARD_DY[n])]
                if m and m < d then return CARD_KEYS[n] end
            end
        end
    end
    local h = nx > px and KEY_RIGHT or KEY_LEFT
    local v = ny > py and KEY_DOWN or KEY_UP
    local hx, vy = math.abs(nx - px), math.abs(ny - py)
    if hx >= vy and hx > 0 and can_step(px, py, h) then return h end
    if vy > 0 and can_step(px, py, v) then return v end
    if hx > 0 and can_step(px, py, h) then return h end
    return 0
end

-- The well (0-based) whose landing opens next: w itself while it is open.
-- A breath is every period-th landing (harkstone.c BREATH_EVERY: hk_beat
-- counts landings and the core opens on 0), and a quiet stone steps the
-- wells in turn, so the next breath lands (period - beat) % period wells on.
-- A full noise meter sends a jump at the hero instead; the next landing
-- re-reads. One landing in 2 on Easy, 4 on Normal (#1657: 3); Boss Rush is
-- 3 (HK_BREATH_EVERY_RUSH), but this bot plays the campaign only.
function hark_goal_well(w, open)
    if hark_seen_well ~= w then
        hark_seen_well, hark_land_beat = w, emu:read8(HK_BEAT_ADDR)
    end
    if open then return w end
    local period = EASY and 2 or 4
    local n = (period - hark_land_beat) % period
    if n == 0 then n = period end
    return (w + n) % 3
end

function hark_keys(target, px, py, frame)
    hark_active = false
    if not HARK_POLICY or HK_WELL_ADDR == 0 or HK_BEAT_ADDR == 0 then return nil end
    local w = emu:read8(HK_WELL_ADDR)
    if w > 2 or emu:read8(HK_DEAD_ADDR) ~= 0 then return nil end
    if target.x ~= HK_ANCHOR_X[w + 1] or target.y ~= HK_ANCHOR_Y[w + 1] then return nil end
    hark_active = true
    local open = emu:read8(HK_WINDOW_ADDR) > 0
    local k = hark_goal_well(w, open)
    -- The nearest free pose beside well k.
    local best, best_d = nil, 0x7FFF
    for _, p in ipairs(hark_poses(k + 1)) do
        if hark_pose_free(p[1], p[2]) and not hark_on_ripple(p[1], p[2]) then
            local d = math.abs(p[1] - px) + math.abs(p[2] - py)
            if d < best_d then best, best_d = p, d end
        end
    end
    if not best then return nil end
    local step = hark_walk(px, py, best[1], best[2])
    if open and k == w and best_d <= 6 then
        -- In the lane: strike on alternate frames for a fresh A edge.
        return (frame % 2 == 0) and (KEY_A + best[3]) or best[3]
    end
    return step
end

-- #1505: the Frost Wyrm (stage 4, pattern 3). Its 80px body is armour and
-- lunges down to the row the hero stood on at the tell; only the jaws (the
-- head's 32 columns) bite, so the pilot steps clear of them at the tell
-- (and of the breath's fan),
-- then shoots up from under the stuck head. It waits mid-room, swaying 8px
-- every 32 frames off an icicle's mark, and shoots the throat while the
-- wyrm inhales. In the whiteout only the eyes show: stand just south of
-- where the body would surface round them and shoot up. Mirrors
-- run_pyboy_checkpoints.wyrm_action. nil when the wyrm is not live.
function wyrm_combat_keys(px, py, frame)
    if WY_MODE == 0 or target_wyrm_live() == false then return nil end
    local gx, gy, fire
    if WY_IC_T ~= 0 and wyrm_on_mark(px + 8, py + 12) then
        -- On a mark (from Act II in a row): wyrm_mark_step (#1628).
        return wyrm_mark_step(px, py)
    end
    if emu:read8(WY_SUNK) ~= 0 then
        gx = emu:read8(WY_EYE_X) - 1
        gy = emu:read8(WY_EYE_Y) + 16
        fire = true
    else
        local bx, by = emu:read8(WY_TX) * 8, emu:read8(WY_TY) * 8
        local m = emu:read8(WY_MODE)
        -- Only the jaws bite (body px 24..56): step clear at the tell.
        if m == 2 or m == 3 or m == 8 then
            if px + 13 >= bx + 20 and px + 2 < bx + 60 then
                return (px + 8 < bx + 40) and KEY_LEFT or KEY_RIGHT
            end
            return 0          -- clear of the jaws: hold until the lunge lands
        end
        gx = bx + 32
        if emu:read8(WY_OPEN) ~= 0 or m == 6 then
            gy, fire = by + 44, true
        else
            gy, fire = 72, false
            gx = gx + ((math.floor(frame / 32) % 2 == 0) and -8 or 8)
        end
    end
    if gy > QUINTRA_ARENA_H - 24 then gy = QUINTRA_ARENA_H - 24 end
    if fire and math.abs(px - gx) <= 10 and py >= gy - 4 and frame % 2 == 0 then
        return KEY_A + KEY_UP
    end
    if py < gy - 2 and can_step(px, py, KEY_DOWN) then return KEY_DOWN end
    if py > gy + 6 and can_step(px, py, KEY_UP) then return KEY_UP end
    if px < gx - 2 and can_step(px, py, KEY_RIGHT) then return KEY_RIGHT end
    if px > gx + 2 and can_step(px, py, KEY_LEFT) then return KEY_LEFT end
    return 0
end

-- #1628: the step off the icicle marks, as run_pyboy_checkpoints
-- wyrm_mark_step. A step was clear only 12 px from every mark (the cart
-- hits within 8), so with Act II+'s two aimed icicles 16 px apart on the
-- hero's row Down failed and the pilot took Up, into the stuck head's
-- body, where the cart holds it on the mark until the icicle falls. Only
-- walkable steps count (the room, and the body while it stands); of those
-- the first that leaves every hit box, else the one ending farthest off.
WYRM_MARK_STEPS = {
    {KEY_DOWN, 0, 1}, {KEY_UP, 0, -1}, {KEY_RIGHT, 1, 0}, {KEY_LEFT, -1, 0},
    {KEY_DOWN + KEY_RIGHT, 1, 1}, {KEY_DOWN + KEY_LEFT, -1, 1},
    {KEY_UP + KEY_RIGHT, 1, -1}, {KEY_UP + KEY_LEFT, -1, -1},
}

function wyrm_pose_ok(x, y)
    if x < 0 or y < 0 or x > QUINTRA_ARENA_W - 16 or y > QUINTRA_ARENA_H - 16 then
        return false
    end
    if pixel_feet_blocked(x, y) ~= 0 or pixel_body_obstacles(x, y) ~= 0 then return false end
    if emu:read8(WY_SUNK) == 0 then
        -- frost_wyrm.c hero_in: the standing body (drawn to VRAM only).
        local bx, by = emu:read8(WY_TX) * 8, emu:read8(WY_TY) * 8
        if not (x + 13 < bx or x + 2 >= bx + 80 or y + 15 < by or y + 8 >= by + 48) then
            return false
        end
    end
    return true
end

function wyrm_mark_step(px, py)
    local best, best_d = nil, -1
    for i = 1, #WYRM_MARK_STEPS do
        local s = WYRM_MARK_STEPS[i]
        local sx, sy = s[2] * 12, s[3] * 12
        if wyrm_pose_ok(px + sx // 2, py + sy // 2) and wyrm_pose_ok(px + sx, py + sy) then
            local d = 999
            for k = 0, 2 do
                if emu:read8(WY_IC_T + k) ~= 0 then
                    local m = math.max(math.abs(px + 8 + sx - emu:read8(WY_IC_X + k)),
                                       math.abs(py + 12 + sy - emu:read8(WY_IC_Y + k)))
                    if m < d then d = m end
                end
            end
            if d >= 10 then return s[1] end
            if d > best_d then best, best_d = s[1], d end
        end
    end
    return best or KEY_DOWN
end

function wyrm_on_mark(cx, cy)
    for k = 0, 2 do
        if emu:read8(WY_IC_T + k) ~= 0
            and math.abs(cx - emu:read8(WY_IC_X + k)) < 12
            and math.abs(cy - emu:read8(WY_IC_Y + k)) < 12 then
            return true
        end
    end
    return false
end

function target_wyrm_live()
    return emu:read8(WY_DEAD) == 0
end

-- #1575: Bogheart (stage 5, pattern 4). Its bark is armour and each beat
-- thumps the rows at its foot, so the pilot waits below the ring and steps
-- in under the valve while it is open (the slack, or a gasp), leaving the
-- ring on the swell. A ripe sap bladder is burst first, crossing below the
-- ring and climbing once lined up; spore marks are stepped off. Mirrors
-- run_pyboy_checkpoints.bog_action. nil when the heart is not live.
function bog_on_mark(cx, cy)
    for k = 0, 2 do
        if emu:read8(BOG_SP_T + k) ~= 0
            and math.abs(cx - emu:read8(BOG_SP_X + k)) < 12
            and math.abs(cy - emu:read8(BOG_SP_Y + k)) < 12 then
            return true
        end
    end
    return false
end

-- #1575: the walkable way (eight, 14 px out) that ends farthest from every
-- spore mark: not into a wall (centre x 16..208, y 20..124), nor up into
-- the bark (run_pyboy_checkpoints.bog_spore_step).
-- In its own block: the main chunk is at Lua 5.4's 200-local limit.
do
local BOG_STEPS = {
    {KEY_DOWN, 0, 1}, {KEY_LEFT, -1, 0}, {KEY_RIGHT, 1, 0}, {KEY_UP, 0, -1},
    {KEY_DOWN + KEY_LEFT, -1, 1}, {KEY_DOWN + KEY_RIGHT, 1, 1},
    {KEY_UP + KEY_LEFT, -1, -1}, {KEY_UP + KEY_RIGHT, 1, -1}}
function bog_spore_step(cx, cy, vx, foot_y)
    local best, best_d = KEY_DOWN, -1
    for _, s in ipairs(BOG_STEPS) do
        local x, y = cx + 14 * s[2], cy + 14 * s[3]
        if x >= 16 and x <= 208 and y >= 20 and y <= 124
                and not (math.abs(x - vx) < 48 and y < foot_y + 12) then
            local d = 9999
            for k = 0, 2 do
                if emu:read8(BOG_SP_T + k) ~= 0 then
                    local e = math.max(math.abs(x - emu:read8(BOG_SP_X + k)),
                                       math.abs(y - emu:read8(BOG_SP_Y + k)))
                    if e < d then d = e end
                end
            end
            if d > best_d then best, best_d = s[1], d end
        end
    end
    return best
end
end

function bog_combat_keys(target, px, py, frame)
    if BOG_MODE == 0 or emu:read8(BOG_DEAD) ~= 0 then return nil end
    local cx, cy = px + 8, py + 12
    if bog_on_mark(cx, cy) then
        return bog_spore_step(cx, cy, target.x + 4, target.y + 13)
    end
    local m, open = emu:read8(BOG_MODE), emu:read8(BOG_OPEN) ~= 0
    local vx = target.x + 4
    local foot_y = target.y + 13
    local safe_y = foot_y + 24
    local in_ring = py < safe_y - 4 and cx >= vx - 56 and cx <= vx + 56
    if m == 1 and not open and in_ring then return KEY_DOWN end
    local gx, gy, fire
    local best, best_d = nil, 9999
    if m ~= 3 then
        for k = 0, 3 do
            if emu:read8(BOG_BL + k) >= 3 then
                local bx, by = emu:read8(BOG_BL_X + k) * 8, emu:read8(BOG_BL_Y + k) * 8
                local d = math.abs(bx - px) + math.abs(by - py)
                if d < best_d then best, best_d = {bx, by}, d end
            end
        end
    end
    if best then
        gx, gy, fire = best[1], best[2] + 18, true
        if math.abs(px - gx) > 10 and gy < safe_y then gy = safe_y end
    elseif open then
        gx, gy, fire = vx - 8, foot_y, true
    else
        gx, gy, fire = vx - 8, safe_y, false
        if m ~= 1 then gx = gx + ((math.floor(frame / 32) % 2 == 0) and -8 or 8) end
    end
    if fire and math.abs(px - gx) <= 6 and math.abs(py - gy) <= 10 and frame % 2 == 0 then
        return KEY_A + KEY_UP
    end
    if math.abs(py - gy) <= 8 and math.abs(px - gx) > 2 then
        local k = (px < gx) and KEY_RIGHT or KEY_LEFT
        if can_step(px, py, k) then return k end
    end
    if py < gy - 2 and can_step(px, py, KEY_DOWN) then return KEY_DOWN end
    if py > gy + 2 and can_step(px, py, KEY_UP) then return KEY_UP end
    if px < gx - 2 and can_step(px, py, KEY_RIGHT) then return KEY_RIGHT end
    if px > gx + 2 and can_step(px, py, KEY_LEFT) then return KEY_LEFT end
    return 0
end

function quintra_giant_combat_keys(target, dx, dy, aim, held_style, frame, px, py)
    if target.pattern == 3 then
        local w = wyrm_combat_keys(px, py, frame)
        if w then return w end
    end
    if target.pattern == 4 then
        local b = bog_combat_keys(target, px, py, frame)
        if b then return b end
    end
    local adx, ady = math.abs(dx), math.abs(dy)
    local reach = (adx > ady) and adx or ady
    local offaxis = (aim == KEY_UP or aim == KEY_DOWN) and adx or ady
    local giant_mode = GIANT_POLICY
    if giant_mode == "classwise" then
        giant_mode = (held_style == "claw") and "baseline"
            or (held_style == "lunge" and CLASS == 1) and "pulse_fire"
            or (held_style == "lunge" and CLASS ~= 4) and "orbit_fire"
            or (held_style == "flail" or held_style == "spear") and "orbit_fire"
            or (held_style == "ranged" and CLASS == 0) and "orbit_fire"
            or (CLASS == 1 or CLASS == 2 or CLASS == 3 or CLASS == 4)
                and "orbit_fire" or "baseline"
    end
    local giant_retreat = GIANT_RETREAT_RANGE
    local giant_fire_range = 48
    local giant_fire_cadence = GIANT_FIRE_CADENCE
    local giant_orbit_floor = GIANT_RETREAT_RANGE_ENV and giant_retreat or 36
    if held_style == "spear" then
        giant_retreat, giant_fire_range, giant_orbit_floor = 52, 80, 52
        if CLASS == 3 and target.pattern == 4 then
            -- Mire's mixed-speed scatter punishes the generic spear buffer:
            -- the pilot was still walking toward the core on every
            -- orbit-fire beat and needed a Phoenix revive merely to leave it
            -- at 20 HP. Picsean can use the full 88px Astral lane, so keep a
            -- real outer reset before committing another thrust.
            giant_retreat, giant_fire_range, giant_orbit_floor = 64, 88, 60
            giant_fire_cadence = 2
        end
    elseif held_style == "claw" and CLASS == 0 then
        if GIANT_RETREAT_RANGE_ENV == nil then
            giant_retreat, giant_orbit_floor = 24, 24
        else
            giant_orbit_floor = giant_retreat
        end
        -- Fang Stab now has a real 64px physical lane. Keep the proven
        -- no-contact buffer, but stop routing the pilot through the outer
        -- third of a legal sword line just to stand at the old 48px cap.
        giant_fire_range = 64
        if os.getenv("QUINTRA_BOT_GIANT_FIRE_CADENCE") == nil then giant_fire_cadence = 3 end
    elseif held_style == "claw" and CLASS == 2 then
        if GIANT_RETREAT_RANGE_ENV == nil then giant_retreat, giant_orbit_floor = 32, 32 end
    elseif held_style == "ranged" and CLASS == 2 then
        -- Featherbarb can damage a Colossus across the viewport. Crystal's
        -- 224px arena makes the old 48px firing cap needlessly walk Corvin
        -- back into the warping core after he has established a clean lane.
        -- Hold a readable midrange orbit and use the weapon's actual reach;
        -- this is input policy only, with the cartridge's cadence/damage
        -- unchanged. Keep the environment knob authoritative for sweeps.
        if GIANT_RETREAT_RANGE_ENV == nil then
            giant_retreat, giant_orbit_floor = 56, 56
        else
            giant_orbit_floor = giant_retreat
        end
        giant_fire_range = 96
        if os.getenv("QUINTRA_BOT_GIANT_FIRE_CADENCE") == nil then
            giant_fire_cadence = 2
        end
    elseif CLASS == 3 then
        if GIANT_RETREAT_RANGE_ENV == nil then
            -- BubbleBolt crosses a room, so Picsean need not trade body
            -- contact for damage. The rebuilt fixed replay survives seven
            -- bosses at this 56px lane versus dying after two at 40px; it is
            -- a controller-spacing correction only, not a character buff.
            giant_retreat, giant_orbit_floor = 56, 56
        else
            giant_orbit_floor = giant_retreat
        end
        -- BubbleBolt crosses the full viewport, while Frost Spider's blink
        -- intentionally reappears 44px away. Treating Picsean like a
        -- short-range orbit fighter made the pilot spend each post-blink
        -- recovery walking back into the web instead of holding a safe,
        -- readable firing lane. This affects only that announced pattern;
        -- other giants keep Picsean's closer barrier-oriented spacing.
        if held_style == "ranged" and target.pattern == 3 then
            giant_retreat, giant_orbit_floor = 32, 32
            giant_fire_range, giant_fire_cadence = 72, 2
        -- Mire's six mixed-speed shots punish a close body-orbit differently
        -- from Spider's readable four-lane web.  BubbleBolt reaches across
        -- the room, so establish a genuinely distant lane before firing
        -- instead of spending every second input correcting scatter pressure.
        -- The cartridge still owns all damage, cadence, and collision; this
        -- only makes the offline pilot use Picsean's authored range.
        elseif held_style == "ranged" and target.pattern == 4 then
            -- A 72px reset cannot always exist once the moving 24px boss and
            -- arena edge share an axis.  Forty-eight is outside the dense
            -- body/scatter knot while leaving a real cardinal firing lane.
            giant_retreat, giant_orbit_floor = 52, 48
            giant_fire_range, giant_fire_cadence = 96, 2
        -- Hydra launches five mixed-speed bubbles, but Picsean's BubbleBolt
        -- reaches across the entire room.  Keep the pilot outside the
        -- crossfire instead of treating this ranged duel like a body-orbit:
        -- it can still attack from the established 96px lane and only needs
        -- to sidestep if the boss closes the gap.
        elseif held_style == "ranged" and target.pattern == 7 then
            giant_retreat, giant_orbit_floor = 56, 56
            giant_fire_range, giant_fire_cadence = 96, 2
        end
    elseif held_style == "lunge" and CLASS == 1 then
        if GIANT_RETREAT_RANGE_ENV == nil then
            -- Tail Spike owns a real 48px lane. Holding only a 40px reset
            -- asked the tank to trade the outer edge of that strike for
            -- repeated giant contact; the fixed opening seed now clears its
            -- 200-HP Colossus alive at the authored 48px buffer.
            giant_retreat, giant_orbit_floor = 48, 48
        else
            giant_orbit_floor = giant_retreat
        end
        giant_fire_range = 52
        if os.getenv("QUINTRA_BOT_GIANT_FIRE_CADENCE") == nil then giant_fire_cadence = 2 end
    elseif held_style == "lunge" and CLASS == 4 then
        if os.getenv("QUINTRA_BOT_GIANT_FIRE_CADENCE") == nil then giant_fire_cadence = 2 end
    elseif held_style == "flail" or (held_style == "lunge" and CLASS ~= 4) then
        if GIANT_RETREAT_RANGE_ENV == nil then giant_retreat = 28 end
    end
    local retreat = (aim == KEY_UP and KEY_DOWN)
        or (aim == KEY_DOWN and KEY_UP)
        or (aim == KEY_LEFT and KEY_RIGHT) or KEY_LEFT
    if DEBUG and target.pattern == 2 and frame % 60 == 0 then
        debug_log(string.format(
            "BOTCINDER f=%d open=%d pos=%d,%d target=%d,%d hp=%d reach=%d off=%d",
            frame, CINDER_OPEN ~= 0 and emu:read8(CINDER_OPEN) or 255,
            px, py, target.x, target.y, target.hp, reach, offaxis))
    end
    if target.pattern == 2 and (CINDER_OPEN ~= 0 or KILN_ON ~= 0)
        and not cinder_open() then
        -- The five Kilnbacks and Cinder Rex are furnace armor until their
        -- bright recovery vent opens. Preserve projectiles/MP and circle the
        -- formation at a real ranged buffer instead of attacking the hidden
        -- logical anchor or walking into a rendered body that cannot be hurt.
        local round = kiln_round_step(px, py)
        if round then return round end
        if reach < 72 and can_step(px, py, retreat) then return retreat end
        return giant_orbit_step(px, py, aim, retreat)
    elseif target.pattern == 2 and (CINDER_OPEN ~= 0 or KILN_ON ~= 0) then
        -- The vent peels toward the champion for a short punish beat. Commit
        -- the actual held weapon to that moving anchor while it is targetable;
        -- generic orbit correction used to spend the whole window sidestepping.
        local round = kiln_round_step(px, py)
        if round then return round end
        if offaxis <= 6 and reach <= 112 then return KEY_A + aim end
        return KEY_A + target_step(px, py, target.x, target.y, aim, 10)
    elseif held_style == "lunge" and CLASS == 1 and reach < SAURAN_GIANT_ESCAPE_RANGE then
        return retreat
    elseif CLASS == 3 and target.pattern == 4
        and reach < giant_orbit_floor then
        -- A scatter wave can force either BubbleBolt or an acquired Astral
        -- Spear to orbit forever if the pilot keeps attacking from inside it.
        -- Gain distance first; orbit only when the direct escape edge is
        -- physically blocked.
        return can_step(px, py, retreat)
            and retreat or giant_orbit_step(px, py, aim, retreat)
    elseif target.giant ~= 0 and giant_mode ~= "baseline" and reach < giant_orbit_floor then
        local orbit = giant_orbit_step(px, py, aim, retreat)
        if giant_mode == "pulse_fire" then
            return (frame % SAURAN_GIANT_PULSE_PERIOD == 0) and (KEY_A + aim) or retreat
        end
        return (giant_mode == "orbit_fire" and frame % giant_fire_cadence == 0)
            and (KEY_A + aim) or orbit
    elseif reach < giant_retreat then
        return retreat
    elseif held_style == "claw" and CLASS == 0
        and reach <= giant_fire_range and offaxis > 5 then
        -- Do not combine an off-axis correction with A: the D-pad would aim
        -- the physical Fang past a Serpent while also walking Wolfkin toward
        -- its rotating cross. Establish the real cardinal lane first, then
        -- use the attack/retreat beat below.
        return target_step(px, py, target.x, target.y, aim, 6)
    elseif held_style == "claw" and CLASS == 0
        and reach <= giant_fire_range and offaxis <= 5 then
        -- D-pad direction both aims and moves. Holding A+toward boss at a
        -- perfectly valid 24..64px Fang lane walked Wolfkin into the body on
        -- every attack frame. Pair one aimed strike with one outward step:
        -- it keeps the real sword lane, preserves the normal 24-frame weapon
        -- cadence, and still lets a moving Colossus close the gap honestly.
        return (frame % 2) == 0 and (KEY_A + aim) or retreat
    elseif reach <= giant_fire_range and offaxis <= 5 then
        return KEY_A + aim
    end
    local giant_route_tiles = held_style == "spear" and 10
        or held_style == "flail" and 6 or 5
    return KEY_A + target_step(px, py, target.x, target.y, aim, giant_route_tiles)
end

-- The power-on lore intro (SCREEN_INTRO) and title attract mode sit between
-- power-on and the class selector, so one fixed START no longer always lands
-- on CLASS_SELECT. Press START like a player until the selector is up.
-- Optional stage slice: QUINTRA_BOT_WARP_STAGE=1..9 enters the title's
-- "rift spiral" code (UP RIGHT DOWN LEFT RIGHT UP LEFT DOWN B A), picks that
-- stage in the Rift Index and lets the cartridge apply its own stage-ready
-- build. Pure controller input; no RAM writes.
WARP_STAGE = tonumber(os.getenv("QUINTRA_BOT_WARP_STAGE") or "")
function quintra_boot_to_class_select()
    if WARP_STAGE and LS ~= 0 then
        for _ = 1, 30 do
            if emu:read8(LS) == 1 then break end
            tap(KEY_START)
            for _ = 1, 30 do tick(0) end
        end
        for _ = 1, 20 do tick(0) end
        for _, key in ipairs({KEY_UP, KEY_RIGHT, KEY_DOWN, KEY_LEFT, KEY_RIGHT,
                KEY_UP, KEY_LEFT, KEY_DOWN, KEY_B, KEY_A}) do
            tap(key)
            for _ = 1, 6 do tick(0) end
        end
        -- The grid (#1815) is drawn behind a black veil; a key sent meanwhile
        -- is lost. RIGHT goes through the nine stages in order.
        for _ = 1, 60 do tick(0) end
        for _ = 2, WARP_STAGE do
            tap(KEY_RIGHT)
            for _ = 1, 8 do tick(0) end
        end
        tap(KEY_A)
        for _ = 1, 40 do tick(0) end
        if emu:read8(LS) == 2 then return end
    end
    tap(KEY_START)
    for _ = 1, 40 do tick(0) end
    if LS == 0 then return end
    for _ = 1, 30 do
        if emu:read8(LS) == 2 then return end
        tap(KEY_START)
        for _ = 1, 30 do tick(0) end
    end
end

-- A new run opens on the stage-1 foyer vignette before the first live room.
-- Wait for a live room with a living hero, skipping a vignette with A.
function quintra_wait_live_room()
    if LS == 0 or PL == 0 then return end
    for wait = 1, 900 do
        local screen = emu:read8(LS)
        if screen == 5 and emu:read8(PL + 2) ~= 0 then return end
        -- A skips a vignette; START would carry into the room as a Map press.
        if screen == 6 and wait % 60 == 0 then tap(KEY_A) else tick(0) end
    end
end

-- Boot, choose a class, start a fresh run.
-- RUN varies title-idle entropy. Confirm every champion at the same cartridge
-- loop counter: cursor redraws have class-dependent cost, so fixed host-frame
-- padding only looked fair while silently producing five different seeds.
-- BOOT_EXTRA narrows an entropy-dependent failure without touching cartridge
-- RNG or game state: it is literally extra title-idle time a player could wait.
if not RESUME_STATE then
    for _ = 1, (120 + RUN * 37 + BOOT_EXTRA) do tick(0) end
    quintra_boot_to_class_select()
    local select_base = FC ~= 0 and read16(FC) or 0
    for _ = 1, CLASS do
        tap(KEY_DOWN)
        for _ = 1, 12 do tick(0) end
    end
    if EASY then tap(KEY_SELECT) end
    if DEBUG then
        debug_log(string.format("BOTBOOT class=%d easy=%d select_frame=%d screen=%d target=%s",
            CLASS, EASY and 1 or 0, FC ~= 0 and read16(FC) or 0,
            LS ~= 0 and emu:read8(LS) or 255,
            TARGET_FRAME and tostring(TARGET_FRAME) or "-"))
    end
    if FC ~= 0 and TARGET_FRAME then
        -- run_init_enter seeds the run from this exact pre-confirm loop frame.
        -- Absolute alignment—not a delay relative to class-select entry—is what
        -- makes a saved controller trace genuinely reproducible across launches.
        while read16(FC) ~= TARGET_FRAME do tick(0) end
    elseif FC ~= 0 then
        local confirm_at = (select_base + 160) % 65536
        while read16(FC) ~= confirm_at do tick(0) end
    else
        -- Compatibility fallback for an old linker map.
        for _ = 1, ((4 - CLASS) * 16) do tick(0) end
    end
    if DEBUG then
        debug_log(string.format("BOTALIGN class=%d frame=%d screen=%d",
            CLASS, FC ~= 0 and read16(FC) or 0, LS ~= 0 and emu:read8(LS) or 255))
    end
    tap(KEY_A)
    if TARGET_FRAME and LS ~= 0 and PL ~= 0 then
        -- Synchronize to the first actually playable room. run_init/procgen gives
        -- the hero 60 visible entry iframes; reading them makes the exact replay
        -- independent of title/class/room rendering cost while remaining pure
        -- controller input. A bounded wait turns a boot regression into a normal
        -- failed trial instead of hanging the host.
        ready_wait = 0
        while ready_wait < 120
            and (emu:read8(LS) ~= 5 or emu:read8(PL + 2) == 0
                or emu:read8(PL + 15) == 0) do
            tick(0)
            ready_wait = ready_wait + 1
        end
        while ready_wait < 180 and emu:read8(PL + 15) > READY_IFRAMES do
            tick(0)
            ready_wait = ready_wait + 1
        end
    else
        for _ = 1, 45 do tick(0) end
    end
    quintra_wait_live_room()
    -- A fresh boot honours the hold too, after its first live room: the
    -- seed is already drawn, so each hold is a different trajectory over
    -- the same map (test_miniboss_escorts, #953).
    for _ = 1, RESUME_HOLD do tick(0) end
else
    for _ = 1, RESUME_HOLD do tick(0) end
    if DEBUG then
        debug_log(string.format("BOTRESUME class=%d frame=%d screen=%d room=%d",
            CLASS, FC ~= 0 and read16(FC) or 0,
            LS ~= 0 and emu:read8(LS) or 255,
            RS ~= 0 and emu:read8(RS + 1) or 255))
    end
end
-- GAME OVER clears/reuses run_state before the final CSV write. Snapshot the
-- real initialized seed now so a fatal row remains replayable rather than
-- falsely looking like title-screen entropy or memory corruption.
RUN_SEED_SNAPSHOT = RS ~= 0 and (emu:read8(RS + 2)
    + emu:read8(RS + 3) * 256
    + emu:read8(RS + 4) * 65536
    + emu:read8(RS + 5) * 16777216) or 0
if DEBUG then
    debug_log(string.format("BOTSTART class=%d frame=%d screen=%d",
        CLASS, FC ~= 0 and read16(FC) or 0, LS ~= 0 and emu:read8(LS) or 255))
end
if DASH_SELFTEST then
    -- Read-only policy contract for a geometry that procedural play may not
    -- happen to reproduce after a boss movement rewrite. This invokes the
    -- same live collision helper on the loaded cartridge map and records the
    -- ordinary D-pad answer; it never writes position, HP, entities, or RNG.
    debug_log(string.format("BOTDASHSELFTEST dir=%02X",
        quintra_giant_body_dash_dir(72, 7, {x=72, y=24}, KEY_UP)))
end

-- Human-skill model and per-stage balance log; see quintra_human_model.lua.
if os.getenv("QUINTRA_BOT_SKILL") or os.getenv("QUINTRA_STAGELOG_OUT") then
    local here = debug.getinfo(1, "S").source:match("^@(.*/)") or "./"
    dofile(os.getenv("QUINTRA_HUMAN_MODEL") or (here .. "quintra_human_model.lua"))
    QH_BEGIN()
end
local frames, max_room, last_hp, damage_taken, giant_overlap_damage, min_hp = 0, 0, 0, 0, 0, 255
local min_giant_hp = 255
local boss_start_frame, boss_start_beaten = -1, 0
local boss_attempts, boss_attempt_frames, boss_clear_frames = 0, 0, 0
-- Semicolon-separated at CSV write time: one elapsed-frame value for every
-- actual stage-boss kill. Keeping it in the host observer gives balance
-- analysis per-encounter timing without changing cartridge RAM or pacing.
local boss_clear_durations = {}
local last_damage_source = 255 -- enemy id, 254=hazard, 253=unresolved hostile
-- Keep the fatal-event context outside the main local scope: mGBA Lua caps
-- the number of locals in this controller's large top-level loop. These are
-- observation-only fields, never cartridge writes.
death_room, death_bosses, death_giant, death_giant_overlap = 255, 0, 0, 0
-- The cartridge clears player state as part of the GAME OVER path. Keep the
-- actual death-build stats when the fatal HP frame is observed, otherwise the
-- CSV's "final" columns describe the title-reset vessel rather than the run
-- being evaluated.
death_hp_max, death_mp_max, death_atk, death_def, death_spd, death_lck = 0, 0, 0, 0, 0, 0
last_damage_giant_overlap = 0
-- Boss relics are the guaranteed run-power curve.  This observer records
-- whether the controller sees and actually collects each post-boss orb
-- before leaving its room; it never changes cartridge state or routing.
boss_relics_seen, boss_relics_collected, boss_relics_missed = 0, 0, 0
-- A boss roll of table 10 is two Iron Hearts. At HP_CAP with full HP the
-- cart refuses them by design (refuse_capped_item), so a pilot that reached
-- one and stood on it was refused, not a miss: count those apart.
boss_relics_capped = 0
boss_relic_pending, boss_relic_slot, boss_relic_room, last_boss_count = 0, -1, 255, -1
boss_relic_item_id = 0xFF
local rooms_seen, last_room = 1, 0
local room_enter_frame = 0
local route_start_frame = 0
local last_px, last_py, still_frames = 255, 255, 0
local escape_timer, escape_dir, escape_index = 0, KEY_UP, 0
local shake_phase = 0
shake_dir, shake_cycle = KEY_RIGHT, 0
local towns_seen, town_rooms = 0, {}
local world_hops, last_world_key, last_town_key = 0, -1, -1
local world_contact_hits = 0
local debug_shot_room = -1
local debug_spore_room = -1
local last_target_slot, last_target_hp = -1, 255
local no_damage_frames, flank_timer = 0, 0
-- Independent of the generic flank timer: it records unchanged HP on one
-- selected hostile. This makes a combat-stall report mean "no progress",
-- rather than merely "a procedurally busy room took a long time to clear".
target_stall_frames = 0
exit_pin_x, exit_pin_y, exit_pin_frames, exit_blocked_until = -1, -1, 0, 0
local spore_pressure_timer = 0
local wall_follow_dir, wall_follow_min = 0, 0
local dodge_phase, dodge_dir, dodge_cooldown, dodge_count = 0, KEY_RIGHT, 0, 0
-- A sidestep off the Reaper's scythe lane, held until the scythe is past:
-- once the hero left the lane the threat read clear and the route stepped
-- straight back into it (#603).
local scythe_side, scythe_side_frames = 0, 0
reaper_dashing, reaper_prev_cut, reaper_prev_frame, reaper_rate = false, nil, 0, nil
-- A close hostile can pin a champion against a wall before the ordinary
-- projectile-only dodge heuristic notices it.  Keep a short, read-only
-- request after an observed body hit; the input phase below turns it into the
-- same double-tap dash available to a player.  This is deliberately not an
-- HP, position, or iframe write.
local body_dash_frames, body_dash_source = 0, 255
local last_body_hit_source, last_body_hit_frame, body_hit_streak = 255, -120, 0
-- i-frames the cart granted at that hit (#1551); a global, not a local:
-- the main chunk is at Lua's 200-local limit.
last_body_hit_iframes = 0
-- Once a feet box lands on spikes, keep one escape lane until it has truly
-- crossed a safe tile. Re-choosing every pixel can ping-pong on a wall seam.
local spike_escape_dir = 0
local last_active_charge = 0
local last_input_keys, b_uses = 0, 0
b_tap_phase = 0
b_ward_hold = 0
b_ward_req = false
b_ward_release = nil
local purchases, last_coins = 0, 0
local shop_visits, visited_shop_rooms = 0, {}
local max_combat_frames, max_route_frames = 0, 0
local max_combat_room, max_combat_enemy, max_route_room = 0, 255, 0
max_target_stall_frames, max_target_stall_room, max_target_stall_enemy = 0, 0, 255
local last_weapon = 255
weapon_swaps = 0
-- Public-input state machine for the new Road Echo ASK action. The observer
-- discovers the follower through its ordinary entity fields, opens the
-- Compass with SELECT, and presses A on the map exactly as a player does.
-- It never edits HP, cooldown, entities, or run state.
companion_ask_phase = 0
function quintra_companion_kind()
    if EN == 0 then return 255 end
    for slot = 0, 31 do
        local p = EN + slot * 28
        if emu:read8(p) == 3 and emu:read8(p + 1) % 2 == 1
            and emu:read8(p + 17) == 23 then
            return emu:read8(p + 18)
        end
    end
    return 255
end
-- Facet Ram (#203 seed 2). Its armor takes a hit only from the rear rune,
-- and only travelling back to front (enemy_patrol.c). The controller walks
-- to a short rear lane, then holds the matching cardinal attack. Measured
-- limits (scripts/test_bot_facet_ram.py):
--  * Wolfkin's held stab lands from the rear at a 24-40px gap: never at
--    48px+, and point-blank the blade spawns past the body. A held A roots
--    the hero, so the claw is "ready" only inside FACET_RAM_MIN_GAP..
--    FACET_RAM_MELEE_GAP along the attack axis. The old aligned-lane rule
--    swung from 46px and from 9px, and never scratched the Ram.
--  * The rear lane is on the far side of the body. A straight route there
--    from the front walks through the Ram (the seed-2 contact deaths, in
--    open floor and at walls). Step off its facing line first, then go
--    round. If the rear lane is inside a wall, hold that flank: the Ram
--    re-picks a facing every 56-119 frames and a blocked face turns at once.
-- Pursuer guard (#203 seed 2). The Rift Sigil walk and the puzzle
-- controllers both drop combat, so a pilot routed past a live Hornet pack
-- walked unarmed while it stung: 7 of Sauran's 9 HP in one push-block room.
-- Those stings land whether or not the hero fights back. So a body within
-- PURSUER_GUARD_RANGE (Chebyshev px) is fought first, but only while enemy
-- hits are landing (PURSUER_GUARD_FRAMES since the last one): a penned
-- trial inmate or a sleeping body never pulls the pilot off its objective.
-- QUINTRA_BOT_PURSUER_GUARD_RANGE=0 restores the old objective-first walk.
PURSUER_GUARD_RANGE = tonumber(os.getenv("QUINTRA_BOT_PURSUER_GUARD_RANGE") or "") or 32
PURSUER_GUARD_FRAMES = 120
last_enemy_hit_frame, prev_enemy_hit_frame = -100000, -200000

function pursuer_guard(target, px, py, frame)
    -- A body that keeps landing hits holds the guard longer: a Normal
    -- Hornet stung Sauran every ~250 frames in a Prism room, outside the
    -- 120-frame window, and the puzzle took the controls back between
    -- stings until Sauran died (sauran_edge_lane seed, #603).
    local hold = PURSUER_GUARD_FRAMES
    if last_enemy_hit_frame - prev_enemy_hit_frame <= 600 then hold = 600 end
    return target ~= nil and PURSUER_GUARD_RANGE > 0
        and frame - last_enemy_hit_frame <= hold
        and math.max(math.abs(target.x - px), math.abs(target.y - py))
            <= PURSUER_GUARD_RANGE
end

FACET_RAM_MELEE_GAP = tonumber(os.getenv("QUINTRA_BOT_RAM_MELEE_GAP") or "") or 36
FACET_RAM_MIN_GAP = 22
FACET_RAM_REAR = 24
FACET_RAM_FLANK = 32
FACET_RAM_SHOT_WARN = 24
FACET_RAM_BEHIND = 12

function facet_ram_cell_open(x, y)
    if x < 0 or y < 0 or x > QUINTRA_ARENA_W - 16
        or y > QUINTRA_ARENA_H - 16 then return false end
    return body_walkable(math.floor((x + 8) / 8), math.floor((y + 12) / 8))
end

-- Any live Facet Ram's rear shot (6 damage) lands on whoever stands in its
-- rear lane when its clock runs out, but facet_ram_keys only guards that
-- lane while the Ram is the target. In the Reaper hunt rooms the pilot
-- fought the Reaper or a Hornet from inside an escort Ram's rear lane and
-- the shot cut it to one heart, seen two frames before impact (#203). Step
-- out of every such lane whose clock is inside the warning window; returns
-- the key, or nil when the hero is clear. QUINTRA_BOT_RAM_LANE_GUARD=0 off.
-- Only while a Stage Reaper is alive: on the fixed-room harness it turned
-- hunt deaths 19 -> 15 of 22 and exits 3 -> 6, but in ordinary Ram rooms it
-- cost slightly (301 rooms: 5 better, 11 worse), so elsewhere the targeted
-- rear-lane rule in facet_ram_keys stands alone.
RAM_LANE_GUARD = os.getenv("QUINTRA_BOT_RAM_LANE_GUARD") ~= "0"
function facet_ram_lane_away(px, py, skip_slot)
    if EN == 0 or not RAM_LANE_GUARD then return nil end
    local hunt = false
    for i = 0, 31 do
        local p = EN + i * 28
        if emu:read8(p) == 2 and emu:read8(p + 1) % 2 == 1
            and emu:read8(p + 17) == 34 then
            hunt = true
            break
        end
    end
    if not hunt then return nil end
    for i = 0, 31 do
        local p = EN + i * 28
        if i ~= skip_slot and emu:read8(p) == 2 and emu:read8(p + 1) % 2 == 1
            and emu:read8(p + 17) == 33
            and emu:read8(p + 18) <= FACET_RAM_SHOT_WARN then
            local rx, ry = emu:read8(p + 3), emu:read8(p + 7)
            local facing = emu:read8(p + 15) % 8
            local behind = (facing == 0 and py > ry) or (facing == 2 and px < rx)
                or (facing == 4 and py < ry) or (facing == 6 and px > rx)
            local vertical = facing == 0 or facing == 4
            local off = vertical and (px - rx) or (py - ry)
            if behind and math.abs(off) < 16 then
                local a, b
                if vertical then
                    a = off >= 0 and KEY_RIGHT or KEY_LEFT
                else
                    a = off >= 0 and KEY_DOWN or KEY_UP
                end
                b = (a == KEY_RIGHT and KEY_LEFT) or (a == KEY_LEFT and KEY_RIGHT)
                    or (a == KEY_DOWN and KEY_UP) or KEY_DOWN
                -- #945: a step onto a spike is stripped by the hazard
                -- sanitizer, and the guard re-picked it every frame: the
                -- hero stood holding A for 6000+ frames (Mire room 97).
                -- Same rule as safe_edge_step.
                for _, k in ipairs({a, b}) do
                    local kx = k == KEY_RIGHT and 1 or k == KEY_LEFT and -1 or 0
                    local ky = k == KEY_DOWN and 1 or k == KEY_UP and -1 or 0
                    if can_step(px, py, k)
                        and not body_on_spike(px + kx, py + ky) then
                        return k
                    end
                end
            end
        end
    end
    return nil
end

function facet_ram_keys(px, py, dx, dy, target, held_style)
    local facing = target.state % 8
    local rear_x, rear_y = target.x, target.y
    local rear_aim
    if facing == 0 then
        rear_y, rear_aim = target.y + FACET_RAM_REAR, KEY_UP
    elseif facing == 2 then
        rear_x, rear_aim = target.x - FACET_RAM_REAR, KEY_RIGHT
    elseif facing == 4 then
        rear_y, rear_aim = target.y - FACET_RAM_REAR, KEY_DOWN
    else
        rear_x, rear_aim = target.x + FACET_RAM_REAR, KEY_LEFT
    end
    local rear_side = (facing == 0 and py > target.y)
        or (facing == 2 and px < target.x)
        or (facing == 4 and py < target.y)
        or (facing == 6 and px > target.x)
    -- Off its row, behind means clear of the body along its axis. A hero
    -- 4-11px behind a Ram walking east, 26px above it, still overlaps it,
    -- and the straight step onto its row was a contact hit (weekly seed 1,
    -- room 8, Picsean): go round instead. On the row, backing out is right.
    local along = (facing == 0 or facing == 4) and math.abs(py - target.y)
        or math.abs(px - target.x)
    local across = (facing == 0 or facing == 4) and math.abs(px - target.x)
        or math.abs(py - target.y)
    if rear_side and along < FACET_RAM_BEHIND and across > 8 then
        rear_side = false
    end
    local vertical = (rear_aim == KEY_UP or rear_aim == KEY_DOWN)
    local rear_offaxis = vertical and math.abs(dx) or math.abs(dy)
    local rear_gap = vertical and math.abs(dy) or math.abs(dx)
    local rear_ready
    if held_style == "claw" then
        -- Measured for the Claw Sword only; other kits keep their lanes.
        rear_ready = rear_side and rear_offaxis <= 16
            and rear_gap >= FACET_RAM_MIN_GAP
            and rear_gap <= FACET_RAM_MELEE_GAP
    else
        -- Every kit fires direction+A, and the direction walks the hero.
        -- From 10-16px behind it that walk was into the Ram's body (weekly
        -- seed 1, room 8: Corvin's contact hits). Closer than the claw's
        -- point-blank gate, fall through to the rear spot 24px back first.
        rear_ready = rear_side and rear_gap >= FACET_RAM_MIN_GAP
            and ((held_style ~= "ranged" and rear_offaxis <= 16)
                or (rear_offaxis <= 5 and projectile_lane_clear(
                    px, py, target.x, target.y, rear_aim)))
    end
    -- The Ram fires its 6-damage shot out of the rear lane when ai_data[1]
    -- (target.clock) reaches 0; the cart blinks and clicks at 14. Run 4's
    -- Corvin walked into that lane on the beat and lost 5 of 8 HP. Leave
    -- the lane, or stay out of it, until the shot has gone.
    if rear_side and (target.clock or 255) <= FACET_RAM_SHOT_WARN
        and rear_offaxis < 16 then
        local s = vertical and (px >= target.x and 1 or -1)
            or (py >= target.y and 1 or -1)
        local ox = vertical and target.x + s * FACET_RAM_FLANK or px
        local oy = vertical and py or target.y + s * FACET_RAM_FLANK
        if not facet_ram_cell_open(ox, oy) then
            ox = vertical and target.x - s * FACET_RAM_FLANK or px
            oy = vertical and py or target.y - s * FACET_RAM_FLANK
        end
        ox = math.max(0, math.min(ox, QUINTRA_ARENA_W - 16))
        oy = math.max(0, math.min(oy, QUINTRA_ARENA_H - 16))
        return body_goal_step(px, py, ox, oy)
    end
    if rear_ready then return KEY_A + rear_aim end
    local rear_open = facet_ram_cell_open(rear_x, rear_y)
    if not rear_side then
        -- Go round on a flank line FACET_RAM_FLANK off the Ram's axis: first
        -- off its line, then along the flank until past its body. Cutting
        -- the corner to the rear spot crossed the path of a Ram walking
        -- toward the hero (#203 run 4: Corvin and Picsean died in room 0).
        local s = vertical and (px >= target.x and 1 or -1)
            or (py >= target.y and 1 or -1)
        local line = vertical and target.x + s * FACET_RAM_FLANK
            or target.y + s * FACET_RAM_FLANK
        if not facet_ram_cell_open(vertical and line or px, vertical and py or line) then
            s = -s
            line = vertical and target.x + s * FACET_RAM_FLANK
                or target.y + s * FACET_RAM_FLANK
        end
        local fx, fy
        if rear_offaxis < FACET_RAM_FLANK - 8 or not rear_open then
            -- Not on the flank yet (or the rear is walled: hold the flank).
            fx = vertical and line or px
            fy = vertical and py or line
        else
            fx = vertical and line or rear_x
            fy = vertical and rear_y or line
        end
        fx = math.max(0, math.min(fx, QUINTRA_ARENA_W - 16))
        fy = math.max(0, math.min(fy, QUINTRA_ARENA_H - 16))
        return body_goal_step(px, py, fx, fy)
    end
    rear_x = math.max(0, math.min(rear_x, QUINTRA_ARENA_W - 16))
    rear_y = math.max(0, math.min(rear_y, QUINTRA_ARENA_H - 16))
    return body_goal_step(px, py, rear_x, rear_y)
end

while frames < LIMIT do
    if QH_OBSERVE then QH_OBSERVE(frames) end
    if QH_STOP then break end
    if STOP_ON_EXIT then
        local key = room_key()
        stop_exit_key = stop_exit_key or key
        if key ~= stop_exit_key then break end
    end
    local hp = PL ~= 0 and emu:read8(PL + 2) or 0
    local hp_max = PL ~= 0 and emu:read8(PL + 1) or 0
    local mp = PL ~= 0 and emu:read8(PL + 4) or 0
    local mp_max = PL ~= 0 and emu:read8(PL + 3) or 0
    local iframes = PL ~= 0 and emu:read8(PL + 15) or 0
    -- player_state_t: +18 active_item, +19 active_charge. Reading +18 made
    -- every class look permanently on cooldown and silently disabled all B
    -- abilities and Spirit Convergence in automated play.
    local active_charge = PL ~= 0 and emu:read8(PL + 19) or 0
    -- B's cooldown alone does not say whether the protective part of a
    -- signature is currently active. Keep the barrier timer read-only for
    -- observation/RL consumers without adding a top-level Lua local.
    observed_shield_timer = PL ~= 0 and emu:read8(PL + 20) or 0
    local equipped_weapon = PL ~= 0 and emu:read8(PL + 21) or 0
    local held_style = weapon_style(equipped_weapon)
    FANG_LANE = CLASS == 0 and held_style == "claw"
    if equipped_weapon ~= last_weapon then
        if last_weapon ~= 255 then weapon_swaps = weapon_swaps + 1 end
        if DEBUG then debug_log(string.format(
            "BOTWEAPON f=%d room=%d item=%d style=%s",
            frames, RS ~= 0 and emu:read8(RS + 1) or 0,
            equipped_weapon, held_style)) end
        last_weapon = equipped_weapon
    end
    local coins = PL ~= 0 and (emu:read8(PL + 16) + emu:read8(PL + 17) * 256) or 0
    if frames > 0 and coins < last_coins then
        purchases = purchases + 1
        if DEBUG then debug_log(string.format("BOTBUY f=%d room=%d coins=%d->%d",
            frames, RS ~= 0 and emu:read8(RS + 1) or 0, last_coins, coins)) end
    end
    last_coins = coins
    -- Count accepted signature presses, not requested controller inputs.  The
    -- game owns the edge/cooldown/MP rules; this observer only sees whether a
    -- B-only press actually entered its 140-frame class cooldown.  A+B Spirit
    -- Convergence deliberately remains separate from this metric.
    if active_charge > 0 and last_active_charge == 0
        and (last_input_keys % 4) == KEY_B then
        b_uses = b_uses + 1
        if DEBUG then
            debug_log(string.format("BOTABILITY f=%d class=%d charge=%d uses=%d",
                frames, CLASS, active_charge, b_uses))
        end
    end
    last_active_charge = active_charge
    local room = RS ~= 0 and emu:read8(RS + 1) or 0
    QUINTRA_ARENA_W = WW ~= 0 and emu:read8(WW)
        or (room == STAGE_BOSS[1] and 224
            or ((RS ~= 0 and emu:read8(RS + 17) == 1) and 248 or 160))
    QUINTRA_ARENA_H = WH ~= 0 and emu:read8(WH)
        or ((RS ~= 0 and emu:read8(RS + 17) == 1) and 248 or 136)
    if is_town_room(room) then
        -- `world_return_screen` is a plaza index only in a town. Mark each
        -- side street when its real room has loaded so the next arrival visit
        -- advances the itinerary instead of pacing between civic doors.
        local town_screen = emu:read8(RS + 19)
        if town_screen == 1 and not town_market_seen[room] then
            town_market_seen[room], town_market_visits = true, town_market_visits + 1
        elseif town_screen == 2 and not town_quarter_seen[room] then
            town_quarter_seen[room], town_quarter_visits = true, town_quarter_visits + 1
        end
    end
    local won = RS ~= 0 and emu:read8(RS + 10) or 0
    if frames == 0 then last_hp = hp end
    if hp < last_hp then
        local taken = last_hp - hp
        last_damage_giant_overlap = 0
        damage_taken = damage_taken + taken
        if RS ~= 0 and emu:read8(RS + 17) == 1 then
            world_contact_hits = world_contact_hits + taken
        end
        -- Read-only attribution: infer from the runtime state after the hit.
        -- This deliberately avoids cartridge instrumentation, whose extra
        -- instructions changed dense-frame pacing in endurance sampling.
        local hit_x = PL ~= 0 and emu:read8(PL + 9) or 0
        local hit_y = PL ~= 0 and emu:read8(PL + 11) or 0
        local tx = math.floor((hit_x + 8) / 8)
        local ty = math.floor((hit_y + 12) / 8)
        if TM ~= 0 and tx >= 0 and tx < 20 and ty >= 0 and ty < 17
            and emu:read8(TM + ty * 20 + tx) == 31 then
            last_damage_source = 254
        else
            local threat = enemy_target(hit_x, hit_y)
            last_damage_source = threat and threat.kind or 253
            if threat then
                prev_enemy_hit_frame, last_enemy_hit_frame = last_enemy_hit_frame, frames
            end
            if (CLASS == 0 or CLASS == 1 or CLASS == 4) and threat then
                -- Wolfkin, Sauran, and Vespine all use physical lanes. A
                -- repeated hit from the same body within 90 frames is the
                -- wall-pin signature for Sauran/Vespine; Wolfkin instead
                -- spends the first recovery beat immediately because its
                -- basic attack owns the tightest contact lane.
                -- The window runs from the end of the hit's recovery: the
                -- cart grants 30 i-frames on Normal, so a re-contact lands
                -- 30-90 frames on. Easy grants 120 (EASY_IFRAME_MULTIPLIER),
                -- which a flat 90 never reached: the dash was dead on every
                -- Easy hold (#1551). Normal keeps exactly 90.
                if threat.kind == last_body_hit_source
                    and frames - last_body_hit_frame
                        <= math.max(90, last_body_hit_iframes + 60) then
                    body_hit_streak = body_hit_streak + 1
                else
                    body_hit_streak = 1
                end
                last_body_hit_source, last_body_hit_frame = threat.kind, frames
                last_body_hit_iframes = iframes
                -- Wolfkin is the one physical-contact kit whose basic
                -- weapon needs a body-adjacent lane. A controller that waits
                -- for a second scrape before using its normal dodge spends
                -- the entire recovery beat pinned to the same enemy. Other
                -- close kits retain their measured two-hit confirmation.
                if CLASS == 0 or body_hit_streak >= 2 then
                    body_dash_frames, body_dash_source = 16, threat.kind
                    body_hit_streak = 0
                end
            end
        end
        -- This does not guess the exact source of a mixed collision frame.
        -- It records the narrower, actionable fact that the player hurtbox
        -- overlapped a giant body when damage landed. That separates boss
        -- body-pinning from a pure projectile-spacing problem without any
        -- RAM writes or cartridge-side instrumentation.
        for i = 0, 31 do
            local p = EN + i * 28
            if emu:read8(p) == 2 and emu:read8(p + 1) % 2 == 1
                and emu:read8(p + 17) == 1
                and emu:read8(p + 20) % 2 == 1 then
                local ex, ey = emu:read8(p + 3), emu:read8(p + 7)
                if hit_x + 11 > ex and ex + 15 > hit_x + 5
                    and hit_y + 15 > ey and ey + 15 > hit_y + 9 then
                    giant_overlap_damage = giant_overlap_damage + taken
                    last_damage_giant_overlap = 1
                    break
                end
            end
        end
        if DEBUG then
            debug_log(string.format(
                "BOTHIT f=%d room=%d world=%d:%d hp=%d->%d src=%d pos=%d,%d ifr=%d target=%d",
                frames, room, RS ~= 0 and emu:read8(RS + 17) or 0,
                RS ~= 0 and emu:read8(RS + 18) or 0,
                last_hp, hp, last_damage_source, hit_x, hit_y, iframes,
                threat and threat.kind or 255))
        end
        if hp == 0 and death_room == 255 then
            death_room = RS ~= 0 and emu:read8(RS + 1) or 255
            death_bosses = RS ~= 0 and emu:read8(RS + 11) or 0
            death_giant = giant_active() and 1 or 0
            death_giant_overlap = last_damage_giant_overlap
            death_hp_max = PL ~= 0 and emu:read8(PL + 1) or 0
            death_mp_max = PL ~= 0 and emu:read8(PL + 3) or 0
            death_atk = PL ~= 0 and emu:read8(PL + 5) or 0
            death_def = PL ~= 0 and emu:read8(PL + 6) or 0
            death_spd = PL ~= 0 and emu:read8(PL + 7) or 0
            death_lck = PL ~= 0 and emu:read8(PL + 8) or 0
            if DEBUG then
                debug_log(string.format(
                    "BOTDEATHBUILD f=%d hpmax=%d mpmax=%d atk=%d def=%d spd=%d lck=%d",
                    frames, death_hp_max, death_mp_max, death_atk, death_def,
                    death_spd, death_lck))
            end
        end
    end
    last_hp = hp
    if hp < min_hp then min_hp = hp end
    if room > max_room then max_room = room end
    if room ~= last_room then
        if DEBUG then debug_log(string.format("BOTROOM f=%d %d->%d entered=%d",
            frames, last_room, room, RS ~= 0 and emu:read8(RS + 6) or 255)) end
        rooms_seen, last_room, room_enter_frame = rooms_seen + 1, room, frames
        route_start_frame = frames
        wall_follow_dir, wall_follow_min = 0, 0
        -- Target slots are reused independently in every generated room.
        -- Carrying the prior room's unchanged-HP timer into a new optional
        -- encounter can instantly classify its first target as a six-second
        -- stall, turn back through the arrival door, and ping-pong forever.
        last_target_slot, last_target_hp = -1, 255
        no_damage_frames, target_stall_frames, flank_timer = 0, 0, 0
        fold_star_pixel_route, spore_pixel_route = nil, nil
        unreachable_targets = {}
        sleeper_watch = {slot=-1, best=0, since=0, last=-1}
        fold_star_seam_escape_dir, fold_star_seam_escape_ticks = 0, 0
        counter_cover_dir, counter_cover_ticks, counter_cover_active = 0, 0, false
        mirror_route_active, mirror_route_x, mirror_route_y = false, 0, 0
        if is_town_room(room) and not town_rooms[room] then
            town_rooms[room], towns_seen = true, towns_seen + 1
        end
    end
    local world_mode = RS ~= 0 and emu:read8(RS + 17) or 0
    local world_screen = RS ~= 0 and emu:read8(RS + 18) or 0
    local world_key = world_mode == 1 and world_screen or -1
    if world_key ~= last_world_key then
        if last_world_key >= 0 or world_key >= 0 then world_hops = world_hops + 1 end
        last_world_key = world_key
        world_contact_hits = 0
        wall_follow_dir, wall_follow_min = 0, 0
        dodge_phase, escape_timer = 0, 0
    end
    -- A town's arrival, market, and craft quarter deliberately share one
    -- run-state room number.  Treat their plaza index as a real navigation
    -- boundary anyway: carrying a market-side unstick/dodge through the
    -- lateral transition can overwrite the arrival square's next itinerary
    -- step and send the pilot north before it visits the other build shop.
    local town_key = is_town_room(room)
        and (room * 4 + emu:read8(RS + 19)) or -1
    if town_key ~= last_town_key then
        last_town_key = town_key
        route_start_frame = frames
        wall_follow_dir, wall_follow_min = 0, 0
        dodge_phase, dodge_cooldown = 0, 0
        escape_timer, escape_dir, escape_index = 0, KEY_UP, 0
        still_frames = 0
        if DEBUG and town_key >= 0 then
            debug_log(string.format(
                "BOTTOWN f=%d room=%d screen=%d market=%d quarter=%d",
                frames, room, emu:read8(RS + 19),
                town_market_seen[room] and 1 or 0,
                town_quarter_seen[room] and 1 or 0))
        end
    end
    -- player.x/y are signed 16-bit pixels at offsets 9 and 11.
    local px, py = read_i16(PL + 9), read_i16(PL + 11)
    if dodge_cooldown > 0 then dodge_cooldown = dodge_cooldown - 1 end
    if scythe_side_frames > 0 then scythe_side_frames = scythe_side_frames - 1 end
    if px == last_px and py == last_py then still_frames = still_frames + 1
    else still_frames = 0 end
    last_px, last_py = px, py
    local shop_here = world_mode == 0 and room_has_shop_ware()
    if shop_here and not visited_shop_rooms[room] then
        visited_shop_rooms[room], shop_visits = true, shop_visits + 1
    end
    local target = enemy_target(px, py)
    -- Generated Warden rooms are the authored miniboss checks. If a stationary Spore escort is
    -- closer than its Sentinel, clear the actual miniboss first; only then is
    -- it sensible to spend time locating a mine-safe firing lane.
    if target and target.kind == 17
        and current_room_is_warden() then
        local miniboss = enemy_target(px, py, 1)
        if miniboss then target = miniboss end
    end
    if target and (target.kind == 17 or target.kind == 13)
        and DEBUG and debug_spore_room ~= room then
        debug_tilemap(frames, room, px, py, target)
        debug_spore_room = room
    end
    -- Only an immediately observed, close body is allowed to request the
    -- emergency dash. A distant shooter/projectile may share an enemy ID,
    -- but should continue through the normal projectile-dodge policy.
    local body_dash_ready = body_dash_frames > 0 and target
        and target.kind == body_dash_source
        and math.max(math.abs(target.x - px), math.abs(target.y - py)) <= 20
    if body_dash_frames > 0 then body_dash_frames = body_dash_frames - 1 end
    -- Overworld encounters are optional traversal pressure. Follow the
    -- authored route while firing instead of treating every screen as a
    -- mandatory clear.  Corvin's slow returning blade is the one measured
    -- exception: a body that has actually entered its 16px lane physically
    -- prevents progress, so engage only that blocker until the route opens.
    -- The melee champions retain their independently tested flee policies.
    local overworld_threat = world_mode == 1 and target or nil
    local world_required_guard = world_mode == 1
        and world_guard_active(world_screen)
    local world_blocker = CLASS == 2 and overworld_threat
        and math.max(math.abs(overworld_threat.x - px),
            math.abs(overworld_threat.y - py)) <= 16
    if world_mode == 1 then
        target = (world_required_guard or world_blocker) and overworld_threat or nil
    end
    if DEBUG and frames % 600 == 0 and RS ~= 0 then
        local portal_x, portal_y = -1, -1
        if TM ~= 0 then
            for ty = 1, 15 do
                for tx = 1, 18 do
                    if emu:read8(TM + ty * 20 + tx) == 34 then
                        portal_x, portal_y = tx, ty
                    end
                end
            end
        end
        debug_log(string.format(
            "BOTSTATE f=%d room=%d local=%d stage=%d sigils=%d pos=%d,%d target=%d@%d,%d hp=%d state=%d clock=%d slot=%d stuck=%d portal=%d,%d",
            frames, room, dungeon_local(room, emu:read8(RS + 11)),
            emu:read8(RS + 11), read16(RS + 23),
            px, py, target and target.kind or 255, target and target.x or 255,
            target and target.y or 255, target and target.hp or 255,
            target and target.state or 255, target and target.clock or 255,
            target and target.slot or 255, no_damage_frames,
            portal_x, portal_y))
    end
    -- A boss fight is measured from the first real giant observation through
    -- its actual disappearance, not by room residency.  That excludes the
    -- sanctuary/door animation and records a death during an active boss as
    -- an attempt without pretending it was a clear.
    local bosses_now = RS ~= 0 and emu:read8(RS + 11) or 0
    -- The first observation only learns the count. A resumed checkpoint
    -- already has bosses beaten, and treating that as a fresh kill bound the
    -- first passive pickup on screen as "the boss relic" (#603: the raft-only
    -- Bellwater shrine reward in Riftwild), which the pilot then chased for
    -- the whole run.
    if last_boss_count >= 0 and bosses_now > last_boss_count then
        boss_relic_pending, boss_relic_slot, boss_relic_room = 1, -1, room
        boss_relic_refused = 0
    end
    last_boss_count = bosses_now
    if boss_relic_pending ~= 0 then
        if room ~= boss_relic_room then
            -- It was not collected before the controller crossed the exit.
            boss_relics_missed, boss_relic_pending = boss_relics_missed + 1, 0
        elseif boss_relic_slot < 0 and EN ~= 0 then
            -- Since #479 every Colossus also drops an Iron Heart (table 10)
            -- beside the class relic. Bind the class relic when both are on
            -- the floor; an Iron Heart is only the relic when the class roll
            -- itself was table 10 (two hearts, no other passive).
            local relic_skip_heart = false
            for boss_relic_scan = 0, 31 do
                local q = EN + boss_relic_scan * 28
                if emu:read8(q) == 3 and emu:read8(q + 1) % 2 == 1
                    and emu:read8(q + 17) == 3
                    and emu:read8(q + 18) >= 11 and emu:read8(q + 18) <= 19 then
                    relic_skip_heart = true
                    break
                end
            end
            for boss_relic_scan = 0, 31 do
                boss_relic_ptr = EN + boss_relic_scan * 28
                if emu:read8(boss_relic_ptr) == 3
                    and not (relic_skip_heart
                        and emu:read8(boss_relic_ptr + 18) == 10)
                    and emu:read8(boss_relic_ptr + 1) % 2 == 1
                    and emu:read8(boss_relic_ptr + 17) == 3
                    -- A banked pickup constructor can cross the observer's
                    -- frame boundary after publishing PICKUP_ITEM but before
                    -- filling ai_data[1]. Bind only a completed passive item,
                    -- otherwise transient zero becomes the wrong stable ID
                    -- and a real walk-over collection is reported as missed.
                    and emu:read8(boss_relic_ptr + 18) >= 10
                    and emu:read8(boss_relic_ptr + 18) <= 19 then
                    boss_relic_slot = boss_relic_scan
                    -- Boss-relic pools contain passive table positions 10..19;
                    -- their stable content IDs are 20..29. Record the ID so
                    -- a despawn only counts as collection if the cartridge
                    -- really inserted it into player.inventory at offset 24.
                    boss_relic_item_id = emu:read8(boss_relic_ptr + 18) + 10
                    boss_relic_hp_max = PL ~= 0 and emu:read8(PL + 1) or 0
                    boss_relics_seen = boss_relics_seen + 1
                    if DEBUG then
                        debug_log(string.format(
                            "BOTRELICSEEN f=%d room=%d table=%d item=%d slot=%d",
                            frames, room, emu:read8(boss_relic_ptr + 18),
                            boss_relic_item_id, boss_relic_slot))
                    end
                    break
                end
            end
        elseif boss_relic_slot >= 0 then
            boss_relic_ptr = EN + boss_relic_slot * 28
            if emu:read8(boss_relic_ptr) ~= 3
                or emu:read8(boss_relic_ptr + 1) % 2 == 0 then
                boss_relic_owned = false
                -- An Iron Heart (id 20) raises hp_max, or at HP_CAP (16)
                -- heals instead; either way it never enters inventory.
                if PL ~= 0 and boss_relic_item_id == 20
                    and (emu:read8(PL + 1) > boss_relic_hp_max
                        or emu:read8(PL + 1) >= 16) then
                    boss_relic_owned = true
                end
                if not boss_relic_owned and PL ~= 0 and boss_relic_item_id ~= 0xFF then
                    for boss_relic_inventory_slot = 0, 15 do
                        if emu:read8(PL + 24 + boss_relic_inventory_slot)
                            == boss_relic_item_id then
                            boss_relic_owned = true
                            break
                        end
                    end
                end
                if boss_relic_owned then
                    boss_relics_collected = boss_relics_collected + 1
                    if DEBUG then
                        debug_log(string.format(
                            "BOTRELICGET f=%d room=%d item=%d atk=%d def=%d hpmax=%d",
                            frames, room, boss_relic_item_id,
                            emu:read8(PL + 5), emu:read8(PL + 6), emu:read8(PL + 1)))
                    end
                else
                    boss_relics_missed = boss_relics_missed + 1
                end
                boss_relic_pending = 0
            end
        end
    end
    if giant_active() then
        if boss_start_frame < 0 then
            boss_start_frame, boss_start_beaten = frames, bosses_now
        end
    elseif boss_start_frame >= 0 then
        local elapsed = frames - boss_start_frame
        boss_attempts = boss_attempts + 1
        boss_attempt_frames = boss_attempt_frames + elapsed
        if bosses_now > boss_start_beaten then
            boss_clear_frames = boss_clear_frames + elapsed
            table.insert(boss_clear_durations, elapsed)
        end
        boss_start_frame = -1
    end
    -- The cartridge switches to victory immediately on the final kill, before
    -- the entity sweep necessarily observes that giant as gone. Count that
    -- last encounter as a clear here rather than dropping it from the
    -- per-boss series (or later misclassifying it as a merely-lived attempt).
    if won ~= 0 and boss_start_frame >= 0 then
        local elapsed = frames - boss_start_frame
        boss_attempts = boss_attempts + 1
        boss_attempt_frames = boss_attempt_frames + elapsed
        boss_clear_frames = boss_clear_frames + elapsed
        table.insert(boss_clear_durations, elapsed)
        boss_start_frame = -1
    end
    -- Do this after boss telemetry: the kill frame can set victory before
    -- this observer would otherwise see the giant disappear.
    if hp == 0 or won ~= 0 then break end
    if target then
        if target.giant ~= 0 and target.hp < min_giant_hp then
            min_giant_hp = target.hp
        end
        if target.giant ~= 0
            and math.max(math.abs(target.x - px), math.abs(target.y - py)) <= 32 then
            enemy_seen.giant_close_frames = enemy_seen.giant_close_frames + 1
        end
        if target.slot == last_target_slot and target.hp >= last_target_hp then
            no_damage_frames = no_damage_frames + 1
        else
            no_damage_frames = 0
        end
        if target.slot == last_target_slot and target.hp >= last_target_hp then
            target_stall_frames = target_stall_frames + 1
        else
            target_stall_frames = 0
        end
        if world_mode == 0 and target_stall_frames > max_target_stall_frames then
            max_target_stall_frames = target_stall_frames
            max_target_stall_room, max_target_stall_enemy = room, target.kind
        end
        last_target_slot, last_target_hp = target.slot, target.hp
    else
        -- A temporarily diffuse Folding Star or a finished optional fight can
        -- make the selected target disappear after a long combat residency.
        -- Start cleared-room recovery from that observable transition, not
        -- from the original room-entry frame; otherwise the stale 60-second
        -- wall-follow watchdog overrides the first legitimate door route.
        if last_target_slot >= 0 then route_start_frame = frames end
        last_target_slot, last_target_hp, no_damage_frames = -1, 255, 0
        target_stall_frames = 0
    end
    -- Dungeon rooms use normal loot/objective routing.  Riftwild intentionally
    -- ignores optional drops, but the one fixed Riftwell is a public recovery
    -- mechanic and must be part of an honest long-run policy.  The dedicated
    -- generated Sigil is different from ordinary loot: it is the stage gate.
    -- Seek it before optional combat, or a melee pilot can donate its
    -- entire health pool chasing a Flutterbat and only then remember the
    -- fixture it came here for.  This is still a body-valid walk to the
    -- cartridge pickup, never a state shortcut.
    local loot = quintra_boss_relic_target()
        or (world_mode == 0
        and dungeon_local(room, emu:read8(RS + 11)) == emu:read8(RS + 40)
        and stage_sigil_missing()
        and pickup_target(px, py, hp, hp_max, coins))
        -- A live fight normally takes priority over floor drops. At a genuine
        -- low-health threshold, however, an existing heart is the encounter's
        -- authored recovery resource; a human takes that step instead of
        -- continuing a perfect-but-fatal damage race. Restrict this exception
        -- to hearts so the observer never abandons combat for a coin.
        or (world_mode == 0 and target and hp + 3 <= hp_max
            and pickup_target(px, py, hp, hp_max, coins, true))
        or (not target and ((world_mode == 0 and pickup_target(px, py, hp, hp_max, coins))
            or (world_mode == 1 and riftwell_target(px, py, hp, hp_max, mp, mp_max))) or nil)
    -- The Sigil outranks optional combat, but not a body already on the
    -- hero's heels (pursuer_guard, #203).
    if loot and loot.kind == 11 and not pursuer_guard(target, px, py, frames) then
        target = nil
    end
    -- The guaranteed Colossus relic lingers for four seconds, so it outranks
    -- an enemy that outlived the boss in the same way (#1641: a faster
    -- stage-1 kill left one hostile, and the counter fight let the orb expire).
    if loot and loot.kind == 3 and boss_relic_pending ~= 0
        and not pursuer_guard(target, px, py, frames) then
        target = nil
    end
    local shop = (not target and not loot and world_mode == 0)
        and shop_target(px, py, hp, hp_max, mp_max, coins) or nil
    local room_age = frames - room_enter_frame
    -- Once the optional shop approach window expires, clear the controller's
    -- local target entirely. Leaving it truthy while taking `door_step` makes
    -- later stuck recovery classify the room as shop navigation and overwrite
    -- the chosen exit with interaction-style escapes. Restricting this guard
    -- to Wolfkin left a resumed Picsean expedition oscillating forever before
    -- stage two's sanctuary despite having no hostiles in the room.
    if shop and room_age >= 900 then shop = nil end
    if world_mode == 0 and target and room_age > max_combat_frames then
        max_combat_frames = room_age
        max_combat_room, max_combat_enemy = room, target.kind
        route_start_frame = frames
    elseif world_mode == 0 and loot then
        route_start_frame = frames
    elseif world_mode == 0 and not target and not loot
        and frames - route_start_frame > max_route_frames then
        max_route_frames = frames - route_start_frame
        max_route_room = room
    end
    local keys
    -- The combat branch owns a local threat observation. Retain a read-only
    -- copy for the trace after that branch closes; otherwise Lua resolves the
    -- later trace argument as a nil global and hides real dodge decisions.
    observed_threat = nil
    local sigil_pixel_active = false
    -- An unsealed early room is allowed to keep a live optional hostile.  When
    -- the pilot deliberately yields that fight, later safety code must treat
    -- the decision as routing, not silently restore target-chase steering at
    -- the edge.  Keep `target` itself intact for telemetry until that decision
    -- is made, then clear it below so dodge/arrival guards use the same route
    -- intent as the human-facing open door.
    local optional_exit = false
    prism_route_active = false
    local puzzle_keys = world_mode == 0
        and puzzle_controller_step(room, px, py, frames) or nil
    -- A puzzle waits while a body that is stinging the hero is fought off
    -- (#203 seed 2: four Hornets stung Sauran 7 times at a push-block room).
    if puzzle_keys ~= nil and pursuer_guard(target, px, py, frames) then
        puzzle_keys = nil
    end
    -- Once the generated Rift Sigil is collected, an optional local-room-2
    -- shortcut may outrank the static Spore's post-objective encounter.
    -- priority than that authored route. Other enemies retain the ordinary
    -- combat-before-portal policy, except a wounded Sauran: after collecting
    -- the required Sigil at three hearts or lower, its real tank decision is
    -- to use the unlocked rift rather than donate its remaining recovery
    -- budget to an optional Rope or Orc. `door_step` contains the same portal
    -- routing after a room is clear; make this narrow exception explicit
    -- because a live enemy otherwise prevents that helper from being reached.
    progress_portal_step = nil
    if world_mode == 0
        and dungeon_local(room, emu:read8(RS + 11)) == 2
        and not stage_sigil_missing()
        and target and (target.kind == 17 or (CLASS == 1 and hp <= 6)) then
        progress_portal_step = rift_portal_step(px, py)
    end
    if puzzle_keys ~= nil then
        keys = note_crawler_evade(px, py, puzzle_keys, frames)
        target, observed_threat = nil, nil
        dodge_phase, body_dash_ready = 0, false
        route_start_frame = frames
        -- A Prism strike stands still on purpose; the generic 60-frame
        -- stuck escape then dragged the hero off its cell mid-swing.
        -- Give the exact chamber route the Sigil route's input priority.
        if prism_route_active then sigil_pixel_active = true end
        -- A phase room listens to its echo standing still (up to 240
        -- frames). The 60-frame stuck escape read that as a wedge and
        -- walked RIGHT+A for a second, out of the east door it had just
        -- entered: stage 9 room 213 bounced three times, each one a pass
        -- through room 212's Fold Stars, until Picsean bled out (#959).
        if puzzle_keys == 0 then still_frames, escape_timer = 0, 0 end
    elseif progress_portal_step ~= nil then
        keys = progress_portal_step
        -- This is an explicit progression decision: once the required Sigil
        -- is owned, the optional Spore no longer owns combat recovery,
        -- projectile dodges, or short target-stall escapes.  Keeping `target`
        -- live here let those later generic policies overwrite the portal
        -- route every few frames and orbit the room indefinitely.
        target, observed_threat = nil, nil
        dodge_phase, body_dash_ready = 0, false
    elseif target then
        local dx, dy = target.x - px, target.y - py
        local aim
        if math.abs(dx) > math.abs(dy) then
            aim = dx > 0 and KEY_RIGHT or KEY_LEFT
        else
            aim = dy > 0 and KEY_DOWN or KEY_UP
        end
        -- Orbit rather than face-tank; reverse orbit every 150 frames.
        local clockwise = math.floor(frames / 150) % 2 == 0
        local move
        if aim == KEY_UP then move = clockwise and KEY_RIGHT or KEY_LEFT
        elseif aim == KEY_DOWN then move = clockwise and KEY_LEFT or KEY_RIGHT
        elseif aim == KEY_LEFT then move = clockwise and KEY_UP or KEY_DOWN
        else move = clockwise and KEY_DOWN or KEY_UP end
        local waiting_star = target.kind == 11 and target.state ~= 0
        -- The held A weapon, not the vessel, defines the valid firing lane.
        -- This lets a Picsean or Wolfkin that takes an Astral Spear hold its
        -- real ten-tile line instead of walking into claw range, while a
        -- ranged champion that takes a Flail still uses a reachable lane.
        local routed_reach = weapon_route_tiles(held_style)
        -- Both starter lunges carry 48px.  Do not collapse Sauran's Tail
        -- Spike to the adjacent-claw route: that made the input-only pilot
        -- chase Ropes all the way into the north wall even when it already
        -- held a clear, valid thrust lane.
        -- Retained through the body-safety pass below: a Leech behind cover
        -- needs an actual route, not the generic close-range retreat.
        local leech_needs_lane = false
        -- Any weapon can spend shots into cover. After four seconds without
        -- changing target HP, reposition perpendicular and reacquire.
        -- Folding Stars are intentionally invulnerable while expanded. Route
        -- around their echoes without filling the entity pool with doomed shots;
        -- resume attacks as soon as the bright contracted core returns.
        if target.asleep and sleeper_stalled(target, px, py, frames) then
            unreachable_targets[target.slot] = {x=target.x, y=target.y}
            sleeper_watch = {slot=-1, best=0, since=0, last=-1}
            if DEBUG then
                debug_log(string.format(
                    "BOTSTRANDED f=%d room=%d enemy=%d slot=%d at=%d,%d sleeper",
                    frames, room, target.kind, target.slot, target.x, target.y))
            end
            keys = 0
        elseif target.asleep then
            -- Streaming is based on camera proximity, not weapon reach. Walk
            -- close enough to activate the chosen body before applying any
            -- ranged standoff, cover, or contraction-window policy. Eight
            -- tiles is safely inside both viewport axes and avoids demanding
            -- an enemy-adjacent endpoint that may lie inside ruin scenery.
            keys = target_step(px, py, target.x, target.y, aim, 8)
            sigil_pixel_active = true
        elseif target.giant == 0 and target.kind ~= 13
            and ((math.abs(dx) <= 8 and math.abs(dy) <= 8)
                or (CLASS == 1 and math.abs(dx) <= 16 and math.abs(dy) <= 16)) then
            -- A fast chaser can overlap the hero's 16px body after a
            -- knockback even when their origins occupy adjacent 8px cells.
            -- Cardinal fire then has no meaningful safe lane, and an edge
            -- pocket can turn the ordinary orbit choice into a permanent
            -- wall press. First take one collision-valid lane out of the
            -- shared body, then resume the enemy-specific policy. The broader
            -- adjacent-cell check is Sauran-only: ranged Corvin can still
            -- attack safely from that distance and loses its boss route if
            -- ordinary near-lane frames are misclassified as a body pin.
            keys = quintra_body_overlap_escape(px, py, target.x, target.y)
        elseif target.kind == 33 then
            -- Facet Ram armor accepts a hit only from its visible rear rune:
            -- north-facing bodies are struck from below, east-facing bodies
            -- from the left, and so on. The generic orbit/fire policy can
            -- settle on the armored face and spend the rest of a deterministic
            -- replay firing harmless bubbles. Route the real champion body
            -- to a short rear lane, then use the matching cardinal attack.
            -- The Ram still moves and turns normally; this is controller
            -- observation and D-pad/A input only.
            keys = facet_ram_keys(px, py, dx, dy, target, held_style)
            -- Rear acquisition already owns the collision-safe route. Keep
            -- generic panic/recovery from replacing that committed line.
            sigil_pixel_active = true
        elseif target.kind == 11 then
            -- BubbleBolt can travel 160px, but a distant shot reaches the
            -- core after its shorter vulnerable contraction has already
            -- ended. Route projectile kits to a 64px punish lane so impact,
            -- not launch, occurs during the readable bright window.
            local star_range = held_style == "spear" and 88
                or held_style == "flail" and 56
                or held_style == "lunge" and 52
                or held_style == "claw" and 64 or 64
            local star_step, star_ready
            local seam_step = wide_court_seam_step(
                px, py, target.x, target.y)
            if (not waiting_star or target.clock <= 12)
                and (QUINTRA_ARENA_W > 160 or QUINTRA_ARENA_H > 136) then
                -- A contracted Star is the encounter's short damage window.
                -- It must outrank the broad court-seam heuristic: in the
                -- southern ruin that heuristic can spend every punish beat
                -- walking toward its canonical cross while the exact route
                -- is already only one pillar turn from a valid shot lane.
                star_step, star_ready = fold_star_pixel_step(
                    room, px, py, target.x, target.y, aim, star_range)
                sigil_pixel_active = true
            elseif fold_star_seam_escape_ticks > 0
                and can_step(px, py, fold_star_seam_escape_dir) then
                star_step, star_ready = fold_star_seam_escape_dir, false
                fold_star_seam_escape_ticks = fold_star_seam_escape_ticks - 1
                sigil_pixel_active = true
            elseif seam_step ~= nil then
                star_ready = false
                if can_step(px, py, seam_step) then
                    star_step = seam_step
                    -- Do not let the generic 20-frame combat unstick replace
                    -- a legal sustained seam crossing before the body clears
                    -- the old viewport wall.
                    sigil_pixel_active = true
                else
                    -- The canonical cross can meet the hero beside one of
                    -- the ruin's seeded pillars. First peel around its legal
                    -- face; the next live frame can resume the same seam.
                    star_step = cover_recovery_step(
                        px, py, aim, math.floor(frames / 30))
                    fold_star_seam_escape_dir = star_step
                    fold_star_seam_escape_ticks = 32
                end
            elseif QUINTRA_ARENA_W > 160 or QUINTRA_ARENA_H > 136 then
                -- A Fold Star moves during both phases. Rebuilding a
                -- 248x248 one-pixel route for every single-pixel diagonal
                -- twitch makes the chosen first step oscillate at the old
                -- viewport seam. Hold the coarse body-valid approach until
                -- the live projectile test sees the exact punish lane.
                local lane = fold_star_shot_lane(
                    px, py, target.x, target.y, star_range)
                star_ready = lane ~= nil
                star_step = lane or target_step(
                    px, py, target.x, target.y, aim, 1)
                -- The cheap chase is appropriate through most of the long
                -- expanded phase, but it is not a proof that a projectile
                -- lane exists.  In a wide ruin it can orbit a moving Star
                -- forever while every 60-frame contraction expires behind
                -- cover.  Pay for the exact feet-box route during the real
                -- punish window (and its final 12-frame visual lead-in), so
                -- the deterministic pilot responds to the same timing read
                -- a human uses without changing the enemy or cartridge.
                if not star_ready
                    and (not waiting_star or target.clock <= 12) then
                    local exact_step, exact_ready = fold_star_pixel_step(
                        room, px, py, target.x, target.y, aim, star_range)
                    if exact_ready or can_step(px, py, exact_step) then
                        star_step, star_ready = exact_step, exact_ready
                        sigil_pixel_active = true
                    end
                end
                -- The coarse target route is cheap enough to rebuild around
                -- every diagonal twitch, but its first direction is only a
                -- tile-level suggestion.  In a pillar pocket it can point
                -- straight into the body blocker forever even though a
                -- one-pixel route exists around the opposite face. Pay for
                -- the exact search only on that blocked frame; after its
                -- first legal step the inexpensive live chase takes over
                -- again.
                if not star_ready and not can_step(px, py, star_step) then
                    local exact_step, exact_ready = fold_star_pixel_step(
                        room, px, py, target.x, target.y, aim, star_range)
                    if exact_ready or can_step(px, py, exact_step) then
                        star_step, star_ready = exact_step, exact_ready
                        sigil_pixel_active = true
                    else
                        -- A target on the unreachable side of generated
                        -- cover has no exact firing lane yet. Move around a
                        -- legal perpendicular face and let the live target
                        -- search try again, rather than preserving the
                        -- blocked fallback returned by an exhausted BFS.
                        star_step = cover_recovery_step(
                            px, py, aim, math.floor(frames / 30))
                    end
                end
            else
                star_step, star_ready = fold_star_pixel_step(
                    room, px, py, target.x, target.y, aim, star_range)
            end
            if DEBUG and frames % 120 == 0 then
                debug_log(string.format(
                    "BOTSTAR f=%d arena=%dx%d pos=%d,%d target=%d,%d state=%d range=%d step=%02X ready=%d",
                    frames, QUINTRA_ARENA_W, QUINTRA_ARENA_H,
                    px, py, target.x, target.y, target.state, star_range,
                    star_step or 0, star_ready and 1 or 0))
            end
            if waiting_star then
                -- Reposition through real pixel collision while the diffuse
                -- form is invulnerable. Once a valid lane is ready, hold it
                -- instead of orbiting back out of alignment before the brief
                -- bright-core window. Projectile/body danger can still
                -- override this neutral wait in the safety pass below.
                -- In a scrolling court, however, a valid long line can end
                -- just beyond the active camera sector. Holding 64px away
                -- then puts the Star to sleep and waits forever for a
                -- contraction it cannot tick. Close to a 48px readable lane
                -- first; the camera wakes it and the ordinary timed punish
                -- remains unchanged.
                local star_wait_range = math.max(
                    math.abs(target.x - px), math.abs(target.y - py))
                if star_ready and (QUINTRA_ARENA_W > 160
                        or QUINTRA_ARENA_H > 136) and star_wait_range > 48 then
                    keys = can_step(px, py, aim) and aim
                        or target_step(px, py, target.x, target.y, aim, 1)
                else
                    keys = star_ready and 0 or star_step
                end
                no_damage_frames = 0
            elseif star_ready and CLASS == 3
                and active_charge == 0 and mp >= 2 then
                -- Picsean's three-lane Tidal Wave is the natural answer to
                -- the brief contracted core, especially across a scrolling
                -- court where a single BubbleBolt can lose the moving lane
                -- before impact. Cast only from the same collision-proven
                -- cardinal lane used by ordinary attacks.
                keys = KEY_B + star_step
            else
                -- Keep A armed while following the exact route during the
                -- contracted phase. A moving Star can enter the cardinal
                -- lane between controller samples; waiting until the prior
                -- sample was already aligned throws away that hit frame.
                keys = KEY_A + star_step
            end
        elseif target.kind == 2 and CLASS == 0 and target.y <= 8
            and math.abs(dx) <= 64 then
            -- A Hornet can settle into the legal top strip while Fang's
            -- visual origin sits just below its small body. The generic
            -- horizontal lane then skims beneath it forever. Route beneath
            -- the live x-coordinate and strike upward—the same readable
            -- cardinal answer a player sees at the wall. Howl is the natural
            -- first attack when its real MP/cooldown is available.
            local hornet_goal_x = math.max(0,
                math.min(target.x, QUINTRA_ARENA_W - 16))
            local hornet_goal_y = math.min(target.y + 20,
                QUINTRA_ARENA_H - 16)
            if math.abs(dx) <= 16 and py > target.y then
                if active_charge == 0 and mp >= 2 then
                    keys = KEY_B + KEY_UP
                else
                    keys = KEY_A + KEY_UP
                end
            else
                keys = body_goal_step(
                    px, py, hornet_goal_x, hornet_goal_y)
            end
            -- This authored edge lane is already the body-safe answer; do
            -- not let the later generic contact panic replace it with the
            -- same blocked vertical oscillation.
            sigil_pixel_active = true
        elseif target.kind == 12 then
            -- A Flutterbat may share the agent's nominal 8px tile while
            -- remaining several pixels diagonal from its cardinal shot lane.
            -- Align to its *live* pixel lane, then attack.  The old branch
            -- always sidestepped inside 16px—even after alignment—so a
            -- Wolfkin could orbit a 4-HP Keese forever without swinging.
            local bat_range = math.max(math.abs(dx), math.abs(dy))
            local bat_offaxis = (aim == KEY_UP or aim == KEY_DOWN)
                and math.abs(dx) or math.abs(dy)
            if no_damage_frames > 120 and target.state == 0 then
                -- Flutterbat has its own combat branch, so the generic
                -- unchanged-HP recovery below never sees it. In a wide ruin
                -- its cling phase can expose a tempting tile-coarse route on
                -- alternating sides of a wall. Commit to one collision-proven
                -- projectile lane until the bat moves or takes damage. Only
                -- pay for this pixel graph while it is actually clinging: a
                -- moving bat changes coordinates faster than the cached graph
                -- can be reused and is better handled by live tile pursuit.
                local bat_step, bat_ready = fold_star_pixel_step(
                    room, px, py, target.x, target.y, aim, 140)
                keys = bat_ready and (KEY_A + bat_step) or bat_step
                sigil_pixel_active = true
            elseif no_damage_frames > 120 then
                keys = KEY_A + target_step(
                    px, py, target.x, target.y, aim, routed_reach)
            elseif CLASS == 4 and held_style == "lunge" then
                if bat_range <= 52 and bat_offaxis <= 5
                    and projectile_lane_clear(px, py, target.x, target.y, aim) then
                    keys = KEY_A + aim
                else
                    local route = target_step(px, py, target.x, target.y, aim, 0)
                    if not can_step(px, py, route) then
                        -- A hovering bat directly across a wall can make the
                        -- closest body-valid BFS cell be our current cell.
                        -- Commit to the nearer outer opening instead of
                        -- alternating before reaching either side.
                        local outward = px >= 72 and KEY_RIGHT or KEY_LEFT
                        local opposite = outward == KEY_RIGHT and KEY_LEFT or KEY_RIGHT
                        route = can_step(px, py, outward) and outward
                            or (can_step(px, py, opposite) and opposite or route)
                    end
                    keys = KEY_A + route
                end
            elseif bat_range <= 28 and bat_offaxis > 4 then
                -- Finish the final perpendicular pixels before committing a
                -- cardinal contact arc. Route around the body itself rather
                -- than holding the naïve perpendicular input into a wall or
                -- the bat's occupied cell.
                keys = target_step(px, py, target.x, target.y, aim, 0)
            elseif bat_range <= 24 then
                keys = KEY_A + aim
            else
                -- Keep A held during the chase as well. For Wolfkin this
                -- arms the real 20-frame Max Strike gap-closer once the BFS
                -- finds a lane; for the other kits it is simply normal held
                -- fire while approaching a moving Keese.
                keys = KEY_A + target_step(px, py, target.x, target.y, aim, routed_reach)
            end
        elseif target.kind == 1 and target.giant == 0
            and (CLASS == 0 or CLASS == 1 or CLASS == 2 or CLASS == 3) then
            -- The required Warden is stationary, large, and often placed
            -- across a generated U-shaped court. A tile-coarse route can
            -- alternate at the lower corner forever: one cell says LEFT is
            -- the approach, while the pixel body cannot finish that first
            -- step without committing around the wall. Use the exact
            -- feet-box lane search already proven for other fixed hazards.
            -- Both ranged kits need this too now that centre-column cartridge
            -- collision correctly rejects the former pillar tunnel: Corvin's
            -- Featherbarb and Picsean's BubbleBolt should hold their actual
            -- range rather than orbit into the Warden body.
            local warden_range = held_style == "spear" and 88
                or held_style == "claw" and 64
                or held_style == "ranged" and 140 or 52
            local warden_step, warden_ready = fold_star_pixel_step(
                room, px, py, target.x, target.y, aim, warden_range)
            if DEBUG and frames % 120 == 0 then
                local start = py * 160 + px
                warden_player_shots = 0
                warden_first_shot_x, warden_first_shot_y = 255, 255
                for warden_scan = 0, 31 do
                    warden_ptr = EN + warden_scan * 28
                    if emu:read8(warden_ptr) == 1
                        and emu:read8(warden_ptr + 1) % 32 >= 16 then
                        warden_player_shots = warden_player_shots + 1
                        if warden_first_shot_x == 255 then
                            warden_first_shot_x = emu:read8(warden_ptr + 3)
                            warden_first_shot_y = emu:read8(warden_ptr + 7)
                        end
                    end
                end
                debug_log(string.format(
                    "BOTWARDEN f=%d pos=%d,%d target=%d,%d step=%02X ready=%d cached=%02X cd=%d shots=%d first=%d,%d",
                    frames, px, py, target.x, target.y, warden_step or 0,
                    warden_ready and 1 or 0,
                    fold_star_pixel_route
                        and (fold_star_pixel_route.dirs[start] or 0) or 0,
                    emu:read8(PL + 22), warden_player_shots,
                    warden_first_shot_x, warden_first_shot_y))
            end
            local warden_body_range = math.max(
                math.abs(target.x - px), math.abs(target.y - py))
            local warden_retreat = (aim == KEY_UP and KEY_DOWN)
                or (aim == KEY_DOWN and KEY_UP)
                or (aim == KEY_LEFT and KEY_RIGHT) or KEY_LEFT
            if py < 8 and target.y <= 16
                and can_step(px, py, KEY_DOWN) then
                -- Every A weapon originates at y+2. At the north strip an
                -- otherwise valid horizontal body lane is therefore embedded
                -- in border wall: the solver reports "ready" but BubbleBolt,
                -- Spear, Fang, and Tail Spike all die before reaching the
                -- Warden. Expose the real weapon origin with ordinary downward
                -- input before resuming the same exact-pixel policy.
                keys = KEY_DOWN
            elseif warden_ready and held_style == "claw" then
                -- Fang Stab owns a 64px physical lane, but D-pad+A also
                -- walks Wolfkin toward the stationary Warden. The old pilot
                -- held that input continuously and converted a valid lane
                -- into nine consecutive body hits. Mirror the proven
                -- Colossus cadence here: take one aimed swing, then restore
                -- the lane with one outward step. If knockback already put
                -- the two bodies together, retreat before attacking again.
                keys = (warden_body_range < 24 or frames % 2 ~= 0)
                    and (can_step(px, py, warden_retreat)
                        and warden_retreat or warden_step)
                    or (KEY_A + warden_step)
            elseif warden_ready and held_style == "lunge"
                and warden_body_range < 28 then
                keys = can_step(px, py, warden_retreat)
                    and warden_retreat or warden_step
            else
                keys = warden_ready and (KEY_A + warden_step) or warden_step
            end
        elseif target.kind == 13 and (
            (held_style == "claw" and CLASS == 0
                and math.max(math.abs(dx), math.abs(dy)) <= 64)
            or (math.abs(dx) <= 24 and math.abs(dy) <= 24)) then
            -- Gloom Leeches can cling to the top or side wall while their
            -- 8px body is a couple of pixels off the champion's cardinal
            -- firing line. Wolfkin's Fang Stab owns a 64px physical lane, so
            -- a clear cardinal Leech need not pull him beneath a wall and
            -- into attachment range before the controller commits. At close
            -- range a generic Stinger retreat can
            -- repeatedly skim the edge forever. Align tightly first, then
            -- fire; an actually attached Leech still triggers the dash-shake
            -- override later in this controller frame.
            local leech_lane = projectile_lane_clear(px, py, target.x, target.y, aim)
            local leech_range = math.max(math.abs(dx), math.abs(dy))
            if DEBUG and frames % 120 == 0 then
                debug_log(string.format(
                    "BOTLEECH f=%d pos=%d,%d target=%d,%d d=%d,%d aim=%02X range=%d lane=%d",
                    frames, px, py, target.x, target.y, dx, dy, aim,
                    leech_range, leech_lane and 1 or 0))
            end
            -- Tail Spike can reach well beyond the contact box. Do not make
            -- Sauran walk into a perfectly straight Leech lane just to align
            -- again: the old policy maintained a 16px panic gap forever and
            -- never issued an A press, despite the 48px lunge being able to
            -- finish the fight safely from here.
            if CLASS == 0 and held_style == "claw" and leech_lane then
                -- Fang's physical arc is wider than a one-pixel centreline.
                -- If the cartridge terrain probe proves the live lane, take
                -- it now: forcing an extra visual-origin alignment can step
                -- into the wall above a clinging Leech and oscillate forever
                -- between a clear y=43 strike and a blocked y=40 strike.
                keys = KEY_A + aim
            elseif CLASS == 1 and held_style == "lunge" and leech_lane
                and leech_range > 8 then
                keys = KEY_A + aim
            elseif not leech_lane then
                -- A Leech can cross an 8px opening that a 12px champion
                -- cannot shoot through. Its feet can also remain on legal
                -- floor while the visible body overlaps the solid tile just
                -- above it. In that case the coarse tile BFS believes the
                -- current column is already usable even though every Fang
                -- strike dies inside the cover. Find a pixel-valid cardinal
                -- lane around the fixture, and attack only after reaching it.
                leech_needs_lane = true
                local leech_range = held_style == "spear" and 88
                    or held_style == "claw" and 64
                    or held_style == "ranged" and 140 or 52
                local leech_step, leech_ready = fold_star_pixel_step(
                    room, px, py, target.x, target.y, aim, leech_range)
                keys = leech_ready and (KEY_A + leech_step) or leech_step
            elseif CLASS == 4 and active_charge == 0 and mp >= 2 then
                -- Vespine's real B fan is the intended close-range answer:
                -- it clears a wall-clinging Leech before a careful A-only
                -- alignment turns the encounter into attrition before the
                -- first colossus.
                keys = KEY_B + aim
            elseif math.abs(dx) >= math.abs(dy) and math.abs(dy) > 1 then
                keys = dy > 0 and KEY_DOWN or KEY_UP
            elseif math.abs(dy) > math.abs(dx) and math.abs(dx) > 1 then
                keys = dx > 0 and KEY_RIGHT or KEY_LEFT
            else
                keys = KEY_A + aim
            end
        elseif CLASS == 3 and (target.kind == 0 or target.kind == 32)
            and (target.x <= 8 or target.y <= 8
                or target.x >= QUINTRA_ARENA_W - 24
                or target.y >= QUINTRA_ARENA_H - 24) then
            -- A small crawler or the one-wave Rift Cantor can legally hug
            -- the one-tile edge band, where
            -- Picsean's cardinal BubbleBolt cannot always share its exact
            -- pixel lane. This first appeared in the final Sigil fixture,
            -- but procgen can teach the same geometry in any dungeon room.
            -- The captured room-57 state proves the cartridge fight is legal:
            -- an exactly aligned BubbleBolt kills it. Route that last off-axis
            -- pixel through the real body graph, then fire inward. This avoids
            -- asking the generic shot-lane search to use a target origin that
            -- intentionally overlaps the visual boundary wall.
            if QUINTRA_ARENA_W > 160 or QUINTRA_ARENA_H > 136 then
                -- A scrolling ruin can put the apparent one-axis alignment
                -- on the far side of its southern wall. Own one exact route
                -- to a physical projectile lane; generic combat unstick must
                -- not kick it back and forth before it reaches the opening.
                local edge_range = held_style == "spear" and 88
                    or held_style == "flail" and 56
                    or held_style == "lunge" and 52
                    or held_style == "claw" and 64 or 140
                if target.kind == 32 then
                    -- A spent Cantor moves one pixel every eight frames.
                    -- Rebuilding the full 248x248 pixel graph for every new
                    -- coordinate made the offline pilot vastly slower than
                    -- the cartridge. Follow its reachable tile component,
                    -- then pay for exact cardinal geometry only when firing.
                    local edge_aim = fold_star_shot_lane(
                        px, py, target.x, target.y, edge_range)
                    keys = edge_aim and (KEY_A + edge_aim)
                        or target_step(px, py, target.x, target.y, aim,
                            weapon_route_tiles(held_style))
                else
                    local edge_step, edge_ready = fold_star_pixel_step(
                        room, px, py, target.x, target.y, aim, edge_range)
                    keys = edge_ready and (KEY_A + edge_step) or edge_step
                end
                sigil_pixel_active = true
            elseif target.y <= 8 or target.y >= QUINTRA_ARENA_H - 24 then
                if math.abs(target.x - px) > 1 then
                    keys = body_goal_step(px, py, target.x, py)
                else
                    keys = KEY_A + (target.y <= 8 and KEY_UP or KEY_DOWN)
                end
            else
                if math.abs(target.y - py) > 1 then
                    keys = body_goal_step(px, py, px, target.y)
                else
                    keys = KEY_A + (target.x <= 8 and KEY_LEFT or KEY_RIGHT)
                end
            end
        elseif target.kind == 24 and CLASS == 3 then
            -- Sunwheels orbit perpendicular to a narrow Astral Spear lane.
            -- On Picsean, use the authored three-lane Tidal Wave whenever its
            -- real MP/cooldown permits; between casts keep A armed while
            -- pursuing. If the wheel survives two seconds without losing HP,
            -- find an exact cardinal spear lane: an eight-pixel vertical miss
            -- is "near" to the coarse tile route but outside the physical
            -- thrust, which can otherwise make the pilot alternate forever.
            -- This is the natural wide-shot answer to a target that can
            -- sidestep a single committed thrust in flight.
            if active_charge == 0 and mp >= 2 then
                keys = KEY_B + aim
            elseif no_damage_frames > 120 then
                local wheel_step, wheel_ready = fold_star_pixel_step(
                    room, px, py, target.x, target.y, aim, 88)
                keys = wheel_ready
                    and (KEY_A + wheel_step) or wheel_step
            else
                keys = KEY_A + target_step(px, py, target.x, target.y, aim,
                    routed_reach)
            end
        elseif target.kind == 31 and CLASS == 3 and EASY
            and not pos_stalled("halo", 600, room, px, py, frames) then
            -- #1412: see halo_firing. The generic chase walked Picsean along
            -- the Halo's rays into every volley. Easy only: on Normal and
            -- above enemy_pattern_emit fires boss wave shots, not the
            -- straight one-pixel rays halo_ray_gap models.
            local origin = halo_danger(target, room, frames)
            if origin ~= nil and halo_ray_gap(px, py, origin.x, origin.y) < HALO_CLEAR then
                keys = halo_off_ray_step(px, py, origin.x, origin.y)
            elseif active_charge == 0 and mp >= 2
                and projectile_lane_clear(px, py, target.x, target.y, aim) then
                keys = KEY_B + aim
            else
                local halo_step, halo_ready = fold_star_pixel_step(
                    room, px, py, target.x, target.y, aim, 88)
                if origin ~= nil and halo_step ~= 0 then
                    -- Live rays: no step that lands back on one.
                    local sx = ((halo_step & KEY_RIGHT) ~= 0 and 2 or 0)
                        - ((halo_step & KEY_LEFT) ~= 0 and 2 or 0)
                    local sy = ((halo_step & KEY_DOWN) ~= 0 and 2 or 0)
                        - ((halo_step & KEY_UP) ~= 0 and 2 or 0)
                    if halo_ray_gap(px + sx, py + sy, origin.x, origin.y) < HALO_CLEAR then
                        halo_step = 0
                    end
                end
                keys = halo_ready and (KEY_A + halo_step) or halo_step
            end
            if DEBUG and frames % 60 == 0 then
                debug_log(string.format(
                    "BOTHALO f=%d room=%d pos=%d,%d halo=%d,%d firing=%d live=%d gap=%d keys=%02X",
                    frames, room, px, py, target.x, target.y,
                    halo_firing(target) and 1 or 0, origin ~= nil and 1 or 0,
                    origin ~= nil and halo_ray_gap(px, py, origin.x, origin.y)
                        or halo_ray_gap(px, py, target.x, target.y), keys))
            end
        elseif target.kind == 18 or target.kind == 30 then
            -- Echo Guards and Shard Crabs are bait-and-punish enemies. Route
            -- to a close physical shot lane so the first A can raise the
            -- shell, then keep attacking through the short rush and pale
            -- exposed window. The generic ranged orbit could fire its bait
            -- from too far away, spend the whole opening reacquiring cover,
            -- and then repeat that harmless parry forever.
            local counter_range = math.max(math.abs(dx), math.abs(dy))
            local counter_offaxis = (aim == KEY_UP or aim == KEY_DOWN)
                and math.abs(dx) or math.abs(dy)
            -- If a rushing shell has reached body overlap, the zero-length
            -- projectile lane is intentionally undefined. That is already a
            -- valid point-blank bait/punish position: press A instead of
            -- asking the route search to find a line between identical
            -- coordinates and walking into the same pixel forever.
            local counter_contact = counter_range <= 12
            local counter_ready = counter_contact
                or (counter_range <= 52 and counter_offaxis <= 5
                    and projectile_lane_clear(
                        px, py, target.x, target.y, aim))
            local counter_step = aim
            local counter_exact = false
            -- A CounterGuard may walk onto the champion while both occupy a
            -- legal feet-anchored wall overhang. The coarse tile route then
            -- reports "already there", although every Fang origin points
            -- into cover and cannot deliver the bait hit. After a short
            -- unchanged-HP observation—or immediately on body overlap—use
            -- the existing exact pixel shot-lane search to step out, align,
            -- and preserve the authored bait/rush/punish interaction.
            if not counter_ready and counter_range <= 40
                and (counter_range <= 16 or no_damage_frames > 120) then
                local exact_step, exact_ready = fold_star_pixel_step(
                    room, px, py, target.x, target.y, aim, 52)
                if exact_ready or exact_step ~= aim then
                    counter_step = exact_step
                    counter_ready = exact_ready
                    counter_exact = true
                end
            end
            if counter_range > 40 then
                -- Outside the exact shot-lane search radius, follow the
                -- ordinary body-valid route all the way around cover. The
                -- old six-tile standoff could select a legal point on the
                -- wrong side of a wall, cache that direction, and leave a
                -- sealed Shard Crab staring at Wolfkin forever.
                counter_cover_ticks = 0
                counter_cover_active = false
                counter_step = target_step(
                    px, py, target.x, target.y, aim, 1)
            elseif counter_ready then
                counter_cover_ticks = 0
                counter_cover_active = false
            elseif counter_exact then
                counter_cover_ticks = 0
                counter_cover_active = false
            elseif counter_cover_active then
                if counter_cover_ticks == 0
                    or not can_step(px, py, counter_cover_dir) then
                    counter_cover_dir = target_step(
                        px, py, target.x, target.y, aim, 6)
                    counter_cover_ticks = 32
                end
                counter_step = counter_cover_dir
                if counter_cover_ticks > 0 then
                    counter_cover_ticks = counter_cover_ticks - 1
                end
            else
                counter_cover_ticks = 0
                if counter_offaxis > 5 then
                    counter_step = (aim == KEY_UP or aim == KEY_DOWN)
                        and (dx > 0 and KEY_RIGHT or KEY_LEFT)
                        or (dy > 0 and KEY_DOWN or KEY_UP)
                end
                if not can_step(px, py, counter_step) then
                    -- Pay for the cached tile route only when a real wall
                    -- blocks the cheap direct alignment.
                    counter_cover_dir = target_step(
                        px, py, target.x, target.y, aim, 6)
                    counter_cover_ticks = 32
                    counter_cover_active = true
                    counter_step = counter_cover_dir
                end
            end
            if DEBUG and frames % 120 == 0 then
                debug_log(string.format(
                    "BOTCOUNTER f=%d room=%d pos=%d,%d target=%d,%d state=%d range=%d off=%d aim=%02X ready=%d exact=%d step=%02X lane=%d",
                    frames, room, px, py, target.x, target.y, target.state,
                    counter_range, counter_offaxis, aim,
                    counter_ready and 1 or 0, counter_exact and 1 or 0,
                    counter_step,
                    projectile_lane_clear(px, py, target.x, target.y, aim)
                        and 1 or 0))
            end
            if counter_ready then
                if target.state ~= 0 and CLASS == 3
                    and active_charge == 0 and mp >= 2 then
                    keys = KEY_B + counter_step
                else
                    keys = KEY_A + counter_step
                end
            else
                keys = counter_step
            end
        elseif target.kind == 10 then
            -- Sentries do not chase. The generic ranged orbit therefore
            -- keeps a champion circling the same blocked corner forever
            -- while the turret remains on the other side of cover. Route to
            -- a real cardinal shot lane, then hold it at a six-tile safe
            -- standoff; this is exactly the lane-reading behavior the Frost
            -- hazard is intended to teach a player.
            local sentry_step, sentry_ready = fold_star_pixel_step(
                room, px, py, target.x, target.y, aim, 52)
            keys = sentry_ready and (KEY_A + sentry_step) or sentry_step
        elseif target.kind == 17 then
            if held_style ~= "claw" then
                local spore_range = held_style == "spear" and 90
                    or held_style == "flail" and 55
                    or held_style == "lunge" and 52 or 160
                if no_damage_frames > 240 then
                    -- A pixel-perfect mine-safe route can oscillate around
                    -- generated cover without ever exposing a firing lane.
                    -- Break it only after four seconds of unchanged HP, then
                    -- retry safety once the bounded body-valid reroute ends.
                    no_damage_frames, spore_pressure_timer = 0, 180
                    spore_pixel_route = nil
                end
                if spore_pressure_timer > 0 then
                    spore_pressure_timer = spore_pressure_timer - 1
                    keys = quintra_spore_pressure_keys(
                        room, px, py, target, aim, routed_reach)
                else
                    local spore_step, spore_ready = spore_pixel_step(
                        room, px, py, target.x, target.y, aim, spore_range)
                    -- Do not spend a shot while walking into a lane: the D-pad
                    -- steers both motion and aim, so a route's sideways step used
                    -- to fire past the mine. This applies to swapped long weapons
                    -- too: Tail Spike and Flail can punish from outside the fuse,
                    -- while the true-melee Claw still takes the post-blast route.
                    keys = spore_ready and (KEY_A + spore_step) or spore_step
                end
            else
                keys = spore_safe_step(px, py, target.x, target.y, KEY_A + aim)
            end
        elseif target.kind == 1 and target.giant == 0
            and held_style == "lunge" and py < 8 and target.y <= 16
            and math.abs(dx) > 20 and can_step(px, py, KEY_DOWN) then
            -- A required Sentinel can settle into the top strip while the
            -- Sauran pilot's sprite is at y=0.  Tail Spike originates six
            -- pixels above the feet box, so its otherwise-valid horizontal
            -- lane is still embedded in the ceiling tile.  The coarse body
            -- BFS used to answer UP forever from that legal feet position.
            -- Expose the real weapon origin with ordinary downward input,
            -- then let the normal 48px lunge policy resume.
            keys = KEY_DOWN
        elseif target.kind == 16 then
            -- Mirror Moths need an explicit pursuit lane for every kit.
            -- Mirror Moths move opposite the hero's last cardinal input.
            -- They only step every third tick, so sustained pursuit closes
            -- the gap despite that reflection. Their slow bolt is the real
            -- trap: ordinary dodge input repeatedly abandons the pursuit and
            -- leaves either a short weapon or cardinal projectile outside its
            -- lane. Hold the body-valid chase until the real held weapon has
            -- a cardinal shot.
            local adx, ady = math.abs(dx), math.abs(dy)
            local reach = adx > ady and adx or ady
            local offaxis = (aim == KEY_UP or aim == KEY_DOWN) and adx or ady
            local mirror_range = held_style == "spear" and 88
                or held_style == "lunge" and 52
                or held_style == "flail" and 56
                or held_style == "ranged" and 140 or 60
            local seam_step = wide_court_seam_step(
                px, py, target.x, target.y)
            if seam_step ~= nil then
                -- A target that reverses every input can make a freshly
                -- replanned shortest path alternate forever at the former
                -- viewport seam. Commit to the court's guaranteed cross
                -- until both bodies occupy the same sector, then resume the
                -- live firing-lane pursuit below.
                keys = KEY_A + seam_step
                sigil_pixel_active = true
            elseif reach <= mirror_range and offaxis <= 5
                and projectile_lane_clear(px, py, target.x, target.y, aim) then
                mirror_route_active = false
                keys = KEY_A + aim
            elseif QUINTRA_ARENA_W > 160 or QUINTRA_ARENA_H > 136 then
                -- Once both bodies share a wide-court sector, exploit the
                -- Moth's authored rule directly: it moves opposite the
                -- champion, so a sustained approach closes the gap from both
                -- ends. The old per-frame pixel BFS chased yesterday's
                -- position and could answer blocked UP forever along a ruin
                -- wall. Align one axis, then approach on the other. If cover
                -- blocks that live step (or the approach has made no damage
                -- for two seconds), snapshot the Moth and commit to one
                -- exact physical route. Its mirrored movement makes both
                -- bodies converge on that snapshot route, while the fixed
                -- endpoint keeps the cached graph stable and cheap.
                local mirror_step = aim
                if offaxis > 5 then
                    mirror_step = (aim == KEY_UP or aim == KEY_DOWN)
                        and (dx > 0 and KEY_RIGHT or KEY_LEFT)
                        or (dy > 0 and KEY_DOWN or KEY_UP)
                end
                if mirror_route_active or no_damage_frames > 120
                    or not can_step(px, py, mirror_step) then
                    -- Re-snapshot a Moth that has left its snapshot. The
                    -- route kept walking to where it had been (122,136)
                    -- while it sat at (75,8), and the pursuit and that route
                    -- traded UP and DOWN for 17,000 frames (Sauran
                    -- stage-4 court hold 0, #929).
                    if mirror_route_active
                        and math.max(math.abs(target.x - mirror_route_x),
                            math.abs(target.y - mirror_route_y)) > 24 then
                        mirror_route_active = false
                    end
                    if not mirror_route_active then
                        mirror_route_x, mirror_route_y = target.x, target.y
                        mirror_route_active = true
                        fold_star_pixel_route = nil
                    end
                    local mirror_ready
                    mirror_step, mirror_ready = fold_star_pixel_step(
                        room, px, py, mirror_route_x, mirror_route_y,
                        aim, mirror_range)
                    if mirror_ready then
                        mirror_route_active = false
                        no_damage_frames = 0
                        keys = KEY_A + aim
                    else
                        keys = KEY_A + mirror_step
                        -- The exact route owns recovery until it reaches the
                        -- cached shot lane; generic combat unstick would
                        -- otherwise kick it off the proven pixel path.
                        sigil_pixel_active = true
                    end
                else
                    keys = KEY_A + mirror_step
                end
            else
                -- Keep A armed during pursuit. Because the Moth reverses each
                -- movement sample, a body-valid route crosses a usable lane
                -- only briefly; waiting to add A until the prior frame was
                -- already aligned can miss that window forever, especially
                -- with a traded Flail's 36-frame cadence.
                keys = KEY_A + target_step(px, py, target.x, target.y, aim,
                    routed_reach)
            end
        -- Giants own a distinct spacing/readability policy. Do not let the
        -- generic unchanged-HP cover recovery steal their turns: a mobile
        -- boss can legitimately move through an obstructed lane for more
        -- than four seconds, and then needs to resume its live orbit/pulse
        -- logic rather than be mistaken for an ordinary stuck caster.
        elseif target.kind == 1 and target.giant ~= 0 then
            keys = hark_keys(target, px, py, frames)
                or quintra_giant_combat_keys(target, dx, dy, aim, held_style,
                frames, px, py)
        -- A no-damage stall recovery (flank_timer, below) runs an exact
        -- firing-lane search over the whole court, so the seam heuristic
        -- yields to it (#203). Otherwise the two pulled against each other
        -- at the seam band: recovery walked north to the opening it found,
        -- the seam sent the hero back south, and Wolfkin shuttled a few
        -- pixels at x=72 for 86k frames (stage 1 room 4, run 3).
        -- #1412: the seam is a fixed cross, and not every 248px court keeps
        -- it open. In Void Sanctum room 200 a pillar mass sits on x=72 below
        -- the band, so the seam step could not move the hero, and as it runs
        -- before the stall check below, that recovery never armed: Picsean
        -- stood still at (73,112) for 5,600 frames while a wedged Void Halo's
        -- sweeps wore it down. A seam that has not moved the hero 12 px in
        -- three seconds stands down for ten, so the recovery can take over.
        elseif QUINTRA_ARENA_H > 136 and flank_timer == 0
            and wide_court_seam_step(px, py, target.x, target.y) ~= nil
            and not pos_stalled("seam", 180, room, px, py, frames) then
            -- Large dungeon courts have a guaranteed cardinal cross between
            -- their streamed halves. A walker can roam through that seam and
            -- settle behind the district wall; local firing-lane searches
            -- then find attractive endpoints on the wrong side. Cross the
            -- authored seam first, for every ordinary enemy family, and only
            -- resume weapon-specific spacing inside the same district.
            keys = wide_court_seam_step(px, py, target.x, target.y)
            sigil_pixel_active = true
        elseif flank_timer > 0 then
            -- A blind perpendicular strafe or tile-coarse endpoint can circle
            -- a U-shaped court forever. After a measured no-damage stall,
            -- use the same exact feet-box firing-lane search that resolves
            -- Folding Stars and sentries. This remains ordinary movement and
            -- attack input; it merely walks through the actual opening.
            local recovery_range = held_style == "ranged" and 140
                or held_style == "spear" and 88
                or held_style == "claw" and 64
                or held_style == "flail" and 56 or 52
            local recovery_step, recovery_ready
            if (target.kind == 0 and target.pattern == 0x4F)
                or target.kind == 5
                or target.kind == 24 or target.kind == 27
                or target.kind == 29 or target.kind == 31 then
                -- A lone Rift Ooze fragment, a drifting Wisp, and the four
                -- orbiting stage specialists all change coordinates while
                -- the champion crosses a wide court.
                -- Rebuilding the full 248x248 one-pixel graph for each new
                -- endpoint is counterproductive: at a long southern wall the
                -- first step repeatedly points at yesterday's opening. Follow
                -- the live body/tile route with A armed; exact lanes remain
                -- reserved for stationary or phase-window targets.
                recovery_step = target_step(px, py, target.x, target.y,
                    aim, routed_reach)
                recovery_ready = projectile_lane_clear(
                    px, py, target.x, target.y, aim)
                keys = KEY_A + recovery_step
            else
                recovery_step, recovery_ready = fold_star_pixel_step(
                    room, px, py, target.x, target.y, aim, recovery_range)
                if not recovery_ready and target.giant == 0
                    and target_stall_frames >= 900
                    and target_stall_frames % 300 == 0
                    and pixel_search_deferred("fold", room, target.x, target.y)
                    and not target_has_reachable_lane(px, py, target.x,
                        target.y, recovery_range) then
                    unreachable_targets[target.slot] = {x=target.x, y=target.y}
                    if DEBUG then
                        debug_log(string.format(
                            "BOTSTRANDED f=%d room=%d enemy=%d slot=%d at=%d,%d",
                            frames, room, target.kind, target.slot,
                            target.x, target.y))
                    end
                end
                -- The exact tile/body search deliberately ignores live enemy
                -- bodies.  At close range its shortest route can therefore
                -- point straight through the target toward a nominal firing
                -- cell that the cartridge will never let the champion
                -- occupy.  Corvin's long Featherbarb recovery aligns on the
                -- free perpendicular axis first; once the sprites overlap a
                -- cardinal lane, the ordinary shot test below takes over.
                -- Keep this to that ranged kit: physical weapon routes and
                -- the other champions have distinct close-range contracts.
                local close_dx = target.x - px
                local close_dy = target.y - py
                if CLASS == 2 and held_style == "ranged"
                    and math.max(math.abs(close_dx), math.abs(close_dy)) <= 32 then
                    local perpendicular = nil
                    if math.abs(close_dx) >= math.abs(close_dy)
                        and math.abs(close_dy) > 5 then
                        perpendicular = close_dy > 0 and KEY_DOWN or KEY_UP
                    elseif math.abs(close_dx) < math.abs(close_dy)
                        and math.abs(close_dx) > 5 then
                        perpendicular = close_dx > 0 and KEY_RIGHT or KEY_LEFT
                    end
                    if perpendicular and can_step(px, py, perpendicular) then
                        recovery_step, recovery_ready = perpendicular, false
                    end
                end
                keys = recovery_ready
                    and (KEY_A + recovery_step) or recovery_step
            end
            if DEBUG and frames % 120 == 0 then
                debug_log(string.format(
                    "BOTRECOVER f=%d room=%d enemy=%d pos=%d,%d target=%d,%d step=%02X ready=%d left=%d",
                    frames, room, target.kind, px, py, target.x, target.y,
                    recovery_step or 0, recovery_ready and 1 or 0,
                    flank_timer))
            end
            flank_timer = flank_timer - 1
        elseif no_damage_frames > 240 then
            flank_timer, no_damage_frames = 240, 0
            local route = target_step(px, py, target.x, target.y, aim, routed_reach)
            if route == aim and not projectile_lane_clear(px, py, target.x, target.y, aim) then
                keys = cover_recovery_step(px, py, aim, math.floor(frames / 60))
            else
                keys = route + KEY_A
            end
        -- Sauran's Tail Spike and Vespine's Stinger are 48px lunges, not
        -- Wolfkin's adjacent claw. Treating all three as true melee walked
        -- these kits into contact damage and understated them. Hold a clear
        -- firing lane, dart back only when crowded, and fire the other beats.
        elseif held_style == "lunge" or held_style == "flail" or held_style == "spear" then
            local adx, ady = math.abs(dx), math.abs(dy)
            local reach = (adx > ady) and adx or ady
            local offaxis = (aim == KEY_UP or aim == KEY_DOWN) and adx or ady
            local near_range = held_style == "spear" and 36 or 28
            local fire_range = held_style == "spear" and 80 or 52
            local weapon_endpoint = routed_reach
            if not projectile_lane_clear(px, py, target.x, target.y, aim) then
                -- A Zelda-style feet box may let the hero stand below a wall
                -- while their weapon's origin is still inside it.  A coarse
                -- tile BFS can then repeatedly choose a nominally adjacent
                -- cell whose first pixel is blocked by the same pillar. The
                -- cheap tile route handles moving enemies; only after two
                -- seconds of unchanged HP do we pay for the exact feet-box
                -- search proven against Folding Stars. Rebuilding a 160x121
                -- pixel graph for every moving target would make long-form
                -- verification needlessly slower without changing play.
                if no_damage_frames > 120 then
                    local lane_step, lane_ready = fold_star_pixel_step(
                        room, px, py, target.x, target.y, aim, fire_range)
                    keys = lane_ready and (KEY_A + lane_step) or lane_step
                else
                    keys = target_step(px, py, target.x, target.y, aim, weapon_endpoint)
                end
            elseif CLASS == 0 and held_style == "lunge"
                and reach <= fire_range and offaxis > 5 and offaxis <= 12 then
                -- `target_step` deliberately works in 8px cells. Near an
                -- outer wall, a lunge can share that cell with a Wisp yet
                -- still miss by a full 11px. Finish the last perpendicular
                -- alignment in pixels before trusting the physical strike.
                if aim == KEY_UP or aim == KEY_DOWN then
                    keys = dx > 0 and KEY_RIGHT or KEY_LEFT
                else
                    keys = dy > 0 and KEY_DOWN or KEY_UP
                end
            elseif reach <= fire_range and offaxis > 5 then
                keys = target_step(px, py, target.x, target.y, aim, weapon_endpoint)
            elseif reach <= near_range then
                local retreat = (aim == KEY_UP and KEY_DOWN)
                    or (aim == KEY_DOWN and KEY_UP)
                    or (aim == KEY_LEFT and KEY_RIGHT) or KEY_LEFT
                keys = (frames % 3 == 0) and retreat or (KEY_A + aim)
            elseif reach <= fire_range then
                keys = KEY_A + aim
            else
                keys = KEY_A + target_step(px, py, target.x, target.y, aim, weapon_endpoint)
            end
        -- Claw Combo remains the roster's true melee weapon, but Wolfkin's
        -- current Fang form starts at the weapon edge and carries through a
        -- real 64px lane. Use that cardinal line when it is clear;
        -- the closer legacy claw forms still close to their adjacent swing
        -- geometry. This avoids teaching the pilot to absorb contact from a
        -- Skeleton simply because the weapon's newly visible thrust is longer.
        elseif held_style == "claw" then
            local claw_range = CLASS == 0 and 64 or 24
            if math.max(math.abs(dx), math.abs(dy)) <= claw_range
                and projectile_lane_clear(px, py, target.x, target.y, aim) then
                if math.abs(dx) >= math.abs(dy) and math.abs(dy) > 2 then
                    keys = dy > 0 and KEY_DOWN or KEY_UP
                elseif math.abs(dy) > math.abs(dx) and math.abs(dx) > 2 then
                    keys = dx > 0 and KEY_RIGHT or KEY_LEFT
                else
                    keys = KEY_A + aim
                end
            else
                keys = KEY_A + target_step(px, py, target.x, target.y, aim)
            end
        else
            -- Ranged shots are cardinal. At close diagonal range, first step
            -- onto the target's row/column; otherwise a vessel can orbit a
            -- large boss forever while every shot passes its corner.
            -- A roaming caster behind procgen cover is the inverse problem:
            -- the old perpendicular orbit can keep pressing into one wall
            -- while the target drifts along another, even though a valid
            -- body route to a cardinal bubble lane exists.  Route only the
            -- ranged-caster family to that lane; chasers retain their more
            -- responsive close-orbit behavior.
            local lane_caster = target.kind == 0
                -- A recombined Rift Ooze can settle behind a seeded pillar.
                -- Its stationary core is then the same cover-routing problem
                -- as a caster: perpendicular orbit merely walks the ranged
                -- champion along the wall while every bolt hits stone.
                or target.kind == 5 or target.kind == 8
                -- A Rope's long charge can cross an entire scrolling court.
                -- In a far-field ruin, the old ranged orbit kept firing into
                -- cover while the charger repeatedly reset on the other
                -- side. Route to one real cardinal lane first; the Rope
                -- still moves, attacks, and must be defeated normally.
                or target.kind == 9
                or target.kind == 19 or target.kind == 20 or target.kind == 21
                -- Dusk Midges are fast harriers, not cover-bound casters.
                -- Replanning a full BFS against their every drift spends no
                -- attack frames and lets a ten-HP foe own a room forever.
                -- Keep their fight on the responsive orbit/fire branch.
                or target.kind == 25 or target.kind == 32
            if held_style == "ranged" and lane_caster
                and not projectile_lane_clear(px, py, target.x, target.y, aim) then
                keys = target_step(px, py, target.x, target.y, aim, 6)
            elseif math.abs(dx) <= 32 and math.abs(dy) <= 32
                and (((aim == KEY_UP or aim == KEY_DOWN) and math.abs(dx) > 5)
                    or ((aim == KEY_LEFT or aim == KEY_RIGHT) and math.abs(dy) > 5)) then
                -- Close diagonal bodies can physically occupy the tempting
                -- one-pixel alignment step, especially in a southern ruin
                -- pocket. Use the collision-aware cardinal-lane route rather
                -- than holding directly into that body/wall seam forever.
                keys = target_step(px, py, target.x, target.y, aim, routed_reach)
            else
                -- Separate firing and movement frames. Holding perpendicular
                -- directions together aimed diagonal shots past cardinal targets.
                keys = (frames % 3 == 0) and move or (KEY_A + aim)
            end
        end
        -- A human can feel when a small hostile has entered their hurtbox;
        -- the old pilot only had projectile avoidance and therefore let the
        -- Tail Spike/Stinger kits repeatedly trade contact at point blank.
        -- Physical builds need a body buffer; Corvin retains its measured
        -- ranged panic behavior. This is read-only controller policy, not a
        -- cartridge-side damage or immunity adjustment.
        if target.giant == 0 and target.kind ~= 1 and not waiting_star then
            -- The compact Sentinel already owns the exact Warden branch
            -- above, including a collision-proven path to a shot lane and a
            -- close-lunge retreat. Running the generic small-body panic pass
            -- afterward reversed that path at 32px: UP toward the opening,
            -- then A+DOWN away from the Warden, forever. Preserve the more
            -- precise encounter policy for this one 16x16 required body.
            local body_range = math.max(math.abs(dx), math.abs(dy))
            local panic_range = held_style == "claw" and 12
                -- Preserve the measured Sauran/Vespine body buffer; this
                -- wider lane is for Wolfkin only after a lunge-weapon swap.
                or (held_style == "lunge" and CLASS == 0) and 24
                -- Stinger's 48px reach must hold its firing lane against a
                -- charging Rope. Its matched seed clears four bosses alive
                -- at zero panic retreat; the generic 16px retreat walks
                -- back into the Rope's reacquisition loop.
                or (held_style == "lunge" and CLASS == 4) and 0
                -- Tail Spike has the same 48px physical lane. Sauran's
                -- generic close-body buffer is useful against most enemies,
                -- but against a Rope it repeatedly retreats out of the one
                -- clean cardinal shot line and can turn the room into a
                -- multi-thousand-frame controller stall. Hold the authored
                -- lunge lane for this specific charger instead.
                or (held_style == "lunge" and CLASS == 1 and target.kind == 9) and 0
                -- Tail Spike retains its separately measured 16px buffer.
                -- Explicit experiments may still override it on matched seeds.
                or (held_style == "lunge" and LUNGE_PANIC_RANGE > 0)
                    and LUNGE_PANIC_RANGE
                or held_style == "flail" and 24
                or held_style == "spear" and 32
                -- Corvin's returning blade owns a clean Warden lane at
                -- 20..24px. Treat only true contact as panic range; the old
                -- 24px generic buffer replaced every attack on the 32px
                -- Sentinel body with a retreat at exactly its firing line.
                or (CLASS == 2 and 16 or 0)
            local contact_strike_lane = projectile_lane_clear(px, py, target.x, target.y, aim)
                and ((target.kind == 13 and held_style == "lunge" and body_range > 8)
                    -- Wolfkin's contact arc reaches the Leech safely from
                    -- this narrow 8..16px cardinal lane.  Without the
                    -- exception the generic claw panic rule replaced every
                    -- upward/downward hit with a retreat aimed away from the
                    -- target, producing a permanent no-damage loop.  Stay
                    -- conservative at <=8px, where an attachment/body trade
                    -- is the real threat.
                    or (target.kind == 13 and held_style == "claw"
                        and body_range > 8 and body_range <= 16)
                    -- Keese-like Flutterbats are only granted this exception
                    -- after the branch above achieved a real cardinal lane.
                    -- At <=8px the normal retreat still wins.
                    or (target.kind == 12 and held_style == "claw"
                        and body_range > 8 and body_range <= 16)
                    -- A Rope rests at the end of each charge. Wolfkin
                    -- arrived at exactly 12px, the claw panic boundary,
                    -- swung A+retreat away from it, then chased the next
                    -- charge to the far wall: 3,908 no-damage frames in
                    -- stage 1 room 29 once the faster draw (#924) shifted
                    -- the phase. Strike the resting Rope from this lane.
                    or (target.kind == 9 and held_style == "claw"
                        and body_range > 8 and body_range <= 16))
            -- Counter guards already own a close bait/rush/punish policy
            -- above. A Spear user caught at its 32px generic panic boundary
            -- can otherwise have that body-valid route replaced by A+retreat,
            -- firing every thrust away from the shield forever while neither
            -- body can cross the intervening cover seam.
            -- Lunge, Flail, and Spear already implement their own correctly
            -- aimed near-range retreat/fire cadence in the physical-weapon
            -- branch above. Re-running this generic pass points the weapon in
            -- the retreat direction and can likewise strand a Cantor behind
            -- cover. Reserve this fallback for the claw/ranged policies that
            -- do not own that earlier spacing loop.
            if panic_range > 0 and body_range <= panic_range
                and held_style ~= "lunge" and held_style ~= "flail"
                and held_style ~= "spear"
                and target.kind ~= 18 and target.kind ~= 30
                -- An exact pixel route has already proved how to leave this
                -- corner and establish a real attack lane. Replacing it with
                -- the generic contact retreat every other frame is the
                -- controller equivalent of cancelling its own path.
                and not sigil_pixel_active
                and not contact_strike_lane
                and not leech_needs_lane then
                local retreat = (aim == KEY_UP and KEY_DOWN)
                    or (aim == KEY_DOWN and KEY_UP)
                    or (aim == KEY_LEFT and KEY_RIGHT) or KEY_LEFT
                local side_a = (retreat == KEY_UP or retreat == KEY_DOWN)
                    and KEY_LEFT or KEY_UP
                local side_b = (side_a == KEY_LEFT) and KEY_RIGHT
                    or (side_a == KEY_RIGHT) and KEY_LEFT
                    or (side_a == KEY_UP) and KEY_DOWN or KEY_UP
                if can_step(px, py, retreat) then
                    keys = KEY_A + retreat
                elseif can_step(px, py, side_a) then
                    keys = KEY_A + side_a
                elseif can_step(px, py, side_b) then
                    keys = KEY_A + side_b
                end
            end
        end
        -- Sample the local projectile danger once; the later dodge pass
        -- reuses this observation instead of sampling a different frame.
        -- Sentry/Mirror/Prism patterns require committed fire-path movement;
        -- treating each rotating lane as a fresh dodge can suppress A forever.
        local threat = nil
        if not target or target.kind ~= 10
            and target.kind ~= 16 and target.kind ~= 22 then
            threat = projectile_threat(px, py)
        end
        observed_threat = threat
        -- The Facet Ram policy plans its own route and attack (#203). The
        -- generic signature cast aims at the body's centre, so inside 28px
        -- it walked Corvin and Picsean into the armored front casting B
        -- (run 4: both dead in room 0 inside eight seconds). The unpin
        -- bait does the same.
        if target.kind ~= 33 then
            keys = quintra_signature_keys(keys, target, aim, dx, dy, mp, mp_max,
                active_charge, waiting_star, frames, px, py, hp, threat)
        end
        -- Any branch can hold one input while neither body moves (#603):
        -- break a 120-frame freeze with no damage dealt. Giants own their
        -- own spacing, and a Fold Star is waited out on purpose.
        if target.giant == 0 and target.kind ~= 11 and target.kind ~= 33 then
            keys = recovery_unpin_keys(keys, px, py, aim, frames, room,
                target, mp)
        end
        -- Ordinary dungeon encounters are deliberately not all arena locks.
        -- Any champion can spend minutes pursuing a self-splitting Ooze or a
        -- fast flyer in a room whose forward door is already open. After a
        -- real six-second no-damage observation, take that authored exit
        -- rather than incorrectly turning optional combat into a progression
        -- requirement. The required Sigil room (2), miniboss (3), shop/rest
        -- choices, bosses, and towns remain under their normal objective
        -- policy.
        optional_local_room = dungeon_local(room, emu:read8(RS + 11))
        optional_room_is_town = is_town_room(room)
        optional_stage_size = dungeon_size(emu:read8(RS + 11))
        optional_open_room = target.giant == 0
            and world_mode == 0 and not optional_room_is_town
            and not (SEALED ~= 0 and emu:read8(SEALED) ~= 0)
            -- Open doors mean exactly what they show. Preserve the authored
        -- the current generated mission role, shop, sanctuary, and giant
        -- objectives; every
            -- other unsealed combat room may be yielded after a measured
            -- no-damage stall. This keeps the new two-fixture critical route
            -- meaningful without turning the expanded dungeon into a hidden
            -- kill-everything corridor.
            -- Preserve the current dependency. A completed Sigil/Warden room
            -- may still contain unrelated survivors, but its visible open
            -- doors must regain their ordinary optional-combat meaning once
            -- the graph advances to the next role.
            and optional_local_room ~= mission_goal_cell()
            and optional_local_room ~= (optional_stage_size - 3)
            and optional_local_room ~= (optional_stage_size - 2)
        -- The opening room is optional. The two fragile short-range kits
        -- preserve the run after one lost heart instead of trading required-
        -- room health for loose drops. In room 1, however, yielding beside a
        -- charging Rope can leave its live body between the pilot and door;
        -- fight there unless the ordinary no-damage stall rule fires. The
        -- other kits retain their profitable optional fights throughout.
        local opening_damage_bailout = (CLASS == 0 or CLASS == 4)
            and optional_local_room == 0
            and room_age > 180 and hp <= hp_max - 2
        local sauran_critical_bailout = CLASS == 1
            and room_age > 120 and hp <= 4
        -- A blocked exit (#924): in a 248px court door_step reads the
        -- compact 20x17 map and can aim at a pillar on the west edge
        -- (stage 7 room 171). The pilot then pressed into it for the rest
        -- of the run, past a 1-HP champion. When the exit has not moved the
        -- hero for three seconds, fight again for fifteen before retrying.
        if optional_open_room and (exit_blocked_until or 0) <= frames
            and (target_stall_frames > 360
                -- Several mobile enemies can alternate as nearest target
                -- without any one slot owning the six-second watchdog. An
                -- open room is explicitly optional, so after fifteen seconds
                -- take its visible route rather than donating the run to a
                -- target-selection tie. Required fixtures and sealed arenas
                -- are excluded above and still demand completion.
                or room_age > 900
                or opening_damage_bailout or sauran_critical_bailout) then
            local exit_step = door_step(px, py)
            if sauran_critical_bailout and active_charge == 0 and mp >= 2 then
                -- Activate the actual body/projectile shield while taking
                -- the visible exit. Once its cooldown is live, ordinary A
                -- remains armed on following route frames. (The B release
                -- that actually casts it is shaped just before tick().)
                keys = exit_step + KEY_B; b_ward_req = true
            else
                keys = exit_step + KEY_A
            end
            optional_exit = true
            if px == exit_pin_x and py == exit_pin_y then
                exit_pin_frames = exit_pin_frames + 1
                if exit_pin_frames >= 180 then
                    exit_blocked_until, exit_pin_frames = frames + 900, 0
                    if DEBUG then
                        debug_log(string.format(
                            "BOTEXITPIN f=%d room=%d pos=%d,%d",
                            frames, room, px, py))
                    end
                end
            else
                exit_pin_x, exit_pin_y, exit_pin_frames = px, py, 0
            end
            if DEBUG and (target_stall_frames == 361 or opening_damage_bailout
                    or sauran_critical_bailout) then
                debug_log(string.format(
                    "BOTEXIT f=%d room=%d enemy=%d hp=%d reason=%s",
                    frames, room, target.kind, target.hp,
                    target_stall_frames > 360 and "stalled" or "damage"))
            end
        end
    -- Shops are optional recovery/build choices. Every champion gets a
    -- generous body-valid approach, then the deadline above yields to the
    -- route if terrain or an interaction edge defeats that attempt.
    elseif shop then
        local dx, dy = shop.x - px, shop.y - py
        local direct
        if math.abs(dx) > math.abs(dy) then
            direct = dx > 0 and KEY_RIGHT or KEY_LEFT
        else
            direct = dy > 0 and KEY_DOWN or KEY_UP
        end
        if is_town_room(room) and emu:read8(RS + 19) == 1 then
            -- Market wares share one long counter row, and every sale is a
            -- walk-into interaction. Reach the chosen shelf through the
            -- clear upper aisle before descending at its own x-coordinate;
            -- a shortest tile path can otherwise cross and auto-buy the
            -- intervening weapon trade.
            local approach_x = shop.x - 8
            if px == approach_x then
                -- Once aligned with the selected shelf, keep descending
                -- through its interaction edge. Re-centering y first on
                -- every frame creates a 52/53 oscillation and never buys.
                keys = KEY_DOWN
            elseif py < 52 then keys = KEY_DOWN
            elseif py > 52 then keys = KEY_UP
            elseif px < approach_x then keys = KEY_RIGHT
            else keys = KEY_LEFT end
        else
            -- A shop ware sells through the cartridge's exact feet-anchored
            -- overlap (player x+2..13/y+8..15 against a 6px ware). Use the
            -- full-body one-pixel route to a centered overlap coordinate.
            -- The coarse combat pathfinder can call a nearby horizontal tile
            -- "close enough" and alternate left/right forever when vertical
            -- scenery blocks that row.
            local goal_x, goal_y = shop.x - 8, shop.y - 12
            if goal_x < 0 then goal_x = 0
            elseif goal_x > QUINTRA_ARENA_W - 16 then
                goal_x = QUINTRA_ARENA_W - 16
            end
            if goal_y < 0 then goal_y = 0
            elseif goal_y > QUINTRA_ARENA_H - 16 then
                goal_y = QUINTRA_ARENA_H - 16
            end
            keys = body_goal_step(px, py, goal_x, goal_y)
        end
    elseif loot then
        local dx, dy = loot.x - px, loot.y - py
        local direct = math.abs(dx) > math.abs(dy)
            and (dx > 0 and KEY_RIGHT or KEY_LEFT)
            or (dy > 0 and KEY_DOWN or KEY_UP)
        -- Persistent objectives (notably the Rift Sigil) do not magnetize.
        -- A direct D-pad line can press into a pillar forever, so route the
        -- full champion body to the pickup's tile before its normal contact
        -- box finishes collection.
        -- Sigils are hard gates, so every stage deserves the same exact
        -- feet-box route.  A seed-2 Vespine run exposed the old stage-8-only
        -- exception: a visible early Sigil behind procgen cover could make a
        -- coarse tile plan loop forever around its real collision footprint.
        -- This remains pure controller input; it merely gives the agent the
        -- same body-valid path a player has to the required fixture.
        if loot.kind == 11 then
            keys = sigil_pixel_step(room, px, py, loot.x, loot.y)
            if keys ~= nil then sigil_pixel_active = true
            else keys = target_step(px, py, loot.x, loot.y, direct, 0) end
        elseif boss_relic_pending ~= 0 and loot.kind == 3 then
            -- Guaranteed colossus relics linger for only four seconds. Near
            -- a top-edge boss projection, the coarse pickup route can call
            -- an already-adjacent cell "close enough" and answer blocked UP
            -- until the orb expires. Route the real feet box to a centered
            -- overlap coordinate; collision collects it before that exact
            -- endpoint if the generous pickup box is reached sooner.
            local goal_x = loot.x - 6
            local goal_y = loot.y - 10
            local relic_max_x = QUINTRA_ARENA_W - 14
            local relic_max_y = QUINTRA_ARENA_H - 16
            if goal_x < 0 then goal_x = 0
            elseif goal_x > relic_max_x then goal_x = relic_max_x end
            if goal_y < 0 then goal_y = 0
            elseif goal_y > relic_max_y then goal_y = relic_max_y end
            keys = body_goal_step(px, py, goal_x, goal_y)
            -- The cart refuses a relic it cannot take (full Pack or a capped
            -- stat: refuse_no_room / refuse_capped_item) and leaves it on the
            -- floor. The pilot stood on one for 33,000 frames (#603, Sauran
            -- Frost room 86). Two seconds of overlap in total (the route
            -- jostles on and off it) without collection is a refusal: count
            -- it missed and go on.
            if px + 16 > loot.x and loot.x + 6 > px
                and py + 16 > loot.y and loot.y + 6 > py then
                boss_relic_refused = (boss_relic_refused or 0) + 1
            end
            if boss_relic_refused >= 120 then
                if DEBUG then
                    debug_log(string.format(
                        "BOTRELICREFUSED f=%d room=%d relic=%d,%d item=%d",
                        frames, room, loot.x, loot.y, boss_relic_item_id or -1))
                end
                if boss_relic_item_id == 20 and PL ~= 0
                    and emu:read8(PL + 1) >= 16
                    and emu:read8(PL + 2) >= emu:read8(PL + 1) then
                    boss_relics_capped = boss_relics_capped + 1
                else
                    boss_relics_missed = boss_relics_missed + 1
                end
                boss_relic_pending, boss_relic_refused = 0, 0
                boss_relic_ignore = {room=room, x=loot.x, y=loot.y}
                keys = 0
            end
            if DEBUG and frames % 60 == 0 then
                debug_log(string.format(
                    "BOTRELICROUTE f=%d room=%d pos=%d,%d relic=%d,%d goal=%d,%d step=%02X",
                    frames, room, px, py, loot.x, loot.y, goal_x, goal_y, keys or 0))
            end
        else
            keys = target_step(px, py, loot.x, loot.y, direct, 0)
            -- #1546: give up on a drop the route never closes on; the next
            -- frame's pickup_target skips it.
            if boss_relic_pending == 0 then loot_pursuit_stale(loot, px, py, frames) end
            if DEBUG and boss_relic_pending ~= 0 and frames % 120 == 0 then
                debug_log(string.format(
                    "BOTRELICROUTE f=%d room=%d pos=%d,%d relic=%d,%d step=%02X",
                    frames, room, px, py, loot.x, loot.y, keys or 0))
            end
        end
    else
        keys = door_step(px, py) + KEY_A
    end
    if FINAL_EDGE_RECOVERY and world_mode == 0 and emu:read8(RS + 11) == 8
        and not target and not loot and not shop and px >= 128 then
        keys = KEY_LEFT
    end
    if optional_exit then
        -- The exit has already been selected with the live board's body-aware
        -- `door_step`.  Do not let combat-only unstick, body-dash, or border
        -- guards turn back toward an enemy that the cartridge does not require
        -- the player to kill. This is ordinary controller input policy only.
        target, observed_threat = nil, nil
        dodge_phase, body_dash_ready = 0, false
        escape_timer, wall_follow_dir, wall_follow_min = 0, 0, 0
    end
    -- Riftwild rooms are traversal pressure, not mandatory combat clears.
    -- Still, marching through a Hornet's body until the next doorway is not
    -- meaningful route play. Briefly step away from nearby bodies while
    -- keeping A held, then resume the authored gate route next beat.
    local world_flee = 0
    if overworld_threat and not world_required_guard then
        local dx, dy = overworld_threat.x - px, overworld_threat.y - py
        -- Optional Riftwild fights are never worth a trade. Keep a wide
        -- body-and-projectile buffer at every health level, then resume the
        -- authored exit route as soon as the nearby threat is behind us.
        local flee_radius = 56
        if math.max(math.abs(dx), math.abs(dy)) < flee_radius then
            local flee
            -- Prefer the graph-aware exit step over a local flee.  It has
            -- already selected and centered the actual door; a raw "away"
            -- move can keep the pilot in the enemy's lane forever instead
            -- of ending this optional encounter by crossing the boundary.
            local route = door_step(px, py)
            if route ~= 0 and can_step(px, py, route) then flee = route end
            if flee == nil and math.abs(dx) >= math.abs(dy) then
                flee = dx >= 0 and KEY_LEFT or KEY_RIGHT
            elseif flee == nil then
                flee = dy >= 0 and KEY_UP or KEY_DOWN
            end
            if not can_step(px, py, flee) then
                local alternatives = {KEY_UP, KEY_RIGHT, KEY_DOWN, KEY_LEFT}
                for _, candidate in ipairs(alternatives) do
                    if can_step(px, py, candidate) then
                        flee = candidate
                        break
                    end
                end
            end
            if can_step(px, py, flee) then world_flee = flee end
        end
    end
    -- The tile path can point through a locally blocked feet-box state near a
    -- pillar corner. After the stall threshold, follow that solid edge for at
    -- least one body width and until the planned cardinal is truly open, then
    -- return to BFS.
    if not target and not loot and not shop and world_mode == 0
        and not optional_exit
        and (wall_follow_dir ~= 0 or frames - route_start_frame > 3600) then
        local planned = direction_from_keys(keys)
        if wall_follow_dir ~= 0 then
            if wall_follow_min > 0 then wall_follow_min = wall_follow_min - 1 end
            if wall_follow_min == 0 and planned ~= 0 and can_step(px, py, planned) then
                wall_follow_dir = 0
            elseif can_step(px, py, wall_follow_dir) then
                keys = wall_follow_dir + KEY_A
            else
                wall_follow_dir = (wall_follow_dir == KEY_UP) and KEY_DOWN
                    or (wall_follow_dir == KEY_DOWN) and KEY_UP
                    or (wall_follow_dir == KEY_LEFT) and KEY_RIGHT or KEY_LEFT
                if can_step(px, py, wall_follow_dir) then
                    keys = wall_follow_dir + KEY_A
                else
                    wall_follow_dir = 0
                end
            end
        elseif planned ~= 0 and not can_step(px, py, planned) then
            if planned == KEY_LEFT or planned == KEY_RIGHT then
                wall_follow_dir = can_step(px, py, KEY_UP) and KEY_UP or KEY_DOWN
            else
                wall_follow_dir = can_step(px, py, KEY_LEFT) and KEY_LEFT or KEY_RIGHT
            end
            wall_follow_min = 24
            if can_step(px, py, wall_follow_dir) then keys = wall_follow_dir + KEY_A end
        end
    else
        wall_follow_dir, wall_follow_min = 0, 0
    end
    -- Tile routes and direct melee pursuit can both disagree with the
    -- runtime's pixel body collision. Make a sustained perpendicular
    -- sidestep after a short stationary interval instead of repeating a
    -- blocked input forever. This remains controller-only play.
    -- Cleared-room BFS often pauses briefly to align a 12px body with an 8px
    -- tile corridor. Do not mistake that precision work for a combat wedge:
    -- give routing longer, then use a shorter nudge so the planned path gets
    -- most frames. Direct pursuit still recovers aggressively.
    local stuck_limit = (not target and not loot and not shop) and 60 or 20
    if sigil_pixel_active then
        -- The mandatory Sigil uses a one-pixel, full-body route that is
        -- rebuilt from the live position whenever movement skips a cached
        -- node. Generic thirty-frame "combat" escapes treated its brief
        -- collision alignment pauses as a stall and repeatedly kicked the
        -- pilot off that proven route—most visibly into a stage-three spike
        -- loop. Let the exact objective route retain input priority.
        escape_timer = 0
        still_frames = 0
    elseif escape_timer == 0 and not optional_exit
        and still_frames > stuck_limit then
        -- A wall pocket can block the intended direction AND both
        -- perpendiculars. Cycle all four cardinals across recovery attempts
        -- so the agent eventually backs out instead of oscillating forever.
        if not target and not loot and not shop then
            local route_escape_dirs = {
                KEY_RIGHT + KEY_DOWN, KEY_LEFT + KEY_DOWN,
                KEY_LEFT + KEY_UP, KEY_RIGHT + KEY_UP,
                KEY_RIGHT, KEY_DOWN, KEY_LEFT, KEY_UP,
            }
            escape_index = (escape_index % 8) + 1
            escape_dir = route_escape_dirs[escape_index]
            escape_timer = 60
        else
            local combat_escape_dirs = {KEY_RIGHT, KEY_DOWN, KEY_LEFT, KEY_UP}
            escape_index = (escape_index % 4) + 1
            escape_dir = combat_escape_dirs[escape_index]
            escape_timer = 30
        end
        still_frames = 0
    end
    if escape_timer > 0 and not sigil_pixel_active and not optional_exit then
        keys = escape_dir + KEY_A
        escape_timer = escape_timer - 1
    end
    -- Proactively use the public dodge-dash against nearby hostile bullets.
    -- This is still controller-only: read instrumentation chooses an escape
    -- direction, then performs the same press/release/double-tap as a player.
    -- Once a Sentry is selected, commit to the BFS-selected lane instead of
    -- letting each of its telegraphed crossfire shots restart the route. Its
    -- low damage and long cadence make this an honest controller trade: the
    -- pilot may still take a hit, but it can now demonstrate whether the
    -- hazard is killable rather than endlessly dodging at the room's edge.
    -- Picsean's Tidal Wave grants a brief body-blocking Undertow guard. In
    -- Riftwild, encounters are optional and the route can narrow to a single
    -- exit lane, so use that real B ability to cross a nearby body instead of
    -- repeatedly trying to sidestep into a wall. This is not a game-state
    -- edit: it is the same two-MP button press available to a player.
    local world_body_close = overworld_threat
        and math.max(math.abs(overworld_threat.x - px),
            math.abs(overworld_threat.y - py)) <= 32
    -- Sauran's class answer is its projectile-breaking B shield. At full
    -- simulation speed, repeatedly dashing around optional Riftwild shots
    -- could pull the slower vessel off its authored route for an entire run.
    -- Use the actual shield edge instead; its cooldown prevents spam.
    -- Tidal Wave is valuable on the trail, but a stationary cast after two
    -- real hits on one screen lets an optional body pin the pilot regardless
    -- of whether the local path tile happens to be grass or stone. Preserve
    -- the authored exit input for that observed emergency; this is controller
    -- policy, never a ROM immunity or entity mutation.
    local world_guard_requested = false
    -- `loot` may deliberately clear a live target when a wounded pilot can
    -- collect a visible heart.  The hit observer above can still have armed
    -- a body dash from that target on the same frame, so require the current
    -- combat target here rather than dereferencing the stale observation.
    -- The pickup remains the correct priority and the next close body hit
    -- will arm another ordinary dash; most importantly, the controller must
    -- never abort a certification run on this valid state transition.
    local reaper_body = (target and target.kind == 34) and target
        or (world_mode == 0 and reaper_windup_body()) or nil
    local reaper_cut = world_mode == 0 and reaper_release_in(reaper_body) or nil
    -- One reaper dash per cast: re-arming when the first lunge ends spent
    -- room.c's dash cooldown again just before the release, and the
    -- in-flight dodge then had no dash left (#603, stage-4 court).
    if reaper_cut == nil and dodge_phase == 0 then reaper_dashing = false end
    -- ai_data[3] counts the Reaper's own updates, which run slower than bot
    -- frames in a busy room: a cut of 10 was still 1 twenty-three frames
    -- later, so the dash spent its i-frames early and the retry met room.c's
    -- dash cooldown (#603). Measure the tick rate over the wind-up and fire
    -- when the release is about seven bot frames out.
    local reaper_eta = nil
    if reaper_cut ~= nil then
        if reaper_prev_cut ~= nil and reaper_cut < reaper_prev_cut then
            local r = (reaper_prev_cut - reaper_cut)
                / math.max(1, frames - reaper_prev_frame)
            reaper_rate = reaper_rate and (reaper_rate + r) / 2 or r
            reaper_prev_cut, reaper_prev_frame = reaper_cut, frames
        elseif reaper_prev_cut == nil or reaper_cut > reaper_prev_cut then
            reaper_prev_cut, reaper_prev_frame = reaper_cut, frames
        end
        reaper_eta = reaper_cut / math.max(0.2, reaper_rate or 1)
    else
        reaper_prev_cut = nil
    end
    -- Time the dash on the scythe's arrival, not its release: it is aimed
    -- at release and flies two pixels a frame on its major axis, so from
    -- 32 px it landed ~25 frames after a dash fired at release - 7, past the
    -- lunge's 14 i-frames (Sauran and Vespine stage-4 court seeds, #603).
    -- The lunge starts ~5 frames in, so i-frames span about frames 5-19.
    -- From farther out the predicted-threat dodge below answers it in
    -- flight, with the dash cooldown still free.
    local reaper_arrival = reaper_eta ~= nil
        and reaper_eta + math.max(math.abs(px - reaper_body.x),
            math.abs(py - reaper_body.y)) / 2 or nil
    local reaper_near = reaper_arrival ~= nil and reaper_arrival <= 12
    -- #928: with the planner on, a hero who can walk out of the cast's lane
    -- never spends the dash on it, and the wind-up only steers toward such a
    -- spot. The pre-release dash stays for the point-blank case it exists
    -- for: no walking escape anywhere in reach.
    if reaper_cut == nil then scythe_windup_commit = nil end
    windup_escapable = SCYTHE_PLAN and reaper_cut ~= nil and dodge_phase == 0
        and scythe_escapable(px, py, reaper_body.x, reaper_body.y)
    if windup_escapable then
        -- A release now still leaves a walking escape: spend neither the
        -- dash nor room.c's dash cooldown. The late wind-up steer below
        -- keeps the route from walking somewhere that has none.
    elseif reaper_near and not reaper_dashing then
        -- Dash across the Reaper's line as the scythe leaves: the double tap
        -- needs ~6 frames, and its i-frames carry the hero through a cast
        -- released point-blank at a melee kit (two Wolfkin cadence seeds
        -- died to it, #603).
        local dx, dy = px - reaper_body.x, py - reaper_body.y
        if math.abs(dx) >= math.abs(dy) then
            dodge_dir = can_step(px, py, KEY_UP) and KEY_UP or KEY_DOWN
        else
            dodge_dir = can_step(px, py, KEY_LEFT) and KEY_LEFT or KEY_RIGHT
        end
        -- Phase 9 releases first, so both taps are fresh edges even when the
        -- route was already holding that direction (room.c reads `pressed`).
        -- The lunge then starts ~5 frames in, near cut 3; its 14 i-frames
        -- cover the release.
        -- It pre-empts any other dodge still in flight.
        dodge_phase, dodge_count, reaper_dashing = 9, dodge_count + 1, true
        if DEBUG then
            debug_log(string.format("BOTREAPERDASH f=%d room=%d cut=%d rate=%.2f pos=%d,%d reaper=%d,%d dir=%02X",
                frames, room, reaper_cut, reaper_rate or -1, px, py, reaper_body.x, reaper_body.y, dodge_dir))
        end
    elseif reaper_cut ~= nil and dodge_phase == 0 then
        -- Earlier in the wind-up: start no other dash, so room.c's 30-frame
        -- dash cooldown is free at the release (a Picsean bubble-dodge spent
        -- it and the Reaper dash never lunged, #603), and back away along the
        -- major axis to give the scythe flight time.
        local dx, dy = px - reaper_body.x, py - reaper_body.y
        local away
        if math.abs(dx) >= math.abs(dy) then away = dx >= 0 and KEY_RIGHT or KEY_LEFT
        else away = dy >= 0 and KEY_DOWN or KEY_UP end
        if can_step(px, py, away) then keys = away end
    elseif world_mode == 0 and dodge_phase == 0 and reaper_body_away(px, py) then
        -- Too close to the Reaper's body: step clear, keeping A/B so a
        -- lined-up shot or strike still fires (#203).
        keys = reaper_body_away(px, py) | (keys & (KEY_A | KEY_B))
    elseif world_mode == 0 and dodge_phase == 0
        and facet_ram_lane_away(px, py,
            target and target.kind == 33 and target.slot or nil) then
        -- An escort Ram's rear shot is due and the hero is in its lane.
        keys = facet_ram_lane_away(px, py,
            target and target.kind == 33 and target.slot or nil)
            | (keys & (KEY_A | KEY_B))
    elseif body_dash_ready and target and world_mode == 0 and dodge_phase == 0 then
        dodge_dir = body_dash_dir(px, py, target)
        dodge_phase, dodge_count = 1, dodge_count + 1
        body_dash_frames, body_dash_source = 0, 255
        if DEBUG then
            debug_log(string.format(
                "BOTBODYDASH f=%d room=%d pos=%d,%d target=%d@%d,%d dir=%02X",
                frames, room, px, py, target.kind, target.x, target.y, dodge_dir))
        end
    elseif ABILITY_POLICY == "smart" and CLASS == 3 and world_body_close
        and world_contact_hits < 2
        and active_charge == 0 and mp >= 2 then
        keys = KEY_B
        world_guard_requested = true
        dodge_phase, dodge_cooldown = 0, 30
    elseif ABILITY_POLICY == "smart" and CLASS == 1
        -- Not the Reaper's scythe: the ward took that branch with a
        -- one-frame B (no shield ever formed) and pre-empted the sideways
        -- dodge below, cutting Sauran to one heart (#603, stage-4 court).
        and observed_threat and not observed_threat.mortal
        and active_charge == 0 and mp >= 2 then
        keys = KEY_B; b_ward_req = true
        dodge_phase, dodge_cooldown = 0, 30
    elseif ABILITY_POLICY == "smart" and CLASS == 3 and observed_threat
        -- Undertow handles a broad nearby warning.  Once the read-only
        -- collision predictor says the six-pixel hero box will actually be
        -- hit, preserve the real double-tap dodge below instead of consuming
        -- the barrier and hiding that response from the trace/RL dataset.
        and observed_threat.hit_in == nil and active_charge == 0 and mp >= 2 then
        keys = KEY_B
        dodge_phase, dodge_cooldown = 0, 30
    elseif dodge_phase == 0 and dodge_cooldown > 0 and observed_threat
        and observed_threat.mortal then
        -- The scythe is inbound but the last dash still holds the cooldown,
        -- so the dodge below cannot fire and the route walked on into the
        -- lane (a dash at f7264, then the scythe at f7298 cut Vespine
        -- 16 -> 2 on the miniboss_escorts seed, #603). Its 16-frame warning
        -- leaves room for a plain sidestep out of a 2 px/frame lane.
        -- Keep a side once taken while it still steps: re-choosing every
        -- frame flip-flopped in a corner.
        if scythe_side_frames == 0 or not can_step(px, py, scythe_side) then
            scythe_side = mortal_side_key(px, py, observed_threat)
        end
        scythe_side_frames = observed_threat.hit_in + 16
        keys = scythe_side | (keys & (KEY_A | KEY_B))
    elseif dodge_phase == 0 and scythe_side_frames > 0
        and not (dodge_cooldown == 0 and observed_threat) then
        -- Still clearing it: the lane reads empty from beside it, but the
        -- scythe has not passed yet.
        keys = scythe_side | (keys & (KEY_A | KEY_B))
    elseif dodge_phase == 0 and dodge_cooldown == 0 and observed_threat
        -- Picsean's broad proximity signal is useful for the wave's barrier,
        -- but a double-tap should be reserved for an actual incoming lane.
        -- Other kits retain their established proximity policy.
        and (CLASS ~= 3 or observed_threat.hit_in ~= nil) then
        dodge_dir = quintra_projectile_dash_dir(px, py,
            observed_threat.x, observed_threat.y)
        if observed_threat.mortal then
            -- Leave the scythe's lane sideways. "Away from the shot" ran
            -- along its line, ahead of a 2 px/frame scythe and into a wall
            -- (#603). Take the side the hero already leans to.
            dodge_dir = mortal_side_key(px, py, observed_threat)
            -- After the lunge, keep to that side until the scythe is past:
            -- from beside the lane it reads clear, and the route walked
            -- straight back into it as the i-frames ran out (#603, Sauran
            -- stage-4 court).
            scythe_side, scythe_side_frames = dodge_dir, observed_threat.hit_in + 16
        end
        -- The room-three Sentinel can chase a slow Tail Spike user all the
        -- way to a north wall.  A projectile below the hero then correctly
        -- reads as an upward threat, but UP is no longer an escape: it feeds
        -- the hero into the wall and the large body can re-contact every
        -- iframe cycle.  Preserve the bullet dodge as a legal lateral step
        -- in that exact sealed, boss-below geometry.  This is not a global
        -- edge rule—ordinary rooms and other projectile lanes retain their
        -- closest-away direction.
        if CLASS == 1 and world_mode == 0
            and current_room_is_warden()
            and SEALED ~= 0 and emu:read8(SEALED) ~= 0
            and py <= 24 and target and target.y > py and dodge_dir == KEY_UP then
            local left_ok, right_ok = can_step(px, py, KEY_LEFT), can_step(px, py, KEY_RIGHT)
            if left_ok and right_ok then
                dodge_dir = (math.abs((px - 1) - observed_threat.x)
                    >= math.abs((px + 1) - observed_threat.x)) and KEY_LEFT or KEY_RIGHT
            elseif left_ok then
                dodge_dir = KEY_LEFT
            elseif right_ok then
                dodge_dir = KEY_RIGHT
            end
        end
        -- A boss's 32px visual pressure is a different hazard from an 8px
        -- bullet. When this opt-in research floor is active, do not let a
        -- bullet-only choice steer directly into the selected giant body.
        -- It evaluates only the next ordinary D-pad step and keeps the
        -- original dodge untouched whenever it already maintains clearance.
        if GIANT_DODGE_FLOOR > 0 and target and target.kind == 1
            and target.giant ~= 0 then
            local function giant_dodge_clearance(key)
                local nx = px + (key == KEY_RIGHT and 1 or key == KEY_LEFT and -1 or 0)
                local ny = py + (key == KEY_DOWN and 1 or key == KEY_UP and -1 or 0)
                return math.max(math.abs(nx - target.x), math.abs(ny - target.y))
            end
            if giant_dodge_clearance(dodge_dir) < GIANT_DODGE_FLOOR then
                local candidate, best = dodge_dir, giant_dodge_clearance(dodge_dir)
                for _, key in ipairs({KEY_UP, KEY_RIGHT, KEY_DOWN, KEY_LEFT}) do
                    local clear = giant_dodge_clearance(key)
                    if can_step(px, py, key) and clear > best then
                        candidate, best = key, clear
                    end
                end
                dodge_dir = candidate
            end
        end
        dodge_phase, dodge_count = 1, dodge_count + 1
        if DEBUG then
            debug_log(string.format(
                "BOTDODGE f=%d room=%d pos=%d,%d shot=%d,%d target=%s dir=%02X",
                frames, room, px, py, observed_threat.x, observed_threat.y,
                target and string.format("%d@%d,%d", target.kind, target.x, target.y)
                    or "-", dodge_dir))
        end
    end
    -- The CGB loop may poll once across two emulator frames. Hold every beat
    -- for two frames so neither press edge can fall between cartridge polls.
    if dodge_phase == 9 then keys, dodge_phase = 0, 1
    elseif dodge_phase == 1 then
        -- Scythe dodges keep their own policy (#928): a dash into a wall
        -- still grants i-frames, which is a valid answer to a mortal cast.
        dodge_scythe_now = reaper_dashing or scythe_side_frames > 0
        if world_mode == 0 and not dodge_scythe_now then
            dodge_dir = dodge_live_dir(px, py, dodge_dir, frames)
        end
        dodge_start_x, dodge_start_y = px, py
        dodge_start_dir = dodge_scythe_now and 0 or dodge_dir
        keys, dodge_phase = dodge_dir, 2
    elseif dodge_phase == 2 then keys, dodge_phase = dodge_dir, 3
    elseif dodge_phase == 3 then keys, dodge_phase = 0, 4
    elseif dodge_phase == 4 then keys, dodge_phase = 0, 5
    elseif dodge_phase == 5 then keys, dodge_phase = dodge_dir, 6
    elseif dodge_phase == 6 then keys, dodge_phase = dodge_dir, 7
    elseif dodge_phase == 7 then keys, dodge_phase = 0, 8
    elseif dodge_phase == 8 then
        keys, dodge_phase, dodge_cooldown = 0, 0, 60
        dodge_note_result(px, py, frames)
    end
    -- A covered Sentinel can remain close enough to keep producing harmless
    -- shots while the normal shield/dodge priority repeatedly interrupts the
    -- body-valid route that the no-damage watchdog already chose. Once that
    -- watchdog has proved the lane is stale, commit every held weapon to the
    -- exact ordinary-input route until it reconnects or changes HP. This was
    -- originally Sauran-only; a late Picsean run that had traded BubbleBolt
    -- for Astral Spear then dodged harmless Warden shots for 90,000 frames
    -- while standing in a valid long thrust lane. The cartridge is untouched:
    -- the pilot merely honors the route it already computed.
    -- This remains limited to the required Sentinel, never a giant.
    if target and target.kind == 1 and target.giant == 0
        and flank_timer > 0 then
        if CLASS == 1 and py < 8 and target.y <= 16
            and math.abs(target.x - px) > 20
            and can_step(px, py, KEY_DOWN) then
            -- Preserve the ceiling-lane correction above after the watchdog
            -- has armed.  This recovery block otherwise recomputed the same
            -- coarse UP route and overwrote the deliberate inward step.
            keys = KEY_DOWN
        else
            local recovery_range = held_style == "ranged" and 140
                or held_style == "spear" and 88
                or held_style == "claw" and 64
                or held_style == "flail" and 56 or 52
            local warden_step, warden_ready = fold_star_pixel_step(
                room, px, py, target.x, target.y, 0, recovery_range)
            keys = warden_ready and (KEY_A + warden_step) or warden_step
        end
        dodge_phase = 0
    end
    -- Gloom Leeches are intentionally shaken loose by a double-tap dash.
    -- Exercise that public controller mechanic instead of letting a latched
    -- enemy bias melee samples when its body overlaps nearby terrain.
    if leech_attached() or shake_phase ~= 0 then
        if shake_phase == 0 then
            -- Preserve the established rightward shake for every champion's
            -- paired replay. Picsean alone has the measured edge-latch
            -- failure: only after her first dash fails to detach the leech
            -- does she choose a walkable double-tap direction.
            shake_dir = (CLASS == 3 and shake_cycle ~= 0)
                and quintra_leech_shake_dir(px, py, shake_cycle - 1)
                or KEY_RIGHT
            keys, shake_phase = shake_dir, 1
        elseif shake_phase == 1 then keys, shake_phase = shake_dir, 2
        elseif shake_phase == 2 then keys, shake_phase = 0, 3
        elseif shake_phase == 3 then keys, shake_phase = 0, 4
        elseif shake_phase == 4 then keys, shake_phase = shake_dir, 5
        elseif shake_phase == 5 then keys, shake_phase = shake_dir, 6
        elseif shake_phase == 6 then keys, shake_phase = 0, 7
        else
            keys, shake_phase = 0, 0
            shake_cycle = shake_cycle + 1
        end
    end
    -- Generic unstick/dodge recovery is useful in a sealed dungeon room, but
    -- must not erase a real Riftwild body-avoidance decision. Reapply the
    -- collision-checked flee step immediately before the world-edge guard.
    if world_flee ~= 0 and not world_guard_requested and not world_blocker then
        keys = world_flee + KEY_A
    end
    -- A dodge may override door_step for several frames. Keep it from
    -- carrying the agent through a non-route Riftwild boundary and undoing
    -- an entire authored graph hop; preserve A/B while steering inward.
    if world_mode == 1 then
        local wanted = world_route_dir(world_screen)
        local actions = keys % 16
        -- An enemy can pin the hero toward a non-route boundary. Let the
        -- evasive sidestep use the last safe body-width near that edge, then
        -- turn inward before it accidentally crosses into another world cell.
        local near_guard = world_flee ~= 0 and 4 or 32
        local vertical_guard = world_flee ~= 0
            and (QUINTRA_ARENA_H - 20) or (QUINTRA_ARENA_H - 48)
        local horizontal_guard = world_flee ~= 0
            and (QUINTRA_ARENA_W - 20) or (QUINTRA_ARENA_W - 48)
        if wanted ~= 0 and py < near_guard and math.floor(keys / KEY_UP) % 2 == 1 then
            keys = actions + KEY_DOWN
        elseif wanted ~= 2 and py > vertical_guard and math.floor(keys / KEY_DOWN) % 2 == 1 then
            keys = actions + KEY_UP
        elseif wanted ~= 3 and px < near_guard and math.floor(keys / KEY_LEFT) % 2 == 1 then
            keys = actions + KEY_RIGHT
        elseif wanted ~= 1 and px > horizontal_guard and math.floor(keys / KEY_RIGHT) % 2 == 1 then
            keys = actions + KEY_LEFT
        end
    end
    -- A dungeon arrival places the hero beside the return door. A recovery
    -- nudge can otherwise cross that edge while pursuing a hostile, a sigil,
    -- or shop stock, sending the controller back into a just-cleared
    -- miniboss room instead of finishing the current objective. Keep it
    -- inward only at that arrival lip; ordinary forward doors stay available.
    if (target or loot or shop) and world_mode == 0
        -- A guaranteed boss relic can spawn in the safe top-edge strip well
        -- away from the actual doorway. Its explicit priority already keeps
        -- the pilot in the room, so do not bounce a valid pickup route off
        -- the generic arrival lip.
        and not (boss_relic_pending ~= 0 and loot and loot.kind == 3) then
        local entered = emu:read8(RS + 6)
        local actions = keys % 16
        if entered == 0 and py > QUINTRA_ARENA_H - 28
            and math.floor(keys / KEY_DOWN) % 2 == 1 then
            keys = actions + KEY_UP
        elseif entered == 2 and py < 12 and math.floor(keys / KEY_UP) % 2 == 1 then
            keys = actions + KEY_DOWN
        elseif entered == 1 and px < 12 and math.floor(keys / KEY_LEFT) % 2 == 1 then
            keys = actions + KEY_RIGHT
        elseif entered == 3 and px > QUINTRA_ARENA_W - 32
            and math.floor(keys / KEY_RIGHT) % 2 == 1 then
            keys = actions + KEY_LEFT
        end
    end
    -- A small hostile can share the outer sprite strip while the champion's
    -- feet are clipped against the screen border. Cardinal aim then points
    -- along the wall and a short melee weapon repeatedly spends its attack
    -- into the boundary. Step one body-width inward before resuming combat;
    -- this is normal D-pad play and applies only when both bodies are in the
    -- same champion-width edge strip, never during an ordinary doorway
    -- crossing.
    -- A Gloam Leech can latch while the champion is pinned against a room
    -- edge.  Its authored escape is the double-tap dash assembled above.
    -- Do not let this generic "step inward" cosmetic-safety rule consume
    -- either press of that sequence: it used to leave close-range champions
    -- permanently latched at the north wall, making their balance sample a
    -- controller artifact rather than a real encounter result.
    edge_hazard_crossing = false
    if target and world_mode == 0 and shake_phase == 0 and not leech_attached()
        -- A pixel-valid cardinal lane owns its whole route. Replacing that
        -- step with a generic inward nudge at the last screen strip was the
        -- exact cause of Picsean orbiting a corner Cantor forever in stage 9.
        and not sigil_pixel_active
        -- The required room-three Sentinel is 32x32, not a small hostile.
        -- At the north edge its valid vulnerable body extends down into the
        -- arena. The old generic nudge replaced every Sauran/Corvin attack
        -- with DOWN, letting the Sentinel's own contact push return them to
        -- y=0 forever. Preserve their real attack/BFS policy for this body.
        and not (target.kind == 1 and target.giant == 0) then
        local counter_contact = (target.kind == 18 or target.kind == 30)
            and math.max(math.abs(target.x - px),
                math.abs(target.y - py)) <= 12
        if FANG_LANE and not counter_contact
            and math.max(math.abs(target.x - px), math.abs(target.y - py)) <= 12
            and ((py <= 12 and target.y <= 12)
                or (py >= QUINTRA_ARENA_H - 20 and target.y >= QUINTRA_ARENA_H - 20)
                or (px <= 12 and target.x <= 12)
                or (px >= QUINTRA_ARENA_W - 28 and target.x >= QUINTRA_ARENA_W - 28)) then
            -- #1513: a body inside the hero's own box at a wall. A Fang Stab
            -- starts at the body edge (+16 down), so it cannot reach it, and
            -- the inward step walks into it: a Hornet wingmate parked 5-9 px
            -- below Wolfkin at the north wall of stage-1 room 27 (hold 10)
            -- stung it from 14 HP to 0 while every input was DOWN or A+UP.
            -- The Sweep (A, no direction) covers the body: pulse it.
            keys = (frames % 8 < 4) and KEY_A or 0
        elseif py <= 12 and target.y <= 12 and not counter_contact then
            local toward = target.x < px and KEY_LEFT or KEY_RIGHT
            keys = safe_edge_step(px, py, KEY_DOWN, toward,
                toward == KEY_LEFT and KEY_RIGHT or KEY_LEFT)
        elseif py >= QUINTRA_ARENA_H - 20
            and target.y >= QUINTRA_ARENA_H - 20
            and not counter_contact then
            local toward = target.x < px and KEY_LEFT or KEY_RIGHT
            keys = safe_edge_step(px, py, KEY_UP, toward,
                toward == KEY_LEFT and KEY_RIGHT or KEY_LEFT)
        elseif px <= 12 and target.x <= 12 and not counter_contact then
            local toward = target.y < py and KEY_UP or KEY_DOWN
            keys = safe_edge_step(px, py, KEY_RIGHT, toward,
                toward == KEY_UP and KEY_DOWN or KEY_UP)
        elseif px >= QUINTRA_ARENA_W - 28
            and target.x >= QUINTRA_ARENA_W - 28
            and not counter_contact
            -- A stationary Mire Spore can own a valid vertical shot/trigger
            -- lane in this strip. Forcing LEFT every frame erases that
            -- authored arm-retreat-punish route and pins the pilot forever.
            and target.kind ~= 17
            -- Tail Spike already has a valid vertical 48px lane here. The
            -- generic inward nudge would otherwise replace its attack with
            -- LEFT forever just because both sprites share the right strip.
            and not (CLASS == 1 and held_style == "lunge"
                and math.abs(target.y - py) > 8) then
            local toward = target.y < py and KEY_UP or KEY_DOWN
            keys = safe_edge_step(px, py, KEY_LEFT, toward,
                toward == KEY_UP and KEY_DOWN or KEY_UP)
        end
    end
    -- #928: a live mortal scythe overrides every route and dodge above,
    -- the exact Sigil walk included (it walked Vespine into a scythe's
    -- column on the stage-4 court), whenever their input would meet it and
    -- a held walk would not. When no walk escapes, the dash keeps the call.
    if SCYTHE_PLAN and world_mode == 0 then
        scythe_override = scythe_live_keys(px, py, keys, frames, room)
        if scythe_override then
            keys = scythe_override
            dodge_phase = 0
        elseif reaper_cut ~= nil and dodge_phase == 0 then
            -- Once the steer picks a direction it holds it for the rest of
            -- the wind-up, unless the step is blocked. A verdict that flipped
            -- with the sub-pixel accumulator alternated the route's DOWN and
            -- the steer's UP every frame. room.c read two DOWN edges a poll
            -- apart as a double tap and dashed Sauran onto the Reaper (#928).
            if scythe_windup_commit ~= nil
                and can_step(px, py, scythe_windup_commit_step) then
                scythe_override = scythe_windup_commit
            else
                scythe_override = scythe_windup_steer(px, py, keys, reaper_body, reaper_eta)
                if type(scythe_override) == "number" then
                    scythe_windup_commit = scythe_override
                    scythe_windup_commit_step = (scythe_override % (KEY_UP * 2) >= KEY_UP and KEY_UP)
                        or (scythe_override >= KEY_DOWN and KEY_DOWN)
                        or (scythe_override % (KEY_LEFT * 2) >= KEY_LEFT and KEY_LEFT)
                        or KEY_RIGHT
                end
            end
            if DEBUG and frames % 4 == 0 then
                debug_log(string.format("BOTWINDUP f=%d room=%d cut=%d eta=%.1f pos=%d,%d reaper=%d,%d steer=%s",
                    frames, room, reaper_cut, reaper_eta or -1, px, py,
                    reaper_body.x, reaper_body.y,
                    type(scythe_override) == "number"
                        and string.format("%02X", scythe_override)
                        or tostring(scythe_override)))
            end
            if type(scythe_override) == "number" then keys = scythe_override end
        end
    end
    -- Direct combat, dodge, and dash inputs do not all travel through the
    -- tile BFS. Keep those tactical overrides from newly entering the exact
    -- feet-center spike tile the cartridge itself damages. If the body is
    -- already on a hazard, temporarily keep moving toward a safe full-body
    -- position instead of suppressing the escape input.
    if not sigil_pixel_active and body_on_spike(px, py) then
        local spike_keys = {KEY_UP, KEY_RIGHT, KEY_DOWN, KEY_LEFT}
        if DEBUG then
            local candidates = {}
            for _, candidate in ipairs(spike_keys) do
                local dx = candidate == KEY_RIGHT and 8
                    or candidate == KEY_LEFT and -8 or 0
                local dy = candidate == KEY_DOWN and 8
                    or candidate == KEY_UP and -8 or 0
                local nx, ny = px + dx, py + dy
                candidates[#candidates + 1] = string.format("%02X:%d/%d",
                    candidate, can_step(px, py, candidate) and 1 or 0,
                    body_on_spike(nx, ny) and 1 or 0)
            end
            debug_log(string.format("BOTSPIKE f=%d room=%d pos=%d,%d cand=%s",
                frames, room, px, py, table.concat(candidates, ",")))
        end
        local function clears_spike_lane(key)
            local sx, sy = px, py
            local dx = key == KEY_RIGHT and 1 or key == KEY_LEFT and -1 or 0
            local dy = key == KEY_DOWN and 1 or key == KEY_UP and -1 or 0
            local step
            for step = 1, 8 do
                if not can_step(sx, sy, key) then return false end
                sx, sy = sx + dx, sy + dy
            end
            return not body_on_spike(sx, sy)
        end
        if spike_escape_dir ~= 0 and can_step(px, py, spike_escape_dir) then
            -- A signature press can consume the D-pad edge on this frame.
            -- Standing on a hazard is the one case where movement must win
            -- outright; resume firing/casting only after the feet clear it.
            keys = spike_escape_dir
        else
            spike_escape_dir = 0
            for _, candidate in ipairs(spike_keys) do
                if clears_spike_lane(candidate) then
                    spike_escape_dir = candidate
                    keys = spike_escape_dir
                    break
                end
            end
            if spike_escape_dir == 0 then
                -- No complete eight-pixel lane is open. Keep a legal nudge
                -- rather than freezing on the damage tile; a later frame may
                -- open a lane as the nearest hostile moves.
                for _, candidate in ipairs(spike_keys) do
                    if can_step(px, py, candidate) then
                        keys = candidate
                        break
                    end
                end
            end
        end
    elseif not sigil_pixel_active and not edge_hazard_crossing
        and not door_spike_crossing then
        spike_escape_dir = 0
        if math.floor(keys / KEY_RIGHT) % 2 == 1
            and body_on_spike(px + 1, py) then keys = keys - KEY_RIGHT end
        if math.floor(keys / KEY_LEFT) % 2 == 1
            and body_on_spike(px - 1, py) then keys = keys - KEY_LEFT end
        if math.floor(keys / KEY_DOWN) % 2 == 1
            and body_on_spike(px, py + 1) then keys = keys - KEY_DOWN end
        if math.floor(keys / KEY_UP) % 2 == 1
            and body_on_spike(px, py - 1) then keys = keys - KEY_UP end
        -- A dash/recovery may hold a horizontal and vertical direction in the
        -- same game frame. The four checks above protect each cardinal step,
        -- but `(x+1,y+1)` can still land the feet center on a spike even when
        -- either axis alone is safe. Prefer the safe cardinal component; only
        -- cancel movement altogether when neither component clears the tile.
        local step_x = math.floor(keys / KEY_RIGHT) % 2 == 1 and 1
            or (math.floor(keys / KEY_LEFT) % 2 == 1 and -1 or 0)
        local step_y = math.floor(keys / KEY_DOWN) % 2 == 1 and 1
            or (math.floor(keys / KEY_UP) % 2 == 1 and -1 or 0)
        if step_x ~= 0 and step_y ~= 0 and body_on_spike(px + step_x, py + step_y) then
            if not body_on_spike(px + step_x, py) then
                keys = step_y > 0 and keys - KEY_DOWN or keys - KEY_UP
            elseif not body_on_spike(px, py + step_y) then
                keys = step_x > 0 and keys - KEY_RIGHT or keys - KEY_LEFT
            else
                keys = (step_x > 0 and keys - KEY_RIGHT or keys - KEY_LEFT)
                keys = (step_y > 0 and keys - KEY_DOWN or keys - KEY_UP)
            end
        end
    end
    door_spike_crossing = false     -- one frame: the router sets it afresh
    -- An expanded Fold Star is a temporary positioning lesson, not a target
    -- to face-tank while a nearby Bomber/Leech owns the normal selection.
    -- Preserve an already-committed dodge; otherwise take the legal outward
    -- step and resume ordinary targeting once the core contracts.
    fold_guard_keys = world_mode == 0 and dodge_phase == 0
        and not optional_exit
        -- The primary Fold Star branch already routes to and holds a proven
        -- punish lane. This guard exists for a *secondary* expanded Star;
        -- applying it to the selected target overwrote that lane every frame
        -- and made large-court fights orbit indefinitely.
        and (not target or target.kind ~= 11)
        and fold_star_guard(px, py) or nil
    if fold_guard_keys ~= nil then keys = fold_guard_keys end
    if world_mode == 0 and dodge_phase == 0 then keys = bloom_keys(px, py, keys) end
    -- This final override comes after generic bullet dodges and unsticks so a
    -- one-frame evasive input cannot erase the final boss's only safe route.
    -- It applies to this specific announced phase, never to ordinary bosses.
    local collapse_keys = void_safe_pocket_step(px, py, target)
    if collapse_keys ~= nil then keys = collapse_keys end
    -- Sealed encounters deliberately leave the return door usable for a
    -- human who chooses to retreat, but an automated combat pilot must not
    -- let a recovery frame abandon a live miniboss and reset its progress.
    -- Restrict this to generated Warden rooms: normal rooms,
    -- bosses, and all player-facing door routing retain their authored rules.
    -- #1800: a beaten Warden's room is empty on the next visit, but entering
    -- it still sets the seal flag, and only a kill clears that. The door is
    -- open then and can be the route, so guard it only while a body lives.
    if world_mode == 0
        and current_room_is_warden()
        and SEALED ~= 0 and emu:read8(SEALED) ~= 0
        and hostile_count_near(px, py, 255) > 0 then
        local entered = emu:read8(RS + 6)
        local back = entered ~= 255 and ((entered + 2) % 4) or 255
        local has = function(key) return math.floor(keys / key) % 2 == 1 end
        -- A pressed attack/recovery can preserve a few prior movement frames,
        -- so steer away from the return edge before the literal doorway lip.
        -- This is deliberately controller-only: humans retain their authored
        -- option to retreat from a sealed room.
        if back == 0 and py <= 32 and has(KEY_UP) then
            keys = keys - KEY_UP + KEY_DOWN
        elseif back == 1 and px >= QUINTRA_ARENA_W - 40
            and has(KEY_RIGHT) then
            keys = keys - KEY_RIGHT + KEY_LEFT
        elseif back == 2 and py >= QUINTRA_ARENA_H - 48
            and has(KEY_DOWN) then
            keys = keys - KEY_DOWN + KEY_UP
        -- Generated courts can require the leftmost two tile columns to
        -- round a long wall. Claim only the true transition lip here: the
        -- old 24px guard reversed a valid Warden route at x=23 forever.
        elseif back == 3 and px <= 6 and has(KEY_LEFT) then
            keys = keys - KEY_LEFT + KEY_RIGHT
        end
    end
    -- A is both the attack button and the explicit loose-orb confirmation.
    -- Suppress only that confirmation while overlapping *or about to enter*
    -- an orb's real wide pickup box. The three-pixel approach margin matters:
    -- input_pressed is sampled before the controller can observe the next
    -- feet-box position, so waiting for exact overlap can still accept an
    -- unwanted trade on the crossing frame. Keep movement and B intact—this
    -- is an input-safety rule, never a navigation or game-state rewrite.
    if keys % 2 == KEY_A and quintra_on_weapon_orb(px, py, 3) then
        keys = keys - KEY_A
    end
    -- A market weapon trade is contact-triggered, so suppressing A cannot
    -- protect a comparable-build replay. If any generic recovery movement
    -- approaches its real box, sidestep horizontally until the feet clear it;
    -- the next frame then resumes the ordinary target/door route.
    local move = direction_from_keys(keys)
    if move ~= 0 then
        local nx, ny = px, py
        if move == KEY_RIGHT then nx = nx + 1
        elseif move == KEY_LEFT then nx = nx - 1
        elseif move == KEY_DOWN then ny = ny + 1
        elseif move == KEY_UP then ny = ny - 1 end
        -- After the optional dungeon-shop window, the route is deliberately
        -- leaving rather than browsing. Its one-pixel prospective position is
        -- sufficient to reject a real contact sale. Keeping the ordinary
        -- three-pixel approach margin here made a physically clear westbound
        -- lane look occupied, so the shelf guard undid the door BFS forever.
        -- Town browsing and every active shop choice retain the wider margin.
        local service_shop_egress = world_mode == 0 and room_age >= 900
            and dungeon_local(room, emu:read8(RS + 11))
                == dungeon_size(emu:read8(RS + 11)) - 3
        local weapon_x, weapon_y = quintra_weapon_shop_overlap(
            nx, ny, service_shop_egress and 0 or 3)
        -- Comparable-build safety applies to incidental crossings, not to a
        -- weapon shelf the economy policy deliberately selected. Otherwise
        -- the new featured weapon ware makes the pilot approach its counter,
        -- sidestep it, and repeat forever instead of completing the purchase.
        if weapon_x ~= nil
            and not (shop and shop.x == weapon_x and shop.y == weapon_y) then
            -- Step *across* the current route axis. The old unconditional
            -- horizontal sidestep trapped westbound pilots beside a dungeon
            -- weapon shelf: door_step asked for LEFT, this guard answered
            -- RIGHT, and the pair oscillated forever in the final shop.
            -- A two-pixel vertical clearance lets that same honest route pass
            -- around the shelf without buying it; vertical crossings retain
            -- the original left/right bypass.
            local side
            if move == KEY_LEFT or move == KEY_RIGHT then
                side = (py + 12 < weapon_y + 3) and KEY_UP or KEY_DOWN
                if not can_step(px, py, side) then
                    side = (side == KEY_UP) and KEY_DOWN or KEY_UP
                end
            else
                side = (px + 8 < weapon_x + 3) and KEY_LEFT or KEY_RIGHT
                if not can_step(px, py, side) then
                    side = (side == KEY_LEFT) and KEY_RIGHT or KEY_LEFT
                end
            end
            keys = keys % 16 + side
        end
    end
    if DEBUG and (frames % 600 == 0
        or (target and target.giant ~= 0 and frames % 60 == 0)) then
        if frames % 600 == 0 then debug_entity_summary(frames, room) end
        -- World traversal deliberately clears `target` so combat does not
        -- become mandatory, but debug output still needs the nearest hostile
        -- to explain an overworld hit or an avoidance choice.
        --
        -- Only call pure readers here (#1171). door_step and target_step keep
        -- route caches, target_step_reached and law_wanted, so asking them
        -- for a debug field changed the next frames' inputs: stage-9 hold 11
        -- won with QUINTRA_BALANCE_DEBUG=1 and lost without it.
        local debug_target = target or overworld_threat
        debug_log(string.format("BOTDBG f=%d room=%d world=%d:%d sealed=%d hp=%d mp=%d ifr=%d charge=%d hitstop=%d face=%d acc=%d pos=%d:%02X,%d:%02X cam=%d,%d target=%s keys=%02X step=%d%d%d%d leech=%d shake=%d orb=%d spike=%d",
            frames, room, world_mode, world_screen,
            SEALED ~= 0 and emu:read8(SEALED) or 0,
            hp, mp, iframes, active_charge,
            HITSTOP ~= 0 and emu:read8(HITSTOP) or 0,
            emu:read8(PL + 13), emu:read8(PL + 23),
            px, emu:read8(PL + 10), py, emu:read8(PL + 12),
            CAMX ~= 0 and emu:read8(CAMX) or 0,
            CAMY ~= 0 and emu:read8(CAMY) or 0,
            debug_target and string.format("enemy:%d@%d,%d hp=%d giant=%d pattern=%d state=%d clk=%d s6=%d sleep=%d stall=%d",
                debug_target.kind, debug_target.x, debug_target.y,
                debug_target.hp, debug_target.giant, debug_target.pattern or 255,
                debug_target.state, debug_target.clock, debug_target.state6,
                debug_target.asleep and 1 or 0,
                no_damage_frames)
                or (loot and string.format("loot:%d,%d", loot.x, loot.y)
                    or (shop and string.format("shop:%d,%d", shop.x, shop.y) or "door")), keys,
            can_step(px, py, KEY_LEFT) and 1 or 0,
            can_step(px, py, KEY_RIGHT) and 1 or 0,
            can_step(px, py, KEY_UP) and 1 or 0,
            can_step(px, py, KEY_DOWN) and 1 or 0,
            leech_attached() and 1 or 0, shake_phase,
            quintra_on_weapon_orb(px, py, 3) and 1 or 0,
            body_on_spike(px, py) and 1 or 0))
    end
    -- Preserve one collision-map artifact for every long live-enemy room,
    -- not only Mire Spore repros. This makes the CSV's combat-stall column
    -- actionable during unattended balance matrices. A requested screenshot
    -- is still captured on the same event, but the text map remains the
    -- reliable headless artifact.
    if DEBUG and not target and not loot and not shop
        and debug_shot_room ~= room and frames - route_start_frame > 600 then
        debug_tilemap(frames, room, px, py, nil)
        debug_shot_room = room
    end
    if (DEBUG or DEBUG_SCREEN) and (target or (DEBUG and room == 49))
        and debug_shot_room ~= room and frames - room_enter_frame > 3600 then
        if DEBUG then debug_tilemap(frames, room, px, py, target) end
        if DEBUG_SCREEN then
            emu:screenshot(string.format("%s-r%d.png", DEBUG_SCREEN, room))
        end
        debug_shot_room = room
    end
    -- Hearth's ASK heal is a core part of the companion tradeoff, not a
    -- hidden test affordance. Use it before a wounded pilot donates the rest
    -- of its life pool, then respect the cartridge's real 20-second active-
    -- play cooldown. The two follow-up phases only navigate the real map UI.
    local live_screen = LS ~= 0 and emu:read8(LS) or 255
    if companion_ask_phase == 0 and live_screen == 5
        and RS ~= 0 and emu:read8(RS + 51) % 64 == 0
        and quintra_companion_kind() == 0
        and hp <= 10 and hp + 1 < hp_max then
        keys = KEY_SELECT
        companion_ask_phase = 1
        if DEBUG then debug_log(string.format(
            "BOTASK f=%d room=%d kind=hearth hp=%d/%d phase=open",
            frames, room, hp, hp_max)) end
    elseif companion_ask_phase == 1 then
        if live_screen == 8 then
            -- Map VRAM upload can span several host video frames before the
            -- next cartridge input_poll. Hold A until map_tick actually
            -- samples it; a one-host-frame tap can vanish inside map_enter.
            keys = KEY_A
            if DEBUG and frames % 30 == 0 then debug_log(string.format(
                "BOTASK f=%d room=%d kind=hearth hp=%d/%d phase=ask",
                frames, room, hp, hp_max)) end
        elseif live_screen == 5 then
            keys = 0
            companion_ask_phase = 0
        else
            keys = 0
        end
    end
    -- A lightning shot that lands on a phase plate is a press before the
    -- row is solved (a wrong note restarts the phrase) and the remote
    -- close/reopen toggle after (puzzle_phase_switch_zap). Sauran's route
    -- A pulses zapped a just-solved Frost deep switch shut, over and over,
    -- for 13,000 frames (#603). With no live target, hold fire in a phase
    -- switch room.
    if live_screen == 5 and world_mode == 0 and target == nil
        and PUZZLE_KIND ~= 0 and emu:read8(PUZZLE_KIND) == 3
        and keys % 2 == 1 then
        keys = keys - KEY_A
    end
    -- The cart casts the hero spell on B's RELEASE: a tap under 24 frames
    -- is the attack spell, a longer hold the ward (magic.c magic_input).
    -- Policy branches still assert B on every frame they want it, which
    -- held B forever: the spell charged, never cast, and A never fired (a
    -- Warden Sentinel then sat on Picsean until it died, #603). Shape any
    -- B-only request into a tap: hold 4 frames, release 2 (the loop can
    -- poll once across two emulator frames). Dialog keeps its plain B.
    --
    -- Sauran's barrier branches want the ward, not Thunder: they set
    -- b_ward_req, and the shaper then holds B for 26 frames (no A: A during
    -- a charge is the A+B chord, which cancels the cast) and releases it
    -- for 2, so Stoneskin goes up. A Frost Sentinel walked Sauran from 6 HP
    -- to death with MP full while B was held and never released (#603).
    local ward_req = b_ward_req
    b_ward_req = false
    local b_dialog = LS ~= 0 and emu:read8(LS) == 10
    local b_room = not b_dialog and (live_screen == 5 or live_screen == 7)
    -- magic_hold counts ROOM frames, and a busy room lags, so a fixed count
    -- of emulator frames released early and cast Thunder (1 MP) instead.
    -- Read the cart's own charge when switchable WRAM is on bank 1.
    local magic_ok = MAGIC_HOLD ~= 0 and emu:read8(0xFF70) % 8 ~= 2
    local ward_busy = magic_ok and (emu:read8(MAGIC_WARD_TICKS) ~= 0
        or emu:read8(MAGIC_WARD_CD) ~= 0)
    if not b_room then b_ward_hold, b_ward_release = 0, nil end
    if b_room and b_ward_hold == 0 and ward_req and keys % 4 == KEY_B
        and ward_busy then
        -- Stoneskin is already up or cooling down: the cart would refuse the
        -- ward, so keep the MP for the next one and leave A armed.
        keys = keys - KEY_B
        b_tap_phase = 0
    elseif b_room and (b_ward_hold > 0 or (ward_req and keys % 4 == KEY_B)) then
        b_ward_hold = b_ward_hold + 1
        local charged = magic_ok and emu:read8(MAGIC_HOLD) >= 26
        if b_ward_release == nil and (charged or b_ward_hold > 90) then
            b_ward_release = b_ward_hold
        end
        if DEBUG and (b_ward_hold == 1 or b_ward_release == b_ward_hold) then
            debug_log(string.format("BOTWARD f=%d room=%d hold=%d hp=%d mp=%d shield=%d",
                frames, room, b_ward_hold, hp, mp,
                PL ~= 0 and emu:read8(PL + 20) or 0))
        end
        keys = keys - keys % 4
        if b_ward_release == nil then
            keys = keys + KEY_B
        elseif b_ward_hold >= b_ward_release + 2 then
            b_ward_hold, b_ward_release = 0, nil
        end
        b_tap_phase = 0
    elseif keys % 4 == KEY_B and not b_dialog then
        b_tap_phase = b_tap_phase + 1
        if b_tap_phase > 4 then
            -- No A here: A during a charge is the A+B chord, which
            -- cancels the cast.
            keys = keys - KEY_B
            if b_tap_phase >= 6 then b_tap_phase = 0 end
        end
    else
        b_tap_phase = 0
    end
    -- A Doom Strike's omen outranks every other plan (#1577), and no step
    -- or lunge carries the feet into a Bramble Creep band (#1623).
    keys = QuintraPearl.filter(px, py, DoomPilot.filter(px, py, keys, frames))
    observe_trace(frames, room, world_mode, world_screen, px, py, hp, hp_max,
        mp, mp_max, target, observed_threat, keys, room_age,
        equipped_weapon, active_charge, observed_shield_timer, iframes)
    last_input_keys = keys
    QH_IN_MAIN = true
    tick(keys)
    QH_IN_MAIN = false
    frames = frames + 1
    periodic_state(frames)
end
emu:setKeys(0)
finish_periodic_states()
if QH_FINISH then QH_FINISH(frames, RS ~= 0 and emu:read8(RS + 10) or 0) end

-- Let a true win execute room_tick -> victory_enter, including the rendered
-- ending, suspend invalidation, and meta-record write, before sampling it.
if RS ~= 0 and emu:read8(RS + 10) ~= 0 then
    for _ = 1, 120 do tick(0) end
end

local bosses = RS ~= 0 and emu:read8(RS + 11) or 0
local won = RS ~= 0 and emu:read8(RS + 10) or 0
local ui_screen = LS ~= 0 and emu:read8(LS) or 255
local clears = RS ~= 0 and emu:read8(RS + 9) or 0
local kills = RS ~= 0 and emu:read8(RS + 16) or 0
local hp = PL ~= 0 and emu:read8(PL + 2) or 0
local final_x = PL ~= 0 and emu:read8(PL + 9) or 0
local final_y = PL ~= 0 and emu:read8(PL + 11) or 0
final_weapon = PL ~= 0 and emu:read8(PL + 21) or 255
local final_hp_max = death_hp_max ~= 0 and death_hp_max
    or (PL ~= 0 and emu:read8(PL + 1) or 0)
local final_mp_max = death_mp_max ~= 0 and death_mp_max
    or (PL ~= 0 and emu:read8(PL + 3) or 0)
local final_atk = death_atk ~= 0 and death_atk
    or (PL ~= 0 and emu:read8(PL + 5) or 0)
local final_def = death_def ~= 0 and death_def
    or (PL ~= 0 and emu:read8(PL + 6) or 0)
local final_spd = death_spd ~= 0 and death_spd
    or (PL ~= 0 and emu:read8(PL + 7) or 0)
local final_lck = death_lck ~= 0 and death_lck
    or (PL ~= 0 and emu:read8(PL + 8) or 0)
local final_world = RS ~= 0 and emu:read8(RS + 17) or 0
local final_screen = RS ~= 0 and emu:read8(RS + 18) or 0
local hostiles, last_enemy = 0, 255
local death_source = min_hp == 0 and last_damage_source or 255
if EN ~= 0 then
    for i = 0, 31 do
        local p = EN + i * 28
        if emu:read8(p) == 2 and emu:read8(p + 1) % 2 == 1 then
            hostiles = hostiles + 1
            last_enemy = emu:read8(p + 17) -- ai_data[0] / content enemy id
        end
    end
end
local seed = RUN_SEED_SNAPSHOT or 0
if seed == 0 and RS ~= 0 then
    seed = emu:read8(RS + 2)
        + emu:read8(RS + 3) * 256
        + emu:read8(RS + 4) * 65536
        + emu:read8(RS + 5) * 16777216
end
if boss_start_frame >= 0 then
    -- The run ended while a giant was still alive (normally player death or
    -- the configured frame ceiling). Keep its lived encounter time visible
    -- in attempts, but never call it a clear.
    boss_attempts = boss_attempts + 1
    boss_attempt_frames = boss_attempt_frames + (frames - boss_start_frame)
end
local boss_clear_series = table.concat(boss_clear_durations, ";")
if TRACE_OUT then
    if trace_count > 0 then
        trace_rows[#trace_rows + 1] = string.format("%d,%d", trace_count, trace_last)
    end
    local tf = io.open(TRACE_OUT, "w")
    if tf then
        tf:write("# quintra-input-trace-v1\n")
        tf:write(string.format("# outcome seed=%.0f room=%d clears=%d kills=%d bosses=%d hp=%d won=%d screen=%d frames=%d\n",
            seed, emu:read8(RS + 1), clears, kills, bosses, hp, won, ui_screen, trace_frames))
        for _, row in ipairs(trace_rows) do tf:write(row .. "\n") end
        tf:close()
    end
end
if OBS_TRACE_OUT then
    local of = io.open(OBS_TRACE_OUT, "w")
    if of then
        of:write("# quintra-observation-trace-v5\n")
        of:write("# frame,room,world_mode,world_screen,px,py,hp,hp_max,mp,mp_max,target_kind,target_hp,target_x,target_y,target_giant,target_pattern,threat,threat_hit_in,threat_x,threat_y,threat_vx,threat_vy,nearest_projectile_x,nearest_projectile_y,nearest_projectile_vx,nearest_projectile_vy,nearest_projectile_distance,keys,room_age,weapon,active_charge,shield_timer,iframes\n")
        for _, row in ipairs(obs_rows) do of:write(row .. "\n") end
        of:close()
    end
end
local f = io.open(OUT, "a")
if DEBUG then
    debug_log(string.format("BOTFINAL class=%d frames=%d out=%s open=%d",
        CLASS, frames, OUT, f and 1 or 0))
end
if f then
    f:write(string.format("%d,%d,%.0f,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%s,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d,%d\n",
        RUN, CLASS, seed, frames, max_room, rooms_seen, clears, kills,
        bosses, damage_taken, giant_overlap_damage, enemy_seen.giant_close_frames, min_hp, final_x, final_y, final_world, final_screen,
        frames - room_enter_frame, max_combat_frames, max_combat_room,
        max_combat_enemy, max_target_stall_frames, max_target_stall_room,
        max_target_stall_enemy, max_route_frames, max_route_room,
        hostiles, last_enemy, death_source, towns_seen, world_hops,
        won, ui_screen, dodge_count, shop_visits, purchases, enemy_mask, min_giant_hp, b_uses,
        boss_attempts, boss_attempt_frames, boss_clear_frames,
        town_market_visits, town_quarter_visits, boss_clear_series,
        death_room, death_bosses, death_giant, death_giant_overlap,
        boss_relics_seen, boss_relics_collected, boss_relics_missed,
        final_weapon, weapon_swaps, final_hp_max, final_mp_max, final_atk,
        final_def, final_spd, final_lck, boss_relics_capped))
    f:close()
    if DEBUG then debug_log(string.format("BOTCSV class=%d written", CLASS)) end
elseif DEBUG then
    debug_log(string.format("BOTCSVFAIL class=%d out=%s", CLASS, OUT))
end
console:log(string.format("BALANCE class=%d frames=%d room=%d clears=%d kills=%d bosses=%d hp=%d",
    CLASS, frames, max_room, clears, kills, bosses, hp))
-- The Qt frontend exposes quit(), while mgba-headless deliberately has no
-- frontend object.  The latter exits naturally once this script returns and
-- is substantially faster for controller-only balance certification.
if emu.frontend and emu.frontend.quit then emu.frontend:quit() end

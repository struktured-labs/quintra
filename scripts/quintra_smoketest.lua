-- Quintra whole-cartridge smoke test.
-- Boots → TITLE → CLASS_SELECT → follows the authored spatial graph through
-- the room-two Rift Sigil, room-three Warden, and branching boss approach →
-- fights → Pack → exit.

local OUT_DIR = os.getenv("QUINTRA_OUT_DIR") or ((os.getenv("TMPDIR") or "tmp") .. "/quintra-smoketest")

local KEY_A      = 0x01
local KEY_B      = 0x02
local KEY_SELECT = 0x04
local KEY_START  = 0x08
local KEY_RIGHT  = 0x10
local KEY_LEFT   = 0x20
local KEY_UP     = 0x40
local KEY_DOWN   = 0x80

-- WRAM D000-DFFF is CGB's switchable bank. oam_guard.c maps bank 2 there
-- for the length of its OAM DMA burst (#592), and a frame can end inside
-- that window: a plain bus read then returns bank 2's bytes (screen=0 on
-- a live room). Game state lives in bank 1, so read and write D000-DFFF
-- through the whole-WRAM domain at bank 1, whatever SVBK says.
local WRAM = emu.memory and emu.memory.wram
local function wram_bank1(addr)
    if WRAM and addr >= 0xD000 and addr < 0xE000 then return 0x1000 + (addr - 0xD000) end
    return nil
end
local function rd8(addr)
    local off = wram_bank1(addr)
    if off then return WRAM:read8(off) end
    return emu:read8(addr)
end
local function rd16(addr)
    return rd8(addr) | (rd8(addr + 1) << 8)
end
local function wr8(addr, value)
    local off = wram_bank1(addr)
    if off then WRAM:write8(off, value) else emu:write8(addr, value) end
end

-- Runtime WRAM addresses are resolved from the current linker's .noi file.
-- Never fall back to historical 0xFFF* debug scratch bytes: those are not
-- game state and previously made every screenshot claim room=5 / hp=0.
local RS_ADDR = tonumber(os.getenv("QUINTRA_RS_ADDR") or "0") or 0
local PL_ADDR = tonumber(os.getenv("QUINTRA_PL_ADDR") or "0") or 0
local EN_ADDR = tonumber(os.getenv("QUINTRA_EN_ADDR") or "0") or 0
local TM_ADDR = tonumber(os.getenv("QUINTRA_TM_ADDR") or "0") or 0
-- #1029: a room rebuild keeps the LCD on behind a black palette veil, so
-- "LCD on" no longer means "the room is shown"; the veil must be down too.
local VEIL_ADDR = tonumber(os.getenv("QUINTRA_VEIL_ADDR") or "0") or 0
local LS_ADDR = tonumber(os.getenv("QUINTRA_SCREEN_ADDR") or "0") or 0
local PK_ADDR = tonumber(os.getenv("QUINTRA_PUZZLE_KIND_ADDR") or "0") or 0
local PLK_ADDR = tonumber(os.getenv("QUINTRA_PUZZLE_LOCK_ADDR") or "0") or 0
local WW_ADDR = tonumber(os.getenv("QUINTRA_WORLD_WIDTH_ADDR") or "0") or 0
local WH_ADDR = tonumber(os.getenv("QUINTRA_WORLD_HEIGHT_ADDR") or "0") or 0
-- The Push Seal's route bytes (puzzle.c rune_order) and push_seal.c, whose
-- shape table the solver reads rather than copies (#2065).
local ROUTE_ADDR = tonumber(os.getenv("QUINTRA_ROUTE_ADDR") or "0") or 0
local PUSH_SEAL_C = os.getenv("QUINTRA_PUSH_SEAL_C") or ""
local MUTE_ADDR = tonumber(os.getenv("QUINTRA_ATTRACT_MUTE_ADDR") or "0") or 0
-- Harkstone's punish window (#1445). Its core is armoured on six landings in
-- seven, so a fair kill takes minutes; the smoke holds the core open instead,
-- as the PyBoy kill tests do, to prove the reward / Pack / return sequence.
local HK_WINDOW_ADDR = tonumber(os.getenv("QUINTRA_HK_WINDOW_ADDR") or "0") or 0
local ROW_LEN_ADDR = tonumber(os.getenv("QUINTRA_ROW_LEN_ADDR") or "0") or 0
local ROW_PHRASE_ADDR = tonumber(os.getenv("QUINTRA_ROW_PHRASE_ADDR") or "0") or 0
local ROW_ECHO_ADDR = tonumber(os.getenv("QUINTRA_ROW_ECHO_ADDR") or "0") or 0
local PRISM_CLASS_ADDR = tonumber(os.getenv("QUINTRA_PRISM_CLASS_ADDR") or "0") or 0
local LFC_ADDR = tonumber(os.getenv("QUINTRA_LFC_ADDR") or "0") or 0
-- The run seed is loop_frame_counter ^ const at run_init. Pin the counter at
-- the class-confirm A so the route always plays beta89's dungeon (the one the
-- per-shot expectations were written against; 258 is its counter there): a
-- title or class-select change of a frame or two otherwise rolls a different
-- dungeon. Set
-- QUINTRA_SMOKE_CLOCK=-1 to play whatever seed the menus produce.
local SMOKE_CLOCK = tonumber(os.getenv("QUINTRA_SMOKE_CLOCK") or "258") or -1
local RUNE_COUNT_ADDR = tonumber(os.getenv("QUINTRA_RUNE_COUNT_ADDR") or "0") or 0
local RUNE_X_ADDR = tonumber(os.getenv("QUINTRA_RUNE_X_ADDR") or "0") or 0
local RUNE_Y_ADDR = tonumber(os.getenv("QUINTRA_RUNE_Y_ADDR") or "0") or 0
local RUNE_PITCH_ADDR = tonumber(os.getenv("QUINTRA_RUNE_PITCH_ADDR") or "0") or 0

local LOG_FILE = OUT_DIR .. "/debug.log"
local log_fh = io.open(LOG_FILE, "w")

-- Room generation intentionally blanks the LCD and temporarily uses bit 7 of
-- the room tilemap for its body-reachability flood fill. Code-size and layout
-- changes can make that transaction span a different number of host frames,
-- so never capture from a fixed delay in the middle of it. Four consecutive
-- ready frames also give the frontend time to present the first rendered one.
local function settle_display()
    local ready_frames = 0
    for _ = 1, 180 do
        local ready = rd8(0xFF40) >= 0x80
            and (VEIL_ADDR == 0 or rd8(VEIL_ADDR) == 0)
        if ready and TM_ADDR ~= 0 then
            for i = 0, 359 do
                if rd8(TM_ADDR + i) >= 0x80 then
                    ready = false
                    break
                end
            end
        end
        if ready then
            ready_frames = ready_frames + 1
            if ready_frames >= 4 then return end
        else
            ready_frames = 0
        end
        emu:runFrame()
    end
end

local function shot(name)
    settle_display()
    -- #725: a frame can end inside the #512 OAM guard's copy, which maps
    -- CGB WRAM bank 2 at 0xD000 for a few hundred cycles. Reading
    -- loop_current_screen (0xD000 page) then returns bank 2's 0, which looks
    -- like SCREEN_BOOT. Step out of the copy before reading game state.
    for _ = 1, 20000 do
        if (emu:read8(0xFF70) & 7) ~= 2 then break end
        emu:step()
    end
    emu:screenshot(OUT_DIR .. "/h_" .. name .. ".png")
    local rc_room = RS_ADDR ~= 0 and rd8(RS_ADDR + 1) or 0xFF
    local vic     = RS_ADDR ~= 0 and rd8(RS_ADDR + 10) or 0xFF
    local bosses  = RS_ADDR ~= 0 and rd8(RS_ADDR + 11) or 0xFF
    local screen  = LS_ADDR ~= 0 and rd8(LS_ADDR) or 0xFF
    local puzzle  = PK_ADDR ~= 0 and rd8(PK_ADDR) or 0xFF
    local locked  = PLK_ADDR ~= 0 and rd8(PLK_ADDR) or 0xFF
    local sigils  = RS_ADDR ~= 0 and (rd8(RS_ADDR + 23)
        + rd8(RS_ADDR + 24) * 256) or 0xFFFF
    local solved  = RS_ADDR ~= 0 and rd8(RS_ADDR + 27) or 0xFF
    local phase   = RS_ADDR ~= 0 and rd8(RS_ADDR + 28) or 0xFF
    local px      = PL_ADDR ~= 0 and rd8(PL_ADDR + 9) or 0xFF
    local py      = PL_ADDR ~= 0 and rd8(PL_ADDR + 11) or 0xFF
    local hp      = PL_ADDR ~= 0 and rd8(PL_ADDR + 2) or 0xFF
    local ifr     = PL_ADDR ~= 0 and rd8(PL_ADDR + 15) or 0xFF
    local tile = 0xFF
    if TM_ADDR ~= 0 and px < 152 and py < 128 then
        local tx, ty = math.floor((px + 8) / 8), math.floor((py + 12) / 8)
        if tx < 20 and ty < 18 then tile = rd8(TM_ADDR + ty * 20 + tx) end
    end
    local hostiles, giants, giant_hp, giant_x, giant_y = 0, 0, 0, 255, 255
    if EN_ADDR ~= 0 then
        for i = 0, 31 do
            local p = EN_ADDR + i * 28
            if rd8(p) == 2 and rd8(p + 1) % 2 == 1 then
                hostiles = hostiles + 1
                if rd8(p + 17) == 1 and rd8(p + 20) ~= 0 then
                    giants = giants + 1
                    giant_hp = rd8(p + 14)
                    giant_x = rd8(p + 3)
                    giant_y = rd8(p + 7)
                end
            end
        end
    end
    local line = string.format(
        "SHOT %-25s  screen=%d room=%d puz=%d lock=%d sigils=0x%04X solved=0x%02X phase=0x%02X vic=%d bosses=%d hostiles=%d giants=%d giant=%d,%d giant_hp=%d  pos=(%d,%d) tile=0x%02X  hp=%d ifr=%d\n",
        name, screen, rc_room, puzzle, locked, sigils, solved, phase, vic, bosses, hostiles,
        giants, giant_x, giant_y, giant_hp, px, py, tile, hp, ifr)
    if log_fh then log_fh:write(line); log_fh:flush() end
    console:log(line)
end

local function tick(n) for _ = 1, n do emu:runFrame() end end

local function hold(key, frames)
    -- Set keys on EVERY frame to defeat any per-frame reset
    for _ = 1, (frames or 4) do
        emu:setKeys(key)
        emu:runFrame()
    end
    emu:setKeys(0)
    tick(4)
end

local function press(key, frames_held) hold(key, frames_held or 4) end
local function tap(key) hold(key, 2) end

-- This is a reachability smoke test, not the balance bot. Clear enemies so
-- Zelda-style combat gates cannot make screenshot coverage timing-dependent.
local function clear_hostiles()
    if EN_ADDR == 0 then return end
    for i = 0, 31 do
        local p = EN_ADDR + i * 28
        if rd8(p) == 2 then
            wr8(p, 0)
            wr8(p + 1, 0)
        end
    end
end

local function giant_alive()
    if EN_ADDR == 0 then return false end
    for i = 0, 31 do
        local p = EN_ADDR + i * 28
        if rd8(p) == 2 and rd8(p + 1) % 2 == 1
            and rd8(p + 17) == 1 and rd8(p + 20) ~= 0 then
            return true
        end
    end
    return false
end

-- Return the live giant's integer top-left.  The smoke runner is intentionally
-- allowed to reposition the champion, but its damage still travels through
-- normal controller A attacks.  Following the body keeps this reachability
-- check valid for bosses that strafe, bounce, or blink instead of assuming the
-- old generic beeline will stay under a fixed firing lane.
local function giant_position()
    if EN_ADDR == 0 then return nil, nil end
    for i = 0, 31 do
        local p = EN_ADDR + i * 28
        if rd8(p) == 2 and rd8(p + 1) % 2 == 1
            and rd8(p + 17) == 1 and rd8(p + 20) ~= 0 then
            return rd8(p + 3), rd8(p + 7)
        end
    end
    return nil, nil
end

-- Fire from a stable lane above the giant. This reachability harness may
-- refill HP/iframes and correct position, but damage is delivered only by
-- ordinary A-button weapon shots through the real combat path.
local function assault_boss(frames)
    for _ = 1, frames do
        if not giant_alive() then break end
        local bx, by = giant_position()
        wr8(PL_ADDR + 2, 8)
        -- Stay one sword lane above the real giant whenever that lane fits.
        -- A mobile Colossus can reach y=8, however; clamping the hero above
        -- it at y=8 then made a downward thrust begin below the body. In that
        -- edge case use the equally real below-body/upward stab instead.
        local boss_x, boss_y = bx or 62, by or 36
        local attack_dir = KEY_DOWN
        wr8(PL_ADDR + 9, math.min(140, math.max(8, boss_x + 10))); wr8(PL_ADDR + 10, 0)
        if boss_y < 28 then
            wr8(PL_ADDR + 11, math.min(112, boss_y + 20)); wr8(PL_ADDR + 12, 0)
            attack_dir = KEY_UP
        else
            wr8(PL_ADDR + 11, boss_y - 20); wr8(PL_ADDR + 12, 0)
        end
        wr8(PL_ADDR + 15, 60)
        if HK_WINDOW_ADDR ~= 0 then wr8(HK_WINDOW_ADDR, 34) end
        -- Wolfkin now owns a slow, held-A physical combo (including its
        -- cooldown-gated Max Strike). Keep A held so smoke covers the
        -- player-facing turbo-friendly control path; the cartridge itself
        -- enforces the 24-frame cadence, never this harness.
        emu:setKeys(KEY_A + attack_dir)
        emu:runFrame()
    end
    emu:setKeys(0)
    tick(20)
end

local function room_counter()
    if RS_ADDR == 0 then return 0xFF end
    return rd8(RS_ADDR + 1)
end

-- Walk south until the room counter reads exactly `target`. Short
-- 20-frame bursts so a crossing can't overshoot two rooms (which the
-- old fixed 220-frame hold did whenever code-size changes shifted
-- frame alignment). The runner is topped up each burst: this harness
-- verifies screens are REACHABLE, not that a bot survives bullet hell.
local function walk_edge(target, key)
    local crossed = false
    for _ = 1, 80 do
        if room_counter() == target then
            crossed = true
            break
        end
        if PL_ADDR ~= 0 then
            wr8(PL_ADDR + 2, 12)    -- hp: stay alive
            wr8(PL_ADDR + 15, 60)   -- iframes: no knockback ping-pong
            -- Put the champion in the appropriate doorway lane. This smoke
            -- harness may reposition the hero, but crosses every threshold
            -- through the cartridge's real transition transaction.
            if key == KEY_UP then
                wr8(PL_ADDR + 9, 72); wr8(PL_ADDR + 10, 0)
                wr8(PL_ADDR + 11, 8); wr8(PL_ADDR + 12, 0)
            elseif key == KEY_RIGHT then
                local world_width = WW_ADDR ~= 0 and rd8(WW_ADDR) or 160
                -- Door detection owns the exact body boundary. Collision is
                -- intentionally unable to walk a 12px body through the last
                -- solid seam pixel, so place this reachability fixture on the
                -- same width-16 threshold used by live transition tests.
                wr8(PL_ADDR + 9, world_width - 16)
                wr8(PL_ADDR + 10, 0)
                wr8(PL_ADDR + 11, 60); wr8(PL_ADDR + 12, 0)
            elseif key == KEY_DOWN then
                local world_height = WH_ADDR ~= 0 and rd8(WH_ADDR) or 136
                wr8(PL_ADDR + 9, 72); wr8(PL_ADDR + 10, 0)
                wr8(PL_ADDR + 11, world_height - 16)
                wr8(PL_ADDR + 12, 0)
            else
                wr8(PL_ADDR + 9, 8); wr8(PL_ADDR + 10, 0)
                wr8(PL_ADDR + 11, 60); wr8(PL_ADDR + 12, 0)
            end
        end
        clear_hostiles()
        hold(key, 8)
    end
    -- room_counter changes near the beginning of the cartridge's banked
    -- transition transaction. A 31x31 court may still be generating after
    -- that public position changes, so a screenshot—or the next puzzle
    -- action—must not mistake the half-built destination for a settled room.
    -- Keep the reachability pilot safe while the real generator, streamed
    -- seam, puzzle preparation, draw, and suspend-save all finish.
    if crossed or room_counter() == target then
        for _ = 1, 120 do
            if PL_ADDR ~= 0 then
                wr8(PL_ADDR + 2, 12)
                wr8(PL_ADDR + 15, 60)
            end
            -- Stage one's final graph cell is the actual Colossus arena.
            -- Preserve that body so the later controller assault still proves
            -- the combat/reward path; every earlier cell remains cleared for
            -- deterministic route coverage.
            if target ~= 19 then clear_hostiles() end
            emu:runFrame()
        end
    end
    return room_counter() == target
end

-- Mirror the cartridge's seed-selected district folds.  The old smoke route
-- hard-coded the retired 0..5 / 6..11 snake and therefore stopped at a wall
-- as soon as the macro topology became procedural.  Route each named fixture
-- through the same reciprocal graph the ROM exposes; every actual crossing
-- still happens through walk_edge and the normal transition transaction.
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

local function dungeon_fold_col(size, stage, upper)
    local fold = xor_low3(rd8(RS_ADDR + 2), rd8(RS_ADDR + 3))
    fold = xor_low3(fold, rd8(RS_ADDR + 4))
    fold = xor_low3(fold, rd8(RS_ADDR + 5))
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

local function dungeon_neighbor(cell, size, dir, stage)
    local row, offset = math.floor(cell / 6), cell % 6
    local col = (row % 2 == 1) and (5 - offset) or offset
    local old_row = row
    if dir == 0 then row = row - 1
    elseif dir == 1 then col = col + 1
    elseif dir == 2 then row = row + 1
    else col = col - 1 end
    if row < 0 or row > 4 or col < 0 or col > 5 then return nil end
    local next_cell = row * 6 + ((row % 2 == 1) and (5 - col) or col)
    if next_cell >= size then return nil end
    if dir == 0 or dir == 2 then
        local upper = (dir == 0) and row or old_row
        if not (upper == 0 and col == 1)
            and col ~= dungeon_fold_col(size, stage, upper) then
            return nil
        end
    end
    return next_cell
end

local function dungeon_route_dir(start, goal, size, stage)
    if start == goal then return nil end
    local queue, head, seen, first = {start}, 1, {[start] = true}, {}
    while head <= #queue do
        local cell = queue[head]
        head = head + 1
        for dir = 0, 3 do
            local next_cell = dungeon_neighbor(cell, size, dir, stage)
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

local DIR_KEYS = {
    [0] = KEY_UP, [1] = KEY_RIGHT, [2] = KEY_DOWN, [3] = KEY_LEFT
}

local function navigate_to(target)
    local stage = RS_ADDR ~= 0 and rd8(RS_ADDR + 11) or 0
    -- The smoke owns stage one. Keep the size explicit so a failed boss flag
    -- cannot silently make this reachability proof route against another map.
    local size = 20
    for _ = 1, 40 do
        local current = room_counter()
        if current == target then return true end
        local dir = dungeon_route_dir(current, target, size, stage)
        if dir == nil then return false end
        local next_cell = dungeon_neighbor(current, size, dir, stage)
        if not walk_edge(next_cell, DIR_KEYS[dir]) then return false end
    end
    return room_counter() == target
end

local function dismiss_reward_dialog()
    if LS_ADDR ~= 0 and rd8(LS_ADDR) == 10 then
        -- Let dialog_enter finish painting before presenting a new input
        -- edge; pressing on the exact screen-transition frame can be eaten
        -- by the outgoing room tick on native mGBA.
        tick(8)
        tap(KEY_A)
        for _ = 1, 40 do
            if rd8(LS_ADDR) ~= 10 then break end
            emu:runFrame()
        end
        tick(16)
    end
end

local function collect_rift_sigil()
    if EN_ADDR == 0 or PL_ADDR == 0 then return false end
    for i = 0, 31 do
        local p = EN_ADDR + i * 28
        -- ENTITY_PICKUP with PICKUP_RIFT_SIGIL in ai_data[0].
        if rd8(p) == 3 and rd8(p + 17) == 11 then
            wr8(PL_ADDR + 9, math.max(0, rd8(p + 3) - 2))
            wr8(PL_ADDR + 10, 0)
            wr8(PL_ADDR + 11, math.max(0, rd8(p + 7) - 9))
            wr8(PL_ADDR + 12, 0)
            tick(30)
            -- Major Sigils now receive a protected illustrated claim page.
            -- A route pilot must acknowledge it before trying to steer the
            -- room; otherwise every subsequent direction is correctly eaten
            -- by SCREEN_DIALOG and the old smoke appears stuck at the Warden.
            for _ = 1, 150 do
                if LS_ADDR ~= 0 and rd8(LS_ADDR) == 10 then break end
                emu:runFrame()
            end
            dismiss_reward_dialog()
            -- This reachability pilot erases enemies from WRAM instead of
            -- delivering death callbacks. Mark the separately tested Reaper
            -- hunt complete so its persistent return-room regeneration cannot
            -- turn a topology smoke into a simulated combat test.
            local solved = rd8(RS_ADDR + 27)
            if math.floor(solved / 4) % 2 == 0 then
                wr8(RS_ADDR + 27, solved + 4)
            end
            return true
        end
    end
    return false
end

-- The smoke harness removes encounter entities to keep screenshot timing
-- deterministic, so the normal enemy-death callback cannot record the
-- room-three Warden Boon. Preserve the equivalent post-clear fixture state
-- after visibly reaching that authored chamber; this is a reachability smoke,
-- while controller-only tests separately prove the real Warden kill path.
local function record_warden_boon(cell)
    if RS_ADDR == 0 or room_counter() ~= cell then return false end
    local puzzles = rd8(RS_ADDR + 27)
    if math.floor(puzzles / 8) % 2 == 0 then
        wr8(RS_ADDR + 27, puzzles + 8)
    end
    return true
end

local function find_cairn()
    for y = 1, 15 do
        for x = 1, 18 do
            if rd8(TM_ADDR + y * 20 + x) == 25 then return x, y end
        end
    end
    return nil
end

-- One real shove: stand on the far side of the cairn and walk into it.
local function shove_cairn(key)
    local bx, by = find_cairn()
    if not bx then return false end
    local px, py
    if key == KEY_RIGHT then px, py = bx * 8 - 20, by * 8 - 8
    elseif key == KEY_LEFT then px, py = (bx + 2) * 8 + 4, by * 8 - 8
    elseif key == KEY_DOWN then px, py = bx * 8, by * 8 - 20
    else px, py = bx * 8, (by + 2) * 8 + 4 end
    emu:setKeys(0); tick(4)
    wr8(PL_ADDR + 9, math.max(0, px))
    wr8(PL_ADDR + 10, 0)
    wr8(PL_ADDR + 11, math.max(0, py))
    wr8(PL_ADDR + 12, 0)
    for _ = 1, 120 do
        emu:setKeys(key)
        emu:runFrame()
        local nx, ny = find_cairn()
        if nx ~= bx or ny ~= by or rd8(PLK_ADDR) == 0 then break end
    end
    emu:setKeys(0)
    tick(30)  -- let the slide finish before the next setup
    local nx, ny = find_cairn()
    return nx ~= bx or ny ~= by
end

-- Push Seal (#2065): seat the cairn on its gold socket with real shoves
-- along the room's route, as scripts/test_puzzles.py. route bytes: start x,
-- start y, shape (bits 0-3 row, bit 6 mirror x, bit 7 mirror y).
local function push_seal_shape(row)
    local f = io.open(PUSH_SEAL_C, "r")
    if not f then return nil end
    local text = f:read("*a")
    f:close()
    local body = text:match("PUSH_SEAL_SHAPES_BEGIN(.-)PUSH_SEAL_SHAPES_END")
    if not body then return nil end
    local i = 0
    for line in body:gmatch("[^\n]+") do
        local code = line:gsub("//.*", "")
        if code:find("{") then
            if i == row then
                local nums = {}
                for t in code:gmatch("0x%x+") do nums[#nums + 1] = tonumber(t) end
                local n = tonumber(code:match("{%s*(%d+)"))
                return n, nums
            end
            i = i + 1
        end
    end
    return nil
end

local function solve_push_seal()
    if TM_ADDR == 0 or PL_ADDR == 0 or PLK_ADDR == 0 then return false end
    if rd8(PLK_ADDR) == 0 then return true end
    if ROUTE_ADDR == 0 then return false end
    -- Plain arithmetic, no bit operators: any Lua version reads it.
    local shape = rd8(ROUTE_ADDR + 2)
    local mirror_x = math.floor(shape / 64) % 2 == 1
    local mirror_y = math.floor(shape / 128) % 2 == 1
    local n, ways = push_seal_shape(shape % 16)
    if not n then return false end
    local keys = { KEY_RIGHT, KEY_LEFT, KEY_DOWN, KEY_UP }
    for k = 0, n - 1 do
        if rd8(PLK_ADDR) == 0 then break end
        local w = math.floor(ways[math.floor(k / 4) + 1] / 4 ^ (k % 4)) % 4
        if (w < 2 and mirror_x) or (w >= 2 and mirror_y) then
            w = w + ((w % 2 == 0) and 1 or -1)
        end
        if not shove_cairn(keys[w + 1]) then break end
    end
    tick(30)
    return rd8(PLK_ADDR) == 0
end

-- Prism Toggle: this reachability smoke steps onto the gold seal (the
-- melee-only solvability proof lives in quintra-procgen::prism_toggle and
-- the live strike/seal contract in scripts/test_prism_toggle.py).
-- The seal is solid BGT_FLOOR (tile 1) painted gold, so a 2x2 of the old
-- pebbled FLOOR3 tile (20) no longer exists. Find PRISM_CLASS_GOAL (99)
-- in prism_class[11][12]: each cell is 2x2 room tiles, from (PRISM_X0, PRISM_Y0).
local PRISM_X0, PRISM_Y0, PRISM_W, PRISM_H = 3, 4, 12, 11
local PRISM_CLASS_GOAL = 99    -- PRISM_CLASS_OF(PRISM_KIND_GOAL, 0, BGPAL_DOOR)
local function solve_prism_toggle()
    if rd8(PLK_ADDR) == 0 then return true end
    if PRISM_CLASS_ADDR == 0 or PL_ADDR == 0 then return false end
    for y = 0, PRISM_H - 1 do
        for x = 0, PRISM_W - 1 do
            if rd8(PRISM_CLASS_ADDR + y * PRISM_W + x) == PRISM_CLASS_GOAL then
                local rx, ry = 2 * x + PRISM_X0, 2 * y + PRISM_Y0
                for _ = 1, 30 do
                    wr8(PL_ADDR + 9, rx * 8)
                    wr8(PL_ADDR + 10, 0)
                    wr8(PL_ADDR + 11, ry * 8 - 4)
                    wr8(PL_ADDR + 12, 0)
                    emu:runFrame()
                    if rd8(PLK_ADDR) == 0 then break end
                end
                tick(4)
                return rd8(PLK_ADDR) == 0
            end
        end
    end
    return false
end

-- Rune Sequence (#625): the plates are pitched (RUNE_IDLE_TILE(pitch), no
-- longer one fixed tile id), and the answer is the pitch scale, ascending or,
-- on some seeds, descending. Read the room's published plates and play the
-- scale up, then down. A wrong plate costs half a heart, so never brute-force
-- permutations. Each step walks onto the plate, then back off to re-arm the
-- contact latch.
local function step_on_plate(x, y)
    wr8(PL_ADDR + 9, x * 8 - 8)
    wr8(PL_ADDR + 10, 0)
    wr8(PL_ADDR + 11, y * 8 - 12)
    wr8(PL_ADDR + 12, 0)
    tick(3)
    wr8(PL_ADDR + 9, 72)
    wr8(PL_ADDR + 10, 0)
    wr8(PL_ADDR + 11, 92)
    wr8(PL_ADDR + 12, 0)
    tick(3)
end

local function solve_rune_sequence()
    if RUNE_COUNT_ADDR == 0 or RUNE_X_ADDR == 0 or RUNE_Y_ADDR == 0
        or RUNE_PITCH_ADDR == 0 then
        return false
    end
    local n = rd8(RUNE_COUNT_ADDR)
    if n == 0 or n > 5 then return false end
    local plates = {}
    for i = 0, n - 1 do
        table.insert(plates, {
            x = rd8(RUNE_X_ADDR + i),
            y = rd8(RUNE_Y_ADDR + i),
            pitch = rd8(RUNE_PITCH_ADDR + i),
        })
    end
    table.sort(plates, function(a, b) return a.pitch < b.pitch end)
    for _, descending in ipairs({false, true}) do
        for i = 1, n do
            local p = descending and plates[n + 1 - i] or plates[i]
            -- A wrong note costs half a heart; keep the hero alive for the retry.
            if rd8(PL_ADDR + 2) < 2 then wr8(PL_ADDR + 2, 2) end
            step_on_plate(p.x, p.y)
            if rd8(PLK_ADDR) == 0 then return true end
        end
        tick(40)   -- wrong-note recovery flash before the other direction
    end
    return rd8(PLK_ADDR) == 0
end

-- Local room seven is deliberately a second mechanical beat in every wider
-- stage. Solve either authored vocabulary through ordinary champion contact
-- so this smoke path proves the Waystone is obtainable, not just writable.
local function solve_room_puzzle()
    if TM_ADDR == 0 or PL_ADDR == 0 or PK_ADDR == 0 or PLK_ADDR == 0 then
        return false
    end
    local kind = rd8(PK_ADDR)
    if rd8(PLK_ADDR) == 0 then return true end
    if kind == 1 then
        return solve_push_seal()
    elseif kind == 6 then
        return solve_prism_toggle()
    elseif kind == 2 then
        return solve_rune_sequence()
    end
    return rd8(PLK_ADDR) == 0
end

-- This deterministic reachability runner clears combat entities. Mirror the
-- deep Warden's normal death reward only after visibly reaching its authored
-- chamber; controller-only combat tests own the real kill/reward contract.
local function record_deep_warden_boon(cell)
    if RS_ADDR == 0 or room_counter() ~= cell then return false end
    local phase = rd8(RS_ADDR + 28)
    if math.floor(phase / 128) % 2 == 0 then
        wr8(RS_ADDR + 28, phase + 128)
    end
    return true
end

-- The deep switch room is a seeded call-and-response Aether Lattice.
-- Wait out the entry echo, then step the published phrase through the
-- normal player update path. Do not write the phase bit directly.
local function wait_row_echo_idle()
    for _ = 1, 240 do
        if ROW_ECHO_ADDR == 0 or rd8(ROW_ECHO_ADDR) == 0 then
            return
        end
        tick(1)
    end
end

local function open_deep_phase_seal(cell)
    if RS_ADDR == 0 or PL_ADDR == 0 or PK_ADDR == 0 then return false end
    if room_counter() ~= cell or rd8(PK_ADDR) ~= 3 then return false end
    local before = rd8(RS_ADDR + 28)
    if math.floor(before / 4) % 2 == 1 then return true end
    if ROW_LEN_ADDR == 0 or ROW_PHRASE_ADDR == 0 then return false end
    wait_row_echo_idle()
    local xs = {4, 8, 12, 16}
    local ys = {7, 9, 7, 9}
    local n = rd8(ROW_LEN_ADDR)
    if n < 3 or n > 5 then return false end
    for i = 0, n - 1 do
        local plate = rd8(ROW_PHRASE_ADDR + i) % 4
        local x, y = xs[plate + 1], ys[plate + 1]
        -- puzzle_update_player samples center/feet at (px+8)/8, (py+12)/8.
        wr8(PL_ADDR + 9, x * 8 - 8); wr8(PL_ADDR + 10, 0)
        wr8(PL_ADDR + 11, y * 8 - 12); wr8(PL_ADDR + 12, 0)
        tick(8)
        wr8(PL_ADDR + 9, 72); wr8(PL_ADDR + 10, 0)
        wr8(PL_ADDR + 11, 92); wr8(PL_ADDR + 12, 0)
        tick(12)
        wait_row_echo_idle()
    end
    return math.floor(rd8(RS_ADDR + 28) / 4) % 2 == 1
end

-- Boot. attract_mute keeps the power-on lore intro and title attract out of
-- this script. Write it every boot frame: the boot ROM and crt0 run first and
-- crt0 clears WRAM, so a single early write does not stick.
for _ = 1, 120 do
    emu:runFrame()
    if MUTE_ADDR ~= 0 then wr8(MUTE_ADDR, 1) end
end
shot("01_title")
tap(KEY_START); tick(40); shot("02_class_select")

-- Cycle through all 5 classes to confirm cursor + stats update
tap(KEY_DOWN); tick(15); shot("02b_sauran")
tap(KEY_DOWN); tick(15); shot("02c_corvin")
tap(KEY_DOWN); tick(15); shot("02d_picsean")
tap(KEY_DOWN); tick(15); shot("02e_vespine")
tap(KEY_DOWN); tick(15)  -- wraps back to Wolfkin
if LFC_ADDR ~= 0 then
    local line = string.format("CLOCK at class confirm %d\n", emu:read16(LFC_ADDR))
    if log_fh then log_fh:write(line); log_fh:flush() end
    console:log(line)
    if SMOKE_CLOCK >= 0 then emu:write16(LFC_ADDR, SMOKE_CLOCK) end
end
tap(KEY_A)
-- Mute start vignettes during RUN_INIT (screen 3) so the foyer shot stays a
-- room. Offset 60 is run_state.vignette_seen. If the vignette already
-- started, START skips it after frame 8.
do
    local muted = false
    for _ = 1, 20 do
        tick(1)
        local scr = (LS_ADDR ~= 0) and rd8(LS_ADDR) or 0xFF
        if scr == 3 or scr == 5 or scr == 6 then
            wr8(RS_ADDR + 60, 0xFF)
            wr8(RS_ADDR + 61, 0xFF)
            muted = true
            if scr == 6 then
                -- The vignette ignores input while it streams tiles and for
                -- its first 8 frames; a fast run init lands here early, so
                -- keep tapping START until it lets go.
                tick(16)
                for _ = 1, 40 do
                    tap(KEY_START)
                    tick(8)
                    if rd8(LS_ADDR) ~= 6 then break end
                end
                tick(40)
            end
            break
        end
    end
    if not muted then
        wr8(RS_ADDR + 60, 0xFF)
        wr8(RS_ADDR + 61, 0xFF)
    end
end
tick(40); shot("03_room0_enter")

-- Follow the seven roles generated by this run rather than historical room
-- numbers. The filenames stay stable for CI consumers, while each capture
-- now proves a semantic beat: Trial, Sigil, Waystone, deep Warden, switch,
-- gate, sanctuary. The mission order intentionally swaps Sigil/Warden arms.
local trial = rd8(RS_ADDR + 39)
local sigil = rd8(RS_ADDR + 40)
local warden = rd8(RS_ADDR + 41)
local waystone = rd8(RS_ADDR + 42)
local deep_warden = rd8(RS_ADDR + 43)
local deep_switch = rd8(RS_ADDR + 44)
local deep_gate = rd8(RS_ADDR + 45)
local branch = rd8(RS_ADDR + 38) % 2 == 1
    and {{warden, "warden"}, {sigil, "sigil"}}
    or {{sigil, "sigil"}, {warden, "warden"}}

navigate_to(trial); solve_room_puzzle(); dismiss_reward_dialog(); shot("04_room1")
for _, role in ipairs(branch) do
    navigate_to(role[1])
    if role[2] == "sigil" then
        collect_rift_sigil(); shot("05_room2_sigil")
    else
        record_warden_boon(role[1])
    end
end
navigate_to(waystone); solve_room_puzzle(); dismiss_reward_dialog()
shot("06_room5_branch")
navigate_to(deep_warden); record_deep_warden_boon(deep_warden)
shot("07_room9_threshold")
navigate_to(deep_switch); open_deep_phase_seal(deep_switch)
shot("07b_room12_switch")
navigate_to(deep_gate)
-- A new stage deliberately fades its palette in. Wait it out so this is a
-- useful boss-arena capture rather than an intended near-black transition.
-- Do not route through a hard-coded "pre-boss" cell: the seed-folded graph
-- can put that cell behind the Colossus, causing a reachability pilot to enter
-- the arena early and erase its body while attempting to leave. Route to the
-- semantic boss destination exactly once and preserve it on the final edge.
navigate_to(19); tick(36); shot("08_BOSS_room")

-- Damage the first giant through real controller shots, sampling the fight.
assault_boss(80)
shot("09_boss_under_fire")

assault_boss(80)
shot("10_boss_mid_fight")

-- The Colossus now has a 200-HP introductory pattern window and Wolfkin's
-- Fang may hit each body only once per swing. Keep the smoke runner on its
-- real held-A path long enough to prove the complete reward / Pack / return
-- sequence instead of turning the old overpowered damage cadence into a test
-- contract. The loop exits immediately on a real boss death.
assault_boss(4200)
shot("11_after_long_assault")

-- START opens the Pack screen; START again returns to the live room.
press(KEY_START, 4); tick(20); shot("12_pack")
press(KEY_START, 4); tick(20); shot("13_room_return")

-- The completion marker (#621). test_smoke.sh kills mGBA once it sees this.
-- It used to stop at the last PNG, which exists before shot() has finished
-- writing it and before the last log line, so a slow runner could read a
-- truncated image and an empty log line.
if log_fh then log_fh:close(); log_fh = nil end
local done_fh = io.open(OUT_DIR .. "/smoke_done", "w")
if done_fh then done_fh:write("done\n"); done_fh:close() end
console:log("SMOKETEST DONE")
emu.frontend:quit()

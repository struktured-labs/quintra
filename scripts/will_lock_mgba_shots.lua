-- #2060: the Will lane during the MAX recast lock and when it ends, on a
-- real CGB's rules (mGBA drops LCD-on palette writes as the machine does).
-- From a room checkpoint: a tier stored during the lock (the lane must read
-- not ready), then the lock's end (the digit back and its blink), then the
-- lane's "A MAX". W_* env vars carry the symbol addresses; W_OUT the folder.
local function env(name) return (assert(os.getenv(name), name)) end
local PL, SLOW, READY, CLOCK, OWED = tonumber(env("W_PLAYER")), tonumber(env("W_SLOW")),
    tonumber(env("W_READY")), tonumber(env("W_CLOCK")), tonumber(env("W_OWED"))
local ENT = tonumber(env("W_ENTITIES"))
local OUT, STATE = env("W_OUT"), env("W_STATE")
local WILL, LEVEL, WILL_MAX = 42, 48, 90

local function clear_foes()
    for i = 1, 31 do
        local e = ENT + i * 28
        if emu:read8(e) == 2 then emu:write8(e, 0); emu:write8(e + 1, 0) end
    end
end

local function frames(n, each)
    for _ = 1, n do
        emu:write8(PL + 2, emu:read8(PL + 1))   -- full health: nothing dies
        emu:write8(PL + WILL, WILL_MAX)
        if each then each() end
        emu:runFrame()
    end
end

local function shot(name)
    emu:screenshot(OUT .. "/" .. name .. ".png")
end

assert(emu:loadStateFile(STATE, 0), "state " .. STATE)
emu:setKeys(0)
frames(30, clear_foes)
-- A tier banks during the lock, as will_bank_charge leaves it.
local clock = emu:read16(CLOCK)
emu:write8(SLOW, 1)
emu:write16(READY, (clock + 330) & 0xFFFF)
emu:write8(PL + LEVEL, 1)
emu:write8(OWED, 1)
frames(70, clear_foes)
shot("1_locked_early")
frames(150, clear_foes)
shot("2_locked_late")
-- The lock ends.
emu:write16(READY, emu:read16(CLOCK))
frames(6, clear_foes)
shot("3_ready_blink")
frames(40, clear_foes)
shot("4_ready")
frames(60, clear_foes)
shot("5_a_max")
os.exit(0)

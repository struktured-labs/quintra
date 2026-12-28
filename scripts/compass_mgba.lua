-- Opens the Compass from each native checkpoint and writes what it shows
-- (test_compass_mgba.py). mGBA, not PyBoy: it answers 0xFF to a VRAM read made
-- while the screen is being drawn, as a CGB does (#1975).
local function env(name) return (assert(os.getenv(name), name)) end
local SCREEN, PL, TIER, VEIL = tonumber(env("C_SCREEN")), tonumber(env("C_PLAYER")),
    tonumber(env("C_TIER")), tonumber(env("C_VEIL"))
local SOLMAR_AT = tonumber(env("C_SOLMAR_AT"))
local out = assert(io.open(env("C_OUT"), "w"))
local SELECT, ROOM, MAP = 0x04, 5, 8

local function bytes(at, n)
    local s = {}
    for i = 0, n - 1 do s[#s + 1] = string.format("%02x", emu:read8(at + i)) end
    return table.concat(s)
end

local junk = false
local function open_compass()
    for _ = 1, 12 do
        emu:setKeys(SELECT)
        for _ = 1, 3 do emu:runFrame() end
        emu:setKeys(0)
        for _ = 1, 60 do
            emu:runFrame()
            if emu:read8(SCREEN) == MAP and emu:read8(VEIL) == 0 then
                for _ = 1, 40 do emu:runFrame() end      -- anything that draws late
                return true
            end
        end
    end
    return false
end

for line in io.lines(env("C_LIST")) do
    local state, solmar, tier, wait, shot = line:match("^(%S+) (%d+) (%d+) (%d+) (%S+)$")
    assert(emu:loadStateFile(state), "cannot load " .. state)
    for _ = 1, 8 + tonumber(wait) do
        emu:write8(PL + 2, emu:read8(PL + 1))
        emu:runFrame()
    end
    if solmar == "1" then emu:write8(SOLMAR_AT, emu:read8(SOLMAR_AT) | tonumber(env("C_SOLMAR_BIT"))) end
    if tier ~= "9" then emu:write8(TIER, tonumber(tier)) end
    emu:write8(0xFF4F, 0)
    local field = bytes(0x9000 + 109 * 16, 32)      -- mountain and reeds, as the field shows them
    -- Every other time all heroes' play tiles are junk first: whatever a MAX form,
    -- the clones, the helper or a claim pose left there must not reach the page.
    junk = not junk
    if junk then
        for at = 0x8000, 0x8000 + 80 * 16 - 1 do emu:write8(at, 0x5A) end
    end
    if not open_compass() then
        out:write(line, " CLOSED screen=", emu:read8(SCREEN), "\n")
    else
        emu:write8(0xFF4F, 0)
        local pal = {}
        for i = 0, 7 do
            emu:write8(0xFF68, 7 * 8 + i)
            pal[#pal + 1] = string.format("%02x", emu:read8(0xFF69))
        end
        local rows = {}
        for y = 0, 17 do rows[#rows + 1] = bytes(0x9800 + y * 32, 20) end
        out:write(line, " OPEN ", emu:read8(TIER), " ", bytes(0x9000 + 110 * 16, 64), " ",
            bytes(0x9000 + 50 * 16, 16), " ", bytes(0x9000 + 114 * 16, 32), " ",
            table.concat(pal), " ", table.concat(rows), " ", bytes(0x9000, 0x800), " ", field, "\n")
        if shot ~= "-" then emu:screenshot(shot) end
    end
    out:flush()
end
out:write("DONE\n")
out:close()

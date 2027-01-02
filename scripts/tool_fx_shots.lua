-- #2059: mGBA pictures of a B tool's element cue and proc burst.
-- Resumes a court checkpoint (mgba -t), gives the hero one tool, holds one
-- plain body (slot 4, as test_tool_riders) in front of the hero and uses the tool until a rider procs.
-- Saves <out>/trail-1..3.png during the first use (the element spark behind
-- the tool) and proc-1..2.png the two frames after a proc (the burst, and the
-- icon when the rider waits behind the tool's Stop). Env: QUINTRA_SHOT_DIR,
-- QUINTRA_TOOL (45 Boomerang, 46 Hookshot, 47 Morningstar, 48 Bombs), and
-- the symbol addresses QUINTRA_PL_ADDR, QUINTRA_EN_ADDR, QUINTRA_PROCS_ADDR,
-- QUINTRA_VEIL_ADDR and the three enemy_status_* arrays.
local OUT = os.getenv("QUINTRA_SHOT_DIR") or "."
local TOOL = tonumber(os.getenv("QUINTRA_TOOL") or "45")
local PL = tonumber(os.getenv("QUINTRA_PL_ADDR"))
local EN = tonumber(os.getenv("QUINTRA_EN_ADDR"))
local PROCS = tonumber(os.getenv("QUINTRA_PROCS_ADDR"))
local VEIL = tonumber(os.getenv("QUINTRA_VEIL_ADDR"))
local STATUS = tonumber(os.getenv("QUINTRA_STATUS_ADDR"))
local STATUS_TICKS = tonumber(os.getenv("QUINTRA_STATUS_TICKS_ADDR"))
local STATUS_AUX = tonumber(os.getenv("QUINTRA_STATUS_AUX_ADDR"))
local ES = 28
local KEY_B, KEY_RIGHT = 0x02, 0x10

local function r16(a) local v = emu:read8(a) + 256 * emu:read8(a + 1); return v end
local function w16(a, v) emu:write8(a, v & 255); emu:write8(a + 1, (v >> 8) & 255) end

local frame, phase, body, t0, uses, last_procs, shot = 0, "settle", nil, 0, 0, 0, 0
local bx, by

local function keep_hero()
  -- Full life, and no hurt: the hero's own blast would flash and blink him.
  emu:write8(PL + 2, emu:read8(PL + 1))         -- hp = hp_max
  emu:write8(PL + 15, 0)
  emu:write8(PL + 19, 0)                        -- cooldown
  if emu:read8(PL + 4) < 8 then emu:write8(PL + 4, 8) end
end

local function hold_body()
  if not body then return end
  local e = EN + body * ES
  w16(e + 3, bx); w16(e + 7, by)
  emu:write8(e + 14, 250)
  emu:write8(e + 1, emu:read8(e + 1) | 0x07)    -- active, awake, on screen
end

-- Where test_tool_riders stands the hero and its first body, per tool.
local HERO = { [45] = {64, 72}, [46] = {64, 72}, [47] = {72, 64}, [48] = {64, 72} }
local BODY = { [45] = {104, 72}, [46] = {104, 72}, [47] = {96, 64}, [48] = {78, 86} }   -- bombs: off the hero

local function place_hero()
  w16(PL + 9, HERO[TOOL][1]); w16(PL + 11, HERO[TOOL][2])
  -- A normal throw or swing: no Will (the court checkpoint may carry some,
  -- and max Will widens the Morningstar's orbit past the body).
  emu:write8(PL + 42, 0); emu:write8(PL + 48, 0)
end

local function pick_body()
  for i = 4, 4 do                               -- slot 4, as test_tool_riders
    local e = EN + i * ES
    do
      body = i
      bx, by = BODY[TOOL][1], BODY[TOOL][2]
      -- A plain body, as test_tool_riders' place(): a court body can carry
      -- state (an elite, a guard) that no rider lands on.
      for k = 0, ES - 1 do emu:write8(e + k, 0) end
      emu:write8(e, 2); emu:write8(e + 1, 0x07)
      w16(e + 3, bx); w16(e + 7, by)
      emu:write8(e + 14, 250); emu:write8(e + 25, 0x88)
      return
    end
  end
end

callbacks:add("frame", function()
  frame = frame + 1
  if phase == "settle" then
    if frame > 90 and emu:read8(VEIL) == 0 then
      emu:write8(PL + 44, emu:read8(PL + 44) | (0x10 << (TOOL - 45)))
      emu:write8(PL + 18, TOOL)
      emu:write8(PL + 13, 1)                    -- facing right
      emu:write8(PL + 8, 0)                     -- LCK: the rider rolls as shipped
      place_hero()
      pick_body()
      phase, t0 = "use", frame
      last_procs = emu:read8(PROCS)
    end
    return
  end
  keep_hero(); hold_body()
  local dt = frame - t0
  if phase == "use" then
    if dt == 1 or dt == 2 then
      emu:setKeys((TOOL == 48 or TOOL == 47) and KEY_B or (KEY_B | KEY_RIGHT))
    else
      emu:setKeys(0)
    end
    if uses == 0 and (dt == 6 or dt == 12 or dt == 20) then
      shot = shot + 1
      emu:screenshot(OUT .. "/trail-" .. shot .. ".png")
    end
    local p = emu:read8(PROCS)
    if p ~= last_procs then
      last_procs = p
      phase, t0 = "proc", frame
      return
    end
    if dt >= (TOOL == 48 and 110 or TOOL == 47 and 120 or 90) then
      uses = uses + 1
      -- A stopped body is not stunned again: clear it for the next use.
      if body then
        emu:write8(STATUS + body, 0); emu:write8(STATUS_TICKS + body, 0)
        emu:write8(STATUS_AUX + body, 0)
      end
      if uses >= 60 then
        console:log("[tool-fx-shots] no proc in 60 uses (body " .. tostring(body) .. ")")
        os.exit(3)
      end
      place_hero()
      t0 = frame
    end
  elseif phase == "proc" then
    if dt == 1 or dt == 3 then
      emu:screenshot(OUT .. "/proc-" .. (dt == 1 and 1 or 2) .. ".png")
    elseif dt > 3 then
      console:log("[tool-fx-shots] proc after " .. uses .. " uses")
      os.exit(0)
    end
  end
end)

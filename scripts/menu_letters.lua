-- Every menu page's letters after a fight, in mGBA (#1900). Run by
-- scripts/test_menu_letters_mgba.sh, which says what it checks.
local OUT = assert(io.open(os.getenv("LETTERS_OUT"), "w"))
local function env(name) return assert(tonumber(os.getenv(name)), name) end
local SCR, VEIL, MUTE = env("A_loop_current_screen"), env("A_palette_veil"), env("A_attract_mute")
local RS, PL, ENT = env("A_run_state"), env("A_player"), env("A_entities")
local BOSS_ROOM, HEXA = env("A_procgen_current_room_is_boss"), env("A_hexa_boss_active")
local FONT = env("A_font_min") + 130
local FIRST, LAST = env("LETTERS_FIRST"), env("LETTERS_LAST")
local A, B, SELECT, START, RIGHT, LEFT, UP, DOWN = 1, 2, 4, 8, 16, 32, 64, 128
local TITLE, CLASS, ROOM, RUSH, PACK = 1, 2, 5, 7, 9
local KEYS = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"
local VRAM, WRAM = emu.memory.vram, emu.memory.wram
local pages, wrong = 0, 0

local function say(s) OUT:write(s .. "\n"); OUT:flush() end
local function finish(s) say(s); OUT:close(); emu.frontend:quit(); error("done", 0) end
-- D000-DFFF by its bank: a frame can end while another one is mapped (#592).
local function at(a) if a >= 0xD000 then return 0x1000 + a - 0xD000 end return a - 0xC000 end
local function rd(a) return WRAM:read8(at(a)) end
local function wr(a, v) WRAM:write8(at(a), v) end
local function tick(n, keys)
  for _ = 1, n do
    wr(MUTE, 1)
    emu:setKeys(keys or 0); emu:runFrame()
  end
  emu:setKeys(0)
end
local function tap(key, rest) tick(3, key); tick(rest or 24) end
local function until_(what, limit, test)
  for _ = 1, limit do if test() then return end tick(1) end
  finish("FAIL never came: " .. what .. ", screen " .. rd(SCR) .. " veil " .. rd(VEIL) .. " boss room " .. rd(BOSS_ROOM) .. " hexa " .. rd(HEXA) .. " beaten " .. rd(RS + 11) .. " room " .. rd(RS + 1) .. " hp " .. rd(PL + 2))
end
local function shown(screen, what)
  until_(what, 1500, function() return rd(SCR) == screen and rd(VEIL) == 0 end)
  tick(30)
end

local function rows(tile)
  local s = {}
  for y = 0, 7 do s[y + 1] = VRAM:read8(0x1000 + tile * 16 + y * 2) | VRAM:read8(0x1001 + tile * 16 + y * 2) end
  return string.char(table.unpack(s))
end
local art, name = {}, {}
for i = 1, #KEYS do
  local s = {}
  for y = 0, 7 do s[y + 1] = emu:read8(FONT + i * 8 + y) end
  art[i] = string.char(table.unpack(s)); name[art[i]] = KEYS:sub(i, i)
end
local function stolen()
  local bad = {}
  for i = 1, #KEYS do
    local now = rows(i)
    if now ~= art[i] then bad[#bad + 1] = KEYS:sub(i, i) .. " shows " .. (name[now] or "no letter") end
  end
  return table.concat(bad, ", ")
end
local function page(what)
  local bad = stolen()
  pages = pages + 1
  if bad ~= "" then wrong = wrong + 1; say("  FAIL " .. what .. ": " .. bad) end
end
-- One letter's picture over another's, as #1900 did it.
local function plant(to, from)
  for y = 0, 15 do VRAM:write8(0x1000 + to * 16 + y, VRAM:read8(0x1000 + from * 16 + y)) end
end
local ZERO, G, O, P = 1, 17, 25, 26

-- The title and all behind it. Each page is opened with a P that shows O and a 0
-- that shows G: it must bring its own letters.
local function title_side(after)
  local function open(key, frames, what, screen)
    plant(P, O); plant(ZERO, G)
    tick(frames, key); shown(screen, what); page(what .. after)
  end
  page("title" .. after)
  open(SELECT, 3, "Records", TITLE)
  tap(RIGHT, 40); page("Rush records" .. after)
  tap(LEFT, 40); tap(A, 60); page("help" .. after)
  tap(B, 60); shown(TITLE, "title from help")
  open(UP | B, 126, "Rift Index", TITLE)
  tap(B, 60); shown(TITLE, "title from the index")
  open(START, 3, "Choose Your Vessel", CLASS)
  tap(B, 40); shown(TITLE, "title from the heroes")
end

local function build_page(after)
  plant(P, O); plant(ZERO, G)
  tap(B, 10); shown(RUSH, "build screen"); page("build screen" .. after)
  -- A new deal runs the game's own pickup code with the page up.
  for n = 1, 4 do
    tap(SELECT, 20); page("build screen, new deal " .. n .. after)
    tap(RIGHT, 20); page("build screen, new hero " .. n .. after)
  end
  tap(UP, 10); tap(RIGHT, 20); page("build screen, new mode" .. after)
  tap(B, 30); page("build screen, reset" .. after)          -- B undoes the options
end

local function in_arena(k)
  until_("arena " .. k, 1800, function()
    return rd(SCR) == ROOM and rd(VEIL) == 0 and rd(RS + 11) == k
      and rd(k == 9 and HEXA or BOSS_ROOM) ~= 0 end)
  tick(90)
end
-- To its arena: practice from the build screen's BOSS row, or the whole rush.
-- build_page left the cursor on MODE, the row under it.
local function choose(k)
  tap(UP, 10)
  for _ = 1, math.min(k, 10 - k) do tap(k <= 5 and RIGHT or LEFT, 24) end
  tap(A, 10); in_arena(k)
end
local function fall()
  wr(PL + 2, 0)
  shown(RUSH, "results")
end

local ok, err = pcall(function()
  until_("title", 4000, function()
    if rd(SCR) ~= TITLE then tick(2, START); tick(10) end
    return rd(SCR) == TITLE end)
  shown(TITLE, "title"); tick(60)
  -- The reader itself: it must see a planted letter, and a clean font.
  page("title, fresh")
  local kept = {}
  for i = 0, 36 * 16 + 15 do kept[i] = VRAM:read8(0x1000 + i) end
  plant(P, O); plant(ZERO, G)
  if stolen() ~= "0 shows G, P shows O" then finish("FAIL the planted letters read as: " .. stolen()) end
  for i = 0, 36 * 16 + 15 do VRAM:write8(0x1000 + i, kept[i]) end
  title_side(", fresh"); build_page(", fresh")
  for k = FIRST, LAST do
    local after = ", after boss " .. k
    say("boss " .. k)
    choose(k)
    -- Out through the Pack and the four buttons, then back in the same way.
    tap(START, 10); shown(PACK, "Pack"); page("Pack, leaving arena " .. k)
    tap(START, 20); in_arena(k)
    tick(20, A | B | SELECT | START); shown(TITLE, "title, left arena " .. k); tick(40)
    title_side(", left arena " .. k); build_page(", left arena " .. k)
    choose(k)
    if k < 9 then
      tap(START, 10); shown(PACK, "Pack"); page("Pack in arena " .. k)
      tap(START, 20); in_arena(k)
      -- Won, as combat_defeat_enemy leaves it: the gift page, then the next arena.
      for i = 0, 31 do
        local e = ENT + i * 28
        if rd(e) ~= 0 and rd(e + 20) & 1 ~= 0 then wr(e, 0) end
      end
      wr(RS + 11, rd(RS + 11) + 1); wr(RS + 12, 1)
      shown(RUSH, "gift page"); page("gift page" .. after)
      tap(DOWN, 16); tap(A, 10); in_arena(k + 1)
    end
    fall(); page("results" .. after)
    tap(A, 20); shown(TITLE, "title" .. after); tick(40)
    title_side(after); build_page(after)
  end
end)
if not ok and err ~= "done" then finish("FAIL " .. tostring(err)) end
if ok then
  finish(wrong == 0 and ("PASS " .. pages .. " pages") or ("FAIL " .. wrong .. " of " .. pages .. " pages")) end

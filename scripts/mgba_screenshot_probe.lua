-- Headless screenshot probe (#206): run a few hundred frames, save one
-- emu:screenshot() PNG and one screenshotToImage() copy, then quit.
-- QUINTRA_SHOT_DIR names the output directory.
local out = os.getenv("QUINTRA_SHOT_DIR") or "."
local frames = 0
callbacks:add("frame", function()
  frames = frames + 1
  if frames == 300 then
    emu:screenshot(out .. "/screenshot.png")
    local image = emu:screenshotToImage()
    if image then image:save(out .. "/image.png") end
  elseif frames == 302 then
    os.exit(0)
  end
end)

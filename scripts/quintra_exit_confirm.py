"""Answer the village-exit / Riftwild-arch prompt in PyBoy fixtures (#282).

Walking onto the village's north gate or a Riftwild dungeon arch no longer
commits. The cartridge raises the window to show a destination prompt; the
first A arms it and a second A leaves. Fixtures that cross one of those exits
call confirm_exit() once the hero stands on it.
"""

WY = 0xFF4A
WY_HUD = 136      # the HUD alone on the window's bottom row
WY_PROMPT = 112   # the HUD plus three prompt rows


def prompt_up(pb):
    return pb.memory[WY] == WY_PROMPT


def press_a(pb, hold=3, gap=3):
    """One clean A press: held long enough for a slow room tick to see it."""
    pb.button_press("a")
    for _ in range(hold):
        pb.tick()
    pb.button_release("a")
    for _ in range(gap):
        pb.tick()


def confirm_exit(pb, wait=60):
    """Wait for the exit prompt, then press A twice. Returns True if it showed.

    Returns False without pressing anything when no prompt appeared within
    `wait` frames (the caller's own checks then report the failure)."""
    for _ in range(wait):
        if prompt_up(pb):
            break
        pb.tick()
    else:
        return False
    press_a(pb)
    press_a(pb)
    return True

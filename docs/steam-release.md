# Steam release: building and uploading the desktop wrapper

This is the runbook for shipping Quintra on Steam with the Electron desktop
wrapper in `desktop/`. The design is in
`docs/superpowers/specs/2026-11-17-steam-desktop-wrapper.md`.

Nothing here uploads anything by itself. You run `steamcmd` by hand after
the Steamworks app exists. **Never set a branch live from a script.** Builds
go live only from the Steamworks site, and only once you choose to.

## 1. Build the packages

You need a ROM and the web bundle first:

```sh
export PATH=$HOME/gbdk/bin:$PATH GBDK_HOME=$HOME/gbdk
make gen && make -j16 rom/working/quintra.gbc
tools/build_itch_web.sh
(cd desktop && npm ci)
STEAM_APP_ID=<app id> STEAM_DEPOT_WINDOWS=<windows depot> STEAM_DEPOT_LINUX=<linux depot> \
  bash desktop/scripts/package.sh
node desktop/test/selftest.mjs        # headless (xvfb) launch, pad, save round trip
```

`package.sh` writes these files:

| Path | What it is |
| --- | --- |
| `builds/desktop/quintra-desktop-<ver>-linux-x64.tar.gz` | Linux build, for testing outside Steam |
| `builds/desktop/quintra-desktop-<ver>-win-x64.zip` | Windows build, for testing outside Steam |
| `builds/desktop/SHA256SUMS` | Checksums for the two archives |
| `builds/steam/content/windows/` | Windows depot content (`quintra.exe` at the root) |
| `builds/steam/content/linux/` | Linux depot content (`quintra` at the root) |
| `builds/steam/scripts/app_build.vdf` | SteamPipe app build script |
| `builds/steam/scripts/depot_build_{windows,linux}.vdf` | SteamPipe depot scripts |
| `builds/steam/output/` | Scratch space for steamcmd logs and cache |

The build is reproducible: mtimes come from `SOURCE_DATE_EPOCH`, which is
the HEAD commit time, and the archives are sorted with gzip and zip
timestamps stripped. Two builds of the same commit give identical SHA256SUMS.
The version string comes from `builds/itch-web/build.json`. To override it,
set `QUINTRA_DESKTOP_VERSION=v1.0.0`.

If the IDs are not set, the VDFs are rendered with `0` placeholders and the
script prints a NOTE. steamcmd rejects app 0, so you cannot upload a
placeholder build by accident. The templates live in `desktop/steam/*.template`.

CI (`desktop` job in `.github/workflows/ci.yml`) builds the same packages,
runs the self-test, and stores them as workflow artifacts
(`quintra-desktop-linux-x64`, `quintra-desktop-win-x64`,
`quintra-desktop-selftest`). CI never publishes a release.

## 2. One-time Steamworks setup (after the app ID exists)

1. **Depots.** Go to Steamworks > App Admin > SteamPipe > Depots. Create one
   Windows depot (OS: Windows, 64-bit) and one Linux depot (OS: Linux +
   SteamOS). Put both IDs in the env vars above. Publish.
2. **Launch options** (Installation > General):
   - Windows: executable `quintra.exe`, OS Windows, 64-bit only.
   - Linux: executable `quintra`, OS Linux + SteamOS.
   - No arguments are needed. The game starts fullscreen. Players can press
     F11 / Alt+Enter, or use Settings > Window mode.
3. **Steam Cloud (Auto-Cloud)** (Application > Steam Cloud):
   - Byte quota 1048576, number of files 10. The save is one 32 KiB file
     plus a `.bak`.
   - Root path: **WinAppDataRoaming**, subdirectory `Quintra/saves`,
     pattern `quintra.sav` (exactly; not `*`, so the `.bak` and `.tmp` files
     never sync), OS Windows, not recursive.
   - Root override for Linux: original root WinAppDataRoaming, new root
     **LinuxXdgDataHome**, OS Linux, add or replace path `Quintra/saves`.
     With this override, saves sync both ways between Windows and Linux/Deck.
   - The wrapper writes `%APPDATA%\Quintra\saves\quintra.sav` on Windows and
     `${XDG_DATA_HOME:-~/.local/share}/Quintra/saves/quintra.sav` on Linux.
     Writes are atomic (temp file, fsync, rename). The save is a raw 32 KiB
     MBC5 SRAM image, which is the same `.sav` format as the browser player's
     export.
   - Publish, then check it with the cloud test below.
4. **Redistributables**: none. Electron bundles everything. Leave all
   "Installation > Redistributables" boxes unchecked.
5. **Steam Input**: the game reads the standard Gamepad API. It is
   label-correct, so Nintendo pads get A on the right, and Xbox/PlayStation
   pads get the confirm button on the bottom. Under Steam Input set
   "Default configuration" to **Gamepad** (the official "Gamepad" template),
   and leave Steam Input opted in for all controller types. Players can still
   use Settings > Swap A/B and Recalibrate.
   Steam Input's virtual pad (USB id 28de:11ff) and a Steam Deck or Steam
   Controller read without Steam Input (28de:1205 and friends) use the Xbox
   layout: A is the bottom face button, B the right one, View is Select and
   Menu is Start. They never get the "press the button labelled A" prompt
   that unknown controllers get.

   **Display and focus.** The 160x144 screen is drawn at the largest
   whole-number scale that fits, counted in device pixels: 5x (800x720) on
   the Deck's 1280x800, 7x on 1920x1080, also 7x on a 1920x1080 display set to
   125% scaling. If a whole-number scale would leave more than 15% of the
   screen unused, it uses a fractional fit instead (Settings > Display:
   Integer forces whole numbers). The game pauses when the window loses focus
   (Alt+Tab, another window in front) and resumes when focus returns;
   Settings > Pause when unfocused turns that off. Keys held at the moment
   focus is lost are released, so the hero does not keep walking on return.
   The Linux self-test (`desktop/test/selftest.mjs`) checks these under Xvfb at
   1280x800: a whole-number 5x at device scale 1, 1.25 and 1.5; Steam Input's
   virtual pad (28de:11ff) and a raw Deck (28de:1205) opening Settings with
   View + Menu, confirming with A and closing with B, without a calibration
   prompt, with the game running again afterwards; and pause/resume on real
   window focus moves, when the Xvfb window can hold focus. The wrapper does not link
   the Steamworks SDK, so it cannot hear the Steam overlay's "activated"
   callback. If the overlay does not take window focus (not yet checked on
   a Deck), the game keeps running behind it: test this on hardware.
6. **Linux runtime / Steam Deck**: under Installation > Linux Runtime, pick
   **Steam Linux Runtime 3.0 (sniper)** for the Linux depot. Electron 45 needs
   its newer glibc/NSS/GBM. SteamPipe does not keep setuid bits and the
   runtime container blocks user namespaces. Chromium picks its sandbox
   before any app code runs, so the Linux depot's `quintra` is a small
   launcher script. It runs `quintra.bin --no-sandbox` unless `chrome-sandbox`
   is setuid root. That
   turns off Chromium's OS-level sandbox on Linux. This is acceptable
   because the app loads only bundled files, blocks every network request,
   and keeps contextIsolation and a validated IPC surface. In Deck Game Mode,
   Gamescope keeps the game fullscreen whatever the Window mode setting says.
7. **Launch options are fixed**: the test switches (`--quintra-selftest`,
   `--quintra-save-dir`, `--quintra-user-data`) are ignored in packaged
   builds unless `QUINTRA_ALLOW_SELFTEST=1` is set, so do not add them.

## 3. Upload a build (manual)

Install steamcmd. On Debian/Ubuntu:

```sh
sudo dpkg --add-architecture i386 && sudo apt update && sudo apt install steamcmd
# or: mkdir ~/steamcmd && cd ~/steamcmd && curl -sqL https://steamcdn-a.akamaihd.net/client/installer/steamcmd_linux.tar.gz | tar zxf -
```

Use a dedicated builder account with only "Edit App Metadata" and "Publish
App Changes To Steam" permissions, and Steam Guard on. Then run:

```sh
steamcmd +login <builder_account> \
  +run_app_build "$(pwd)/builds/steam/scripts/app_build.vdf" +quit
```

The first login asks for the Steam Guard code. `app_build.vdf` has
`SetLive ""`, so the upload lands unreleased. Then:

1. Steamworks > SteamPipe > Builds. Find the new build and add a description.
2. Set it live on a **private beta branch** (for example `testing`) and
   install it from that branch in a Steam client.
3. Only once it has passed the checks in section 4, set it live on `default`.
   Do this from the website, never from a script.

## 4. Pre-review checks (Valve's build review looks at these)

- **5-minute play check**: install from Steam on Windows, and on Linux or a
  Deck. Launch it, reach gameplay, play 5 minutes, quit from Settings > Quit
  Quintra, and relaunch. The save must persist.
- **Cloud test save**: Steam Cloud is listed, so confirm a cloud round trip
  from an account in the partner group **with developer mode OFF**:
  1. Save in-game on machine A. Wait for "Cloud sync complete" after quitting.
  2. On machine B (or after deleting the local `Quintra/saves` folder),
     launch. The save must be there.
  3. Check that Steamworks > Steam Cloud > "Recently uploaded" lists `quintra.sav`.
- **Controller**: confirm with Xbox, PlayStation, and a Switch Pro
  Controller. Check the menu confirm/cancel buttons, and Settings opening with
  Home or Select+Start.
- **Redistributables**: confirm none are installed or required. The game
  starts on a clean Windows 10/11 VM.
- **Deck Exit Game**: save in-game, press the Steam button > Exit Game right
  away, and relaunch. The wrapper flushes on SIGTERM.
- **Steam overlay**: press Shift+Tab during play and with Settings open. The
  overlay must open and close cleanly.
- **Switch Pro with Steam Input on and off**: A must be confirm in both cases.
  Check that Steam's translation plus the game's Nintendo layout never
  double-swaps A/B.
- **Offline**: the game makes no network requests (the self-test checks
  this), so it runs in Steam offline mode.

## 5. Licensing notes

The wrapper and the browser player are GPL-3.0-or-later. WasmBoy is
GPL-3.0-or-later. Electron is MIT, and Chromium ships its own notices in
`LICENSES.chromium.html` next to the executable. The in-game Credits and
licenses screen (Settings) shows every notice plus a written source offer.
The About page names the exact source commit, taken from
`build.json` `sourceCommit`. Build Steam uploads only from a commit that
is pushed to `struktured-labs/quintra` (for example a tag on `main`), never
from a PR merge ref or a local-only commit.

The store page's content survey includes the Generative AI disclosure. Some
art in Quintra was made with image-generation tools, so you must disclose it
there.

# CI and releases

Pull requests and pushes to `main` get a pass/fail signal from
[`.github/workflows/ci.yml`](../.github/workflows/ci.yml). Version tags publish
a GitHub Release. Long controller soaks run on a schedule and do not gate
merges.

The Makefile's GBDK location defaults to `/home/struktured/gbdk`. Override it
with the `GBDK` environment variable or `make GBDK=/path/to/gbdk`. CI points
that at a cached GBDK-2020 4.5.0 tree.

## What gates a pull request

| Check | Where |
|---|---|
| `cargo clippy --workspace --locked --all-targets` with `-D warnings` | Rust job |
| `cargo build --workspace --locked --all-targets` | Rust job |
| `cargo test --workspace --locked --all-targets` | Rust job |
| `make gen` and `make rom/working/quintra.gbc` (link runs `scripts/check_rom_layout.py`) | ROM job |
| `scripts/check_cartridge.py` | ROM job |
| `scripts/test_suspend.py` under PyBoy 2.7.0 (the battery power-cycle from `make preflight`, plus the stage-0 cold-resume OBJ palette and miniboss tiles) | ROM job |
| `scripts/test_title_sprite_leak.py` under PyBoy 2.7.0 (Crystal Colossus death must leak both the boss body and its pellets into OAM 20–39; that death, a crowded bullet volley, and continue-then-death must leave only the five title spirits; title BG/OBJ palette RAM and the picture must match a fresh boot, and the first room's palettes must match after New Game and Continue) | ROM job |
| `scripts/test_title_cold_obj_palettes.py` under PyBoy 2.7.0 (wipe OBJ palette RAM whenever the LCD is off, then require the five title champions to recover their authored class palettes and colors after the LCD-on VBlank reload) | ROM job |
| `scripts/test_persistent_aim.py` under PyBoy 2.7.0 (Hold Aim keeps all eight directions after the D-pad is released, including hold-up-right then stationary fire) | ROM job |
| `scripts/test_smoke.sh` under headless mGBA (the cart walk from `make test`) | ROM job |

The ROM job uploads `quintra.gbc` plus the linker `.map` and `.noi` as the
`quintra-gbc` artifact.

Rust is pinned to **1.98.1**. `Cargo.toml` still declares `rust-version =
1.75`, but the lockfile pulls crates that need Cargo edition 2024 (Rust
1.85 or newer), so 1.75 cannot build this tree.

GBDK is the upstream 4.5.0 `gbdk-linux64.tar.gz`, cached between runs. mGBA
is a development build, not the 0.10.5 release packages: those omit the
`--script` flag that `scripts/test_smoke.sh` and the controller bot require.
CI builds upstream commit `1d201b22a86d31dfb3bc75145403711f6762015f`
with Lua 5.4 and Qt/SDL/headless frontends enabled, and caches the installed
tools. It verifies the fetched commit and scripting CLI, without depending on
a moving "latest" tarball. Bump the cache key when changing build settings.
PyBoy uses the same `pyboy==2.7.0` pin as the Makefile.

The ROM link does **not** run `make all`. That target also refreshes about
460 external PyBoy curriculum states after the cartridge exists. Those states
are developer fixtures, not cart data.

## What does not gate a pull request

**rustfmt.** `cargo fmt --all -- --check` wants to reformat on the order of
440 files. Content tables are hand-aligned; formatting them is a separate
change, so CI does not run rustfmt.

**Clippy lints that already fail on main.** The gate denies new warnings and
allows only:

- `too_many_arguments`
- `needless_range_loop`
- `unnecessary_cast`
- `if_same_then_else`
- `manual_range_contains`
- `useless_format`
- `manual_div_ceil`

**`make verify` and the rest of the PyBoy curriculum.** That stack is the
local whole-game regression (town, bosses, procgen parity, music, puzzles,
and the rest). It is much longer than the suspend, title-sprite, and smoke checks above, so
it stays a local gate. Nothing in that suite was dropped because it fails on
main; it was left out so pull requests get a signal without a multi-hour run.

**Balance, endurance, and Picsean soaks.**
[`.github/workflows/endurance.yml`](../.github/workflows/endurance.yml) runs
`make endurance-report` every Monday at 07:00 UTC: 15 whole-run controller
trials that fail only on a harness fault (a missing trial row, a combat or
route stall, or too many world hops). The whole-run win, shop and
enemy-coverage bar is `make endurance`, which the pilot cannot meet yet
(#203); `workflow_dispatch` can run `endurance`, `balance`, or
`picsean-endurance` instead. They use the `mgba-headless` binary from that development build, under Xvfb.
They are not required checks.

## Cutting a release

The release workflow
([`.github/workflows/release.yml`](../.github/workflows/release.yml)) runs
only on tags that look like `v0.20.19` (`v<major>.<minor>.<patch>`) or a
playtest tag such as `v0.20.20-beta34`. A playtest tag is published as a
prerelease. Other suffixed tags are ignored. The workflow does not run on
pull requests or on ordinary pushes to `main`.

Nobody needs to push the tag: merging the release-prep PR is enough.

1. Open and merge a release-prep PR that bumps `QUINTRA_VERSION` in
   `src/game/version.h` to `vX.Y.Z` and adds `docs/releases/<tag>.md`, where
   `<tag>` is the tag to publish: `vX.Y.Z-betaN` for a playtest build (N one
   above the newest beta tag) or `vX.Y.Z` for a full release. The file name is
   the tag. Do not commit `rom/working/quintra.gbc`, and do not put a
   cartridge SHA back into `tools/build_itch_web.sh`. The script hashes the
   cartridge it was just given.
2. [`.github/workflows/auto-release-tag.yml`](../.github/workflows/auto-release-tag.yml)
   runs after every main CI run that ends green. When that commit has an
   untagged `docs/releases/<QUINTRA_VERSION>*.md`, it pushes the annotated tag
   on that commit and dispatches the release workflow on it (a tag pushed with
   `GITHUB_TOKEN` does not fire the tag push trigger). Usually that is the
   release-prep commit itself. If that commit's CI run was superseded or red,
   the next green main commit gets the tag, since it still carries the notes.
   Every later green run finds the tag and does nothing.
   `tools/release_tag.py` makes the decision; it fails the run, and tags
   nothing, when two untagged notes match the version, the name is not a
   release tag shape, or the beta number does not go above the newest beta
   tag. *Auto release tag* can also be run by hand from the Actions tab to
   re-check the newest green main commit.
   Pushing a tag by hand still works too:
   `git tag vX.Y.Z && git push origin vX.Y.Z`. To retry a release, run
   *Release* from the Actions tab with *Use workflow from* set to the tag.
3. The workflow links the ROM, runs the same cart checks as CI, and builds
   the itch web directory with `tools/build_itch_web.sh`. The recorded
   SHA-256 is the hash of that built `rom/working/quintra.gbc`.
   The workflow passes `QUINTRA_WEB_VERSION` from the tag so the archive,
   browser version label, and `build.json` agree with the release. Manual
   builds retain the beta default unless that variable is explicitly set.
   `python3 tools/test_itch_version.py` checks tag/default packaging and invalid
   versions before release packaging; it never publishes. It needs a cartridge
   already at `rom/working/quintra.gbc` (`make rom/working/quintra.gbc`).
4. It opens a GitHub Release titled `Quintra vX.Y.Z` with **no attached
   files**: neither `quintra.gbc` nor the itch web zip (which contains the
   cartridge). The standalone cartridge from the same build is the
   `quintra-gbc` CI artifact (also uploaded by the pull-request ROM job).
   Release notes come from `docs/releases/<tag>.md` when that file exists.
   When the tag already has a Release (`scripts/release_rom.sh` and a hand-run
   `gh release create` make the tag and the Release together), the step keeps
   it, notes included, and goes on to the itch push
   (`tools/github_release.sh`). A re-run of a release whose itch push failed
   works the same way. A run uses the workflow file in its own tag, so this
   does not help tags older than the script. Do not re-run an old tag once a
   newer one is on itch: it would put the old build back.

### itch.io

The publish step follows the deployment spec and `tools/deploy_itch.sh`:

```sh
butler push --if-changed --userversion <tag> builds/itch-web struktured/quintra:web
```

- Target: `struktured/quintra`
- Channel: `web` (do not rename it)
- User version: the git tag

The spec also names a `rom` channel for a separate cartridge download. That
channel is still an open product decision, and the live deploy script only
pushes `web`, so the workflow does not create a `rom` channel. The standalone
`.gbc` is not attached to the GitHub Release. Take it from the `quintra-gbc`
CI artifact, or build `rom/working/quintra.gbc` locally.

The step gets butler from `tools/fetch_butler.sh` (#1142). That script
downloads a pinned butler version from itch's documented host
(`broth.itch.zone`; `broth.itch.ovh` no longer resolves) and checks its
SHA-256 and reported version. It fails with an `::error` naming the URL or
the hash before any push. The PR job *Browser player gamepad mapping* runs
the same fetch with no key and no push, so a moved host fails a PR before it
fails a release. To bump butler, follow the comment at the top of the
script.

The step runs only when the repository secret **`BUTLER_API_KEY`** is set
(an itch.io API key). No other secret is required. `GITHUB_TOKEN` is
provided by Actions and is what creates the Release.

If the secret is absent, the GitHub Release is still created and the run
stays **green**; the itch push is skipped with a clear notice (#704). The
repository has no itch secret by design, so this is the normal path. Without
the secret:

- *Detect itch.io credentials* raises an `itch.io push skipped` notice
  annotation and writes the fallback commands for this tag into the job
  summary;
- *Publish struktured/quintra:web* is skipped.

(#715 made this run fail instead. Every tag then ended red by design, which
hid real release failures, so the skip is a notice again, but no longer a
silent one: the annotation and job summary name the tag that still needs a
hand push.)

Only the repository owner can add the secret. Agents never set it, read it,
or handle the key.

#### Local butler fallback

Use this for every tag whose release run shows the `itch.io push skipped`
notice. Run it on a machine where `butler login` has already been done. On
the lane machines butler is installed at **`~/.local/bin/butler`**, which may
not be on a non-login shell's `PATH`, so call it by that path;
`~/.local/bin/butler status` shows the account. Never paste a key into a
shell, file, log or issue.

1. Check out the tag: `git checkout vX.Y.Z-betaN`.
2. Build the cartridge: `make gen && make rom/working/quintra.gbc`.
3. Check that `sha256sum rom/working/quintra.gbc` matches the hash the tag's
   release run printed in *Link ROM and run release cart checks*. If it does
   not, stop: the local toolchain differs from CI.
4. Build the web bundle for that version:
   `QUINTRA_WEB_VERSION=vX.Y.Z-betaN tools/build_itch_web.sh`.
5. Push it:
   `~/.local/bin/butler push --if-changed --userversion vX.Y.Z-betaN builds/itch-web struktured/quintra:web`.
6. Confirm with `~/.local/bin/butler status struktured/quintra:web`: the `web` channel
   shows the new build with user version `vX.Y.Z-betaN`. Note the build number
   on the release's issue or PR.

Rerunning the release run changes nothing until the secret exists; the hand
push is the publish. `tools/deploy_itch.sh --publish` does the same build and push, but it
takes the version from `build.json`, so set `QUINTRA_WEB_VERSION` first.

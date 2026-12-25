#!/usr/bin/env bash
# Make sure the GitHub Release for a tag exists: create it, or keep the one
# that is already there.
#
#   GITHUB_REPOSITORY=owner/repo GITHUB_SHA=<commit> tools/github_release.sh <tag>
#
# release.yml runs this just before the itch push. A lane's `gh release create`
# (scripts/release_rom.sh, or by hand) makes the tag and the Release together,
# so the tag's run finds the Release already published. A plain create then
# fails with HTTP 422 "already exists", and the itch push after it never runs:
# beta127 to beta145 all stopped there. The same goes for a re-run of a release
# whose itch push failed. An existing Release is left exactly as it is, notes
# included. Any other failure to create still fails the run.
#
# Never attach build assets (.gbc or the itch web zip, which contains the
# cartridge) to a GitHub Release. The cartridge is the quintra-gbc CI artifact.
set -euo pipefail

tag="${1:?usage: tools/github_release.sh <tag>}"
repo="${GITHUB_REPOSITORY:?GITHUB_REPOSITORY is not set}"
sha="${GITHUB_SHA:?GITHUB_SHA is not set}"
ROOT="$(cd "$(dirname "$0")/.." && pwd)"
notes_file="$ROOT/docs/releases/${tag}.md"

keep_existing() {
  gh release view "$tag" --repo "$repo" --json tagName >/dev/null 2>&1 || return 1
  echo "::notice title=GitHub Release kept::$tag already has a GitHub Release; keeping it and going on."
}

if keep_existing; then
  exit 0
fi

args=(
  release create "$tag"
  --repo "$repo"
  --verify-tag
  --target "$sha"
  --title "Quintra ${tag}"
)
if [ -f "$notes_file" ]; then
  args+=(--notes-file "$notes_file")
else
  args+=(--notes "Built from ${sha}. The standalone cartridge is the quintra-gbc CI artifact and is not attached to this Release.")
fi
# Playtest tags stay prereleases. A plain vX.Y.Z tag stays a full release.
if [[ "$tag" == *-beta* ]]; then
  args+=(--prerelease)
fi

if ! gh "${args[@]}"; then
  # Someone may have made it between the look above and the create.
  if keep_existing; then
    exit 0
  fi
  echo "::error title=GitHub Release failed::could not create the GitHub Release for $tag, and none exists"
  exit 1
fi

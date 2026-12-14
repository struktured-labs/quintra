#!/usr/bin/env python3
"""Decide whether a green main commit is due a release tag.

Used by .github/workflows/auto-release-tag.yml. A release is due when the
commit's src/game/version.h names QUINTRA_VERSION vX.Y.Z and
docs/releases/ holds exactly one notes file for that version
(vX.Y.Z-betaN.md, or vX.Y.Z.md for a full release) whose tag does not exist
yet. The tag is the notes file's name, so the release-prep PR picks it.

Prints the decision. With GITHUB_OUTPUT set, writes tag=<tag> (empty when no
release is due). Exits 1 with an ::error:: annotation on a release-prep
mistake (two untagged notes, a tag shape release.yml would not publish, or a
beta number that does not go up).
"""
import argparse
import os
import re
import sys
from pathlib import Path

# Same shapes as release.yml's tag filters: one or two digits per version
# component, and up to three digits of beta.
TAG_RE = re.compile(r"^v\d{1,2}\.\d{1,2}\.\d{1,2}(?:-beta(\d{1,3}))?$")
VERSION_RE = re.compile(r'^#define QUINTRA_VERSION "([^"]+)"$', re.MULTILINE)


class ReleasePrepError(ValueError):
    """The release-prep commit needs a fix before it can be tagged."""


def newest_beta(tags):
    betas = [int(m.group(1)) for m in map(TAG_RE.match, tags) if m and m.group(1)]
    return max(betas, default=0)


def plan(version_h, notes_names, existing_tags):
    """Return (tag, reason). tag is None when no release is due."""
    match = VERSION_RE.search(version_h)
    if not match:
        raise ReleasePrepError("src/game/version.h has no QUINTRA_VERSION")
    version = match.group(1)
    existing = set(existing_tags)
    notes = sorted(
        name[:-3]
        for name in notes_names
        if name.endswith(".md")
        and (name[:-3] == version or name[:-3].startswith(version + "-beta"))
    )
    if not notes:
        return None, f"no release due: docs/releases has no notes for {version}"
    pending = [tag for tag in notes if tag not in existing]
    if not pending:
        return None, f"no release due: {', '.join(notes)} already tagged"
    if len(pending) > 1:
        raise ReleasePrepError(
            f"more than one untagged notes file for {version}: "
            f"{', '.join(pending)}; keep one"
        )
    tag = pending[0]
    shape = TAG_RE.match(tag)
    if not shape:
        raise ReleasePrepError(
            f"docs/releases/{tag}.md is not a release tag name "
            "(vX.Y.Z or vX.Y.Z-betaN, as release.yml publishes)"
        )
    if shape.group(1):
        top = newest_beta(existing)
        if int(shape.group(1)) <= top:
            raise ReleasePrepError(
                f"{tag}: beta{int(shape.group(1))} does not go above the newest "
                f"beta tag (beta{top}); rename the notes file"
            )
    return tag, f"release due: {tag}"


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--root", type=Path, default=Path("."))
    parser.add_argument("--tags-file", type=Path, required=True,
                        help="existing tag names, one per line")
    args = parser.parse_args(argv)

    version_h = (args.root / "src/game/version.h").read_text()
    notes_dir = args.root / "docs/releases"
    notes = [p.name for p in notes_dir.iterdir()] if notes_dir.is_dir() else []
    tags = [line.strip() for line in args.tags_file.read_text().splitlines()
            if line.strip()]
    try:
        tag, reason = plan(version_h, notes, tags)
    except ReleasePrepError as err:
        print(f"::error title=Release prep::{err}")
        return 1
    print(reason)
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a") as fh:
            fh.write(f"tag={tag or ''}\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())

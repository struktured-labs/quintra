#!/usr/bin/env python3
"""tools/release_tag.py picks the tag a release-prep commit asks for, once."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from release_tag import ReleasePrepError, plan  # noqa: E402

HEADER = '#ifndef X\n#define QUINTRA_VERSION "{}"\n#endif\n'
TAGS = ["v0.20.19", "v0.20.35-beta106", "v0.20.36-beta107",
        "v0.20.37-beta108", "v4.10-organic-arena-reached"]
NOTES = ["v0.20.19.md", "v0.20.35-beta106.md", "v0.20.36-beta107.md"]


def raises(version, notes, tags=TAGS):
    try:
        plan(HEADER.format(version), notes, tags)
    except ReleasePrepError as err:
        return str(err)
    raise AssertionError(f"{version} {notes} should be refused")


def main():
    # Already released: nothing to do, on every later green main commit too.
    assert plan(HEADER.format("v0.20.36"), NOTES, TAGS)[0] is None
    # Version bumped but notes not written yet: not due.
    assert plan(HEADER.format("v0.20.38"), NOTES, TAGS)[0] is None
    # A release-prep commit: the notes file names the tag.
    notes = NOTES + ["v0.20.38-beta109.md"]
    assert plan(HEADER.format("v0.20.38"), notes, TAGS) == (
        "v0.20.38-beta109", "release due: v0.20.38-beta109")
    # Notes for the hand-pushed beta108 tag landing late: already tagged.
    assert plan(HEADER.format("v0.20.37"), NOTES + ["v0.20.37-beta108.md"],
                TAGS)[0] is None
    # A full release.
    assert plan(HEADER.format("v0.21.0"), NOTES + ["v0.21.0.md"], TAGS)[0] == "v0.21.0"
    # v0.20.3 must not pick up v0.20.36's notes.
    assert plan(HEADER.format("v0.20.3"), NOTES, TAGS)[0] is None
    # Three-digit betas and two-digit components.
    assert plan(HEADER.format("v0.20.99"), ["v0.20.99-beta999.md"], TAGS)[0] == \
        "v0.20.99-beta999"

    assert "more than one" in raises(
        "v0.20.38", NOTES + ["v0.20.38-beta109.md", "v0.20.38.md"])
    assert "not a release tag name" in raises(
        "v0.20.38", NOTES + ["v0.20.38-beta109-draft.md"])
    assert "does not go above" in raises(
        "v0.20.38", NOTES + ["v0.20.38-beta108.md"])
    assert "not a release tag name" in raises(
        "v0.20.100", ["v0.20.100-beta109.md"])
    assert "no QUINTRA_VERSION" in raises("", NOTES)
    try:
        plan("int x;\n", NOTES, TAGS)
    except ReleasePrepError as err:
        assert "no QUINTRA_VERSION" in str(err)
    else:
        raise AssertionError("a header without QUINTRA_VERSION should be refused")
    print("release_tag: ok")


if __name__ == "__main__":
    main()

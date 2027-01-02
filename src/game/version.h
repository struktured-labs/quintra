#ifndef QUINTRA_GAME_VERSION_H
#define QUINTRA_GAME_VERSION_H

// The title footer's release string. For title.c the Makefile writes
// src/generated/title_version.h from scripts/quintra_version.py (#2082): the
// git tag the ROM was built from, such as "v0.20.59-beta275", with "+N" N
// commits past it. This literal is the fallback when no release tag is
// reachable (CI's shallow clones, a tarball). Release tooling also reads it
// (tools/release_tag.py), so it stays a plain one-line define.
#ifdef QUINTRA_VERSION_GEN
#include "title_version.h"
#endif
#ifndef QUINTRA_VERSION
#define QUINTRA_VERSION "v0.20.57"
#endif

#endif

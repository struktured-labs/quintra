// The stone guardians' sounds: Glarestone's lock and zap (#1977), Cragmortar's
// falling bell and boom (#1978). trap_sentry.c calls guard_sfx on every room tick
// of an attack with the attack's own clock, so a sound keeps to what is on
// screen: the bell's lowest note is the landing, hit-stop and all.
#ifndef QUINTRA_AUDIO_GUARDIAN_SFX_H
#define QUINTRA_AUDIO_GUARDIAN_SFX_H

#include <gb/gb.h>
#include "core/types.h"

// In order of weight: of two guardians the heavier sound is heard, and of two
// alike the one that began first.
#define GUARD_LOCK 0
#define GUARD_BELL 1
#define GUARD_ZAP  2
#define GUARD_BOOM 3
#define GUARD_BOOM_TICKS 10      // ticks after the landing that it still has hits

// Cue `cue` of guardian `who`, `t` ticks in (0 starts it).
void guard_sfx(u8 who, u8 cue, u8 t) BANKED;

#endif

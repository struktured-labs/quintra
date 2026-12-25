// Song mode's reviewed track index (#1528), with separately banked expression data:
// one entry per converted take, its track id (music.h) and its header,
// for music_song_start.c; music_song.c takes the names only. Keep the split Hexa coda with this score.
#ifndef QUINTRA_AUDIO_SONGS_SONG_INDEX_H
#define QUINTRA_AUDIO_SONGS_SONG_INDEX_H

#include "audio/music_song.h"
#define SONG_HEXA_CODA_BANK 63

extern const u8 song_crystal_colossus_exprs[];
extern const u8 song_crystal_colossus_fxs[];
extern const u8 song_crystal_colossus_rows[];
extern const u8 song_crystal_colossus_gains[];
extern const u8 song_crystal_colossus_styles[];
extern const u8 song_briar_crown_exprs[];
extern const u8 song_briar_crown_fxs[];
extern const u8 song_briar_crown_rows[];
extern const u8 song_briar_crown_gains[];
extern const u8 song_briar_crown_styles[];
extern const u8 song_kilnback_exprs[];
extern const u8 song_kilnback_arps[];
extern const u8 song_kilnback_fxs[];
extern const u8 song_kilnback_rows[];
extern const u8 song_kilnback_gains[];
extern const u8 song_kilnback_styles[];
extern const u8 song_frost_wyrm_exprs[];
extern const u8 song_frost_wyrm_fxs[];
extern const u8 song_frost_wyrm_rows[];
extern const u8 song_frost_wyrm_gains[];
extern const u8 song_frost_wyrm_styles[];
extern const u8 song_mire_sovereign_exprs[];
extern const u8 song_mire_sovereign_arps[];
extern const u8 song_mire_sovereign_fxs[];
extern const u8 song_mire_sovereign_rows[];
extern const u8 song_mire_sovereign_gains[];
extern const u8 song_mire_sovereign_styles[];
extern const u8 song_shadow_reaper_exprs[];
extern const u8 song_shadow_reaper_arps[];
extern const u8 song_shadow_reaper_fxs[];
extern const u8 song_shadow_reaper_rows[];
extern const u8 song_shadow_reaper_gains[];
extern const u8 song_shadow_reaper_styles[];
extern const u8 song_sun_golem_exprs[];
extern const u8 song_sun_golem_fxs[];
extern const u8 song_sun_golem_rows[];
extern const u8 song_sun_golem_gains[];
extern const u8 song_sun_golem_styles[];
extern const u8 song_blood_hydra_exprs[];
extern const u8 song_blood_hydra_fxs[];
extern const u8 song_blood_hydra_rows[];
extern const u8 song_blood_hydra_gains[];
extern const u8 song_blood_hydra_styles[];
extern const u8 song_void_lord_exprs[];
extern const u8 song_void_lord_fxs[];
extern const u8 song_void_lord_rows[];
extern const u8 song_void_lord_gains[];
extern const u8 song_void_lord_styles[];
extern const u8 song_riftwild_den_exprs[];
extern const u8 song_riftwild_den_fxs[];
extern const u8 song_riftwild_den_rows[];
extern const u8 song_riftwild_den_gains[];
extern const u8 song_riftwild_den_styles[];
extern const u8 song_hexa_dragmar_exprs[];
extern const u8 song_hexa_dragmar_fxs[];
extern const u8 song_hexa_dragmar_rows[];
extern const u8 song_hexa_dragmar_gains[];
extern const u8 song_hexa_dragmar_styles[];

#ifndef SONG_INDEX_NAMES_ONLY
static const music_song_t song_crystal_colossus = { song_crystal_colossus_rows, 2272, 0, 0x2DD8, 59, 0x80, 0xF0, 0x00, 0x90, 0x20, 1, song_crystal_colossus_gains, 5, song_crystal_colossus_styles, song_crystal_colossus_exprs, 0, song_crystal_colossus_fxs, 46 };
static const music_song_t song_briar_crown = { song_briar_crown_rows, 1568, 0, 0x2B69, 57, 0x80, 0xF0, 0x00, 0x90, 0x20, 1, song_briar_crown_gains, 5, song_briar_crown_styles, song_briar_crown_exprs, 0, song_briar_crown_fxs, 60 };
static const music_song_t song_kilnback = { song_kilnback_rows, 1056, 0, 0x2ECF, 62, 0x80, 0xF0, 0x00, 0x90, 0x20, 7, song_kilnback_gains, 5, song_kilnback_styles, song_kilnback_exprs, song_kilnback_arps, song_kilnback_fxs, 53 };
static const music_song_t song_frost_wyrm = { song_frost_wyrm_rows, 2208, 0, 0x2FC9, 58, 0x80, 0xF0, 0x00, 0x90, 0x20, 6, song_frost_wyrm_gains, 5, song_frost_wyrm_styles, song_frost_wyrm_exprs, 0, song_frost_wyrm_fxs, 50 };
static const music_song_t song_mire_sovereign = { song_mire_sovereign_rows, 2720, 0, 0x301F, 62, 0x80, 0xB0, 0x00, 0x90, 0x20, 6, song_mire_sovereign_gains, 5, song_mire_sovereign_styles, song_mire_sovereign_exprs, song_mire_sovereign_arps, song_mire_sovereign_fxs, 60 };
static const music_song_t song_shadow_reaper = { song_shadow_reaper_rows, 2592, 0, 0x2FCB, 61, 0x80, 0xF0, 0x00, 0x90, 0x20, 1, song_shadow_reaper_gains, 5, song_shadow_reaper_styles, song_shadow_reaper_exprs, song_shadow_reaper_arps, song_shadow_reaper_fxs, 47 };
static const music_song_t song_sun_golem = { song_sun_golem_rows, 2976, 0, 0x2CD3, 63, 0x80, 0xF0, 0x00, 0x90, 0x20, 7, song_sun_golem_gains, 5, song_sun_golem_styles, song_sun_golem_exprs, 0, song_sun_golem_fxs, 53 };
static const music_song_t song_blood_hydra = { song_blood_hydra_rows, 1600, 0, 0x2CCE, 59, 0x80, 0xF0, 0x00, 0x90, 0x20, 1, song_blood_hydra_gains, 5, song_blood_hydra_styles, song_blood_hydra_exprs, 0, song_blood_hydra_fxs, 47 };
static const music_song_t song_void_lord = { song_void_lord_rows, 2464, 0, 0x2FC8, 60, 0x80, 0xF0, 0x00, 0x90, 0x20, 6, song_void_lord_gains, 5, song_void_lord_styles, song_void_lord_exprs, 0, song_void_lord_fxs, 51 };
static const music_song_t song_riftwild_den = { song_riftwild_den_rows, 2112, 0, 0x3781, 57, 0x80, 0xF0, 0x00, 0x90, 0x20, 1, song_riftwild_den_gains, 5, song_riftwild_den_styles, song_riftwild_den_exprs, 0, song_riftwild_den_fxs, 32 };
static const music_song_t song_hexa_dragmar = { song_hexa_dragmar_rows, 1956, 0, 0x63D6, 58, 0x80, 0xF0, 0x80, 0x90, 0x20, 1, song_hexa_dragmar_gains, 5, song_hexa_dragmar_styles, song_hexa_dragmar_exprs, 0, song_hexa_dragmar_fxs, 51 };

#define SONG_INDEX_COUNT 11
static const u8 song_index_track[11] = { 9, 10, 11, 12, 13, 14, 15, 16, 17, 24, 25 };
static const music_song_t *const song_index_header[11] = { &song_crystal_colossus, &song_briar_crown, &song_kilnback, &song_frost_wyrm, &song_mire_sovereign, &song_shadow_reaper, &song_sun_golem, &song_blood_hydra, &song_void_lord, &song_riftwild_den, &song_hexa_dragmar };
#endif  // SONG_INDEX_NAMES_ONLY

#endif

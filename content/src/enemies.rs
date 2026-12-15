//! Enemy roster and stage-pool combat parameters.

use quintra_content::{
    AiScriptId, Enemy, EnemyStats, OddAttack, OddMove, ProjectileKind, Registry, ShotPattern,
};

use crate::ids::*;

pub const BLUE_CRAWLER: Enemy = Enemy {
    id:         ENEMY_BLUE_CRAWLER,
    symbol:     "BLUE_CRAWLER",
    name:       "B. Crawler",
    sprite_set: SPRITE_CRAWLER,
    palette:    OBJ_PAL_CRAWLER,
    stats: EnemyStats {
        hp:       8,
        damage:   1,
        speed:    64,     // 0.25 px/tick (fixed point)
        score:    10,
        weakness: 0x01,   // Fire bit
        poise:    0,
    },
    ai_script:  AiScriptId::Walker,
    drop_table: DROP_SMALL_COIN,
    biomes:     &[BIOME_CRYSTAL_CAVERNS],
};

pub const STONE_SENTINEL: Enemy = Enemy {
    id:         ENEMY_STONE_SENTINEL,
    symbol:     "STONE_SENTINEL",
    name:       "S.Sentinel",
    sprite_set: SPRITE_SENTINEL,
    palette:    OBJ_PAL_MAGIC,
    stats: EnemyStats {
        hp:       50,
        damage:   2,
        speed:    32,
        score:    200,
        weakness: 0x04,   // Lightning
        poise:    8,
    },
    ai_script:  AiScriptId::Walker,
    drop_table: DROP_SMALL_COIN,
    biomes:     &[BIOME_CRYSTAL_CAVERNS],
};

pub const HORNET: Enemy = Enemy {
    id:         ENEMY_HORNET,
    symbol:     "HORNET",
    name:       "Hornet",
    sprite_set: SPRITE_HORNET,
    palette:    OBJ_PAL_GOLD,
    stats: EnemyStats { hp: 7, damage: 1, speed: 96, score: 15, weakness: 0x02, poise: 0 },
    ai_script:  AiScriptId::Chaser,
    drop_table: DROP_SMALL_COIN,
    biomes:     &[BIOME_CRYSTAL_CAVERNS],
};

pub const SKELETON: Enemy = Enemy {
    id:         ENEMY_SKELETON,
    symbol:     "SKELETON",
    name:       "Skeleton",
    sprite_set: SPRITE_SKELETON,
    palette:    OBJ_PAL_BONE,
    stats: EnemyStats { hp: 10, damage: 1, speed: 64, score: 20, weakness: 0x08, poise: 1 },
    ai_script:  AiScriptId::Chaser,
    drop_table: DROP_SMALL_COIN,
    biomes:     &[BIOME_CRYSTAL_CAVERNS],
};

pub const ORC: Enemy = Enemy {
    id:         ENEMY_ORC,
    symbol:     "ORC",
    name:       "Orc",
    sprite_set: SPRITE_ORC,
    palette:    OBJ_PAL_GREEN,
    stats: EnemyStats { hp: 32, damage: 2, speed: 48, score: 40, weakness: 0x11, poise: 3 },  // fire + poison
    ai_script:  AiScriptId::Charger { telegraph_ticks: 30, charge_speed: 96 },
    drop_table: DROP_SMALL_COIN,
    biomes:     &[BIOME_CRYSTAL_CAVERNS],
};

pub const WISP: Enemy = Enemy {
    id:         ENEMY_WISP,
    symbol:     "WISP",
    name:       "Wisp",
    sprite_set: SPRITE_WISP,
    palette:    OBJ_PAL_BONE,
    stats: EnemyStats { hp: 7, damage: 1, speed: 32, score: 25, weakness: 0x04, poise: 0 },
    ai_script:  AiScriptId::Shooter {
        fire_rate: 90,
        projectile: ProjectileKind::Bullet,
        pattern: ShotPattern::Single,
    },
    drop_table: DROP_SMALL_COIN,
    biomes:     &[BIOME_CRYSTAL_CAVERNS],
};

pub const BOMBER: Enemy = Enemy {
    id:         ENEMY_BOMBER,
    symbol:     "BOMBER",
    name:       "Bomber",
    sprite_set: SPRITE_BOMBER,
    palette:    OBJ_PAL_RED,
    // Chunky slow walker. The real threat is the death detonation —
    // combat.c fires a 4-way revenge burst when it dies.
    stats: EnemyStats { hp: 24, damage: 2, speed: 40, score: 35, weakness: 0x02, poise: 2 },
    ai_script:  AiScriptId::Walker,
    drop_table: DROP_SMALL_COIN,
    biomes:     &[BIOME_CRYSTAL_CAVERNS],
};

pub const SHADE: Enemy = Enemy {
    id:         ENEMY_SHADE,
    symbol:     "SHADE",
    name:       "Shade",
    sprite_set: SPRITE_SHADE,
    palette:    OBJ_PAL_BONE,
    // Fragile ambusher: vanishes, reappears beside you, strikes. Weak to
    // shadow (Corvin unmakes what hides in the dark).
    stats: EnemyStats { hp: 9, damage: 2, speed: 48, score: 45, weakness: 0x08, poise: 0 },
    ai_script:  AiScriptId::Teleporter { blink_rate: 110, appear_dist: 28 },
    drop_table: DROP_SMALL_COIN,
    biomes:     &[BIOME_CRYSTAL_CAVERNS],
};

pub const WARLOCK: Enemy = Enemy {
    id:         ENEMY_WARLOCK,
    symbol:     "WARLOCK",
    name:       "Warlock",
    sprite_set: SPRITE_WARLOCK,
    palette:    OBJ_PAL_GREEN,
    // Deep-stage caster: slow drift, three-way fanned volleys. The first
    // enemy to exercise the content ShotPattern beyond Single.
    stats: EnemyStats { hp: 28, damage: 2, speed: 32, score: 55, weakness: 0x04, poise: 1 },
    ai_script:  AiScriptId::Shooter {
        fire_rate: 100,
        projectile: ProjectileKind::Bullet,
        pattern: ShotPattern::Fan(3),
    },
    drop_table: DROP_SMALL_COIN,
    biomes:     &[BIOME_CRYSTAL_CAVERNS],
};

pub const ROPE: Enemy = Enemy {
    id:         ENEMY_ROPE,
    symbol:     "ROPE",
    name:       "Rope",
    sprite_set: SPRITE_ROPE,
    palette:    OBJ_PAL_GREEN,
    // Classic Zelda snake: slithers idly, then bee-lines straight at you
    // when you share its row or column. Pure contact damage, no shots.
    // Fragile but fast on the charge — a short telegraph keeps it fair.
    stats: EnemyStats { hp: 8, damage: 2, speed: 64, score: 20, weakness: 0x01, poise: 0 },
    ai_script:  AiScriptId::Charger { telegraph_ticks: 14, charge_speed: 96 },
    drop_table: DROP_SMALL_COIN,
    biomes:     &[BIOME_CRYSTAL_CAVERNS],
};

pub const SENTRY: Enemy = Enemy {
    id:         ENEMY_SENTRY,
    symbol:     "SENTRY",
    name:       "Sentry",
    sprite_set: SPRITE_SENTRY,
    palette:    OBJ_PAL_CRAWLER,
    // Stationary turret: never moves, fires a rotating 4-way cross that
    // sweeps the room. A 10% Frost Vault hazard teaches lane routing without
    // stacking enough unavoidable chip damage to erase a long roguelike run.
    stats: EnemyStats { hp: 12, damage: 1, speed: 0, score: 40, weakness: 0x04, poise: 4 },
    ai_script:  AiScriptId::Turret { rotation: 1, fire_rate: 70 },
    drop_table: DROP_SMALL_COIN,
    biomes:     &[BIOME_CRYSTAL_CAVERNS],
};

pub const FOLDING_STAR: Enemy = Enemy {
    id:         ENEMY_FOLDING_STAR,
    symbol:     "FOLD_STAR",
    name:       "Fold Star",
    sprite_set: SPRITE_FOLD_STAR,
    palette:    OBJ_PAL_GOLD,
    // A spatial timing enemy: it blooms into untouchable diagonal echoes in
    // a deliberately lopsided rhythm, then contracts for a brief damage
    // window. Shadow cuts through its false geometry most effectively.
    stats: EnemyStats { hp: 18, damage: 2, speed: 56, score: 60, weakness: 0x08, poise: 2 },
    // One full second contracted gives slow melee champions a real punish
    // window after reading the 83-frame bloom; damage is still rejected for
    // the entire expanded phase.
    ai_script:  AiScriptId::Replicator { open_ticks: 83, closed_ticks: 60 },
    drop_table: DROP_SMALL_COIN,
    biomes:     &[BIOME_CRYSTAL_CAVERNS],
};

pub const FLUTTERBAT: Enemy = Enemy {
    id: ENEMY_FLUTTERBAT, symbol: "FLUTTERBAT", name: "Flutterbat", sprite_set: SPRITE_FLUTTERBAT,
    palette: OBJ_PAL_BONE,
    stats: EnemyStats { hp: 6, damage: 1, speed: 80, score: 18, weakness: 0x04, poise: 0 },
    ai_script: AiScriptId::Walker, drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const GLOAM_LEECH: Enemy = Enemy {
    id: ENEMY_GLOAM_LEECH, symbol: "GLOAM_LEECH", name: "GloomLeech", sprite_set: SPRITE_GLOAM_LEECH,
    palette: OBJ_PAL_RED,
    stats: EnemyStats { hp: 10, damage: 1, speed: 72, score: 35, weakness: 0x02, poise: 0 },
    ai_script: AiScriptId::Chaser, drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const CINDER_MAW: Enemy = Enemy {
    id: ENEMY_CINDER_MAW, symbol: "CINDER_MAW", name: "CinderMaw", sprite_set: SPRITE_CINDER_MAW,
    // Red, not the cold Crawler blue it wore before (#505): an Ember Depths
    // furnace mouth should read hot at a glance.
    palette: OBJ_PAL_RED,
    // Stage-2 specialist: a durable, slow caster whose three-way volleys
    // turn Ember Depths into a routing problem without adding contact speed.
    stats: EnemyStats { hp: 32, damage: 2, speed: 24, score: 50, weakness: 0x02, poise: 2 },
    ai_script: AiScriptId::Shooter {
        fire_rate: 105,
        projectile: ProjectileKind::Bullet,
        pattern: ShotPattern::Fan(3),
    },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const RIFT_OOZE: Enemy = Enemy {
    id: ENEMY_RIFT_OOZE, symbol: "RIFT_OOZE", name: "Rift Ooze", sprite_set: SPRITE_RIFT_OOZE,
    palette: OBJ_PAL_GREEN,
    // A modest body with a dangerous second beat: combat.c cracks it into
    // two 2-HP crawler fragments on death. Its low contact damage keeps the
    // surprise readable instead of turning one kill into unavoidable burst.
    stats: EnemyStats { hp: 14, damage: 1, speed: 40, score: 45, weakness: 0x01, poise: 2 },
    ai_script: AiScriptId::Walker, drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const MIRROR_MOTH: Enemy = Enemy {
    id: ENEMY_MIRROR_MOTH, symbol: "MIRROR_MOTH", name: "Mirror Moth", sprite_set: SPRITE_MIRROR_MOTH,
    // Gold, not Flutterbat's bone (#506): the two moths have near-identical
    // silhouettes, and gold is unused in Frost Vault's pool and stands out
    // on its blue floor where a blue moth would sink.
    palette: OBJ_PAL_GOLD,
    // Frost Vault controller: it reverses the hero's last movement instead
    // of homing, then sends a slow reflected bolt down the resulting lane.
    stats: EnemyStats { hp: 10, damage: 1, speed: 48, score: 38, weakness: 0x01, poise: 1 },
    ai_script: AiScriptId::Mirror { fire_rate: 120 },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const MIRE_SPORE: Enemy = Enemy {
    id: ENEMY_MIRE_SPORE, symbol: "MIRE_SPORE", name: "Mire Spore", sprite_set: SPRITE_MIRE_SPORE,
    palette: OBJ_PAL_GREEN,
    // Toxic Mire's pressure enemy: harmless while folded, then a clear fuse
    // converts close pursuit into an eight-lane dodge. Its long recovery is a
    // real punish window, especially for melee champions.
    stats: EnemyStats { hp: 13, damage: 1, speed: 0, score: 42, weakness: 0x02, poise: 1 },
    ai_script: AiScriptId::SporeMine { trigger_radius: 40, fuse_ticks: 36 },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const ECHO_GUARD: Enemy = Enemy {
    id: ENEMY_ECHO_GUARD, symbol: "ECHO_GUARD", name: "Echo Guard", sprite_set: SPRITE_ECHO_GUARD,
    palette: OBJ_PAL_GOLD,
    // Golden Temple duelist: the first hit rings off its shield and provokes
    // a short rush. The pale cooldown stance is a generous punish window;
    // poison prevents Vespine's short-range kit from being crowded out.
    stats: EnemyStats { hp: 18, damage: 2, speed: 56, score: 58, weakness: 0x10, poise: 3 },
    ai_script: AiScriptId::CounterGuard { guard_cooldown: 100, rush_ticks: 24 },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const RUNE_LANTERN: Enemy = Enemy {
    id: ENEMY_RUNE_LANTERN, symbol: "RUNE_LANTERN", name: "RuneLantern",
    sprite_set: SPRITE_RUNE_LANTERN, palette: OBJ_PAL_MAGIC,
    // Shadow/Void pressure caster: it drifts between cover and releases a
    // slow cardinal ring. The open diagonals stay readable, while the next
    // ring changes the player's safe lane instead of just adding raw damage.
    stats: EnemyStats { hp: 15, damage: 1, speed: 32, score: 52, weakness: 0x01, poise: 1 },
    ai_script: AiScriptId::Shooter {
        fire_rate: 84,
        projectile: ProjectileKind::Bullet,
        pattern: ShotPattern::Ring(4),
    },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const DREAD_BELL: Enemy = Enemy {
    id: ENEMY_DREAD_BELL, symbol: "DREAD_BELL", name: "Dread Bell",
    sprite_set: SPRITE_DREAD_BELL, palette: OBJ_PAL_RED,
    // A slow, heavy bell that telegraphs a full eight-lane peal. It is a
    // lane-changing threat rather than a fast surprise shot: move after the
    // chime and use the diagonal gaps before its next 108-frame toll.
    stats: EnemyStats { hp: 17, damage: 2, speed: 24, score: 65, weakness: 0x04, poise: 2 },
    ai_script: AiScriptId::Shooter {
        fire_rate: 108,
        projectile: ProjectileKind::Bullet,
        pattern: ShotPattern::Ring(8),
    },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const RIFT_WARDEN: Enemy = Enemy {
    id: ENEMY_RIFT_WARDEN, symbol: "RIFT_WARDEN", name: "RiftWarden",
    sprite_set: SPRITE_RIFT_WARDEN, palette: OBJ_PAL_MAGIC,
    // Late-stage lane breaker: a deliberate five-shot fan claims the center
    // and two adjacent diagonals, but leaves the outer diagonals readable.
    // It adds pressure without copying the Bell's room-wide eight-way peal.
    stats: EnemyStats { hp: 16, damage: 2, speed: 32, score: 70, weakness: 0x04, poise: 2 },
    ai_script: AiScriptId::Shooter {
        fire_rate: 92,
        projectile: ProjectileKind::Bullet,
        pattern: ShotPattern::Fan(5),
    },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const PRISM_SKITTER: Enemy = Enemy {
    id: ENEMY_PRISM_SKITTER, symbol: "PRISM_SKITTER", name: "PrismSkitt",
    sprite_set: SPRITE_PRISM_SKITTER, palette: OBJ_PAL_MAGIC,
    // Shadow Keep's new positional specialist maintains a readable ring
    // around the hero, then sends a slow rotating opposite pair through the
    // center. It creates a moving lane puzzle without copying the Bell's
    // eight-way flood or the Warden's aimed fan.
    stats: EnemyStats { hp: 14, damage: 2, speed: 56, score: 68, weakness: 0x08, poise: 1 },
    ai_script: AiScriptId::Spinner { radius: 40, fire_rate: 84 },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const DUSK_MIDGE: Enemy = Enemy {
    id: ENEMY_DUSK_MIDGE, symbol: "DUSK_MIDGE", name: "Dusk Midge",
    sprite_set: SPRITE_DUSK_MIDGE, palette: OBJ_PAL_MAGIC,
    // A small late-run harrier: it drifts quickly and periodically releases
    // a narrow three-shot fan. Its low HP and 6–8% roster weight make it a
    // readable lane-change prompt, not another Dread-Bell-scale flood.
    stats: EnemyStats { hp: 10, damage: 2, speed: 80, score: 56, weakness: 0x02, poise: 0 },
    ai_script: AiScriptId::Shooter {
        fire_rate: 96,
        projectile: ProjectileKind::Bullet,
        pattern: ShotPattern::Fan(3),
    },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const SUNWHEEL: Enemy = Enemy {
    id: ENEMY_SUNWHEEL, symbol: "SUNWHEEL", name: "Sunwheel",
    sprite_set: SPRITE_SUNWHEEL, palette: OBJ_PAL_GOLD,
    // Golden Temple's positional hazard. It keeps a compact orbit, then
    // throws a slow opposite pair through the centre: a lane-shaping prompt,
    // not another high-density projectile flood. Its apothecary OBJ slot is
    // reused only here; Dusk Midges do not occur before Bloodmoon.
    stats: EnemyStats { hp: 14, damage: 1, speed: 56, score: 62, weakness: 0x08, poise: 1 },
    ai_script: AiScriptId::Spinner { radius: 36, fire_rate: 112 },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const CINDER_KITE: Enemy = Enemy {
    id: ENEMY_CINDER_KITE, symbol: "CINDER_KITE", name: "CinderKite",
    sprite_set: SPRITE_CINDER_KITE, palette: OBJ_PAL_RED,
    // Ember's mobile counterpoint to the rooted Cinder Maw. It drifts on a
    // quick, visible beat and releases a low-damage three-lane fan slowly
    // enough to dodge between, so the added roster variety raises positioning
    // pressure without turning the early roguelike into bullet spam.
    stats: EnemyStats { hp: 12, damage: 1, speed: 80, score: 44, weakness: 0x04, poise: 0 },
    ai_script: AiScriptId::Shooter {
        fire_rate: 126,
        projectile: ProjectileKind::Bullet,
        pattern: ShotPattern::Fan(3),
    },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const BOG_TOAD: Enemy = Enemy {
    id: ENEMY_BOG_TOAD, symbol: "BOG_TOAD", name: "Bog Toad",
    sprite_set: SPRITE_BOG_TOAD, palette: OBJ_PAL_GREEN,
    // Toxic Mire's mobile threat: it crouches for a readable half-second,
    // then commits to a quick pounce. It replaces pool weight rather than
    // adding bodies, forcing a lane decision between mines and walkers.
    stats: EnemyStats { hp: 15, damage: 2, speed: 48, score: 54, weakness: 0x04, poise: 2 },
    ai_script: AiScriptId::Charger { telegraph_ticks: 28, charge_speed: 120 },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const BRAMBLE_SPRITE: Enemy = Enemy {
    id: ENEMY_BRAMBLE_SPRITE, symbol: "BRAMBLE_SPRITE", name: "BrambleSpr",
    sprite_set: SPRITE_BRAMBLE_SPRITE, palette: OBJ_PAL_GREEN,
    // Shadow Keep's Gloam Bramble keeps a broad thorn-ring around the
    // champion and sends a slow opposite pair through the centre. Its
    // generous cadence and one damage make it a readable late lane prompt,
    // while its leaf silhouette differs from Sunwheel and Prism Skitter.
    stats: EnemyStats { hp: 11, damage: 1, speed: 56, score: 46, weakness: 0x02, poise: 1 },
    ai_script: AiScriptId::Spinner { radius: 44, fire_rate: 132 },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const FROST_LANCER: Enemy = Enemy {
    id: ENEMY_FROST_LANCER, symbol: "FROST_LANCER", name: "Frost Lancer",
    sprite_set: SPRITE_FROST_LANCER, palette: OBJ_PAL_MAGIC,
    // Frost Vault's deliberate line-breaker: it pauses with an icy tell,
    // then commits to a two-pixel lane charge. It replaces a slice of the
    // existing Wisp weight instead of increasing body density, so the player
    // reads one positional threat rather than a surprise swarm.
    stats: EnemyStats { hp: 13, damage: 2, speed: 48, score: 52, weakness: 0x02, poise: 1 },
    ai_script: AiScriptId::Charger { telegraph_ticks: 34, charge_speed: 96 },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const VINE_COIL: Enemy = Enemy {
    id: ENEMY_VINE_COIL, symbol: "VINE_COIL", name: "Vine Coil",
    sprite_set: SPRITE_VINE_COIL, palette: OBJ_PAL_GREEN,
    // Verdant Hollow's stage-exclusive lane lesson. It holds a modest ring
    // around the champion and releases one slow opposite seed pair at a
    // time, so the player learns to change lanes without an early bullet
    // flood. Its eight-point pool slice replaces Flutterbats rather than
    // increasing room population or draw count.
    stats: EnemyStats { hp: 10, damage: 1, speed: 48, score: 42, weakness: 0x01, poise: 1 },
    ai_script: AiScriptId::Spinner { radius: 32, fire_rate: 124 },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const SHARD_CRAB: Enemy = Enemy {
    id: ENEMY_SHARD_CRAB, symbol: "SHARD_CRAB", name: "Shard Crab",
    sprite_set: SPRITE_SHARD_CRAB, palette: OBJ_PAL_MAGIC,
    // Crystal Caverns' first deliberate bait-and-punish creature: its shell
    // deflects one hasty hit, it scuttles forward briefly, then opens long
    // enough for every starter weapon to answer. It replaces crawler weight,
    // so early rooms gain a decision without gaining bodies or HP inflation.
    stats: EnemyStats { hp: 9, damage: 1, speed: 48, score: 32, weakness: 0x04, poise: 1 },
    ai_script: AiScriptId::CounterGuard { guard_cooldown: 96, rush_ticks: 18 },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const VOID_HALO: Enemy = Enemy {
    id: ENEMY_VOID_HALO, symbol: "VOID_HALO", name: "Void Halo",
    sprite_set: SPRITE_VOID_HALO, palette: OBJ_PAL_MAGIC,
    // Void Sanctum's wide, slow lane shaper. It holds a larger orbit than
    // the Temple's Sunwheel and releases only one opposite pair at a time,
    // replacing a fast Midge slice rather than raising room density or final
    // stage projectile volume.
    stats: EnemyStats { hp: 12, damage: 1, speed: 48, score: 64, weakness: 0x01, poise: 1 },
    ai_script: AiScriptId::Spinner { radius: 52, fire_rate: 150 },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const RIFT_CANTOR: Enemy = Enemy {
    id: ENEMY_RIFT_CANTOR, symbol: "RIFT_CANTOR", name: "Rift Cantor",
    sprite_set: SPRITE_RIFT_CANTOR, palette: OBJ_PAL_MAGIC,
    // The caller itself is a priority target rather than another projectile
    // turret. It announces a single reinforcement wave for almost a second;
    // killing it during that chant prevents the wave completely.
    stats: EnemyStats { hp: 13, damage: 1, speed: 32, score: 58, weakness: 0x08, poise: 1 },
    ai_script: AiScriptId::Summoner { sight_radius: 88, tell_ticks: 48 },
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const FACET_RAM: Enemy = Enemy {
    id: ENEMY_FACET_RAM, symbol: "FACET_RAM", name: "Facet Ram",
    sprite_set: SPRITE_FACET_RAM, palette: OBJ_PAL_MAGIC,
    // A middle-sized patrol creature, armored everywhere except the bright
    // rear facet. Its surprising backward shot is intentionally much more
    // dangerous than contact; runtime owns facing, armor, and the shot tell.
    stats: EnemyStats { hp: 30, damage: 2, speed: 56, score: 72, weakness: 0, poise: 3 },
    ai_script: AiScriptId::Walker,
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const STAGE_REAPER: Enemy = Enemy {
    id: ENEMY_STAGE_REAPER, symbol: "STAGE_REAPER", name: "Dread Reaper",
    sprite_set: SPRITE_STAGE_REAPER, palette: OBJ_PAL_BONE,
    // Exactly one is authored into each dungeon outside the random pool. Its
    // telegraphed mortal scythe cannot kill outright, but cuts any healthier
    // champion down to one heart; ordinary contact remains modest.
    stats: EnemyStats { hp: 30, damage: 2, speed: 48, score: 110, weakness: 0x04, poise: 4 },
    ai_script: AiScriptId::Walker,
    drop_table: DROP_SMALL_COIN,
    biomes: &[BIOME_CRYSTAL_CAVERNS],
};


pub const VEIL_MAGUS: Enemy = Enemy {
    id: ENEMY_VEIL_MAGUS, symbol: "VEIL_MAGUS", name: "Veil Magus",
    sprite_set: SPRITE_VEIL_MAGUS, palette: OBJ_PAL_MAGIC,
    // Blink in, telegraph, one bolt, vanish. Not a Shade: never rematerializes
    // beside the hero, and the shot is the threat.
    stats: EnemyStats { hp: 12, damage: 2, speed: 32, score: 40, weakness: 0x04, poise: 0 },
    ai_script: AiScriptId::BlinkCaster { vanish_ticks: 20, tell_ticks: 24 },
    drop_table: DROP_SMALL_COIN, biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const HEX_WALKER: Enemy = Enemy {
    id: ENEMY_HEX_WALKER, symbol: "HEX_WALKER", name: "Hex Walker",
    sprite_set: SPRITE_HEX_WALKER, palette: OBJ_PAL_CRAWLER,
    // Zelda-1 blue wizrobe: stays on screen, walks, then casts one bolt.
    stats: EnemyStats { hp: 10, damage: 1, speed: 56, score: 28, weakness: 0x01, poise: 0 },
    ai_script: AiScriptId::WalkCaster { walk_ticks: 48, tell_ticks: 16 },
    drop_table: DROP_SMALL_COIN, biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const VAULT_HAND: Enemy = Enemy {
    id: ENEMY_VAULT_HAND, symbol: "VAULT_HAND", name: "Vault Hand",
    sprite_set: SPRITE_VAULT_HAND, palette: OBJ_PAL_BONE,
    // Ceiling grabber. A successful carry returns the hero to the foyer.
    stats: EnemyStats { hp: 16, damage: 1, speed: 40, score: 50, weakness: 0x04, poise: 2 },
    ai_script: AiScriptId::Grabber { shadow_ticks: 48, grab_ticks: 48 },
    drop_table: DROP_SMALL_COIN, biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const BANE_BRUTE: Enemy = Enemy {
    id: ENEMY_BANE_BRUTE, symbol: "BANE_BRUTE", name: "Bane Brute",
    sprite_set: SPRITE_BANE_BRUTE, palette: OBJ_PAL_GREEN,
    // Long knockback. Always grouped with status-inflicting allies.
    stats: EnemyStats { hp: 22, damage: 2, speed: 40, score: 45, weakness: 0x10, poise: 3 },
    ai_script: AiScriptId::Shover,
    drop_table: DROP_SMALL_COIN, biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const ZAG_DART: Enemy = Enemy {
    id: ENEMY_ZAG_DART, symbol: "ZAG_DART", name: "Zag Dart",
    sprite_set: SPRITE_ZAG_DART, palette: OBJ_PAL_GOLD,
    // Zig-zag burst is the threat. A rare slow bolt may fire on cooldown.
    stats: EnemyStats { hp: 8, damage: 2, speed: 96, score: 22, weakness: 0x02, poise: 0 },
    ai_script: AiScriptId::ZigZag { tell_ticks: 18, burst_ticks: 28, cooldown_ticks: 90 },
    drop_table: DROP_SMALL_COIN, biomes: &[BIOME_CRYSTAL_CAVERNS],
};

// Basilisk family (AI_BEAM_CASTER). A 32x32 coiled serpent drawn from bank-1
// OBJ (GPT Image art); the beam width grows with the tier: Ley 16 px, Sun
// 24 px, Nox 32 px. Charge stamps ghost dots on the exact lanes, then the
// whole lane flips to the beam on one frame. Symbol LEYBEAM is kept for
// save/test stability; SPRITE_LEYBEAM (219) is a blank core tile.
// HP is deliberately high (48 / 72 / 96, was 14 / 20 / 26): a body this big
// should take a sustained fight from every hero, not one volley (#272).
// Keep it at or below 120: stage depth adds up to 6 and a pack alpha
// doubles the total, which must still fit in a u8.
pub const LEYBEAM: Enemy = Enemy {
    id: ENEMY_LEYBEAM, symbol: "LEYBEAM", name: "Ley Basilisk",
    sprite_set: SPRITE_LEYBEAM, palette: OBJ_PAL_GREEN,
    stats: EnemyStats { hp: 48, damage: 1, speed: 32, score: 48, weakness: 0x08, poise: 1 },
    ai_script: AiScriptId::BeamCaster { tell_ticks: 40, beam_ticks: 36, cooldown_ticks: 100 },
    drop_table: DROP_SMALL_COIN, biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const SUN_BASILISK: Enemy = Enemy {
    id: ENEMY_SUN_BASILISK, symbol: "SUN_BASILISK", name: "Sun Basilisk",
    sprite_set: SPRITE_LEYBEAM, palette: OBJ_PAL_RED,
    stats: EnemyStats { hp: 72, damage: 1, speed: 32, score: 64, weakness: 0x08, poise: 1 },
    ai_script: AiScriptId::BeamCaster { tell_ticks: 44, beam_ticks: 40, cooldown_ticks: 96 },
    drop_table: DROP_SMALL_COIN, biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const NOX_BASILISK: Enemy = Enemy {
    id: ENEMY_NOX_BASILISK, symbol: "NOX_BASILISK", name: "Nox Basilisk",
    sprite_set: SPRITE_LEYBEAM, palette: OBJ_PAL_MAGIC,
    stats: EnemyStats { hp: 96, damage: 1, speed: 32, score: 80, weakness: 0x08, poise: 1 },
    ai_script: AiScriptId::BeamCaster { tell_ticks: 48, beam_ticks: 44, cooldown_ticks: 90 },
    drop_table: DROP_SMALL_COIN, biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const FUSE_HURLER: Enemy = Enemy {
    id: ENEMY_FUSE_HURLER, symbol: "FUSE_HURLER", name: "Fuse Hurler",
    sprite_set: SPRITE_FUSE_HURLER, palette: OBJ_PAL_RED,
    // Lobs a fused bomb with a visible blast-radius tell. At close range
    // it winds up and bursts in place. Distinct from Bomber (death burst)
    // and Mire Spore (proximity mine). Never a one-shot.
    stats: EnemyStats { hp: 12, damage: 1, speed: 40, score: 36, weakness: 0x02, poise: 0 },
    ai_script: AiScriptId::BombLobber { walk_ticks: 48, tell_ticks: 20, cooldown_ticks: 90 },
    drop_table: DROP_SMALL_COIN, biomes: &[BIOME_CRYSTAL_CAVERNS],
};


pub const BUBBLE: Enemy = Enemy {
    id: ENEMY_BUBBLE, symbol: "BUBBLE", name: "Bubble",
    sprite_set: SPRITE_BUBBLE, palette: OBJ_PAL_BONE,
    // Zelda 1 Bubble: a flashing skull that locks the A button on contact.
    // Custom diagonal-bounce AI is dispatched by id; Walker is the content
    // fallback so the generated table stays on the existing AI vocabulary.
    stats: EnemyStats { hp: 6, damage: 1, speed: 40, score: 20, weakness: 0x08, poise: 0 },
    ai_script: AiScriptId::Walker,
    drop_table: DROP_SMALL_COIN, biomes: &[BIOME_CRYSTAL_CAVERNS],
};

// ---- Lane-13 odd bodies: 16x16, composable Behavior AI ----

pub const CINDER_HOPPER: Enemy = Enemy {
    id: ENEMY_CINDER_HOPPER, symbol: "CINDER_HOPPER", name: "Cinder Hop",
    sprite_set: SPRITE_ODD_SLOT_A, palette: OBJ_PAL_RED,
    // Crouches, leaps in an arc toward the hero (a shadow marks the landing
    // tile), lands with a ring of eight slow embers. The body stays solid mid-air.
    stats: EnemyStats { hp: 18, damage: 2, speed: 48, score: 52, weakness: 0x02, poise: 2 },
    ai_script: AiScriptId::Behavior {
        movement: OddMove::Leap, attack: OddAttack::Shockwave, period: 96,
    },
    drop_table: DROP_SMALL_COIN, biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const RIM_GLAIVE: Enemy = Enemy {
    id: ENEMY_RIM_GLAIVE, symbol: "RIM_GLAIVE", name: "Rim Glaive",
    sprite_set: SPRITE_ODD_SLOT_A, palette: OBJ_PAL_CRAWLER,
    // Clings to the room rim and crawls along it. When the hero shares its
    // row or column it rears up, then throws a 16x16 glaive that flies out
    // and comes back.
    stats: EnemyStats { hp: 16, damage: 2, speed: 56, score: 56, weakness: 0x01, poise: 2 },
    ai_script: AiScriptId::Behavior {
        movement: OddMove::WallHug, attack: OddAttack::Glaive, period: 100,
    },
    drop_table: DROP_SMALL_COIN, biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const HOLLOW_CENSER: Enemy = Enemy {
    id: ENEMY_HOLLOW_CENSER, symbol: "HOLLOW_CENSER", name: "H. Censer",
    sprite_set: SPRITE_ODD_SLOT_A, palette: OBJ_PAL_MAGIC,
    // Swings through a slow figure-8. Rings, then releases a big slow orb
    // that steers toward the hero for three seconds; three hits pop it.
    stats: EnemyStats { hp: 20, damage: 2, speed: 40, score: 64, weakness: 0x04, poise: 1 },
    ai_script: AiScriptId::Behavior {
        movement: OddMove::Figure8, attack: OddAttack::HomingOrb, period: 150,
    },
    drop_table: DROP_SMALL_COIN, biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const GRAVE_MOLE: Enemy = Enemy {
    id: ENEMY_GRAVE_MOLE, symbol: "GRAVE_MOLE", name: "Grave Mole",
    sprite_set: SPRITE_ODD_SLOT_A, palette: OBJ_PAL_GREEN,
    // Digs in and travels hidden (only a dirt mound shows, nothing can hit
    // it), surfaces near the hero, then lobs a 16x16 boulder that bursts
    // into four diagonal shards at a wall or after about a second.
    stats: EnemyStats { hp: 22, damage: 2, speed: 40, score: 68, weakness: 0x02, poise: 2 },
    ai_script: AiScriptId::Behavior {
        movement: OddMove::Burrow, attack: OddAttack::SplitBoulder, period: 60,
    },
    drop_table: DROP_SMALL_COIN, biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const GLASS_KNIGHT: Enemy = Enemy {
    id: ENEMY_GLASS_KNIGHT, symbol: "GLASS_KNIGHT", name: "Glass Kngt",
    // Blue glass: gold vanished against the Golden Temple floor.
    sprite_set: SPRITE_ODD_SLOT_A, palette: OBJ_PAL_CRAWLER,
    // Mirrors the hero across the room's centre line. Holds still while a
    // dotted aim line shows the lane, then fires a fast 16x16 lance down it.
    stats: EnemyStats { hp: 22, damage: 2, speed: 56, score: 72, weakness: 0x04, poise: 2 },
    ai_script: AiScriptId::Behavior {
        movement: OddMove::MirrorHero, attack: OddAttack::Lance, period: 110,
    },
    drop_table: DROP_SMALL_COIN, biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const RUNE_WEAVER: Enemy = Enemy {
    id: ENEMY_RUNE_WEAVER, symbol: "RUNE_WEAVER", name: "Rune Weavr",
    sprite_set: SPRITE_ODD_SLOT_A, palette: OBJ_PAL_RED,
    // Crosses the room along a lane, bobbing on a sine wave. Hovers and
    // drops a rune mine that blinks while it arms, then bursts four ways.
    stats: EnemyStats { hp: 24, damage: 2, speed: 40, score: 72, weakness: 0x01, poise: 1 },
    ai_script: AiScriptId::Behavior {
        movement: OddMove::SineDrift, attack: OddAttack::Mines, period: 100,
    },
    drop_table: DROP_SMALL_COIN, biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub const HUE_MIMIC: Enemy = Enemy {
    id: ENEMY_HUE_MIMIC, symbol: "HUE_MIMIC", name: "Hue Mimic",
    // The palette is a placeholder: hue_mimic.c repaints the body every
    // frame from its colour clock (decoys from loaded room slots, OBJ 1
    // while it wears the hero's starting colour).
    sprite_set: SPRITE_ODD_SLOT_B, palette: OBJ_PAL_CRAWLER,
    // Changes colour every 1-2 s. Only while it wears the hero's starting
    // colour (shell open, eye showing, chime) do hits land; otherwise shots
    // bounce. Floats in a slow figure-8 and, closed, rings out embers.
    // Placed by hue_mimic.c (stages 5-9, about one room in four), not by
    // the stage pools.
    stats: EnemyStats { hp: 18, damage: 2, speed: 40, score: 80, weakness: 0x00, poise: 1 },
    ai_script: AiScriptId::Behavior {
        movement: OddMove::Figure8, attack: OddAttack::Shockwave, period: 150,
    },
    drop_table: DROP_SMALL_COIN, biomes: &[BIOME_CRYSTAL_CAVERNS],
};

pub fn register(r: &mut Registry) {
    r.add_enemy(BLUE_CRAWLER.clone());
    r.add_enemy(STONE_SENTINEL.clone());
    r.add_enemy(HORNET.clone());
    r.add_enemy(SKELETON.clone());
    r.add_enemy(ORC.clone());
    r.add_enemy(WISP.clone());
    r.add_enemy(BOMBER.clone());
    r.add_enemy(SHADE.clone());
    r.add_enemy(WARLOCK.clone());
    r.add_enemy(ROPE.clone());
    r.add_enemy(SENTRY.clone());
    r.add_enemy(FOLDING_STAR.clone());
    r.add_enemy(FLUTTERBAT.clone());
    r.add_enemy(GLOAM_LEECH.clone());
    r.add_enemy(CINDER_MAW.clone());
    r.add_enemy(RIFT_OOZE.clone());
    r.add_enemy(MIRROR_MOTH.clone());
    r.add_enemy(MIRE_SPORE.clone());
    r.add_enemy(ECHO_GUARD.clone());
    r.add_enemy(RUNE_LANTERN.clone());
    r.add_enemy(DREAD_BELL.clone());
    r.add_enemy(RIFT_WARDEN.clone());
    r.add_enemy(PRISM_SKITTER.clone());
    r.add_enemy(DUSK_MIDGE.clone());
    r.add_enemy(SUNWHEEL.clone());
    r.add_enemy(CINDER_KITE.clone());
    r.add_enemy(BOG_TOAD.clone());
    r.add_enemy(BRAMBLE_SPRITE.clone());
    r.add_enemy(FROST_LANCER.clone());
    r.add_enemy(VINE_COIL.clone());
    r.add_enemy(SHARD_CRAB.clone());
    r.add_enemy(VOID_HALO.clone());
    r.add_enemy(RIFT_CANTOR.clone());
    r.add_enemy(FACET_RAM.clone());
    r.add_enemy(STAGE_REAPER.clone());
    r.add_enemy(VEIL_MAGUS.clone());
    r.add_enemy(HEX_WALKER.clone());
    r.add_enemy(VAULT_HAND.clone());
    r.add_enemy(BANE_BRUTE.clone());
    r.add_enemy(ZAG_DART.clone());
    r.add_enemy(LEYBEAM.clone());
    r.add_enemy(FUSE_HURLER.clone());
    r.add_enemy(SUN_BASILISK.clone());
    r.add_enemy(NOX_BASILISK.clone());
    r.add_enemy(BUBBLE.clone());
    r.add_enemy(CINDER_HOPPER.clone());
    r.add_enemy(RIM_GLAIVE.clone());
    r.add_enemy(HOLLOW_CENSER.clone());
    r.add_enemy(GRAVE_MOLE.clone());
    r.add_enemy(GLASS_KNIGHT.clone());
    r.add_enemy(RUNE_WEAVER.clone());
    r.add_enemy(HUE_MIMIC.clone());
}

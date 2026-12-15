//! Champion weapons, signature actives, and run-long relics.

use quintra_content::{Effect, Item, ItemKind, ProjectileKind, Rarity, Registry, Stat};

use crate::ids::*;

pub const CLAW_COMBO: Item = Item {
    id:          ITEM_CLAW_COMBO,
    name:        "Claw Sword",
    description: "Spin all round, stab deep. Full hearts: beam.",
    kind: ItemKind::Weapon {
        fire_rate:  20,    // melee-only claw: fastest contact cadence; SPD accelerates it
        damage:     1,
        projectile: ProjectileKind::Spike,
        mp_cost:    0,
    },
    icon_sprite: SPRITE_ITEM_CLAW,
    palette:     OBJ_PAL_ITEM_GOLD,
    rarity:      Rarity::Common,
    effects:     &[],
};

pub const HOWL: Item = Item {
    id:          ITEM_HOWL,
    name:        "Moonfire",
    description: "Tap: homing fire. Hold: flame ward.",
    kind: ItemKind::Active { cooldown_rooms: 2 },
    icon_sprite: SPRITE_ITEM_HOWL,
    palette:     OBJ_PAL_ITEM_GOLD,
    rarity:      Rarity::Rare,
    // B is an immediate eight-spike ring plus a very short activation ward;
    // it is not a room-clear stun or a durable projectile shield.
    effects: &[],
};

// --- Other starter weapons (one per class)

pub const TAIL_SPIKE: Item = Item {
    id:          ITEM_TAIL_SPIKE,
    name:        "Tail Spike",
    description: "Short heavy strike. Bonus damage on hit.",
    kind: ItemKind::Weapon { fire_rate: 28, damage: 4, projectile: ProjectileKind::Spike, mp_cost: 0 },
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Common,
    effects: &[],
};

pub const FEATHER_SHURIKEN: Item = Item {
    id:          ITEM_FEATHER_SHURI,
    name:        "Featherbarb",
    description: "Ranged shuriken. Returns after hit.",
    // #214: the glass cannon's shot; 5 per hit with Corvin's ATK.
    kind: ItemKind::Weapon { fire_rate: 22, damage: 3, projectile: ProjectileKind::Shuriken, mp_cost: 0 },
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Common,
    effects: &[],
};

pub const BUBBLE_BOLT: Item = Item {
    id:          ITEM_BUBBLE_BOLT,
    name:        "BubbleBolt",
    description: "Slow piercing bubble.",
    kind: ItemKind::Weapon { fire_rate: 30, damage: 2, projectile: ProjectileKind::Bubble, mp_cost: 0 },
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Common,
    effects: &[],
};

pub const STINGER: Item = Item {
    id:          ITEM_STINGER,
    name:        "Stinger",
    description: "Fast, short-range strike.",
    kind: ItemKind::Weapon { fire_rate: 20, damage: 2, projectile: ProjectileKind::Spike, mp_cost: 0 },
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Common,
    // No StatBoost: weapon effects never run (the starter is never picked up
    // and a weapon swap only changes player.starter_weapon), so the old +3
    // LCK was never applied. Design call on #676: keep it that way.
    effects: &[],
};

// --- Actives

pub const STONESKIN: Item = Item {
    id: ITEM_STONESKIN, name: "Thunder",
    description: "Tap: sure stun bolt. Hold: stoneskin.",
    kind: ItemKind::Active { cooldown_rooms: 2 },
    icon_sprite: SPRITE_ITEM_HOWL, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Rare,
    effects: &[],
};

pub const MURDER: Item = Item {
    id: ITEM_MURDER, name: "Hex",
    description: "Tap: confusion orb. Hold: shadow veil.",
    kind: ItemKind::Active { cooldown_rooms: 3 },
    icon_sprite: SPRITE_ITEM_HOWL, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Rare,
    // Runtime marks one concrete live target. It complements Murderstorm's
    // five-lane crowd fan instead of being a smaller copy of the same move.
    effects: &[],
};

pub const TIDAL_WAVE: Item = Item {
    id: ITEM_TIDAL_WAVE, name: "Blizzard",
    description: "Tap: steered icicle. Hold: cure.",
    kind: ItemKind::Active { cooldown_rooms: 2 },
    icon_sprite: SPRITE_ITEM_HOWL, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Rare,
    effects: &[],
};

pub const SWARM: Item = Item {
    id: ITEM_SWARM, name: "Bramble",
    description: "Tap: poison thorns. Hold: thorn mirror.",
    kind: ItemKind::Active { cooldown_rooms: 3 },
    icon_sprite: SPRITE_ITEM_HOWL, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Rare,
    effects: &[],
};

// --- Passive stat boosts (dropped from enemies + shops)

pub const IRON_HEART: Item = Item {
    id: ITEM_IRON_HEART, name: "Iron Heart",
    description: "Permanent +2 max HP for this run.",
    kind: ItemKind::Passive,
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Uncommon,
    effects: &[Effect::StatBoost { stat: Stat::Hp, delta: 2 }],
};

pub const SPEED_RING: Item = Item {
    id: ITEM_SPEED_RING, name: "Speed Ring",
    description: "+1 SPD.",
    kind: ItemKind::Passive,
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Uncommon,
    effects: &[Effect::StatBoost { stat: Stat::Spd, delta: 1 }],
};

pub const POWER_STONE: Item = Item {
    id: ITEM_POWER_STONE, name: "PowerStone",
    description: "+1 ATK damage.",
    kind: ItemKind::Passive,
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Uncommon,
    effects: &[Effect::StatBoost { stat: Stat::Atk, delta: 1 }],
};

pub const TOUGH_SKIN: Item = Item {
    id: ITEM_TOUGH_SKIN, name: "Tough Skin",
    description: "+1 DEF — soaks incoming damage.",
    kind: ItemKind::Passive,
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Uncommon,
    effects: &[Effect::StatBoost { stat: Stat::Def, delta: 1 }],
};

pub const LUCKY_COIN: Item = Item {
    id: ITEM_LUCKY_COIN, name: "Lucky Coin",
    description: "+1 LCK. Better drops + crit chance.",
    kind: ItemKind::Passive,
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Rare,
    // #1268: +1 (was +2); LCK capped by stage 3 of 9.
    effects: &[Effect::StatBoost { stat: Stat::Lck, delta: 1 }],
};

pub const MANA_GEM: Item = Item {
    id: ITEM_MANA_GEM, name: "Mana Gem",
    description: "+2 max MP.",
    kind: ItemKind::Passive,
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Uncommon,
    effects: &[Effect::StatBoost { stat: Stat::Mp, delta: 2 }],
};

pub const WARD_CHARM: Item = Item {
    id: ITEM_WARD_CHARM, name: "Ward Charm",
    description: "+1 DEF/LCK. WARD.",
    kind: ItemKind::Passive,
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Rare,
    effects: &[
        Effect::StatBoost { stat: Stat::Def, delta: 1 },
        Effect::StatBoost { stat: Stat::Lck, delta: 1 },
    ],
};

pub const SWIFT_FANG: Item = Item {
    id: ITEM_SWIFT_FANG, name: "Swift Fang",
    description: "+1 SPD, +1 ATK.",
    kind: ItemKind::Passive,
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Rare,
    effects: &[
        Effect::StatBoost { stat: Stat::Spd, delta: 1 },
        Effect::StatBoost { stat: Stat::Atk, delta: 1 },
    ],
};

pub const HUNTERS_EYE: Item = Item {
    id: ITEM_HUNTERS_EYE, name: "HuntersEye",
    description: "+2 LCK. Fortune favors the watcher.",
    kind: ItemKind::Passive,
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Rare,
    // #1268: +2 (was +3).
    effects: &[Effect::StatBoost { stat: Stat::Lck, delta: 2 }],
};

pub const BLOOD_SIGIL: Item = Item {
    id: ITEM_BLOOD_SIGIL, name: "VampSigil",
    description: "+1 ATK, +1 max HP. Heal every fifth kill.",
    kind: ItemKind::Passive,
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_ITEM_GOLD, rarity: Rarity::Rare,
    effects: &[
        Effect::StatBoost { stat: Stat::Atk, delta: 1 },
        Effect::StatBoost { stat: Stat::Hp, delta: 1 },
    ],
};

// A run-changing physical weapon rather than another starter reskin.  It
// swings farther than a claw, cleaves a small pack, and pays for that reach
// with the slowest authored A cadence.  It can appear from miniboss and vault
// weapon orbs for every champion, including the ranged vessels.
pub const RIFT_FLAIL: Item = Item {
    id:          ITEM_RIFT_FLAIL,
    name:        "Rift Flail",
    description: "3-pierce slow sweep.",
    kind: ItemKind::Weapon { fire_rate: 36, damage: 3, projectile: ProjectileKind::Flail, mp_cost: 0 },
    icon_sprite: SPRITE_ITEM_CLAW,
    palette:     OBJ_PAL_ITEM_GOLD,
    rarity:      Rarity::Rare,
    effects:     &[],
};

// A deliberate counterpart to the Flail: it is not a wide crowd-clearer.
// Astral Spear takes a slower, committed thrust down one lane, reaches well
// beyond the Wolfkin claw, and rewards a player who lines up a dangerous
// enemy instead of firing freely into a crowd.
pub const ASTRAL_SPEAR: Item = Item {
    id:          ITEM_ASTRAL_SPEAR,
    name:        "Astral Spear",
    description: "Long precise thrust.",
    kind: ItemKind::Weapon { fire_rate: 42, damage: 4, projectile: ProjectileKind::Spear, mp_cost: 0 },
    icon_sprite: SPRITE_ITEM_CLAW,
    palette:     OBJ_PAL_ITEM_GOLD,
    rarity:      Rarity::Rare,
    effects:     &[],
};

// Dungeon tools are physical charges, not permanent stat lines. Each copy
// occupies one Pack slot and is consumed on use, recreating FFA's pleasure of
// finding a strange implement whose best moment may be several rooms later.
pub const RIFT_BOMB: Item = Item {
    id: ITEM_RIFT_BOMB, name: "Rift Bomb",
    description: "Break cover and burst every nearby lane.",
    kind: ItemKind::Consumable { uses: 1 },
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_RED, rarity: Rarity::Uncommon,
    effects: &[],
};

pub const ECHO_CHIME: Item = Item {
    id: ITEM_ECHO_CHIME, name: "Echo Chime",
    description: "Still bullets; expose a secret and nearby paths.",
    kind: ItemKind::Consumable { uses: 1 },
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_MAGIC, rarity: Rarity::Uncommon,
    effects: &[],
};

pub const MIRROR_SHARD: Item = Item {
    id: ITEM_MIRROR_SHARD, name: "Mirror Shard",
    description: "Turn every hostile shot back on its maker.",
    kind: ItemKind::Consumable { uses: 1 },
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_MAGIC, rarity: Rarity::Rare,
    effects: &[],
};

// These two run-long projectile verbs do not occur in shops or ordinary
// drops. Their only source is a Worldglass cache in Hollow Riftwild, making
// counterpart exploration produce builds unavailable on the Waking route.
pub const BLAST_SEED: Item = Item {
    id: ITEM_BLAST_SEED, name: "Blast Seed",
    description: "First impact blooms into a wide damaging burst.",
    kind: ItemKind::Passive,
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_RED,
    rarity: Rarity::Rare, effects: &[],
};

pub const RIFT_LENS: Item = Item {
    id: ITEM_RIFT_LENS, name: "Rift Lens",
    description: "Every third primary attack becomes a heavy beam.",
    kind: ItemKind::Passive,
    icon_sprite: SPRITE_ITEM_CLAW, palette: OBJ_PAL_MAGIC,
    rarity: Rarity::Rare, effects: &[],
};

pub const BOOMERANG: Item = Item {
    id: ITEM_BOOMERANG, name: "Boomerang",
    description: "B on cooldown throws a returning stun-and-fetch tool.",
    kind: ItemKind::Passive,
    icon_sprite: SPRITE_ITEM_BOOMERANG, palette: OBJ_PAL_MAGIC,
    rarity: Rarity::Rare, effects: &[],
};

pub fn register(r: &mut Registry) {
    r.add_item(CLAW_COMBO.clone());
    r.add_item(TAIL_SPIKE.clone());
    r.add_item(FEATHER_SHURIKEN.clone());
    r.add_item(BUBBLE_BOLT.clone());
    r.add_item(STINGER.clone());
    r.add_item(HOWL.clone());
    r.add_item(STONESKIN.clone());
    r.add_item(MURDER.clone());
    r.add_item(TIDAL_WAVE.clone());
    r.add_item(SWARM.clone());
    r.add_item(IRON_HEART.clone());
    r.add_item(SPEED_RING.clone());
    r.add_item(POWER_STONE.clone());
    r.add_item(TOUGH_SKIN.clone());
    r.add_item(LUCKY_COIN.clone());
    r.add_item(MANA_GEM.clone());
    r.add_item(WARD_CHARM.clone());
    r.add_item(SWIFT_FANG.clone());
    r.add_item(HUNTERS_EYE.clone());
    r.add_item(BLOOD_SIGIL.clone());
    r.add_item(RIFT_FLAIL.clone());
    r.add_item(ASTRAL_SPEAR.clone());
    r.add_item(RIFT_BOMB.clone());
    r.add_item(ECHO_CHIME.clone());
    r.add_item(MIRROR_SHARD.clone());
    r.add_item(BLAST_SEED.clone());
    r.add_item(RIFT_LENS.clone());
    r.add_item(BOOMERANG.clone());
}

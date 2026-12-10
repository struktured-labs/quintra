//! Enemy definitions + AI script vocabulary.

use serde::{Deserialize, Serialize};

use crate::effects::ProjectileKind;
use crate::refs::*;

#[derive(Copy, Clone, PartialEq, Eq, Debug, Serialize, Deserialize)]
pub struct EnemyStats {
    pub hp:       u8,    // 1-250
    pub damage:   u8,    // contact damage in half-hearts
    pub speed:    u8,    // px/tick fixed point
    pub score:    u8,    // points on kill
    pub weakness: u8,    // element bitmask: 1=Fire 2=Ice 4=Lightning 8=Shadow 16=Poison
    pub poise:    u8,    // hits before flinching (boss armor)
}

#[derive(Copy, Clone, PartialEq, Eq, Debug, Serialize, Deserialize)]
pub enum ShotPattern {
    Single,                 // one shot toward player
    Fan(u8),                // N shots in fan
    Ring(u8),               // N shots in ring
    Burst(u8),              // N rapid shots
    Spiral { steps: u8 },   // rotating
}

#[derive(Copy, Clone, PartialEq, Eq, Debug, Serialize, Deserialize)]
pub enum AiScriptId {
    Walker,                                                                  // straight line, ignores player
    Chaser,                                                                  // pathfind 4-dir
    Charger  { telegraph_ticks: u8, charge_speed: u8 },
    Shooter  { fire_rate: u8, projectile: ProjectileKind, pattern: ShotPattern },
    Spinner  { radius: u8, fire_rate: u8 },
    Turret   { rotation: u8, fire_rate: u8 },
    // Penta DNA — bullet-hell flavors:
    SprayPattern { angles: u8, fire_rate: u8 },
    AimedBurst   { burst_size: u8, recovery_ticks: u8 },
    /// Vanish, reappear near the player, strike-window, repeat.
    Teleporter   { blink_rate: u8, appear_dist: u8 },
    /// Expands into diagonal echoes on an irregular cadence, then contracts
    /// into a short vulnerable phase.
    Replicator   { open_ticks: u8, closed_ticks: u8 },
    /// Tracks the hero's last movement in reverse and periodically reflects
    /// an aimed bolt back through the room.
    Mirror       { fire_rate: u8 },
    /// Dormant proximity mine: arms when approached, telegraphs, then emits
    /// a radial burst and spends a recovery window harmlessly regrowing.
    SporeMine    { trigger_radius: u8, fuse_ticks: u8 },
    /// Blocks the first incoming attack, rushes its source, then stays exposed
    /// until the guard cooldown completes.
    CounterGuard { guard_cooldown: u8, rush_ticks: u8 },
    /// Holds position until the champion enters its awareness radius, then
    /// performs a readable chant before calling a single bounded escort wave.
    Summoner     { sight_radius: u8, tell_ticks: u8 },
    /// Vanish, reappear at a fair distance, telegraph, shoot, vanish again.
    BlinkCaster  { vanish_ticks: u8, tell_ticks: u8 },
    /// Cardinal walk, stop, telegraph, one aimed bolt, walk again.
    WalkCaster   { walk_ticks: u8, tell_ticks: u8 },
    /// Shadow grows, body drops, grab; a full grab warps to the foyer.
    Grabber      { shadow_ticks: u8, grab_ticks: u8 },
    /// Slow walker whose contact knockback is unusually long.
    Shover,
    /// Tell, then a zig-zag burst. Rare cooldown bolt is flavour only.
    ZigZag       { tell_ticks: u8, burst_ticks: u8, cooldown_ticks: u8 },
    /// Charge tell, then a cardinal 16-px-wide sustained beam.
    BeamCaster   { tell_ticks: u8, beam_ticks: u8, cooldown_ticks: u8 },
    /// Walk, telegraph, lob a fused bomb; close-range wind-up blast.
    BombLobber   { walk_ticks: u8, tell_ticks: u8, cooldown_ticks: u8 },
    /// Composable lane-13 behavior: any movement with any attack. `period`
    /// is the frames between attack telegraphs (see 2026-12-07 spec).
    Behavior     { movement: OddMove, attack: OddAttack, period: u8 },
}

/// Movement half of `AiScriptId::Behavior`. Values are the C `ODD_MOVE_*`.
#[derive(Copy, Clone, PartialEq, Eq, Debug, Serialize, Deserialize)]
pub enum OddMove {
    /// Leap arcs: crouch, airborne arc with a landing shadow, land.
    Leap,
    /// Crawl along the room rim (wall-hugging), clockwise or counter.
    WallHug,
    /// Lissajous figure-8 float around a drifting anchor.
    Figure8,
    /// Dig in, travel hidden (only a dirt mound shows), surface near the hero.
    Burrow,
    /// Mirror the hero across the room's vertical centre line.
    MirrorHero,
    /// Cross the room along a lane, bobbing on a sine wave.
    SineDrift,
}

impl OddMove {
    pub const fn code(self) -> u8 {
        match self {
            OddMove::Leap => 0, OddMove::WallHug => 1, OddMove::Figure8 => 2,
            OddMove::Burrow => 3, OddMove::MirrorHero => 4, OddMove::SineDrift => 5,
        }
    }
}

/// Attack half of `AiScriptId::Behavior`. Values are the C `ODD_ATK_*`.
#[derive(Copy, Clone, PartialEq, Eq, Debug, Serialize, Deserialize)]
pub enum OddAttack {
    /// Ring of eight slow shots from the feet (fired on landing / surfacing).
    Shockwave,
    /// 16x16 spinning glaive thrown along the hero's row or column; returns.
    Glaive,
    /// Slow 16x16 homing orb with 3 HP; can be shot down.
    HomingOrb,
    /// 16x16 rock lobbed at the hero; bursts into four diagonal shards at a
    /// wall or after ~1 s.
    SplitBoulder,
    /// Dotted aim line, then a fast 16x16 bolt down that exact line.
    Lance,
    /// Drops a rune mine that blinks while arming, then bursts four ways.
    Mines,
}

impl OddAttack {
    pub const fn code(self) -> u8 {
        match self {
            OddAttack::Shockwave => 0, OddAttack::Glaive => 1, OddAttack::HomingOrb => 2,
            OddAttack::SplitBoulder => 3, OddAttack::Lance => 4, OddAttack::Mines => 5,
        }
    }
}


// Container with &'static str and &'static [BiomeId] — no serde.
#[derive(Clone, PartialEq, Eq, Debug)]
pub struct Enemy {
    pub id: EnemyId,
    /// Stable C-facing identifier without the ENEMY_ prefix.
    pub symbol: &'static str,
    pub name: &'static str,
    pub sprite_set: SpriteRef,
    pub palette: PaletteRef,
    pub stats: EnemyStats,
    pub ai_script: AiScriptId,
    pub drop_table: DropTableId,
    pub biomes: &'static [BiomeId],
}

impl Enemy {
    pub fn validate(&self) -> Result<(), String> {
        if self.symbol.is_empty()
            || self.symbol.bytes().any(|b| {
                !(b.is_ascii_uppercase() || b.is_ascii_digit() || b == b'_')
            })
        {
            return Err(format!(
                "enemy {} symbol is not uppercase C identifier text",
                self.id.raw()
            ));
        }
        if self.name.is_empty() || self.name.len() > 12 {
            return Err(format!("enemy {} name length out of range", self.id.raw()));
        }
        if self.stats.hp == 0 {
            return Err(format!("enemy {} hp is 0", self.id.raw()));
        }
        // SpriteRef is an unsigned byte, exactly matching the full 0..255
        // tile selector available to 8x8 Game Boy Color OBJ sprites.
        if self.palette.raw() >= 8 {
            return Err(format!("enemy {} OBJ palette is outside 0..7", self.id.raw()));
        }
        Ok(())
    }
}

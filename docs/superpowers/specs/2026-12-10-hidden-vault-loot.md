# Hidden-secret vaults keep their hoard until it is looted (#443)

Carmelo's ruling (2026-12-10): a vault counts as looted only once the player
has actually looted it. If the player opens the mouth and never enters, or
enters and leaves without taking anything, the hoard stays for later.

## Rule

- A hidden-secret vault is **looted** once any hoard piece is picked up.
  Hoard pieces carry `PICKUP_SECRET_TIMER_MARK`. The Road Echo and
  visit-persistent rewards are not hoard pieces.
- After that, every revisit to that vault in this dungeon is empty, and so
  is a Continue inside it. One coin is enough, so a vault can't be farmed by
  taking part of the hoard and coming back.
- If the hoard expires on the vault clock without a pickup, the vault is not
  looted. It restocks on the next visit.
- Amber cracked-wall vaults and Veil stalls are unchanged.

## Suspend ABI

`run_state.secret_vault_looted` is appended after `chart_flags`, so
`run_state_t` grows from 94 to 95 bytes. Its bits:

| bits | meaning |
|---|---|
| 0..3 | the vault in hidden-secret slot 0..3 was looted (this dungeon) |
| 4..5 | the slot of the hidden vault the hero is inside |
| 6 | the hero is inside a hidden-secret vault |

- `puzzle_arm_secret_vault()` sets bits 4..6 when the hero steps through this
  court's hidden mouth. Leaving the vault clears them, and procgen reads
  them, so a Continue generates the same hoard state.
- The pickup path sets the slot's looted bit.
- The whole byte is cleared wherever `dungeon_phase` is.
- The WRAM byte `secret_vault_spent` (#437) is gone. Net WRAM change: 0.

Older suspends (`PRE_VAULT_LOOT_RS_SIZE` = 94) still load.
`sram_load_run` sets looted = the opened-mouth bits
`(dungeon_phase & RUN_HIDDEN_SECRET_MASK) >> 3`, which is the pre-#443 rule,
so loading an older save can't restock a vault that was already emptied.

## Test

`scripts/test_hidden_secret_reentry.py` walks a real cairn court through:

1. Open the mouth, leave without entering, and come back. The vault still
   has its hoard.
2. Enter and leave empty-handed, then re-enter. The hoard is still there.
3. Power-cycle and Continue inside the unlooted vault. The hoard is still
   there.
4. Take one piece, so the slot is marked looted. A revisit is empty.
5. Power-cycle and Continue inside the looted vault. It is still empty.
6. Rewrite the save as a 94-byte record and Continue. The opened mouth loads
   as looted.

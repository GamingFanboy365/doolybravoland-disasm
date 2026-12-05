# Object types

What each object type does in each stage bank, read from the code. Routine
names refer to `annotations/labels.txt`, RAM names to `annotations/ram.txt`.
The per-slot arrays `obj_var_0701`-`obj_var_0778` have generic names because
each type uses them differently; the entries below say what they hold for
that type.

Stages use banks `[6,3,2,7,1,4,5,8]` (by stage number, see docs/stages.md). Screen numbers below are the
screen byte of the object-list records (compared with `screen_id`), with a
count when a type appears more than once on a screen. "HP" is the
`ObjTypeHitPoints` entry, "OAM" the stage bank's `$A000` entry (OAM bytes;
4 per sprite). Objects come from the object lists, except type `$3A`
(`ObjectDefeated`, fixed bank) and the two types made by a defeat: `$3F` in
bank 6 and `$3B` in bank 8.

Platform phase lengths are written as "until timer N": the handler bumps
`obj_phase_timer` first and moves on every frame before it equals N; on the
frame it equals N the phase advances (and usually nothing moves).

## Shared routines (fixed bank)

**Spawning (`SpawnStageObjects`, $E3C2-$E434).** The record takes the first
free slot. X is the record's X when `spawn_at_place` is set, else $E8 (enters
at the right), or $10 when `scrolled_this_frame` is 2. Y and type come from
the record. It clears `obj_anim_started`, `obj_vars_ready`, `obj_phase`,
`obj_phase_timer`, `obj_var_05CF`, `obj_target_y`, loads `obj_hp` from
`ObjTypeHitPoints`, frees the slot again if the OAM total no longer fits, and
runs `InitObjectVarsOnce`.

**`InitObjectVarsOnce` ($EE7A).** First time per slot (`obj_vars_ready` not
$20): zeroes `obj_var_0714`, `_071D`, `_0726`, `_072F`, `_0738`, `_0741`,
`_074A`, `_0753`, `obj_dir_x`, `obj_var_05CF`, `obj_target_y`. It does **not**
clear `obj_var_0701`, `obj_vel_y`, `obj_var_076F`, `obj_var_0778` or
`obj_anim_timer`; those keep whatever the slot's last user (or
`ResetObjectState`: 0, 0, 0, 12, 0) left.

**Per frame (`UpdateObjects` $E467, `ObjectHandlerDone` $E49D).** Only while
`event_state` is 0. For each used slot: `obj_start_x/y` saved,
`obj_carries_player` = 0, jump through the bank's handler table by type. The
handler ends with `jmp ObjectHandlerDone`, which runs:
- `ShiftObjectWithScroll`: when the screen scrolled this frame, obj_x -2 (and
  player_x -2 while `obj_carries_player` is set).
- `CheckPlayerObjectHit`: touching the player sets `player_hurt`; types
  $38-$40 (platforms) and $46+ are skipped; $41-$45 are collected instead
  (`CollectItem`, then `RemoveObject`). Hidden sprites (`hide_sprite_once`)
  do not matter here: the test uses only obj_x/obj_y and the animation size.
- `RemoveObjectIfOffscreen`: removed when X < $08 or >= $F0, or Y < $08 or
  >= $D8.
- `CheckProjectileHits` / `ProjectileHitsObject`: types $38 and up cannot be
  hit. A hit takes one `obj_hp`; at 0 `RemoveObject` with
  `proj_hit_result` 1 -> `ObjectDefeated`.

**Defeat (`ObjectDefeated` $DB84 -> `MakeObjectType3A`).** The slot becomes
type $3A (sound effect 3). `DefeatedObjHandler` ($C47F) plays animation $38;
when its timer is back at 1 it hides the sprite once and sets
`obj_var_071D`, and `RemoveObjectIfOffscreen` then frees the slot. Type $3A
is >= $38, so it neither hurts nor can be hit.

**`SetObjectAnim` ($EDE8).** Sets `obj_anim` and the OAM offset; the first
time for a slot (`obj_anim_started` 0) loads `obj_anim_timer` from the
animation header.

**`SetObjectXD4Once` ($ED10).** First time (`obj_var_0741` not $20): sets
`obj_var_0741` = $20 and obj_x = $D4, whatever X the spawn gave.

**`ObjWalkFallTurn` ($C5D8).** Calls `SetObjectXD4Once`. If nothing solid is
below (`obj_test_edge` $FF): with `obj_var_071D` = 3 it does not fall but
reverses `obj_var_072F` and walks (so it turns back at ledges); otherwise it
falls `obj_var_0738` px (the count grows by 1 a frame, capped at 6; the first
falling frame has 0, whose 256-step loop leaves Y unchanged). On the ground:
Y snapped to a multiple of 8, `obj_var_0738` = 0, left and right edges tested
($10, 1); a solid tile on either reverses `obj_var_072F`. Then 2 px left
(`obj_var_072F` 0, drawn H-flipped) or right (drawn plain).
Arrays: `obj_var_0741` (XD4 flag), `obj_var_071D` (mode), `obj_var_0738`
(fall speed), `obj_var_072F` (direction).

**`ObjJumpWalkThrow` ($C696, with `ObjJumpRise` $C65A, `ObjMoveX` $C677,
`ObjThrowStep` $C7B4).** First call: `obj_var_05CF` = 3, `obj_var_074A` =
`jumper_throw_steps`. When `obj_var_071D` is not $33 (start, and after each
wall turn): `obj_var_071D` = $33, `obj_var_074A` = 0, `obj_var_0741` = 1,
`obj_var_0778` = `obj_var_076F` = $0B; with `obj_var_0701` 0 it skips the
throw check this frame. Then, while `obj_var_074A` differs from
`jumper_throw_steps`, it only runs `ObjThrowStep` (frame from
`ThrowStepFrames`, step +1; at step 6, once via `obj_var_0714` = $2C, aux
type 7 if facing right else 3 at X, Y+8 with `jumper_aux_anim`). Otherwise:
`obj_var_0726` +1; at $30 it is cleared with `obj_var_0753` (start a hop).
Rising (`obj_var_0753` 0): `obj_move_speed` 2, `obj_dir_x` from the facing,
Y -= `obj_var_076F` (11, 10 .. 1 px), 2 px sideways; when `obj_var_076F`
reaches 0 it is reloaded and `obj_var_0753` = 1. Falling: Y +=
`obj_var_072F` (+1 a frame, max 6), 2 px sideways, `obj_var_0726` held. In
the air `obj_anim_timer` = `jumper_air_frame`. Landing: Y snapped,
`obj_var_072F` 0, edge tests as above; a wall reverses `obj_var_0738`,
counts `obj_var_0741` down (from 1, so every time) and clears `_071D`,
`_0726`, `_0753`, `_074A`, `_0714`, so the next frame re-initialises and hops
at once. On the ground it walks 2 px. Drawn H-flipped when `obj_var_0738` is 0.
Note: with `jumper_throw_steps` 0 the throw check is equal from the start
($C6D1), so `ObjThrowStep` never runs.
Arrays: `obj_var_05CF` (3 after first call), `obj_var_071D` ($33 = set up),
`obj_var_074A` (throw step), `obj_var_0714` ($2C = thrown), `obj_var_0741`
(wall-turn countdown, 1), `obj_var_076F`/`obj_var_0778` (rise step /
reload $0B), `obj_var_0701` (nonzero = throw steps first), `obj_var_0726`
(hop timer), `obj_var_0753` (0 rising, 1 falling/landed), `obj_var_072F`
(fall speed), `obj_dir_x` (ObjMoveX direction), `obj_var_0738` (facing,
0 = left), `obj_anim_timer` (air frame).

**`MoveObjectTowardTarget` ($ED79).** Per axis the speed (`obj_var_0701` X,
`obj_vel_y` Y, signed) goes +1 toward the target (`obj_var_05CF`,
`obj_target_y`) else -1, clamped to `move_min/max_dx/dy`, then added to the
position. The speeds are not reset at spawn.

**Platforms (types $38-$40).** `FindPlatformUnderPlayer` ($E168, from
`CanMoveDown`) finds a platform whose top is at player_y+$20 under the
player: `platform_under_player` = its type, its `obj_hp` = $77 (type $3E:
`obj_phase` = 1 instead); other platforms get `obj_hp` 0. The player can
stand on them. Platform handlers in these banks use `CheckPlayerOnPlatform`
(`obj_carries_player` = 1 while `obj_hp` is $77, so the player scrolls with
it) and `CarryPlayerLeft/Right` (while `obj_hp` is $77 and the player is not
jumping, and in banks 1 and 2 not dying: `WalkLeft`/`WalkRight`); vertical
moves change player_y directly. A "screen move" sets `screen_id` and redraws
with `DrawStageStart`, keeping the platform (`SaveObjTypeAndPos` /
`RestoreObjTypeAndPos`); banks 2-4 also run `ClearOamAndObjects` first, which
empties every other object slot, bank 1 does not.
`ShuttlePlatformX` (type $38): `obj_phase` counts 16 frames of 2 px left,
then `obj_phase_timer` 16 frames of 2 px right, reloaded with $10 when both
are 0; carries the player.

**Aux objects** spawned by these types (fixed-bank handlers, draw then move
each frame, freed outside X $10-$EF / Y $10-$CF): 1 up 3, 2 up-left 2,
3 left 3, 4 down-left 2, 5 down 3, 6 down-right 2, 7 right 3, 8 up-right 2,
9 left 3 (not flipped); $0A is bank 2's `AuxHandler0A_2`. `aux_anim` is one
byte for all aux slots: `SetupAuxSprite` ($F0AF) draws every aux object with
whatever `aux_anim` holds at the time.

**Items ($41-$45, `ItemHandler41`-`45` $C448-$C45C).** `DrawItemObject` with
animation $5D + (type - $41): animate and draw, no movement (only the scroll
shift). Touching it: `CollectItem` ($E1DF) ends a running freeze/invincibility,
then $41 health +1 (max 5), $42 lives +1 (max 6), $43 defeats every object of
type below $38 except $3A (each becomes $3A), $44 freeze, $45 invincibility;
the item is removed.

Aux object types (fixed-bank handlers, `AuxObjectHandlers`): 1 up 3 px,
2 up-left, 3 left 3 px, 4 down-left, 5 down 3 px, 6 down-right, 7 right
3 px, 8 up-right, 9 left (diagonals 2 px on each axis).

## Bank 1 (stage 4)

### Bank 1, type $01: Obj01Handler1 / Obj01Update1
- Screens 7, 8 (both at Y $20).
- HP 2, OAM 80. Animation 1.
- Placed at X $D4 the first time (`SetObjectXD4Once`). Moves left 2 px a frame
  (`Obj01MoveLeft1` sets direction 1, `PassPlayerDropAux1` $B248). Once
  obj_x < player_x+16 it drops, once, aux types 4, 5 and 6 (down-left,
  down, down-right; `aux_anim` 2) from its position (`DropAuxObjects1`
  $B296). Removed when it leaves the screen. (The table also sends type 0
  here.)
- `obj_var_0741`: $20 after the X $D4 placement. `obj_var_071D`: 1 = moving
  left (the right-moving branch is only reached by unreached code at $B22E).
  `obj_var_0714`: $10 once the aux objects were dropped.

### Bank 1, type $02: Obj02Handler1 / Obj02Update1
- Screens 1 (x2), 3, 5, $B (x3), $C, $D.
- HP 1, OAM 36. Animation 3, drawn unflipped.
- On its first frame it fires aux type 3 (left 3 px a frame, `aux_anim` $5B)
  from its position. Every frame `WaveMoveObject1` ($B1BB): 2 px left and Y +
  the next `WaveOffsets` step, which goes back to step 0 after
  `obj_var_0778` steps (12; the 12 offsets add up to 0, so it bobs around
  its spawn height).
- `obj_var_0726`: $10 once the aux object was fired. `obj_dir_x`: 1 (left).
  `obj_var_076F`: wave step. `obj_var_0778`: wave length (12 from
  `ResetObjectState`, not set here). `obj_var_0753`: cleared at each wave
  wrap (unused by this type).

### Bank 1, type $03: Obj03Handler1 / Obj03Update1
- Screen $D.
- HP 20, OAM 64. Animation 4.
- Placed at X $D4 the first time. Runs a 192-frame cycle on `obj_var_071D`
  ($B2C2): 64 frames homing on X $D0 / Y player_y (player_y-$28 while
  projectile slot 0 is active), speed limits +-2 (`Obj03HomeRight1`); 32
  frames running left 6 px a frame while X >= $20 with a fixed frame
  (`Obj03RunLeft1`); 64 frames homing on X $20 / Y player_y (+$20 while
  projectile slot 0 is active) (`Obj03HomeLeft1`); 32 frames running right
  6 px a frame while X < $D0 (`Obj03RunRight1`). Fires nothing.
- `obj_var_0741`: $20 after placement. `obj_var_071D`: cycle counter
  (0-$BF). `obj_var_0726`: draw direction (1 = drawn H-flipped, $FF = plain).
  `obj_var_05CF` / `obj_target_y`: homing target. `obj_var_0701` /
  `obj_vel_y`: homing speeds. `obj_anim_timer`: forced to 4 while running.

### Bank 1, type $2E: Obj2EHandler1 / Obj2EUpdate1
- Screens 2, 9, $C (x2).
- HP 1, OAM 36. Animation 3, drawn H-flipped.
- The mirror of type $02: on its first frame obj_x is set to $25 (it appears
  on the left whatever its spawn X), and it fires aux type 7 (right 3 px a
  frame, `aux_anim` $5B). Then `WaveMoveObject1` moving right 2 px a frame.
- `obj_var_071D`: $10 once X was set. `obj_var_0726`: $10 once the aux object
  was fired. `obj_dir_x`: $FF (right). `obj_var_076F` / `obj_var_0778` /
  `obj_var_0753`: as type $02.

### Bank 1, type $3B: RidePlatform3B_1
- Screen 2.
- HP 2 (not used), OAM 12. Animation $62.
- Drawn only, until the player stands on it (`platform_under_player` $3B);
  the script only advances on frames the player is on it. Phases
  (`obj_phase`): 0 right 2 until timer $74; 1 up 2 with the player until $18,
  then platform and player to X $68, platform Y $D0 / player Y $B0, screen 4;
  2 up 2 until $24; 3 right 2 until $30; 4 down-right 2 until $20, then X
  $50, Y $30 / $10, screen 6; 5 down-right 2 until $48; then removed
  (`RemovePlatform1`: obj_x $F8, `RemoveObject`).
- `obj_phase`: script phase. `obj_phase_timer`: frames in the phase.
  `obj_hp`: $77 while stood on.

### Bank 1, type $3C: RidePlatform3C_1
- Screen 7.
- HP 2, OAM 12. Animation $62.
- Ridden script as $3B: 0 up-right 2 until $40, then X $C8, Y $D0 / $B0,
  screen 8; 1 up 2 until $50; 2 up-left 2 until $08, then X $D0, Y $D0 / $B0,
  screen 9; 3 up-left 2 until $4C; 4 left 2 until $18; 5 down 4 until $26,
  then X $4C, Y $30 / $10, screen 5; 6 down 4 until $2A, then X $58,
  Y $30 / $10, screen 6; 7 down 4 until $0B; 8 down-right 2 until $0A;
  9 right 2 until $50; 10 right 2 until $C8; 11 down-right 2 until $28;
  then removed.
- `obj_phase`, `obj_phase_timer`, `obj_hp` as $3B.

### Bank 1, type $3D: RidePlatform3D_1
- Screen $E.
- HP 2, OAM 12. Animation $62.
- Ridden script: 0 right 2 until $20; 1 down-right 2 until $34; then removed.
  No screen move.
- `obj_phase`, `obj_phase_timer`, `obj_hp` as $3B.

### Bank 1, type $41: ItemHandler41
- Screen 7. HP 2 (unused), OAM 4. Animation $5D. Health item (see Items).

### Bank 1, type $42: ItemHandler42
- Screen $D. HP 2, OAM 4. Animation $5E. Extra life item.

## Bank 2 (stage 2)

### Bank 2, type $04: Obj04Handler2 / Obj04Update2
- Screens 3, $D.
- HP 255, OAM 60. Animation 6.
- Moves left 2 px a frame and is removed at the left edge. The code has a
  second branch ($A88E, stop and draw hidden) taken only when
  `obj_var_0741` is already $30; nothing sets it to $30 before that branch
  and the spawn clears it, so in practice the type never stops or hides.
- `obj_var_0741`: tested for $30 (stays 0).

### Bank 2, type $05: Obj05Handler2 / Obj05Update2
- Screens 2 (x2), 3 (x3), 4 (x2), 5 (x2), 6 (x2), 7 (x2), 8 (x3), $A, $C.
- HP 1, OAM 24. Animation 5.
- 96-frame cycle on `obj_var_071D` ($A8A9): counts 1-$0F run
  `HomeVertically2` (X speed limit 0, Y +-1, toward `obj_target_y`), $10-$5F
  run `ChasePlayer2` (X +2 when player_x >= obj_x else -1; Y 2 px toward
  player_y+16), $60 resets the count with no move. The vertical target is
  set only on the very first frame ($A904, `obj_var_0726` = $30 after it),
  from `obj_var_0738`, which is still 0 then; so the vertical phase always
  heads for Y 0, rising about 1 px a frame.
- `obj_var_071D`: cycle count. `obj_var_0738`: player_y+16 (written by
  `ChasePlayer2`). `obj_var_0726`: $30 once the target was set.
  `obj_var_05CF` / `obj_target_y`: target (spawn X, 0). `obj_var_0701` /
  `obj_vel_y`: speeds.

### Bank 2, type $06: Obj06Handler2 / Obj06Update2
- Screens 9, $B.
- HP 1, OAM 48. Animation 8, drawn H-flipped.
- Placed at X $D4 the first time. Every 32 frames (`obj_var_072F` wraps at
  $20, first shot on its first frame) it takes its current position as its
  target, stores player_y in `aux_target_y` and fires aux type $0A
  (`aux_anim` 7), which moves left while steering toward that Y
  (`AuxHandler0A_2`). In between it moves toward the target with speed
  limits +-4 (`MoveObjectTowardTarget`); the target X follows the scroll
  (-2 / +2 when `scrolled_this_frame` is 1 / 2).
- `obj_var_0741`: $20 after placement. `obj_var_072F`: 32-frame timer.
  `obj_var_0726`: $10 once this period's shot was fired. `obj_var_05CF` /
  `obj_target_y`: position at the last shot. `obj_var_0701` / `obj_vel_y`:
  speeds.

### Bank 2, type $38: ShuttlePlatformX2
- Screen $E. HP 2, OAM 16. Animation $58.
- `ShuttlePlatformX` (shared section): 16 frames left, 16 right, carrying
  the player.
- `obj_phase` / `obj_phase_timer`: left and right counts. `obj_hp`: $77 while
  stood on.

### Bank 2, type $39: RidePlatform39_2
- Screen $A. HP 2, OAM 16. Animation $62.
- Ridden script: 0 down-right 2 until $14, then X $68, Y $30 / $10, screen
  $0B; 1 down-right 2 until $18; then removed. Unlike the other ride
  platforms it does not call `CheckPlayerOnPlatform2`, so
  `obj_carries_player` stays 0 for it.
- `obj_phase`, `obj_phase_timer`, `obj_hp`.

### Bank 2, type $3B: RidePlatform3B_2
- Screen 1. HP 2, OAM 12. Animation $62.
- Ridden script: 0 right 2 until $0C; 1 up-right 2 until $38; 2 right 2 until
  $80; 3 down 4 until $1D; 4 and 5 right 2 until $67 each; 6 right 2 until
  $1E; 7 down 4 until $08, then player X $48 Y $20, platform X $48 Y $40,
  screen 5; 8 down 4 until $58, then obj_y $F8 and `RemoveObject`.
- `obj_phase`, `obj_phase_timer`, `obj_hp`.

### Bank 2, type $3C: RidePlatform3C_2
- Screen 5. HP 2, OAM 12. Animation $62.
- Ridden script: 0 right 2 until $7C; 1 up 2 until $42, then X $6E, Y $D0 /
  $B0, screen 7; 2 up 2 until $34; 3 right 2 until $5A; 4 down-right 2 until
  $34, then X $6A, Y $20 / $00, screen 9; 5 down-right 2 until $1C; then
  removed (`RemovePlatform2`).
- `obj_phase`, `obj_phase_timer`, `obj_hp`.

### Bank 2, type $3D: RidePlatform3D_2
- Screen 9. HP 2, OAM 12. Animation $62.
- Ridden script: 0 down-left 2 until $10, then X $98, Y $20 / $00, screen $0A;
  1 down-left 2 until $20; then removed.
- `obj_phase`, `obj_phase_timer`, `obj_hp`.

### Bank 2, type $3E: FallingPlatform2
- Screen $E (x4). HP 2, OAM 16. Animation $58.
- Still until the player stands on it (`FindPlatformUnderPlayer` sets
  `obj_phase` 1); from then on it moves down 2 px a frame, ridden or not,
  until it is removed below Y $D8.
- `obj_phase`: 1 = falling.

### Bank 2, type $3F: RidePlatform3F_2
- Screen $B. HP 2, OAM 12. Animation $62.
- Ridden script: 0 down-left 2 until $08, then X $78, Y $40 / $20, screen $0C;
  1 down-left 2 until $10; then removed.
- `obj_phase`, `obj_phase_timer`, `obj_hp`.

### Bank 2, type $40: RidePlatform40_2
- Screen $C. HP 2, OAM 12. Animation $62.
- While ridden, right 2 px a frame (carrying the player) until timer $F0;
  then phase 1, where it only stays and is drawn.
- `obj_phase`, `obj_phase_timer`, `obj_hp`.

### Bank 2, type $41: ItemHandler41
- Screen 3. HP 2, OAM 4. Animation $5D. Health item.

### Bank 2, type $42: ItemHandler42
- Screen 8. HP 2, OAM 4. Animation $5E. Extra life item.

## Bank 3 (stage 1)

### Bank 3, type $07: Obj07Handler3 / Obj07Update3
- Screens 1 (x5), 2 (x4), 3, 4 (x3), 5, 6 (x2), 7, 8 (x2), 9 (x3), $B (x2),
  $C (x2), $D (x2). Most records have Y $20, two have Y $90.
- HP 255, OAM 16. Animation $0E.
- `ObjWalkFallTurn` written out with other numbers ($A519): no X $D4 placement,
  falls 2 x `obj_var_0738` px a frame (speed grows to 6), and walks 4 px a
  frame on the ground (left and H-flipped while `obj_var_072F` is 0), turning
  when the left or right edge hits a solid tile. Removed off screen.
- `obj_var_0738`: fall speed. `obj_var_072F`: direction (0 left, $FF right).

### Bank 3, type $08: Obj08Handler3 / Obj08Update3
- Screens 3, 4 (x2), 5 (x2), 7 (x3), $A, $B, $C (Y $10 or $16).
- HP 255, OAM 48. Animation $0D.
- Hangs at its spawn point until obj_x < player_x+$20 ($A5C1); then falls
  with a speed of +1 a frame up to 6 px (`Obj08Fall3`), with no ground
  test, and is removed once Y >= $D8.
- `obj_var_0753`: 4 = falling. `obj_var_0714`: fall speed.

### Bank 3, type $09: Obj09Handler3 / Obj09Update3
- Screens 3, 6 (x2), 7, $C.
- HP 3, OAM 48. Animation $11.
- `MoveObjectTowardTarget` with speed limits +-3 toward (X $30, Y $B0) for
  frame counts 1-$3F, (30,30) up to $7F, (D0,B0) up to $BF; from $C0 it sets
  `obj_var_071D` = $30 and heads for (00,B0) for good, leaving at the left.
- `obj_var_0714`: frame count. `obj_var_071D`: $30 = leaving.
  `obj_var_05CF` / `obj_target_y`: target. `obj_var_0701` / `obj_vel_y`:
  speeds.

### Bank 3, type $0A: Obj0AHandler3 / Obj0AUpdate3
- Screens 1, 2, 7, $B.
- HP 3, OAM 64. Animation $0B, always drawn unflipped (`obj_var_0738` = 1).
- Walks left 2 px a frame while obj_x >= player_x+$70. When closer, it runs
  an 18-step sequence on `obj_var_0726` (frame timer from `Obj0AAnimTimers3`):
  steps 1-8 lunge left 8, 7 .. 1 px; at step 9 it fires aux type 9 once
  (left 3 px a frame, `aux_anim` $0C); steps 10-17 stand still; at 18 it sets
  `obj_var_071D` = 1 and from then on only walks left 2 px a frame.
- `obj_var_0738`: 1 (draw plain). `obj_var_0726`: sequence step.
  `obj_var_071D`: 1 = sequence done. `obj_var_0714`: $0C = aux fired.
  `obj_anim_timer`: set from the table during the sequence.

### Bank 3, type $38: ShuttlePlatformX3
- Screens 2, 3 (x3), 4 (x3), $C. HP 2, OAM 16. Animation $58.
- `ShuttlePlatformX` (16 left, 16 right). The carry is inline and only checks
  `jumping`, not `player_dying` ($A39F, $A3BE).
- `obj_phase` / `obj_phase_timer`: left and right counts. `obj_hp`: $77 while
  stood on.

### Bank 3, type $3B: RidePlatform3B_3
- Screen 7. HP 2, OAM 16. Animation $58.
- Only while ridden: it and the player move down 2 px a frame. At Y >= $D0 in
  phase 0: player Y $30, platform Y $50, screen 8, phase 1 (other objects
  cleared). At Y >= $D0 in phase 1: player Y $30, platform removed (Y $F8),
  screen 9 drawn.
- `obj_phase`: 0 / 1.

### Bank 3, type $3C: RidePlatform3C_3
- Screen 9. HP 2, OAM 16. Animation $58.
- Only while ridden: it and the player move up 2 px a frame. At Y < $31:
  player Y $B0, platform Y $D0 and screen $0A (phase 0), then the same with
  screen $0B (phase 1); in phase 2 it is removed once Y < $80.
- `obj_phase`: 0-2.

### Bank 3, type $41: ItemHandler41
- Screens 3, 7, 9, $A. HP 2, OAM 4. Animation $5D. Health item.

### Bank 3, type $42: ItemHandler42
- Screen 9. HP 2, OAM 4. Animation $5E. Extra life item.

## Bank 4 (stage 5)

### Bank 4, type $0B: Obj0BHandler4 / Obj0BUpdate4
- Screens 4 (x2), 6 (x2), 9 (x2), $D (x2).
- HP 3, OAM 36. Animation $12.
- `ObjJumpWalkThrow` with `obj_var_0701` 1, `jumper_throw_steps` 0,
  `jumper_air_frame` 1, `jumper_aux_anim` $13. Hops every $30 frames, walks
  2 px, turns at walls. With 0 throw steps `ObjThrowStep` never runs, so it
  never throws (the `jumper_aux_anim` store has no effect).
- Arrays: those of `ObjJumpWalkThrow`; `obj_var_0701` = 1.

### Bank 4, type $0C: Obj0CHandler4 / Obj0CUpdate4
- Screens 0 (x2), 1 (x4), 3 (x3), 4 (x4), 6 (x4), 7, $A (x5), $B (x3),
  $C (x8).
- HP 1, OAM 16. Animation $13.
- `ObjJumpWalkThrow` with `obj_var_0701` 0, `jumper_throw_steps` 0,
  `jumper_air_frame` $0A: the same hopping walker as $0B with a different
  animation and air frame, also never throwing. No X $D4 placement.
- Arrays: those of `ObjJumpWalkThrow`; `obj_var_0701` = 0.

### Bank 4, type $0D: Obj0DHandler4 / Obj0DUpdate4
- Screens 1, 2, 3 (x3), 4 (x2), $B (x2).
- HP 3, OAM 16. Animation $13.
- `ObjWalkFallTurn` with `obj_var_071D` 3: placed at X $D4, walks 2 px a
  frame, turns at walls and, instead of falling, at ledges.
- `obj_var_0741` ($20), `obj_var_071D` (3), `obj_var_0738`, `obj_var_072F`.

### Bank 4, type $0E: Obj0EHandler4 / Obj0EUpdate4
- Screens 7 (x3), $C.
- HP 1, OAM 16. Animation $13.
- `ObjWalkFallTurn` with `obj_var_071D` 0: placed at X $D4, walks 2 px a
  frame, turns at walls and falls off ledges.
- `obj_var_0741` ($20), `obj_var_071D` (0), `obj_var_0738` (fall speed),
  `obj_var_072F` (direction).

### Bank 4, type $2A: Obj2AHandler4 / Obj2AUpdate4
- Screens 4 (x2), 5, 6 (x2), 8, $A, $C (x2) (Y $B0 or $C0).
- HP 2, OAM 16. Animation $14.
- First frame: X and centre X = $F0, centre Y = its Y, circle step 0. Every
  frame the centre moves left 2 px and the object is put on a radius-16
  circle around it (`CircleAroundCentre4`, 36 steps per turn). Once, when
  obj_x < player_x+8, it fires aux types 1, 2 and 8 (up, up-left, up-right;
  `aux_anim` $15).
- `obj_var_071D`: $20 = set up. `obj_var_0701`: circle step (0-35).
  `obj_var_05CF` / `obj_target_y`: circle centre. `obj_var_0726`:
  player_x+8 (temporary). `obj_var_072F`: $33 = aux fired.

### Bank 4, type $2B: Obj2BHandler4 / Obj2BUpdate4
- Screens 2 (x2), 4, 6 (x2), $A (x2).
- HP 255, OAM 16. Animation $17.
- Moves left with a speed that grows by 1 a frame up to 4 px; removed at the
  left edge.
- `obj_var_071D`: speed.

### Bank 4, type $2D: Obj2DHandler4 / Obj2DUpdate4
- Screens 2, 7, $B.
- HP 4, OAM 48. Animation $16.
- Does not move (only the scroll shift) and fires nothing. Drawn hidden until
  obj_x < player_x+$26; then shown for 6 frames, hidden for one, and from
  then on its frame timer follows the 12-entry `Obj2DAnimTimers4` loop.
  While hidden it still hurts on contact and can be hit (the checks do not
  look at `hide_sprite_once`).
- `obj_var_0726`: $30 = revealed. `obj_var_072F`: shown-frame count (to 6).
  `obj_var_0738`: 3 = in the loop. `obj_var_0741`: loop index (0-11).
  `obj_anim_timer`: set from the table in the loop.

### Bank 4, type $3B: RidePlatform3B_4
- Screen 7. HP 2, OAM 16. Animation $58.
- As `RidePlatform3B_3` (down 2 with the player while ridden): first at
  Y >= $D0 player and platform to X $A8, player Y $20, platform Y $40,
  screen 8; second time player at X $70 Y $20, platform removed, screen 9.
- `obj_phase`: 0 / 1.

### Bank 4, type $3E: FallingPlatform4
- Screens 5 (x4), 9. HP 2, OAM 16. Animation $58.
- = `FallingPlatform2`: once stood on, moves down 2 px a frame until removed.
- `obj_phase`: 1 = falling.

### Bank 4, type $41: ItemHandler41
- Screens 2, 3, 8. HP 2, OAM 4. Animation $5D. Health item.

### Bank 4, type $42: ItemHandler42
- Screen 5. HP 2, OAM 4. Animation $5E. Extra life item.

### Bank 4, type $43: ItemHandler43
- Screen 9. HP 2, OAM 4. Animation $5F. Defeats every normal object on screen
  when collected.

## Bank 5 (stage 6)

Screens scroll 0-11 in order (`ScreenOrder5`); the event is on screen `$0B`.

### Bank 5, type $0F: Obj0FHandler5
- Screens 5 and `$0A` (two objects, Y `$B0`).
- Hit points 8. Animation `$1D`; aux objects get animation `$1C`.
- Starts at X `$D4` and keeps that X. It runs a cycle counted in
  `obj_var_0753` (`$A7D8`): rises 2 px a frame for `$40` frames (drawn
  H-flipped), then fires a 16-frame sweep (`FireAuxSweep5`, `$A7F7`), sinks
  2 px a frame for `$40` frames (drawn V-flipped), then fires a second sweep
  (`$A817`); one more frame resets the count (`$A81B`).
- A sweep has 14 steps, one per frame (`$A843`); every third call spawns an
  aux object at X+`$10`, Y+`$10`, so 4 or 5 per sweep. The last 2 frames of
  the 16 do nothing (step 14 returns without drawing). After rising the
  types go left, down-left, down, down-right, right (3-7,
  `SweepAuxTypes01_5`); after sinking left, up-left, up, up-right, right
  (3, 2, 1, 8, 7, `SweepAuxTypes10_5`). The frame shown comes from
  `SweepFrames5` (timer 7-`$0B`).
- `obj_var_0753`: cycle frame 0-`$9F`.
- `obj_var_072F`: sweep step 0-14 (reset to 0 while rising or sinking).
- `obj_var_0738`: counts calls 0-2 between spawns (not reset between sweeps, so the spawn steps shift).
- `obj_var_071D`: which sweep: 1 after rising, `$10` after sinking (also picks the flip in `DrawSweepFrame5`).
- `obj_var_0741`: `SetObjectXD4Once` flag.

### Bank 5, type $10: Obj10Handler5
- Screens 1, 2, 3 (five objects).
- Hit points 2. Animation `$19`.
- Starts at X `$D4`, then moves left 2 px a frame at a fixed Y (`$A9DD`).
- `obj_var_0741`: `SetObjectXD4Once` flag.

### Bank 5, type $11: Obj11Handler5
- Screen 4 (two objects).
- Hit points 2. Animation `$1A`; frame 9 while diving.
- Starts at X `$D4` (`SwoopAtPlayer5`). While more than `$20` px right of
  `player_x` it moves left 3 px a frame. Closer, while still right of the
  player, it moves up-left (Y at or below `player_y`) or down-left (above),
  so it closes in on the player's Y; once left of the player it moves left
  3 px a frame again.
- `obj_var_0741`: `SetObjectXD4Once` flag.

### Bank 5, type $12: Obj12Handler5
- Screens 7 and `$0A`, always in the same record group as types `$2F`, `$30`, `$31` (and a `$32`) at X `$20`.
- Hit points `$FF`. Animation `$1B`.
- The head of a four-part chain. On the first call (`InitTrail5`) it sets
  its X to `$30`, fills `saved_obj_x` 0-5 with `$30` and `saved_obj_y` 0-5
  with the Y of slots 0-5. Each frame it stores its own position into
  trail entry 0 (`SaveObjectPos`, `$A91A`) and then steers with
  `MoveObjectTowardTarget` (speed up to 4 on both axes) toward X `$FF`
  Y `$C0`; once X reaches `$D0` it latches a target of X 0 Y `$C0`
  (`$A938`) and heads off the left edge.
- `obj_var_072F`: `$10` once the trail is set up.
- `obj_var_0738`: set to 0 at set-up.
- `obj_var_0726`: `$30` once the target has switched to the left.
- `obj_var_05CF` / `obj_target_y`: target X / Y.
- `obj_var_0701` / `obj_vel_y`: X / Y speed (`MoveObjectTowardTarget`).
- Shared (not per slot): `saved_obj_x` / `saved_obj_y` entry 0 = head position.

### Bank 5, type $2F: Obj2FHandler5
- Screens 7 and `$0A` (with type `$12`).
- Hit points `$FF`. Animation `$1B`.
- A chain segment: each frame it subtracts 1 from trail entry 1 X
  (`saved_obj_x+1`) and takes that X and trail entry 1 Y as its position
  (`$A96B`). Type `$31` moves the trail along, so this segment shows the
  head's position from one frame earlier.
- No per-slot arrays; uses `saved_obj_x+1` / `saved_obj_y+1`.

### Bank 5, type $30: Obj30Handler5
- Screens 7 and `$0A` (with type `$12`).
- Hit points `$FF`. Animation `$1B`.
- As type `$2F` with trail entry 2 (`saved_obj_x+2` / `saved_obj_y+2`, `$A983`).
- No per-slot arrays.

### Bank 5, type $31: Obj31Handler5
- Screens 7 and `$0A` (with type `$12`).
- Hit points `$FF`. Animation `$1B`.
- First shifts the trail one entry along (`ShiftTrail5`, entries 0-2 to
  1-3, `$A99B`), then does as type `$2F` with trail entry 3. Because only
  this type shifts the trail, the chain only follows the head while a
  type `$31` is present.
- No per-slot arrays; uses `saved_obj_x` / `saved_obj_y` entries 0-3.

### Bank 5, type $32: Obj32Handler5
- Screens 1, 2, 3, 4, 5, 7, 8, 9, `$0A` (13 objects).
- Hit points 1. Animation `$1B`.
- `ObjWalkFallTurn` with `obj_var_071D` = 0 (`$A9B6`): starts at X `$D4`,
  falls until it lands, then walks 2 px a frame and turns at walls.
- `obj_var_071D`: 0 (does not turn while falling).
- Plus the arrays of `ObjWalkFallTurn` (`obj_var_072F` direction, `obj_var_0738` fall speed, `obj_var_0741`).

### Bank 5, type $33: Obj33Handler5
- Screens 1-9 and `$0B` (48 objects, the most common type in the bank; runs of five at X `$80`-`$88` on screen 7 and `$66`-`$6E` on screen 9).
- Hit points 1. Animation `$1B`.
- `ObjJumpWalkThrow` without throwing (`$A9C4`): `obj_var_0701` = 0,
  `jumper_throw_steps` = 0, air frame 1.
- `obj_var_0701`: 0. Plus the arrays of `ObjJumpWalkThrow`.

### Bank 5, type $41: ItemHandler41
- Screens 3, 7, 8.
- Hit points 2 (cannot be shot). Animation `$5D` (`DrawItemObject`).
- Stands still apart from scrolling. Touching it runs `CollectItem`
  (health +1, up to 5) and removes it (`$E2CF`).
- No per-slot arrays.

### Bank 5, type $42: ItemHandler42
- Screen 5.
- Hit points 2 (cannot be shot). Animation `$5E`.
- As `$41`; collecting gives a life (up to 6).

### Bank 5, type $44: ItemHandler44
- Screen 8.
- Hit points 2 (cannot be shot). Animation `$60`.
- As `$41`; collecting sets `freeze_active`.

### Bank 5, type $45: ItemHandler45
- Screen `$0A`.
- Hit points 2 (cannot be shot). Animation `$61`.
- As `$41`; collecting sets `invincible`.

---

## Bank 6 (stage 0)

Screens scroll 0, 1, 2, 5, 6, 7, 8, `$0A`, `$0B`, `$0C` (`ScreenOrder6`).
Screens 3, 4 and 9 are reached only by riding platforms; the event is on
screen `$0C`.

### Bank 6, type $13: Obj13Handler6
- Screens 1, 2, 4, 5, 6, `$0A`, `$0B` (14 objects).
- Hit points 3. Animation `$22`.
- `ObjJumpWalkThrow` without throwing (`$A556`): `obj_var_0701` = 0,
  `jumper_throw_steps` = 0, air frame `$0A`.
- `obj_var_0701`: 0. Plus the arrays of `ObjJumpWalkThrow`.

### Bank 6, type $14: Obj14Handler6
- Screens 0, 1, 2, 3, 5, 6, `$0A`, `$0B` (8 objects, all high: Y `$20`-`$50`, one at `$B0`).
- Hit points 2. Animation `$20`, drawn H-flipped; aux objects get animation `$21`.
- On its first call it jumps to X `$10` (`$A578`), then moves right 3 px a
  frame. `ObjDropAux6` drops an aux object of type 5 (down) at its position
  every 16 frames, skipping only the 7th.
- `obj_var_0714`: `$33` once X has been set.
- `obj_var_071D`: +2 a frame; a drop when its low 5 bits are 0.
- `obj_var_0726`: drops counted (none on count 7).

### Bank 6, type $15: Obj15Handler6
- Screen 3 (one object, Y `$20`).
- Hit points 2. Animation `$20`; aux animation `$21`.
- Moves left 2 px a frame from where it entered (`$A595`) and drops aux
  objects like type `$14` (`ObjDropAux6`).
- `obj_var_071D`, `obj_var_0726`: as type `$14`.

### Bank 6, type $16: Obj16Handler6
- Screen 8, X `$FE` (one object), with types `$35`, `$36`, `$37` in the same place.
- Hit points `$14`. Animation `$23`, drawn H-flipped; aux animation `$25`.
- On its first call it goes to X `$70` Y `$58` (`InitObj16_6`). It moves
  1 px a frame: for frames 0-`$7E` of a 256-frame count it goes back and
  forth in X between `$60` and `$7F` (`PatrolX6`, counting turns), for the
  rest back and forth in Y between `$50` and `$5F` (`PatrolY6`).
- Every frame it stores its position +`$10`/+`$14` in `saved_obj_x` /
  `saved_obj_y` (centre for types `$35`-`$37`) and in `aux_spawn_x/y`
  (`$A5DE`). After 4 X turns it fires for good: every 8 frames one aux
  object at that centre, the type going 2, 3, ... 8, 1 round all eight
  directions (`Obj16ShotTypes6`, `$A61E`).
- When defeated, `ObjectDefeated` clears every object, makes this slot
  type `$3A` and runs `Obj16Defeated6`, which puts a type `$3F` platform in
  slot 7 at X `$D8` Y `$A0`.
- `obj_var_0741`: `$10` once placed.
- `obj_var_0738`: direction (bit 7 set = left / up), shared by both patrols.
- `obj_var_0753`: X turns counted.
- `obj_var_072F`: frame count choosing the X or Y patrol (wraps at 256).
- `obj_var_0726`: `$11` once firing has started.
- `obj_var_071D`: +2 a frame; a shot when the low 4 bits are 0.
- `obj_var_074A`: index into `Obj16ShotTypes6` (0-7).

### Bank 6, type $35: Obj35Handler6
- Screen 8, X `$FE` (with type `$16`).
- Hit points `$FF`. Animation `$25`.
- Follows path `$0D` (`MoveOnPath6`, `$A6DF`): each frame its Y and X are
  the centre (`saved_obj_y` / `saved_obj_x`, set by type `$16`) plus the
  next of 48 offsets (`PathYOffsets0D` / `PathXOffsets0D`), so it goes
  round the centre in a loop reaching about `$5C` px out, one step a frame.
- `obj_var_074A`: `$11` once set up.
- `obj_var_076F`: path step 0-`$2F`.
- `obj_var_0778`: path length `$30`.

### Bank 6, type $36: Obj36Handler6
- Screen 8, X `$FE` (with type `$16`).
- Hit points `$FF`. Animation `$24`.
- `InitOrbit6` (X `$7F` Y `$70`, 8 steps), then path `$0F` each frame:
  X = centre - `$18`, Y = centre plus one of 8 offsets between -`$24` and
  -`$1C` (`OrbitYOffsets`). It stays just above and left of the type `$16`
  centre, bobbing a few pixels.
- `obj_var_071D`: `$10` once set up.
- `obj_var_076F`: path step 0-7. `obj_var_0778`: 8.

### Bank 6, type $37: Obj37Handler6
- Screen 8, X `$FE` (with type `$16`).
- Hit points `$FF`. Animation `$24`.
- As type `$36` with path `$11`: X = centre + 8 (`PathXOffsets11`), the same Y offsets.
- `obj_var_071D`, `obj_var_076F`, `obj_var_0778`: as type `$36`.

### Bank 6, type $38: ShuttlePlatformX6
- Screens 3, 7, 9 (seven objects).
- Platform (no player contact, cannot be shot; `obj_hp` is set to `$77`
  or 0 by `FindPlatformUnderPlayer`). Animation `$58`.
- Moves left 2 px a frame for 16 frames, then right 2 px a frame for 16,
  over and over (`$A455`). While the player stands on it
  (`obj_hp` `$77`) it sets `obj_carries_player` and walks the player
  along (`CarryPlayerLeft6` / `CarryPlayerRight6`, not while jumping).
- `obj_phase`: frames left to move left. `obj_phase_timer`: frames left to move right.

### Bank 6, type $3B: RidePlatform3B_6
- Screen 2.
- Platform. Animation `$58`.
- Only drawn until the player stands on it (`platform_under_player` =
  `$3B`). Then it rises 2 px a frame with the player; on ridden frame `$20`
  the player is put at X `$A8` Y `$90` and `PlatformToScreen6` switches to
  screen 3, clearing all objects, this one included (`$A2FF`).
- `obj_phase`: nonzero removes it (`$A2F6`). `obj_phase_timer`: ridden frames.

### Bank 6, type $3C: RidePlatform3C_6
- Screen 3.
- Platform. Animation `$58`.
- As `$3B`: after `$14` ridden frames the player goes to X `$A8` Y `$90` on screen 4.
- `obj_phase`, `obj_phase_timer`: as `$3B`.

### Bank 6, type $3D: RidePlatform3D_6
- Screen 4.
- Platform. Animation `$58`.
- As `$3B`: after 4 ridden frames the player goes to X `$48` Y `$A0` on screen 5.
- `obj_phase`, `obj_phase_timer`: as `$3B`.

### Bank 6, type $3E: FallingPlatform6
- Screens 7 and 9 (three objects).
- Platform. Animation `$58`.
- Stays still until stood on: `FindPlatformUnderPlayer` then sets its
  `obj_phase` to 1 and from then on it drops 2 px a frame (`$A437`), even
  after the player leaves, until the off-screen check removes it.
- `obj_phase`: 0 still, 1 falling.

### Bank 6, type $3F: RidePlatform3F_6
- Not in the list: made by `Obj16Defeated6` in slot 7 at X `$D8` Y `$A0` when type `$16` is defeated (screen 8).
- Platform. Animation `$58`.
- As `$3B`: after `$24` ridden frames the player goes to X `$A8` Y `$A0` on screen 9.
- `obj_phase`, `obj_phase_timer`: as `$3B` (both zeroed by `Obj16Defeated6`).

### Bank 6, type $40: RidePlatform40_6
- Screen 9.
- Platform. Animation `$58`.
- As `$3B`: after `$20` ridden frames the player goes to X `$48` Y `$80` on screen `$0A`.
- `obj_phase`, `obj_phase_timer`: as `$3B`.

### Bank 6, type $42: ItemHandler42
- Screen 9.
- Hit points 2 (cannot be shot). Animation `$5E`. A life when touched (see bank 5).

---

## Bank 7 (stage 3)

Screens scroll 6-`$0B` (`ScreenOrder7`). The stage starts on screen 0;
screens 0-5 are reached by riding the `$3B` and `$3C` platforms. The event
is on screen `$0B`.

### Bank 7, type $17: Obj17Handler7
- Screens 7 and 8 (two objects, Y `$30`).
- Hit points 6. Animation `$26`.
- `ObjWalkFallTurnFast7` (`$A70D`): falls with a speed that grows to 6 px a
  frame while nothing solid is below (the first falling frame adds 256,
  i.e. does not move, because the loop count starts at 0), snaps Y to a
  multiple of 8 on landing, then walks 3 px a frame and reverses whenever
  its left or right edge touches a solid tile. Drawn H-flipped when moving
  right. It does not move to X `$D4` first.
- `obj_var_072F`: direction (0 = left, `$FF` after a turn = right).
- `obj_var_0738`: fall speed 0-6.
- `obj_var_071D`: read only; 3 would turn it in the air, this type leaves it 0.

### Bank 7, type $18: Obj18Handler7
- Screens 0, 2, 3, 4, 5 (13 objects; six on screen 0).
- Hit points 2. Animation `$29`.
- Animates in place and never moves by itself (`$A711`); it only shifts with the scroll.
- No per-slot arrays.

### Bank 7, type $19: Obj19Handler7
- Screens 6, 7, 8, 9 (eight objects).
- Hit points 2. Animation `$2A`.
- Moves left 2 px a frame at a fixed Y (`ObjMoveLeftAnim7`, `$A6FB`).
- No per-slot arrays.

### Bank 7, type $1A: Obj1AHandler7
- Screens 1, 2, 4, 5, 7, 8, `$0A` (ten objects).
- Hit points 2. Animation `$27`.
- `ObjWalkFallTurnFast7`, as type `$17`.
- `obj_var_072F`, `obj_var_0738`, `obj_var_071D`: as type `$17`.

### Bank 7, type $1B: Obj1BHandler7
- Screen `$0A`, X `$F2` (one object).
- Hit points `$0A`. Animation `$28`, drawn H-flipped; aux animation `$2B`.
- A repeating cycle counted in `obj_var_0714` (`$A731`): for about `$4E`
  frames it homes on X `$7F` Y `$30` (speed up to 2). Then for 25 frames
  (the count goes up 2 a frame while diving, `$A770`) it dives
  (`Obj1BDiveStep7`) toward the `player_x` taken when the dive starts and
  Y `$A0` (speed up to 4), with a 7-frame frame cycle
  (`Obj1BDiveFrames7`). At dive step 5, once per dive, it spawns four aux
  objects of type 5 (down): at X-8 Y, X-8 Y+8, X+`$18` Y+8, X+`$18`
  Y+`$10` (`$A792`).
- `obj_var_0714`: cycle count (below `$50` homing, `$50`-`$80` diving, then back to 0).
- `obj_var_071D`: dive frame step 0-6.
- `obj_var_0738`: `$10` once this dive has fired (cleared while homing).
- `obj_var_072F`: `$22` once this dive's target X is taken (cleared while homing).
- `obj_var_05CF` / `obj_target_y`: target X / Y.
- `obj_var_0701` / `obj_vel_y`: X / Y speed (`MoveObjectTowardTarget`).

### Bank 7, type $3B: RidePlatform3B_7
- Screen 0 (X `$84` Y `$BA`).
- Platform. Animation `$62`.
- Not stood on: drawn, but removed if `screen_id` is 1. Stood on: rises
  2 px a frame with the player for `$48` frames, then (`$A369`) the
  platform goes to X `$4C` Y `$D0`, the player to X `$4C` Y `$B0`, and
  `PlatformToScreen7` redraws screen 1 keeping this object. It rises `$18`
  more frames and is removed (`$A3B2`). Sets `obj_carries_player` while
  stood on (`CheckPlayerOnPlatform7`).
- `obj_phase`: 0 before the screen change, 1 after.
- `obj_phase_timer`: ridden frames in the phase.

### Bank 7, type $3C: RidePlatform3C_7
- Screen 1 (X `$74` Y `$5A`).
- Platform. Animation `$62`.
- Only drawn until stood on. Ridden, it runs ten phases (`$A3C8`-`$A543`),
  each counted in `obj_phase_timer`: rise `$10` frames, then to screen 2
  (X `$5C`); rise to `$58`, screen 3 (X `$3C`); rise to `$58`, screen 4
  (X `$44`); rise `$20`; carry the player right 2 px a frame for `$28`;
  rise to `$38`, screen 5 (X `$94`); rise `$20`; carry left for `$20`;
  rise to `$38`, screen 6 (X `$4C`); rise `$18`, then removed. Rising
  moves the player 2 px up too; at each screen change the platform is put
  at Y `$D0` and the player at Y `$B0` with the same X.
- `obj_phase`: phase 0-9. `obj_phase_timer`: frames in the phase.

### Bank 7, type $42: ItemHandler42
- Screen 5.
- Hit points 2 (cannot be shot). Animation `$5E`. A life when touched (see bank 5).

---

## Bank 8 (stage 7)

Screens scroll 0-`$0B` (`ScreenOrder8`). Screens `$0C`, `$0E` and the event
screen `$0D` are reached by riding sinking platforms.

### Bank 8, type $1C: Obj1CHandler8
- Screens 3, 4, 6, `$0C` (six objects).
- Hit points 4. Animation `$2F`; aux animation `$30`.
- Stays where it is and faces the player (drawn H-flipped when the player
  is to its left). A 29-frame cycle: `$16` frames of normal animation, then
  6 frames held at timer `$0A`, the first of which spawns one aux object
  at its X, Y+8: type 3 (left) when the player is to its left, else 7
  (right) (`$A86E`); then one frame that only restarts the count.
- `obj_var_072F`: 1 = player to the left, 2 = to the right.
- `obj_var_0714`: frame count to `$16`.
- `obj_var_0726`: firing frames 0-6.
- `obj_var_071D`: `$33` once this volley has fired.

### Bank 8, type $1E: Obj1EHandler8
- Screens 3, 5, `$0E` (three objects).
- Hit points 4. Animation `$31`; aux animation `$32`.
- Animates in place for `$30` frames, then jumps to a random place
  (`RandomObjectPos8`: new X kept only if in `$30`-`$AF`, new Y only if in
  `$30`-`$90`) and spawns five aux objects at X+`$10`, Y+`$10`: types 3, 4,
  5, 6, 7 (left round through down to right, `$A90F`). Then it starts again.
- `obj_var_0714`: frame count to `$30`.
- Also steps `rng_state` (`RandomUpTo`).

### Bank 8, type $1F: Obj1FHandler8
- Screens 1, 2, 4, 5, 6, 7, 8, `$0A` (16 objects).
- Hit points 4. Animation `$2E`.
- `ObjJumpWalkThrow` without throwing (`$A92E`): `obj_var_0701` = 0,
  `jumper_throw_steps` = 0, air frame 3.
- `obj_var_0701`: 0. Plus the arrays of `ObjJumpWalkThrow`.

### Bank 8, type $20: Obj20Handler8
- Screen 3 (one object).
- Hit points 4. Animation `$2C`.
- Starts at X `$D4`, then `ObjWalkFallTurn` with `obj_var_071D` = 0
  (`$A811`): falls, walks 2 px a frame, turns at walls.
- `obj_var_0741`: `SetObjectXD4Once` flag. `obj_var_071D`: 0. Plus the arrays of `ObjWalkFallTurn`.

### Bank 8, type $21: Obj21Handler8
- Screens 1, 2, 7, 8, 9, `$0A` (16 objects).
- Hit points 4. Animation `$2C`; thrown aux objects get animation `$2D`.
- `ObjJumpWalkThrow` with throwing (`$A944`): `obj_var_0701` = 1,
  `jumper_throw_steps` = `$10`, air frame `$0D`. On its first call and after
  every wall turn it plays 16 frames of `ObjThrowStep`; at step 6 it throws
  one aux object at its X, Y+8, type 7 (right) when facing right, else 3
  (left). Then it hops like the others.
- `obj_var_0701`: 1. Plus the arrays of `ObjJumpWalkThrow` and `ObjThrowStep` (`obj_var_074A` step, `obj_var_0714` `$2C` once thrown).

### Bank 8, type $22: Obj22Handler8
- Screen `$0B`, X `$FE` (one object), with types `$23`-`$26` in the same place.
- Hit points `$FF`. Animation `$37`.
- Piece 0 of a group (`Obj22to25Step8` with Y = 0). First call: X = Y =
  `$7F`. A cycle counted in `obj_var_071D`: for `$50` frames it moves toward
  its group point X `$18` Y `$48` (`MoveToGroupPoint8`, speed up to 2) and
  sets `temp_0795` = 1; then `ObjFallSlide8`: it falls, 1 px faster each
  frame, until below Y `$B0` (setting `temp_0795` = 2), and once there moves
  sideways by +1 px a frame (`SlideStepX`); from frame `$70` it carries on
  for 16 more frames with `temp_0795` = 3, then the cycle restarts
  (`$A9DD`).
- `obj_var_0714`: `$33` once placed.
- `obj_var_071D`: cycle frame.
- `obj_var_0726`: fall speed (1 while gathering, +1 a frame).
- `obj_var_074A`: frames after `$70`, to 16.
- `obj_var_05CF` / `obj_target_y`: group point. `obj_var_0701` / `obj_vel_y`: speeds.
- Not per slot: writes `temp_0795` (group mode read by type `$26`).

### Bank 8, type $23: Obj23Handler8
- Screen `$0B` (with type `$22`).
- Hit points `$FF`. Animation `$37`.
- As `$22` for piece 1: group point X `$48` Y `$60`, slides +2 px a frame.
- Arrays as `$22`.

### Bank 8, type $24: Obj24Handler8
- Screen `$0B` (with type `$22`).
- Hit points `$FF`. Animation `$37`.
- As `$22` for piece 2: group point X `$A8` Y `$60`, slides -2 px a frame.
- Arrays as `$22`.

### Bank 8, type $25: Obj25Handler8
- Screen `$0B` (with type `$22`).
- Hit points `$FF`. Animation `$37`.
- As `$22` for piece 3: group point X `$D8` Y `$48`, slides -1 px a frame.
- Arrays as `$22`.

### Bank 8, type $26: Obj26Handler8
- Screen `$0B`, X `$FE` (with types `$22`-`$25`).
- Hit points `$0A`. Animation `$36`.
- First call: X = Y = `$6F`. Then it acts on the group mode `temp_0795` set
  by the pieces (`$AA60`): 1, moves toward X `$70` Y `$30` (group point 4,
  speed up to 2); 2, moves 1 px a frame toward `player_x`; 3, falls with a
  speed growing by 2 each frame until Y reaches `$90`.
- When defeated, `ObjectDefeated` clears every object (the pieces too),
  makes this slot type `$3A` and runs `SpawnPlatform3B_8`: slot 7 becomes a
  type `$3B` platform at X `$B8` Y `$C0`.
- `obj_var_072F`: `$33` once placed.
- `obj_var_071D`: fall speed (cleared in modes 1 and 2).
- `obj_var_0726`: set to 1 by `MoveToGroupPoint8`.
- `obj_var_05CF` / `obj_target_y`: target. `obj_var_0701` / `obj_vel_y`: speeds.

### Bank 8, type $3B: SinkPlatform3B_8
- Not in the list: made by `SpawnPlatform3B_8` (slot 7, X `$B8` Y `$C0`) when type `$26` is defeated on screen `$0B`.
- Platform. Animation `$58`.
- Only drawn until stood on. While the player stands on it, it and the
  player sink 2 px a frame (`$A4BD`); once its Y reaches `$D0` it is
  removed, the player is put at Y `$30` and screen `$0C` is drawn
  (`ClearOamAndObjects`, `DrawStageStart`).
- No per-slot arrays (`obj_phase` / `obj_phase_timer` are zeroed when it is made but not read).

### Bank 8, type $3C: SinkPlatform3C_8
- Screen `$0C` (X `$D0` Y `$C0`).
- Platform. Animation `$58`.
- As `$3B`, to screen `$0E`.

### Bank 8, type $3D: SinkPlatform3D_8
- Screen `$0E` (X `$C0` Y `$C0`).
- Platform. Animation `$58`.
- As `$3B`, to screen `$0D` (the event screen).

### Bank 8, type $41: ItemHandler41
- Screen 7.
- Hit points 2 (cannot be shot). Animation `$5D`. Health +1 when touched (see bank 5).

### Bank 8, type $42: ItemHandler42
- Screens 4 and 7.
- Hit points 2 (cannot be shot). Animation `$5E`. A life when touched.

### Bank 8, type $43: ItemHandler43
- Screen 7.
- Hit points 2 (cannot be shot). Animation `$5F`.
- When touched, `CollectItem` runs `ObjectDefeated` on every object of
  type below `$38` except `$3A`, then this item is removed.

---

## Notes

- Handler table entries for types that never appear in these banks
  (no list record, no store to `obj_type`) are not described here; they are
  already labelled (`Obj34Handler6`, `Obj1DHandler8`, the `$38`/`$39`
  platforms in banks 5, 7 and 8, and `RidePlatform3B_5`-`3D_5`).
- The stage event actors are not object types (they use `actor_x` /
  `actor_y`), so they are left out.

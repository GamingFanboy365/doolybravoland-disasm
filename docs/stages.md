# Stages, banks and the per-stage code

Everything here was read from the code (routine names refer to
`annotations/labels.txt`) and checked by running the game in `tools/trace.py`.

## Flow

`scene_index` (`$0503`) says what is running. Values seen so far:

| Value | What runs |
|---|---|
| 0-7 | a stage; the number is the stage picked on the map |
| 9 | the world map (`WorldMap`) |
| 10 | set briefly while a stage is entered, only so `LoadPalette` loads palette 10 |
| 11 | the game-over screen (`GameOver`), entered when `lives` reaches 0 |

On the map the cursor moves through stages 0-7. A cleared stage is marked in
`stages_cleared` and cannot be entered again. Stage 7 opens only when the
other seven are cleared (`stages_cleared` = `$7F`). After Start, the stage's
title is drawn with `DrawBigCharacters` from the string `StageTitleText`
points to.

## Stage sets and PRG banks

`StageSetOfStage` turns a stage number into a *stage set* 0-7.
The set picks:

- the song (`song_id` is set from it when a stage starts),
- tile data: a block from bank 11 or 12 (`StageSetChrBank` and the tables
  after it) and 4 KiB of background tiles from bank 9 or 10
  (`StageSetBgChrBank`, `StageSetBgChrSrcHi`),
- the stage's own PRG bank: set *n* runs with bank *n*+1 mapped at `$8000`
  (`SetStageBank` stores it to `$8000` and `cur_prg_bank`).

So banks 1-8 each belong to one stage set. Every frame, `RunStageHandler`
jumps through `StageHandlerTable`, whose entry *n* is code in bank *n*+1.
Running the game confirms all eight targets.

## End of a stage

When a stage is finished, its bank copies tiles from bank 0, sets
`stage_clear_id` to its stage set and calls `StageClearSequence`. That clears
the screen and then jumps through the fixed bank's `StageClearHandlers` table,
whose entry *n* is code in the bank of set *n* (bank 7 also has entry 8).
That routine jumps back to `StageClearFrameDone`, which loops round to it
again; the first time through it also restores the display and starts song 9
(not for entry 8). The routine finishes with an RTS, which returns to the
stage bank. Pressing Start during one of its waits (`StageClearWait`) skips
straight to that return. In bank 1, for example, the code then sets bit 4 of
`stages_cleared` and makes the main loop go back to the map.

## Screens

A stage is a row of 256-pixel-wide screens and only scrolls right
(`RequestScroll`, `ScrollRight`). Each stage bank (1-8) stores its screens at
the same addresses:

| Address | Contents |
|---|---|
| `$8000` | 22 screens x 224 bytes: 16 columns x 14 rows of metatile numbers |
| `$9340` | 256 metatiles x 4 tile numbers (top-left, top-right, bottom-left, bottom-right) |
| `$9740` | 22 screens x 56 attribute bytes |

`ScreenTiles` and `ScreenAttrs` in the fixed bank give these addresses by
screen number, and `DrawScreen` draws one screen (the map uses metatiles at
`$9D00` instead). Which screens a stage uses, and in which order, comes from
the stage's list (`StageScreenLists`), with one flag byte per screen
(`StageScreenFlags`): when bit 0 is clear the stage stops scrolling at that
screen. The stage's palette is in its bank too (`Palettes`).

## Layout shared by banks 1-8

Banks 1-8 are byte-identical at `$A000-$A02C` and `$A040-$A0B5`.

- `$A000`: one byte per object type (index `type - 1`): how many OAM bytes
  that object's sprites take. `GetObjectOamOffset` adds them up to place
  each object in the OAM buffer.
- `$A046`: the object handler pointer table used by `UpdateObjects`
  (`ObjectHandlers1`-`ObjectHandlers8`, 70 entries indexed by `obj_type`).
  Most entries are the same in every stage bank, but the code at the
  addresses they name differs per bank. Only entries for objects that appear
  in a stage point at real code in that stage's bank, so those cannot be
  traced statically; the ones found so far come from running the game
  (`annotations/entries.txt`). Entries 58 and 65-69 point into the fixed
  bank in all eight tables.

## Objects

Each stage set has a list of objects in its bank (`StageObjectLists`). A
record is 4 bytes, and `$FF` ends the list:

| Byte | Meaning |
|---|---|
| 0 | screen number (compared with `screen_id`) |
| 1 | X within the screen; spawns when `scroll_x & $FE` equals it |
| 2 | Y |
| 3 | object type (1-based; `obj_type`) |

`SpawnStageObjects` keeps a pointer to the next record in `stage_objects`.
While scrolling, a record spawns when the scroll position reaches its X,
and the object enters at X `$E8`. When a stage starts (`spawn_at_place`),
the records of the first screen spawn at their own X instead. A new object
takes the first free slot, gets `obj_hp` from `ObjTypeHitPoints`, and is
removed again if all objects no longer fit in OAM.

## Background collision

`GetBgTileAtPoint` returns the 8x8 tile under a screen point. It reads the
stage's screen data (screen, then metatile, then the quarter of the
metatile), not VRAM. Each stage has two 0-ended lists of tile numbers in
its bank:

- `SolidTileLists`: tiles the player cannot move into (`CheckSolidTile`).
- `DeadlyTileLists`: tiles that start the death sequence on contact
  (`CheckDeadlyTile`, used by `IsTilePassable`).

## Per-stage code (banks 1-8)

After the shared tables, a stage bank holds, in this order: the screen order,
screen flags and palette; the stage handler (the `RunStageHandler` target)
with its end-of-stage event; the object handlers; then the stage clear
handler, music, the solid and deadly tile lists and the object list.
Routines that do the same thing in different banks sit at different
addresses, so they get the same name with the bank digit at the end.

The stage handler is a small state machine on `event_state`. Objects are
spawned and updated by the main loop only while it is 0.

| `event_state` | What happens |
|---|---|
| 0 | Waits until `screen_id` is `$0F` and the scroll cannot go further (`screen_advance_blocked`), then starts the event: song `$0A`, screen `$0F` redrawn, an actor in object slot 0, `event_hp` `$38`. |
| 1 | Each frame: projectile hits on slot 0, then the next entry of the bank's step list picks a step routine (walk, stand, jump) through a jump table; `$FF` starts the list again. |
| 3 | Set when `event_hp` reaches 0: the actor shakes, the stage clear sequence runs, the stage's bit is set in `stages_cleared` and `stage_exit` = 4 (back to the map). |
| 6 | Set by the main loop when the player dies during the event: the event starts again. |

Object types `$38`-`$40` are platforms. `sub_E168` finds the platform under
the player, stores its type in `$056B` and sets its `obj_hp` to `$77`; the
platform handler then sets `obj_carries_player`, so the player moves with
it. Some platforms only move while ridden, follow a scripted list of phases
(`obj_phase`, `obj_phase_timer`) and can carry the player to another screen.

How each bank's event runs:

| Bank | Stage | Event screen | Event |
|---|---|---|---|
| 1 | 4 | `$0F` | step list: walk, stand, jump |
| 2 | 2 | `$0F` | step list; jumps end by throwing aux objects |
| 3 | 1 | `$0D` | step list: walk, stand, jump |
| 4 | 5 | `$0D` | no list: the actor visits five fixed places and fires fans of aux objects |
| 5 | 6 | - | no list: walks right then left, firing aux objects at intervals |
| 6 | 0 | - | no list: appears at one of five places, fires, hides |
| 7 | 3 | `$0B` | step list; the actor stays put and fires fans of aux objects |
| 8 | 7 | `$0D` | step list with a vanish and reappear step |

Banks 4-7 load the wait count for `StageClearWait` into X, but the routine
counts with Y, so their wait is whatever Y holds at the time.

Each stage bank also holds the data for the animations its code uses:
tile and frame sequences, 5-byte headers, attribute lists and sprite
palettes. The fixed bank's tables (`AnimTileSeqs`, `AnimFrameSeqs`,
`AnimHeaders`, `AnimAttrs`, `SpritePalettes`) point into whichever stage
bank is mapped, so an entry is only valid in the bank that uses it. Entries
for animations a bank never selects are labelled as unused.

Some code in the stage banks and the fixed bank is never reached: it sits
after an `rts` or `jmp` and nothing calls, jumps to or points at it. It is
labelled `Unreached...` and left as bytes. Banks 5 and 8 both hold four
platform routines of this kind, which test `platform_under_player` for
values 3-6 that are never stored.

Two object defeats run code in the stage bank (`ObjectDefeated`): type `$16`
in bank 6 turns into a ride platform of type `$3F`, and type `$26` in bank 8
spawns a type `$3B` platform.

The end of the game: clearing bank 8's event sets `stage_exit` to 5. The main
loop then runs `EndingSequence` in bank 1, which jumps to
`FinalSequenceThenHalt`; that runs bank 7's final scene (`FinalSequence7`,
stage clear id 8) and, once Start is pressed, loops forever.

Bank 1 also holds the power-on intro (`IntroSequence`) and the ending
(`EndingSequence`, entered when `stage_exit` is 5), which scrolls 110
length-prefixed text lines and then jumps into bank 7.

## Other banks

Bank 0 and banks 9-14 hold tiles only; docs/graphics.md lists what is copied
from where. Bank 15 is the fixed bank with all shared code.

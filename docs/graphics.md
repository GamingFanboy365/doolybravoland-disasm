# Graphics data

The cartridge has CHR-RAM, so every tile is copied into the PPU by code.
`ppuctrl_shadow` is only ever `$08` or `$C8`: sprite tiles live at PPU
`$1000-$1FFF` and background tiles at `$0000-$0FFF`.

`PpuCopyBlock` sends `ppu_copy_pages` chunks: the first is
`ppu_copy_first_count` bytes (0 means 256), the rest 256 each, so a copy is
`first + (pages - 1) * 256` bytes. `BankedPpuCopyBlock` does the same with a
bank selected first.

## Where the tiles come from

| Bank | Range | To PPU | Used for | Label |
|---|---|---|---|---|
| 0 | `$8000-$A93F` | `$0010` | stage clear pictures, one block per pair of stages | `ClearSceneBgTiles01` ... `67` |
| 0 | `$A940-$B93E` | `$1000` | stage clear sprites (every stage) | `ClearSceneSpriteTiles` |
| 2 | `$BCB0-$BFFF` | `$0000` | final scene background | `FinalSceneBgTiles` |
| 3 | `$B000-$BFFF` | `$0000` | game over background | `GameOverBgTiles` |
| 4 | `$B000-$BFFE` | `$1000` | power-on intro sprites | `IntroSpriteTiles` |
| 6 | `$B050-$BFFF` | `$1000` | final scene sprites | `FinalSceneSpriteTiles` |
| 7 | `$BE50-$BFFF` | `$0000` | ending font | `EndingFontTiles` |
| 9 | 4 x 4 KiB | `$0000` | background tiles, stage sets 0-3 | `StageSet0BgTiles` ... |
| 10 | 4 x 4 KiB | `$0000` | background tiles, stage sets 4-7 | `StageSet4BgTiles` ... |
| 11 | `$8000-$BBBF` | ends at `$1FFF` | sprite tiles, stage sets 0-5 | `StageSet0SpriteTiles` ... |
| 12 | `$8000-$8B5F`, `$B000-$BCFF` | ends at `$1FFF` | sprite tiles, stage sets 6 and 7 | `StageSet6SpriteTiles`, `StageSet7SpriteTiles` |
| 13 | `$8000-$8B3F` | `$1000` (per frame) | player poses (`PoseTileBlocks`) | `PlayerPoseTiles` |
| 13 | `$8B40-$8F9F` | various | shared stage sprites, per-stage extras, map and game over sprites | `SceneSpriteTiles` ... |
| 13 | `$9000-$B6FF` | ends at `$1FFF` | the end-of-stage event actor, one block per stage bank | `EventActorTiles1` ... `8` |
| 14 | `$8000-$90FF` | `$0000` | world map background | `WorldMapBgTiles` |
| 14 | `$9000-$9FFF` | `$0000` | title screen background | `TitleBgTiles` |
| 14 | `$A000-$BFFF` | `$0010` + 64 per character | 16x16 stage title characters | `BigCharTilesA`, `BigCharTilesB` |

The stage banks (1-8) also hold each stage's screens, metatiles and attribute
bytes (`ScreenLayoutN`, `MetatileDefsN`, `ScreenAttrDataN`; see
docs/stages.md), and bank 1 the world map's metatiles (`MapMetatileDefs`).

## Copies that read too far

Several copies are longer than the block they start at:

- Each stage clear picture copy reads 4095 bytes, running into the next
  pair's block.
- The game over (bank 3), ending font (bank 7) and both final scene copies
  (banks 2 and 6) run past `$BFFF` into the fixed bank. The last of these
  also writes into nametable `$2000-$20FF`, which is cleared afterwards.
- `LoadEventTiles5` copies 256 bytes more than its block and writes them to
  nametable `$2000-$20FF` before the screen is redrawn.
- The world map copy reads the first 256 bytes of the title tiles too.

## Never copied

These ranges are not read by any copy the code makes:
- bank 0 `$B93F-$BFFF` and bank 11 `$BBC0-$BFFF`: zero filler;
- bank 12 `$8B60-$9FFF` (`UnusedTiles12`): 330 tiles that look like sprite
  graphics (poses in 16-pixel blocks). Apart from a few blank or uniform
  tiles, they appear nowhere else in the ROM;
- bank 12 `$A000-$AFFF` (`UnusedBgTiles12`): nearly the same as bank 10's
  `StageSet6BgTiles` at the same addresses. 53 bytes differ, in six tiles
  (`$A540`, `$A7C0-$A7FF` and `$AB20`), so it is probably another version
  of stage set 6's background tiles;
- bank 12 `$BD00-$BFFF`: zero filler;
- bank 13 `$8FA0-$8FFF` and `$B700-$BFFF`.

Most of the big-character tiles in bank 14 are also never used: the eight
stage title strings use 65 of them.

## Unused areas in the stage banks

After its object list, each stage bank has space nothing reads. Each one has
an `UnusedNTail` label. Some of it is not zero:

| Bank | Range | Contents |
|---|---|---|
| 1 | `$BFF7-$BFFF` | zeros |
| 2 | `$AFB8-$BCAF` | zeros, up to `FinalSceneBgTiles` |
| 3 | `$AC5A-$AFFF` | zeros, up to `GameOverBgTiles` |
| 4 | `$ACF4-$AFFF` | zeros, up to `IntroSpriteTiles` |
| 5 | `$B02B-$BFFF` | zeros to `$B100`; `$B101-$BFFE` are the same bytes as bank 3's `GameOverBgTiles` at the same addresses; the last byte is `$FF` |
| 6 | `$AC1E-$B04F` | zeros to `$AFFF`; `$B000-$B04F` are the same 5 tiles as the end of `FinalSceneBgTiles` (bank 2 `$BFB0-$BFFF`) |
| 7 | `$B119-$BE4F` | zeros to `$B2FF`; `$B300-$BE4F` are the same bytes as bank 4's `IntroSpriteTiles` at the same addresses |
| 8 | `$B035-$BFFF` | zeros |

The copies in banks 5, 6 and 7 sit at the same addresses as the blocks they
match, so they are probably what was left behind when other data was
placed over them.


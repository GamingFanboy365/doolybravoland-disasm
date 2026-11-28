# Cartridge layout and how the code uses it

Everything here is taken from the ROM's iNES header and from reading the
game's code in this disassembly.

## ROM

- iNES header: 16 PRG banks of 16 KiB (256 KiB), no CHR-ROM, mapper number
  71, vertical mirroring bit set.
- With no CHR-ROM the cartridge has CHR-RAM. The game fills it itself: e.g.
  the code at `$CA0F`-`$CA36` copies tile data from PRG banks `$0D` and `$03`
  into the pattern tables with `PpuCopyBlock`.

## Bank switching as the code does it

- Bank 15 (the last) is always at `$C000-$FFFF` and holds the vectors, the
  NMI handler, the main loop and the sound driver.
- One of banks 0-14 is visible at `$8000-$BFFF`. The code selects it by
  storing the bank number to `$8000` (`BANK_SELECT` in the source). All 26
  mapper writes in the traced code are a plain `sta $8000` in the fixed bank.
  Nothing traced writes to `$9000-$FFFF`. (A byte scan finds the encoding of
  `stx $8000` once in bank 9 and `sty $8000` once in bank 12, both in areas
  not yet reached as code.)
- When a switch is meant to last, the number is also stored in
  `cur_prg_bank` (`$0529`). Short-lived switches (graphics copies, level data
  reads) restore the bank afterwards by reloading `cur_prg_bank`.
- Reset selects bank 1 before anything else that touches `$8000-$BFFF`.
- The NMI handler and everything it calls (`Nmi`, `SoundUpdate`,
  `SoundStartSong`, `SilenceApu`, `UpdateMusicChannel`,
  `AdvanceMusicStream`) contain no bank writes and no indirect jumps, so an
  NMI never changes the bank under the main program. It does read song data
  through whatever stage bank is mapped (see `docs/sound.md`).

Not checked: whether the original board has bus conflicts, and how it
behaves at power-on before Reset's first bank write.

## A quirk worth knowing

The copy at `$CA23`-`$CA36` asks `PpuCopyBlock` for 17 chunks of 256 bytes
starting at `$B000` in bank 3. That is `$1100` bytes, so the last 256 come
from `$C000-$C0FF` in the fixed bank, i.e. from the start of the game's own
code, and land at PPU `$1000-$10FF`.

## Video

- `ppuctrl_shadow` (`$00`) and `ppumask_shadow` (`$01`) hold the intended
  register values. Reset sets them to `$C8` / `$18`; the NMI writes them back.
  Bit 7 of PPUCTRL is cleared while the NMI works and restored at its end.
- Sprite data is built in `$0200-$02FF` and sent with OAM DMA each NMI.
- Changes to the screen during play go through `vram_buffer` (`$0300`):
  entries of `[count | $80 for a vertical run] [address hi] [address lo]`
  followed by `count` bytes, ended by a zero. The main program sets
  `vram_buffer_ready` and waits for the NMI to clear it.
- The palette is written whole by `LoadPalette` with rendering off.

## Input

`ReadJoypad` reads one controller through `$4016`, ORing data bits 0 and 1 so
that either a standard controller or one on the expansion port works. The
second port (`$4017`) is not read anywhere in the ROM (byte scan).

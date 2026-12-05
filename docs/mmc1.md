# MMC1 version

`tools/mmc1.py` (`make mmc1`) turns the user's ROM into one for an MMC1 board
(iNES mapper 1). It changes 121 bytes and nothing else.
`patches/dooly_mmc1.ips` holds the same changes as an IPS patch (31 records;
289 bytes, SHA-1 `362698f958c878b21811d0e9695ecf5871df8cee`). It is made
from the tool's constants by `mmc1.py --ips`, without the ROM.

## Why it is small

The original board switches the 16 KiB bank at `$8000-$BFFF` with a single
store, and keeps bank 15 at `$C000-$FFFF`. MMC1 can be set up the same way
(16 KiB PRG banks, last bank fixed), so the game's banks, tables and
`cur_prg_bank` all stay as they are. The difference is how a bank number is
sent: MMC1 takes it one bit at a time, in five writes.

The game has 26 bank switches, every one a `sta $8000` in the fixed bank
(listed in `BANK_WRITES` in the tool), and the NMI never switches banks.
Each is replaced by a `jsr` of the same length to a new routine.

## Added code

| Address | Name | What it does |
|---|---|---|
| `$EAAC` | `SetBankMmc1` | sends A to the MMC1 PRG register (`$E000`); A, X, Y and the flags are kept, as after the `sta` it replaces |
| `$EAB7` | `Shift4Mmc1` | writes bits 0-3 of A, one per write |
| `$E134` | `ResetMmc1` | new reset vector: resets the MMC1 shift register, sets the control register to `$0E` (vertical mirroring, 16 KiB PRG banks with the last one fixed at `$C000`, 8 KiB CHR), then jumps to the game's `Reset` at `$C001` |

`$EAAC-$EACF` is zero filler after `SetStageBank`. `$E134-$E167` is code
that nothing calls, jumps to or points at. `SetBankMmc1` needs two stack
bytes more than the `sta` did; the game never moves the stack pointer
(there is no `txs`) and keeps nothing else in page 1.

The header byte 6 becomes `$10` plus its old low nibble (mirroring and the
other flags), and byte 7 keeps only its low nibble.

## Power-on

Real MMC1 chips come up with the last bank at `$C000` (control `$0C`), and
emulators do the same, so the reset vector in bank 15 is reached and
`ResetMmc1` makes the setting explicit.

## Tile copies that read code

A few tile copies read past the end of their bank into the fixed bank's
code (see docs/graphics.md, "Copies that read too far"). Nine patch sites
lie in that code (`$C028` to `$CBFC`), so in the MMC1 version those copies
put slightly different bytes into the pattern tables. In the original these
bytes are code read as tiles too, so they are filler, not art.

Where the changed bytes go:

| Copy | Changed bytes land in |
|---|---|
| game over background (bank 3) | sprite tile 2 (`$C028`) |
| final scene background (bank 2) | background tiles `$37`, `$46`, `$58`, `$5A`, `$D1`, `$D2`, `$D6`, `$D8`, `$F4`; the picture's own data covers tiles 0-`$34` |
| final scene sprites (bank 6) | sprite tile `$FD` (`$C028`) and nametable `$20C4` (`$C114`), which is cleared afterwards |
| ending font (bank 7) | background tiles `$1D`, `$2C`, `$3E`, `$40`, `$B7`, `$B8`, `$BC`, `$BE`, `$DA`; the font is tiles 0-`$1A` |

This was checked by running the converted ROM in `tools/trace.py` and
following every pattern-table byte copied from a patched address, while
comparing each frame's nametables and sprites with those tiles:

- game over: only sprite tile 2 received such bytes, and it was never shown;
- stage 7's clear, the ending text and the final scene: exactly the tiles
  in the table above received them, and none of them was ever shown.

So the conversion changes nothing on screen in these scenes.

## Checks

- `make selftest` checks that the IPS patch gives the same result as the
  converter, and that the committed patch matches the tool.
- The tool accepts only the dump with SHA-1
  `e3cac40c96e0496db13ff3460bb4ea4dad463116`, checks that every patch site
  holds `sta $8000`, that the free space is unused and that the reset vector
  is `$C001`, and checks the output against
  `cd7184d03146df8dbffc47df49e6c72499849606`.
- `tools/trace.py` models MMC1 as well, so both versions can be run side by
  side. With the same controller input (tied to the game's joypad reads, so
  small timing differences do not shift it), 3000 frames gave identical
  PPU writes (about 137,000) and identical sprite states.
- `make selftest` converts a synthetic ROM and runs every patched site in the
  MMC1 model with random registers and flags: the selected bank must be the
  one in A, and A, X, Y, the flags and the stack pointer must come back
  unchanged.

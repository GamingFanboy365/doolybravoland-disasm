# Dooly Bravo Land disassembly

A bring-your-own-ROM disassembly of the NES game *Dooly Bravo Land*.

This repository holds only original work: the disassembler and build tools,
the annotations (labels and comments), documentation and tests. It contains
no part of the game. You supply your own ROM; the tools generate the assembly
source from it into `build/`, which is never committed.

Every build reassembles the generated source and checks that the result is
byte-identical to the ROM you supplied.

## Requirements

- Python 3.8 or newer (standard library only)
- [cc65](https://cc65.github.io/) (`ca65` and `ld65`)

## Building

Put your ROM in the repository root as `baserom.nes` (it is git-ignored), then:

```bash
make
```

or `python3 tools/build.py path/to/rom.nes`. The source ends up in
`build/src/` (one file per PRG bank plus `main.s`, `ram.inc` and `link.cfg`)
and the rebuilt ROM in `build/dooly.nes`.

The annotations are made for the dump with SHA-1
`e3cac40c96e0496db13ff3460bb4ea4dad463116`. Other dumps still build and
round-trip, but the names may not fit them.

## MMC1 version

```bash
make mmc1
```

writes `build/dooly_mmc1.nes`, a copy of your ROM changed to run on an MMC1
board (iNES mapper 1). It accepts only the dump above and checks the result
against a known SHA-1 (`cd7184d03146df8dbffc47df49e6c72499849606`). See
`docs/mmc1.md` for what it changes.

The same change is in `patches/dooly_mmc1.ips` for any IPS patcher. Apply it
only to the dump with the SHA-1 above, and check the result against the
output SHA-1. The patch holds only the bytes the converter writes (its own
code, two header bytes and the reset vector), so it contains nothing from
the game. `python3 tools/mmc1.py --ips FILE` makes it again without a ROM,
and `make selftest` fails if the committed file is out of date.

## Testing without the game

```bash
make selftest
```

builds random synthetic ROMs with the same layout, disassembles and
reassembles them, and checks that they come back unchanged, both with and
without the project's annotations. CI runs this on every push, so it never
needs the game.

## Layout

| Path | What it is |
|---|---|
| `tools/disasm.py` | Traces code from the vectors and annotated entry points, follows bank switches, and writes ca65 source |
| `tools/build.py` | Runs the disassembler, assembles, links and compares |
| `tools/selftest.py` | ROM-free round-trip test |
| `tools/trace.py` | Runs the ROM in a minimal NES model and records which code executes, to find code behind jump tables |
| `tools/mmc1.py` | Converts the ROM to an MMC1 board, or writes the IPS patch |
| `patches/dooly_mmc1.ips` | The MMC1 conversion as an IPS patch |
| `tools/progress.py` | Measures how much is named and updates the table below |
| `annotations/labels.txt` | Names, kinds and comments for ROM addresses |
| `annotations/ram.txt` | Names for RAM addresses |
| `annotations/entries.txt` | Code entry points seen executing that static tracing cannot reach |
| `docs/` | Notes on the cartridge (`hardware.md`), stages and banks (`stages.md`), tile data (`graphics.md`), the sound driver (`sound.md`), object types (`objects.md`) and the MMC1 version (`mmc1.md`) |

Labels the tools generate themselves are named by address: `sub_XXXX` for
subroutines, `loc_XXXX` for other code, `dat_XXXX` for data, with the bank
number in front for the switchable banks (`sub_01_A793`). A name only goes
into `annotations/` once the code has been read and it is known to be right.

## Finding more code

Much of the game's code is reached only through pointer tables whose target
depends on which bank is mapped at run time. `tools/trace.py` runs the ROM
(CPU, bank register, a stub PPU and one controller; no picture or sound) and
logs every instruction it executes together with its bank:

```bash
python3 tools/trace.py baserom.nes --frames 3000 --input "200:- 5:S 100:- 5:S" --entries annotations/entries.txt
```

`--entries` adds the fewest entry points needed for the static tracer to
reach everything that ran. The list only holds addresses.

## Progress

<!-- progress:start -->
| Measure | Done | Total | % |
|---|---:|---:|---:|
| Subroutines (JSR targets) named | 388 | 388 | 100.0% |
| Code labels named | 1659 | 1659 | 100.0% |
| Data labels named | 460 | 460 | 100.0% |
| RAM addresses named | 361 | 361 | 100.0% |
| Data blocks/tables described | 638 | - | - |
| PRG bytes that are code (most of the ROM is data) | 28976 | 262144 | 11.1% |
| PRG bytes identified (traced code or a described data block) | 262144 | 262144 | 100.0% |

Measured by `tools/progress.py`; do not edit by hand.
<!-- progress:end -->

The code row stays low because most of the cartridge is not code: seven of
the sixteen banks hold only tiles, and the stage banks are mostly level
layouts, animation data and music. Code that nothing ever reaches is
labelled `Unreached...` but not counted as code. The last row shows how
much of the ROM is accounted for.

## To do

- Check two things read from the code but not yet seen in play:
  `proj_hit_result` is left at 1 after a defeat, which may make the next
  slot's `RemoveObject` turn an object into type `$3A` instead of freeing
  it; and all aux objects share one `aux_anim`, so aux objects spawned with
  different animations are probably all drawn with the last one set.

## Licence

CC0 1.0 Universal; see `LICENSE`. This covers the contents of this
repository only, not the game.

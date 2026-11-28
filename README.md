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
| `tools/progress.py` | Measures how much is named and updates the table below |
| `annotations/labels.txt` | Names, kinds and comments for ROM addresses |
| `annotations/ram.txt` | Names for RAM addresses |
| `docs/` | Notes on the cartridge and on how the game works |

Labels the tools generate themselves are named by address: `sub_XXXX` for
subroutines, `loc_XXXX` for other code, `dat_XXXX` for data, with the bank
number in front for the switchable banks (`sub_01_A793`). A name only goes
into `annotations/` once the code has been read and it is known to be right.

## Progress

<!-- progress:start -->
| Measure | Done | Total | % |
|---|---:|---:|---:|
| Subroutines (JSR targets) named | 14 | 160 | 8.8% |
| Code labels named | 17 | 574 | 3.0% |
| Data labels named | 0 | 64 | 0.0% |
| RAM addresses named | 34 | 313 | 10.9% |
| Data blocks/tables described | 0 | - | - |
| PRG bytes traced as code | 10573 | 262144 | 4.0% |

Measured by `tools/progress.py`; do not edit by hand.
<!-- progress:end -->

## To do

- Find the code reached only through jump tables and pointers (four indirect
  `jmp`s in the fixed bank) and describe those tables.
- Identify what each switchable bank holds (graphics, maps, text, code).
- Name the object/actor system, the sound driver data formats and the scene
  sequence driven by `scene_index`.
- Converter to an MMC1 board (planned, after the code is better understood).

## Licence

CC0 1.0 Universal; see `LICENSE`. This covers the contents of this
repository only, not the game.

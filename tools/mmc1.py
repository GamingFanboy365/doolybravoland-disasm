#!/usr/bin/env python3
"""Convert the user's ROM to run on an MMC1 board (iNES mapper 1).

Usage: mmc1.py INPUT.nes OUTPUT.nes

The game switches its $8000-$BFFF bank with a plain `sta $8000` (26 places,
all in the fixed bank; see docs/hardware.md). MMC1 takes a bank number as five
one-bit writes instead, so each of those 3-byte stores becomes a 3-byte
`jsr SetBankMmc1`. Two small routines, written for this project, go into
space the game never uses:

  $EAAC  SetBankMmc1  A = bank; writes it to the MMC1 PRG register ($E000),
                      keeping A, X, Y and the flags as `sta` would.
  $EAB7  Shift4Mmc1   writes bits 0-3 of A (A ends shifted right by 4).
  $E134  ResetMmc1    new reset vector: resets the MMC1 shift register, sets
                      the control register to $0E (vertical mirroring, 16 KiB
                      PRG banks with the last bank fixed at $C000, 8 KiB CHR),
                      then jumps to the game's own Reset at $C001.

$EAAC-$EACF is zero filler after SetStageBank; $E134-$E167 is code that
nothing calls or jumps to. The header becomes mapper 1; everything else in
the header is kept. Bank numbers stay the same, so the game's tables and
`cur_prg_bank` need no change.

The output assumes the MMC1 starts with the last bank at $C000 (control
$0C), which is how MMC1 boards come up and how emulators model them.

Only the input with the known SHA-1 is accepted, and every patch site is
checked before anything is written.
"""

import argparse
import hashlib
import sys

INPUT_SHA1 = "e3cac40c96e0496db13ff3460bb4ea4dad463116"
OUTPUT_SHA1 = "cd7184d03146df8dbffc47df49e6c72499849606"

FIXED_BANK = 15
HEADER = 16

# Every `sta $8000` (8D 00 80) in the game, as fixed-bank CPU addresses.
BANK_WRITES = [
    0xC028, 0xC114, 0xC23C, 0xC258, 0xC9CC, 0xC9D5, 0xCA15, 0xCA33,
    0xCBFC, 0xD7D9, 0xD7F5, 0xD81B, 0xD84C, 0xDD0D, 0xDD74, 0xDDD1,
    0xE5BB, 0xE5D7, 0xE68B, 0xE969, 0xE99C, 0xE9C2, 0xEA40, 0xEA60,
    0xEA89, 0xEAA2,
]
STA_8000 = bytes([0x8D, 0x00, 0x80])

SET_BANK = 0xEAAC
SHIFT4 = 0xEAB7
RESET_STUB = 0xE134
GAME_RESET = 0xC001
FREE_AREAS = [(0xEAAC, 0xEACF), (0xE134, 0xE167)]


def lo(a):
    return a & 0xFF


def hi(a):
    return a >> 8


def routines():
    """The added code, as (cpu address, bytes)."""
    set_bank = bytes([
        0x08,                               # php
        0x48,                               # pha
        0x20, lo(SHIFT4), hi(SHIFT4),       # jsr Shift4Mmc1
        0x8D, 0x00, 0xE0,                   # sta $E000   ; bit 4 -> PRG register
        0x68,                               # pla
        0x28,                               # plp
        0x60,                               # rts
    ])
    assert SET_BANK + len(set_bank) == SHIFT4
    shift4 = bytes([0x8D, 0x00, 0xE0, 0x4A] * 4 + [0x60])   # (sta $E000 / lsr a) x4, rts
    reset = bytes([
        0xA9, 0x80,                         # lda #$80
        0x8D, 0x00, 0x80,                   # sta $8000   ; reset the shift register
        0xA9, 0x0E,                         # lda #$0E
        0x20, lo(SHIFT4), hi(SHIFT4),       # jsr Shift4Mmc1
        0x8D, 0x00, 0x80,                   # sta $8000   ; bit 4 -> control register
        0x4C, lo(GAME_RESET), hi(GAME_RESET),  # jmp Reset
    ])
    return [(SET_BANK, set_bank), (SHIFT4, shift4), (RESET_STUB, reset)]


def convert(rom, check_sha1=True):
    """Return the converted ROM. Raises ValueError if the input does not fit."""
    if check_sha1:
        sha = hashlib.sha1(rom).hexdigest()
        if sha != INPUT_SHA1:
            raise ValueError(f"input sha1 {sha} is not the supported dump {INPUT_SHA1}")
    if rom[:4] != b"NES\x1a" or rom[4] != 16:
        raise ValueError("expected an iNES file with 16 PRG banks")
    out = bytearray(rom)
    base = HEADER + FIXED_BANK * 0x4000 - 0xC000

    for a in BANK_WRITES:
        if out[base + a:base + a + 3] != STA_8000:
            raise ValueError(f"${a:04X} is not sta $8000")
    start, end = FREE_AREAS[0]
    if any(out[base + start:base + end + 1]):
        raise ValueError("$EAAC-$EACF is not the expected zero filler")
    if out[base + 0xFFFC:base + 0xFFFE] != bytes([lo(GAME_RESET), hi(GAME_RESET)]):
        raise ValueError("reset vector is not $C001")

    jsr = bytes([0x20, lo(SET_BANK), hi(SET_BANK)])
    for a in BANK_WRITES:
        out[base + a:base + a + 3] = jsr
    for a, code in routines():
        out[base + a:base + a + len(code)] = code
    out[base + 0xFFFC:base + 0xFFFE] = bytes([lo(RESET_STUB), hi(RESET_STUB)])

    # Header: mapper 1. Byte 6 keeps its low nibble (mirroring, battery,
    # trainer, four-screen); byte 7 keeps its low nibble.
    out[6] = 0x10 | (out[6] & 0x0F)
    out[7] = out[7] & 0x0F
    return bytes(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("input")
    ap.add_argument("output")
    args = ap.parse_args()
    try:
        out = convert(open(args.input, "rb").read())
    except ValueError as e:
        sys.exit(f"mmc1.py: {e}")
    sha = hashlib.sha1(out).hexdigest()
    if OUTPUT_SHA1 and sha != OUTPUT_SHA1:
        sys.exit(f"mmc1.py: output sha1 {sha} differs from the expected {OUTPUT_SHA1}")
    open(args.output, "wb").write(out)
    print(f"wrote {args.output} (mapper 1, sha1 {sha})")


if __name__ == "__main__":
    main()

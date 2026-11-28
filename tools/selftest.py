#!/usr/bin/env python3
"""ROM-free round-trip test.

Builds synthetic ROMs with the same layout as the game (iNES, 16 KiB PRG
banks, CHR-RAM, fixed last bank) filled with random bytes plus a few
hand-made code patterns, then checks that disassembling and reassembling each
one reproduces it exactly. Runs once with no annotations and once with the
project's annotations, so annotation handling is exercised too.

Usage: selftest.py [--count N] [--seed S]
"""

import argparse
import os
import random
import sys
import tempfile

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import build  # noqa: E402


def make_rom(rng, nbanks=16):
    prg = bytearray(rng.randbytes(nbanks * 0x4000))
    fixed = (nbanks - 1) * 0x4000

    def put(off, bs):
        prg[off:off + len(bs)] = bytes(bs)

    # reset/nmi/irq vectors into the fixed bank
    for i in range(3):
        a = rng.randrange(0xC000, 0xFF00)
        put(fixed + 0x3FFA + 2 * i, [a & 0xFF, a >> 8])
    # some deliberate patterns: bank switch then call into the switched bank,
    # zero-page addresses used with absolute addressing, branches near edges
    for _ in range(20):
        off = rng.randrange(0, 0x3F00)
        bank = rng.randrange(nbanks - 1)
        tgt = rng.randrange(0x8000, 0xBFF0)
        put(fixed + off, [0xA9, bank, 0x8D, 0x00, 0x80,
                          0x20, tgt & 0xFF, tgt >> 8,
                          0xAD, rng.randrange(256), 0x00,
                          0xD0, rng.randrange(256), 0x60])
    put(0x3FFE, [0xD0, 0x10])            # branch out of bank 0's end
    put(fixed, [0xF0, 0xF0])             # branch before the fixed bank
    header = bytes([0x4E, 0x45, 0x53, 0x1A, nbanks, 0, 0x71, 0x40] + [0] * 8)
    return header + bytes(prg)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--count", type=int, default=8)
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    rng = random.Random(args.seed)
    labels = os.path.join(HERE, "annotations", "labels.txt")
    ram = os.path.join(HERE, "annotations", "ram.txt")
    entries = os.path.join(HERE, "annotations", "entries.txt")
    with tempfile.TemporaryDirectory() as tmp:
        for i in range(args.count):
            nbanks = rng.choice([16, 16, 8])
            path = os.path.join(tmp, f"rom{i}.nes")
            open(path, "wb").write(make_rom(rng, nbanks))
            for ann in ((None, None, None), (labels, ram, entries)):
                if ann[0] and nbanks != 16:
                    continue
                build.build(path, os.path.join(tmp, f"b{i}"), *ann, quiet=True)
            print(f"synthetic ROM {i} ({nbanks} banks): OK")
    print("selftest passed")


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""ROM-free round-trip test.

Builds synthetic ROMs with the same layout as the game (iNES, 16 KiB PRG
banks, CHR-RAM, fixed last bank) filled with random bytes plus a few
hand-made code patterns, then checks that disassembling and reassembling each
one reproduces it exactly. Runs once with no annotations and once with the
project's annotations, so annotation handling is exercised too.

Also checks the MMC1 converter (tools/mmc1.py) on a synthetic ROM: every
patched bank switch, run in tools/trace.py's MMC1 model, must select the
right bank and leave A, X, Y, the flags and the stack as a plain `sta`
would, and the new reset code must set up the MMC1 and reach the game's
Reset.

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
import mmc1  # noqa: E402
import trace  # noqa: E402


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


def check_mmc1(rng):
    try:
        _check_mmc1(rng)
    except RuntimeError as e:
        raise SystemExit(f"mmc1: converted code crashed in the model: {e}")


def _check_mmc1(rng):
    rom = bytearray(make_rom(rng, 16))
    base = 16 + 15 * 0x4000 - 0xC000
    for a in mmc1.BANK_WRITES:
        rom[base + a:base + a + 3] = mmc1.STA_8000
    start, end = mmc1.FREE_AREAS[0]
    rom[base + start:base + end + 1] = bytes(end + 1 - start)
    rom[base + 0xFFFC:base + 0xFFFE] = bytes([0x01, 0xC0])
    out = mmc1.convert(bytes(rom), check_sha1=False)
    ips = mmc1.make_ips(mmc1.patches(rom[6], rom[7]))
    if mmc1.apply_ips(bytes(rom), ips) != out:
        raise SystemExit("mmc1: the IPS patch does not give the converter's output")
    here = os.path.dirname(os.path.abspath(__file__))
    with open(os.path.join(here, "..", "patches", "dooly_mmc1.ips"), "rb") as fh:
        if fh.read() != mmc1.make_ips(mmc1.patches(*mmc1.INPUT_FLAGS)):
            raise SystemExit("mmc1: patches/dooly_mmc1.ips is out of date (mmc1.py --ips)")

    m = trace.Machine(out)
    for _ in range(40):
        if m.pc == mmc1.GAME_RESET:
            break
        m.step()
    if m.pc != mmc1.GAME_RESET or m.mmc1_control != 0x0E:
        raise SystemExit("mmc1: reset code did not set up the MMC1")
    for site in mmc1.BANK_WRITES:
        bank = rng.randrange(15)
        m.pc, m.a, m.x, m.y = site, bank, rng.randrange(256), rng.randrange(256)
        m.set_flags(rng.randrange(256))
        before = (m.a, m.x, m.y, m.flags(), m.s)
        for _ in range(60):
            m.step()
            if m.pc == site + 3:
                break
        after = (m.a, m.x, m.y, m.flags(), m.s)
        if m.pc != site + 3 or m.bank != bank or after != before:
            raise SystemExit(f"mmc1: bank switch at ${site:04X} misbehaved")
    print("mmc1 converter and IPS patch: OK")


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
    check_mmc1(rng)
    print("selftest passed")


if __name__ == "__main__":
    main()

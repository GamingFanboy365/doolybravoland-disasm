#!/usr/bin/env python3
"""Disassemble the user's ROM into build/ and reassemble it.

Usage: build.py [ROM] [--out DIR]

ROM defaults to baserom.nes in the repository root. The rebuilt file is
written to <out>/dooly.nes and must match the input byte for byte.
"""

import argparse
import hashlib
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import disasm  # noqa: E402

# SHA-1 of the dump this project is annotated against.
KNOWN_SHA1 = {
    "e3cac40c96e0496db13ff3460bb4ea4dad463116": "Dooly Bravo Land",
}


def assemble(srcdir, out_name):
    subprocess.run(["ca65", "-o", "main.o", "main.s"], cwd=srcdir, check=True)
    subprocess.run(["ld65", "-C", "link.cfg", "-o", out_name, "main.o"],
                   cwd=srcdir, check=True)
    return os.path.join(srcdir, out_name)


def build(rom_path, outdir, labels, ram, entries=None, quiet=False):
    data = open(rom_path, "rb").read()
    an = disasm.analyse(data, labels, ram, entries)
    srcdir = os.path.join(outdir, "src")
    disasm.Writer(an).write(srcdir)
    out = assemble(srcdir, os.path.join(os.path.abspath(outdir), "dooly.nes"))
    rebuilt = open(out, "rb").read()
    if rebuilt != data:
        diff = next(i for i in range(min(len(data), len(rebuilt)))
                    if data[i] != rebuilt[i]) if len(data) == len(rebuilt) else "size"
        raise SystemExit(f"MISMATCH: rebuilt ROM differs from input (first diff at {diff})")
    if not quiet:
        sha = hashlib.sha1(data).hexdigest()
        print(f"OK: {out} matches the input ({KNOWN_SHA1.get(sha, 'unknown dump')}, sha1 {sha})")
    return an


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("rom", nargs="?", default=os.path.join(HERE, "baserom.nes"))
    ap.add_argument("--out", default=os.path.join(HERE, "build"))
    args = ap.parse_args()
    if not os.path.exists(args.rom):
        raise SystemExit(f"{args.rom} not found: supply your own ROM (see README)")
    sha = hashlib.sha1(open(args.rom, "rb").read()).hexdigest()
    if sha not in KNOWN_SHA1:
        print(f"warning: sha1 {sha} is not the known dump; labels may not fit",
              file=sys.stderr)
    build(args.rom, args.out,
          os.path.join(HERE, "annotations", "labels.txt"),
          os.path.join(HERE, "annotations", "ram.txt"),
          os.path.join(HERE, "annotations", "entries.txt"))


if __name__ == "__main__":
    main()

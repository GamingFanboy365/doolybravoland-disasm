#!/usr/bin/env python3
"""Measure how much of the disassembly is named and write it into README.md.

Usage: progress.py [ROM] [--check]

Counts come from the same analysis the disassembler runs, so they need the
ROM. The table is written between the progress markers in README.md;
--check only prints it.
"""

import argparse
import os
import re
import sys

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(HERE, "tools"))

import disasm  # noqa: E402

START, END = "<!-- progress:start -->", "<!-- progress:end -->"


def measure(an):
    rom = an.rom
    subs = an.jsr_targets
    code = {k for k, c in an.auto.items()
            if an.kind[k[0]][k[1] - rom.base(k[0])] == 1}
    data = {k for k, c in an.auto.items() if c == "dat"} - code
    named = set(an.names)
    # A reference into a described block (e.g. `lda Table+1,x` for the high
    # bytes of a pointer table) is written as Name+offset, so it is named.
    named |= {k for k in data if an.block_of(*k)}
    ram_named = set()
    for r in an.ram:
        ram_named.update(range(r.addr, r.addr + r.size))
    ram = {a for a in an.ram_refs if a < 0x0800}
    code_bytes = sum(1 for b in range(rom.nbanks) for k in an.kind[b] if k)
    known = [bytearray(1 if k else 0 for k in an.kind[b]) for b in range(rom.nbanks)]
    for lab in an.labels_in:
        if lab.kind in ("data", "words", "jumptable", "handlers"):
            start = lab.addr - rom.base(lab.bank)
            size = lab.count * (1 if lab.kind == "data" else 2)
            known[lab.bank][start:start + size] = bytes([1]) * size
    known_bytes = sum(sum(k) for k in known)
    blocks = [lab for lab in an.labels_in if lab.kind in ("data", "words", "jumptable", "handlers")]
    total = rom.nbanks * disasm.BANK_SIZE
    return [
        ("Subroutines (JSR targets) named", len(subs & named), len(subs)),
        ("Code labels named", len(code & named), len(code)),
        ("Data labels named", len(data & named), len(data)),
        ("RAM addresses named", len(ram & ram_named), len(ram)),
        ("Data blocks/tables described", len(blocks), None),
        ("PRG bytes that are code (most of the ROM is data)", code_bytes, total),
        ("PRG bytes identified (traced code or a described data block)", known_bytes, total),
    ]


def table(rows):
    out = ["| Measure | Done | Total | % |", "|---|---:|---:|---:|"]
    for name, done, tot in rows:
        if tot:
            out.append(f"| {name} | {done} | {tot} | {100 * done / tot:.1f}% |")
        else:
            out.append(f"| {name} | {done} | - | - |")
    out.append("")
    out.append("Measured by `tools/progress.py`; do not edit by hand.")
    return "\n".join(out)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("rom", nargs="?", default=os.path.join(HERE, "baserom.nes"))
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    an = disasm.analyse(open(args.rom, "rb").read(),
                        os.path.join(HERE, "annotations", "labels.txt"),
                        os.path.join(HERE, "annotations", "ram.txt"),
                        os.path.join(HERE, "annotations", "entries.txt"))
    text = table(measure(an))
    if args.check:
        print(text)
        return
    path = os.path.join(HERE, "README.md")
    readme = open(path, encoding="utf-8").read()
    pat = re.compile(re.escape(START) + ".*?" + re.escape(END), re.S)
    if not pat.search(readme):
        raise SystemExit("README.md has no progress markers")
    readme = pat.sub(lambda m: f"{START}\n{text}\n{END}", readme)
    open(path, "w", encoding="utf-8").write(readme)
    print(text)


if __name__ == "__main__":
    main()

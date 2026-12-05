#!/usr/bin/env python3
"""Run the user's ROM in a minimal NES model and log the code it executes.

Usage: trace.py ROM [--frames N] [--input SCRIPT] [--out FILE] [--entries FILE]

The model is just enough for this game: an official-opcode 6502, 2 KiB of
RAM, the game's bank register (any write to $8000-$FFFF selects the bank at
$8000, the last bank is fixed at $C000) or an MMC1 when the header says
mapper 1 (for ROMs made by tools/mmc1.py), a PPU stub
that keeps VRAM/OAM writes harmless and raises vblank and NMI once per frame,
and one controller fed from an input script. There is no rendering and no
sound; timing is per instruction, not per cycle.

The output lists every (bank, address) that ran as an instruction and every
indirect jump seen with its target. --entries writes the targets of indirect
jumps (and code first reached through them) as annotation entry points.

Input script: whitespace-separated steps "FRAMES:BUTTONS", where BUTTONS is
any of A B s(elect) S(tart) U D L R or - for none, e.g. "120:- 4:S 60:- 4:S".
After the script ends, a deterministic pseudo-random input is used.
"""

import argparse
import os
import random
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from opcodes import OPCODES, MODE_LEN  # noqa: E402

CYCLES_PER_FRAME = 29781
VBLANK_CYCLES = 2273

# Base cycle counts for official opcodes (page-cross penalties ignored).
_CYC = {
    "imp": 2, "acc": 2, "imm": 2, "zp": 3, "zpx": 4, "zpy": 4, "abs": 4,
    "abx": 4, "aby": 4, "izx": 6, "izy": 5, "ind": 5, "rel": 3,
}
_RMW = {"asl", "lsr", "rol", "ror", "inc", "dec"}

BUTTON_BITS = {"A": 0x80, "B": 0x40, "s": 0x20, "S": 0x10,
               "U": 0x08, "D": 0x04, "L": 0x02, "R": 0x01}


class Machine:
    def __init__(self, rom):
        if rom[:4] != b"NES\x1a":
            raise ValueError("not an iNES file")
        self.nbanks = rom[4]
        self.prg = rom[16:16 + self.nbanks * 0x4000]
        self.fixed = self.nbanks - 1
        self.mapper = (rom[6] >> 4) | (rom[7] & 0xF0)
        self.ram = bytearray(0x800)
        self.bank = 0              # bank at $8000-$BFFF
        self.hi_bank = self.fixed  # bank at $C000-$FFFF
        self.mmc1_shift = self.mmc1_count = 0
        self.mmc1_control = 0x0C   # MMC1 power-on: last bank fixed at $C000
        self.mmc1_prg = 0
        self.a = self.x = self.y = 0
        self.s = 0xFD
        self.c = self.z = self.i = self.d = self.v = self.n = 0
        self.i = 1
        self.vblank = 0
        self.nmi_enable = 0
        self.ppu_latch = 0
        self.ppu_addr = 0
        self.joy_state = 0
        self.joy_shift = 0
        self.joy_strobe = 0
        self.cycles = 0
        self.pc = self.read16(0xFFFC)
        self.executed = set()      # (bank or None for fixed/RAM, addr)
        self.indirect = set()      # ((bank, src), (bank, target))
        self.bank_writes = set()   # values written to the bank register

    # ---- memory ----------------------------------------------------------
    def cur_bank(self, addr):
        if addr >= 0xC000:
            return self.hi_bank
        if addr >= 0x8000:
            return self.bank
        return None

    def read(self, addr):
        if addr < 0x2000:
            return self.ram[addr & 0x7FF]
        if addr >= 0xC000:
            return self.prg[self.hi_bank * 0x4000 + addr - 0xC000]
        if addr >= 0x8000:
            return self.prg[self.bank * 0x4000 + addr - 0x8000]
        if addr < 0x4000:
            reg = addr & 7
            if reg == 2:
                v = self.vblank << 7
                self.vblank = 0
                self.ppu_latch = 0
                return v
            return 0
        if addr == 0x4016:
            bit = self.joy_shift >> 7 & 1
            if not self.joy_strobe:
                self.joy_shift = (self.joy_shift << 1) & 0xFF | 1
            return 0x40 | bit
        return 0

    def write(self, addr, v):
        if addr < 0x2000:
            self.ram[addr & 0x7FF] = v
        elif addr >= 0x8000:
            if self.mapper == 1:
                self.mmc1_write(addr, v)
            else:
                self.bank = v % self.nbanks
                self.bank_writes.add(v)
        elif addr < 0x4000:
            reg = addr & 7
            if reg == 0:
                self.nmi_enable = v >> 7
        elif addr == 0x4014:
            self.cycles += 513
        elif addr == 0x4016:
            self.joy_strobe = v & 1
            if self.joy_strobe:
                self.joy_shift = self.joy_state

    def mmc1_write(self, addr, v):
        if v & 0x80:
            self.mmc1_shift = self.mmc1_count = 0
            self.mmc1_control |= 0x0C
        else:
            self.mmc1_shift |= (v & 1) << self.mmc1_count
            self.mmc1_count += 1
            if self.mmc1_count < 5:
                return
            reg = (addr >> 13) & 3
            if reg == 0:
                self.mmc1_control = self.mmc1_shift
            elif reg == 3:
                self.mmc1_prg = self.mmc1_shift & 0x0F
                self.bank_writes.add(self.mmc1_prg)
            self.mmc1_shift = self.mmc1_count = 0
        mode = (self.mmc1_control >> 2) & 3
        if mode < 2:
            self.bank = (self.mmc1_prg & 0x0E) % self.nbanks
            self.hi_bank = self.bank + 1
        elif mode == 2:
            self.bank, self.hi_bank = 0, self.mmc1_prg % self.nbanks
        else:
            self.bank, self.hi_bank = self.mmc1_prg % self.nbanks, self.fixed

    def read16(self, addr):
        return self.read(addr) | self.read((addr + 1) & 0xFFFF) << 8

    def push(self, v):
        self.ram[0x100 + self.s] = v
        self.s = (self.s - 1) & 0xFF

    def pull(self):
        self.s = (self.s + 1) & 0xFF
        return self.ram[0x100 + self.s]

    def flags(self, b=0):
        return (self.n << 7 | self.v << 6 | 0x20 | b << 4 | self.d << 3
                | self.i << 2 | self.z << 1 | self.c)

    def set_flags(self, p):
        self.n, self.v = p >> 7 & 1, p >> 6 & 1
        self.d, self.i, self.z, self.c = p >> 3 & 1, p >> 2 & 1, p >> 1 & 1, p & 1

    def nz(self, v):
        self.z = int(v == 0)
        self.n = v >> 7
        return v

    def nmi(self):
        self.push(self.pc >> 8)
        self.push(self.pc & 0xFF)
        self.push(self.flags())
        self.i = 1
        self.pc = self.read16(0xFFFA)
        self.cycles += 7

    # ---- execution -------------------------------------------------------
    def step(self):
        pc = self.pc
        op = self.read(pc)
        ent = OPCODES.get(op)
        if ent is None:
            raise RuntimeError(f"undocumented opcode ${op:02X} at "
                               f"{self.cur_bank(pc)}:{pc:04X}")
        m, mode = ent
        self.executed.add((self.cur_bank(pc), pc))
        length = MODE_LEN[mode]
        self.cycles += _CYC[mode] + (2 if m in _RMW and mode != "acc" else 0)
        b1 = self.read((pc + 1) & 0xFFFF) if length > 1 else 0
        b2 = self.read((pc + 2) & 0xFFFF) if length > 2 else 0
        self.pc = (pc + length) & 0xFFFF
        addr = None
        if mode == "imm":
            addr = -1
        elif mode == "zp":
            addr = b1
        elif mode == "zpx":
            addr = (b1 + self.x) & 0xFF
        elif mode == "zpy":
            addr = (b1 + self.y) & 0xFF
        elif mode == "abs":
            addr = b1 | b2 << 8
        elif mode == "abx":
            addr = ((b1 | b2 << 8) + self.x) & 0xFFFF
        elif mode == "aby":
            addr = ((b1 | b2 << 8) + self.y) & 0xFFFF
        elif mode == "izx":
            p = (b1 + self.x) & 0xFF
            addr = self.ram[p] | self.ram[(p + 1) & 0xFF] << 8
        elif mode == "izy":
            addr = ((self.ram[b1] | self.ram[(b1 + 1) & 0xFF] << 8) + self.y) & 0xFFFF
        elif mode == "ind":
            p = b1 | b2 << 8
            addr = self.read(p) | self.read((p & 0xFF00) | ((p + 1) & 0xFF)) << 8

        def val():
            return b1 if addr == -1 else self.read(addr)

        if m == "lda":
            self.a = self.nz(val())
        elif m == "ldx":
            self.x = self.nz(val())
        elif m == "ldy":
            self.y = self.nz(val())
        elif m == "sta":
            self.write(addr, self.a)
        elif m == "stx":
            self.write(addr, self.x)
        elif m == "sty":
            self.write(addr, self.y)
        elif mode == "rel":
            cond = {"bpl": not self.n, "bmi": self.n, "bvc": not self.v,
                    "bvs": self.v, "bcc": not self.c, "bcs": self.c,
                    "bne": not self.z, "beq": self.z}[m]
            if cond:
                self.pc = (self.pc + (b1 - 256 if b1 & 0x80 else b1)) & 0xFFFF
        elif m == "jmp":
            if mode == "ind":
                self.indirect.add(((self.cur_bank(pc), pc), (self.cur_bank(addr), addr)))
            self.pc = addr
        elif m == "jsr":
            ret = (pc + 2) & 0xFFFF
            self.push(ret >> 8)
            self.push(ret & 0xFF)
            self.pc = addr
            self.cycles += 2
        elif m == "rts":
            lo = self.pull()
            self.pc = ((self.pull() << 8 | lo) + 1) & 0xFFFF
            self.cycles += 4
        elif m == "rti":
            self.set_flags(self.pull())
            lo = self.pull()
            self.pc = self.pull() << 8 | lo
            self.cycles += 4
        elif m in ("adc", "sbc"):
            v = val()
            if m == "sbc":
                v ^= 0xFF
            r = self.a + v + self.c
            self.v = int(((self.a ^ r) & (v ^ r) & 0x80) != 0)
            self.c = r >> 8
            self.a = self.nz(r & 0xFF)
        elif m in ("and", "ora", "eor"):
            v = val()
            self.a = self.nz(self.a & v if m == "and" else
                             self.a | v if m == "ora" else self.a ^ v)
        elif m in ("cmp", "cpx", "cpy"):
            r = {"cmp": self.a, "cpx": self.x, "cpy": self.y}[m] - val()
            self.c = int(r >= 0)
            self.nz(r & 0xFF)
        elif m == "bit":
            v = val()
            self.z = int(self.a & v == 0)
            self.n, self.v = v >> 7, v >> 6 & 1
        elif m in _RMW:
            v = self.a if mode == "acc" else self.read(addr)
            if m == "asl":
                self.c, v = v >> 7, (v << 1) & 0xFF
            elif m == "lsr":
                self.c, v = v & 1, v >> 1
            elif m == "rol":
                v, self.c = ((v << 1) | self.c) & 0xFF, v >> 7
            elif m == "ror":
                v, self.c = (v >> 1) | self.c << 7, v & 1
            elif m == "inc":
                v = (v + 1) & 0xFF
            else:
                v = (v - 1) & 0xFF
            self.nz(v)
            if mode == "acc":
                self.a = v
            else:
                self.write(addr, v)
        elif m == "inx":
            self.x = self.nz((self.x + 1) & 0xFF)
        elif m == "iny":
            self.y = self.nz((self.y + 1) & 0xFF)
        elif m == "dex":
            self.x = self.nz((self.x - 1) & 0xFF)
        elif m == "dey":
            self.y = self.nz((self.y - 1) & 0xFF)
        elif m == "tax":
            self.x = self.nz(self.a)
        elif m == "tay":
            self.y = self.nz(self.a)
        elif m == "txa":
            self.a = self.nz(self.x)
        elif m == "tya":
            self.a = self.nz(self.y)
        elif m == "tsx":
            self.x = self.nz(self.s)
        elif m == "txs":
            self.s = self.x
        elif m == "pha":
            self.push(self.a)
        elif m == "php":
            self.push(self.flags(1))
        elif m == "pla":
            self.a = self.nz(self.pull())
        elif m == "plp":
            self.set_flags(self.pull())
        elif m == "clc":
            self.c = 0
        elif m == "sec":
            self.c = 1
        elif m == "cli":
            self.i = 0
        elif m == "sei":
            self.i = 1
        elif m == "cld":
            self.d = 0
        elif m == "sed":
            self.d = 1
        elif m == "clv":
            self.v = 0
        elif m == "nop":
            pass
        elif m == "brk":
            raise RuntimeError(f"BRK at {self.cur_bank(pc)}:{pc:04X}")

    def run_frame(self, buttons):
        """Run one frame: vblank (with NMI if enabled), then the rest."""
        self.joy_state = buttons
        self.vblank = 1
        if self.nmi_enable:
            self.nmi()
        end = self.cycles + CYCLES_PER_FRAME
        vb_end = self.cycles + VBLANK_CYCLES
        while self.cycles < end:
            if self.cycles >= vb_end:
                self.vblank = 0
                vb_end = end + 1
            self.step()


def parse_script(text):
    steps = []
    for tok in text.split():
        frames, _, btn = tok.partition(":")
        mask = 0
        for ch in btn:
            if ch != "-":
                mask |= BUTTON_BITS[ch]
        steps.append((int(frames), mask))
    return steps


def inputs(script, seed):
    for frames, mask in script:
        for _ in range(frames):
            yield mask
    rng = random.Random(seed)
    while True:
        mask = rng.choice([0, 0x80, 0x40, 0x01, 0x02, 0x81, 0x82, 0x08, 0x04, 0x01, 0x01, 0x81])
        for _ in range(rng.randrange(4, 40)):
            yield mask


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("rom")
    ap.add_argument("--frames", type=int, default=3600)
    ap.add_argument("--input", default="")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--out")
    ap.add_argument("--entries")
    args = ap.parse_args()
    mc = Machine(open(args.rom, "rb").read())
    feed = inputs(parse_script(args.input), args.seed)
    err = None
    try:
        for _ in range(args.frames):
            mc.run_frame(next(feed))
    except RuntimeError as e:
        err = str(e)
    if args.out:
        with open(args.out, "w") as fh:
            for b, a in sorted(mc.executed, key=lambda k: (k[0] is None, k[0] or 0, k[1])):
                fh.write(f"{'R' if b is None else format(b, 'X')}:{a:04X}\n")
    for (sb, sa), (tb, ta) in sorted(mc.indirect, key=str):
        print(f"indirect jmp at {sb:X}:{sa:04X} -> {tb:X}:{ta:04X}")
    print(f"banks written: {sorted(mc.bank_writes)}")
    print(f"{len(mc.executed)} distinct instruction addresses executed")
    if err:
        print(f"stopped early: {err}")
    if args.entries:
        n = update_entries(open(args.rom, "rb").read(), mc.executed, args.entries)
        print(f"{args.entries}: {n} entry points")


def update_entries(rom_bytes, executed, path):
    """Add to the entries file the fewest entry points that let the static
    tracer reach every executed ROM instruction. Existing entries are kept."""
    import annotations
    import disasm
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    labels = os.path.join(here, "annotations", "labels.txt")
    ram = os.path.join(here, "annotations", "ram.txt")
    entries = set(annotations.load_entries(path))
    rom_exec = {(b, a) for b, a in executed if b is not None}
    while True:
        rom = disasm.Rom(rom_bytes)
        lab, com = annotations.load_labels(labels)
        an = disasm.Analysis(rom, lab, com, annotations.load_ram(ram),
                             sorted(entries)).run()
        missing = {(b, a) for b, a in rom_exec
                   if an.kind[b][a - rom.base(b)] != 1}
        if not missing:
            break
        heads = set()
        for b, a in missing:
            # skip ones that simply follow another missing instruction
            prev = [(b, a - k) for k in (1, 2, 3) if (b, a - k) in missing]
            follows = False
            for pb, pa in prev:
                ins = an.decode(pb, pa)
                if ins and pa + ins.length == a:
                    follows = True
            if not follows:
                heads.add((b, a))
        entries |= heads
    with open(path, "w") as fh:
        fh.write("# Code entry points not reachable by static tracing, found by\n")
        fh.write("# running the game with tools/trace.py. <bank>:<addr>, one per line.\n")
        for b, a in sorted(entries):
            fh.write(f"{b:X}:{a:04X}\n")
    return len(entries)

if __name__ == "__main__":
    main()

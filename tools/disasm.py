#!/usr/bin/env python3
"""Generate ca65 assembly for the game from a user-supplied ROM.

Usage: disasm.py ROM OUTDIR [--labels FILE] [--ram FILE]

The ROM is an iNES file with 16 KiB PRG banks and CHR-RAM. The last bank is
fixed at $C000-$FFFF; every other bank is switched in at $8000-$BFFF by
writing its number to $8000. The output reassembles to the same bytes.

Code is found by recursive descent from the CPU vectors and from entry points
in the annotations. While tracing the fixed bank the tool follows simple bank
switches (an immediate load followed by a store to $8000) so calls into
$8000-$BFFF can be traced in the right bank. Everything not reached as code
is emitted as data bytes.
"""

import argparse
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from opcodes import OPCODES, MODE_LEN, ENDS_FLOW, STORES  # noqa: E402
import annotations  # noqa: E402

BANK_SIZE = 0x4000
BANK_REG = 0x8000

HW_REGS = {
    0x2000: "PPUCTRL", 0x2001: "PPUMASK", 0x2002: "PPUSTATUS",
    0x2003: "OAMADDR", 0x2004: "OAMDATA", 0x2005: "PPUSCROLL",
    0x2006: "PPUADDR", 0x2007: "PPUDATA",
    0x4000: "SQ1_VOL", 0x4001: "SQ1_SWEEP", 0x4002: "SQ1_LO", 0x4003: "SQ1_HI",
    0x4004: "SQ2_VOL", 0x4005: "SQ2_SWEEP", 0x4006: "SQ2_LO", 0x4007: "SQ2_HI",
    0x4008: "TRI_LINEAR", 0x400A: "TRI_LO", 0x400B: "TRI_HI",
    0x400C: "NOISE_VOL", 0x400E: "NOISE_LO", 0x400F: "NOISE_HI",
    0x4010: "DMC_FREQ", 0x4011: "DMC_RAW", 0x4012: "DMC_START",
    0x4013: "DMC_LEN", 0x4014: "OAMDMA", 0x4015: "SND_CHN",
    0x4016: "JOY1", 0x4017: "JOY2",
}

# Instructions that leave the accumulator alone.
_KEEP_A = {"sta", "stx", "sty", "ldx", "ldy", "inx", "iny", "dex", "dey",
           "tax", "tay", "clc", "sec", "cld", "sed", "cli", "sei", "clv",
           "cmp", "cpx", "cpy", "bit", "pha", "php", "nop", "txs", "tsx",
           "bpl", "bmi", "bvc", "bvs", "bcc", "bcs", "bne", "beq"}
# Instructions that leave Z and N alone.
_KEEP_ZN = {"sta", "stx", "sty", "clc", "sec", "cld", "sed", "cli", "sei",
            "clv", "nop", "pha", "php", "txs"}
# Instructions that leave the carry alone.
_KEEP_C = {"lda", "ldx", "ldy", "sta", "stx", "sty", "inc", "dec", "inx",
           "iny", "dex", "dey", "and", "ora", "eor", "tax", "tay", "txa",
           "tya", "tsx", "txs", "pha", "php", "pla", "bit", "nop", "cld",
           "sed", "cli", "sei", "clv"}


class Rom:
    def __init__(self, data):
        if data[:4] != b"NES\x1a":
            raise ValueError("not an iNES file")
        self.header = data[:16]
        self.nbanks = data[4]
        if data[5] != 0:
            raise ValueError("expected a CHR-RAM ROM (no CHR banks)")
        if data[6] & 0x04:
            raise ValueError("trainer not supported")
        size = 16 + self.nbanks * BANK_SIZE
        if len(data) != size:
            raise ValueError(f"size {len(data)} != expected {size}")
        self.prg = data[16:]
        self.fixed = self.nbanks - 1

    def base(self, bank):
        return 0xC000 if bank == self.fixed else 0x8000

    def in_bank(self, bank, addr):
        b = self.base(bank)
        return b <= addr < b + BANK_SIZE

    def byte(self, bank, addr):
        return self.prg[bank * BANK_SIZE + addr - self.base(bank)]

    def bank_name(self, bank):
        return "F" if bank == self.fixed else f"{bank:02X}"


class Insn:
    __slots__ = ("addr", "op", "mnem", "mode", "length", "operand")

    def __init__(self, addr, op, mnem, mode, length, operand):
        self.addr, self.op, self.mnem, self.mode = addr, op, mnem, mode
        self.length, self.operand = length, operand

    def target(self):
        """Address an operand refers to (branch target for rel)."""
        if self.mode == "rel":
            off = self.operand - 256 if self.operand >= 128 else self.operand
            return self.addr + 2 + off
        return self.operand


class Analysis:
    def __init__(self, rom, labels=(), comments=None, ram=(), entries=()):
        self.rom = rom
        self.entries_in = list(entries)
        self.labels_in = list(labels)
        self.comments = comments or {}
        self.ram = list(ram)
        n = rom.nbanks
        # Per bank: offset -> Insn for instruction starts.
        self.insns = [dict() for _ in range(n)]
        # Per bank: bytearray, 0 = data, 1 = insn start, 2 = insn body.
        self.kind = [bytearray(BANK_SIZE) for _ in range(n)]
        self.forced_data = [bytearray(BANK_SIZE) for _ in range(n)]
        # (bank, addr) -> auto label class ('sub' > 'loc' > 'dat').
        self.auto = {}
        self.names = {}          # (bank, addr) -> annotated name
        self.label_at = {}       # (bank, addr) -> annotations.Label
        self.tables = {}         # (bank, addr) -> (count, target bank)
        self.jsr_targets = set()
        self.unresolved = set()  # fixed-bank refs into $8000-$BFFF, bank unknown
        self.ram_refs = set()
        # (addr) -> bank known to be at $8000 when this fixed-bank insn runs
        self.ctx_bank = {}

    # ---- label bookkeeping -------------------------------------------------
    _RANK = {"dat": 0, "loc": 1, "sub": 2}

    def want_label(self, bank, addr, cls):
        key = (bank, addr)
        old = self.auto.get(key)
        if old is None or self._RANK[cls] > self._RANK[old]:
            self.auto[key] = cls

    def resolve_bank(self, from_bank, cur_bank, addr):
        """Which bank a ROM address seen from code in from_bank refers to."""
        rom = self.rom
        if addr >= 0xC000:
            return rom.fixed
        if addr < 0x8000:
            return None
        if from_bank != rom.fixed:
            return from_bank
        return cur_bank

    # ---- decoding ----------------------------------------------------------
    def decode(self, bank, addr):
        rom = self.rom
        if not rom.in_bank(bank, addr):
            return None
        op = rom.byte(bank, addr)
        if op not in OPCODES:
            return None
        mnem, mode = OPCODES[op]
        length = MODE_LEN[mode]
        if not rom.in_bank(bank, addr + length - 1):
            return None
        operand = None
        if length == 2:
            operand = rom.byte(bank, addr + 1)
        elif length == 3:
            operand = rom.byte(bank, addr + 1) | rom.byte(bank, addr + 2) << 8
        return Insn(addr, op, mnem, mode, length, operand)

    def _claim(self, bank, ins):
        off = ins.addr - self.rom.base(bank)
        k = self.kind[bank]
        fd = self.forced_data[bank]
        for i in range(ins.length):
            if k[off + i] != 0 or fd[off + i]:
                return False
        k[off] = 1
        for i in range(1, ins.length):
            k[off + i] = 2
        self.insns[bank][off] = ins
        return True

    # ---- tracing -----------------------------------------------------------
    def trace(self, entries):
        """entries: iterable of (bank, addr). Traces with unknown state."""
        work = [(b, a, (None, None, None, None)) for b, a in entries]
        rom = self.rom
        while work:
            bank, addr, state = work.pop()
            known_a, cur_bank, zn, carry = state
            while True:
                if not rom.in_bank(bank, addr):
                    break
                off = addr - rom.base(bank)
                if self.kind[bank][off] == 1:
                    break                       # already traced
                ins = self.decode(bank, addr)
                if ins is None or not self._claim(bank, ins):
                    break
                m, mode = ins.mnem, ins.mode
                if bank == rom.fixed and cur_bank is not None:
                    self.ctx_bank[addr] = cur_bank
                nxt = addr + ins.length
                fall = m not in ENDS_FLOW
                # references
                if mode == "rel":
                    t = ins.target()
                    taken = True
                    if m in ("beq", "bne") and zn is not None:
                        taken = (zn == 0) == (m == "beq")
                        fall = not taken
                    elif m in ("bmi", "bpl") and zn is not None:
                        taken = bool(zn & 0x80) == (m == "bmi")
                        fall = not taken
                    elif m in ("bcc", "bcs") and carry is not None:
                        taken = (carry == 1) == (m == "bcs")
                        fall = not taken
                    if rom.in_bank(bank, t):
                        self.want_label(bank, t, "loc")
                        if taken:
                            work.append((bank, t, (known_a, cur_bank, None, None)))
                elif m in ("jsr", "jmp") and mode == "abs":
                    t = ins.operand
                    tb = self.resolve_bank(bank, cur_bank, t)
                    if tb is not None:
                        cls = "sub" if m == "jsr" else "loc"
                        self.want_label(tb, t, cls)
                        if m == "jsr":
                            self.jsr_targets.add((tb, t))
                        work.append((tb, t, (None, None if tb != rom.fixed else cur_bank, None, None)))
                    elif 0x8000 <= t < 0xC000:
                        self.unresolved.add(t)
                    if m == "jmp":
                        fall = False
                elif m == "jmp":                # indirect
                    self._data_ref(bank, cur_bank, ins.operand)
                    fall = False
                elif mode in ("abs", "abx", "aby"):
                    t = ins.operand
                    if m in STORES and t >= 0x8000:
                        pass                    # mapper write, not a data ref
                    else:
                        self._data_ref(bank, cur_bank, t)
                elif mode in ("zp", "zpx", "zpy", "izx", "izy"):
                    self.ram_refs.add(ins.operand)
                # bank tracking
                if (m in STORES and mode == "abs" and ins.operand >= 0x8000
                        and bank == rom.fixed):
                    reg = {"sta": known_a}.get(m)
                    if reg is not None and reg < rom.fixed:
                        cur_bank = reg
                    else:
                        cur_bank = None
                # register/flag state for the next instruction
                if m == "lda" and mode == "imm":
                    known_a = ins.operand
                elif m not in _KEEP_A or m == "jsr":
                    known_a = None
                if m in ("lda", "ldx", "ldy") and mode == "imm":
                    zn = ins.operand
                elif m not in _KEEP_ZN:
                    zn = None
                if m == "clc":
                    carry = 0
                elif m == "sec":
                    carry = 1
                elif m not in _KEEP_C:
                    carry = None
                if m == "jsr":
                    zn = carry = None
                if not fall:
                    break
                addr = nxt

    def _data_ref(self, bank, cur_bank, t):
        if t < 0x8000:
            self.ram_refs.add(t)
            return
        tb = self.resolve_bank(bank, cur_bank, t)
        if tb is None:
            self.unresolved.add(t)
            return
        self.want_label(tb, t, "dat")

    # ---- top level ---------------------------------------------------------
    def run(self):
        rom = self.rom
        entries = []
        f = rom.fixed
        for vec in (0xFFFA, 0xFFFC, 0xFFFE):
            t = rom.byte(f, vec) | rom.byte(f, vec + 1) << 8
            if t >= 0xC000:
                entries.append((f, t))
                self.want_label(f, t, "sub")
        # vectors are always data
        for a in range(0xFFFA, 0x10000):
            self.forced_data[f][a - 0xC000] = 1
        for lab in self.labels_in:
            if lab.bank >= rom.nbanks or not rom.in_bank(lab.bank, lab.addr):
                raise ValueError(f"label {lab.name} outside its bank")
            if (lab.bank, lab.addr) in self.names:
                raise ValueError(f"two names for {lab.bank:X}:{lab.addr:04X}")
            self.names[(lab.bank, lab.addr)] = lab.name
            self.label_at[(lab.bank, lab.addr)] = lab
            if lab.kind == "data":
                for i in range(lab.count):
                    if rom.in_bank(lab.bank, lab.addr + i):
                        self.forced_data[lab.bank][lab.addr + i - rom.base(lab.bank)] = 1
            elif lab.kind in ("words", "jumptable", "handlers"):
                n = lab.count * 2
                if not rom.in_bank(lab.bank, lab.addr + n - 1):
                    raise ValueError(f"table {lab.name} runs past its bank")
                for i in range(n):
                    self.forced_data[lab.bank][lab.addr + i - rom.base(lab.bank)] = 1
                tb_default = lab.target_bank if lab.target_bank is not None else lab.bank
                self.tables[(lab.bank, lab.addr)] = (lab.count, tb_default)
                for i in range(lab.count):
                    a = lab.addr + 2 * i
                    t = rom.byte(lab.bank, a) | rom.byte(lab.bank, a + 1) << 8
                    tb = self._table_bank(lab.bank, tb_default, t, i)
                    if tb is None:
                        continue
                    if lab.kind == "jumptable" or (lab.kind == "handlers" and tb == rom.fixed):
                        self.want_label(tb, t, "loc")
                        entries.append((tb, t))
                    elif lab.kind == "handlers":
                        pass        # named only if found as code some other way
                    else:
                        self.want_label(tb, t, "dat")
        for lab in self.labels_in:
            if lab.kind == "code":
                entries.append((lab.bank, lab.addr))
                self.want_label(lab.bank, lab.addr, "loc")
        # Entry points seen executing go first so that no guessed path can
        # claim their bytes.
        seen = [(b, a) for b, a in self.entries_in
                if b < rom.nbanks and rom.in_bank(b, a)]
        for b, a in seen:
            self.want_label(b, a, "loc")
        self.trace(seen)
        self.trace(entries)
        return self

    def _table_bank(self, bank, tb_default, t, i=0):
        rom = self.rom
        if isinstance(tb_default, list):
            tb_default = tb_default[i]
        if t >= 0xC000:
            return rom.fixed
        if 0x8000 <= t < 0xC000 and tb_default < rom.fixed:
            return tb_default
        return None

    # ---- naming ------------------------------------------------------------
    def block_of(self, bank, addr):
        """(name, offset) when addr lies inside a named data block or table
        without being its first byte and has no name of its own."""
        if (bank, addr) in self.names:
            return None
        for lab in self.labels_in:
            if lab.bank != bank or lab.kind not in ("data", "words", "jumptable", "handlers"):
                continue
            size = lab.count * (1 if lab.kind == "data" else 2)
            if lab.addr < addr < lab.addr + size:
                return lab.name, addr - lab.addr
        return None

    def ref_name(self, bank, addr):
        """Text used to refer to an address in an operand."""
        blk = self.block_of(bank, addr)
        if blk:
            return f"{blk[0]}+{blk[1]}"
        return self.label_name(bank, addr)

    def label_name(self, bank, addr):
        key = (bank, addr)
        if key in self.names:
            return self.names[key]
        cls = self.auto.get(key)
        if cls is None:
            return None
        if bank == self.rom.fixed:
            return f"{cls}_{addr:04X}"
        return f"{cls}_{bank:02X}_{addr:04X}"

    def all_label_keys(self):
        return set(self.auto) | set(self.names)


# ---- output ------------------------------------------------------------------

class Writer:
    def __init__(self, an):
        self.an = an
        self.rom = an.rom
        self.ram_exact = {}
        self.ram_range = {}
        for r in an.ram:
            self.ram_exact[r.addr] = r.name
            for k in range(1, r.size):
                self.ram_range[r.addr + k] = f"{r.name}+{k}"

    def sym(self, bank, addr, cur=None):
        """Symbol text for an address used as an operand from code in bank."""
        if addr < 0x8000:
            if addr in self.ram_exact:
                return self.ram_exact[addr]
            if addr in self.ram_range:
                return self.ram_range[addr]
            if addr in HW_REGS:
                return HW_REGS[addr]
            return None
        tb = self.an.resolve_bank(bank, cur, addr)
        if tb is None:
            return None
        return self.an.ref_name(tb, addr)

    def operand_text(self, bank, ins):
        m, mode, v = ins.mnem, ins.mode, ins.operand
        cur = self.an.ctx_bank.get(ins.addr) if bank == self.rom.fixed else None
        if mode in ("imp",):
            return ""
        if mode == "acc":
            return "a"
        if mode == "imm":
            return f"#${v:02X}"
        if mode == "rel":
            return self.an.ref_name(bank, ins.target())
        if mode in ("zp", "zpx", "zpy", "izx", "izy"):
            s = self.sym(bank, v) or f"${v:02X}"
            return {"zp": s, "zpx": f"{s},x", "zpy": f"{s},y",
                    "izx": f"({s},x)", "izy": f"({s}),y"}[mode]
        # absolute forms
        if m in STORES and v >= 0x8000:
            s = "BANK_SELECT" if v == BANK_REG else f"${v:04X}"
        else:
            s = self.sym(bank, v, cur) or f"${v:04X}"
        if mode == "ind":
            return f"({s})"
        force = "a:" if (v < 0x100 and m not in ("jmp", "jsr")) else ""
        s = force + s
        return {"abs": s, "abx": f"{s},x", "aby": f"{s},y"}[mode]

    def branch_ok(self, bank, ins):
        t = ins.target()
        return self.rom.in_bank(bank, t)

    def bank_source(self, bank):
        an, rom = self.an, self.rom
        base = rom.base(bank)
        out = []
        out.append(f"; PRG bank {rom.bank_name(bank)} (${base:04X}-${base + BANK_SIZE - 1:04X})")
        out.append("; Generated by tools/disasm.py - do not edit; change annotations/ instead.")
        out.append("")
        out.append(f'.segment "BANK{bank:02X}"')
        out.append("")
        keys = {k for k in an.all_label_keys() if not an.block_of(*k)}
        # labels that land in the middle of an instruction
        mid = {}
        for (b, a) in keys:
            if b != bank:
                continue
            off = a - base
            if an.kind[bank][off] == 2:
                s = off
                while an.kind[bank][s] != 1:
                    s -= 1
                mid.setdefault(s, []).append(a)
        data_run = []

        def flush():
            for i in range(0, len(data_run), 16):
                chunk = data_run[i:i + 16]
                start = chunk[0][0]
                txt = ",".join(f"${v:02X}" for _, v in chunk)
                out.append(f"        .byte {txt:<64} ; {start:04X}")
            data_run.clear()

        off = 0
        while off < BANK_SIZE:
            addr = base + off
            key = (bank, addr)
            has_label = key in keys and an.kind[bank][off] != 2
            if has_label or key in an.comments or key in an.tables:
                flush()
                lab = an.label_at.get(key)
                if lab is not None and lab.comment:
                    out.append(f"; {lab.comment}")
                for c in an.comments.get(key, []):
                    out.append(f"; {c}")
                if has_label:
                    out.append(f"{an.label_name(bank, addr)}:")
            if key in an.tables and an.kind[bank][off] == 0:
                count, tbd = an.tables[key]
                for i in range(count):
                    a = addr + 2 * i
                    if i and (bank, a) in keys:
                        out.append(f"{an.label_name(bank, a)}:")
                    t = rom.byte(bank, a) | rom.byte(bank, a + 1) << 8
                    tb = an._table_bank(bank, tbd, t, i)
                    if t < 0x8000:
                        s = self.sym(bank, t)
                    else:
                        s = an.ref_name(tb, t) if tb is not None else None
                    out.append(f"        .word {s or f'${t:04X}':<64} ; {a:04X}")
                    if (bank, a + 1) in keys:
                        out.append(f"{an.label_name(bank, a + 1)} := * - 1")
                off += count * 2
                continue
            k = an.kind[bank][off]
            if k == 1:
                flush()
                ins = an.insns[bank][off]
                if ins.mode == "rel" and not self.branch_ok(bank, ins):
                    raw = ",".join(f"${rom.byte(bank, addr + i):02X}" for i in range(ins.length))
                    out.append(f"        .byte {raw:<64} ; {addr:04X} {ins.mnem} out of bank")
                else:
                    txt = f"{ins.mnem} {self.operand_text(bank, ins)}".rstrip()
                    out.append(f"        {txt:<70} ; {addr:04X}")
                for a in mid.get(off, []):
                    back = ins.length - (a - addr)
                    out.append(f"{an.label_name(bank, a)} := * - {back}")
                off += ins.length
                continue
            data_run.append((addr, rom.byte(bank, addr)))
            off += 1
            # keep data rows aligned to 16-byte addresses
            if (addr + 1) % 16 == 0:
                flush()
        flush()
        return "\n".join(out) + "\n"

    def ram_source(self):
        out = ["; RAM and register names (generated from annotations/ram.txt)", ""]
        for a, n in sorted(HW_REGS.items()):
            out.append(f"{n:<16} = ${a:04X}")
        out.append(f"{'BANK_SELECT':<16} = ${BANK_REG:04X}   ; write a PRG bank number here")
        out.append("")
        for r in sorted(self.an.ram, key=lambda r: r.addr):
            w = 2 if r.addr < 0x100 else 4
            notes = [r.comment] if r.comment else []
            if r.size > 1:
                notes.append(f"({r.size} bytes)")
            c = "   ; " + " ".join(notes) if notes else ""
            out.append(f"{r.name:<24} = ${r.addr:0{w}X}{c}")
        return "\n".join(out) + "\n"

    def write(self, outdir):
        rom = self.rom
        os.makedirs(outdir, exist_ok=True)
        files = {}
        files["ram.inc"] = self.ram_source()
        hdr = ",".join(f"${b:02X}" for b in rom.header)
        main = ['; Top-level source. Generated by tools/disasm.py.', '',
                '.setcpu "6502"', '.include "ram.inc"', '',
                '.segment "HEADER"', f'        .byte {hdr}', '']
        for b in range(rom.nbanks):
            name = f"bank{b:02X}.s"
            files[name] = self.bank_source(b)
            main.append(f'.include "{name}"')
        files["main.s"] = "\n".join(main) + "\n"
        mem = ["MEMORY {", "    HDR: start = $0000, size = $0010, fill = yes, file = %O;"]
        seg = ["SEGMENTS {", "    HEADER: load = HDR, type = ro;"]
        for b in range(rom.nbanks):
            mem.append(f"    P{b:02X}: start = ${rom.base(b):04X}, size = $4000, fill = yes, file = %O;")
            seg.append(f"    BANK{b:02X}: load = P{b:02X}, type = ro;")
        files["link.cfg"] = "\n".join(mem + ["}"] + seg + ["}"]) + "\n"
        for name, text in files.items():
            with open(os.path.join(outdir, name), "w", encoding="utf-8") as fh:
                fh.write(text)


def analyse(rom_bytes, labels_path=None, ram_path=None, entries_path=None):
    rom = Rom(rom_bytes)
    labels, comments = annotations.load_labels(labels_path) if labels_path else ([], {})
    ram = annotations.load_ram(ram_path) if ram_path else []
    entries = annotations.load_entries(entries_path) if entries_path else []
    return Analysis(rom, labels, comments, ram, entries).run()


def main():
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("rom")
    ap.add_argument("outdir")
    ap.add_argument("--labels", default=os.path.join(here, "annotations", "labels.txt"))
    ap.add_argument("--ram", default=os.path.join(here, "annotations", "ram.txt"))
    ap.add_argument("--entries", default=os.path.join(here, "annotations", "entries.txt"))
    args = ap.parse_args()
    data = open(args.rom, "rb").read()
    an = analyse(data, args.labels, args.ram, args.entries)
    Writer(an).write(args.outdir)


if __name__ == "__main__":
    main()

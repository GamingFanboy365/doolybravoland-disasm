"""Reader for the project's annotation files.

annotations/labels.txt names ROM addresses. One entry per line:

    <bank>:<addr>  <name>  [kind]  [; comment]
    <bank>:<addr>  ; comment only (placed above that address)

<bank> is the 16 KiB PRG bank as a hex digit (F is the fixed bank at
$C000-$FFFF; 0-E are switched in at $8000-$BFFF). <addr> is the CPU address.

kinds:
    (none)          just give the address a name
    code            an entry point: trace code from here
    data[:N]        N bytes (default 1) of data; never trace code into them
    words:N[:B]     N little-endian pointers; B = bank the pointers point
                    into when they are below $C000 (default: own bank).
                    B may be a comma list giving the bank of each entry,
                    and F means "unknown, leave the value as a number".
    jumptable:N[:B] like words, but the pointers are code and get traced
    handlers:N      code pointers that are only valid for some entries: targets
                    in the fixed bank are traced; targets in the table's own
                    bank get a name only if they are found as code otherwise

annotations/ram.txt names RAM (and other non-ROM) addresses:

    <addr>  <name>  [size]  [; comment]

annotations/entries.txt lists extra code entry points, one <bank>:<addr> per
line, without names. tools/trace.py writes it from addresses the game was
seen executing that static tracing does not reach (code behind jump tables
and pointers).

Blank lines and lines starting with # are ignored everywhere.
"""

import re

_RESERVED = {"a", "x", "y", "z", "s"}


class Label:
    def __init__(self, bank, addr, name, kind, count, target_bank, comment):
        self.bank = bank
        self.addr = addr
        self.name = name
        self.kind = kind            # None, 'code', 'data', 'words', 'jumptable'
        self.count = count
        self.target_bank = target_bank
        self.comment = comment


class Ram:
    def __init__(self, addr, name, size, comment):
        self.addr = addr
        self.name = name
        self.size = size
        self.comment = comment


def _split_comment(line):
    if ";" in line:
        body, comment = line.split(";", 1)
        return body.strip(), comment.strip()
    return line.strip(), None


def _check_name(name, where):
    if not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", name):
        raise ValueError(f"{where}: bad name {name!r}")
    if name.lower() in _RESERVED:
        raise ValueError(f"{where}: reserved name {name!r}")


def load_labels(path):
    labels, comments = [], {}
    seen = set()
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except FileNotFoundError:
        return labels, comments
    for n, raw in enumerate(lines, 1):
        where = f"{path}:{n}"
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        body, comment = _split_comment(raw)
        parts = body.split()
        m = re.fullmatch(r"([0-9A-Fa-f]):([0-9A-Fa-f]{4})", parts[0])
        if not m:
            raise ValueError(f"{where}: expected <bank>:<addr>")
        bank, addr = int(m.group(1), 16), int(m.group(2), 16)
        if len(parts) == 1:
            if comment:
                comments.setdefault((bank, addr), []).append(comment)
            continue
        name = parts[1]
        _check_name(name, where)
        if name in seen:
            raise ValueError(f"{where}: duplicate name {name}")
        seen.add(name)
        kind, count, tbank = None, 1, None
        if len(parts) > 2:
            k = parts[2].split(":")
            kind = k[0]
            if kind not in ("code", "data", "words", "jumptable", "handlers"):
                raise ValueError(f"{where}: unknown kind {kind}")
            if len(k) > 1:
                count = int(k[1], 0)
            if len(k) > 2:
                tbank = [int(x, 16) for x in k[2].split(",")]
                if len(tbank) == 1:
                    tbank = tbank[0]
                elif len(tbank) != count:
                    raise ValueError(f"{where}: {count} entries but {len(tbank)} banks")
        labels.append(Label(bank, addr, name, kind, count, tbank, comment))
    return labels, comments


def load_ram(path):
    out = []
    seen = set()
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except FileNotFoundError:
        return out
    for n, raw in enumerate(lines, 1):
        where = f"{path}:{n}"
        if not raw.strip() or raw.lstrip().startswith("#"):
            continue
        body, comment = _split_comment(raw)
        parts = body.split()
        addr = int(parts[0], 16)
        name = parts[1]
        _check_name(name, where)
        if name in seen:
            raise ValueError(f"{where}: duplicate name {name}")
        seen.add(name)
        size = int(parts[2], 0) if len(parts) > 2 else 1
        out.append(Ram(addr, name, size, comment))
    return out


def load_entries(path):
    out = []
    try:
        lines = open(path, encoding="utf-8").read().splitlines()
    except FileNotFoundError:
        return out
    for n, raw in enumerate(lines, 1):
        body = raw.split("#", 1)[0].strip()
        if not body:
            continue
        m = re.fullmatch(r"([0-9A-Fa-f]):([0-9A-Fa-f]{4})", body)
        if not m:
            raise ValueError(f"{path}:{n}: expected <bank>:<addr>")
        out.append((int(m.group(1), 16), int(m.group(2), 16)))
    return out

#!/usr/bin/env python3
"""relcmp.py - parse and compare Microsoft .REL object files (M80, GEN).

  relcmp.py list  FILE.REL...            modules of the files with their sizes
  relcmp.py cmp   OURS_DIR SHIPPED...    compare OURS_DIR/*.rel with the modules
                                         of the SHIPPED .REL files, by name

Modules in changed-1.44.txt (next to this script) differ on purpose. cmp prints
the reason and how they differ, but doesn't count them as errors.

The comparison is by meaning, not by bit layout: the bytes of each segment,
the relocation of each word, every use of an external symbol (the external
chains are followed), the public symbols with their values and the start
address. ?ORIG? and ?UNIT?, the serial number of the shipped modules, are left
out, because 1.44 has none, and so is C0INIT, which our LCLUSR needs for M80
(see there)."""
import glob, os, sys

SEG = {0: 'abs', 1: 'code', 2: 'data'}      # 3 = the common block selected last
IGNORE = ('?ORIG?', '?UNIT?', 'C0INIT')


class Bits:
    def __init__(self, data):
        self.d, self.p = data, 0

    def get(self, n):
        v = 0
        for _ in range(n):
            if self.p >= 8 * len(self.d):
                raise EOFError
            v = v << 1 | self.d[self.p >> 3] >> (7 - (self.p & 7)) & 1
            self.p += 1
        return v

    def word(self):
        lo = self.get(8)
        return lo | self.get(8) << 8


class Module:
    def __init__(self):
        self.name = ''
        self.mem = {}       # (seg, addr) -> byte, or ('w', seg, value) + None
        self.publics = {}
        self.chains = []    # (name, seg, addr)
        self.offsets = {}   # (seg, addr) -> offset added to the word there
        self.size = {}
        self.other = []     # link items this tool doesn't interpret
        self.ext = {}       # (seg, addr) -> name, after resolve()

    def resolve(self):
        for name, seg, addr in self.chains:
            seen = set()
            while (seg, addr) != ('abs', 0):
                if (seg, addr) in seen or (seg, addr) not in self.mem:
                    self.other.append(('broken chain', name, seg, addr))
                    break
                seen.add((seg, addr))
                w = self.mem[seg, addr]
                if isinstance(w, tuple):
                    nxt = w[1], w[2]
                else:
                    nxt = 'abs', w | self.mem[seg, addr + 1] << 8
                self.ext[seg, addr] = name
                self.mem[seg, addr] = ('x', name, 0)
                self.mem[seg, addr + 1] = None
                seg, addr = nxt
        for (seg, addr), off in self.offsets.items():
            w = self.mem.get((seg, addr))
            if isinstance(w, tuple) and w[0] == 'x':
                self.mem[seg, addr] = ('x', w[1], w[2] + off & 0xFFFF)
            elif isinstance(w, tuple):
                self.mem[seg, addr] = ('w', w[1], w[2] + off & 0xFFFF)
            else:
                self.other.append(('offset', seg, addr, off))


def parse(data):
    b, mods, m, seg, loc = Bits(data), [], Module(), 'code', 0
    common = None
    while True:
        try:
            if not b.get(1):
                m.mem[seg, loc] = b.get(8)
                loc += 1
                continue
            t = b.get(2)
            if t:
                m.mem[seg, loc] = ('w', SEG.get(t, common), b.word())
                m.mem[seg, loc + 1] = None
                loc += 2
                continue
            c = b.get(4)
            if c == 15:
                return mods
            typ = val = name = None
            if 5 <= c <= 14:
                typ = b.get(2)
                typ = SEG.get(typ, common)
                val = b.word()
            if c <= 7:
                name = ''.join(chr(b.get(8)) for _ in range(b.get(3)))
        except EOFError:
            return mods
        if c == 1:
            common = name
        elif c == 5:
            m.size[name] = val
        elif c == 2:
            m.name = name
        elif c == 6:
            m.chains.append((name, typ, val))
        elif c == 7:
            m.publics[name] = (typ, val)
        elif c == 9:
            m.offsets[seg, loc] = val
        elif c == 8:
            m.offsets[seg, loc] = -val
        elif c == 10:
            m.size['data'] = val
        elif c == 11:
            seg, loc = typ, val
        elif c == 13:
            m.size['code'] = val
        elif c == 14:
            m.start = typ, val          # abs 0 = none
            m.resolve()
            mods.append(m)
            b.p = b.p + 7 & ~7
            m, seg, loc, common = Module(), 'code', 0, None
        elif c != 0:                    # 0 = entry name, only for library search
            m.other.append((c, typ, val, name))


def diff(a, s):
    """Differences between our module a and the shipped module s."""
    out = []
    for k in sorted(set(a.size) | set(s.size)):
        if a.size.get(k, 0) != s.size.get(k, 0):
            out.append(f"{k} size {a.size.get(k, 0)}, shipped {s.size.get(k, 0)}")
    pa = {n: v for n, v in a.publics.items() if n not in IGNORE}
    ps = {n: v for n, v in s.publics.items() if n not in IGNORE}
    for n in sorted(set(pa) | set(ps)):
        if pa.get(n) != ps.get(n):
            f = lambda v: 'none' if v is None else f'{v[0]}+{v[1]:04X}'
            out.append(f'public {n}: {f(pa.get(n))}, shipped {f(ps.get(n))}')
    d = [k for k in sorted(set(a.mem) | set(s.mem)) if a.mem.get(k, '-') != s.mem.get(k, '-')]
    for seg, addr in d[:12]:
        out.append(f'{seg}+{addr:04X}: {a.mem.get((seg, addr), "-")}, shipped {s.mem.get((seg, addr), "-")}')
    if len(d) > 12:
        out.append(f'... {len(d)} different places in all')
    if a.start != s.start:
        out.append('start address {}+{:04X}, shipped {}+{:04X}'.format(*a.start, *s.start))
    if a.other != s.other:
        out.append(f'link items {a.other}, shipped {s.other}')
    return out


def main():
    if len(sys.argv) < 3 or sys.argv[1] not in ('list', 'cmp'):
        sys.exit(__doc__)
    if sys.argv[1] == 'list':
        for f in sys.argv[2:]:
            for m in parse(open(f, 'rb').read()):
                print(f"{os.path.basename(f):14}{m.name:8}code {m.size.get('code', 0):5} "
                      f"data {m.size.get('data', 0):5}  {len(m.publics)} publics"
                      + (f'  {m.other}' if m.other else ''))
        return
    shipped = {}
    for f in sys.argv[3:]:
        for m in parse(open(f, 'rb').read()):
            shipped.setdefault(m.name, []).append((os.path.basename(f), m))
    # by file: DSKTBL.rel and DSKTBLS.rel both hold a module DSKTBL
    ours = {}
    for f in glob.glob(os.path.join(sys.argv[2], '*.[rR][eE][lL]')):
        for m in parse(open(f, 'rb').read()):
            ours[os.path.basename(f)[:-4].upper()] = m
    with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'changed-1.44.txt')) as f:
        changed = dict(line.rstrip().split(None, 1) for line in f if line.strip())
    bad = intended = 0
    covered = set()             # shipped modules that one of ours matches
    for n in sorted(ours):
        name = ours[n].name
        if name not in shipped and name in changed:
            intended += 1
            print(f'{n}: {changed[name]}')
            continue
        if name not in shipped:
            print(f'{n}: no shipped module of this name')
            bad += 1
            continue
        res = [(diff(ours[n], m), f) for f, m in shipped[name]]
        best = min(res, key=lambda r: len(r[0]))
        same = [f for d, f in res if not d]
        covered |= {(name, f) for f in same}
        if best[0]:
            if name in changed:
                intended += 1
                print(f'{n}: changed on purpose: {changed[name]}')
            else:
                bad += 1
                print(f'{n}: DIFFERS from {best[1]}')
            for line in best[0]:
                print('   ', line)
        else:
            print(f'{n}: same ({", ".join(same)})')
    for n in sorted(shipped):
        for f, m in shipped[n]:
            if (n, f) not in covered and n not in changed:
                print(f'{n}: the one in {f} has no matching source')
    print(f'{len(ours) - bad - intended} of {len(ours)} modules match, '
          f'{intended} changed on purpose, {bad} wrong')
    sys.exit(bad != 0)


if __name__ == '__main__':
    main()

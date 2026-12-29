"""Run the same file operations on FATMGR.A (8086) and FATMGR.MAC (Z80), and
compare the results, the FCBs, the records and the disks after each one.

  fatdiff.py DIR [-n STEPS] [-s SEED] [-v] [LAYOUT ...]

DIR has the output of build.sh. Needs mkfs.fat and fsck.fat (dosfstools).
"""
import argparse
import collections
import os
import random
import re
import subprocess
import sys
import tempfile

from machines import DMA, FCBS, I86, NAMES, Disk, Z80

# name: KB, sectors per cluster, FAT bits, root entries, reserved, FATs, sectors per track
LAYOUTS = {
    'floppy': (1440, 1, 12, 224, 1, 2, 18),
    'small': (96, 1, 12, 32, 1, 2, 16),         # gets full
    'fat12': (8192, 8, 12, 512, 1, 2, 64),
    'fat16': (8192, 2, 16, 64, 4, 2, 128),
    'onefat': (6000, 1, 16, 32, 1, 1, 64),      # one FAT, 512-byte clusters
    'big': (262144, 64, 16, 512, 1, 2, 256),    # 32 KB clusters
    'max': (2097000, 64, 16, 512, 1, 2, 256),   # 2 GB. Only if named: takes about 6 GB of memory
}
FILES = [b'A       TXT', b'B       TXT', b'LONGNAMECOM', b'DATA    DAT', b'X          ', b'A       BAK']
WILD = [b'???????????', b'A       ???', b'????????TXT', b'?       ???', b'DATA????DAT']
DIRS = [b'SUB', b'SUB2', b'DEEP.DIR', b'A.TXT']
PATHS = [b'\\', b'..', b'.', b'SUB', b'\\SUB', b'SUB\\SUB2', b'\\SUB\\SUB2', b'/SUB/DEEP.DIR', b'SUB2', b'sub',
         b'C:\\SUB', b'..\\SUB2', b'\\SUB\\', b'NOWHERE', b'\\SUB\\NOWHERE', b'', b'\\A.TXT', b'DEEP.DIR',
         b'SUB\\..\\SUB', b'WAYTOOLONGNAME.TEXT']
HANDLE = b'\x71\xfa'                        # FCB+16 of an open file
TODAY = 17257 + 11688                       # some day in 2027

BUSY = ['OPN'] * 4 + ['MAK'] * 3 + ['CLS'] * 4 + ['DEL', 'REN', 'SFA', 'CFS', 'RSF', 'WSF', 'RRF', 'WRF'] + \
    ['RSF', 'WSF', 'RRF', 'WRF'] * 4 + ['DIR', 'TOF', 'TMF', 'TLR', 'TFR', 'SFL', 'RFL', 'RAV', 'RDM', 'RDD'] + \
    ['T41'] * 5 + ['POS'] * 3 + ['DATE', 'NEXT']


def image(layout):
    kb, spc, bits, root, res, fats, sectrk = LAYOUTS[layout]
    with tempfile.TemporaryDirectory() as t:
        f = os.path.join(t, 'd.img')
        r = subprocess.run(['mkfs.fat', '-C', '-F', str(bits), '-s', str(spc), '-r', str(root), '-R', str(res),
                            '-f', str(fats), '-i', '12345678', '--invariant', '-a', f, str(kb)],
                           capture_output=True, text=True)
        if r.returncode:
            sys.exit(r.stdout + r.stderr)
        return bytearray(open(f, 'rb').read()), sectrk


def fsck(img):
    with tempfile.TemporaryDirectory() as t:
        f = os.path.join(t, 'd.img')
        open(f, 'wb').write(img)
        r = subprocess.run(['fsck.fat', '-n', '-v', f], capture_output=True, text=True)
        return r.returncode, r.stdout


class Differ:
    def __init__(self, d, verbose=False):
        self.i86, self.z80 = I86(os.path.join(d, 'ht86.cmd')), Z80(os.path.join(d, 'htz80.com'))
        self.both = self.i86, self.z80
        self.log = collections.deque(maxlen=40)
        self.where, self.last = {}, 0
        self.every = 0
        self.verbose, self.steps, self.count = verbose, 0, collections.Counter()
        for m in self.both:
            m.setup(3)
        self.date(TODAY, 12, 34, 56)

    def mount(self, drive, layout):
        img, sectrk = image(layout)
        for m in self.both:
            m.mount(drive, Disk(bytearray(img), sectrk))

    def date(self, *a):
        for m in self.both:
            m.date(*a)

    def fail(self, what, a=None, b=None):
        print('\n'.join(self.log))
        print(f'DIFFERENCE after step {self.steps}: {what}')
        if isinstance(a, (bytes, bytearray)):
            n = [i for i in range(len(a)) if a[i] != b[i]]
            print('  8086', a.hex(' ') if len(a) < 200 else a[n[0] & ~31:(n[0] & ~31) + 32].hex(' '))
            print('  Z80 ', b.hex(' ') if len(b) < 200 else b[n[0] & ~31:(n[0] & ~31) + 32].hex(' '))
            print('  at', [hex(i) for i in n[:12]], len(n))
        elif a is not None or b is not None:
            print('  8086', a, '\n  Z80 ', b)
        raise SystemExit(1)

    def same(self, r, fcb=None):
        if r[0] != r[1]:
            self.fail('result', *r)
        if fcb is not None:
            a, b = (m.fcb(fcb) for m in self.both)
            if a != b:
                self.fail(f'FCB {fcb}', a, b)
        a, b = (m.uget(DMA, 640) for m in self.both)
        if a != b:
            self.fail('record', a, b)
        for d, x in self.i86.disks.items():
            y = self.z80.disks[d]
            for n in sorted(x.changed | y.changed):
                a, b = (z.image[n * 512:n * 512 + 512] for z in (x, y))
                if a != b:
                    self.fail(f'drive {d} sector {n}', a, b)
            x.changed.clear()
            y.changed.clear()
        if self.every and self.steps % self.every == 0:
            self.check()
        return r[0]

    def check(self, final=False):
        """fsck.fat. final: everything is closed; if not, files that are being
        written may have other lengths and first clusters"""
        for d, x in self.z80.disks.items():
            rc, out = fsck(x.image)
            if rc and (final or re.search(r'share clusters|[Bb]ad |beyond|Duplicate|free cluster |FATs differ|'
                                          r'Directory|Contains|"\.', out)):
                self.fail(f'fsck.fat, drive {d}: {rc}\n{out}')

    def note(self, *a):
        self.steps += 1
        self.log.append(f'{self.steps}: ' + ' '.join(map(str, a)))
        if self.verbose:
            print(self.log[-1], flush=True)

    def op(self, name, p=0, fcb=0, dma=None, **k):
        """one function on FCB number fcb; dma: contents of the record"""
        self.note(name, 'process', p, 'fcb', fcb, self.get(fcb)[:16], self.get(fcb)[32:].hex(), k)
        r, at = [], self.where.setdefault(fcb, FCBS - 1)
        for m in self.both:
            if dma is not None:
                m.uput(DMA, dma.ljust(640, b'\0'))
            try:
                r.append(m.call(name, p, at, **k))
            except AssertionError as e:
                self.fail(f'{type(m).__name__}: {e!r}')
        self.count[name, r[0] if not isinstance(r[0], tuple) else 0] += 1
        r = self.same(r, at if 'e' not in k else None)
        self.log[-1] += f' -> {r}'
        return r

    def get(self, n):
        return self.i86.fcb(self.where.get(n, FCBS - 1))

    def fcb(self, n, data, new=False):
        """fill FCB number n. new: at another address, as FATMGR.A may take it
        for the file that was opened with an FCB there and not closed"""
        if new or n not in self.where:
            self.last = (self.last + 1) % (FCBS - 1)
            self.where[n] = self.last
        for m in self.both:
            m.fcb(self.where[n], data)

    def t41(self, func, p, drive, d=0, rec=b''):
        self.note('FATDIR', func, 'process', p, 'drive', drive, d, rec)
        try:
            r = [m.t41(func, p, drive, d, rec) for m in self.both]
        except AssertionError as e:
            self.fail(repr(e))
        self.count['T41', func, r[0][0]] += 1
        r = self.same(r)
        self.log[-1] += f' -> {r[0]} {r[2].rstrip(bytes(1))}'
        return r


def newfcb(drive, name, cr=0, ex=0):
    return bytes([drive]) + name + bytes([ex, 0, 0, 0]) + bytes(16) + bytes([cr, 0, 0, 0])


def rand(t, rnd, steps, drives, fs, clean):
    """random operations. fs: number of FCBs for each of the 3 processes"""
    names = {}

    def closeall():
        for n in range(fs * 3):
            if t.get(n)[16:18] == HANDLE:
                t.op('CLS', n // fs, n, cur=names.get(n, drives[0]))

    for _ in range(steps):
        p = rnd.randrange(3)
        n = p * fs + rnd.randrange(fs)
        o = rnd.choice(BUSY)
        if clean and o == 'SFL':
            continue
        cur = rnd.choice(drives)
        user = 0 if rnd.random() < .95 else 3
        k = dict(cur=cur, user=user)
        if o in ('OPN', 'MAK', 'TOF', 'TMF'):
            dr = rnd.choice([0] + [d + 1 for d in drives])
            nm = rnd.choice(FILES) if rnd.random() < .95 else rnd.choice(WILD)
            t.fcb(n, newfcb(dr, nm, 0, 0 if rnd.random() < .9 else rnd.randrange(3)) if clean or rnd.random() < .97
                  else bytes([dr]) + bytes(rnd.choice(b'ab.A\xc1 ') for _ in range(11)) + bytes(24), True)
            t.op(o, p, n, l=rnd.choice([0, 0xFF]) if o == 'TOF' else 0, **k)
            names[n] = cur          # drive 0 in this FCB stays this one
        elif o in ('RSF', 'WSF', 'RRF', 'WRF', 'CLS', 'CFS', 'TLR', 'TFR', 'SFL', 'RFL', 'POS'):
            f = bytearray(t.get(n))
            if not f[1]:
                continue
            if o == 'CLS' and f[16:18] != HANDLE:
                continue            # the Z80 one then writes the lengths of all files
            k['cur'] = names.get(n, drives[0])
            if o in ('RRF', 'WRF') or o == 'POS':
                x = rnd.random()
                r = rnd.randrange(40) if x < .7 else rnd.randrange(700) if x < .98 else rnd.randrange(65536 * 8)
                f[33:36] = r.to_bytes(3, 'little')
                if o == 'POS':
                    f[12], f[14], f[32] = r >> 7 & 31, r >> 12 & 63, r & 127
                t.fcb(n, bytes(f))
            if o == 'POS':
                continue
            if o == 'SFL':
                t.op(o, p, n, dma=rnd.choice([0, 1, 127, 128, 511, 512, 1000, 5000]).to_bytes(4, 'little'), **k)
            else:
                c = rnd.choice([1, 1, 1, 2, 4])
                t.op(o, p, n, dma=rnd.randbytes(640) if o[0] == 'W' else None, count=c, **k)
        elif o in ('DEL', 'SFA', 'REN', 'DIR', 'NEXT'):
            n = fs * 3
            dr = rnd.choice([0] + [d + 1 for d in drives])
            nm = bytearray(rnd.choice(FILES + WILD))
            if o == 'SFA':
                for i in range(11):
                    if rnd.random() < .15 and i in (0, 1, 2, 8, 9, 10):
                        nm[i] |= 0x80
            f = newfcb(dr, bytes(nm))
            if o == 'REN':
                nm = rnd.choice(FILES + [WILD[1]])
                f = f[:16] + b'\0' + nm + bytes(8)
            t.fcb(n, f)
            if o == 'DIR':
                if rnd.random() < .2:
                    f = b'?' + f[1:]
                    t.fcb(n, f)
                r = t.op('SFF', p, n, **k)
                for _ in range(rnd.choice([2, 60])):
                    if r in (None, 0xFF):
                        break
                    r = t.op('SNF', p, n, **k)
            elif o != 'NEXT':
                t.op(o, p, n, **k)
        elif o in ('RAV', 'RDM', 'RDD'):
            if o == 'RDM':              # the Z80 one writes the lengths of open files
                closeall()
                t.fcb(fs * 3, newfcb(cur + 1, b'NOTHERE    '))
                t.op('OPN', p, fs * 3, **k)     # this writes them in both
            t.op(o, p, 0, e=cur, **k)
        elif o == 'DATE':
            t.date(rnd.choice([TODAY, TODAY, 0x8001, 11689, 11688, 31000 + rnd.randrange(9000)]),
                   rnd.randrange(24), rnd.randrange(60), rnd.randrange(60))
        elif o == 'T41':
            fn = rnd.choice([0, 0, 0, 1, 1, 2, 3, 3, 4, 5, 5, 6, 7, 7, 8])
            path = rnd.choice(PATHS)
            if fn == 0:
                t.t41(0, p, cur, 0, path)
            elif fn in (3, 4):
                pre = rnd.choice([b'', b'', b'\\', b'\\SUB\\', b'..\\', b'SUB\\', b'NO\\'])
                t.t41(fn, p, cur, 0, pre + rnd.choice(DIRS))
            elif fn == 5:
                ix, dc = 0, 0xFFFF
                nm, at = rnd.choice(FILES + WILD + [WILD[0]] * 5), rnd.choice([0, 0x10, 0x16, 8, 0x37])
                for _ in range(40):
                    a, _, rec = t.t41(5, p, cur, 0, ix.to_bytes(2, 'little') + bytes([at]) + nm + bytes(8) +
                                      dc.to_bytes(2, 'little'))
                    if a:
                        break
                    ix, dc = int.from_bytes(rec[:2], 'little'), int.from_bytes(rec[22:24], 'little')
            elif fn == 6:
                nm = rnd.choice(FILES + [b'SUB        '])
                t.t41(6, p, cur, rnd.randrange(2), nm + bytes([rnd.randrange(256)]) + bytes(10))
            elif fn == 7:
                def leaf():
                    return rnd.choice([b'', b'', b'\\', b'\\SUB\\', b'SUB\\', b'..\\']) + \
                        rnd.choice(DIRS + [b'A.TXT', b'B.TXT', b'DATA.DAT', b'X', b'LONGNAME.COM'])
                a, b = leaf(), leaf()
                # a directory into itself makes a loop, which the guide forbids
                if any(d in a for d in (b'SUB', b'DEEP')) and a.split(b'\\')[-1] in DIRS[:3]:
                    b = a.rsplit(b'\\', 1)[0] + b'\\' + rnd.choice(DIRS) if b'\\' in a else rnd.choice(DIRS)
                t.t41(7, p, cur, 0, a.ljust(64, b'\0') + b)
            else:
                t.t41(fn, p, cur, rnd.randrange(2) if fn == 2 else 0)
    closeall()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('dir')
    ap.add_argument('-n', type=int, default=3000)
    ap.add_argument('-s', type=int, default=1)
    ap.add_argument('-f', type=int, default=3, help='FCBs of each process')
    ap.add_argument('-c', type=int, default=0, metavar='N', help='run fsck.fat after every N operations')
    ap.add_argument('-v', action='store_true')
    ap.add_argument('layout', nargs='*')
    a = ap.parse_args()
    for lay in a.layout or [x for x in LAYOUTS if x != 'max']:
        t = Differ(a.dir, a.v)
        t.every = a.c
        drives = [2]
        t.mount(2, lay)
        if lay != 'small':
            t.mount(3, 'small')
            drives.append(3)
        # Odd seeds may do what fsck.fat complains about: set a length (this
        # frees or gives no clusters), or make a file with a bad name.
        clean = a.s % 2 == 0
        rand(t, random.Random(a.s), a.n, drives, a.f, clean)
        if clean:
            t.check(True)
        ok = sum(v for k, v in t.count.items() if k[-1] == 0)
        print(f'{lay}, seed {a.s}: {t.steps} operations the same, {ok} of them with result 0; '
              f'stack {t.z80.depth} bytes', flush=True)
        if a.v:
            print(sorted(t.count.items(), key=str))


if __name__ == '__main__':
    main()

"""Long names of Windows on a FAT disk, on both versions: DELETE, RENAME, moves
and RMDIR must take the entries with the long name along with the short entry.

  test_long.py DIR      DIR has the output of build.sh
"""
import random
import struct
import sys

from fatdiff import Differ, fsck, image, newfcb
from machines import Disk

LONG = [('QUARTE~1TXT', 'Quarterly report for the board.txt'), ('NOTES   TXT', 'notes.txt'),
        ('THIRTE~1   ', 'thirteenchars'), ('MAXIMU~1DAT', 'maximum ' + 'x' * 243 + '.dat'),
        ('LETTER~1DOC', 'Letter to somebody.doc'), ('LETTER~2DOC', 'Letter to somebody else.doc')]


def is_(a, b, what):
    if a != b:
        sys.exit(f'{what}: {a!r}, not {b!r}')


def checksum(short):
    s = 0
    for b in short:
        s = ((s & 1) << 7 | s >> 1) + b & 255
    return s


def parts(short, name):
    """the entries of a long name, in the order of the disk"""
    u = list(struct.unpack(f'<{len(name)}H', name.encode('utf-16-le')))
    if len(u) % 13:
        u += [0]
    u += [0xFFFF] * (-len(u) % 13)
    r = []
    for i in range(0, len(u), 13):
        p = [struct.pack(f'<{n}H', *u[i + a:i + a + n]) for a, n in ((0, 5), (5, 6), (11, 2))]
        last = 0x40 if i + 13 >= len(u) else 0
        r.append(bytes([i // 13 + 1 | last]) + p[0] + b'\x0f\0' + bytes([checksum(short)]) + p[1] + b'\0\0' + p[2])
    return r[::-1]


def entry(short, attr=0x20, cluster=0):
    return short + bytes([attr]) + bytes(14) + struct.pack('<HI', cluster, 0)


class Fat16:
    """just enough of a disk: the layout of `image`, FAT16, empty files"""

    def __init__(self, layout):
        self.img, self.sectrk = image(layout)
        spc, res, fats, root, _, _, fatsz = struct.unpack('<BHBHHBH', self.img[13:24])
        self.fats = [(res + i * fatsz) * 512 for i in range(fats)]
        self.root, self.rootn = (res + fats * fatsz) * 512, root
        self.data, self.size = self.root + root * 32, spc * 512
        self.next = 2

    def chain(self, n):
        c = list(range(self.next, self.next + n))
        self.next += n
        for a, b in zip(c, c[1:] + [0xFFFF]):
            for f in self.fats:
                self.img[f + 2 * a:f + 2 * a + 2] = b.to_bytes(2, 'little')
        return c

    def at(self, c):
        return self.data + (c - 2) * self.size

    def fill(self, chain, entries):
        """the entries of a directory; chain None: the root"""
        d = b''.join(entries)
        if chain is None:
            assert len(d) <= self.rootn * 32
            self.img[self.root:self.root + len(d)] = d
        else:
            for i, c in enumerate(chain):
                x = d[i * self.size:(i + 1) * self.size]
                self.img[self.at(c):self.at(c) + len(x)] = x

    def dir(self, parent, entries):
        """a new directory, returns its first cluster"""
        e = [entry(b'.          ', 0x10, self.next), entry(b'..         ', 0x10, parent)] + entries
        c = self.chain(-(-(len(e) + 1) * 32 // self.size))
        self.fill(c, e)
        return c[0]


def files(names, attr=0x20):
    r = []
    for short, name in names:
        r += parts(short.encode(), name) + [entry(short.encode(), attr)]
    return r


def start(fill, layout='onefat'):
    t, f = Differ(sys.argv[1]), Fat16(layout)
    fill(f)
    for m in t.both:
        m.mount(2, Disk(bytearray(f.img), f.sectrk))
    t.f = f
    return t


def entries(t, cluster=0):
    """(short name, long name) of a directory; a long name without its file is an error"""
    f, img, r, long = t.f, t.z80.disks[2].image, [], []
    while True:
        a, n = (f.at(cluster), f.size) if cluster else (f.root, f.rootn * 32)
        for i in range(a, a + n, 32):
            e = bytes(img[i:i + 32])
            if e[0] == 0:
                return r + ([('left', len(long))] if long else [])
            if e[11] == 0x0F and e[0] != 0xE5:
                long.append(e)
                continue
            name = None
            if long:
                if e[0] == 0xE5 or any(x[13] != checksum(e[:11]) for x in long):
                    r.append(('left', len(long)))
                else:
                    u = b''.join(x[1:11] + x[14:26] + x[28:32] for x in long[::-1]).decode('utf-16-le')
                    name = u.split('\0')[0].rstrip('\uffff')
                long = []
            if e[0] != 0xE5 and e[0] != 0x2E:
                r.append((e[:11].decode(), name))
        cluster = int.from_bytes(img[f.fats[0] + 2 * cluster:f.fats[0] + 2 * cluster + 2], 'little') if cluster else 0
        if not 2 <= cluster < 0xFFF8:
            return r


def good(t, want, cluster=0, what=''):
    is_(entries(t, cluster), want, what)
    rc, out = fsck(t.z80.disks[2].image)
    if rc or 'rphan' in out:
        sys.exit(f'{what}: fsck.fat {rc}\n{out}')


def delete(t, name):
    t.fcb(0, newfcb(3, name.encode()))
    return t.op('DEL', 0, 0, cur=2)


def t41(t, func, path, to=b'', p=0):
    return t.t41(func, p, 2, 0, path if not to else path.ljust(64, b'\0') + to)[0]


def test_delete():
    for group in LONG[:3] + LONG[4:], LONG[3:]:     # all of them don't fit in this root
        for short, _ in group:                      # the first is entry 0, and some go over a sector
            t = start(lambda f: f.fill(None, files(group)))
            good(t, group, what='the disk before')
            is_(delete(t, short), 0, 'DELETE')
            good(t, [x for x in group if x[0] != short], what=f'DELETE {short}')


def test_delete_all():
    def fill(f):
        c = f.dir(0, files(LONG) + files([('KEEPIT~1TXT', 'keep it, read-only.txt')], 0x21))
        f.fill(None, parts(b'ADIREC~1   ', 'a directory') + [entry(b'ADIREC~1   ', 0x10, c)])
        f.c = c
    t = start(fill)
    good(t, LONG + [('KEEPIT~1TXT', 'keep it, read-only.txt')], t.f.c, 'the disk before')
    is_(t41(t, 0, b'ADIREC~1'), 0, 'CHDIR')
    is_(delete(t, '???????????'), 0, 'DELETE *.*')
    good(t, [('KEEPIT~1TXT', 'keep it, read-only.txt')], t.f.c, 'DELETE *.*')


def test_rename():
    t = start(lambda f: f.fill(None, files(LONG[:3])))
    t.fcb(0, newfcb(3, b'NOTES   TXT')[:16] + b'\0NEW     TXT' + bytes(8))
    is_(t.op('REN', 0, 0, cur=2), 0, 'RENAME')
    good(t, [LONG[0], ('NEW     TXT', None), LONG[2]], what='RENAME')
    is_(t41(t, 7, b'QUARTE~1.TXT', b'REPORT.TXT'), 0, 'FATDIR 7')
    good(t, [('REPORT  TXT', None), ('NEW     TXT', None), LONG[2]], what='FATDIR 7, same directory')


def test_move():
    def fill(f):
        f.a = f.dir(0, files(LONG[:2]))
        f.b = f.dir(0, [])
        f.sub = f.dir(f.a, files(LONG[4:5]))
        f.fill(None, files(LONG[2:3]) + [entry(b'A          ', 0x10, f.a), entry(b'B          ', 0x10, f.b)])
        d = [entry(b'.          ', 0x10, f.a), entry(b'..         ', 0x10)] + files(LONG[:2]) + \
            parts(b'SUBDIR~1   ', 'sub directory') + [entry(b'SUBDIR~1   ', 0x10, f.sub)]
        f.fill([f.a], d)
    t = start(fill)
    good(t, LONG[:2] + [('SUBDIR~1   ', 'sub directory')], t.f.a, 'the disk before')
    is_(t41(t, 7, b'\\A\\QUARTE~1.TXT', b'\\B\\REPORT.TXT'), 0, 'move a file')
    is_(t41(t, 7, b'\\A\\SUBDIR~1', b'\\B\\SUB'), 0, 'move a directory')
    good(t, [LONG[1]], t.f.a, 'the old directory')
    good(t, [('REPORT  TXT', None), ('SUB        ', None)], t.f.b, 'the new directory')
    good(t, LONG[4:5], t.f.sub, 'the moved directory')


def test_rmdir():
    def fill(f):
        c = f.dir(0, files(LONG))
        f.c = c
        f.fill(None, files(LONG[:1]) + parts(b'ADIREC~1   ', 'a directory') + [entry(b'ADIREC~1   ', 0x10, c)])
    t = start(fill)
    good(t, LONG[:1] + [('ADIREC~1   ', 'a directory')], what='the disk before')
    is_(t41(t, 4, b'ADIREC~1'), 5, 'RMDIR, not empty')
    is_(t41(t, 0, b'ADIREC~1'), 0, 'CHDIR')
    is_(delete(t, '???????????'), 0, 'DELETE *.*')
    is_(t41(t, 0, b'\\'), 0, 'CHDIR')
    is_(t41(t, 4, b'ADIREC~1'), 0, 'RMDIR of the empty directory')
    good(t, LONG[:1], what='RMDIR')


def test_rmdir_old_leftovers():
    """a directory in which an older FATMGR left long names"""
    def fill(f):
        c = f.dir(0, [x for s, n in LONG[:2] for x in parts(s.encode(), n) + [b'\xE5' + entry(s.encode())[1:]]])
        f.fill(None, [entry(b'OLD        ', 0x10, c)])
    t = start(fill)
    is_(t41(t, 4, b'OLD'), 0, 'RMDIR of a directory with left long names only')
    good(t, [], what='RMDIR')


def test_not_its_own():
    """a long name in front of a file that is not the file's stays, and so does what is before its own"""
    other, own = parts(b'SOMEON~1TXT', 'someone else.txt'), parts(b'NOTES   TXT', 'notes.txt')
    for left, name in (other, []), (other, own), (own, own):
        t = start(lambda f: f.fill(None, left + name + [entry(b'NOTES   TXT')]))
        before = bytes(t.z80.disks[2].image[t.f.root:][:len(left) * 32])
        is_(delete(t, 'NOTES   TXT'), 0, 'DELETE')
        after = t.z80.disks[2].image[t.f.root:]
        is_(bytes(after[:len(left) * 32]), before, 'left alone')
        if name:
            is_(after[len(left) * 32], 0xE5, 'its own')


def test_random():
    """delete, rename and move in a mix, with new files in the free entries"""
    for seed in range(5):
        rnd = random.Random(seed)
        names = [(f'FILE{i:04}{"TXT" if i % 2 else "   "}', 'f' * rnd.randrange(1, 60) + f' {i}') for i in range(70)]

        def fill(f):
            f.a = f.dir(0, files(names[:35]))
            f.b = f.dir(0, files(names[35:]))
            f.fill(None, [entry(b'A          ', 0x10, f.a), entry(b'B          ', 0x10, f.b)])
        t = start(fill)
        have = {'A': dict(names[:35]), 'B': dict(names[35:])}
        for n in range(150):
            d = rnd.choice('AB')
            o = rnd.choice(['DEL', 'REN', 'MOVE', 'MOVE', 'MAK'])
            if not have[d] and o != 'MAK':
                continue
            x = rnd.choice(sorted(have[d])) if have[d] else ''
            new, e = f'NEW{n:05}TXT', rnd.choice('AB')
            path = lambda d, x: f'\\{d}\\{x[:8].strip()}.{x[8:]}'.encode().rstrip(b'. ')
            is_(t41(t, 0, b'\\' + d.encode()), 0, 'CHDIR')
            if o == 'DEL':
                is_(delete(t, x), 0, o)
            elif o == 'REN':
                t.fcb(0, newfcb(3, x.encode())[:16] + b'\0' + new.encode() + bytes(8))
                is_(t.op('REN', 0, 0, cur=2), 0, o)
                have[d][new] = None
            elif o == 'MOVE':
                is_(t41(t, 7, path(d, x), path(e, new)), 0, o)
                have[e][new] = None
            else:
                t.fcb(0, newfcb(3, new.encode()), True)
                is_(t.op('MAK', 0, 0, cur=2), 0, o)
                is_(t.op('CLS', 0, 0, cur=2), 0, o)
                have[d][new] = None
            if o != 'MAK':
                del have[d][x]
            for k, c in (('A', t.f.a), ('B', t.f.b)):
                is_(sorted(entries(t, c), key=str), sorted(have[k].items(), key=str), f'seed {seed}, step {n}, {o} in {k}')
        good(t, entries(t, t.f.a), t.f.a, f'seed {seed}')


if __name__ == '__main__':
    bad = 0
    for n, f in list(globals().items()):
        if n.startswith('test_'):
            try:
                f()
                print(n[5:], 'ok')
            except SystemExit as e:
                bad = 1
                print(n[5:], 'FAILED:', e)
    sys.exit(bad)

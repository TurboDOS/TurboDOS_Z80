"""What FATMGR.MAC does and FATMGR.A does not: other sessions, disks that are
changed, not ready or bad, functions 11, 26 and 42.

  test_z80.py DIR       DIR has the output of build.sh
"""
import os
import sys

from fatdiff import TODAY, fsck, image, newfcb
from machines import DMA, PCB, Disk, Z80

NAME = b'FILE    TXT'


def new(layout='small', drives=(2,)):
    m = Z80(os.path.join(sys.argv[1], 'htz80.com'))
    m.setup(3)
    m.date(TODAY, 1, 2, 4)
    for d in drives:
        m.mount(d, Disk(*image(layout)))
    return m


def is_(a, b, what):
    if a != b:
        sys.exit(f'{what}: {a!r}, not {b!r}')


def write(m, n, name=NAME, records=5, drive=3):
    m.fcb(n, newfcb(drive, name))
    is_(m.call('MAK', 0, n), 0, 'make')
    for i in range(records):
        m.uput(DMA, bytes([i + 1]) * 128)
        is_(m.call('WSF', 0, n), 0, 'write')


def listing(m, p=0, drive=2):
    r, i = [], 0
    while True:
        a, _, rec = m.t41(5, p, drive, 0, i.to_bytes(2, 'little') + b'\x37' + b'?' * 11 + bytes(8) + b'\xff\xff')
        if a:
            return r
        i = int.from_bytes(rec[:2], 'little')
        r.append(rec[2:13])


def cwd(m, p, drive=2):
    a, d, rec = m.t41(1, p, drive, 0, b'')
    is_((a, d), (0, 0xFA), 'GETCWD')
    return rec.rstrip(b'\0')


def test_not_fat():
    m = new()
    m.mount(4, Disk(bytearray(b'\xE5' * 65536), 64))        # a CP/M disk
    for d in (1, 4):                                        # 1: no such drive
        m.fcb(0, newfcb(d + 1, NAME))
        for f in ('OPN', 'MAK', 'DEL', 'SFF', 'RSF', 'WRF', 'TOF', 'RFL'):
            is_(m.call(f), None, f'{f} on drive {d}')
        for f in ('RAV', 'RDM', 'RDD'):
            is_(m.call(f, e=d), 0 if f == 'RDM' else None, f)
            is_(m.m.a, 0, f)
        is_(m.t41(1, 0, d, 0, b'')[0], 0xFF, 'GETCWD')
    is_(m.disks[4].changed, set(), 'written')


def test_reorganize():
    m = new()
    before = bytes(m.disks[2].image)
    is_(m.call('RDD', e=2), 0xFF, 'T42')
    is_(m.call('RDM', e=2), 0, 'T11')
    is_(m.m.a, 0xFF, 'T11 must not get to FILMGR')
    is_(bytes(m.disks[2].image), before, 'disk')


def test_sessions():
    m = new()
    for d in (b'ONE', b'TWO'):
        is_(m.t41(3, 0, 2, 0, d)[0], 0, 'MKDIR')
    m.context(1)
    m.put(PCB + 0x100 + 103, bytes(2))                      # process 1: local, too
    m.t41(0, 0, 2, 0, b'ONE')
    is_(cwd(m, 1), cwd(m, 0), 'one session: the same directory')
    m.put(m.nmbses, b'\2')
    m.t41(0, 0, 2, 0, b'ONE')
    m.t41(0, 1, 2, 0, b'\\TWO')
    is_([cwd(m, 0)[-3:], cwd(m, 1)[-3:]], [b'ONE', b'TWO'], 'two sessions')


def test_close_without_handle():
    m = new()
    write(m, 0, records=3)
    m.fcb(1, newfcb(3, NAME))                               # BNKMGR copies only 33 bytes
    is_(m.call('CLS', 0, 1), 0, 'close')
    m.fcb(2, newfcb(3, NAME))
    m.call('CFS', 0, 2)
    is_(m.fcb(2)[33:36], b'\3\0\0', 'length')
    is_(fsck(m.disks[2].image)[0], 0, 'fsck.fat')


def test_change():
    m = new()
    is_(m.t41(3, 0, 2, 0, b'SUB')[0], 0, 'MKDIR')
    is_(m.t41(0, 0, 2, 0, b'SUB')[0], 0, 'CHDIR')
    write(m, 0)
    first = m.disks[2]
    m.call('FFB', e=2)                                      # CHANGE
    is_(fsck(first.image)[0], 0, 'fsck.fat after T26')
    second = Disk(*image('floppy'))
    m.mount(2, second)
    is_(cwd(m, 0), b'\\', 'the directory is not on the new disk')
    is_(listing(m), [], 'the new disk')
    before = bytes(first.image)
    is_(m.call('WSF', 0, 0), 0xFF, 'write to a file of the old disk')
    write(m, 1, b'OTHER   DAT', 20)
    m.call('CLS', 0, 1)
    is_(bytes(first.image), before, 'the old disk')
    is_(fsck(second.image)[0], 0, 'fsck.fat, new disk')
    m.call('FFB', e=0xFF)
    m.mount(2, first)
    is_(listing(m), [b'SUB        '], 'the first disk again')


def test_not_ready():
    m = new()
    m.disks[2].ready = False
    m.fcb(0, newfcb(3, NAME))
    is_(m.call('SFF'), None, 'not ready')
    m.disks[2].ready = True
    is_(m.call('SFF'), 0xFF, 'ready')


def test_bad_sector():
    for n in range(192):                                    # each sector of the disk
        m = new()
        m.t41(3, 0, 2, 0, b'SUB')
        d = m.disks[2]
        d.bad = {n}
        m.fcb(0, newfcb(3, NAME))
        r = [m.call('MAK', 0, 0)]
        for i in range(12):
            m.uput(DMA, bytes([i + 1]) * 128)
            r.append(m.call('WSF', 0, 0))
        r.append(m.call('CLS', 0, 0))
        r.append(m.t41(3, 0, 2, 0, b'NEW')[0])
        d.bad = set()
        used = n in d.changed or any(r)
        m.call('FFB', e=2)
        m.fcb(1, newfcb(3, b'AFTER   TXT'))                 # nothing hangs afterwards
        is_(m.call('MAK', 0, 1), 0, f'make after bad sector {n}')
        is_(m.call('CLS', 0, 1), 0, f'close after bad sector {n}')
        if not any(r):
            is_(fsck(d.image)[0], 0, f'no error, bad sector {n}')
        BAD.append(used)


def test_program_in_root():
    m = new(drives=(0, 2))
    write(m, 0, b'PROG    COM', drive=1)
    m.call('CLS', 0, 0)
    write(m, 0, b'DATA    TXT', drive=1)
    m.call('CLS', 0, 0)
    m.t41(3, 0, 0, 0, b'SUB')
    is_(m.t41(0, 0, 0, 0, b'SUB')[0], 0, 'CHDIR')
    for name, r in ((b'PROG    COM', 0), (b'DATA    TXT', 0xFF)):
        m.fcb(1, newfcb(1, name))
        is_(m.call('OPN', 0, 1), r, name)


def test_lengths():
    m = new('floppy')
    for size in (0, 1, 127, 128, 129, 511, 512, 513, 5000, 40000):
        data = bytes((i * 7 + i // 256) & 255 for i in range(size))
        m.fcb(0, newfcb(3, NAME))
        m.call('DEL')
        m.call('MAK')
        for i in range(0, size, 128):
            m.uput(DMA, data[i:i + 128].ljust(128, b'\x1A'))
            is_(m.call('WSF'), 0, 'write')
        m.uput(DMA, size.to_bytes(4, 'little'))
        is_(m.call('SFL'), 0, 'set length')
        m.call('CLS')
        m.fcb(0, newfcb(3, NAME))
        is_(m.call('TOF', l=0xFF), 0, 'open')
        is_(m.fcb(0)[32:36], size.to_bytes(4, 'little'), 'length')
        m.fcb(0, m.fcb(0)[:32] + bytes(4))
        got = b''
        while m.call('RSF') == 0:
            got += m.uget(DMA, 128)
        is_(got, data.ljust(-(-size // 128) * 128, b'\x1A'), f'{size} bytes')
        is_(fsck(m.disks[2].image)[0], 0, f'fsck.fat, {size} bytes')


BAD = []
for n, f in list(globals().items()):
    if n.startswith('test_'):
        f()
        print(n[5:], 'ok', f'({sum(BAD)} of 192 sectors were used)' if n == 'test_bad_sector' else '')

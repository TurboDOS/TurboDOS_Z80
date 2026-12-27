#!/usr/bin/env python3
"""CP/M disks in card images, with TurboDOS files in user areas.

  cpmdisk.py make FORMAT OUT.img [--visible A.COM,B.SYS] USER=DIR ...
  cpmdisk.py extract FORMAT IN.img USER DIR [SLICE]
  cpmdisk.py list FORMAT IN.img

FORMAT  cpm52  one 8 MB partition of type 52H: C: of the Min-eZ
        hd1k   the first 8 MB slice of a partition of type 2EH (RomWBW)
        agon   a disk image of the Agon CP/M ports, such as cpmc.dsk: no partition

A .COM file in user 0 gets the global attribute, so that every user area can run
it, unless --visible names it: CP/M 2.2's DIR hides files with this attribute.
Files are padded with 1AH to full records. Every image is read back and compared.
"""
import os, struct, sys, tempfile

SIZE, PART = 8 << 20, 2048      # bytes of a disk, first sector of the partition
# partition type, block size, blocks, directory entries, reserved bytes
FORMATS = {'cpm52': (0x52, 8192, 1024, 768, 0), 'hd1k': (0x2E, 4096, 2044, 1024, 16384),
           'agon': (None, 8192, 1024, 2048, 0)}


def fcb(name):
    base, _, ext = name.upper().partition('.')
    if not base or len(base) > 8 or len(ext) > 3 or '.' in ext or not name.isascii():
        sys.exit(f'{name}: not an 8.3 name')
    return bytearray((base.ljust(8) + ext.ljust(3)).encode())


def make(form, out, areas, visible=()):
    kind, bs, nblk, ndir, res = FORMATS[form]
    disk = bytearray(b'\xe5' * SIZE)
    disk[:res] = bytes(res)
    block, slot, per = ndir * 32 // bs, 0, bs * 8       # per: bytes of a directory entry
    for area in areas:
        user, _, folder = area.partition('=')
        for name in sorted(os.listdir(folder)):
            data = open(os.path.join(folder, name), 'rb').read()
            data += b'\x1a' * (-len(data) % 128)
            fn = fcb(name)
            if user == '0' and name.upper().endswith('.COM') and name.upper() not in visible:
                fn[9] |= 0x80
            for at in range(0, max(1, len(data)), per):
                part = data[at:at + per]
                ptr = []
                for i in range(0, len(part), bs):
                    if block >= nblk:
                        sys.exit(f'{out}: disk full at {name}')
                    disk[res + block * bs:res + block * bs + len(part[i:i + bs])] = part[i:i + bs]
                    ptr.append(block)
                    block += 1
                recs = len(part) // 128
                ex = at // 16384 + max(0, recs - 1) // 128
                if slot >= ndir:
                    sys.exit(f'{out}: directory full at {name}')
                struct.pack_into('<B11sBBBB8H', disk, res + slot * 32, int(user), bytes(fn), ex & 31, 0,
                                 ex >> 5, recs - max(0, recs - 1) // 128 * 128, *(ptr + [0] * (8 - len(ptr))))
                slot += 1
    img = bytearray(PART * 512 if kind else 0)
    if kind:
        img[446:462] = struct.pack('<BBBBBBBBII', 0, 0xFE, 0xFF, 0xFF, kind, 0xFE, 0xFF, 0xFF, PART, SIZE // 512)
        img[510:512] = b'\x55\xaa'
    open(out, 'wb').write(img + disk)
    for area in areas:
        user, _, folder = area.partition('=')
        got = read(form, out, int(user))
        want = {n.upper(): open(os.path.join(folder, n), 'rb').read() for n in os.listdir(folder)}
        want = {n: d + b'\x1a' * (-len(d) % 128) for n, d in want.items()}
        if got != want:
            sys.exit(f'{out}: user {user} does not read back')
    print(f'{os.path.basename(out)}: {slot} of {ndir} directory entries, {(nblk - block) * bs >> 10} KB free')


def entries(form, image, number=0):
    kind, bs, _, ndir, res = FORMATS[form]
    with open(image, 'rb') as f:
        mbr = f.read(512)
        start = [struct.unpack_from('<I', mbr, 454 + 16 * i)[0] for i in range(4) if mbr[450 + 16 * i] == kind]
        if kind is None:
            start = [0]
        if not start:
            sys.exit(f'{image}: no partition of type {kind:02X}H')
        f.seek(start[0] * 512 + number * SIZE + res)
        d = f.read(SIZE - res)
    for i in range(0, ndir * 32, 32):
        if d[i] < 32:
            yield d[i:i + 32], d, bs


def read(form, image, user, number=0):
    parts = {}
    for e, d, bs in entries(form, image, number):
        if e[0] != user:
            continue
        name = bytes(c & 127 for c in e[1:12]).decode()
        fn = (name[:8].strip() + '.' + name[8:].strip()).rstrip('.')
        ex = (e[14] << 5) + e[12]
        k = ex * 16384 // (bs * 8)
        size = (ex * 128 + e[15]) * 128 - k * bs * 8
        parts.setdefault(fn, {})[k] = b''.join(d[p * bs:(p + 1) * bs] for p in struct.unpack_from('<8H', e, 16))[:size]
    return {n: b''.join(p[k] for k in sorted(p)) for n, p in parts.items()}


def extract(form, image, user, folder, number=0):
    os.makedirs(folder, exist_ok=True)
    for n, d in read(form, image, int(user), int(number)).items():
        open(os.path.join(folder, n), 'wb').write(d)


if __name__ == '__main__':
    a, visible = sys.argv[1:], ()
    if '--visible' in a:
        visible = a.pop(a.index('--visible') + 1).upper().split(',')
        a.remove('--visible')
    if len(a) > 3 and a[0] == 'make' and a[1] in FORMATS:
        make(a[1], a[2], a[3:], visible)
    elif len(a) in (5, 6) and a[0] == 'extract' and a[1] in FORMATS:
        extract(*a[1:])
    elif len(a) == 3 and a[0] == 'list' and a[1] in FORMATS:
        for u in range(32):
            for n, d in sorted(read(a[1], a[2], u).items()):
                print(f'{u:2} {n:12} {len(d):6}')
    else:
        sys.exit(__doc__)

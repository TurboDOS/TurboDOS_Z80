"""Runs the simulator of the whole board (board/) with memory disks, a card and two
terminals. For test_sessions.py."""
import os, re, socket, struct, subprocess, sys, threading, time

MRAM, BANK = 0xD00000, 0x200000


def ramdisk(ram):
    """BSH, DSM, DRM, start of CP/M's RAM disk (BIOS V1.4, one flash chip)"""
    bsh, dsm, drm = {1: (4, 223, 63), 2: (5, 239, 127), 4: (6, 247, 255), 8: (6, 503, 511)}[ram]
    start, bls = 0x213A63 + 3 * 4096, 128 << bsh
    base = 0x210000 + (-(-(start - 0x210000) // bls)) * bls
    n = (base - 0x210000) // bls
    return bsh, dsm - n, drm, base


def disk(files, bls, blocks, entries):
    """A CP/M disk without reserved tracks; files = {(user, 'NAME.EXT'): bytes}"""
    d = bytearray(b'\xe5' * (bls * blocks))
    wide, per, slot = blocks > 256, 8 if blocks > 256 else 16, 0
    block = -(-entries * 32 // bls)
    for (user, name), data in files.items():
        base, _, ext = name.partition('.')
        data += b'\x1a' * (-len(data) % 128)
        for at in range(0, max(1, len(data)), per * bls):
            part, ptr = data[at:at + per * bls], []
            for i in range(0, len(part), bls):
                d[block * bls:block * bls + len(part[i:i + bls])] = part[i:i + bls]
                ptr.append(block)
                block += 1
            assert block <= blocks and slot < entries, 'disk full'
            recs = len(part) // 128
            last = max(0, recs - 1) // 128
            ex = at // 16384 + last
            ptr += [0] * (per - len(ptr))
            struct.pack_into('<B11sBBBB', d, slot * 32, user, (base.ljust(8) + ext.ljust(3)).encode(),
                             ex & 31, 0, ex >> 5, recs - last * 128)
            struct.pack_into('<8H' if wide else '<16B', d, slot * 32 + 16, *ptr)
            slot += 1
    return bytes(d)


def files(d, bls, blocks, entries, user=0):
    """The files of a user on such a disk (also after TurboDOS has written to it)"""
    parts = {}
    for i in range(0, entries * 32, 32):
        e = d[i:i + 32]
        if e[0] != user or not 0x20 < e[1] & 127 < 0x7F:
            continue
        name = bytes(c & 127 for c in e[1:12]).decode()
        ptr = struct.unpack_from('<8H' if blocks > 256 else '<16B', e, 16)
        ex = (e[14] << 5) + e[12]
        k = ex * 16384 // (len(ptr) * bls)
        size = (ex * 128 + e[15]) * 128 - k * len(ptr) * bls
        parts.setdefault((name[:8].strip() + '.' + name[8:].strip()).rstrip('.'), {})[k] = \
            b''.join(d[p * bls:(p + 1) * bls] for p in ptr)[:size]
    return {n: b''.join(p[k] for k in sorted(p)) for n, p in parts.items()}


def connect(port):
    for _ in range(100):
        try:
            s = socket.create_connection(('127.0.0.1', port))
            break
        except OSError:
            time.sleep(.05)
    s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return s


def bridge(*ports):
    a, b = map(connect, ports)

    def copy(x, y):
        try:
            while d := x.recv(4096):
                y.sendall(d)
        except OSError:
            pass
    for x, y in ((a, b), (b, a)):
        threading.Thread(target=copy, args=(x, y), daemon=True).start()


class Terminal:
    def __init__(self, port, log):
        self.buf, self.all, self.log, self.s = b'', b'', open(log, 'wb'), connect(port)
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        try:
            while d := self.s.recv(4096):
                self.log.write(d)
                self.log.flush()
                self.buf += d
        except OSError:
            pass

    def send(self, text):
        self.s.sendall(text.encode('latin1') if isinstance(text, str) else text)

    def wait(self, pattern, seconds=60):
        end = time.time() + seconds
        while time.time() < end:
            if m := re.search(pattern, self.buf):
                r, self.buf = self.buf[:m.end()], self.buf[m.end():]
                return r.decode('latin1')
            time.sleep(.005)
        raise AssertionError(f'no {pattern!r} in {self.buf[-600:]!r}')

    def run(self, command, prompt=rb'\n\d*[A-P]>$|\r\d*[A-P]>$', seconds=60):
        self.buf = b''
        self.send(command + '\r')
        return self.wait(prompt, seconds)


class Board:
    def __init__(self, exe, loader, tmp, port, tail='', ram=4, mram=None, ramd=None, card=None, strict=False, extra=(), tdfsd=None):
        self.ram, self.tmp = ram, tmp
        bsh, dsm, drm, base = self.dpb = ramdisk(ram)
        args = [exe, '--loader', loader, '--tail', tail, '--ram', str(ram), '--dpb', f'{bsh},{dsm},{drm}',
                '--strict', '1' if strict else '0', '--port0', str(port), '--port1', str(port + 1), *extra]
        for at, d in ((MRAM, disk(mram or {}, 8192, 256, 256)),
                      (base, disk(ramd or {}, 128 << bsh, dsm + 1, drm + 1))):
            f = os.path.join(tmp, f'{at:06X}.img')
            open(f, 'wb').write(d)
            args += ['--load', f'{at:X}={f}']
        if card:
            args += ['--sd', card]
        self.err = open(os.path.join(tmp, 'board.log'), 'wb')
        self.p = subprocess.Popen(args, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=self.err, text=True)
        self.t = [Terminal(port, os.path.join(tmp, 'console0.log'))]
        if tdfsd:                       # port of a tdfsd: UART1 is the line to it
            bridge(port + 1, tdfsd)
        else:
            self.t.append(Terminal(port + 1, os.path.join(tmp, 'console1.log')))

    def cmd(self, text):
        self.p.stdin.write(text + '\n')
        self.p.stdin.flush()
        r = ''
        while (l := self.p.stdout.readline()) != 'ok\n':
            assert l, 'the simulator has stopped'
            r += l
        return r

    def stat(self):
        w = self.cmd('stat').split()
        return dict(zip(w[::2], w[1::2]))

    def flush(self):
        """Wait until FLUSHR has written the disk buffers: 5 s of the board's time"""
        at = int(self.stat()['ticks'])
        while int(self.stat()['ticks']) < at + 700:
            time.sleep(.05)

    def mem(self, at, n):
        f = os.path.join(self.tmp, 'mem.bin')
        self.cmd(f'save {at:X} {n:X} {f}')
        return open(f, 'rb').read()

    def mram(self, user=0):
        return files(self.mem(MRAM, 1 << 21), 8192, 256, 256, user)

    def ramd(self, user=0):
        bsh, dsm, drm, base = self.dpb
        return files(self.mem(base, (dsm + 1) << 7 + bsh), 128 << bsh, dsm + 1, drm + 1, user)

    def close(self):
        self.p.stdin.close()
        self.p.wait(10)

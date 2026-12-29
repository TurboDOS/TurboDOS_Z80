"""The two FATMGRs in simulated processors, with the same calls.

Z80   FATMGR.MAC in the Z80 of the Python package `z80`
I86   FATMGR.A of TurboDOS86 in the 8086 of `unicorn`

A machine has drives with disk images (bytearrays) and processes. call() runs
one function of FATMGR for a process and returns the result: None if FATMGR
says that the drive is none of its business.
"""
import struct

import unicorn as uc
import unicorn.x86_const as x86
import z80

NAMES = ('OPN MAK CLS DEL REN SFA CFS SFF SNF RSF WSF RRF WRF RAV RDM '
         'TOF TMF TLR TFR SFL RFL').split()
A_RESULT = set('RAV TOF TMF TLR TFR SFL RFL RDD'.split())
FCB, FCBS, DMA, REC, PCB, CTX, STACK = 0x4000, 800, 0xC400, 0xC800, 0xD000, 0xD800, 0xF800
DST = 0xF900


class Disk:
    def __init__(self, image, sectrk=64):
        self.image, self.sectrk = image, sectrk
        self.ready, self.bad = True, set()      # bad: sectors that fail
        self.changed = set()       # sectors written


class Machine:
    def __init__(self):
        self.disks = {}
        self.locked = 0
        self.cur = 0

    def mount(self, drive, disk):
        self.disks[drive] = disk
        self.put(self.dskast + 3 * drive, struct.pack('<BH', drive, self.driver))

    def date(self, day, h, m, s):
        self.put(self.jdate, struct.pack('<HBBB', day & 0xFFFF, m, h, s))

    def disk(self, op, unit, track, sector, count, dma):
        """the disk driver: result in A"""
        d = self.disks[unit]
        if op in (2, 3):
            return (0xFF if op == 3 else self.dst(d)) if d.ready else 0
        assert op in (0, 1) and count == 1 and sector < d.sectrk, (op, count, sector)
        n = track * d.sectrk + sector
        assert (n + 1) * 512 <= len(d.image), f'sector {n} is past the end'
        if not d.ready or n in d.bad:
            return 0xFF
        if op:
            d.changed.add(n)
            d.image[n * 512:n * 512 + 512] = self.get(dma, 512)
        else:
            self.put(dma, d.image[n * 512:n * 512 + 512])
        return 0

    def wait(self):
        assert not self.locked, 'WAIT: FATSEM is taken, the process would hang'
        self.locked = 1

    def signal(self):
        assert self.locked, 'SIGNAL without WAIT'
        self.locked = 0

    def dstbytes(self, d):
        return struct.pack('<BHBBHHH', 0x80 | 5, 100, 8, 2, d.sectrk, len(d.image) // 512 // d.sectrk + 1, 0)

    # processes: 0 is a local user, the others are clients on the network
    def setup(self, procs):
        for p in range(procs):
            self.put(PCB + 0x100 * p, bytes(256))
            self.put(CTX + 16 * p, struct.pack('<HHH', 0, 0, 0x100 + p))
            self.context(p)

    def call(self, name, p=0, fcb=0, e=None, l=0, count=1, user=0, cur=0, dma=DMA):
        r = self.function(name, p, FCB + 40 * fcb if e is None else e, l, count, user, cur, dma)
        assert not self.locked, 'FATSEM was not released'
        return r

    def fcb(self, n, data=None):
        if data is None:
            return self.uget(FCB + 40 * n, 36)
        self.uput(FCB + 40 * n, data)


class Z80(Machine):
    def __init__(self, path):
        super().__init__()
        self.m = z80.Z80Machine()
        self.mem = self.m.memory
        code = open(path, 'rb').read()
        self.mem[0x100:0x100 + len(code)] = code
        n = len(NAMES)
        t = struct.unpack(f'<{n + 7}H', code[:2 * n + 14])
        self.dskast, self.jdate, self.usrfc = t[:3]
        self.entry = dict(zip(NAMES, t[3:]))
        self.driver, self.entry['RDD'], self.entry['FFB'], self.nmbses = t[3 + n:]
        self.put(self.dskast, b'\x80\0\0' * 16)
        self.m.set_output_callback(self.out)
        self.m.set_breakpoint(0x20)
        self.put(0x20, b'\0')
        self.uget, self.uput = self.get, self.put

    def get(self, a, n):
        return bytes(self.mem[a:a + n])

    def put(self, a, d):
        self.mem[a:a + len(d)] = bytes(d)

    def context(self, p):
        a = PCB + 0x100 * p
        self.put(a + 103, struct.pack('<H', CTX + 16 * p if p else 0))
        self.put(a + 45, bytes([p + 1]))
        self.put(a + 92, b'\1')

    def dst(self, d):
        self.put(DST, self.dstbytes(d))
        self.put(self.m.ix + 12, struct.pack('<H', DST))
        return 0xFF

    def out(self, port, value):
        port &= 0xFF
        if port == 0xE0:
            op, unit, track, sector, count, _, dma = struct.unpack('<BBHHHHH', self.get(self.m.ix, 12))
            self.m.a = self.disk(op, unit, track, sector, count, dma)
            # what a driver may change
            self.m.bc = self.m.de = self.m.hl = 0xDEAD
        elif port == 0xE1:
            self.wait()
        elif port == 0xE2:
            self.signal()
        else:
            raise AssertionError(f'OUT {port:X}')

    def run(self, pc, **regs):
        m = self.m
        m.iy, m.ix, m.sp = 0x1234, 0xAAAA, STACK - 2
        self.put(STACK - 2, struct.pack('<H', 0x20))
        self.put(STACK - 200, b'\xE5' * 198)
        for r, v in regs.items():
            setattr(m, r, v)
        ix = m.ix
        m.pc, frames = pc, 0
        while True:
            m.run()
            if m.pc == 0x20:
                break
            frames += 1
            assert frames < 5000, f'does not end, PC {m.pc:04X}'
        assert m.sp == STACK, f'stack {m.sp:04X}'
        assert m.ix == ix and m.iy == 0x1234, f'IX {m.ix:04X} IY {m.iy:04X}'
        used = self.get(STACK - 200, 198)
        self.depth = max(getattr(self, 'depth', 0), 200 - len(used) + len(used.lstrip(b'\xE5')))

    def function(self, name, p, de, l, count, user, cur, dma):
        a = PCB + 0x100 * p
        self.put(a + 46, struct.pack('<BHHH', 0x55, 0, de, l))
        self.put(a + 61, struct.pack('<BHB', cur, dma, user))
        self.put(a + 94, bytes([count - 1]))
        self.run(self.entry[name], ix=a)
        assert name == 'FFB' or self.m.a in (0, 0xFF), self.m.a
        if name in ('FFB', 'RDM'):
            return 0
        if not self.m.a:
            return None
        ra, bc, de, hl = struct.unpack('<BHHH', self.get(a + 46, 7))
        if name == 'RAV':
            return ra, bc & 0xFF, de, hl
        if name in A_RESULT:
            return ra
        return hl & 0xFF

    def t41(self, func, p, drive, d, rec):
        self.put(REC, rec.ljust(128, b'\0'))
        self.run(self.usrfc, ix=PCB + 0x100 * p, hl=func, de=d << 8 | drive, bc=REC)
        assert not self.locked
        assert self.m.bc == REC
        return self.m.a, self.m.de >> 8, self.get(REC, 128)


class I86(Machine):
    CS, DS, US = 0x10000, 0x20000, 0x30000

    def __init__(self, path):
        super().__init__()
        self.m = m = uc.Uc(uc.UC_ARCH_X86, uc.UC_MODE_16)
        m.mem_map(0, 0x100000)
        f = open(path, 'rb').read()
        t1, clen, _, _, _, t2, dlen = struct.unpack('<BHHHHBH', f[:12])
        assert (t1, t2) == (1, 2)
        code, data = f[128:128 + clen * 16], f[128 + clen * 16:]
        m.mem_write(self.CS, code)
        m.mem_write(self.DS + 0, data[:dlen * 16])
        n = len(NAMES)
        t = struct.unpack(f'<{n + 5}H', code[:2 * n + 10])
        self.dskast, self.jdate, self.usrfc = t[:3]
        self.entry = dict(zip(NAMES, t[3:]))
        self.driver, self.entry['RDD'] = t[3 + n:]
        self.put(self.dskast, b'\x80\0\0' * 16)
        m.hook_add(uc.UC_HOOK_INTR, self.intr)
        self.error = None

    def get(self, a, n):
        return bytes(self.m.mem_read(self.DS + a, n))

    def put(self, a, d):
        self.m.mem_write(self.DS + a, bytes(d))

    def uget(self, a, n):
        return bytes(self.m.mem_read(self.US + a, n))

    def uput(self, a, d):
        self.m.mem_write(self.US + a, bytes(d))

    def context(self, p):
        a = PCB + 0x100 * p
        self.put(a + 0x95, struct.pack('<H', CTX + 16 * p if p else 0))

    def dst(self, d):
        self.put(DST, self.dstbytes(d))
        self.put(self.m.reg_read(x86.UC_X86_REG_SI) + 14, struct.pack('<HH', DST, self.DS >> 4))
        return 0xFF

    def intr(self, m, no, _):
        try:
            if no == 0xE0:
                op, unit, track, sector, count, _, dma = struct.unpack(
                    '<BBHHHHH', self.get(m.reg_read(x86.UC_X86_REG_SI), 12))
                m.reg_write(x86.UC_X86_REG_AL, self.disk(op, unit, track, sector, count, dma))
            elif no == 0xE1:
                self.wait()
            elif no == 0xE2:
                self.signal()
            else:
                raise AssertionError(f'INT {no:X}')
        except Exception as e:
            self.error = e
            m.emu_stop()

    def run(self, ip, **regs):
        m = self.m
        w = lambda r, v: m.reg_write(getattr(x86, 'UC_X86_REG_' + r), v)
        w('CS', self.CS >> 4), w('DS', self.DS >> 4), w('SS', self.DS >> 4), w('ES', self.DS >> 4)
        w('SP', STACK - 2)
        self.put(STACK - 2, struct.pack('<H', 0xFFF0))
        for r, v in regs.items():
            w(r.upper(), v)
        self.error = None
        m.emu_start(self.CS + ip, self.CS + 0xFFF0)
        if self.error:
            raise self.error
        assert m.reg_read(x86.UC_X86_REG_SP) == STACK

    def r(self, n):
        return self.m.reg_read(getattr(x86, 'UC_X86_REG_' + n))

    def function(self, name, p, dx, l, count, user, cur, dma):
        a = PCB + 0x100 * p
        us = self.US >> 4
        self.put(a + 0x4F, struct.pack('<HHHH', 0x55, l, 0, dx))
        self.put(a + 0x5D, struct.pack('<H', us))
        self.put(a + 0x69, struct.pack('<BHHH', cur, dma, us, user))
        self.put(a + 0x8B, bytes([count - 1]))
        self.run(self.entry[name], si=a)
        if name == 'RDM':       # this one lets FILMGR go on
            return 0
        if self.r('AL'):
            return None
        ax, bx, cx, dx = struct.unpack('<HHHH', self.get(a + 0x4F, 8))
        if name == 'RAV':
            return ax & 0xFF, cx & 0xFF, dx, bx
        return ax & 0xFF

    def t41(self, func, p, drive, d, rec):
        self.uput(REC, rec.ljust(128, b'\0'))
        self.run(self.usrfc, si=PCB + 0x100 * p, bx=func, dx=d << 8 | drive, cx=REC, es=self.US >> 4)
        assert not self.locked
        return self.r('AL'), self.r('DX') >> 8, self.uget(REC, 128)

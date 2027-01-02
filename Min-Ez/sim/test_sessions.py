#!/usr/bin/env python3
"""Starts a TurboDOS system in the simulator of the whole board and checks it.

    test_sessions.py BOARD OUTDIR COMDIR [test]...

BOARD    the simulator (cargo build --release in board/)
OUTDIR   TDLOAD.COM, TDMUL.SYS, TDLGN.SYS (TDMUL without automatic log-on), TDSGL.SYS, TDBPI.SYS, TDATT.SYS, TSTSES.COM and TSTDRV.COM
COMDIR   folder with the TurboDOS commands (COPY.COM, DIR.COM, M80.COM, ...)

sgl      TDSGL, the single-user system: shows that the simulator is right
fcn      TDMUL: function calls of a program, on both terminals
both     two sessions at work at the same time: commands with file names, DO files,
         copies between all disks, M80, and a calculation in the other session
locks    record locks between the two sessions
drives   TDMUL: drives, user areas and search drive of each session (DRVTBL), what a user
         without privileges may do, and a drive that goes offline with data in the buffers
keys     attention and abort keys, pasted text, a terminal that is not connected
fat      TDSGL, TDBPI and TDMUL: a FAT16 partition on the SD card as O:, with
         directories, programs loaded from it and two sessions at work on it
size     DIR shows the free space of FAT disks up to 2 GB
ram      RAM disk with 512 KB, 1, 2 and 4 MB of RAM
slow     speed of a DIR while a program calculates in another session
net      TDBPI with a tdfsd at UART1: copies both ways, also while it is busy
attach   TDATT: users of tdattach get sessions, leave them and come back; LOGON
load     TDATT: all five sessions at work at the same time

The last three, and slow for TDATT, need TDFSD = checkout of TurboDOS/tdfsd, after make. Without it they
are left out.

fat needs mkfs.fat and fsck.fat (dosfstools) and mtools.

Prints a line per test; exits with 1 if one fails. Console logs are in the folder
that it names.
"""
import concurrent.futures as cf
import os, pty, random, re, signal, socket, subprocess, sys, tempfile, threading, time, traceback, tty
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from board import Board, Terminal, disk, files

exe, out, comdir, *which = sys.argv[1:]
COM = {(0, n.upper()): open(os.path.join(comdir, n), 'rb').read()
       for n in os.listdir(comdir) if n.upper().endswith('.COM')}


def find(name):
    f = next(n for n in os.listdir(out) if n.upper() == name)
    return open(os.path.join(out, f), 'rb').read()


for n in ('TDMUL.SYS', 'TDLGN.SYS', 'TDSGL.SYS', 'TDBPI.SYS', 'TDATT.SYS', 'TSTSES.COM', 'TSTDRV.COM'):
    COM[0, n] = find(n)
LOADER = next(os.path.join(out, n) for n in os.listdir(out) if n.upper() == 'TDLOAD.COM')
RAND = random.Random(1).randbytes(64 * 1024)
TOP = tempfile.mkdtemp(prefix='sessions-')
PROMPT = rb'\n\d*[A-P]>$'


def card(path):
    """8 MB partition of type 52H, which C: is"""
    d = disk({(0, 'CARD.DAT'): RAND[:30000]}, 8192, 1024, 768)
    mbr = bytearray(512)
    mbr[450], mbr[454:462], mbr[510:] = 0x52, (2048).to_bytes(4, 'little') + (16384).to_bytes(4, 'little'), b'\x55\xaa'
    open(path, 'wb').write(mbr + bytes(2047 * 512) + d)
    return path


FAT = 20480                                     # first sector of the FAT partition


def fatcard(path, *paths, bits=16, size=32768, cut=None):
    """The same card with a FAT partition of size K after it, holding files (name, data). cut: only
    so many bytes of the partition are there"""
    card(path)
    part = path + '.fat'
    subprocess.run(['mkfs.fat', '-C', '-F', str(bits), '-n', 'DOSDISK', part, str(size)], check=True, capture_output=True)
    for name, data in paths:
        if data is None:
            subprocess.run(['mmd', '-i', part, '::' + name], check=True)
        else:
            subprocess.run(['mcopy', '-i', part, '-', '::' + name], input=data, check=True)
    d = bytearray(open(path, 'rb').read())
    d += bytes(FAT * 512 - len(d))
    d[466], d[470:478] = 6 if bits == 16 else 1, FAT.to_bytes(4, 'little') + (size * 2).to_bytes(4, 'little')
    open(path, 'wb').write(d + open(part, 'rb').read(cut))
    return path


class Dos:
    """The FAT partition as Linux sees it after the test"""

    def __init__(self, b):
        self.part = b.tmp + '/after.fat'
        b.cmd(f'sd {b.tmp}/after.img')
        open(self.part, 'wb').write(open(b.tmp + '/after.img', 'rb').read()[FAT * 512:])
        r = subprocess.run(['fsck.fat', '-n', self.part], capture_output=True, text=True)
        assert r.returncode == 0, r.stdout

    def __getitem__(self, name):
        return subprocess.run(['mcopy', '-i', self.part, '::' + name, '-'], capture_output=True, check=True).stdout

    def list(self, name='/'):
        return subprocess.run(['mdir', '-b', '-i', self.part, '::' + name], capture_output=True, text=True).stdout.split()


def start(name, port, system='TDMUL', mram=(), fat=None, size=None, **kw):
    tmp = os.path.join(TOP, name)
    os.makedirs(tmp)
    b = Board(exe, LOADER, tmp, port, 'M:' + system, mram={**COM, **dict(mram)}, 
              card=card(tmp + '/card.img') if fat is None else fatcard(tmp + '/card.img', *fat, **(size or {})), **kw)
    for t in b.t[:2 if system in ('TDMUL', 'TDLGN') else 1]:
        t.wait(PROMPT)
    return b


def end(b):
    s = b.stat()
    assert all(s[k] == '0' for k in ('badwrite', 'badport', 'lost0', 'lost1')), s
    b.close()


def sgl(port):
    b = start('sgl', port, 'TDSGL')
    t = b.t[0]
    assert 'TDMUL' in t.run('DIR *.SYS')
    assert 'TurboDOS 1.45 (eZ80, BDOS=0x0031, node=0x0000)' in t.run('VER')
    assert 'copied to' in t.run('COPY C:CARD.DAT A: ;N')
    b.flush()
    assert b.ramd()['CARD.DAT'][:30000] == RAND[:30000]
    assert 'calculation: ok' in t.run('TSTSES C')
    end(b)


def functions(t):
    t.send('TSTSES F\r')
    r = t.wait(rb'print block: \w+')
    time.sleep(.3)
    t.send('abcdefg\r')
    r += t.wait(PROMPT)
    assert 'FE06 = end of TPA' in r, r
    assert 'done' in r and 'BAD' not in r and r.count(': ok') == 16, r
    r = t.run('TSTSES E N:') + t.run('BANK 0')
    assert 'error routine: ok' in r and 'Insufficient memory' in r, r


def fcn(port):
    b = start('fcn', port)
    for t in b.t:
        functions(t)
    b.t[0].run('A:')
    pool = cf.ThreadPoolExecutor(2)             # one on A:, the other on M:, together
    b.t[0].run('COPY M:TSTSES.COM A: ;N')
    for f in [pool.submit(functions, t) for t in b.t]:
        f.result()
    end(b)


def both(port):
    src = '\t.Z80\n' + ''.join(f'L{i}:\tLD\tHL,{i}\n\tCALL\tL{i // 2}\n' for i in range(400)) + '\tEND\n'
    src = src.replace('\n', '\r\n').encode()
    b = start('both', port, mram={(0, 'ONE.MAC'): src, (0, 'TWO.MAC'): src.replace(b'HL', b'DE'),
                                      **{(0, f'D{n}.DO'): ''.join(f'TSTSES N D{n}L{i}\r\n' for i in range(9)).encode()
                                         for n in (0, 1)}})
    pool, stop = cf.ThreadPoolExecutor(2), threading.Event()

    def tails(t, n):                            # each command line has its own names
        i = 0
        while not stop.is_set() or i < 40:
            i += 1
            r = t.run(f'TSTSES N NO{n}{i:03}.X{n}')
            assert f' N NO{n}{i:03}.X{n}/NO{n}{i:03}  X{n} ' in r, r
        return i

    f = [pool.submit(tails, t, n) for n, t in enumerate(b.t)]
    time.sleep(8)
    stop.set()
    count = [x.result() for x in f]
    # DO files in both sessions
    for t, n in zip(b.t, (0, 1)):
        t.buf = b''
        t.send(f'DO D{n}\r')
    for t, n in zip(b.t, (0, 1)):
        r = t.wait(rb'(?s)/D%dL8 .*?>$' % n)
        assert all(f'/D{n}L{i} ' in r for i in range(9)), r
    # a calculation in one session doesn't stop the other
    for calc, other in (b.t, b.t[::-1]):
        calc.buf = b''
        calc.send('TSTSES C\r')
        calc.wait(rb'running')
        n = 0
        while b'calculation' not in calc.buf:
            assert 'TDSGL' in other.run('DIR TDSGL.*')
            n += 1
        assert 'ok' in calc.wait(PROMPT) and n > 1, n

    def work(t, jobs):
        for c in jobs:
            r = t.run(c, seconds=120)
            assert 'copied to' in r or 'No  Fatal' in r, r

    a = ['COPY C:CARD.DAT A:C1.DAT ;N', 'COPY A:C1.DAT M:C2.DAT ;N', 'M80 =ONE', 'COPY M:C2.DAT C:C3.DAT ;N']
    c = ['COPY M:M80.COM A:M1.DAT ;N', 'M80 =TWO', 'COPY A:M1.DAT C:M2.DAT ;N', 'COPY C:M2.DAT M:M3.DAT ;N']
    for j in [pool.submit(work, *x) for x in zip(b.t, (a * 3, c * 3))]:
        j.result()
    b.flush()
    m, r = b.mram(), b.ramd()
    assert m['C2.DAT'][:30000] == r['C1.DAT'][:30000] == RAND[:30000]
    assert m['M3.DAT'] == r['M1.DAT'] == m['M80.COM']
    img = os.path.join(b.tmp, 'after.img')
    b.cmd('sd ' + img)
    c = files(open(img, 'rb').read()[2048 * 512:], 8192, 1024, 768)
    assert c['C3.DAT'][:30000] == RAND[:30000] and c['M2.DAT'] == m['M80.COM']
    assert len(m['ONE.REL']) > 1000 and m['ONE.REL'] != m['TWO.REL']
    end(b)
    return f'{count[0]} and {count[1]} commands at the same time'


def locks(port):
    b = start('locks', port)
    p, q = b.t
    p.run('TSTSES L')                           # makes the file
    for t in b.t:
        t.buf = b''
        t.send('TSTSES L\r')
        t.wait(rb'running')

    def key(t, k):
        t.send(k)
        return t.wait(rb'[0-9A-F]{2}\r\n')[-4:-2]
    got = [key(p, 'l'), key(q, 'l'), key(p, 'u'), key(q, 'l'), key(p, 'l'), key(q, 'u'), key(p, 'l')]
    for t in b.t:
        t.send('q')
        t.wait(PROMPT)
    end(b)
    assert got == ['00', '08', '00', '00', '08', '00', '00'], got


def drives(port):
    """Steps of TSTDRV: function, H, and what to change in the record"""
    prog = {(u, n): COM[0, n] for u in (3, 5, 31) for n in ('TSTDRV.COM', 'DIR.COM', 'MOUNT.COM', 'TYPE.COM')}
    b = start('drives', port, 'TDLGN', mram={**prog, (3, 'USER3.TXT'): b'in user 3\r\n\x1a', (0, 'OUT.DO'): b'DO A:IN\r\n',
                                    (0, 'IN.DO'): b'TSTDRV 0 1 0 FF,0 1 6 FF\r\n'})
    p, q = b.t

    def tst(t, steps, *want):
        r = t.run('TSTDRV ' + steps)
        assert '=' + ' ='.join(want) in ' '.join(r.split()), (steps, r)
        return r

    def offline(t):
        t.buf = b''
        t.send('TYPE C:CARD.DAT\r')
        t.wait(rb'Not ready error, Drive: C \(Retry, Abort\) *$')
        t.run('A')
        return 'Invalid drive' in t.run('DIR C:')
    for t in b.t:                                       # nobody is logged on yet
        tst(t, 'P', '00')
    machine = tst(p, '0 0', '00')
    c = machine.split('=00 ')[1].split()[2]
    assert int(c[:2], 16) < 0x80, machine               # C: is a local disk
    # offline in one session, as before in the other
    tst(p, '0 1 6 FF', '00')
    assert offline(p)
    assert 'CARD' in q.run('DIR C:')
    tst(p, '0 0', '00 ' + ' '.join(machine.split('=00 ')[1].split()[:2]) + ' FF')
    # entries that are not possible: another local drive, a remote one in its place, a wrong number
    for wrong in ('6 FE', '6 80 01 01', '2D 05', '2D 90'):
        tst(p, '0 1 ' + wrong, '03')
    assert 'C: offline' in p.run('MOUNT DISPLAY') and 'C: local' in q.run('MOUNT DISPLAY')
    tst(p, '0 4 6 FF', '03')                            # not for the machine, that would lose data
    tst(p, '0 2', '00')
    assert 'CARD' in p.run('DIR C:')
    # the machine's table is for sessions that log on later
    tst(p, '0 4 2D 80 02 01,0 0', '00', '00 ' + ' '.join(machine.split('=00 ')[1].split()[:15]))
    assert '800102' in tst(p, '0 3', '00')
    assert '800102' not in tst(q, '0 0', '00')
    # a do-file keeps its drive, others can go
    p.run('COPY IN.DO A: ;N')
    p.buf = b''
    p.send('DO OUT\r')
    p.wait(rb'=04 =00 ')
    time.sleep(1)
    assert offline(p)
    tst(p, '0 2', '00')
    # search drive
    p.run('A:')
    found = lambda: '=00' in p.run('TSTDRV 2 0')
    p.run('M:')
    p.run('COPY TSTDRV.COM C: ;N')
    p.run('A:')
    p.run('C:TSTDRV 2 1 0 00')
    assert not found()
    assert '=00' in p.run('C:TSTDRV 2 1 0 03')
    assert found()
    assert '=03' in p.run('C:TSTDRV 2 1 0 11')
    p.run('M:')
    # LOGON limits a user, who can't take that back; the log-off does
    tst(q, 'O,0 1 6 FF', '00', '01')                    # a program that has logged off gets nothing
    tst(q, '0 1 6 FF,1 1 3 03,2 1 0 01,N,0 1 6 00,0 2,1 1 0 00,2 1 0 03,0 4,0 5', *['00'] * 4, *['01'] * 6)
    tst(q, '1 0', '00 03 05')
    for change in ('RESTORE', 'C: OFFLINE', 'P: AS A: ON 0101 ;M'):
        assert 'Only a privileged user' in q.run('MOUNT ' + change)
    assert 'C: offline' in q.run('MOUNT DISPLAY')
    assert 'Non-privileged user' in q.run('DIR 7M:') and 'USER3' in q.run('DIR 3M:')
    assert offline(q)
    for area, prompt in (('0', '5M>'), ('7', '5M>'), ('3', '3M>')):
        r = q.run(area + ':')
        assert prompt in r, r
    assert 'USER3' in q.run('DIR USER3.TXT')
    assert '5M>' in q.run('5:')
    tst(q, 'O', '00')
    tst(q, 'P', '00')
    assert '800102' in tst(q, '0 0', '00')              # a new session gets the machine's table
    assert 'CARD' in q.run('DIR C:')
    tst(p, '0 5,0 2', '00', '00')
    # data that is still in the buffers when the drive goes offline
    tst(p, 'W,0 1 6 FF', '00', '00')
    b.flush()
    img = os.path.join(b.tmp, 'after.img')
    b.cmd('sd ' + img)
    c = files(open(img, 'rb').read()[2048 * 512:], 8192, 1024, 768)
    assert c['KEPT.DAT'][:1024] == b'W' * 1024
    end(b)


def keys(port):
    b = start('keys', port)
    p, q = b.t
    p.send('TSTSES W\r')
    p.wait(rb'running')
    p.send('\x1e')                              # attention, then abort
    p.wait(rb'\x07')
    q.run('DIR')                                # the other session goes on
    p.send('\x03')
    assert 'abort routine: ok' in p.wait(PROMPT)
    p.send('TSTSES W\r')
    p.wait(rb'running')
    p.send('q')
    # 40 command lines at once: the driver holds the terminal off
    for t in b.t:
        t.buf = b''
    q.send(''.join(f'SHOW Q{i:02}.X\r' for i in range(40)))
    r = q.wait(rb'(?s)Q39\.X.*?>$')
    assert all(f'SHOW Q{i:02}.X' in r for i in range(40)), r
    p.send('\x1e')
    p.wait(rb'\x07')
    p.send('\x03')
    p.wait(PROMPT)
    q.s.close()                                 # nobody at UART1: UART0 goes on
    assert 'TDSGL' in p.run('DIR')
    end(b)


def ram(port):
    r = []
    for i, k in enumerate((1, 2, 4, 8)):
        b = start(f'ram{k}', port + 2 * i, ram=k, ramd={(0, 'OLD.DAT'): RAND[:20000]})
        t = b.t[0]
        assert 'copied to' in t.run('COPY A:OLD.DAT M:NEW.DAT ;N')
        assert 'copied to' in t.run('COPY M:M80.COM A: ;N')
        for x in b.t:
            assert 'calculation: ok' in x.run('TSTSES C')
        b.flush()
        assert b.mram()['NEW.DAT'][:20000] == b.ramd()['OLD.DAT'][:20000] == RAND[:20000]
        assert b.ramd()['M80.COM'] == b.mram()['M80.COM']
        r.append(re.search(r'([\d,]+K) free', t.run('DIR A:'))[1])
        end(b)
    return 'free on A: ' + ' '.join(r)


def fatfiles(t):
    """What one user does on O:, a drive with directories"""
    r = t.run('DIR O:')
    assert re.search(r'Directory of O:/ +FAT +local\r', r) and '<DIR>' in r and '1 SUBDIRECTORY, 4 FILES ' in r and 'K free' in r, r
    assert 'O:\\\r' in t.run('CD O:')
    r = t.run('DIR O:SUB')
    assert 'Directory of O:/SUB ' in r and 'DEEP' in r and 'FILE' in r and 'LONGER' in r, r
    # in whole blocks; SDCC 4.5.0 once made 16,711,682K of the first one
    assert re.search(r'FILE +\.TXT +2K', r) and re.search(r'LONGER +\.DAT +6K', r) and '2 FILES 8K, ' in r, r
    r = t.run('DIR O:/SUB/*.TXT')
    assert 'FILE' in r and 'LONGER' not in r, r
    assert 'Directory not found' in t.run('DIR O:/NONE/*.TXT')
    assert 'No directories on this drive' in t.run('DIR M:SUB/X')
    assert 'O:\\\r' in t.run('CD O:')            # DIR has gone back
    assert 'Hello from DOS' in t.run('TYPE O:HELLO.TXT')
    assert 'copied to' in t.run('COPY O:DOS.DAT A: ;N')
    assert 'copied to' in t.run('COPY A:DOS.DAT O:BACK.DAT ;N')
    assert 'calculation: ok' in t.run('O:TSTSES C')     # a program from the FAT disk
    t.run('MKDIR O:/NEW')
    assert 'Unable to create' in t.run('MKDIR O:/NEW')
    assert 'Path not found' in t.run('MKDIR O:/NONE/NEW')
    t.run('CD O:NEW')
    assert 'O:\\NEW\r' in t.run('CD O:')
    assert 'copied to' in t.run('COPY M:M80.COM O: ;N')
    t.run('RENAME O:M80.COM ASM.COM')
    assert 'ASM' in t.run('DIR O:')
    assert 'Unable to remove' in t.run('RMDIR O:/NEW')
    t.run('CD O:..')
    assert 'O:\\\r' in t.run('CD O:')
    t.run('MKDIR O:GONE')
    t.run('RMDIR O:GONE')
    assert 'Directory not found' in t.run('RMDIR O:GONE')
    assert 'Invalid directory' in t.run('CD O:GONE')
    assert 'Not a FAT drive' in t.run('CD M:')
    t.run('DELETE O:OLD.DAT ;N')
    # M80 at work on the FAT disk
    t.run('COPY M:ONE.MAC O: ;N')
    assert 'No  Fatal' in t.run('M80 O:ONE=O:ONE')


BIG = 'M80.COM', 'TSTSES.COM'
SOURCE = ('\t.Z80\r\n' + ''.join(f'L{i}:\tLD\tHL,{i}\r\n' for i in range(300)) + '\tEND\r\n').encode()


def fat(port):
    disk = [('SUB', None), ('SUB/DEEP', None), ('SUB/FILE.TXT', b'x'), ('SUB/LONGER.DAT', RAND[:5000]),
            ('HELLO.TXT', b'Hello from DOS\r\n'), ('DOS.DAT', RAND[:40000]), ('OLD.DAT', RAND[:3000]),
            ('TSTSES.COM', COM[0, 'TSTSES.COM'])]
    for i, s in enumerate(('TDSGL', 'TDBPI', 'TDMUL')):
        b = start('fat-' + s, port + 2 * i, s, mram={(0, 'ONE.MAC'): SOURCE}, fat=disk)
        t = b.t[0]
        fatfiles(t)
        if s == 'TDMUL':
            p, q = b.t
            p.run('CD O:/SUB')                  # each session has its own directory
            q.run('CD O:/NEW')
            assert 'O:\\SUB\r' in p.run('CD O:') and 'O:\\NEW\r' in q.run('CD O:')

            def work(t, k):                     # COPY opens a file for itself alone
                for i in range(6):
                    for c in (f'COPY M:{BIG[k]} O:W{k}{i}.COM ;N', f'COPY O:W{k}{i}.COM A:V{k}{i}.COM ;N'):
                        r = t.run(c, seconds=20)
                        assert 'copied to' in r, r
                    assert f'W{k}{i}' in t.run('DIR O:')
                    if i % 2:
                        t.run(f'DELETE O:W{k}{i}.COM ;N')
            with cf.ThreadPoolExecutor(2) as pool:
                for j in [pool.submit(work, t, k) for k, t in enumerate(b.t)]:
                    j.result()
        b.flush()
        d = Dos(b)
        assert d['BACK.DAT'][:40000] == RAND[:40000] and d['NEW/ASM.COM'] == COM[0, 'M80.COM']
        assert len(d['ONE.REL']) > 500 and '::/OLD.DAT' not in d.list() and '::/GONE/' not in d.list(), d.list()
        if s == 'TDMUL':
            assert all(d[f'{w}/W{k}{i}.COM'] == COM[0, BIG[k]] for k, w in ((0, 'SUB'), (1, 'NEW')) for i in (0, 2, 4))
            assert '::/SUB/W01.COM' not in d.list('/SUB')
        end(b)


# ---- with tdfsd ----------------------------------------------------------------

LOGON = {(31, 'WARMSTRT.AUT'): COM[0, 'LOGON.COM'], (1, 'LOGOFF.COM'): COM[0, 'LOGOFF.COM'],
         (31, 'USERID.SYS'): b'JOHN,,0P\r\nMARY,SECRET,1\r\n'}


SERVERS = []


class Net:
    """The two tdfsd of the lab: 0101h, the controller, and 0102h, a member on the
    same Ethernet segment (UDP multicast) that has the board on its circuit 3"""

    def __init__(self, tmp):
        self.tmp, self.p = tmp, []
        with socket.socket() as s, socket.socket(type=socket.SOCK_DGRAM) as u:
            s.bind(('127.0.0.1', 0))
            u.bind(('127.0.0.1', 0))
            self.port, ether = s.getsockname()[1], u.getsockname()[1]
        for n, conf in (('ctrl', 'listen = none\nnode = 0x0101\nmac = 02:00:54:44:01:01\nprobe = 1\n'),
                        ('memb', f'listen = 127.0.0.1:{self.port}\ncontroller = no\nnode = 0x0102\n'
                                 'local_node = 0x0301\nmac = 02:00:54:44:01:02\n')):
            d = f'{tmp}/{n}'
            os.makedirs(d)
            open(d + '/down.bin', 'wb').write(RAND)
            open(d + '.conf', 'w').write(f'{conf}ether = mcast:230.0.0.1:{ether}\nsysdir = {d}\ndrive A = {d}\n')
            log = open(d + '.log', 'wb')
            self.p.append(subprocess.Popen([TDFSD + '/tdfsd', '-c', d + '.conf', '-vv'], stdout=log, stderr=log))
            SERVERS.append(self.p[-1])
            time.sleep(1)

    def node(self):
        return re.findall(r'is node 0x(03\w\w)', open(self.tmp + '/memb.log').read())[0]

    def file(self, server, name):
        d = f'{self.tmp}/{server}'
        return open(next(f'{d}/{f}' for f in os.listdir(d) if f.upper() == name), 'rb').read()

    def tdattach(self, *args, tool=None):
        r = subprocess.run([tool or TDFSD + '/scripts/tdattach', '-s', f'127.0.0.1:{self.port}', *args, self.node()],
                           capture_output=True, stdin=subprocess.DEVNULL)
        return (r.stdout + r.stderr).decode('latin1')

    def close(self):
        for p in self.p:
            p.kill()


class User(Terminal):
    """Somebody who runs tdattach in a terminal"""

    def __init__(self, net, name, *args, log=None):
        self.name, self.buf, self.log = name, b'', open(log or f'{net.tmp}/{name}.log', 'ab')
        self.pid, self.fd = pty.fork()
        if not self.pid:
            tool = TDFSD + '/scripts/tdattach'
            os.execv(tool, [tool, '-s', f'127.0.0.1:{net.port}', '--as', name, *args, net.node()])
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        try:
            while d := os.read(self.fd, 4096):
                self.log.write(d)
                self.log.flush()
                self.buf += d
        except OSError:
            pass

    def send(self, text):
        os.write(self.fd, text.encode('latin1') if isinstance(text, str) else text)

    def attached(self):
        """The session it gets"""
        return re.search(r'session (\d)( again)?', self.wait(rb'Attached to .*detach\.')).group(0)

    def logon(self, password=None):
        self.send('\r')
        self.wait(rb'user id: *$')
        self.send(self.name + '\r')
        if password:
            self.wait(rb'(?i)password: *$')
            self.send(password + '\r')
        self.wait(PROMPT)

    def leave(self):
        self.send('\x1dd')
        os.waitpid(self.pid, 0)
        time.sleep(.2)
        return self.buf.decode('latin1')

    def vanish(self):
        os.kill(self.pid, signal.SIGKILL)
        os.waitpid(self.pid, 0)


def size(port):
    r = []
    for i, k in enumerate((32768, 999000, 1010000, 1500000, 2097000)):
        b = start(f'size{k}', port + 2 * i, 'TDSGL', fat=[('A.TXT', b'x')], size=dict(size=k, cut=1 << 20))
        line = b.t[0].run('DIR O:')
        out = subprocess.run(['fsck.fat', '-n', '-v', b.tmp + '/card.img.fat'], capture_output=True, text=True).stdout
        used, all_ = map(int, re.search(r'(\d+)/(\d+) clusters', out).groups())
        free = (all_ - used) * int(re.search(r'(\d+) bytes per cluster', out)[1]) // 1024
        want = f'{free:,}K'
        assert f', {want} free\r' in line, (line, want)
        r.append(want)
        end(b)
        os.remove(b.tmp + '/card.img.fat')
    return ' '.join(r)


def net(port):
    n = Net(TOP + '/net-servers')
    b = start('net', port, 'TDBPI', tdfsd=n.port)
    t = b.t[0]
    r = t.run('VER')
    assert re.search(r'\(eZ80, .*, node=0x0[0-9a-f]{3}\)', r) and 'node=0x0000' not in r, r
    for x, s in (('D', 'ctrl'), ('H', 'memb')):
        at = int(b.stat()['ticks'])
        assert 'copied to' in t.run(f'COPY {x}:DOWN.BIN A: ;N')
        speed = len(RAND) / 1000 * 60 / (int(b.stat()['ticks']) - at)
        assert 'copied to' in t.run(f'COPY A:DOWN.BIN {x}:UP.BIN ;N')
        assert n.file(s, 'UP.BIN') == RAND, s
        # directories, on a drive that has another letter on the server
        t.run(f'MKDIR {x}:SUB')
        assert [d for d in os.listdir(f'{n.tmp}/{s}') if d.upper() == 'SUB'], s
        assert 'SUB' in t.run(f'DIR {x}:') and f'{x}:' in t.run(f'CD {x}:SUB')
        t.run(f'CD {x}:/')
        for user in ('0', '1'):         # free space: more than T-function 19 can say
            v = os.statvfs(f'{n.tmp}/{s}')
            free = v.f_bavail * v.f_frsize // 1024
            line = t.run(f'DIR {user}{x}:')
            shown = int(re.search(r'([\d,]+)K free', line)[1].replace(',', ''))
            assert free <= 131068 or abs(shown - min(free, 0xFFFFFFFF)) < 1 << 20, (free, line)
    # where a drive is, and other places for the letter E:
    assert re.search(r'Directory of D:/ +TDFSD +remote 0101 A:\r', t.run('DIR D:'))
    assert re.search(r'Directory of M: +CP/M +local\r', t.run('DIR M:'))
    assert 'E: remote 0101 A:, TDFSD, ' in t.run('MOUNT E: AS A: ON B1')
    assert 'DOWN' in t.run('DIR E:')
    for wrong, why in (('M: AS A: ON 0101', 'That is a local drive'), ('E: AS A: ON 01', 'Invalid node'),
                       ('E: AS A:', 'MOUNT DISPLAY'), ('E: AS Q: ON 0101', 'MOUNT DISPLAY')):
        assert why in t.run('MOUNT ' + wrong), wrong
    assert 'E: offline' in t.run('MOUNT E: OFFLINE') and 'Invalid drive' in t.run('DIR E:')
    assert "the machine's" in t.run('MOUNT RESTORE')
    r = t.run('MOUNT DISPLAY')
    assert 'D: remote 0101 A:\r' in r and 'M: local\r' in r and len(re.findall(r'[A-P]: (?:local|remote|offline)', r)) == 16, r
    b.flush()
    assert b.ramd()['DOWN.BIN'] == RAND
    # a log-off ends a print job on a drive that only the session has
    assert '=00 =00' in ' '.join(t.run('M:TSTDRV 0 1 2D 80 01 01,L F,O').split())
    job = [f for f in os.listdir(f'{n.tmp}/ctrl') if f.upper().startswith('-PRINT-')]
    assert len(job) == 1 and n.file('ctrl', job[0]).startswith(b'JOB'), job
    end(b)
    n.close()
    return f'{speed:.0f} KB/s from tdfsd'


def attach(port):
    n = Net(TOP + '/attach-servers')
    away = b'COPY H:DOWN.BIN A:M1.DAT ;N\r\nCOPY A:M1.DAT A:M2.DAT ;N\r\n'
    b = start('attach', port, 'TDATT', mram={**LOGON, (0, 'AWAY.DO'): away}, tdfsd=n.port)
    assert n.tdattach('--status').count(': free') == 4
    john = User(n, 'JOHN')
    assert john.attached() == 'session 2'
    john.logon()
    functions(john)
    assert 'DOWN' in john.run('DIR H:')
    # the Backspace key of a Linux terminal
    assert 'DOWN' in john.run('DIX\x7fR H:')
    # answers while the terminal of the board calculates
    b.t[0].send('TSTSES C\r')
    b.t[0].wait(rb'running')
    at, k = int(b.stat()['ticks']), 0
    while b'calculation' not in b.t[0].buf:
        assert 'TDATT' in john.run('DIR TDATT.*')
        k += 1
    speed = (int(b.stat()['ticks']) - at) / 60 / max(1, k)
    assert k > 1, k
    b.t[0].wait(PROMPT)
    # a program goes on without its user
    john.run('A:')
    john.send('DO M:AWAY\r')
    john.wait(rb'COPY H:')
    assert 'Session 2 goes on' in john.leave()
    assert re.search(r'session 2: left by JOHN, still logged on in user area 0', n.tdattach('--status'))
    # somebody else gets another session, and not this one
    mary = User(n, 'MARY')
    assert mary.attached() == 'session 3'
    mary.logon('SECRET')
    assert 'left by JOHN' in n.tdattach('--as', 'MARY', '-n', '2', '-c', '')
    assert 'in use by MARY' in n.tdattach('--as', 'JOHN', '-n', '3', '-c', '')
    assert 'has 2 to 5' in n.tdattach('-n', '1', '-c', '')
    time.sleep(3)
    john = User(n, 'JOHN')
    assert john.attached() == 'session 2 again'
    john.wait(PROMPT)
    r = john.run('DIR')
    assert 'M1' in r and 'M2' in r, r
    # attention and abort
    john.send('M:TSTSES W\r')
    john.wait(rb'running')
    john.send('\x1da')
    john.wait(rb'\x07')
    john.send('\x03')
    assert 'abort routine: ok' in john.wait(PROMPT)
    # after a log-off the session is free
    mary.send('LOGOFF\r')
    mary.wait(rb'user id: *$')
    assert 'goes on' not in mary.leave()
    assert 'session 3: free' in n.tdattach('--status')
    # all in use
    more = [User(n, f'U{i}') for i in range(3)]
    assert sorted(u.attached() for u in more) == ['session 3', 'session 4', 'session 5']
    assert 'no session is free' in n.tdattach('-c', '')
    assert 'user id' in n.tdattach('--as', 'BOSS', '-f', '-n', '4', '-p', 'user id: *', '-c', '')
    # the connection is lost: detached after 10 s
    john.vanish()
    assert 'session 2: in use by JOHN' in n.tdattach('--status')
    at = int(b.stat()['ticks'])
    while int(b.stat()['ticks']) < at + 700:
        time.sleep(.05)
    assert 'session 2: left by JOHN' in n.tdattach('--status')
    for u in more:
        u.send('\x1dd')
    # a client of before, which knows nothing of sessions
    if old := os.environ.get('OLDATTACH'):
        assert 'version 3, free' in n.tdattach('--status', tool=old)
        assert 'user id' in n.tdattach('-p', 'user id: *', '-c', '', tool=old)
    end(b)
    n.close()
    return f'DIR takes {speed:.1f} s while the terminal calculates'


def load(port):
    n = Net(TOP + '/load-servers')
    for k in range(5):                          # COPY opens a file for itself alone
        open(f'{n.tmp}/memb/down{k}.bin', 'wb').write(RAND[:20480])
    b = start('load', port, 'TDATT', mram=LOGON, tdfsd=n.port)
    users = [User(n, 'JOHN', '--new', log=f'{n.tmp}/user{i}.log') for i in range(4)]
    for u in users:
        u.attached()
        u.logon()
    pool, stop = cf.ThreadPoolExecutor(5), threading.Event()

    def tails(t, k):
        i = 0
        while not stop.is_set():
            i += 1
            r = t.run(f'TSTSES N NO{k}{i:03}.X{k}')
            assert f' N NO{k}{i:03}.X{k}/NO{k}{i:03}  X{k} ' in r, r
        return i

    f = [pool.submit(tails, t, k) for k, t in enumerate(b.t + users)]
    time.sleep(15)
    stop.set()
    count = sum(x.result() for x in f)

    def work(t, k):
        for c in (f'COPY H:DOWN{k}.BIN A:D{k}.DAT ;N', f'COPY A:D{k}.DAT D:U{k}.DAT ;N', f'COPY A:D{k}.DAT C:E{k}.DAT ;N'):
            r = t.run(c, seconds=120)
            assert 'copied to' in r, r
        assert 'calculation: ok' in t.run('TSTSES C', seconds=120)

    for j in [pool.submit(work, t, k) for k, t in enumerate(b.t + users)]:
        j.result()
    b.flush()
    r = b.ramd()
    assert all(r[f'D{k}.DAT'] == RAND[:20480] == n.file('ctrl', f'U{k}.DAT') for k in range(5))
    end(b)
    n.close()
    return f'{count} commands in 5 sessions'


def speeds(b, hog, other, drives):
    """Characters a second of a DIR while another session calculates (TSTSES S)"""
    def rate(d):
        at = int(b.stat()['ticks'])
        r = other.run('DIR ' + d, seconds=120)
        return len(r) * 60 / (int(b.stat()['ticks']) - at)
    alone = [rate(d) for d in drives]
    hog.buf = b''
    hog.send('TSTSES S\r')
    hog.wait(rb'running')
    busy = [rate(d) for d in drives]
    hog.send('q')
    hog.wait(PROMPT)
    # 120 characters a second: the output waits a tick for each one
    assert all(y > (1000 if d == 'M:' else 250) for d, y in zip(drives, busy)), (alone, busy)
    return ', '.join(f'{d} {y:.0f} (alone {x:.0f})' for d, x, y in zip(drives, alone, busy))


def slow(port):
    b = start('slow', port)
    r = [f'\n  TDMUL: {speeds(b, *x, ("M:",))}' for x in (b.t, b.t[::-1])]
    end(b)
    if TDFSD:
        n = Net(TOP + '/slow-servers')
        for k in range(60):
            open(f'{n.tmp}/memb/file{k}.dat', 'wb').write(b'x')
        b = start('slowatt', port + 2, 'TDATT', mram=LOGON, tdfsd=n.port)
        u = [User(n, 'JOHN', '--new', log=f'{n.tmp}/user{i}.log') for i in range(2)]
        for x in u:
            x.attached()
            x.logon()
        for what, x in (('terminal, attached calculates', (u[0], b.t[0])), ('attached, terminal calculates', (b.t[0], u[0])),
                        ('attached, attached calculates', u)):
            r.append(f'\n  TDATT {what}: {speeds(b, *x, ("M:", "H:"))}')
        end(b)
        n.close()
    return 'characters a second' + ''.join(r)


TDFSD = os.environ.get('TDFSD')
TESTS = [sgl, fcn, both, locks, drives, keys, fat, size, ram, slow] + ([net, attach, load] if TDFSD else [])


def one(n):
    f, t = TESTS[n], time.time()
    try:
        r = f(10000 + os.getpid() % 400 * 100 + 10 * n)
        return True, f'{f.__name__}: ok{f", {r}" if r else ""} ({time.time() - t:.0f} s)'
    except Exception:
        return False, f'{f.__name__}: FAILED\n{traceback.format_exc()}'


if __name__ == '__main__':
    print('logs:', TOP)
    todo = [i for i, f in enumerate(TESTS) if not which or f.__name__ in which]
    ok = True
    with cf.ThreadPoolExecutor(min(3, os.cpu_count())) as pool:
        for good, line in pool.map(one, todo):
            print(line, flush=True)
            ok &= good
    for p in SERVERS:
        p.kill()
    os._exit(not ok)

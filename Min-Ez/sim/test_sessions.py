#!/usr/bin/env python3
"""Starts a TurboDOS system in the simulator of the whole board and checks it.

    test_sessions.py BOARD OUTDIR COMDIR [test]...

BOARD    the simulator (cargo build --release in board/)
OUTDIR   TDLOAD.COM, TDMUL.SYS, TDSGL.SYS and TSTSES.COM
COMDIR   folder with the TurboDOS commands (COPY.COM, DIR.COM, M80.COM, ...)

sgl      TDSGL, the single-user system: shows that the simulator is right
fcn      TDMUL: function calls of a program, on both terminals
both     two sessions at work at the same time: commands with file names, DO files,
         copies between all disks, M80, and a calculation in the other session
locks    record locks between the two sessions
keys     attention and abort keys, pasted text, a terminal that is not connected
ram      RAM disk with 512 KB, 1, 2 and 4 MB of RAM

Prints a line per test; exits with 1 if one fails. Console logs are in the folder
that it names.
"""
import concurrent.futures as cf
import os, random, sys, tempfile, threading, time, traceback
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from board import Board, disk, files

exe, out, comdir, *which = sys.argv[1:]
COM = {(0, n.upper()): open(os.path.join(comdir, n), 'rb').read()
       for n in os.listdir(comdir) if n.upper().endswith('.COM')}


def find(name):
    f = next(n for n in os.listdir(out) if n.upper() == name)
    return open(os.path.join(out, f), 'rb').read()


for n in ('TDMUL.SYS', 'TDSGL.SYS', 'TSTSES.COM'):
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


def start(name, port, system='TDMUL', mram=(), **kw):
    tmp = os.path.join(TOP, name)
    os.makedirs(tmp)
    b = Board(exe, LOADER, tmp, port, 'M:' + system, mram={**COM, **dict(mram)}, card=card(tmp + '/card.img'), **kw)
    for t in b.t[:1 if system == 'TDSGL' else 2]:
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
        r.append(t.run('DIR A:').split('REMAINING')[0].split()[-1])
        end(b)
    return 'free on A: ' + ' '.join(r)


TESTS = [sgl, fcn, both, locks, keys, ram]


def one(n):
    f, t = TESTS[n], time.time()
    try:
        r = f(7300 + 20 * n)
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
    os._exit(not ok)

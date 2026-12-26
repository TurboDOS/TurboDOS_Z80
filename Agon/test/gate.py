#!/usr/bin/env python3
"""Boot TurboDOS for the AgonLight2 in the Agon emulator and check it.

    Agon/test/gate.py OUTDIR COMDIR [sgl|net|card]...

OUTDIR   output of Agon/build.sh
COMDIR   folder with the TurboDOS commands (COPY.COM, DATE.COM, DIR.COM, ...)
sgl      AGSGL: disks, clock, console
net      AGNET over UART1 (a TCP connection) with a tdfsd that is a member
         (node 0102h, circuit 3), and through it the controller (node 0101h)
card     AGSGL from a FAT32 card image, so with MOS's own SD card code
         (needs the Python package pyfatfs)

AGON_EMU agon-cli-emulator of fab-agon-emulator with test/emulator.patch,
         started from its own folder, where its MOS is
TDFSD    the tdfsd program (net)

All three run at the same time. Prints a line per check; exits with 1 if one
fails, and keeps the console logs in the folder that it names.
"""
import concurrent.futures as cf
import glob, os, random, re, signal, socket, subprocess, sys, tempfile, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cpmimg

out, comdir, *which = sys.argv[1:]
EMU = os.path.abspath(os.environ['AGON_EMU'])
EMUDIR = EMU.split('/target/')[0]
RAND = random.Random(1).randbytes(100096)       # whole records
UGLY = bytes([0x7E, 0x7D]) * 5000 + bytes(112)  # doubled in tdfsd's frames
PROMPT = rb'\d+[A-P]>$'


class Agon:
    def __init__(self, sd, log, args=(), env=()):
        self.buf, self.log = b'', open(log, 'wb')
        self.p = subprocess.Popen([EMU, *args, '--sdcard', sd] if sd else [EMU, *args],
                                  cwd=EMUDIR, stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.STDOUT, env={**os.environ, **dict(env)})
        threading.Thread(target=self._read, daemon=True).start()

    def _read(self):
        while c := os.read(self.p.stdout.fileno(), 4096):
            self.log.write(c)
            self.log.flush()
            self.buf += c

    def wait(self, pattern, seconds=30):
        end = time.time() + seconds
        while time.time() < end:
            if re.search(pattern, self.buf):
                r, self.buf = self.buf, b''
                return r.decode('latin1')
            time.sleep(.05)
        raise TimeoutError(f'no {pattern!r}, but {self.buf[-120:]!r}')

    def send(self, line):
        self.p.stdin.write(line.encode() + b'\n')
        self.p.stdin.flush()

    def not_ready(self, line):
        time.sleep(.3)
        self.buf = b''
        self.send(line)
        self.wait(rb'Not ready error')
        self.p.stdin.write(b'A')
        self.send('')
        self.wait(PROMPT)

    def cmd(self, line, seconds=30):
        time.sleep(.3)
        self.buf = b''
        self.send(line)
        return self.wait(rb'(?s)\n.*' + PROMPT, seconds)

    def start(self, command):
        time.sleep(3)
        self.send('cd td')
        time.sleep(1)
        self.send(command)
        return self.wait(PROMPT)

    def stop(self):
        self.p.kill()
        self.p.wait()


def images(d):
    """Fill folder d as the SD card: C: with everything, D: to J: empty."""
    os.makedirs(d)
    for f in ('tdos.bin', 'agload.com'):
        open(f'{d}/{f}', 'wb').write(open(f'{out}/{f}', 'rb').read())
    c = cpmimg.new()
    for f in [f'{out}/agsgl.sys', f'{out}/agnet.sys', *sorted(glob.glob(f'{comdir}/*.COM'))]:
        cpmimg.write(c, os.path.basename(f), open(f, 'rb').read())
    cpmimg.write(c, 'RAND.BIN', RAND)
    cpmimg.write(c, 'UGLY.BIN', UGLY)
    open(f'{d}/cpmc.dsk', 'wb').write(c)
    for x in 'defghij':
        open(f'{d}/cpm{x}.dsk', 'wb').write(cpmimg.new())


def image_file(d, x, name):
    return cpmimg.read(bytearray(open(f'{d}/cpm{x}.dsk', 'rb').read()), name)


def seconds(text):
    h, m, s = map(int, re.search(r'(\d+):(\d+):(\d+)', text).groups())
    return h * 3600 + m * 60 + s


def sgl(check, tmp):
    images(f'{tmp}/sd/td')
    a = Agon(f'{tmp}/sd', f'{tmp}/console.log', env={'AGON_RTC': '2028,2,28,23,59,59'}.items())
    try:
        t0 = time.time() + 4                    # start() waits that long before 'tdos'
        t = a.start('tdos')
        check('boots to C>', 'TurboDOS 1.44' in t)
        t1 = a.cmd('date')
        late = (seconds(t1) + 1 - (time.time() - t0) + 43200) % 86400 - 43200
        check('time of the VDP', abs(late) < 2, f'{late:+.1f} s')
        check('bank 1', '1' in a.cmd('bank'))
        a.cmd('copy rand.bin m:')
        a.cmd('copy m:rand.bin d:back.bin')
        for x in 'efghi':                       # with C:, D: and J: 8 open images
            a.cmd(f'copy m:rand.bin {x}:')
        a.send('copy m:rand.bin j:')            # typed while the copy runs
        a.send('dir j:')
        t = a.wait(rb'(?s)>dir j:.*\n.*' + PROMPT)
        check('typed-ahead command runs', 'RAND' in t.split('dir j:')[-1], t)
        a.buf = b''
        a.p.stdin.write(b'\x1e\n')              # attention, then a new line
        a.p.stdin.flush()
        check('attention key rings the bell', '\x07' in a.wait(rb'\x07', 5))
        a.p.stdin.write(b'\x11\n')              # resume
        a.p.stdin.flush()
        a.wait(PROMPT)
        a.not_ready('dir a:')
        t2 = a.cmd('date')
        check('date of the VDP, over midnight, leap year', '29 Feb 28' in t2, t2)
        clock, real = seconds(t2) + 1, time.time() - t0
        check('clock keeps time while MOS works', abs(clock - real) < 2.5, f'{clock} s, real {real:.1f} s')
    finally:
        a.stop()
    check('C: > M: > D: same bytes', image_file(f'{tmp}/sd/td', 'd', 'BACK.BIN') == RAND)
    check('E: to J: same bytes', all(image_file(f'{tmp}/sd/td', x, 'RAND.BIN') == RAND for x in 'efghij'))


def net(check, tmp):
    images(f'{tmp}/sd/td')
    for n in ('ctrl', 'memb'):
        os.makedirs(f'{tmp}/{n}')
        open(f'{tmp}/{n}/DOWN.BIN', 'wb').write(RAND)
    with socket.socket() as s, socket.socket(type=socket.SOCK_DGRAM) as u:
        s.bind(('127.0.0.1', 0))
        u.bind(('127.0.0.1', 0))
        port, uport = s.getsockname()[1], u.getsockname()[1]
    servers = []
    for n, conf in (('ctrl', 'listen = none\nnode = 0x0101\nmac = 02:00:54:44:01:01\nprobe = 1\n'),
                    ('memb', f'listen = 127.0.0.1:{port}\ncontroller = no\nnode = 0x0102\n'
                             'local_node = 0x0301\nmac = 02:00:54:44:01:02\n')):
        open(f'{tmp}/{n}.conf', 'w').write(f'{conf}ether = mcast:230.0.0.1:{uport}\nsysdir = {tmp}/{n}\ndrive A = {tmp}/{n}\n')
        log = open(f'{tmp}/{n}.log', 'wb')
        servers.append(subprocess.Popen([os.environ['TDFSD'], '-c', f'{tmp}/{n}.conf', '-v', '-v'], stdout=log, stderr=log))
        time.sleep(1)
    time.sleep(1)
    a = Agon(f'{tmp}/sd', f'{tmp}/console.log', env={'UART1_TCP': f'127.0.0.1:{port}', 'AGON_RTC': '2028,12,31,9,5,0'}.items())
    try:
        check('boots AGNET', 'TurboDOS 1.44' in a.start('tdos c:agnet'))
        check('last day of a leap year', '31 Dec 28' in a.cmd('date'))
        check('DIR of the controller', 'DOWN' in a.cmd('dir k:'))
        check('DIR of the member', 'DOWN' in a.cmd('dir o:'))
        for x, to in (('k', 'c'), ('o', 'd')):
            t = time.time()
            a.cmd(f'copy {x}:down.bin {to}:', 90)
            check(f'copy from {x.upper()}:', True, f'{len(RAND) / (time.time() - t) / 1000:.1f} KB/s')
            a.cmd(f'copy rand.bin {x}:up.bin', 90)
            a.cmd(f'copy ugly.bin {x}:', 60)
        size = os.path.getsize(f'{tmp}/memb.log')
        boot = int(re.findall('0x0100 up .boot id ([0-9A-F]+)', open(f'{tmp}/memb.log').read())[0], 16)
        # HELLO sent two other fields in place of these bytes once, both zero
        check('boot id is random', boot & 0xFFFF00, f'{boot:08X}')
        servers[1].send_signal(signal.SIGSTOP)  # the Agon takes tdfsd for lost and says HELLO
        time.sleep(7)
        servers[1].send_signal(signal.SIGCONT)
        time.sleep(4)
        check('no restart seen after a pause of tdfsd', 'restarted' not in open(f'{tmp}/memb.log').read()[size:])
        check('DIR after the pause', 'DOWN' in a.cmd('dir o:'))
    finally:
        a.stop()
        for s in servers:
            s.kill()
    srvfile = lambda n, f: open(next(p for p in glob.glob(f'{tmp}/{n}/*') if p.upper().endswith('/' + f)), 'rb').read()
    for x, to, n in (('K', 'c', 'ctrl'), ('O', 'd', 'memb')):
        check(f'{x}: > {to.upper()}: same bytes', image_file(f'{tmp}/sd/td', to, 'DOWN.BIN') == RAND)
        check(f'C: > {x}: same bytes', srvfile(n, 'UP.BIN') == RAND and srvfile(n, 'UGLY.BIN') == UGLY)
    log = open(f'{tmp}/memb.log').read()
    check('node on circuit 3', re.search(r'is node 0x03', log))
    bad = re.search(r'(\d+) bad', log)
    check('no bad frames', bad is None or bad[1] == '0', bad and bad[0])


def card(check, tmp):
    from pyfatfs.PyFat import PyFat
    from pyfatfs.PyFatFS import PyFatFS
    images(f'{tmp}/td')
    img = f'{tmp}/card.img'
    open(img, 'wb').truncate(128 << 20)
    p = PyFat()
    p.mkfs(img, PyFat.FAT_TYPE_FAT32, size=128 << 20, sector_size=512)
    p.close()
    fs = PyFatFS(img)
    fs.makedir('/TD')
    for f in ('tdos.bin', 'agload.com', 'cpmc.dsk', 'cpmd.dsk'):
        with fs.open('/TD/' + f.upper(), 'wb') as o:
            o.write(open(f'{tmp}/td/{f}', 'rb').read())
    fs.close()
    a = Agon(None, f'{tmp}/console.log', ['--sdcard-img', img])
    try:
        check('boots', 'TurboDOS 1.44' in a.start('tdos'))
        a.cmd('copy rand.bin d:', 60)
        a.not_ready('dir e:')
        check('drive without an image is not ready', True)
    finally:
        a.stop()
    fs = PyFatFS(img)
    with fs.open('/TD/CPMD.DSK', 'rb') as f:
        d = bytearray(f.read())
    check('copy on the card: same bytes', cpmimg.read(d, 'RAND.BIN') == RAND)


def run(name):
    tmp = tempfile.mkdtemp(prefix=f'agon-{name}-')
    lines, good = [], [True]

    def check(what, ok, note=''):
        good[0] &= bool(ok)
        lines.append(f'{name}: {what}: {"PASS" if ok else "FAIL"}' + (f' ({note})' if note and (not ok or len(str(note)) < 40) else ''))
    try:
        globals()[name](check, tmp)
    except Exception as e:
        check(repr(e), False)
    print('\n'.join(lines + [f'{name}: logs in {tmp}']), flush=True)
    return good[0]


with cf.ThreadPoolExecutor() as ex:
    sys.exit(0 if all(list(ex.map(run, which or ['sgl', 'net', 'card']))) else 1)

#!/usr/bin/env python3
"""Boot TurboDOS for the AgonLight2 in the Agon emulator and check it.

    Agon/test/gate.py OUTDIR COMDIR [test]...

OUTDIR   output of Agon/build.sh
COMDIR   folder with the TurboDOS commands (COPY.COM, DATE.COM, DIR.COM,
         PRINT.COM, QUEUE.COM, ...)
sgl      AGSGL: disks, clock, console
net      AGNET over UART1 (a TCP connection) with a tdfsd that is a member
         (node 0102h, circuit 3), and through it the controller (node 0101h).
         Also prints on the controller, as eth and ethbad do
card     AGSGL from a FAT32 card image, so with MOS's own SD card code
         (needs the Python package pyfatfs)
eth      AGETH over the emulator's ENC28J60, with the controller and a member on
         the same Ethernet segment (UDP multicast) and other traffic on it. From
         a card image, so MOS's SD card code and the driver share the SPI port
ethbad   the same with lost frames, a transmitter that stalls, and the errata of
         the chip's revision B4
noeth    AGETH without the module: the local drives work
attach   AGATT: the console used from Linux, with tdattach
ses      AGMUL: two sessions, Alt-F1 and Alt-F2, both at work at the same time,
         on the disks and with tdfsd, and keys that must not switch
both     AGALL: session 2 used from Linux while session 1 is on the screen, and
         printing from both
bigses, bigboth   the same two with AGBIG
big      AGBIG: programs up to FE05h, the buffer for the output of the session that
         is not on the screen (longer than the buffer, switches in the middle, with
         somebody attached), and 300 commands in both sessions at the same time
slow     AGBIG: speed of the screen, of an attached session and of tdfsd's drives while a
         program calculates in the other session
enctest  ENCTEST.BIN with the module and tdfsd, without tdfsd, without a link
         and without the module

xfer     MOSXFER under AGSGL, on a card image: files both ways, text, long names,
         patterns, DO files, the disk images refused, dates, an abort. Checks the
         card with fsck.fat (package dosfstools) if it is there
bigxfer  the same with AGBIG, while the other session copies on the same card, and
         with a network drive

AGON_EMU agon-cli-emulator of fab-agon-emulator with test/emulator.patch,
         started from its own folder, where its MOS is
TDFSD    the tdfsd program (all but sgl, card and noeth)
TDATTACH scripts/tdattach of TurboDOS/tdfsd (attach, both, bigboth, big, slow)

pkg      the package of package/mkpackage.py, if PACKAGE is its folder: starts it,
         assembles a driver, links, installs, compares, and opens a file in TE

All run at the same time. Prints a line per check; exits with 1 if one
fails, and keeps the console logs in the folder that it names.
"""
import concurrent.futures as cf
import glob, importlib.machinery, os, random, re, shutil, signal, socket, subprocess, sys, tempfile, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cpmimg

out, comdir, *which = sys.argv[1:]
EMU = os.path.abspath(os.environ['AGON_EMU'])
EMUDIR = EMU.split('/target/')[0]
RAND = random.Random(1).randbytes(100096)       # whole records
UGLY = bytes([0x7E, 0x7D]) * 5000 + bytes(112)  # doubled in tdfsd's frames
BIG = RAND * 8
# Program that asks for a key all the time (C-function 6) and prints it as two
# letters, A = 0 to P = 15. q ends it
KEYS = bytes.fromhex('0E061EFFCD0500 B728F6 FE71C8 F50F0F0F0FCD1B01 F1CD1B01 18E5 E60FC6415F0E02C30500')
PROMPT = rb'\d+[A-P]>$'
PAPER = b''.join(b'Line %03d for the printer\r\n' % i for i in range(20)) + b'\f'
# LST.COM prints PAPER with C-function 5: LD HL,PAPER / loop: LD A,(HL), OR A,
# JP Z,0, PUSH HL, LD E,A, LD C,5, CALL 5, POP HL, INC HL, JR loop
LST = bytes.fromhex('211301 7E B7 CA0000 E5 5F 0E05 CD0500 E1 23 18F0') + PAPER + b'\0'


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
    for f in ('tdos.bin', 'enctest.bin', 'agload.com'):
        open(f'{d}/{f}', 'wb').write(open(f'{out}/{f}', 'rb').read())
    c = cpmimg.new()
    for f in [*(f'{out}/{s}.sys' for s in ('agsgl', 'agnet', 'ageth', 'agatt', 'agmul', 'agall', 'agbig')), *sorted(glob.glob(f'{comdir}/*.COM'))]:
        cpmimg.write(c, os.path.basename(f), open(f, 'rb').read())
    cpmimg.write(c, 'RAND.BIN', RAND)
    cpmimg.write(c, 'UGLY.BIN', UGLY)
    cpmimg.write(c, 'LST.COM', LST)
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
        check('boots to C>', 'TurboDOS 1.45' in t)
        t1 = a.cmd('date')
        late = (seconds(t1) + 1 - (time.time() - t0) + 43200) % 86400 - 43200
        check('time of the VDP', abs(late) < 2, f'{late:+.1f} s')
        check('bank 1', '1' in a.cmd('bank'))
        check('VER', 'TurboDOS 1.45 (eZ80, BDOS=0x0031, node=0x0000)' in a.cmd('ver'))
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


def start_servers(tmp, listener='memb'):
    """Controller and member. Returns them, the TCP port of LISTENER, the multicast port."""
    for n in ('ctrl', 'memb'):
        os.makedirs(f'{tmp}/{n}')
        open(f'{tmp}/{n}/DOWN.BIN', 'wb').write(RAND)
    with socket.socket() as s, socket.socket(type=socket.SOCK_DGRAM) as u:
        s.bind(('127.0.0.1', 0))
        u.bind(('127.0.0.1', 0))
        port, uport = s.getsockname()[1], u.getsockname()[1]
    servers = []
    listen = lambda n: f'listen = 127.0.0.1:{port}\n' if n == listener else 'listen = none\n'
    for n, conf in (('ctrl', listen('ctrl') + 'node = 0x0101\nmac = 02:00:54:44:01:01\nprobe = 1\n'),
                    ('memb', listen('memb') + 'controller = no\nnode = 0x0102\n'
                             'local_node = 0x0301\nmac = 02:00:54:44:01:02\n')):
        open(f'{tmp}/{n}.conf', 'w').write(f'{conf}ether = mcast:230.0.0.1:{uport}\nsysdir = {tmp}/{n}\ndrive A = {tmp}/{n}\n')
        log = open(f'{tmp}/{n}.log', 'wb')
        servers.append(subprocess.Popen([os.environ['TDFSD'], '-c', f'{tmp}/{n}.conf', '-v', '-v'], stdout=log, stderr=log))
        time.sleep(1)
    return servers, port, uport


def printing(check, a, tmp, slow=1):
    """Print on printer A: of the controller, spooled, queued and direct"""
    def printed(what, *commands):
        before = set(glob.glob(f'{tmp}/ctrl/spool/*.prn'))
        text = ''.join(a.cmd(c, 30 * slow) for c in commands)
        end = time.time() + 5
        while not (new := set(glob.glob(f'{tmp}/ctrl/spool/*.prn')) - before) and time.time() < end:
            time.sleep(.1)
        data = [open(f, 'rb').read() for f in new]
        check(what, data == [PAPER] and all('/A-' in f for f in new), text + repr(data))

    open(f'{tmp}/ctrl/PAPER.TXT', 'wb').write(PAPER)
    t = a.cmd('print')
    check('PRINT: to the spooler on K:, queue A', re.search(r'(?si)spooler on drive K.*queue A', t), t)
    printed('a program prints, spooled', 'lst')
    check('spool file deleted after printing', not [f for f in os.listdir(f'{tmp}/ctrl') if 'PRINT' in f.upper()])
    printed('QUEUE of a file on K:', 'queue k:paper.txt')
    printed('a program prints, direct', 'print printer=a', 'lst')
    printed('back to the spooler', 'print queue=a', 'lst')


def net(check, tmp):
    images(f'{tmp}/sd/td')
    servers, port, _ = start_servers(tmp)
    time.sleep(1)
    a = Agon(f'{tmp}/sd', f'{tmp}/console.log', env={'UART1_TCP': f'127.0.0.1:{port}', 'AGON_RTC': '2028,12,31,9,5,0'}.items())
    try:
        check('boots AGNET', 'TurboDOS 1.45' in a.start('tdos c:agnet'))
        check('last day of a leap year', '31 Dec 28' in a.cmd('date'))
        check('DIR of the controller', 'DOWN' in a.cmd('dir k:'))
        check('DIR of the member', 'DOWN' in a.cmd('dir o:'))
        for x, to in (('k', 'c'), ('o', 'd')):
            t = time.time()
            a.cmd(f'copy {x}:down.bin {to}:', 90)
            check(f'copy from {x.upper()}:', True, f'{len(RAND) / (time.time() - t) / 1000:.1f} KB/s')
            a.cmd(f'copy rand.bin {x}:up.bin', 90)
            a.cmd(f'copy ugly.bin {x}:', 60)
        printing(check, a, tmp)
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
    for x, to, n in (('K', 'c', 'ctrl'), ('O', 'd', 'memb')):
        check(f'{x}: > {to.upper()}: same bytes', image_file(f'{tmp}/sd/td', to, 'DOWN.BIN') == RAND)
        check(f'C: > {x}: same bytes', server_file(tmp, n, 'UP.BIN') == RAND and server_file(tmp, n, 'UGLY.BIN') == UGLY)
    log = open(f'{tmp}/memb.log').read()
    check('node on circuit 3', re.search(r'is node 0x03', log))
    bad = re.search(r'(\d+) bad', log)
    check('no bad frames', bad is None or bad[1] == '0', bad and bad[0])


def server_file(tmp, n, f):
    return open(next(p for p in glob.glob(f'{tmp}/{n}/*') if p.upper().endswith('/' + f)), 'rb').read()


def card_image(tmp, more={}):
    """A FAT32 card with C: and D:. more = files for C:"""
    from pyfatfs.PyFat import PyFat
    from pyfatfs.PyFatFS import PyFatFS
    images(f'{tmp}/td')
    c = bytearray(open(f'{tmp}/td/cpmc.dsk', 'rb').read())
    for f, d in more.items():
        cpmimg.write(c, f, d)
    open(f'{tmp}/td/cpmc.dsk', 'wb').write(c)
    img = f'{tmp}/card.img'
    open(img, 'wb').truncate(128 << 20)
    p = PyFat()
    p.mkfs(img, PyFat.FAT_TYPE_FAT32, size=128 << 20, sector_size=512)
    p.close()
    fs = PyFatFS(img)
    fs.makedir('/TD')
    for f in ('tdos.bin', 'enctest.bin', 'agload.com', 'cpmc.dsk', 'cpmd.dsk'):
        with fs.open('/TD/' + f.upper(), 'wb') as o:
            o.write(open(f'{tmp}/td/{f}', 'rb').read())
    fs.close()
    return img


def from_card(img, disk, name):
    from pyfatfs.PyFatFS import PyFatFS
    fs = PyFatFS(img)
    with fs.open('/TD/' + disk, 'rb') as f:
        return cpmimg.read(bytearray(f.read()), name)


def card(check, tmp):
    img = card_image(tmp)
    a = Agon(None, f'{tmp}/console.log', ['--sdcard-img', img])
    try:
        check('boots', 'TurboDOS 1.45' in a.start('tdos'))
        a.not_ready('dir e:')
        check('drive without an image is not ready', True)
        # Then a reset. RAND.BIN ends with half a sector, so nothing may follow
        # the copy: any other work can make MOS write what it still holds
        a.cmd('copy rand.bin d:', 60)
        time.sleep(3)
    finally:
        a.stop()
    check('copy on the card, then a reset: same bytes', from_card(img, 'CPMD.DSK', 'RAND.BIN') == RAND)


def noise(port, stop):
    """Other machines on the segment: broadcasts, and tdfsd frames for somebody else"""
    s = socket.socket(type=socket.SOCK_DGRAM)
    other = bytes.fromhex('020000000002')
    frames = [to + bytes.fromhex('020000000001') + rest for to, rest in (
        (b'\xff' * 6, b'\x08\x06' + bytes(46)), (b'\xff' * 6, b'\x08\x00' + bytes(1486)),
        (other, bytes.fromhex('88b5 0000 0401') + bytes(42)))]
    while not stop.wait(.01):
        for f in frames:
            s.sendto(f, ('230.0.0.1', port))


def eth(check, tmp, env={}, files=('DOWN.BIN', 'RAND.BIN', 'UGLY.BIN'), slow=1):
    img = card_image(tmp)
    servers, _, uport = start_servers(tmp)
    stop = threading.Event()
    threading.Thread(target=noise, args=(uport, stop), daemon=True).start()
    a = Agon(None, f'{tmp}/console.log', ['--sdcard-img', img], env={'ENC28J60': f'mcast:230.0.0.1:{uport}', **env}.items())
    ctrl = lambda: open(f'{tmp}/ctrl.log').read()
    try:
        check('boots AGETH', 'TurboDOS 1.45' in a.start('tdos c:ageth'))
        t = a.cmd('ver')
        check('VER', re.search(r'\(eZ80, .*, node=0x0[0-9a-f]{3}\)', t) and 'node=0x0000' not in t, t)
        check('DIR of the controller', 'DOWN' in a.cmd('dir k:', 30 * slow))
        check('DIR of the member', 'DOWN' in a.cmd('dir o:', 30 * slow))
        for x, to in (('k', 'c'), ('o', 'd')):
            for f in files:
                t = time.time()
                if f == 'DOWN.BIN':
                    a.cmd(f'copy {x}:down.bin {to}:', 60 * slow)
                else:
                    a.cmd(f'copy {f} {x}:{"up.bin" if f == "RAND.BIN" else ""}', 60 * slow)
                check(f'copy {f} ' + (f'from {x.upper()}:' if f == 'DOWN.BIN' else f'to {x.upper()}:'), True,
                      f'{(10 if f == "UGLY.BIN" else 100) / (time.time() - t):.1f} KB/s')
        printing(check, a, tmp, slow)
        size = len(ctrl())
        servers[0].send_signal(signal.SIGSTOP)  # the Agon takes tdfsd for lost and says HELLO
        time.sleep(9)
        servers[0].send_signal(signal.SIGCONT)
        time.sleep(4)
        check('DIR after a pause of tdfsd', 'DOWN' in a.cmd('dir k:', 30 * slow))
        check('no restart seen after the pause', 'node 0x0120 restarted' not in ctrl()[size:])
        servers[0].kill()                       # another machine takes over as the controller
        conf = open(f'{tmp}/ctrl.conf').read()
        open(f'{tmp}/new.conf', 'w').write(conf.replace('02:00:54:44:01:01', '02:00:54:44:01:77'))
        with open(f'{tmp}/new.log', 'wb') as log:
            servers[0] = subprocess.Popen([os.environ['TDFSD'], '-c', f'{tmp}/new.conf', '-v'], stdout=log, stderr=log)
        time.sleep(12)
        check('DIR of a new controller', 'DOWN' in a.cmd('dir k:', 30 * slow))
    finally:
        stop.set()
        a.stop()
        for s in servers:
            s.kill()
    for x, to, n in (('K', 'C', 'ctrl'), ('O', 'D', 'memb')):
        if 'DOWN.BIN' in files:
            check(f'{x}: > {to}: same bytes', from_card(img, f'CPM{to}.DSK', 'DOWN.BIN') == RAND)
        for f, data in (('RAND.BIN', RAND), ('UGLY.BIN', UGLY)):
            if f in files:
                check(f'{f} C: > {x}: same bytes', server_file(tmp, n, 'UP.BIN' if f == 'RAND.BIN' else f) == data)
    log = open(f'{tmp}/console.log', errors='replace').read()
    boot = re.search(r'node 0x0100 up .boot id ([0-9A-F]+)', ctrl())
    check('boot id is random', boot and int(boot[1], 16) & 0xFFFF00, boot and boot[1])
    check('node on circuit 1', re.search(r'is node 0x01', ctrl()))
    check('chip set up', 'mac [02, 00, 54, 44, 28, 60] filter a0 macon 01 32 40 gaps 12 12 0c max 1518 phy 0000 0100 3476' in log)
    check('nothing the chip objects to', 'misuse' not in log, re.findall('misuse.*', log))


def ethbad(check, tmp):
    eth(check, tmp, {'ENC_LOSS': '2', 'ENC_STALL': '50', 'ENC_REV': '4'}, ('UGLY.BIN',), 2)


def noeth(check, tmp):
    images(f'{tmp}/sd/td')
    a = Agon(f'{tmp}/sd', f'{tmp}/console.log')
    try:
        check('boots AGETH', 'TurboDOS 1.45' in a.start('tdos c:ageth'))
        a.send('dir k:')
        check('network drive gives an error', 'rror' in a.wait(rb'rror', 20))
        a.p.stdin.write(b'A')
        a.send('')
        a.wait(PROMPT)
        check('local drive works', 'RAND' in a.cmd('dir c:'))
    finally:
        a.stop()


def gather(s, end, seconds=20):
    """Output of the attached console, up to END"""
    got, t = b'', time.time()
    while not re.search(end, got):
        if time.time() - t > seconds:
            raise TimeoutError(f'attached: no {end!r}, but {got[-200:]!r}')
        got += s.io()[1]
    return got.decode('latin1')


def keys(s, text):
    for c in text.encode():
        while not s.io(c)[0]:
            pass


def attach(check, tmp):
    td = importlib.machinery.SourceFileLoader('tdattach', os.environ['TDATTACH']).load_module()
    img = card_image(tmp)
    servers, port, uport = start_servers(tmp, 'ctrl')
    for i in range(160):                        # DIR stops twice: "<CR> to Continue"
        open(f'{tmp}/ctrl/F{i:03}.TXT', 'w').close()
    a = Agon(None, f'{tmp}/console.log', ['--sdcard-img', img], env={'ENC28J60': f'mcast:230.0.0.1:{uport}'}.items())

    try:
        check('boots AGATT', 'TurboDOS 1.45' in a.start('tdos c:agatt'))
        node = int(re.search(r'is node (0x01[2-9A-F][0-9A-F])', open(f'{tmp}/ctrl.log').read())[1], 16)
        s = td.Session(td.Link('127.0.0.1', port), node)
        check('attached, version 2', s.on and s.version == 2)
        other = td.Session(td.Link('127.0.0.1', port), node)
        check('second one is told who is attached', other.busy and other.owner == s.link.node)
        a.buf, t = b'', time.time()
        keys(s, 'dir c:\r')
        t1 = gather(s, PROMPT)
        t2 = a.wait(rb'(?s)\n.*' + PROMPT)
        check('DIR typed from Linux', 'RAND' in t1, f'{time.time() - t:.1f} s')
        check('the local console shows it too', 'RAND' in t2)
        a.send('date')
        check('typed locally, seen from Linux', re.search(r'\d+:\d+:\d+', gather(s, rb'(?s)\n.*' + PROMPT)))
        keys(s, 'dir k:\r')
        gather(s, b'Continue')
        t = time.time()
        while time.time() < t + 12:             # longer than ATTTMO
            s.io()
            time.sleep(.1)
        check('waits at <CR> to Continue, still attached', s.on)
        keys(s, '\r')
        gather(s, b'Continue')
        s.end()
        s.link.sock.close()
        s = td.Session(td.Link('127.0.0.1', port), node)
        check('attach at <CR> to Continue', s.on)
        keys(s, '\r')
        check('and answer it', 'REMAIN' in gather(s, PROMPT).upper())
        s.lock()
        a.buf = b''
        keys(s, 'date\r')
        gather(s, rb'(?s)\n.*' + PROMPT)
        check('locked console stays silent', not a.buf, a.buf)
        s.end()
        check('unlocked by the detach', re.search(r'\d+:\d+:\d+', a.cmd('date')))
        s = td.Session(td.Link('127.0.0.1', port), node)
        keys(s, 'type k:down.bin\r')
        time.sleep(1)
        check('attention', s.attention(0x1E) and '\x07' in gather(s, rb'\x07'))
        s.link.sock.close()                     # a client that dies
        a.wait(rb'\x07')
        time.sleep(10)
        a.p.stdin.write(b'\x03\n')              # abort
        a.p.stdin.flush()
        a.wait(PROMPT)
        check('goes on without a client that died', 'RAND' in a.cmd('dir c:'))
        run = subprocess.run([sys.executable, os.environ['TDATTACH'], '-s', f'127.0.0.1:{port}', '-p', '[0-9]+[A-P]>',
                              '-c', 'date', f'{node:04X}'],
                             capture_output=True, timeout=30)
        check('tdattach -c', run.returncode == 0 and re.search(rb'\d+:\d+:\d+', run.stdout), run)
        check('network drive after it', 'DOWN' in a.cmd('dir o:'))
    finally:
        a.stop()
        for p in servers:
            p.kill()


def ses(check, tmp, system='agmul'):
    sd = f'{tmp}/sd/td'
    images(sd)
    c = bytearray(open(f'{sd}/cpmc.dsk', 'rb').read())
    cpmimg.write(c, 'BIG.BIN', BIG)
    cpmimg.write(c, 'KEYS.COM', KEYS)
    cpmimg.write(c, 'BURN.COM', open(f'{out}/burn.com', 'rb').read())
    cpmimg.write(c, 'ONE.DO', b'DIR C:ONE.DO\r\nBANK\r\nDIR C:RAND.BIN\r\n\x1a')
    cpmimg.write(c, 'TWO.DO', b'COPY C:BIG.BIN J:\r\nBANK\r\nDIR C:UGLY.BIN\r\n\x1a')
    open(f'{sd}/cpmc.dsk', 'wb').write(c)
    servers, _, uport = start_servers(tmp)
    a = Agon(f'{tmp}/sd', f'{tmp}/console.log', env={'ENC28J60': f'mcast:230.0.0.1:{uport}'}.items())

    def screen(n, end=PROMPT, seconds=30):
        """Alt-F1 or Alt-F2. The patched emulator takes 1Ch for the Alt key"""
        time.sleep(.3)
        a.buf = b''
        a.send('\x1c\x1bO' + 'PQ'[n - 1])
        return a.wait(rb'(?s)\x1b\[\?47' + b'lh'[n - 1:n] + b'.*' + end, seconds)

    try:
        check(f'boots {system.upper()}', 'TurboDOS 1.45' in a.start(f'tdos c:{system}'))
        check('second session signs on', 'TurboDOS 1.45' in screen(2))
        check('command in session 2', 'RAND' in a.cmd('dir c:'))
        a.cmd('d:')
        screen(1, b'')
        check('session 1 has its own drive', '0C>' in a.cmd('date'))
        check('BANK 0 is refused', 'Insufficient memory' in a.cmd('bank 0'))
        screen(2, b'')
        check('session 2 kept its own', '0D>' in a.cmd('date'))

        # both sessions copy at the same time, with different data in their banks
        a.send('copy c:big.bin e:')
        a.wait(rb'BIG +\.BIN')
        t = time.time()
        check('left during a copy', 'copied' not in screen(1, b''))
        a.cmd('copy c:ugly.bin g:', 60)
        a.cmd('copy c:rand.bin m:', 60)
        a.cmd('copy m:rand.bin h:', 60)
        check('session 1 works during it', True, f'{time.time() - t:.0f} s')
        check('session 2 went on', 'copied' in screen(2, PROMPT, 60), f'{time.time() - t:.0f} s')

        # and over the network
        a.send('copy k:down.bin e:')
        a.wait(rb'DOWN +\.BIN')
        check('left during a copy from tdfsd', 'copied' not in screen(1, b''))
        a.cmd('copy c:rand.bin o:up.bin', 90)
        a.cmd('copy o:down.bin g:', 90)
        screen(2, PROMPT, 90)

        # each session its own DO file: 2 begins, 1 runs its own, 2 goes on
        a.send('do c:two')
        a.wait(rb'BIG +\.BIN')
        screen(1, b'')
        time.sleep(.3)
        a.send('do c:one')
        t = a.wait(rb'(?s)RAND .*' + PROMPT)
        check('DO in session 1', 'UGLY' not in t, t)
        t = screen(2, rb'UGLY .*' + PROMPT)
        check('DO in session 2, left in the middle', 'RAND' not in t, t)

        # a program that waits for a key, then one that never stops asking for one
        a.send('copy')
        a.wait(rb'\* $')
        screen(1, b'')
        check('session 1 works while a program in session 2 waits', 'RAND' in a.cmd('dir m:'))
        screen(2, b'')
        a.cmd('')
        a.send('c:keys')
        time.sleep(2)
        screen(1, b'')
        t = time.time()
        a.cmd('copy m:rand.bin i:', 60)
        check('and while one asks for keys all the time', 'RAND' in a.cmd('dir i:'), f'{time.time() - t:.0f} s')
        screen(2, b'')
        a.send('a\x1bOQ')                       # a, F2 without Alt, RETURN
        t = a.wait(rb'BLEPFB')
        check('F2 without Alt goes to the program', 'GB' in t and '\x1b[?47' not in t, t)
        a.send('\x1b')
        check('and the ESC key', a.wait(rb'BL'))
        a.send('q')
        a.wait(PROMPT)
        a.cmd('')
        check('session 2 ends it', 'RAND' in a.cmd('dir h:'))

        # programs that only calculate
        a.send('c:burn')
        time.sleep(1.5)
        screen(1, b'', 3)
        t = time.time()
        check('session 1 works while session 2 calculates', 'RAND' in a.cmd('dir i:', 10), f'{time.time() - t:.1f} s')
        check('and quickly', time.time() - t < 3)
        a.cmd('copy m:rand.bin f:', 60)
        a.send('c:burn')
        time.sleep(1.5)
        t = screen(2, rb'(GOOD|BAD)[^>]*' + PROMPT, 60)
        check('session 2 calculated right', 'GOOD' in t, t)
        t = screen(1, rb'(GOOD|BAD)[^>]*' + PROMPT, 60)
        check('session 1 too, at the same time', 'GOOD' in t, t)
    finally:
        a.stop()
        for s in servers:
            s.kill()
    for x, f, data in (('e', 'BIG.BIN', BIG), ('i', 'RAND.BIN', RAND), ('f', 'RAND.BIN', RAND), ('g', 'UGLY.BIN', UGLY), ('h', 'RAND.BIN', RAND),
                       ('e', 'DOWN.BIN', RAND), ('g', 'DOWN.BIN', RAND)):
        check(f'{x.upper()}:{f}: same bytes', image_file(sd, x, f) == data)
    check('O:UP.BIN: same bytes', server_file(tmp, 'memb', 'UP.BIN') == RAND)


def both(check, tmp, system='agall'):
    td = importlib.machinery.SourceFileLoader('tdattach', os.environ['TDATTACH']).load_module()
    img = card_image(tmp)
    servers, port, uport = start_servers(tmp, 'ctrl')
    a = Agon(None, f'{tmp}/console.log', ['--sdcard-img', img], env={'ENC28J60': f'mcast:230.0.0.1:{uport}'}.items())
    line = rb'(?s)\n.*' + PROMPT

    def screen(n, end=b''):
        time.sleep(.3)
        a.buf = b''
        a.send('\x1c\x1bO' + 'PQ'[n - 1])
        return a.wait(rb'(?s)\x1b\[\?47' + b'lh'[n - 1:n] + b'.*' + end)

    try:
        check(f'boots {system.upper()}', 'TurboDOS 1.45' in a.start(f'tdos c:{system}'))
        node = int(re.search(r'is node (0x01[2-9A-F][0-9A-F])', open(f'{tmp}/ctrl.log').read())[1], 16)
        s = td.Session(td.Link('127.0.0.1', port), node)
        check('attached', s.on)
        keys(s, '\r')                           # its sign-on waited for the screen
        gather(s, line)
        a.buf = b''
        keys(s, 'dir c:\r')
        check('session 2 from Linux, not on the screen', 'RAND' in gather(s, line))
        check('session 1 shows nothing of it', not a.buf, a.buf)
        keys(s, 'd:\r')
        gather(s, line)
        keys(s, 'copy c:rand.bin d:two.bin\r')
        time.sleep(1)
        check('session 1 works during a copy in 2', 'RAND' in a.cmd('dir c:', 60))
        gather(s, line, 60)
        check('session 1 has its own drive', '0C>' in a.cmd(''))
        printing(check, a, tmp)
        keys(s, 'lst\r')                        # C-function 5 in both
        a.cmd('lst', 60)
        gather(s, line, 60)
        time.sleep(5)
        data = [open(f, 'rb').read() for f in glob.glob(f'{tmp}/ctrl/spool/*.prn')]
        check('both print at the same time', len(data) == 6 and set(data) == {PAPER}, [len(d) for d in data])
        screen(2)
        a.send('date')
        check('typed in session 2, seen from Linux', re.search(r'\d+:\d+:\d+', gather(s, line)))
        a.wait(line)
        a.buf = b''
        keys(s, 'date\r')
        gather(s, line)
        check('and the other way round', re.search(rb'\d+:\d+:\d+', a.wait(line).encode()))
        s.end()
        check('session 2 after the detach', '0D>' in a.cmd('date'))
        screen(1)
        check('session 1 after it', '0C>' in a.cmd('date'))
        s = td.Session(td.Link('127.0.0.1', port), node)
        keys(s, 'dir c:\r')
        check('attached again', s.on and 'RAND' in gather(s, line))
        s.end()
    finally:
        a.stop()
        for p in servers:
            p.kill()
    check('D:TWO.BIN: same bytes', from_card(img, 'CPMD.DSK', 'TWO.BIN') == RAND)



def bigses(check, tmp):
    ses(check, tmp, 'agbig')


def bigboth(check, tmp):
    both(check, tmp, 'agbig')


def functions(check, where, a, bad=()):
    """TSTSES F checks the functions of a program, with buffers up to the end of its bank"""
    a.buf = b''
    a.send('tstses f')
    t = a.wait(rb'print block: \w+')
    time.sleep(1)
    a.send('abcdefg')
    t += a.wait(PROMPT)
    check(f'functions of a program, {where}', 'FE06 = end of TPA' in t and 'done' in t and re.findall('(.*): BAD', t) == [*bad] and t.count(': ok') == 16 - len(bad), t)


def big(check, tmp):
    td = importlib.machinery.SourceFileLoader('tdattach', os.environ['TDATTACH']).load_module()
    sd = f'{tmp}/sd/td'
    images(sd)
    c = bytearray(open(f'{sd}/cpmc.dsk', 'rb').read())
    text = lambda n: b''.join(b'%06d \x1b[3%dmcolour\x1b[0m and text\r\n' % (i, i % 8) for i in range(n))
    line = lambda n: [f'{i:06} \x1b[3{i % 8}mcolour\x1b[0m and text' for i in range(n)]
    # SHORT.COM prints 34 KB, LONG.COM 51 KB
    prints = lambda n: LST[:LST.index(b'\x0e\x05') + 1] + b'\x02' + LST[LST.index(b'\x0e\x05') + 2:-len(PAPER) - 1] + text(n) + b'\0'
    tstses = open(f'{out}/tstses.com', 'rb').read()
    for f, d in (('SHORT.COM', prints(1000)), ('LONG.COM', prints(1500)), ('TSTSES.COM', tstses),
                 *((f'NAMES{x}.DO', b''.join(b'TSTSES N NO%d%03d.X%d\r\n' % (x, i, x) for i in range(300)) + b'\x1a') for x in (1, 2)),
                 ('BURN.COM', open(f'{out}/burn.com', 'rb').read()),
                 *((f'S{n}.DO', b'%s\r\nCOPY C:UGLY.BIN %s:\r\n\x1a' % (f, x))
                   for n, f, x in ((1, b'SHORT', b'E'), (2, b'LONG\r\nLONG', b'F'), (3, b'LONG\r\nLONG', b'G')))):
        cpmimg.write(c, f, d)
    open(f'{sd}/cpmc.dsk', 'wb').write(c)
    servers, port, uport = start_servers(tmp, 'ctrl')
    open(f'{tmp}/ctrl/TSTSES.COM', 'wb').write(tstses)
    a = Agon(f'{tmp}/sd', f'{tmp}/console.log', env={'ENC28J60': f'mcast:230.0.0.1:{uport}'}.items())

    def screen(n, end=b'', seconds=60):
        time.sleep(.3)                          # what comes meanwhile is returned too
        a.send('\x1c\x1bO' + 'PQ'[n - 1])
        return a.wait(rb'(?s)\x1b\[\?47' + b'lh'[n - 1:n] + b'.*' + end, seconds)

    def lines(t):                               # of session 2, without what the driver sends
        t = re.sub(r'(?s)\x1b\[\?47l.*?\x1b\[\?47h', '', t)
        return re.findall(r'\d{6} .*? and text(?=\r?\n)', re.sub(r'\x1b_Kw\$|\x1b\[\?47[lh]', '', t))

    def until(x, seconds=60):                   # the copy after the text is there
        t = time.time()
        while 'UGLY' not in a.cmd(f'dir {x}:'):
            if time.time() - t > seconds:
                return False
            time.sleep(.5)
        return True

    try:
        check('boots AGBIG', 'TurboDOS 1.45' in a.start('tdos c:agbig'))
        t = a.cmd('dir m:')
        check('RAM disk', '160K' in t, t)
        functions(check, 'session 1', a)
        screen(2)
        a.cmd('k:')
        functions(check, 'session 2, on a network drive', a, ['BIOS disk read'])    # tdfsd has no tracks
        a.cmd('c:')

        # the hidden session goes on, and its output comes back complete
        a.send('do c:s1')
        got = a.wait(rb'000010') + screen(1)
        check('hidden session prints 34 KB and goes on', until('e'))
        a.send('burn')                          # and quickly while this one calculates
        time.sleep(1)
        t = time.time()
        got += screen(2, rb'copied.*' + PROMPT)
        check('its output is complete', lines(got) == line(1000), f'{len(lines(got))} lines')
        check('shown in time', time.time() - t < 15, f'{time.time() - t:.1f} s')
        t = screen(1, rb'(GOOD|BAD)[^>]*' + PROMPT)
        check('the other one calculated right', 'GOOD' in t, t)

        # more than the buffer holds; switched away again in the middle
        screen(2)
        a.send('do c:s2')
        got = a.wait(rb'000010')
        got += screen(1)
        check('a full buffer stops the program', not until('f', 8))
        time.sleep(.3)
        a.send('\x1c\x1bOQ')
        got += a.wait(rb'(?s)\x1b\[\?47h.*0008')
        a.send('\x1c\x1bOP')
        got += a.wait(rb'(?s)\x1b\[\?47l')
        check('switched back while the buffer was shown', 'copied' not in got)
        one = a.cmd('dir e:')
        check('session 1 has its screen', 'UGLY' in one and 'colour' not in one, one)
        got += screen(2, rb'copied.*' + PROMPT, 120)
        check('all lines, each once, in order', lines(got) == line(1500) * 2, f'{len(lines(got))} lines')
        check('no switch inside an escape sequence', not re.search(r'\x1b(\[\d*)?\x1b', got))

        # somebody attached to the hidden session: the program never waits
        screen(1)
        node = int(re.search(r'is node (0x01[2-9A-F][0-9A-F])', open(f'{tmp}/ctrl.log').read())[1], 16)
        s = td.Session(td.Link('127.0.0.1', port), node)
        keys(s, 'do c:s3\r')
        t = gather(s, rb'copied(?s:.*)' + PROMPT, 120)
        check('attached, 102 KB', lines(t) == line(1500) * 2, f'{len(lines(t))} lines')
        t = screen(2, rb'copied.*' + PROMPT)
        check('the screen gets the newest', 1500 < len(lines(t)) < 2100 and lines(t) == (line(1500) * 2)[-len(lines(t)):], f'{len(lines(t))} lines')
        screen(1)

        # both sessions start programs at the same moment: each gets its own names
        keys(s, 'do c:names2\r')
        a.buf = b''
        a.send('do c:names1')
        t = gather(s, rb'(?s)NO2299.*/.*' + PROMPT, 120) + a.wait(rb'(?s)NO1299.*/.*' + PROMPT, 120)
        bad = [f'{x}{n:03}' for x in '12' for n in range(300) if f' N NO{x}{n:03}.X{x}/NO{x}{n:03}  X{x} ' not in t]
        check('file names of the two sessions stay apart', not bad, bad[:9])
        s.end()
    finally:
        a.stop()
        for p in servers:
            p.kill()


def slow(check, tmp):
    td = importlib.machinery.SourceFileLoader('tdattach', os.environ['TDATTACH']).load_module()
    sd = f'{tmp}/sd/td'
    images(sd)
    c = bytearray(open(f'{sd}/cpmc.dsk', 'rb').read())
    text = b''.join(b'%06d of a long text to print\r\n' % i for i in range(600))
    prints = LST[:LST.index(b'\x0e\x05') + 1] + b'\x02' + LST[LST.index(b'\x0e\x05') + 2:-len(PAPER) - 1] + text + b'\0'
    cpmimg.write(c, 'TEXT.COM', prints)
    cpmimg.write(c, 'TSTSES.COM', open(f'{out}/tstses.com', 'rb').read())
    open(f'{sd}/cpmc.dsk', 'wb').write(c)
    servers, port, uport = start_servers(tmp, 'ctrl')
    a = Agon(f'{tmp}/sd', f'{tmp}/console.log', env={'ENC28J60': f'mcast:230.0.0.1:{uport}'}.items())

    def screen(n, end=b'', seconds=60):
        time.sleep(.3)
        a.send('\x1c\x1bO' + 'PQ'[n - 1])
        return a.wait(rb'(?s)\x1b\[\?47' + b'lh'[n - 1:n] + b'.*' + end, seconds)

    def rates(run):
        r = []
        for c, size in (('c:text', len(text)), ('copy k:down.bin m: ;n', len(RAND))):
            t = time.time()
            x = run(c)
            assert c == 'c:text' or 'copied' in x, x
            r.append(size / (time.time() - t))
        return r

    def attached(c):
        keys(s, c + '\r')
        return gather(s, rb'(?s)\n.*' + PROMPT, 120)

    try:
        check('boots AGBIG', 'TurboDOS 1.45' in a.start('tdos c:agbig'))
        node = int(re.search(r'is node (0x01[2-9A-F][0-9A-F])', open(f'{tmp}/ctrl.log').read())[1], 16)
        a.cmd('copy k:down.bin m: ;n')
        on = lambda c: a.cmd(c, 120)
        alone = rates(on)
        screen(2)
        a.send('c:tstses s')
        a.wait(rb'running')
        screen(1)
        busy = rates(on)
        screen(2)
        a.send('q')
        a.wait(PROMPT)
        screen(1)
        s = td.Session(td.Link('127.0.0.1', port), node)
        attached('')
        alone += rates(attached)
        a.send('c:tstses s')
        a.wait(rb'running')
        busy += rates(attached)
        s.end()
        for what, x, y, least in zip(('screen', 'copy from tdfsd', 'attached session', 'copy from tdfsd in it'), alone, busy, (3000, 8000, 500, 5000)):
            check(f'{what} while the other session calculates', y > least, f'{y:.0f} a second, alone {x:.0f}')
    finally:
        a.stop()
        for p in servers:
            p.kill()


def enctest(check, tmp):
    img = card_image(tmp)       # MOS sets up the SPI port only for a real card
    servers, _, uport = start_servers(tmp)
    stop = threading.Event()
    threading.Thread(target=noise, args=(uport, stop), daemon=True).start()
    hub = {'ENC28J60': f'mcast:230.0.0.1:{uport}'}

    def test(what, env, end, *expect):
        a = Agon(None, f'{tmp}/{what.replace(" ", "-")}.log', ['--sdcard-img', img], env=env.items())
        try:
            time.sleep(3)
            a.send('cd td')
            time.sleep(1)
            a.send('enctest')
            t = a.wait(end, 15)
            good = 'misuse' not in t
            t = re.sub(r'ENC28J60 receiver.*\n', '', t)     # the emulator's, in between
            check(what, good and all(re.search(e, t) for e in expect), t)
        finally:
            a.stop()
    fine = ('revision 0[46]', 'Buffer: +OK', 'Address: +OK', 'Link: +up')
    try:
        for rev in '6', '4':
            test(f'module and tdfsd, revision {rev}', {**hub, 'ENC_REV': rev}, rb'frames seen', *fine,
                 'node 0101 at 02:00:54:44:01:01, our node is 0120')
        test('no link', {**hub, 'ENC_LINK': '0'}, rb'DOWN.*', *fine[:3])
        test('no module', {}, rb'NOT FOUND.*')
        for s in servers:
            s.kill()
        test('no tdfsd', hub, rb'frames seen', *fine, 'NO ANSWER', '0*[1-9A-F][0-9A-F]*h other')
    finally:
        stop.set()
        for s in servers:
            s.kill()


def xfer(check, tmp, system='agsgl'):
    """MOSXFER on a card image, so with MOS's own FAT code. With AGBIG the other session copies too"""
    from pyfatfs.PyFatFS import PyFatFS
    img = card_image(tmp, {'MOSXFER.COM': open(f'{out}/mosxfer.com', 'rb').read(),
                           'MX.DO': b'MOSXFER MOS:/docs/unix.txt M:DO1.TXT ;NA\r\n'
                                    b'MOSXFER M:DO1.TXT MOS:/docs/FROMDO.TXT ;NA\r\n\x1a',
                           'BUSY.DO': b'COPY C:RAND.BIN D:BUSY.* ;N\r\nMOSXFER D:BUSY.BIN MOS:/docs/ ;N\r\n' * 4 + b'\x1a'})
    unix = b''.join(b'line %d of a text\n' % i for i in range(700))
    dos = unix.replace(b'\n', b'\r\n')
    long = 'My Letter 2026.txt'
    fs = PyFatFS(img)
    fs.makedir('/docs')
    fs.makedir('/docs/sub')
    mos = {'rand.bin': RAND[:99999], long: b'Dear John', 'My Letter 2025.txt': b'older', 'unix.txt': unix,
           'dos.txt': dos, 'empty.bin': b'', 'full.dat': UGLY[:1280]}
    for f, d in mos.items():
        with fs.open('/docs/' + f, 'wb') as o:
            o.write(d)
    fs.close()
    fsck = shutil.which('fsck.fat')
    if fsck:
        subprocess.run([fsck, '-a', img], capture_output=True)      # pyfatfs leaves a wrong free count
    pad = lambda d: d + b'\x1a' * (-len(d) % 128)
    servers = []
    env = {'AGON_RTC': '2028,2,28,23,59,59'}
    if system == 'agbig':
        servers, port, uport = start_servers(tmp)
        env['ENC28J60'] = f'mcast:230.0.0.1:{uport}'
    a = Agon(None, f'{tmp}/console.log', ['--sdcard-img', img], env=env.items())
    MOS, ASK = rb'mos> $', rb'\(y/n\)\? $'

    def x(line, end=MOS, seconds=60):
        time.sleep(.3)
        a.buf = b''
        a.send(line)
        return a.wait(end, seconds)

    def screen(n):
        time.sleep(.3)
        a.send('\x1c\x1bO' + 'PQ'[n - 1])
        return a.wait(rb'\x1b\[\?47' + b'lh'[n - 1:n])
    try:
        a.start('tdos c:' + system)
        x('mosxfer')
        t = x('dir /docs')
        check('DIR', all(re.search(rf' {len(d)}  .*  {re.escape(f)}\r?\n', t, re.I) for f, d in mos.items()) and '<DIR>' in t, t)
        t = x('dir MOS:/docs/*.TXT')
        check('DIR with a pattern', t.count('.txt') == 4 and 'rand' not in t, t)
        x('cd ../docs/./sub/..')
        t = x('cd')
        check('CD', '\n/docs\r' in t.replace('\r\r', '\r') or '\n/docs\n' in t, repr(t))
        check('CD to nothing', 'not found' in x('cd nowhere') and '/docs' in x('cd'))
        x('get rand.bin d:mos.bin')
        t = x(f'get "{long}" d:')
        check('short name for a long one', 'copied to D:MYLETTER.TXT' in t, t)
        t = x('get "My Letter 2025.txt" d:', ASK)
        check('asks before it replaces', 'exists' in t, t)
        t = x('n')
        check('N keeps the file', 'copied' not in t, t)
        t = x('get my*.txt m:')
        check('two files with the same short name', t.count('copied to') == 1 and 'same short name' in t, t)
        x('get rand.bin e:', rb'Not ready error')
        a.p.stdin.write(b'A')                   # aborts MOSXFER
        a.send('')
        a.wait(PROMPT)
        x('mosxfer')
        t = x('get /docs/full.dat d:')
        check('works after an abort', 'copied to D:FULL.DAT' in t, t)
        t = x('get /td/cpmd.dsk m:big.dsk')
        check('TurboDOS disk full', 'disk is full' in t, t)
        x('cd /docs')
        x('ascii')
        x('get unix.txt d:')
        x('get dos.txt d:')
        x('put d:unix.txt textback')
        x('binary')
        x('get empty.bin d:')
        t = x('put d:mos.bin')
        check('PUT', 'copied to /docs/mos.bin' in t, t)
        x('put c:ugly.bin "New Name.bin"')
        x('put c:rand.bin full.dat', ASK)
        x('y')
        t = x('put c:*.com sub')
        n = t.count('copied to /docs/sub/')
        check('PUT with a pattern', n > 10 and f'{n} files copied' in t, t)
        t = x('put 3d:mos.bin')
        check('other user area', 'No files found' in t, t)
        for f in '/td/cpmc.dsk', '../TD/./CPMD.DSK':
            t = x('put c:ugly.bin ' + f)
            check(f'{f} is refused', 'one of your TurboDOS drives' in t, t)
        x('put c:ugly.bin /cpmc.dsk')           # only the name is the same
        x('put c:ugly.bin sub', MOS)
        a.cmd('quit')
        a.cmd('mosxfer mos:/docs/rand.bin c:one.bin')
        a.cmd('mosxfer c:one.bin MOS:/docs/sub/ONE.BIN')
        a.send('do mx')
        t = a.wait(rb'(?s)copied to.*copied to.*' + PROMPT)
        check('in a DO file', t.count('copied to') == 2, t)
        t = a.cmd('mosxfer mos:/nothing c:')
        check('file not found', 'File not found' in t, t)
        if system == 'agbig':
            screen(2)
            a.send('do c:busy')
            time.sleep(2)
            screen(1)
            for i in range(4):
                a.cmd('mosxfer mos:/docs/rand.bin c:two.bin ;n', 120)
                a.cmd(f'mosxfer c:two.bin mos:/docs/two{i}.bin ;n', 120)
                a.cmd(f'copy c:two.bin d:two{i}.bin ;n', 120)
            a.cmd('mosxfer mos:/docs/rand.bin k:net.bin ;n', 120)
            a.cmd('mosxfer k:net.bin mos:/docs/ ;n', 120)
            screen(2)
            time.sleep(1)
            t = a.cmd('dir d:busy.*', 120)
            check('the other session', 'BUSY' in t, t)
        t = a.cmd('dir m:')
        check('nothing remains of the file that did not fit', 'BIG' not in t and 'MYLETTER' in t, t)
        t = a.cmd('date')
        check('clock', '29 Feb 28' in t, t)
    finally:
        a.stop()
        for p in servers:
            p.kill()
    log = open(f'{tmp}/console.log', 'rb').read()
    check("MOS doesn't ask the VDP for the time", b'\x17\0\x87' not in log[log.index(b'TurboDOS'):])
    if fsck:
        r = subprocess.run([fsck, '-n', img], capture_output=True, text=True)
        check('fsck.fat: the card is in order', r.returncode == 0, r.stdout)
    disk = {}
    for f, name, d in (('CPMD.DSK', 'MOS.BIN', pad(RAND[:99999])), ('CPMD.DSK', 'MYLETTER.TXT', pad(b'Dear John')),
                       ('CPMD.DSK', 'FULL.DAT', UGLY[:1280]), ('CPMD.DSK', 'UNIX.TXT', pad(dos)), ('CPMD.DSK', 'DOS.TXT', pad(dos)),
                       ('CPMD.DSK', 'EMPTY.BIN', b''), ('CPMC.DSK', 'ONE.BIN', pad(RAND[:99999])), ('CPMC.DSK', 'RAND.BIN', RAND)):
        check(f'{f} {name}: same bytes', from_card(img, f, name) == d)
    fs = PyFatFS(img)
    files = {'/docs/mos.bin': pad(RAND[:99999]), '/docs/New Name.bin': UGLY, '/docs/full.dat': RAND, '/docs/textback': dos,
             '/docs/sub/one.bin': pad(RAND[:99999]), '/docs/fromdo.txt': dos, '/cpmc.dsk': UGLY,
             '/docs/sub/dir.com': open(f'{comdir}/DIR.COM', 'rb').read(), **{'/docs/' + f: d for f, d in mos.items() if f != 'full.dat'}}
    if system == 'agbig':
        files |= {f'/docs/two{i}.bin': pad(RAND[:99999]) for i in range(4)} | {'/docs/net.bin': pad(RAND[:99999]), '/docs/busy.bin': RAND}
    for f, d in files.items():
        got = None
        for g in f, f.upper():
            try:
                with fs.open(g, 'rb') as o:
                    got = o.read()
                break
            except Exception:
                pass
        check(f'card {f}: same bytes', got is not None and got.rstrip(b'\x1a') == d.rstrip(b'\x1a') and len(got) - len(d) in range(128), None if got is None else len(got))
    when = fs.getinfo('/docs/New Name.bin', ['details']).modified
    check("a new file has TurboDOS's date", when and (when.year, when.month) == (2028, 2), when)


def bigxfer(check, tmp):
    xfer(check, tmp, 'agbig')


def pkg(check, tmp):
    sys.path.insert(0, f'{os.path.dirname(os.path.abspath(__file__))}/../../package')
    import cpmdisk
    top = os.environ['PACKAGE']
    shutil.copytree(f'{top}/sdcard/tdos', f'{tmp}/sd/td')
    disk = f'{tmp}/sd/td/cpmc.dsk'
    built = {u: cpmdisk.read('agon', disk, u) for u in (0, 4)}
    a = Agon(f'{tmp}/sd', f'{tmp}/console.log')
    try:
        check('boots', 'TurboDOS 1.45' in a.start('tdos'))
        check('commands work in user area 4', 'AGSGL' in a.cmd('4:') + a.cmd('dir agsgl.*'))
        for f in ('agcon.rel', 'agload.com', 'agsgl.sys'):
            a.cmd(f'delete {f} ;n')
        check('built files deleted', 'AGLOAD   COM' not in a.cmd('dir agload.*').upper().replace('.', ' '))
        a.cmd('m80 =agcon', 120)
        a.buf = b''
        a.send('do remake')
        a.wait(rb'(?s)GEN AGSGL.*Writing output file.*' + PROMPT, 300)
        a.buf = b''
        a.send('do install c')
        a.wait(rb'(?s)COPY AGSGL.SYS 0C: ;N.*' + PROMPT, 60)
    finally:
        a.stop()
    for f in ('AGCON.REL', 'AGLOAD.COM', 'AGSGL.SYS'):
        check(f'{f} built on the Agon is the same', cpmdisk.read('agon', disk, 4)[f] == built[4][f])
    now = cpmdisk.read('agon', disk, 0)
    check('installed, old system kept', now['AGSGL.SYS'] == now['AGSGLOLD.SYS'] == built[0]['AGSGL.SYS'])
    a = Agon(f'{tmp}/sd', f'{tmp}/console2.log')
    try:
        check('the old system starts', 'TurboDOS 1.45' in a.start('tdos c:agsglold'))
        a.buf = b''
        a.cmd('4:')
        a.buf = b''
        a.send('te agsgl.par')
        a.wait(rb'Tabs changed to spaces', 20)
        a.buf = b''
        a.send('\x1c\x1b')                      # ESC, with no RETURN after it
        check('TE opens a file', 'AGSGL.SYS: AGONLIGHT2' in a.wait(rb'AGSGL.SYS: AGONLIGHT2', 20))
    finally:
        a.stop()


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


with cf.ThreadPoolExecutor(8) as ex:
    sys.exit(0 if all(list(ex.map(run, which or ['sgl', 'net', 'card', 'eth', 'ethbad', 'noeth', 'attach', 'ses', 'both', 'bigses', 'bigboth', 'big', 'slow', 'enctest', 'xfer', 'bigxfer'] + ['pkg'] * ('PACKAGE' in os.environ)))) else 1)

#!/usr/bin/env python3
"""Rebuild a package with its DO files under a running TurboDOS, and compare.

  package/simtest.py BOARD PACKAGEDIR [ALTAIRZ80]

BOARD is the directory with package/board.ini, PACKAGEDIR the directory that
mkpackage.py made. The TurboDOS is the RomWBW release image of this repository
in SIMH AltairZ80, not the board's own system: this tests the sources, the DO
files and the tools, not the drivers. The package goes on drive C: without what
the DO files make, they run, and every file must come out as in the package.
Takes about a minute. Needs pexpect.
"""
import configparser, glob, os, re, shutil, sys, tempfile, time, zipfile
import pexpect
import cpmdisk

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PROMPT = r'\r\n\d+[A-P]>'
C_DRIVE = (1 << 20) + 2 * (8 << 20)             # its place in the image
if len(sys.argv) not in (3, 4):
    sys.exit(__doc__)
board, pkg = sys.argv[1:3]
simh = os.path.abspath(shutil.which(sys.argv[3] if len(sys.argv) > 3 else 'altairz80') or sys.exit('no altairz80'))
ini = configparser.ConfigParser(interpolation=None)
ini.optionxform = str
ini.read(f'{board}/package/board.ini')
users = {n: int(u) for n, u in ini['folders'].items()}
steps = [s.split(':') for s in ini['package']['rebuild'].split()]
BUILT = ('.REL', '.SYS', '.COM')

tmp = tempfile.mkdtemp(prefix='simtest-')
with zipfile.ZipFile(max(glob.glob(f'{ROOT}/images/turbodos-*-z80-simh.zip'))) as z:
    z.extractall(tmp)
run = f'{tmp}/turbodos-z80'
image = f'{run}/turbodos-z80.img'
areas = []
for n, u in users.items():
    d = f'{tmp}/{n}'
    os.mkdir(d)
    files = os.listdir(f'{pkg}/{n}')
    sources = any(f.endswith('.MAC') for f in files)    # a folder that the DO files build
    for f in files:
        if not (sources and f.endswith(BUILT) and f[:-4] + '.C' not in files):
            shutil.copy(f'{pkg}/{n}/{f}', d)
    areas.append(f'{u}={d}')
cpmdisk.make('hd1k', f'{tmp}/c.img', areas)
with open(image, 'r+b') as f:
    f.seek(C_DRIVE)
    f.write(open(f'{tmp}/c.img', 'rb').read()[1 << 20:])


def last(name, folder):
    """The last command that a DO file runs."""
    line = open(f'{pkg}/{folder}/{name}.DO').read().split('\n')[-2].strip()
    return last(line[3:], folder) if line.startswith('DO ') else line


log = open(f'{tmp}/log', 'w')
p = pexpect.spawn(simh, ['turbodos.sim'], cwd=run, encoding='latin1', timeout=60)
p.logfile_read = log
p.expect(PROMPT)
time.sleep(0.5)


def cmd(line, final=None):
    for c in line + '\r':                       # SIMH loses characters that come at once
        p.send(c)
        time.sleep(0.004)
    out = ''
    if final:
        p.expect(re.escape(final), timeout=600)
        out = p.before
    p.expect(PROMPT)
    return out


cmd('C:')
for folder, do in steps:
    cmd(f'{users[folder]}:')
    t = time.time()
    out = cmd(f'DO {do[:-3]}', last(do[:-3], folder))
    print(f'{do}: {time.time() - t:.0f} s, {len(re.findall("No  Fatal", out))} modules without errors')
if 'install' in ini['package']:
    folder, do = ini['package']['install'].split(':')
    cmd(f'{users[folder]}:')
    cmd(f'DO {do[:-3]} C', f'DELETE {users[folder]}C:')      # the end of a DO file with an argument
p.send('\x05')
p.expect('sim>')
p.sendline('exit')
p.expect(pexpect.EOF)

bad = 0
for n, u in users.items():
    new = cpmdisk.read('hd1k', image, u, 2)
    old = {f: open(f'{pkg}/{n}/{f}', 'rb').read() for f in os.listdir(f'{pkg}/{n}')}
    diff = [f for f, d in old.items() if new.get(f.upper()) != d + b'\x1a' * (-len(d) % 128)]
    bad += len(diff)
    print(f'{n}: {len(old)} files, different: {" ".join(diff) or "none"}')
print('FAIL' if bad else 'PASS', tmp)
sys.exit(bad > 0)

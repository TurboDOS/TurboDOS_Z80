#!/usr/bin/env python3
"""Make the standalone TurboDOS package of a board: a zip with the system ready
to run, every source, DO files that rebuild it, a guide and a card image.

  package/mkpackage.py BOARD OUTDIR       BOARD: a directory with package/board.ini
  package/mkpackage.py --guide BOARD      only the PDF of the guide, beside its Markdown file

Everything is built by running the board's own DO files, as TurboDOS would, with
M80, GEN and PACKAGE under emu2. So what is in the zip is what the DO files make.

EMU       the emu2 emulator (TurboDOS/emu2-cpm86-TurboDOS)
TZ80      TZ80.CMD, the Z80 emulator of 8086 TurboDOS
TE, MESCC clones of github.com/MiguelVis/te and github.com/MiguelVis/mescc, for the
          editor and its source; needed if board.ini has the folder EDITOR
SDCC      the C compiler, for DIR and MOUNT: see cmds/build.sh
EZ80ASM   the assembler ez80asm (AgonPlatform/agon-ez80asm), if board.ini has [ez80asm]
DOCTOOLS  docs/tools of TurboDOS86, for the PDF and Word files of the guide (its
          README has the requirements); without it only the Markdown file goes in
"""
import configparser, fnmatch, glob, os, re, shlex, shutil, subprocess, sys, tempfile, zipfile
from concurrent.futures import ThreadPoolExecutor
import cpmdisk

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
EMU = os.environ.get('EMU', os.path.expanduser('~/src/emu2-cpm86/emu2'))
TZ80 = os.environ.get('TZ80', os.path.expanduser('~/src/turbodos86/TZ80.CMD'))
TE = os.environ.get('TE', os.path.expanduser('~/src/te'))
MESCC = os.environ.get('MESCC', os.path.expanduser('~/src/mescc'))
EZ80ASM = os.environ.get('EZ80ASM', 'ez80asm')
TOOLS = ('M80', 'GEN', 'PACKAGE')


def text(src, dest):
    """Copy a text with CR LF line ends."""
    d = open(src, 'rb').read().rstrip(b'\x1a\0').replace(b'\r\n', b'\n')
    open(dest, 'wb').write((d if d.endswith(b'\n') else d + b'\n').replace(b'\n', b'\r\n'))


def z80(line, folder):
    """Run a CP/M command in a directory that has it and TZ80.CMD; return its output."""
    cmd = f'{shlex.quote(EMU)} TZ80.CMD {line.replace(";", chr(92) + ";")}'
    out = subprocess.run(['script', '-qec', cmd, '/dev/null'], cwd=folder, stdin=subprocess.DEVNULL, timeout=120,
                         capture_output=True, env=dict(os.environ, EMU2_CPM_LIST='-')).stdout
    return out.decode('latin1').replace('\r', '')


class Kit:
    """The user areas as directories, and the few commands the DO files use."""
    def __init__(self, areas, commands):
        self.areas, self.commands = areas, commands          # user -> directory
        self.count = 0

    def path(self, name, user):
        """[user]:NAME -> directory, NAME"""
        m = re.fullmatch(r'(?:(\d+)?[A-P]?:)?(.*)', name)
        return self.areas[int(m[1]) if m[1] else user], m[2]

    def do(self, name, user):
        text = open(f'{self.areas[user]}/{name}.DO', encoding='latin1').read()
        # M80 commands that follow each other don't need each other: all at once
        for many, line in re.findall(r'(?m)((?:^M80 .*\n)+)|^(.*)$', text.replace('\r', '')):
            verb, _, tail = line.partition(' ')
            if many:
                with ThreadPoolExecutor(os.cpu_count()) as pool:
                    list(pool.map(lambda x: self.assemble(x, self.areas[user]), many.split('\n')[:-1]))
            elif not line:
                continue
            elif m := re.fullmatch(r'(\d+):', line):
                user = int(m[1])
            elif verb == 'DO':
                self.do(tail, user)
            elif verb == 'COPY':
                self.copy(tail.split(';')[0].split(), user)
            elif verb in TOOLS:
                self.tool(line, verb, self.areas[user])
            else:
                sys.exit(f'{name}.DO: unknown command: {line}')

    def copy(self, args, user):
        src, pattern = self.path(args[0], user)
        dest, new = self.path(args[1], user)
        found = [f for f in os.listdir(src) if fnmatch.fnmatchcase(f, pattern)]
        if not found or new:
            sys.exit(f'COPY {args}: {"a new name is not supported" if new else "file not found"}')
        for f in found:
            shutil.copy(f'{src}/{f}', dest)

    def assemble(self, line, folder):
        """M80 in a directory of its own, so that several can run together."""
        name = line.split('=')[1]
        with tempfile.TemporaryDirectory() as t:
            for f in os.listdir(folder):
                if f == f'{name}.MAC' or f.endswith('.INC'):
                    shutil.copy(f'{folder}/{f}', t)
            self.tool(line, 'M80', t)
            shutil.copy(f'{t}/{name}.REL', folder)

    def tool(self, line, verb, folder):
        self.count += 1
        used = [f'{folder}/{verb}.COM', f'{folder}/TZ80.CMD']
        shutil.copy(f'{self.commands}/{verb}.COM', used[0])
        shutil.copy(TZ80, used[1])
        log = z80(line, folder)
        for f in used:
            os.remove(f)
        for f in os.listdir(folder):                        # emu2 makes lower-case names
            if f != f.upper():
                os.replace(f'{folder}/{f}', f'{folder}/{f.upper()}')
        bad = re.search(r"can't|cannot|invalid|missing|violation|disk is full|not found", log, re.I)
        good = {'M80': re.search(r'(?m)^No  Fatal error', log) and 'no end statement' not in log.lower(),
                'GEN': 'Writing output file' in log and not re.search(r'violation|disk is full', log, re.I),
                'PACKAGE': not bad}[verb]
        if not good:
            sys.exit(f'{log}\nfailed: {line}')


def os_folder(folder):
    """The sources of the operating system, and the DO file that builds them."""
    do = []
    mods = sorted(f for f in os.listdir(ROOT) if f.endswith('.MAC'))
    pkgs = sorted(f for f in os.listdir(f'{ROOT}/pkg') if f.endswith('.PKG'))
    # DIR and MOUNT are C, which TurboDOS can't compile: their source, and the programs from Linux
    subprocess.run([f'{ROOT}/cmds/build.sh', '--c', folder], check=True)
    for f in os.listdir(f'{ROOT}/cmds'):
        if f.endswith(('.c', '.h', '.s')):
            text(f'{ROOT}/cmds/{f}', f'{folder}/{f.upper()}')
    cmds = sorted(f for f in os.listdir(f'{ROOT}/cmds') if f.endswith(('.MAC', '.GEN')) and not f.startswith('DIR.'))
    for sub, names in (('', mods), ('pkg/', pkgs), ('cmds/', cmds)):
        for f in names:
            text(f'{ROOT}/{sub}{f}', f'{folder}/{f}')
    do += [f'M80 ={f[:-4]}' for f in mods] + [f'PACKAGE {f[:-4]}' for f in pkgs]
    for f in cmds:
        if f.endswith('.GEN'):
            do += [f'M80 ={f[:-4]}', f'GEN {f[:-4]}.COM']
    open(f'{folder}/BUILDOS.DO', 'w', newline='\r\n').write('\n'.join(do) + '\n')


def release_image():
    """The SIMH image of the latest release in this repository."""
    return max(glob.glob(f'{ROOT}/images/turbodos-*-z80-simh.zip'))


def release_commands(folder):
    """The 1986 commands, from the release image in this repository."""
    with tempfile.TemporaryDirectory() as t:
        with zipfile.ZipFile(release_image()) as z:
            img = z.extract(next(n for n in z.namelist() if n.endswith('.img')), t)
        for n, d in cpmdisk.read('hd1k', img, 0).items():
            if n.endswith('.COM'):
                open(f'{folder}/{n}', 'wb').write(d)


def check_lines(top, users):
    """TE refuses lines of 80 characters and more."""
    for n in users:
        for f in sorted(os.listdir(f'{top}/{n}')):
            if f.endswith(('.GEN', '.PAR', '.DO')):
                for i, line in enumerate(open(f'{top}/{n}/{f}', encoding='latin1'), 1):
                    if len(line.rstrip('\n')) > 79:
                        sys.exit(f'{n}/{f}, line {i}: longer than 79 characters, TE can\'t open the file')


def editor(folder, run):
    """The editor TE (GNU GPL): source, license and the program with our settings.

    TE.COM is the author's TE_ANSI.COM with the settings of TE.CF, put in by the
    author's TECF. TEDEL.COM is the same for terminals whose Backspace key sends
    DEL. TECF itself stays out: its source is not complete in the repository.
    """
    parts = 'te.c te.h te_ansi.c te_conf.c te_edit.c te_error.c te_file.c te_keys.c te_keys.h te_lines.c te_macro.c ' \
            'te_misc.c te_ui.c make.bat copying.txt'.split()
    parts += sorted(f for f in os.listdir(TE) if f.endswith('.M'))
    for f in parts:
        text(f'{TE}/{f}', f'{folder}/{f.upper()}')
    text(f'{TE}/README.MD', f'{folder}/TE.TXT')
    for f in 'mescc cpm string ctype fileio sprintf xprintf alloc mem conio'.split():      # the compiler's library
        text(f'{MESCC}/{f}.h', f'{folder}/{f.upper()}.H')
    text(f'{ROOT}/package/TE.CF', f'{folder}/TE.CF')
    cf = open(f'{folder}/TE.CF', newline='').read()
    keys = 'key.delRight = ^?\r\nkey.delLeft = ^H'
    if keys not in cf:
        sys.exit('TE.CF: no delRight and delLeft')
    open(f'{folder}/TEDEL.CF', 'w', newline='').write(cf.replace(keys, 'key.delRight = ^H\r\nkey.delLeft = ^?'))
    with tempfile.TemporaryDirectory() as t:
        shutil.copy(TZ80, f'{t}/TZ80.CMD')
        shutil.copy(f'{TE}/TECF.COM', t)
        for n in ('TE', 'TEDEL'):
            shutil.copy(f'{TE}/TE_ANSI.COM', f'{t}/{n}.COM')
            shutil.copy(f'{folder}/{n}.CF', t)
            log = z80(f'TECF PATCH {n}.COM {n}.CF', t)
            for f in os.listdir(t):                         # emu2 makes lower-case names
                os.replace(f'{t}/{f}', f'{t}/{f.upper()}')
            if b'TurboDOS, ANSI' not in open(f'{t}/{n}.COM', 'rb').read():
                sys.exit(f'{log}\nTECF did not change {n}.COM')
            shutil.copy(f'{t}/{n}.COM', run)


def beside_card(ini, top, folder):
    """Files that go on the card beside the disk image, which TurboDOS can't make or reach."""
    for source, name in (ini['ez80asm'].items() if 'ez80asm' in ini else ()):
        r = subprocess.run([EZ80ASM, f'{top}/{source}', f'{folder}/{name}'], capture_output=True, text=True)
        if r.returncode or not os.path.isfile(f'{folder}/{name}'):
            sys.exit(f'{r.stdout}{r.stderr}\nfailed: {EZ80ASM} {source}')
    for source, name in (ini['beside'].items() if 'beside' in ini else ()):
        shutil.copy(f'{top}/{source}', f'{folder}/{name}')


def guide(src, out, name, kinds=('weasyprint', 'docx')):
    tools = os.environ.get('DOCTOOLS')
    if not tools:
        print('DOCTOOLS is not set: no PDF and Word file of the guide')
        return False
    md = open(src, encoding='utf-8').read()
    title, subtitle, edition = re.match(r'# (.*)\n\n_(.*)_\n\n_(.*)_\n', md).groups()
    code = open(f'{tools}/build_pdfs.py').read().split('\nfor folder,title')[0]     # its functions only
    for kind in kinds:
        argv, sys.argv = sys.argv, ['', '', out, kind]
        g = {'__file__': f'{tools}/build_pdfs.py', '__name__': 'build_pdfs'}
        exec(compile(code, 'build_pdfs.py', 'exec'), g)
        sys.argv = argv
        body = re.sub(r'(?m)^_.*_\s*$\n?', '', g['clean'](md, True), count=2)
        # a short guide: no table of contents and no new page for each section
        g['CSS'] += 'h1 { page-break-before: auto; margin-top: 1.4em }'
        g['build'](name, title, None, [re.sub(r'(?m)^##', '#', body)], subtitle=subtitle, toc=False, edition=edition)
    if 'docx' not in kinds:
        return True
    # the same in Word: chapters don't start a new page
    docx = f'{out}/{name}.docx'
    with zipfile.ZipFile(docx) as z:
        parts = {i.filename: z.read(i) for i in z.infolist()}
    parts['word/styles.xml'] = re.sub(rb'<w:pageBreakBefore[^>]*/>', b'', parts['word/styles.xml'])
    with zipfile.ZipFile(docx, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, d in parts.items():
            z.writestr(n, d)
    return True


def main():
    if len(sys.argv) == 3 and sys.argv[1] == '--guide':
        folder = os.path.abspath(sys.argv[2]) + '/package'
        ini = configparser.ConfigParser(interpolation=None)
        if not ini.read(f'{folder}/board.ini'):
            sys.exit(f'{folder}/board.ini is missing')
        name = ini['package']['guide']
        sys.exit(0 if guide(f'{folder}/{name}.md', folder, name, ('weasyprint',)) else 1)
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    board, out = os.path.abspath(sys.argv[1]), os.path.abspath(sys.argv[2])
    ini = configparser.ConfigParser(interpolation=None)
    ini.optionxform = str
    if not ini.read(f'{board}/package/board.ini'):
        sys.exit(f'{board}/package/board.ini is missing')
    p = ini['package']
    for f in (EMU, TZ80):
        if not os.path.isfile(f):
            sys.exit(f'missing: {f} (see the variables in {sys.argv[0]})')
    top = f'{out}/{p["name"]}'
    if os.path.exists(top):
        sys.exit(f'{top} exists already')
    users = {n: int(u) for n, u in ini['folders'].items()}
    for n in users:
        os.makedirs(f'{top}/{n}')
    with tempfile.TemporaryDirectory() as commands:
        release_commands(commands)
        os_folder(f'{top}/OS')
        for n, files in ini['files'].items():
            for f in files.split():
                text(f'{board}/{f}', f'{top}/{n}/{os.path.basename(f)}')
        kit = Kit({u: f'{top}/{n}' for n, u in users.items()}, commands)
        for step in p['rebuild'].split():
            n, do = step.split(':')
            kit.do(do[:-3], users[n])
        print(f'{kit.count} build commands ran without errors')
        omit = ini['commands']['omit'].split()
        for f in sorted(os.listdir(commands)):
            if f[:-4] not in omit:
                shutil.copy(f'{commands}/{f}', f'{top}/RUN/')
    for n, files in ini['run'].items():
        for f in files.split():
            shutil.copy(f'{top}/{n}/{f}', f'{top}/RUN/')
    if 'EDITOR' in users:
        check_lines(top, users)
        editor(f'{top}/EDITOR', f'{top}/RUN/')
    text(f'{board}/package/{p["readme"]}', f'{top}/README.TXT')
    shutil.copy(f'{top}/README.TXT', f'{top}/RUN/')
    shutil.copy(f'{board}/package/{p["guide"]}.md', top)
    guide(f'{board}/package/{p["guide"]}.md', top, p['guide'])
    if 'card' in p:
        os.makedirs(os.path.dirname(f'{top}/{p["card"]}'), exist_ok=True)
        beside_card(ini, top, os.path.dirname(f'{top}/{p["card"]}'))
        cpmdisk.make(p['card_format'], f'{top}/{p["card"]}', [f'{u}={top}/{n}' for n, u in users.items()],
                     ini['commands'].get('visible', '').split())
    with zipfile.ZipFile(f'{top}.zip', 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for folder, _, files in sorted(os.walk(top)):
            for f in sorted(files):
                z.write(f'{folder}/{f}', os.path.relpath(f'{folder}/{f}', out))
    print(f'{top}.zip: {os.path.getsize(top + ".zip") >> 10} KB, '
          + ', '.join(f'{n} {len(os.listdir(f"{top}/{n}"))} files' for n in users))


main()

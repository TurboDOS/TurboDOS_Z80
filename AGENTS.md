# AGENTS.md: working on TurboDOS_Z80

The TurboDOS Z80 1.45 operating-system modules as M80 source (`*.MAC`),
disassembled from the `.REL` files of release 1.43. Every module of that
release has source here and assembles with Microsoft M80; all but those
that 1.44 changes on purpose (`build/changed-1.44.txt`) match the shipped
objects. `Min-Ez/` holds the drivers and systems for the Min-eZ V1.1M
(eZ80F91) board, and `cmds/` the sources of six commands. Read README.md and
Min-Ez/README.md before changing behaviour.

## Git workflow (required)

These rules apply to every agent and every change, including one-line and
documentation changes. They are the same in all TurboDOS repositories. Only
John can waive one, for the change at hand.

"The default branch" is `main`, except in emu2-cpm86-TurboDOS, where it is
`local/cpm86`.

**Branch, commit, pull request**

1. **Never commit or push to the default branch.** Check with
   `git status -sb` before the first edit and again before each commit. If
   you are on the default branch, make a branch first.
2. **Start from the current default branch:** `git fetch origin`, then
   `git switch -c TOPIC origin/DEFAULT`. Use a short topic name
   (`assign-keep-node`), or the branch your session was given. If the
   checkout has someone else's changes, or another agent is using it, leave
   it alone and work in your own `git worktree` or clone.
3. **One subject per branch.** Put unrelated fixes in their own branch and
   pull request. Split large work into commits that each build.
4. **Stage files by name** and read `git diff --cached` before you commit.
   Leave out build outputs, logs, credentials and stray edits.
5. **Push the branch and open a pull request** to the default branch. Work
   that is only in a local clone is not finished.
6. **Don't merge until John says so for that pull request.** Passing checks
   are not permission. Merge with a merge commit, as the history does.
7. **Don't rewrite shared history.** No force-push to the default branch or
   to a branch someone else uses, and no deleting branches, tags or commits
   you didn't make.

If you find you have committed to the default branch but not pushed, move
the commits to a branch. If you have pushed, stop and tell John: don't
revert or force-push on your own.

**Check your work before you ask for a merge**

1. Run the checks in this file that cover what you changed, on the commit
   you push. If you change anything afterwards, run them again.
2. For a bug fix or a new feature, show it working: add or extend a test
   where the repository has a place for one, otherwise run the real program.
3. Read the whole diff against the default branch (`git diff
   origin/DEFAULT...HEAD`) as a reviewer would. Look for leftovers, files
   that don't belong, and documentation the change makes wrong.
4. If the change affects another repository (see "Related repositories"),
   open its pull request too and link the two.
5. In the pull request, say what changed and why, list the commands you ran
   with their results, and list what you did **not** test and why (no
   hardware, no TurboDOS tools, and so on).
6. Report failures as they are. Never skip, weaken or delete a test to make
   it pass, and never write "verified" about something you didn't run.

## Read the TurboDOS manuals first (required)

Before you plan any code, read what the TurboDOS manuals say about the
part you are changing, starting with the Implementor's Guide. TurboDOS
already decides where most things belong: which module, which driver
entry, which message. A plan made from memory, or from how other systems
work, puts things in the wrong place. Example: a plan put the slave
download in the wrong place, while the Implementor's Guide (chapter 5,
"Driver Interface") makes failure recovery and the download the circuit
driver's job, and the CompuPro master circuit driver MCNCPS (TurboDOS86
`MCNCPS.A`) shows how it is done.

Say in your plan, and in the pull request, which chapters you read. If
the manuals and existing code disagree, tell John before you pick one.

Where to find them: the Markdown manuals (converted from the original
manuals, with the 1.43 release updates) are in the TurboDOS86 repository,
[`docs/manuals/`](https://github.com/TurboDOS/TurboDOS86/tree/main/docs/manuals),
which every agent can read; start at its README.md. In a TurboDOS86
checkout they are at `docs/manuals/`. The roadmap and its plans are in
TurboDOS86 [`docs/plans/`](https://github.com/TurboDOS/TurboDOS86/tree/main/docs/plans),
starting at `ROADMAP.md`: read those too before planning bigger work.

Other copies: `/home/jrl/turbodos_docs/markdown/` on nexus2 (the
working copy, with `pdf/` and `docx/` next to it) and
`/mnt/project-files/turbodos_markdown/` in cloud sessions of John's
TurboDOS project. A correction to a manual goes into TurboDOS86
`docs/manuals/` through a pull request, like any other change.

What to read:

| Manual (folder in `docs/manuals/`) | Read it for |
|---|---|
| 8086 Implementor's Guide (`8086-implementors-guide/`) | architecture, system generation (TLINK, .GEN/.PAR), coding conventions, the driver interface (console, disk, circuit, download), the sample drivers |
| Z80 Implementor's Guide (`z80-implementors-guide/`) | the same for Z80 (GEN, M80 drivers): RomWBW work |
| 8086 and Z80 Programmer's Guides | file system, C-functions and T-functions, TASM, TLINK, TBUG |
| User's Guide (`users-guide/`) | commands and what the user sees |
| TurboDOS/PC Guide (`turbodos-pc-guide/`) | TurboDOS/PC and its network driver: tpcnet work |
| `release-1.43-bulletin.md` | what 1.43 changed (T-functions 44-49 and more) |

The module sources in TurboDOS86 (8086) and TurboDOS_Z80 show how the
shipped system does what the manuals describe.

## Driver rules (required)

These rules apply to every TurboDOS driver and every system build
(`.GEN`/`.PAR`), Z80 and 8086. Load the `turbodos-drivers` skill
(`.claude/skills/turbodos-drivers/`) before you write or change a driver: it
has the details and the checklist. ZIG is the Z80 Implementor's Guide, IIG
the 8086 one, both in TurboDOS86 `docs/manuals/`.

**John's rules**

1. **Follow the guides as closely as possible.** Do what the guide and its
   sample drivers (ZIG appendix A, IIG appendix B) do, not what another
   system does.
2. **One driver per device type, each in its own module.** No omnibus
   driver for several kinds of disk. Code that several drivers share, such
   as bank copies, can go in one small common module. The `.GEN` and `.PAR`
   files must show which driver serves which drive, console, printer and
   circuit (DSKAST, CONAST, PTRAST, CKTAST). ZIG5/IIG5 "General Notes",
   ZIG2/IIG2 "Patch Points".
3. **One-time setup code goes in the init segment** (`?INIT?` in M80), so
   that the resident system, and bank 0 of a banked system, keeps as much
   free memory as possible. Code that runs again later, such as setup after
   a disk change, stays resident. ZIG5 "Initialization", ZIG4 "?INIT?
   Segment". The 8086 guide has no init segment.
4. **Load with the standard loader**, OSLOAD (STDLOADR, ZIG1/IIG1 "TurboDOS
   Loader", ZIG2/IIG2 "Sysgen Procedure"), not with a loader of our own.
   Where a CP/M that starts TurboDOS already has an OSLOAD, give ours
   another name: TDLOAD on the Min-eZ.
5. **A system started from CP/M matches CP/M**: the same drive letters, and
   the BIOS's own memory sizing (RAM disk size and place), read at start-up
   instead of fixed in the `.PAR` file.
6. **Slave reset and download belong in the circuit driver**, as in MCNCPS.
   ZIG5/IIG5 "Network Driver".

**From the guides**

* Entry points: `CONDR@`, `LSTDR@`, `DSKDR@`, `CKTDR@` (M80) or `CONDR_`
  ... (TASM), which GEN/TLINK turn into `CONDRA`, `DSKDRB` and so on, and
  `HDWNIT::` for initialisation. ZIG5/IIG5 "General Notes",
  "Initialization".
* Registers: preserve the stack, X and Y (Z80); CS, DS, SS, SP, SI and DI
  (8086). ZIG5/IIG5 "General Notes".
* HDWNIT runs with interrupts off and must not enable them or call WAIT# or
  DELAY#. ZIG5/IIG5 "Initialization".
* Wait with WAIT#/SIGNAL#, DELAY# or a poll routine, "never by spinning in a
  loop". ZIG4/IIG4 "Task Dispatching", "Poll Routines".
* Interrupts: Z80 handlers use INTSTK#/INTSP# and exit with EI/RETI; 8086
  handlers call GETSDS# first and exit with IRET. Only the clock interrupt
  exits through ISRXIT#, at most about 60 times a second. ZIG4/IIG4
  "Interrupt Service", ZIG5/IIG5 "Clock Driver".
* Banked Z80 systems: SELBNK in `?BANK?`, keeping every register but A;
  interrupt handlers work in either bank; DMA only into or out of bank 0.
  ZIG5 "Bank-Select Driver".
* 8086 since 1.43: code under `LOC Code#`, data under `LOC Data#`, the poll
  linkage in the data segment with a third word for the routine, and never
  assume CS = DS. A MEMTBL is required. IIG1 "Memory Model", IIG4 "Poll
  Routines", IIG5 "Memory Table".
* Never store into an external that may be undefined. ZIG4/IIG4 "Undefined
  External References".

Where hardware forces an exception, write down what and why in the driver
header, the README and the pull request. If a rule here and existing code
disagree, tell John before you pick one.

## Layout

| Path | What it is |
|---|---|
| `*.MAC` | OS module sources, LF line ends (`build/verify.sh` converts its copies) |
| `pkg/STD*.PKG` | PACKAGE lists for the seven standard packages; they pick the right `DSKTBL`/`LSTTBL`/`NETTBL` variant (README "Table variants") |
| `build/build-dist.sh OUTDIR` | assemble all modules and build the packages: a Z80 distribution with no 1986 `.REL` file |
| `build/verify.sh [OUTDIR]` | assemble every module and compare it with the shipped 1.43 object (`build/relcmp.py`) |
| `build/changed-1.44.txt` | the modules that differ from 1.43 on purpose |
| `cmds/` | DATE, CD, MKDIR, RMDIR and VER sources, and DIR and MOUNT in C (copies of TurboDOS86 `cmds/`, change them there first), `cmds/build.sh OUTDIR` |
| `tests/fat/` | runs the same file operations on `FATMGR.MAC` and on TurboDOS86 `pcsmp/FATMGR.A`, and compares results and disks; see its README |
| `Min-Ez/` | Min-eZ drivers (`.MAC`, CRLF), `.GEN`/`.PAR` for TDSGL, TDBPI, TDMUL (two sessions, no common memory), TDATT (sessions to attach to) and the loader TDLOAD; its README has the memory map, the drives and the differences from the guide |
| `Agon/` | AgonLight2 (eZ80F92, MOS) drivers (`.MAC`, CRLF), `.GEN`/`.PAR` for AGSGL, AGNET (serial), AGETH (Ethernet; AGATT is the same with ATTACH), AGMUL (AGETH with two sessions), AGALL (AGMUL with ATTACH), AGBIG (two sessions of 63 KB; uses `EZBKMGR` and `EZSES` from `Min-Ez/`), the loader AGLOAD and the command MOSXFER (needs `USRSUP` and `AGMOSF` in the system), `build.sh`, `test/gate.py`; see its README |
| `package/` | `mkpackage.py BOARD OUTDIR` makes the standalone zip of a board (settings in `BOARD/package/`), `simtest.py` rebuilds it under TurboDOS in SIMH and compares; see its README and the skill `turbodos-package` |
| `images/` | the bootable SIMH release image (zip). The standalone package of a board is in the board's directory: `Min-Ez/turbodos-1.45-minez.zip`, `Agon/turbodos-1.45-agonlight2.zip` |

## Build and test

Needs emu2 (from emu2-cpm86-TurboDOS), `TZ80.CMD`, and `M80.COM`,
`PACKAGE.COM` and `GEN.COM`, none of which are in this repository:

```sh
EMU=... TZ80=... Z80DIR=... build/verify.sh        # after any change to a module
EMU=... TZ80=... TOOLSZ80=... build/build-dist.sh OUTDIR
```

`cmds/build.sh` also needs SDCC (`apt install sdcc`) for the commands in C.

`verify.sh` prints a line per module and exits with 1 if a module fails to
assemble or differs where it shouldn't. A deliberate change goes into
`build/changed-1.44.txt` and the README's table.

Min-eZ systems (see Min-Ez/README.md "Building"): `M80 =module` for each
driver, then `GEN TDSGL.SYS ;KE000;UF8D0`, `GEN TDBPI.SYS ;KE000;UF8D0`,
`GEN TDMUL.SYS`, `GEN TDATT.SYS`, `GEN TDLOAD.COM`. After a change to one of
them, run `Min-Ez/sim/sessions.sh`, which starts TDSGL, TDMUL and, with `TDFSD`
set, TDBPI and TDATT in a simulator of the whole board (it needs Rust). After a change to a disk or console driver, run the
simulator, `Min-Ez/sim/run.sh` (it needs `L80.COM` too), then test on John's
board, which hangs off a Raspberry Pi. It also tests the line editor `FANLED`.

FATMGR: after a change to it, or to `pcsmp/FATMGR.A` in TurboDOS86, run
`tests/fat/` (its README has the commands). The two sources are kept in step:
make the same change in both, with a pull request in each repository.

Packages: after a change to a module, or to a driver, `.GEN` or `.PAR` of the
Min-eZ or the AgonLight2, `package/mkpackage.py BOARD OUTDIR` and
`package/simtest.py` (package/README.md).

AgonLight2 systems: `Agon/build.sh DIST OUTDIR`, then `Agon/test/gate.py` in the
Agon emulator (Agon/README.md "Testing"), then John's board.

## Rules and gotchas

* **Line ends.** M80 needs CR LF and says "No END statement" without it.
  The OS modules here are LF; the `Min-Ez/` files and the M80 and GEN files
  in `Agon/` are CRLF and must stay so. Check with `file` after editing.
* **M80 and common blocks.** M80 can put an external reference or a start
  address in the wrong common block without an error. `LCLUSR.MAC` and
  `SYSNIT.MAC` work around it; run `verify.sh` after a change to a module
  that uses `COMMON`.
* **Serial numbers.** 1.44 modules have none (`?ORIG?`, `?UNIT?` are gone).
  A `.PAR` for these modules must not carry the patch 1.43-01 lines.
* **M80 names are 6 characters**; longer ones are cut and can clash.
* **Min-eZ.** Only two systems, TDSGL (banked, single user) and TDBPI
  (banked, network through the Pi), loaded by TDLOAD from CP/M. Drive letters
  follow CP/M. Replacing files on the board's M: drive needs John's yes.

## Conventions

* Commit messages: a subject line, then a short body on what changed and
  why. Name the module or `Min-eZ` in the subject.
* Don't commit `.REL`, `.COM`, `.SYS` or listings; the zips in
  `images/` and the board directories are the exception. They are rebuilt
  only at a release (see "Nightly and stable systems"). The PDFs of the quick
  start guides are another (see "Manuals and PDFs").
* Update README.md (and Min-Ez/README.md) when a module, a system or the
  build changes.

## Nightly and stable systems (required)

John (2026-12-28): the systems built from these repositories come in two
kinds, so that none of them falls behind and visitors only get tested
builds.

* **Nightly: the lab** on nexus2 follows the default branch of every
  repository. It is rebuilt from them every night and checked with
  `./lab test`.
* **Stable: everything else.** The live demo, the board zips, the release
  images, pxe01's images and floppies, turbodos01, `tdfsd-member` on the
  Pi and the boards themselves change only at a release that John tags
  (`v1.44`, `v1.45` and so on). The published manuals are the exception: see
  "Manuals and PDFs".

**Nightly**

1. A nightly job on nexus2 pulls each default branch, rebuilds the lab
   machines the new commits reach (table below), runs `./lab test`, and
   reports the result. It keeps the build it replaces, as
   `work/lab-before-<commit>/RESTORE.txt` does, and puts it back if the test
   fails. The job runs at 04:00 (`nightly/nightly.py` in the lab, see "The
   nightly update" in its README), so don't rebuild the lab by hand after a
   merge. `./lab nightly` shows the last result.
2. A failed nightly is a bug in the default branch: fix it with a pull
   request, as any other.
3. The lab's pcsmp-fat: check for Telnet and VNC users before a restart. If
   someone is connected, leave it for the next night (the job) or ask John
   (by hand).
4. After a new tdfsd binary in the lab, John reruns `setcap` with sudo. The
   nightly job leaves the running tdfsd alone until he has.

**Stable**

1. Only when John tags a release, build every stable system from that tag,
   not from the default branch, and test each as its README says.
2. Files in git (the zips and images) go into a follow-up pull request.
   Every version stays in the history, so they change only at a release.
   Copy them to `/mnt/project-files/` as well, beside the copies that are
   already there.
3. Running machines get the new build only then. First keep what you
   replace, and say where the copy is.
4. Proxmox only through proxmox-iac, never by hand. Files on a board's own
   disk (the Min-eZ's M:, the Agon's SD card) need John's yes each time.
5. If a session can't reach a machine (nexus2, the Pi, a board), say so and
   list what is still to be updated.

| Source | Nightly (the lab) | Stable (at a release) |
|---|---|---|
| tdfsd `src/` | the lab's tdfsd | `tdfsd-member` on the Pi |
| tdfsd `turbodos/`, `boot/` | x86-1 to x86-3, the pcsmp machines | the live demo, the pcsmp image (`pcsmp/build.sh` takes `CONANS.A`), pxe01's images, turbodos01 |
| RomWBW | z80-1 to z80-3, sc126-1 (`./lab build z80`, `sc126`) | `turbodos-VERSION-z80-simh.zip` in TurboDOS_Z80 `images/` (`release/mkz80.sh`) |
| TurboDOS86 OS modules, `pcsmp/`, `tools/` | pcsmp, pcsmp-fat, smp, smp-sa, the x86 slaves | the live demo (`live-demo/`), `images/turbodos-VERSION-pcsmp.zip` (`release/mkpcsmp.sh`), the SMP PCs that pxe01 boots, turbodos01 |
| TurboDOS86 `docs/manuals/` | none | the manuals in the live demo (the PDFs and nexus2: at every change, see "Manuals and PDFs") |
| TurboDOS_Z80 OS modules, `cmds/` | every Z80 machine in the lab | the Z80 SIMH image, the Min-eZ and Agon zips, the Z80 part of the pcsmp image, the Min-eZ, the Agon |
| TurboDOS_Z80 `Min-Ez/`, `Agon/` | none (the boards are not in the lab) | that board's zip, that board (John's yes for its disk) |
| tpcnet | the dos-1 and fdos-1 floppies | the live demo (TPCRDR, and CKTRDR built from `tpcrdr.asm`), pxe01's floppies, turbodos01 |
| emu2-cpm86-TurboDOS | the lab's tools (`./lab build tools`) | none: it builds the others |

## Manuals and PDFs (required)

John (2026-12-28): whenever the manuals change, make their PDFs again and
put them in the repository and on nexus2. This also holds between releases.
The quick start guides count as manuals.

| Text (the master) | PDF | Command |
|---|---|---|
| TurboDOS86 `docs/manuals/` | TurboDOS86 `docs/pdf/` | `python3 docs/tools/build_pdfs.py docs/manuals docs/pdf` |
| TurboDOS_Z80 `Min-Ez/package/Min-eZ-Quick-Start.md`, `Agon/package/AgonLight2-Quick-Start.md` | beside the text | `DOCTOOLS=.../TurboDOS86/docs/tools package/mkpackage.py --guide BOARD` |

1. Commit the new PDFs in the same pull request as the text, and look at the
   changed pages first. Commit only the PDFs whose text changed.
2. After the merge, copy the changed PDFs from the default branch to
   `/home/jrl/turbodos_docs/pdf/` on nexus2, and the changed files of its
   `markdown/`, `wiki/` and `docx/` too. If you can't reach nexus2, say so and
   list the files.
3. A change in another repository that changes what a manual says needs the
   manual's pull request, with the PDFs, too.

TurboDOS86 `docs/tools/README.md` has the requirements and the details.

## Related repositories

All in the TurboDOS GitHub organisation:

| Repository | What it is |
|---|---|
| [tdfsd](https://github.com/TurboDOS/tdfsd) | Linux file server: node 0x0101, the link protocol, the 8086 drivers (CKTSER, CKTNE2, CKTVIO) and boot loaders |
| [RomWBW](https://github.com/TurboDOS/RomWBW) | Z80 TurboDOS drivers for RomWBW boards (M80), incl. CKTWBW (serial) and CKTW55 (W5500) to tdfsd |
| [tpcnet](https://github.com/TurboDOS/tpcnet) | DOS clients of tdfsd over a packet driver: TPCRDR (INT 2Fh redirector) and TURBOPC.DRV |
| [emu2-cpm86-TurboDOS](https://github.com/TurboDOS/emu2-cpm86-TurboDOS) | CP/M-86 emulator with TurboDOS T-functions; runs TASM, TLINK, PACKAGE, and Z80 tools (M80, GEN) under TZ80.CMD |
| [TurboDOS86](https://github.com/TurboDOS/TurboDOS86) | TurboDOS 8086 OS module sources (.A), verified against the shipped .O files |
| [TurboDOS_Z80](https://github.com/TurboDOS/TurboDOS_Z80) | TurboDOS Z80 OS module sources (.MAC), verified against the shipped .REL files, and the Min-eZ (eZ80) drivers |

How they depend on each other:

* The link protocol lives in tdfsd `docs/link-protocol.md`. A change to it
  goes into `src/link.c`, the three 8086 drivers, CKTWBW and CKTW55 in
  RomWBW, and `src/link.inc` in tpcnet (which still speaks version 1).
* All TurboDOS system builds (8086 sysgen, Z80 M80/GEN) run under emu2 from
  emu2-cpm86-TurboDOS. Use a build from its default branch `local/cpm86`:
  older emus lack fixes the builds need (C-152 parse leaves DX at the end of
  the name, needed for GEN options under TZ80).

## The lab (John's machine)

`~/src/turbodos-lab` on nexus2 runs everything together: one tdfsd, three
8086 slaves in QEMU (serial, NE2000, virtio-net), three Z80 RomWBW masters
in SIMH, an SC126 (Z180, W5500) in EmulatorKit, and MS-DOS and FreeDOS PCs
with TPCRDR or TurboDOS/PC. Its README.md is the reference.

* `./lab up` / `./lab down` start and stop it, `./lab test` checks that
  every machine answers and sees the shared drive, `./lab status`,
  `./lab restart NAME`, `./lab log NAME`, `./lab build x86|z80|sc126|rom|tools`.
  Settings are in `lab.conf`; `./lab down; ./lab up` after a change.
* Its `tdfsd/`, `RomWBW/` and `emu2-cpm86-TurboDOS/` are clones of these
  repositories, and `./lab build` builds from them. tpcnet is in `~/src/tpcnet`.
* nexus2 can push to GitHub: `gh` is signed in as John and is git's
  credential helper for github.com. Push a branch and open the PR from
  there; git bundles are no longer needed.
* Consoles are telnet ports 2301-2303 (8086), 2311-2313 (Z80), 2321
  (SC126), 2331 (dos-1); fdos-1 is VNC only.

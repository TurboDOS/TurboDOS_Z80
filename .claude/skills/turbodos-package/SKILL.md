---
name: turbodos-package
description: Use to build, update or add a standalone TurboDOS package (zip with system, sources, commands, DO files, guide, card image) for any supported board.
---

# Standalone TurboDOS packages

A package is a zip that lets somebody try TurboDOS on one board, look at all of
it, and rebuild it on the board itself. The scripts are in the repository
TurboDOS/TurboDOS_Z80, folder `package/`; its `package/README.md` is the
reference. Load the skill `turbodos-drivers` too if you touch a driver, a `.GEN`
or a `.PAR` file, and follow the Git workflow in `AGENTS.md`.

## What John wants in a package (2026-12-27)

* The main point is a simple system for people to demo: single user, no network,
  started the way the board starts (from CP/M, MOS, ROM).
* An image of the card or disk, and the same files in folders of the zip, so that
  people can look at them on a PC.
* All sources of the OS and the drivers, and DO files that remake the system from
  its `.GEN` and `.PAR`.
* All TurboDOS commands, except those for other hardware: AM80INIT, FORMAT5,
  RS08, RS16, SYSMOVE, TESTMD1, WBWBOOT. OSLOAD.COM stays out too, because the
  board's own loader takes its place.
* The network drivers and example `.GEN`/`.PAR` files, apart in a folder NETWORK.
* An ANSI full-screen editor (now TE, GPL, with its source).
* A brief guide in the style of the manuals: PDF, Word and Markdown.

For a new board, show John the list of contents before you publish the package.

## Which script

| Board | How |
|---|---|
| Min-eZ | `package/mkpackage.py Min-Ez OUTDIR` |
| AgonLight2 | `package/mkpackage.py Agon OUTDIR` |
| RomWBW boards (SC126, RC2014, SIMH) | TurboDOS/RomWBW `release/mkz80.sh`: a bootable hd1k disk; see `release/README.md` there |
| PCs (8086, pcsmp) | TurboDOS/TurboDOS86 `release/mkpcsmp.sh`; see `release/README.md` there |
| Another Z80 or eZ80 board | add `BOARD/package/`, below |

The RomWBW and PC scripts are older. They have sources, commands and DO files on
the disk, but not the zip folders, the guide or the editor. If John wants those
there too, extend the script in that repository; don't copy it.

## Build and test a board that exists

1. Set the variables that `package/README.md` lists (EMU, TZ80, TE, MESCC,
   DOCTOOLS, and EZ80ASM for the AgonLight2). In cloud sessions of John's project
   the tools are in `/mnt/project-files/agonlight2/build-kit/tools`; copy them to
   a local folder. DOCTOOLS is `docs/tools` of a TurboDOS86 clone. TE and MESCC are
   clones of github.com/MiguelVis/te and github.com/MiguelVis/mescc.
2. `package/mkpackage.py BOARD OUTDIR`: about a minute; it stops at the first error.
3. `package/simtest.py BOARD OUTDIR/NAME ALTAIRZ80`: rebuilds everything under
   TurboDOS in SIMH; must end with PASS. It does not test the drivers.
4. Test the drivers and the start with the finished image, in the board's
   emulator: `Agon/test/gate.py ... pkg` (needs an emulator built with the
   repository's current `emulator.patch`), `Min-Ez/sim/`.
5. Look at every page of the PDF, and at the Word file.
   Commit the PDF beside the guide's Markdown file too (`mkpackage.py --guide BOARD`).
6. Put the zip into the directory of the board (`Min-Ez/`, `Agon/`), not into
   `images/`, update the README files, open the pull request.
   Say what has not run on a real board.

## Add a board

1. Read the board's README and `.GEN`/`.PAR` files. Find out how it starts, what
   its disk format is (block size, directory entries, reserved tracks,
   partition), and which letters its drives have.
2. Copy `Min-Ez/package/` (CP/M start, whole card image) or `Agon/package/`
   (files on a FAT card) to `BOARD/package/` and change:
   * `board.ini`: names, folders and user areas, files, built files.
   * `REMAKE.DO`: only `GEN`. `REBUILD.DO`: `DO BUILDOS` in user area 3, copy the
     `.REL` files that the `.GEN` files name, `M80` for each driver, `DO REMAKE`.
     `INSTALL.DO`: keep the old system under another name first.
     `BUILDNET.DO`: the network examples.
   * the guide and `README.TXT`. Test every command that they show.
3. A new disk format is an entry in `FORMATS` of `package/cpmdisk.py`. Take the
   numbers from the driver, and check the image with the real driver.
4. Add the board to the tables here and in `package/README.md`.

## Traps

* TE refuses files with a line over 79 characters. Shorten comments in `.GEN` and
  `.PAR` files; the systems must stay byte-identical.
* M80 needs CR LF. `mkpackage.py` converts the texts.
* CP/M 2.2's DIR hides files with the global attribute; name the loader, the
  system and README.TXT under `visible` where people start from CP/M.
* User areas: only `.COM` files in user 0 of the system disk with the global
  attribute run everywhere. `mkpackage.py` sets it.
* `{1,C}` in a DO file is replaced only when an argument is given: `DO INSTALL C`.
* COPY, DELETE and SET ask questions for wildcards: use `;N` in DO files.
* TurboDOS file names in a command take no user area in programs such as TE: go to
  the user area first.
* The SIMH release image before RomWBW PR 17 loses every second character of a
  fast burst, so arrow keys can't be tested with it.
* Never write to a board's own drives (such as M: of John's Min-eZ) without his yes.

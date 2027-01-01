# Standalone packages

`mkpackage.py` makes a zip for one board: TurboDOS ready to run, all sources
(operating system, drivers, `.GEN` and `.PAR`), DO files that rebuild it under
TurboDOS, all commands, an editor, a short guide and an image of a card with
the same files.

| Board | Settings | Zip |
|---|---|---|
| Min-eZ V1.1M | `Min-Ez/package/` | `Min-Ez/turbodos-1.45-minez.zip` |
| AgonLight2 | `Agon/package/` | `Agon/turbodos-1.45-agonlight2.zip` |

## Making a package

```sh
export EMU=.../emu2 TZ80=.../TZ80.CMD      # the emulators, as for build/build-dist.sh
export TE=.../te MESCC=.../mescc           # clones of github.com/MiguelVis/te and .../mescc
export EZ80ASM=.../ez80asm                 # for the AgonLight2
# SDCC (apt install sdcc) for DIR and MOUNT, which are in C
export DOCTOOLS=.../TurboDOS86/docs/tools  # for the PDF and Word files of the guide
package/mkpackage.py Min-Ez OUTDIR         # OUTDIR must be new
package/simtest.py Min-Ez OUTDIR/turbodos-1.45-minez .../altairz80
```

After a change to a guide, make its PDF again and commit both. This needs only
`DOCTOOLS`:

```sh
package/mkpackage.py --guide Min-Ez        # Min-Ez/package/Min-eZ-Quick-Start.pdf
```

`mkpackage.py` runs the board's DO files with `M80`, `GEN` and `PACKAGE` from
the release disk, so the programs in the zip are what the DO files make. It
stops at the first error. `simtest.py` rebuilds the package under a running
TurboDOS in SIMH and compares every file. It tests the sources, the DO files and
the tools, not the drivers: those need the board, or its simulator. For the
AgonLight2, `PACKAGE=OUTDIR/turbodos-1.45-agonlight2 Agon/test/gate.py ... pkg`
starts the package in the Agon emulator, and assembles, links and installs there.

| File | What it is |
|---|---|
| `mkpackage.py` | makes the package |
| `cpmdisk.py` | makes, lists and reads card images (`cpm52`: a CP/M partition of type 52H; `hd1k`: RomWBW; `agon`: a disk image of the Agon) |
| `simtest.py` | rebuilds a package under TurboDOS and compares |
| `TE.CF` | our settings of the editor TE |

## Adding a board

The skill `turbodos-package` (`.claude/skills/`) has the steps for an agent.

Make `BOARD/package/` with:

* `board.ini`: names, card format, folders with their user areas, the files of
  each folder, the programs for user 0 and the commands to leave out. Copy
  `Min-Ez/package/board.ini`, which has comments.
* `REMAKE.DO` (only `GEN`), `REBUILD.DO` (operating system, drivers, `GEN`), and
  what else the board needs (`INSTALL.DO`, `BUILDNET.DO`). `mkpackage.py` writes
  `BUILDOS.DO` for the operating system itself.
* the guide in Markdown, and `README.TXT` for the card.

`mkpackage.py` knows these commands in a DO file: `M80`, `GEN`, `PACKAGE`, `DO`,
`COPY` without a new name, and a change of user area. Another card format needs
an entry in `cpmdisk.py`.

The `.GEN` and `.PAR` files are CR LF; `mkpackage.py` converts the others for the
package. Keep their lines, and those of the `.DO` files, under 80 characters: TE
refuses longer ones, and `mkpackage.py` stops at them.

## The editor

[TE](https://github.com/MiguelVis/te) by Miguel García is free software under the
GNU General Public License. The package has its source and license, and the
headers of the MESCC library that it needs. `TE.COM` is the author's
`TE_ANSI.COM` with the settings of `TE.CF`; `TEDEL.COM` is for terminals whose
Backspace key sends DEL. The source, compiled with MESCC and optimized with
CCOPT, gives the author's `TE_ANSI.COM` byte for byte (checked with 1.73). To
put another editor in, change `editor()` in `mkpackage.py`.

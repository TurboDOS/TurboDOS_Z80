# TurboDOS_Z80

The TurboDOS Z80 1.45 operating-system modules as M80 source (`*.MAC`). They
were disassembled from the shipped `.REL` files of release 1.43, and every
module of that release has source here: 61 files, which assemble with Microsoft
M80. 44 of them match the shipped objects in code and data, relocation,
external references, public symbols and start address. The other 17 were
changed since 1.43, and there are five new modules, `FANLED`, `ATTACH`,
`FATMGR`, `DRVTBL` and `SESREQ`.

## Release 1.45: ready to run

[`images/turbodos-1.45-z80-simh.zip`](images/turbodos-1.45-z80-simh.zip) is a
bootable disk with TurboDOS 1.45 for RomWBW, for the SIMH simulator. It needs
no server and no CP/M. All commands are on it, and all sources with command
files that rebuild the system on the disk itself.

```
unzip images/turbodos-1.45-z80-simh.zip && cd turbodos-z80
altairz80 turbodos.sim
```

`altairz80` is the AltairZ80 simulator of
[open-simh](https://github.com/open-simh/simh). `README.TXT` in the zip says
what is on each drive and how to rebuild. The disk has been tested in SIMH, not
on a real board. The zip has a ROM with
[RomWBW](https://github.com/wwarthen/RomWBW) by Wayne Warthen (GNU AGPL,
version 3).

**Min-eZ.** [`Min-Ez/turbodos-1.45-minez.zip`](Min-Ez/turbodos-1.45-minez.zip)
is a standalone single-user system for the Min-eZ V1.1M (eZ80F91), started from
its CP/M: a microSD card image and the same files in folders, with all sources,
DO files that rebuild it, all commands, an editor and a quick start guide. The
rebuild and the card image were tested in simulators, not yet on a board.

**AgonLight2.** [`Agon/turbodos-1.45-agonlight2.zip`](Agon/turbodos-1.45-agonlight2.zip)
is the same for the AgonLight2 (eZ80F92), started from MOS: copy a folder to the
SD card. Tested in the Agon emulator, not yet on a board.

[`package/`](package/README.md) makes these zips, also for other boards.

**RomWBW boards.** TurboDOS also runs on Z80 and Z180 boards with the RomWBW
firmware, such as the RC2014 and the SC126, with their local disks, and with
the drives of the Linux server [tdfsd](https://github.com/TurboDOS/tdfsd) over a
serial line or Ethernet. The drivers, and the script that makes this disk, are
in [TurboDOS/RomWBW](https://github.com/TurboDOS/RomWBW).

The disk for PCs (8086) is in
[TurboDOS86](https://github.com/TurboDOS/TurboDOS86).

## Changes from 1.43

| Module | Change |
|---|---|
| `ATTACH` | New, optional: use the console from another machine (see below) |
| `CMDINT` | The address of the command line buffer is public, as `CLBPTR`, for `FANLED` |
| `DRVTBL`, `SESREQ` | New, optional: drives, user areas and search drive of each session (see below) |
| `FANLED` | New: line editor with recall of the last command, in the place of `INPLN` (see below) |
| `FATMGR` | New, optional: FAT12 and FAT16 disks (see below) |
| `FILMGR`, `BUFMGR`, `TPCSUP` | They call `FATMGR` first, if it is in the system |
| `FILMGR` | Opening `$.DIR` or `$.DSK` with CR = 0FFH returns 0 for the S1 byte (the Software 2000 patch 1.43-01, now in the source) |
| `LCLUSR` | New sign-on line, `TurboDOS 1.45, (c) 1986 Software 2000, Inc., 2026 Lodden Services, LLC`, without the serial number |
| `CONTBL`, `DSPCHR`, `LCLUSR` | Room for several user sessions: `CONAST` has four entries, the dispatcher calls the optional `SESSWP`, and `CONNUM` is the user's entry in `CONAST`. Without a module like `Agon/AGSES.MAC` nothing changes |
| `AUTLOD`, `BNKMGR`, `CMDINT`, `CONMGR`, `DOMGR`, `FANLED` | Public labels around the state of the local user, for the same. The code is unchanged |
| `NETREQ` | T-function 41 routed by a drive, printer or queue passes its number on the other processor in B, as the 8086 version does. It passed the local number, so `CD D:` and `DIR` of a path failed if tdfsd has the drive under another letter |
| `NETREQ`, `FILCOM`, `DSKMGR`, `DSPOOL`, `BNKMGR`, `DOMGR`, `LCLUSR` | They ask `DRVTBL` for the drives and user areas of the session, if it is in the system. Without it they work as before |
| `NONFIL` | T-function 12 returns 0 for the origin number, and the release in the place of the unit number: 0145H for 1.45. The version byte stays 14H |
| `OSLOAD` | The copyright line of the loader no longer ends with the serial number |
| all | `?ORIG?` and `?UNIT?` are gone. GEN accepts modules without a serial number, also together with the modules of a serialized 1.43 set |

**Take the patch 1.43-01 out of your `.PAR` file.** These lines belong to the
1.43 module. With the `FILMGR` here they patch the wrong place, and the S1 byte
comes out wrong:

```
OPNFIL+3D = PATCH
PATCH     = 0CD,CKSPFN,03E,000,0C2,OCECOM,033,033,0C3,OPNFIL+48
```

They are still needed with the `.REL` files of 1986. In the `.PAR` files in
`Min-Ez/` they are comments now, for packages from `build/build-dist.sh`.

The last state that is all 1.43 has the tag `v1.43-last`.

### Command line editing

`FANLED` takes the place of `INPLN` in all packages but `STDSLMIN` (and
`STDLOADR`, which has neither). It works at the prompt and in every program that
reads a line with C-function 10, with the keys of S. Kluger's FANLED 1.40 (1985)
and the cursor keys of ANSI terminals. It is the FANLED of TurboDOS86.

| Key | Does |
|---|---|
| `^R`, up | last command line, only while the line is empty |
| `^B` `^F`, left, right | one character back or forward |
| `^A` `^E`, Home, End | beginning or end of the line |
| `^H`, Backspace, `^D`, Del | delete the character before or at the cursor |
| `^K`, `^X`, `^U` | kill from the cursor to the end, from the beginning to the cursor, or the whole line |
| `^Y` | insert what was killed last |
| `^Q` | insert the next key as it is |

The keys can be patched in the `.PAR` file, for example `FANRC = 17` (all symbols
are in `FANLED.MAC`). It is 393 bytes larger than `INPLN` and allocates 512 bytes
at the first prompt. In a banked system that comes out of bank 0; in a system
without banks, programs have 905 bytes less. To go back, write `INPLN` for
`FANLED` in the list in `pkg/` and build the package again. A system has only one
of the two.

The SIMH disk image in `images/` was made before `FANLED` and still has `INPLN`.

### Remote console

`ATTACH` lets another machine see and use the console, for example a Linux PC with
`tdattach` from [tdfsd](https://github.com/TurboDOS/tdfsd). It is John Lodden's
ATTACH of 1985 with the changes of the 8086 version in tdfsd, whose `docs/attach.md`
describes both. It is in no package, because it has no password: any machine on
the network may attach. To use it in a system with `NETSVC` (`STDMASTR` has it):

```
USRSUP                  in the .GEN file
ATTACH
CONAST = 0,(ATTACH)     in the .PAR file
```

A program waits when the output of an attached console is not fetched; after
500 ticks (`ATTTMO`) such a session ends by itself. The first system with it is
`AGATT` for the AgonLight2. `TDATT` for the Min-eZ has a driver of its own for this,
`Min-Ez/EZATT.MAC`, with several sessions to attach to.

### Drives of a session

`DSKAST` is one table for the whole machine. With two sessions, a program that
changes it for one user changes it for the other too, and a local drive that it
marks as offline loses what is still in the disk buffers. With `DRVTBL` each
session has a table of its own, a list of the user areas that a normal user may
change to, and a search drive. `DSKAST` stays the table of the machine.

```
USRSUP                  in the .GEN file
DRVTBL
SESREQ                  only in a system without NETREQ
```

* **Who may change them:** privileged users, and any program while nobody is
  logged on. So `LOGON` can set the limits of a user before T-function 14, and
  the user can't undo them. A log-off puts everything back. (The `LOGON` of today
  doesn't use it, and there is no command yet.)
* **A session starts with the drives of the machine.** It can have a local drive
  offline, but `DRVTBL` refuses that for `DSKAST`, and it refuses another drive in
  the place of a local one.
* **A user area** that isn't the user's own can be allowed: C-function 32 and the
  prompt (`3:`) then go there and back.
* **Files:** a drive with a do-file or a print job that is open can't be changed.
  A program that changes a drive while it has files open on it goes on with the
  files of the same name on the new drive. A log-off closes do-files and ends the
  print job first, if it takes away their drive.
* **Printing:** a file can only be queued from a drive that is the same one for the
  machine, because the de-spooler uses `DSKAST`.

The calls (T-function 41) are at the top of `DRVTBL.MAC`. They go back to the
System Manager of Lodden Technology (1985). `DRVTBL.A` in
[TurboDOS86](https://github.com/TurboDOS/TurboDOS86) and the TurboDOS-Zig kernel
have the same. `DRVTBL` takes 740 to 910 bytes of the memory of the system, with
`SESREQ`. `TDSGL`, `TDMUL`, `TDATT` and `TDBPI` for the Min-eZ have it, and `AGBIG`
for the AgonLight2. `EZSES`, which keeps the sessions apart in `TDMUL`, `TDATT`
and `AGBIG`, needs it.

### FAT disks

`FATMGR` lets TurboDOS use disks of DOS, Windows and Linux: FAT12 and FAT16, with
512-byte sectors and up to 2 GB, but not FAT32. It is the FATMGR of TurboDOS86
(`pcsmp/`), ported to the Z80. All programs and commands use files on such a drive
as on any other. It is in no package. To add it to a system:

```
FATMGR                  in the .GEN file
USRSUP
DSKAST+2A = 10,DSKDRC   in the .PAR file: a drive of a disk driver with FAT units
```

The disk driver has to serve the FAT disk from its first sector, which holds the
parameters of the disk, and return a disk specification table for 512-byte
sectors. `Min-Ez/EZDSKSD.MAC` does so for the partitions of an SD card, and says
how at its top. `TDSGL`, `TDBPI` and `TDMUL` for the Min-eZ have FATMGR.

* **Files** belong to user 0. Names are 8.3; long names of Windows are not shown.
  Deleting, renaming or moving such a file, or removing such a directory, removes
  the long name from the disk as well; the new name is the short one only.
  A file keeps its exact length until a program writes to it, and then grows by
  records of 128 bytes.
* **Free space.** T-function 19 can't say more than 1 GB, and 128 MB on a drive of
  [tdfsd](https://github.com/TurboDOS/tdfsd). `DIR` gets the rest, up to 4 TB, from
  function 2 of the module `FATDIR` with D = 1, which returns the free space and the
  size of the disk in K.
* **Directories.** `CD`, `MKDIR`, `RMDIR` and `DIR` take paths, such as
  `CD O:/LETTERS`. Every other command works in the current directory of the drive.
  Each session, and each machine on the network, has its own. Programs use
  T-function 41, module `FATDIR`, with the functions that the 8086 Programmer's
  Guide describes (Chapter 5, "FATDIR Module"): L = function, B = 10H + drive,
  E = drive, D = the second parameter, and the record at the DMA address.
* **Taking a disk out.** Run `CHANGE` first. It writes everything out.
* **Memory.** 9.1 KB of the memory of the system, bank 0 in a banked one. It needs
  no more for open files: there is room for 24 at a time. A bank of 32 KB, as the
  RomWBW systems have, is too small.
* **Not with `FASLOD`,** which reads programs past FILMGR, from the blocks in the
  directory entry. `BNKMGR` and `EZBKMGR` load programs through FILMGR.
* **Not on the AgonLight2.** Its card belongs to MOS, and two systems must not
  write to one disk. `MOSXFER` copies files there.

`FATMGR.MAC` and `FATMGR.A` have the same routines, tables and order, and a change
to one goes into the other. [`tests/fat/`](tests/fat/README.md) runs the same file
operations on both and compares the results and the disks.

## Build the distribution

`build/build-dist.sh OUTDIR` assembles every module, builds the seven standard
packages from the lists in `pkg/` and puts everything in OUTDIR, in a few
seconds. It needs `EMU` and `TZ80` (see below) and `TOOLSZ80`, a folder with
`M80.COM` and `PACKAGE.COM`, but no `.REL` file of 1986. GEN and the drivers of
[RomWBW](https://github.com/TurboDOS/RomWBW) can use OUTDIR as the Z80
distribution.

## Commands

`cmds/` has the source of seven commands. `DATE` was disassembled from the `.COM`
file of release 1.43 and corrected for years after 1999 (see its head). `CD`,
`MKDIR` and `RMDIR` are for FAT drives and drives of tdfsd and were ported from
TurboDOS86. Write `/` in paths: `\` separates commands at the prompt.
`VER` shows the TurboDOS version, the CPU (Z80, Z180 or eZ80) and the network node.
`cmds/build.sh OUTDIR` builds them. It needs `M80.COM` and
`GEN.COM` in `TOOLSZ80`, and SDCC (`apt install sdcc`).

`DIR` and `MOUNT` are in C, one source for the Z80, the 8086 and TurboDOS-Zig.
`DIR` says what file system a drive has and whether it is local or remote, and takes
paths on FAT drives and drives of tdfsd. `MOUNT` changes the
[drives of a session](#drives-of-a-session). `dir.c`, `mount.c` and `tdos.h` are
copies: their master is
[`cmds/` of TurboDOS86](https://github.com/TurboDOS/TurboDOS86/tree/main/cmds), and a
change is made there first. `sys.h` and `crt.s` are for the Z80 only. Without SDCC,
`build.sh` makes the older `DIR` from `DIR.MAC`, and no `MOUNT`. The standalone
packages need SDCC: TurboDOS can't compile C, so there these two are the programs
that Linux made, with their source beside them.

## Boards

The drivers for RomWBW boards are in
[TurboDOS/RomWBW](https://github.com/TurboDOS/RomWBW). Here are those for two
eZ80 boards: [`Min-Ez/`](Min-Ez/README.md) (Min-eZ V1.1M) and
[`Agon/`](Agon/README.md) (Olimex AgonLight2).

## Assemble and compare

`build/verify.sh [OUTDIR]` assembles every module and compares it with the
shipped 1.43 object of the same name. It prints one line per module, and the
differences of the modules that changed since 1.43 on purpose, which are listed
in `build/changed-1.44.txt`. It takes about 10 seconds and needs files that are
not in this repository:

| Variable | Default | Is |
|---|---|---|
| `EMU` | `~/src/emu2-cpm86/emu2` | the emulator, from [emu2-cpm86-TurboDOS](https://github.com/TurboDOS/emu2-cpm86-TurboDOS) |
| `TZ80` | `~/src/turbodos86/TZ80.CMD` | the Z80 emulator of 8086 TurboDOS |
| `Z80DIR` | `~/src/turbodos_z80` | folder with `M80.COM` and the shipped `.REL` files |

`build/relcmp.py` does the comparison. `build/relcmp.py list FILE.REL` prints
the modules in a file with their sizes. The serial numbers of the shipped
modules (`?ORIG?` and `?UNIT?`) are not compared.

## Rules

* **Line ends.** M80 needs CR LF and reports "No END statement" without it.
  The files here have LF; `verify.sh` converts its copies.
* **M80 and common blocks.** M80 can write an external reference or a start
  address with the wrong common block, with no error message. `LCLUSR.MAC` and
  `SYSNIT.MAC` work around this; the comments there say how. Run `verify.sh`
  after any change to a module that uses `COMMON`.

## Table variants

The packages contain different versions of three table modules. A `.GEN` list
that names modules instead of a package has to use the right file, as the lists
in `pkg/` do:

| Module | File | Packages |
|---|---|---|
| `DSKTBL` | `DSKTBL` | STDMASTR, STDSINGL, STDSPOOL, STDLOADR |
| | `DSKTBLS` | STDSLAVE, STDSLAVX, STDSLMIN |
| `LSTTBL` | `LSTTBL` | STDMASTR, STDSINGL, STDSPOOL |
| | `LSTTBLS` | STDSLAVE, STDSLAVX |
| `NETTBL` | `NETTBL` | STDMASTR, STDSLAVE, STDSLAVX |
| | `NETTBLM` | STDSLMIN |

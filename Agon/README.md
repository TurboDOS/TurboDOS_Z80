# TurboDOS 1.45 for the AgonLight2 (eZ80F92)

Banked TurboDOS for the Olimex AgonLight2 and the Agon Light: 56 KB for
programs, the CP/M disk images on the SD card, a RAM disk, and the drives of a
Linux server ([tdfsd](https://github.com/TurboDOS/tdfsd)): in `AGNET` over a
serial line, in `AGETH` over Ethernet with an Olimex MOD-ENC28J60 module.
`AGMUL` is `AGETH` with two sessions, on Alt-F1 and Alt-F2. `AGBIG` has two
sessions with 63 KB each, a buffer for the hidden screen, and the console from
Linux.

**State:** all run on an AgonLight2 (John, 2026-12-26 and 27): `AGSGL`, `AGNET`
with a USB serial cable to `tdfsd`, `AGETH` with a MOD-ENC28J60 rev B, and
`AGMUL`, `AGALL` and `AGBIG` with it, and `MOSXFER` in `AGBIG` (2026-12-28).

A zip with a standalone single-user system, all sources and a folder for the SD
card is in [`turbodos-1.45-agonlight2.zip`](turbodos-1.45-agonlight2.zip).
`package/` here has its settings, DO files and guide ([PDF](package/AgonLight2-Quick-Start.pdf));
[`package/README.md`](../package/README.md) says how it is made.

## Install and start

1. Make a directory on the SD card, for example `/tdos`, with `tdos.bin`,
   `agload.com` and a disk image `cpmc.dsk`.
2. The image must hold `AGSGL.SYS`, `AGNET.SYS` and/or `AGETH.SYS`, and the
   TurboDOS commands. Any image of the
   [CP/M 3](https://github.com/SanPollo/agoncpm3) or
   [CP/M 2.2](https://github.com/nihirash/Agon-CPM2.2) port works, so the files
   can also be copied into an image that CP/M already uses.
3. At the MOS prompt:

| Command | Loads |
| :--- | :--- |
| `cd /tdos` | (the images must be in the current directory) |
| `tdos` | `C:AGSGL.SYS`, single user |
| `tdos c:agnet` | `C:AGNET.SYS`, with the network on UART1 |
| `tdos c:ageth` | `C:AGETH.SYS`, with the network on Ethernet |
| `tdos c:agmul` | `C:AGMUL.SYS`, the same with two sessions |
| `tdos c:agbig` | `C:AGBIG.SYS`, two sessions with 63 KB each, and `ATTACH` on session 2 |

The drive that the system is loaded from becomes the system disk. RESET goes
back to MOS. The attention key is Ctrl-^ (Ctrl-Shift-6).

The keys of the command line editor (see "Command line editing" in the main
README), with the arrow keys, Home, End and Delete, work on the Agon's keyboard.
`TDOS.BIN` switches the VDP's terminal to reverse wraparound (`ESC [?45h`), so
that they also work in a command that is longer than a row.

## Drives

The letters follow CP/M 3:

| Drive | Disk |
| :--- | :--- |
| `C:` to `J:` | `cpmc.dsk` to `cpmj.dsk`, 8 MB each. Without its image a drive is not ready |
| `M:` | RAM disk, 304 KB (176 KB in `AGBIG`). Empty at each start, because MOS clears the RAM at a reset |
| `K:`, `L:`, `N:` | `A:` to `C:` of `tdfsd` node `0101h` (not in `AGSGL`) |
| `O:`, `P:` | `A:`, `B:` of `tdfsd` node `0102h` (not in `AGSGL`) |
| `A:`, `B:` | not assigned (floppy disks in CP/M 3) |

An image must have its full 8 MB. Don't use one image under two systems at the
same time.

## Files on the SD card: MOSXFER

`MOSXFER` copies files between the TurboDOS drives and the FAT32 card itself,
where MOS and a PC keep theirs. Without arguments it asks for commands, as FTP
does:

```text
0C>mosxfer
MOSXFER 1.0: files between TurboDOS and the SD card. HELP lists the commands.
mos> cd /docs
mos> dir *.txt
mos> get "my letter.txt" m:letter.txt
mos> put c:*.bas /basic
mos> quit
```

| Command | Does |
| :--- | :--- |
| `DIR [path]` | lists files on the card, also with `*` and `?` |
| `CD [path]` | changes the directory on the card, or shows it. It starts where TurboDOS was started from |
| `GET file [d:][name]` | copies from the card to TurboDOS |
| `PUT [d:]file [path]` | copies from TurboDOS to the card |
| `ASCII`, `BINARY` | copy as text, or all bytes as they are (at the start) |
| `HELP`, `QUIT` | |

One command fits on the command line too, also in a DO file. A copy then has
`MOS:` in front of the name on the card:

```text
mosxfer mos:/docs/letter.txt c:
mosxfer c:*.bas mos:/basic ;n
mosxfer dir /docs
```

- If a file exists, it asks before it replaces it. `;N` replaces without a
  question. `;Y` asks for every file. `;A` and `;B` copy as text or binary.
- Long names are shortened for TurboDOS: `My letter to Bob.txt` becomes
  `MYLETTER.TXT`. If two files of one `GET` get the same short name, the second is
  not copied; give it a name.
- TurboDOS files are whole records of 128 bytes. A binary `GET` fills the last one
  with 1Ah, and `PUT` copies it all. As text, `PUT` stops at the Ctrl-Z, and `GET`
  makes CR LF out of a LF alone.
- **The files behind your drives, `cpmc.dsk` and so on, can't be written**, whatever
  path you type. Reading them is allowed, but stop other work on that drive first.
- There is no command to delete or rename on the card, or to make a directory. Do
  that in MOS or on the PC.
- It works in both sessions, not from another machine on the network: nobody
  else can reach the card that way.
- It needs MOS 2.2 or later, and in the system the modules `USRSUP` and `AGMOSF`,
  which all systems here have.

## Date and time

`TDOS.BIN` reads the clock of the VDP (the ESP32) before the start, because it
doesn't answer in its terminal mode. That clock has no battery: without a date
from MOS, set it with TurboDOS's `DATE`. `DATE` doesn't set the VDP's clock.
Needs a MOS with `mos_unpackrtc` (3.0.2 has it).

Files that `MOSXFER` writes get TurboDOS's date. MOS would ask the VDP, which
shows the question on the screen in its terminal mode. So while TurboDOS runs, MOS's
system variable `sysvar_rtcEnable` is 0, and MOS takes the time that `MOSXFER` gives
it. RESET sets the variable again.

## Network over the serial line

`AGNET` uses UART1 at 115200 baud, 8N1, without RTS/CTS. On the UEXT connector:

| UEXT pin | Signal | To a **3.3 V** USB serial cable |
| :--- | :--- | :--- |
| 2 | GND | GND |
| 3 | PC0, TXD1 (out) | RXD |
| 4 | PC1, RXD1 (in) | TXD |

Leave the power wire of the cable off. A cable with 5 V signals can damage the
eZ80. In the configuration of `tdfsd` (the name of the port differs per cable):

```text
tty = /dev/serial/by-id/usb-... 115200
```

`AGNET.PAR` is set for a `tdfsd` that is a *member* (`controller = no`, `node =
0x0102`, `local_node = 0x0301`): its serial lines are network circuit 3, and
`FWDTBL` sends the messages for circuit 1 there. For a cable straight to the
controller (node `0101h`, circuit 1), use `CKTAST = (0100),CKTDRA`, leave out the
`FWDTBL` line and give `O:` and `P:` drives of `0101h`. A wrong setting gives
"Network error" at once, without a message to `tdfsd`.

`tdfsd` gives the Agon its node number. `CKTBRG` in `AGNET.PAR` sets another
speed; only 115200 is tested.

## Network over Ethernet

`AGETH` uses an Olimex MOD-ENC28J60 module (10 Mbit/s, half duplex). It plugs
into UEXT and needs no other wires.

> **Don't start `AGNET` while the module is plugged in, and unplug the serial
> cable first.** Two outputs of the module are on the pins of UART1. `AGETH` and
> `AGSGL` leave those pins alone.

| UEXT pin | Agon | Module |
| :--- | :--- | :--- |
| 1, 2 | 3.3 V, GND | supply |
| 3, 4 | PC0, PC1 (UART1) | LEDA, WOL, both outputs |
| 5, 6 | SCL, SDA | INT (not used), RST: I2C traffic resets the chip |
| 7, 8, 9 | MISO, MOSI, SCK | SPI at 3 MHz, shared with the SD card |
| 10 | PC2 | chip select |

1. With the power off, plug in the module, and its network cable. It must be on
   the same Ethernet segment as `tdfsd`: the frames (EtherType `88B5h`) don't
   pass a router.
2. `tdfsd` must be the controller (`controller = yes`, the default) and have a
   line with its network interface, for example `ether = eth0`.
3. Run `enctest` at the MOS prompt. It needs only `enctest.bin`, and prints:

```text
Chip:     ENC28J60, revision 06
Buffer:   OK
Address:  OK
Link:     up
tdfsd:    node 0101 at 02:00:54:44:01:01, our node is 0120
0007h other frames seen
```

4. `tdos c:ageth`

`ETHMAC` in `AGETH.PAR` is the Ethernet address, because the chip has none of its
own. A second Agon on the same network needs another one. `O:` and `P:` go to
node `0102h` through the controller. Without a module, or without `tdfsd`, the
system runs, and the network drives give an error.

### The console from Linux

`AGATT` is `AGETH` with the module `ATTACH`: `tdattach`, in `scripts/` of
[tdfsd](https://github.com/TurboDOS/tdfsd), shows the Agon's screen on Linux and
types on it, while the Agon's own keyboard goes on working. Start it with `tdos
c:agatt`. **There is no password: whoever reaches `tdfsd` can use the console.**

```sh
tdattach 012F                                   # the node is in tdfsd's log
tdattach -p '[0-9]+[A-P]>' -c 'DIR C:' 012F     # one command, for scripts
```

Put the file on `C:` beside `AGETH.SYS`, not in its place, so that there is always
a system that starts. Out of a running `AGETH`: `copy k:agatt.sys c:`.

`build.sh` makes `AGATT` out of `AGETH.GEN` and `AGETH.PAR`, with these lines
added:

```text
ATTACH                  in the .GEN file
CONAST = 0,(ATTACH)     in the .PAR file
ATTYLD = 0FF
```

## Two sessions

`AGMUL` has two users on the one screen and keyboard: **Alt-F1** shows session 1
and **Alt-F2** session 2, with the *left* Alt key. Each has its own screen,
command line, drive, user area, DO file and running program, and each program
has a bank of its own. They share the disks, the RAM disk and the network drives,
with TurboDOS's file locks between them. Without the Ethernet module it runs too.

- A session that is not on the screen goes on working until it has something to
  print. Then it waits until it is shown.
- F1 and F2 without Alt go to the program, as do all other keys.
- Programs get 56 KB (up to `DFFFh`), about 5 KB less than in the other systems:
  the common memory from `E000h` on can hold no part of a program, because both
  programs would have the same one.
- `BANK 0` gives "Insufficient memory", because both sessions would share it.
- The colours are common to both screens: the terminal has one setting.
- A program that only calculates shares the processor with the other session, 60
  turns a second (`AGTSL`). One that turns interrupts off, or runs in the eZ80's
  ADL mode, is not interrupted.
- The network drives and the printer work in both.

`AGALL` is `AGMUL` with `ATTACH` on **session 2**. So a user on Linux, or a script,
has session 2 while session 1 belongs to the keyboard. While somebody is attached,
session 2 goes on working when it is not on the screen, but what it prints then
is only shown on Linux. As with `AGATT`, there is no password. To give Linux
session 1 instead, change the last line in `build.sh` to `CONAST = 0,(ATTACH)`.

How it works: there is one copy of the code. `LCLUSR`, `CMDINT`, `BNKMGR`,
`DOMGR`, `FANLED`, `CONMGR` and `AUTLOD` keep the state of the one local user at
fixed addresses. The dispatcher calls `SESSWP` in `AGSES` before it resumes a
process, and that swaps this state, and the bank for programs, when the other
session's turn comes. In the `.PAR` file, session *n* has entry *n* of `CONAST`.
`;UE41B` puts the bottom of the common segment (`?BBEG?`) at `E000h`; if a module
adds to that segment, raise it by as much, and check with `;M` or `;S`.

The VDP's terminal has two screens, so two sessions fit it. More would need
another way to keep the screens, and a bank each, out of the RAM disk.

**A fault in `AGMUL` and `AGALL`:** if both sessions start a command at the same
moment, one can get the file names of the other. In the emulator, with 300 commands
from a DO file in each session, 12 of the 600 did. `AGSES` doesn't swap the base
page of bank 0, where `CMDINT` leaves the names. `AGBIG` doesn't have this fault.

## Two sessions with 63 KB: AGBIG

`AGBIG` is meant to take the place of `AGALL`: the same keys, network, printing, and
`ATTACH` on session 2. The differences:

- **63 KB for programs** (`0100h`-`FE05h`) in each session, 56 KB in `AGALL`.
- **A session that is not on the screen goes on printing.** `AGCON2` keeps its
  output in a buffer of 64 KB, about 27 full screens of text, and shows it after the
  switch. When the buffer is full, the program waits until its session is shown.
  While somebody is attached it doesn't wait: then the oldest lines are not shown
  here.
- **`M:` has 176 KB**, because the two buffers take 128 KB of its place. To go
  without them, set `CONBFB = 0` and `RAMSKP = 0` in `AGBIG.PAR`.
- The file names of a command are kept apart (see above).

There is no common memory. The bank manager `EZBKMGR` and the sessions `EZSES` are
those of `TDMUL` on the Min-eZ: [`Min-Ez/README.md`](../Min-Ez/README.md) "Two
sessions" says how they work. `build.sh` takes them from `Min-Ez/`; to assemble by
hand, copy `EZBKMGR.MAC` and `EZSES.MAC` here.

## Printing

Printer `A:` and queue `A:` of `AGNET`, `AGETH`, `AGATT`, `AGMUL` and `AGALL` are those of `tdfsd`
node `0101h` (`printer A` in its configuration says where a job goes). Programs
print to the spooler, on `K:`.

```text
queue k:letter.txt      print a text file
print printer=a         programs print directly from now on
print queue=a           and to the spooler again
print                   how is it set?
```

The queue reads the file from a drive of its own machine. So the spool drive and
the files for `QUEUE` must be on `K:`, `L:` or `N:`. A file on `C:` is `not
queued`; copy it to `K:` first. `AGSGL` has no printer.

## Files

`AG` starts the names, so that they are not confused with those of other boards.

| File | Description |
| :--- | :--- |
| `AGON.INC` | Memory map, MOS functions, eZ80 macros |
| `AGCON.MAC` | Console driver: screen and keyboard, through the VDP on UART0 |
| `AGCON2.MAC` | The same for two consoles, with Alt-F1 and Alt-F2, for `AGMUL` |
| `AGSES.MAC` | Two sessions: swaps the state of the local user |
| `AGTSL.MAC` | Time slice between programs, for `AGMUL` |
| `AGTSL2.MAC` | The same for `AGBIG`, without common memory |
| `AGRTC.MAC` | Clock: 60 Hz tick from PRT 1, date and time |
| `AGBNK.MAC` | Bank-select driver (`SELBNK`) |
| `AGBNK2.MAC` | Bank driver for `EZBKMGR` (`AGBIG`), from the Min-eZ's `EZBNK2` |
| `AGDSKSD.MAC` | Disk driver A: images on the SD card, through MOS |
| `AGDSKRAM.MAC` | Disk driver B: RAM disk |
| `AGMOSF.MAC` | Files of the SD card for programs: user-defined functions (T-function 41, with `USRSUP`) that call MOS. Its header describes them |
| `MOSXFER.MAC` / `.GEN` | The command `MOSXFER` |
| `AGCKTU1.MAC` | Circuit driver for `tdfsd` on UART1 |
| `AGCKTENC.MAC` | Circuit driver for `tdfsd` on Ethernet, MOD-ENC28J60 on UEXT |
| `AGNITSGL`, `AGNITNET`, `AGNITSES`, `AGNITSE2`, `AGNITLDR` | `HDWNIT`: `AGSGL`; `AGNET` and `AGETH`; `AGMUL`; `AGBIG`; the loader |
| `AGSGL.GEN` / `.PAR` | Single user, banked (`STDSINGL` + `BNKMGR`) |
| `AGNET.GEN` / `.PAR` | Banked, with network (`STDMASTR` + `BNKMGR` + `BNKREQ`) |
| `AGETH.GEN` / `.PAR` | The same with `AGCKTENC` in place of `AGCKTU1` |
| `AGMUL.GEN` / `.PAR` | `AGETH` with `AGCON2`, `AGSES` and `AGTSL` |
| `AGBIG.GEN` / `.PAR` | Two sessions without common memory, with network, printing and `ATTACH` |
| `AGATT.SYS` | `AGETH` with `ATTACH`; `build.sh` makes its `.GEN` and `.PAR` |
| `AGLOAD.GEN` / `.PAR` | The standard loader (`STDLOADR`, the guide's `OSLOAD.COM`) |
| `TDOS.ASM` | MOS program that starts the loader. MOS cannot run a `.COM` file |
| `ENCTEST.ASM` | MOS program that checks the MOD-ENC28J60 and the way to `tdfsd` |
| `build.sh`, `test/` | Build and test |

`AGCON`, `AGBNK` and `AGCKTU1` come from the Min-eZ's `EZCON`, `EZBNK` and
`EZCKTU1`. `AGCKTENC` has the frame logic of `AGCKTU1` and the Ethernet frames
of `CKTW55` (TurboDOS/RomWBW). A change of the link protocol goes into all of
them.

## Memory

| Address | Use |
| :--- | :--- |
| `04,0000h` | `TDOS.BIN`; afterwards only its clock reading is used. In `AGMUL` then session 2's programs |
| `05,0000h` | bank 0: TurboDOS |
| `06,0000h` | bank 1: programs |
| `07,0000h`-`0B,BFFFh` | RAM disk |
| `0B,C000h`-`0B,FFFFh` | MOS, which the disk driver needs |

The 8 KB of RAM on the eZ80 chip are common memory, `E000h`-`FFFFh` of either
bank, by moving them along with `MBASE`.

In `AGBIG` they are switched off, and all 64 KB of a bank are its own:

| Address | Use in `AGBIG` |
| :--- | :--- |
| `04,0000h` | programs of session 2 |
| `05,0000h` | TurboDOS |
| `06,0000h` | programs of session 1 |
| `07,0000h`, `08,0000h` | output of session 1 and 2 while it is hidden |
| `09,0000h`-`0B,BFFFh` | RAM disk |
| `0B,C000h`-`0B,FFFFh` | MOS |

## Building

```sh
EMU=... TZ80=... TOOLSZ80=... build/build-dist.sh DIST
EMU=... TZ80=... TOOLSZ80=... EZ80ASM=... Agon/build.sh DIST OUTDIR
```

`EZ80ASM` is [agon-ez80asm](https://github.com/AgonPlatform/agon-ez80asm), for
`TDOS.ASM` and `ENCTEST.ASM`. The rest is as in the main README. Without the
script: `M80 =module` for each driver, then `GEN AGSGL.SYS ;KE000;UF8D0`, the same
for `AGNET.SYS` and `AGETH.SYS`, `GEN AGMUL.SYS ;KE000;UE41B`, `GEN AGBIG.SYS`,
`GEN AGLOAD.COM` and `GEN MOSXFER.COM`.

## Testing

`test/gate.py` starts the systems in
[fab-agon-emulator](https://github.com/tomm/fab-agon-emulator) (commit
`068a3cb`, with `test/emulator.patch`, `cargo build --release -p
agon-cli-emulator`) and checks disks, clock, console and network, also with
MOS's own SD card code, the console from Linux, and the two sessions of `AGMUL`
(`ses`), also with a program that only calculates (`test/BURN.ASM`), of
`AGBIG` (`bigses`, `bigboth`, `big`, `slow`), and `MOSXFER` (`xfer`, `bigxfer`). See the comment at its top. The patch adds a model of the ENC28J60: it checks the timing on the SPI port and what the data sheet and
the errata forbid, and can lose frames. It also adds the terminal's answer to
"is Alt down?": a line of input that begins with 1Ch is typed with Alt down.

The command-line emulator stands in for the real VDP: it doesn't show how
TurboDOS looks on the terminal, and doesn't test the special keys.

## Differences from the Implementor's Guide

Entry points, register use, semaphores and one-time code in `?INIT?` follow the
*Z80 Implementor's Guide*. The machine forces these differences:

- **The clock interrupt does not end in `ISRXIT#`** and has its own stack. MOS
  runs the eZ80 in mixed memory mode, where only `RETI.L` can return. So there
  is no time slice from the clock, except in `AGMUL` and `AGBIG`: other processes run when
  the current one calls TurboDOS. A tick that comes while MOS runs is made up at
  the next one.
  Without help, a program that polls for a key, such as `DIR` at `<CR> to
  Continue`, lets nothing else run, not even the network. `ATTYLD = 0FF` in
  `AGATT` makes `ATTACH` give the others a turn in the console status call, once per
  tick. The guide forbids a dispatch there; only `AGATT` does it. In `AGMUL`,
  `AGTSL` has the clock interrupt return to a routine that dispatches as
  `ISRXIT#` does, when it stopped a program. TurboDOS itself is not stopped:
  there, `AGSES` uses `SETDR1#` and `SETDR2#`, which TurboDOS calls in every
  function, to ask for a dispatch when a process has run for a tick.
- **`AGBIG` uses PRT 2 for shorter time slices** while frames go over the network,
  and for 50 ms after. `AGCKTENC` polls (see below), once per dispatch: 60 times
  a second next to a program that calculates. It calls `TSFAST` in `AGTSL2`
  for each frame; PRT 2 then interrupts every ms, and otherwise is off. In the
  emulator a copy from `tdfsd` next to such a program went from 3 to 21 KB/s
  (38 KB/s alone).
- **The receive interrupts don't use `INTSTK#` or `SIGNAL#`.** They run in ADL
  mode and only fill a buffer; a poll routine signals the semaphore.
- **Part of `SELBNK` is in bank 0**, not in `?BANK?`: only ADL code can change
  `MBASE`.
- **The SD card driver waits inside MOS.** Its file functions return when the
  transfer is done, so other processes stand still for that time. The same goes for
  `AGMOSF`, for 128 bytes at a time.
- **`AGCKTENC` polls**, because the chip's interrupt is on the I2C clock line. It
  waits in a loop for each byte on the SPI port (2.6 microseconds), up to 2 ms
  for a frame that is still being sent, and twice about 3 ms at the start for the
  reset of the chip, because `HDWNIT` may not call `DELAY#`.
- **The poll routine of `AGCON2` stays linked** and also sends the few characters
  that switch the screen or ask for the Alt key: a switch must work when no
  process waits for a key.
  In `AGBIG` it also sends the hidden session's output after a switch, up to 128
  characters at a time, and waits in a loop for the UART meanwhile, 0.1 ms for 16
  characters and about 1 ms in all. The guide forbids that, but 16 characters for
  each turn would take a minute for a full buffer while the other session
  calculates.
- **`AGBIG` has no `SELBNK` and no `?BANK?` segment.** The guide's bank driver needs
  common memory; `EZBKMGR` and `AGBNK2` do without.
- **The dispatcher calls `SESSWP#`** (`DSPCHR`, only `AGMUL` and `AGBIG` have it). The guide
  knows one local user. In other systems it is undefined and does nothing.
- **A program of our own starts the standard loader**, because MOS can't.

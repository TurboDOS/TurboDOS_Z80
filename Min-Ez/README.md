# TurboDOS 1.45 for Min-eZ V1.1M (eZ80F91)

Z80-mode TurboDOS drivers, system generation files (`.GEN`), and parameter files (`.PAR`) for the **Min-eZ V1.1M** eZ80F91 AcclaimPlus! SBC (50 MHz).

A zip with a standalone single-user system, all sources and a microSD card image is in [`turbodos-1.45-minez.zip`](turbodos-1.45-minez.zip). `package/` here has its settings, DO files and guide ([PDF](package/Min-eZ-Quick-Start.pdf)); [`package/README.md`](../package/README.md) says how it is made.

## Hardware & Memory Map

- **CPU:** Zilog eZ80F91 @ 50 MHz running in Z80 mode (`MBASE = 20h` for the OS bank, `MADL = 1`)
- **External SRAM:** from `20,0000h`, 2 MB (`3F,FFFFh`) on this board:

| Address (2 MB) | Under CP/M | Under TurboDOS |
| :--- | :--- | :--- |
| `20,0000h–20,FFFFh` | CP/M and BIOS | Bank 0: TurboDOS |
| `21,0000h` to the RAM disk | BIOS buffers | restart marker of the BIOS (`21,0000h`), interrupt vectors (`21,0600h`), buffers of the serial flash driver (`21,1000h`) |
| `21,4000h`, `21,8000h` or `21,A000h` to `3E,FFFFh` | RAM disk `A:` | RAM disk `A:`, the same files |
| `3F,0000h–3F,FFFFh` | end of the RAM disk | Bank 1: programs (56 KB TPA) |

- **Internal GP SRAM:** `FF,E000h–FF,FFFFh` (8 KB common area `E000h–FFFFh` when `RAM_CTL = 80h`, `GPRM_EN = 1`, `ERAM_EN = 0`)
- **Parallel MRAM (`MDRIVE`):** `D0,0000h–EF,FFFFh` (2 MB non-volatile `CS2`, 2 wait states)
- **Console (`UART0`):** CP2105 Enhanced UART, 115,200 8N1 with hardware RTS/CTS
- **Network (`UART1`):** CP2105 Standard UART, 460,800 8N1 (`CKTBRG = 7`, 446,429 bps actual) bridged to Linux `tdfsd`
- **Clock:** Timer 1 at 60 Hz (`MADL = 1` IVT + `RETI.L`) and battery-backed RTC (BCD mode)

Internal flash (`00,0000h–00,7FFFh` containing `eZ_RESET` and embedded CP/M 2.2) is left untouched; TurboDOS is loaded from CP/M with `TDLOAD.COM`, the standard TurboDOS loader.

### Board BIOS version

The BIOS places the external SRAM at cold boot, so the drivers must match it. They are set for `EXT_RAM# = 20h`, which the BIOS uses since its V0.4 beta (beta numbers count down) and in V1.0 and later, for example V1.4. The betas V0.9 to V0.5 use `04h`: for those, set `EXT_RAM` in `MINEZ.INC` and `EXTRAM` in `EZCKTEMC.MAC` to `04H` and assemble again. The version is in the CP/M sign-on line. A system built for the wrong bank does not start.

## Files

The Min-eZ's own source files start with `EZ`, so that they are not confused with the drivers of other boards. `M80` keeps only 6 characters of a module's `NAME`, so those are shorter: `EZDSKRAM.MAC` is module `EZRAM` in a `GEN` map.

| File | Description |
|---|---|
| `MINEZ.INC` | eZ80F91 I/O equates, `MDRIVE` geometry, mixed-mode Z80/ADL macros (`JP_LIL`, `JP_SIS`, `CALL_IL`, `IN0`, `OUT0`) |
| `EZCON.MAC` | `UART0` console driver (`115200` 8N1, RTS/CTS, interrupt-driven input with a 256-byte buffer; the attention key discards the text typed ahead of it) |
| `EZRTC.MAC` | `STMIX` (`MADL=1`) 512-byte-aligned IVT, 60 Hz Timer 1 ISR, and BCD RTC cold-start seeding (avoids UP0139 binary-mode errata) |
| `EZDSKRAM.MAC` | Disk driver A: RAM disk (`A:`) and parallel MRAM (`M:`) |
| `EZDSKROM.MAC` | Disk driver B: ROM disk (`B:`) |
| `EZDSKSD.MAC` | Disk driver C: microSD card: the CP/M partition of the BIOS (`C:`), RomWBW `hd1k` slices (`J:`, `K:`, `L:`, `N:`) and FAT partitions (`O:`) |
| `EZDSKSF.MAC` | Serial flash (`P:`, and `O:` with a second chip). Not in the systems built here, see [Serial flash](#serial-flash) |
| `EZMEMDSK.MAC` | Common module, not a driver: the copy and request routines that `EZDSKRAM`, `EZDSKROM` and `EZDSKSF` share |
| `EZNITSGL.MAC` | Hardware init (`HDWNIT`) for `TDSGL` |
| `EZNITNET.MAC` | Hardware init (`HDWNIT`) for `TDBPI` |
| `EZNITLDR.MAC` | Hardware init (`HDWNIT`) for `TDLOAD`; also asks CP/M's BIOS for the size of the RAM disk, and puts the loader's buffers over its own start-up code |
| `EZBNK.MAC` | eZ80F91 bank-select driver (`SELBNK` / `BNKINA`): switches `MBASE` (`20h` / last 64 KB of the RAM) + `RAM_ADDR_U` in ADL mode with 8 KB GP SRAM common (`E000h–FFFFh`, `RAM_CTL = 80h`) |
| `EZCKTU1.MAC` | `UART1` circuit driver for `tdfsd` (460,800 bps default `CKTBRG = 7`; 27 for 115,200). A receive interrupt fills a buffer of 512 bytes, so nothing is lost while a program calculates. With `EZTSL`, the end of a message also ends that program's turn |
| `EZCKTEMC.MAC` | eZ80F91 EMAC + `KSZ8081MNX` ARP/IPv4/UDP circuit driver (for boards with working Ethernet) |
| `EZCONTEL.MAC` | TCP/Telnet console driver for use with `EZCKTEMC` |
| `TDSGL.GEN` / `.PAR` | Single user, banked, no network (`STDSINGL` + `BNKMGR`) |
| `TDBPI.GEN` / `.PAR` | Banked, with network over `UART1` (`STDMASTR` + `BNKMGR` + `BNKREQ`) |
| `TDMUL.GEN` / `.PAR` | Two sessions on the two serial ports, no network: see [Two sessions](#two-sessions) |
| `EZBKMGR.MAC` | Bank manager without common memory, in place of `BNKMGR` (`TDMUL`, and `AGBIG` in `Agon/`) |
| `EZBNK2.MAC` | Bank driver for `EZBKMGR`, in place of `EZBNK`: the way into and out of a program's bank, and copies between the banks |
| `EZSES.MAC` | Several user sessions: swaps the state of the local user (`TDMUL`, `TDATT`, and `AGBIG` in `Agon/`). It needs `DRVTBL` in the system |
| `EZTSL.MAC` | Time slice: stops a program that calculates, so that the other sessions run (`TDMUL`, `TDATT`): at every clock tick, and when a message from the network has arrived |
| `EZCON2.MAC` | Console driver for `UART0` and `UART1`, in place of `EZCON` (`TDMUL`, and `TDATT` with `NMBCON = 1` for `UART0` alone). Its output is interrupt-driven too: with `EZCON` a program that calculates in another session would slow it down to 120 characters a second |
| `EZNITSES.MAC` | Hardware init (`HDWNIT`) for `TDMUL` |
| `TDATT.GEN` / `.PAR` | One terminal, network, and four sessions to attach to: see [Sessions over the network](#sessions-over-the-network) |
| `EZATT.MAC` | Console driver of the sessions that people attach to (`TDATT`), with the T-function 41 calls for `tdattach` |
| `EZCONTBL.MAC` | `CONTBL` for up to eight sessions (`TDATT`) |
| `EZNITATT.MAC` | Hardware init (`HDWNIT`) for `TDATT` |
| `TDLOAD.GEN` / `.PAR` | Loader (`STDLOADR`, the guide's `OSLOAD.COM`); its name avoids the `OSLOAD.COM` that comes with this CP/M |

## Building

Assemble the drivers with `M80` and link with `GEN` (using the TurboDOS Z80 distribution `.REL` modules). `BNKMGR` provides `LCLLOD`, so there is no `FASLOD`, and `BNKREQ` takes the place of `NETLOD`:

```text
M80 =EZNITSGL
M80 =EZNITNET
M80 =EZNITLDR
M80 =EZRTC
M80 =EZCON
M80 =EZMEMDSK
M80 =EZDSKRAM
M80 =EZDSKROM
M80 =EZDSKSD
M80 =EZCKTU1
M80 =EZBNK
GEN TDSGL.SYS ;KE000;UF8D0
GEN TDBPI.SYS ;KE000;UF8D0
GEN TDLOAD.COM
```

`TDMUL.SYS` and `TDATT.SYS` have no options. Assemble the other modules that their `.GEN` files name first.

For `TDMUL`, also assemble `EZBKMGR`, `EZBNK2`, `EZSES`, `EZTSL`, `EZCON2` and `EZNITSES`. It has no common memory, so `GEN` gets no `;K`:

```text
GEN TDMUL.SYS
```

Earlier non-banked and banked configurations (`MINEZSGL`, `MINEZNET`, `MINEZBNK`) are in the Git history.

> **Note (`RAM_CTL = 80h`):** `EZBNK` sets `RAM_CTL = 80h` (`GPRM_EN` only, `ERAM_EN = 0`) when aligning `RAM_ADDR_U` with `MBASE`. Setting `ERAM_EN` (`40h`) would map the 8 KB EMAC SRAM over `C000h–DFFFh` in the active bank, hiding OS code/data.

## Testing in the simulator

`sim/run.sh` assembles the disk and console drivers and the line editor `FANLED`, and runs them in a small eZ80 simulator, written in Python for this purpose. It needs `M80.COM`, `L80.COM`, `emu2` and `TZ80.CMD`; see the comment at its top.

```sh
EMU=... TZ80=... TOOLSZ80=... Min-Ez/sim/run.sh
```

| File | Purpose |
| :--- | :--- |
| `sim/ez80.py` | The eZ80 instructions that the drivers use, in Z80 and ADL mode, with 16 MB of memory |
| `sim/devices.py` | The serial flash chips and the SD card |
| `sim/HARNDSK.MAC`, `sim/HARNCON.MAC`, `sim/HARNFAN.MAC` | Stand in for TurboDOS (`WAIT#`, `SIGNAL#`, `DELAY#`, ...) |
| `sim/test_disks.py` | RAM disk, ROM disk and MRAM, with 512 KB to 4 MB of RAM |
| `sim/test_flash.py`, `sim/test_sd.py` | Serial flash with one and two chips; microSD card |
| `sim/test_console.py` | Console, with receive interrupts at random moments |
| `sim/test_fanled.py` | Line editor `FANLED`, with random keys against a model of the line and the screen |

It runs one driver at a time, not a TurboDOS system. It knows nothing of timing, the clock interrupt, bank switching, the network or electrical faults, so test a changed driver on the board too.

`sim/sessions.sh` starts whole systems, `TDMUL`, `TDATT`, `TDSGL` and `TDBPI`, with `TDLOAD` in a second simulator (`sim/board/`, in Rust, with the eZ80 emulator of the crate `ez80`):

```sh
EMU=... TZ80=... TOOLSZ80=... TDFSD=... Min-Ez/sim/sessions.sh DIST COMDIR
```

`TDFSD` is a checkout of tdfsd after `make`. Without it the tests of the network (`TDBPI`, `TDATT`) are left out.

| File | Purpose |
| :--- | :--- |
| `sim/board/` | The board: memory map with the on-chip RAM, interrupts, Timer 1, both UARTs (as TCP ports), the clock and the SD card |
| `sim/board.py` | Runs it, makes the disks and reads them back |
| `sim/TSTSES.MAC` | Test program: function calls with buffers at the end of the TPA, disk error and abort routines, locks, and a long calculation that checks all registers |
| `sim/TSTDRV.MAC` | Test program: changes the drives, user areas and search drive of a session (`DRVTBL`), as `LOGON` would |
| `sim/test_sessions.py` | The tests, listed at its top |

It counts CPU cycles, but without wait states, and CP/M's BIOS is only a stand-in for the call that `TDLOAD` makes. The network, the serial flash and the real USB ports, card and clock chip are not in it.

## Starting from CP/M 2.2

| Command | Loads |
| :--- | :--- |
| `TDLOAD` | `M:TDSGL.SYS` |
| `TDLOAD M:TDBPI` | `M:TDBPI.SYS` |
| `TDLOAD M:TDMUL` | `M:TDMUL.SYS`, two sessions |
| `TDLOAD C:TDSGL` | `C:TDSGL.SYS`, from the SD card |

The drive that the system is loaded from becomes the system disk, where TurboDOS looks for commands that are not on the current drive. To go back to CP/M, press RESET.

**`TDLOAD` and the systems belong together.** With `DRVTBL`, `TDBPI` reaches into the place where `TDLOAD` had its disk buffers until now, and with an older `TDLOAD` it stops without a message. The new `TDLOAD` puts them about 1 KB lower, over start-up code that it no longer needs. `TDBPI` then has about 400 bytes left before it meets them. So replace `TDLOAD.COM` first, or together with the systems; it also loads the older ones.

The CP/M BIOS leaves the 8 KB internal GP SRAM mapped at `20,E000h–20,FFFFh`. `EZNITLDR` moves it away (`RAM_ADDR_U = 0FFh`, `RAM_CTL = 40h`), so the high part of the system reaches the external SRAM, from where `BNKINA` copies it.

## Two sessions

`TDMUL` serves two users: session 1 on `UART0`, session 2 on `UART1`, both 115,200 8N1 with RTS/CTS (`CONBRG` in `TDMUL.PAR`). These are the two serial ports of the board's USB connector. `UART1` is then not free for `tdfsd`, so there is no network. Stop `tdfsd` on the Pi before you start `TDMUL`: if it still has the port open, its frames arrive in session 2 as typed input (`~`, `^@`) and parts of the output are missing. Tested on the board on 27 December 2026: MBASIC in an endless loop in one session and various programs in the other, without a visible slowdown.

| Address (2 MB) | Contents |
| :--- | :--- |
| `20,0000h–20,FFFFh` | TurboDOS, with its disk buffers |
| `3E,0000h–3E,FFFFh` | programs of session 2 |
| `3F,0000h–3F,FFFFh` | programs of session 1 |

- **63 KB for programs** (`0100h–FE05h`), 61 KB in `TDSGL`. The rest of the bank holds the jumps to bank 0 and the BIOS branch table.
- **Nothing is common to the banks**, and the on-chip RAM is not used. `BNKMGR` needs common memory for its buffers and for the stack while the bank changes. `EZBKMGR` has nothing on a stack at that moment, as in the `BNKFCN` of M. J. Winter's bank manager `BMXBMG`, and copies with 24-bit addresses. The code that changes the bank is in bank 0 only.
- **Both sessions run at the same time**, also while one calculates. Files opened by one are locked for the other as in any TurboDOS network.
- `EZSES` keeps one copy of the state of the local user for each session, and swaps it before a session's process runs. That includes the file names and the command tail in bank 0's base page.
- **The RAM disk `A:` ends 128 KB before the end of the RAM** (`RAMBKS = 2`), 64 KB earlier than in the other systems. If a file made under CP/M or `TDSGL` uses that part, `A:` is not ready.
- `BANK 0` is refused, because both sessions would share it. So programs that need it for physical disk access, such as `FORMAT` and `VERIFY`, do not work here: use `TDSGL` or CP/M.
- A program with interrupts off, or in ADL mode, is not stopped by the time slice.
- The disk error routine of a program (T-function 7) must not call TurboDOS, as the *Programmer's Guide* says. It has a small stack of its own.
- Without a terminal program on its port, a session waits at its next output. The other one goes on.
- **Each session has its own drives, allowed user areas and search drive** (`DRVTBL`, and `SESREQ` in place of `NETREQ`): see the [main README](../README.md#drives-of-a-session).

## Sessions over the network

`TDATT` has one terminal, on `UART0`, and the network of `TDBPI` on `UART1`. Besides the session of the terminal it has four more, which people use from Linux with `tdattach` (`scripts/` in [tdfsd](https://github.com/TurboDOS/tdfsd), described in its `docs/attach.md`):

```sh
tdattach 0329               # the session you left, or else the first free one
tdattach -n 3 0329          # session 3
tdattach --status 0329      # who has which session
```

The number is the board's node in hexadecimal, as `tdfsd`'s log gives it (`is node 0x0320`). `tdattach` has to connect to the `tdfsd` that has the board's serial line, so run it there, or name it with `-s`: another `tdfsd` does not pass its calls on. That `tdfsd` needs `listen = 127.0.0.1:7010` in its configuration. All of [Two sessions](#two-sessions) is true here too: 63 KB for each session, no `BANK 0`, and so on.

- **The sessions exist from the start**, each with 64 KB at the end of the RAM, so the RAM disk `A:` is 256 KB smaller than in `TDBPI`. A file that CP/M or another system has put there makes `A:` not ready.
- **A session goes on when its user detaches** (Ctrl-] `d`), or when the connection is lost, after 10 seconds. The next `tdattach` of the same user goes back to it. The last 255 characters of output are kept for that.
- **A session is free again after `LOGOFF`.** While its user is logged on, nobody else gets it, except with `tdattach -f -n`.
- **These sessions start with `LOGON`.** `ATTACH` has no password, and everybody who reaches `tdfsd`'s port can attach. Session 1, on the terminal, logs on by itself as before.
- The terminal's own session is not one to attach to.
- The board serves requests of other machines (`NETSVC`), as `TDBPI` does, so they can also reach its disks.

`LOGON` needs two files in user area 31 of the disk that `TDATT` is loaded from. For `M:`, and a `USERID.SYS` made on the drive that is `H:` here:

```text
0M>COPY LOGON.COM 31M:WARMSTRT.AUT
0M>COPY H:USERID.SYS 31M:
```

Do that before you start `TDATT`, or start it again. Without them a session shows the prompt `31M>`, with which nobody can do anything. `USERID.SYS` has a line for each user, `userid,password,user area` and `P` for a privileged user (*User's Guide*, `LOGON` command), for example `MARY,SECRET,1` or `JOHN,SECRET,0P`. A user who is not privileged only sees the files of their own area and the global ones, and that is true for `LOGOFF.COM` too.

For another number of sessions, up to eight in all, change `CONAST`, `NMBSES` and `RAMBKS` in `TDATT.PAR`.

Tested in the simulator with the real `tdfsd` and `tdattach`. On the board, it starts and a first `tdattach` gets a session (2026-12-27); several sessions at once are not tried there yet.

## Drives

The letters follow CP/M's where the disk exists there:

| Drive | Disk | CP/M |
| :--- | :--- | :--- |
| `A:` | RAM disk, 64 KB smaller than in CP/M | `A:` |
| `B:` | ROM disk, 224 KB of the internal flash. Read-only | `B:` |
| `C:` | microSD card, CP/M partition | `C:` |
| `D:`–`G:` | `tdfsd` node `0101h`, drives `A:`–`D:` (`TDBPI` only) | - |
| `H:`, `I:` | `tdfsd` node `0102h`, drives `A:`, `B:` (`TDBPI` only) | - |
| `J:`, `K:`, `L:` | microSD card, `hd1k` slices 0 to 2 | - |
| `M:` | Parallel MRAM, 2 MB | `M:` |
| `N:` | microSD card, `hd1k` slice 3 | - |
| `O:` | microSD card, first FAT partition (not in `TDATT`, see [below](#fat-partition)) | (serial flash) |
| `P:` | Not assigned (serial flash under CP/M) | `P:` |

Each type of disk has its own driver. The order of the drivers in the `.GEN` file gives them their letters (`DSKDRA`, `DSKDRB`, ...), and `DSKAST` in the `.PAR` file says which driver and unit serves each drive.

### ROM disk

`ROVECT = (0002)` in the `.PAR` files marks `B:` read-only from the start, as the command `SET B: ;+R` does. TurboDOS then refuses to change files before it calls the driver, and does not try to write its allocation map to the disk. The driver itself gives an error for any write. CP/M's `STAT` shows sizes of 0k on a read-only drive; TurboDOS's `DIR` shows them correctly.

### RAM disk

- It is CP/M's own disk: files put there under CP/M are there under TurboDOS, and after a RESET the other way round. A power-off loses them.
- **Do not fill it to the end under CP/M.** Banked TurboDOS runs programs in the last 64 KB of the RAM. If a file uses that part, `A:` is not ready under TurboDOS, and programs overwrite the file.
- CP/M's BIOS sizes its RAM disk to the RAM it finds. `TDLOAD` asks the BIOS for the disk's parameters (function `SELDSK`) and passes them on at `0050h`. The end of the RAM is read from the chip-select registers that the BIOS has set. The RAM is not tested again, so nothing on the disk changes. TurboDOS works this out at each start, for 512 KB, 1, 2, 2.5 and 4 MB of RAM. With 512 KB there are 344 to 368 KB left for the disk. Only 2 MB has been tested on a board; the other sizes were tested in a simulation.
- The start of the disk depends on how many serial flash chips the BIOS finds. If that changes from one start to the next, CP/M itself no longer finds the files.

### Serial flash

`TDSGL` and `TDBPI` do not have this driver, which saves about 1,400 bytes of bank 0. To add it to a system:

1. In `EZNITSGL.MAC` or `EZNITNET.MAC`, remove the `;` before `CALL DSKIND##`.
2. In the `.GEN` file, remove the `;` before `EZDSKSF`. It must stay after the other three disk drivers.
3. In the `.PAR` file, remove the `;` before the second `DSKAST+2A` line, and delete the first one. To keep the FAT partition, give it another letter, for example `DSKAST+0C = 10,DSKDRC` for `E:` in `TDSGL`.
4. Assemble `EZDSKSF` and the changed module, and run `GEN` again.


- With two chips, each disk is spread over both. If only the first chip answers, `P:` is on that chip alone and `O:` is not ready. The BIOS does the same, and the two layouts differ, so a disk formatted with two chips must be formatted again to use it with one. If the driver does not find as many chips as the BIOS did, neither disk is ready.
- A disk whose directory does not look like a CP/M directory is not ready. Format it with `@FMT` under CP/M, then start TurboDOS again.
- Writes collect in RAM and reach the chips about half a second after the last write. Wait a moment before pressing RESET.

### microSD card

| Drive | Disk |
| :--- | :--- |
| `C:` | 8 MB partition of type `52h`, the one that `@FMT` makes |
| `J:`, `K:`, `L:`, `N:` | Slices 0 to 3 (8 MB each) of a partition of type `2Eh`, the `hd1k` layout of RomWBW |

- Both partitions must be primary ones in the card's master boot record. Each system looks only for its own type, so one card can serve CP/M, TurboDOS and RomWBW, next to a FAT32 partition.
- A drive without a card, without its partition or with an empty or unknown directory area gives "Not ready". Run `CHANGE` before removing a card.
- The disk buffers must be at least 512 bytes, the sector size of the card (`BUFSIZ = 2` in the `.PAR` files).
- Tested with a 16 GB SDHC card; SDSC and version 1 cards only in a simulation of the SPI port.

### FAT partition

`O:` is the first partition of the card that DOS, Windows or Linux formatted with FAT12 or FAT16. Files go both ways without a transfer program: put the card into a PC and copy them. The module `FATMGR` does this; the [main README](../README.md#fat-disks) says what it can do.

- The partition must be a primary one of type `01h`, `04h`, `06h` or `0Eh`, up to 2 GB. FAT32 and exFAT, which new cards have, are not read. A card can have the CP/M partition, the `hd1k` one and a FAT partition together. In Linux, for a card whose partition table has room for it, and with the right names in place of `sdX` and `sdX3`:

  ```sh
  sudo fdisk /dev/sdX                      # n: new primary partition, +1G; t: type 6
  sudo mkfs.fat -F 16 -n TURBODOS /dev/sdX3    # erases that partition
  ```

- The driver has units `10h` to `13h` for the first four FAT partitions. Give the others letters in `DSKAST`.
- `CD`, `MKDIR`, `RMDIR` and `DIR` in `../cmds/` work with directories.
- Run `CHANGE` before you take the card out, as for the other drives of the card.
- `TDATT` does not have it, because `FATMGR` takes 9 KB of bank 0, and with it five busy sessions ran out of memory: `COPY` could not make its file. To add it, set `NMBUFS = 4` in `TDATT.PAR` (five busy sessions work with that, in the simulator), remove the `;` before `FATMGR` in `TDATT.GEN` and before the second `DSKAST+2A` line in `TDATT.PAR`, and delete the first one.
- Tested in the simulators only, not yet on a board.

## Connecting to `tdfsd` over `UART1`

The Min-eZ's second USB serial port is `UART1`. `tdfsd` can open it directly; use the port's fixed name, because `/dev/ttyUSBn` changes when the board is plugged in again:

```text
tty = /dev/serial/by-id/usb-Silicon_Labs_Min-eZ-USB_CP2105_Bridge_Controller_Min-eZ-USB_0001-if01-port0 460800 rtscts
```

`tdfsd` gives the board its node number. The driver asks for it once a second until it has one.

## Differences from the Implementor's Guide

The drivers follow the *Z80 Implementor's Guide*: entry points, register use, semaphores, and one-time code and data in `?INIT?`, which TurboDOS gives back after the start. The board forces these differences:

- **Interrupt vectors are outside bank 0**, at `21,0600h`, not in `?PAGE?`. The eZ80F91 needs them on a 512-byte boundary; `?PAGE?` guarantees 256. This also saves bank 0 space.
- **The clock interrupt does not end in `ISRXIT#`** and uses its own stack. In mixed memory mode the CPU saves the interrupted state on the ADL stack, which only `RETI.L` can restore, and `ISRXIT#` ends in a Z80 `RETI`. So there is no time slice from the clock: other processes run when the current one calls TurboDOS. `TDMUL` and `TDATT` have one: `EZTSL` changes the address that the interrupt returns to.
- **Part of `SELBNK` is in bank 0**, not in `?BANK?`: `MBASE` can only be changed by code that runs in ADL mode, which has a fixed 24-bit address.
- **`EZBKMGR` and `EZBNK2` have no `SELBNK` and no `?BANK?` segment** (`TDMUL`, `TDATT`). The guide's bank driver needs common memory; these do without.
- **The receive interrupts of the console and of the link to `tdfsd` do not use `INTSTK#`, `SIGNAL#` or `RETI`.** They run in ADL mode on the ADL stack and only fill a buffer. A process that waits for input waits with `WAIT#`, and a poll routine signals the semaphore.
- **`HDWNIT` of the loader calls CP/M's BIOS** once, for the size of the RAM disk.
- **Waits of up to 20 microseconds**, for one byte to the SD card, are loops. Longer ones use `DELAY#`.

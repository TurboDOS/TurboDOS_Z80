# TurboDOS 1.45 for the Min-eZ

_Standalone Single-User System: Quick Start_

_First Edition, December 2026, by Lodden Services, LLC_

## Introduction

This package contains TurboDOS 1.45 for the Min-eZ V1.1M, a single-board computer with an eZ80F91 processor. It is a simple system for one user. It needs no network and no other computer, and it starts from the CP/M 2.2 that is built into the board. It leaves CP/M as it is: press RESET to go back.

The package has everything that the system is made of. You can look at the source of the operating system and the drivers on your PC, change it, and rebuild TurboDOS on the Min-eZ itself.

The system was tested on a Min-eZ. This package was built from the same sources, and its card image and its rebuilding were tested in simulators, not yet on a board.

## Contents of the Package

Each folder of the zip file is also a user area on the card image.

| Folder | User | Contents |
|---|---|---|
| RUN | 0 | The loader TDLOAD.COM, the system TDSGL.SYS, all TurboDOS commands and the editor TE |
| OS | 3 | The source of every TurboDOS module, the package lists, the source of DATE, DIR, MOUNT, CD, MKDIR, RMDIR and VER, and the .REL files made from them |
| MINEZ | 4 | The Min-eZ drivers, and the .GEN and .PAR files of TDSGL and TDLOAD |
| NETWORK | 5 | Network drivers and example systems. You don't need them for the single-user system |
| EDITOR | 6 | The source and the license of the editor TE |

The file "turbodos-minez-sd.img" is a microSD card with all of this on it.

## Starting TurboDOS

### From a New SD Card

1. Write "turbodos-minez-sd.img" to a microSD card with a program such as balenaEtcher, Win32 Disk Imager or "dd". **This erases the whole card.**
2. Put the card into the Min-eZ and press RESET to start CP/M.
3. At the CP/M prompt, type:

```
A>C:
C>TDLOAD C:TDSGL
```

TurboDOS signs on and shows its prompt "0C>": user 0, drive C. It logs you on as a privileged user.

### From the MRAM

Drive M keeps its files without power and needs no card. To start from there, copy the RUN files to it, once, in TurboDOS:

```
0C>COPY 0C: 0M: ;N
```

**COPY with ;N replaces files of the same name on M without asking.** From then on, "M:TDLOAD" in CP/M starts "M:TDSGL.SYS".

If you have no card, send the files of the folder RUN to a CP/M drive with your usual file transfer program.

### Drives

| Drive | Disk |
|---|---|
| A | RAM disk, the same as in CP/M but 64K smaller. A power-off erases it |
| B | ROM disk, read-only |
| C | microSD card, CP/M partition |
| J, K, L, N | microSD card, RomWBW hd1k slices, if the card has them |
| M | MRAM, 2 MB |
| O | microSD card, first FAT12 or FAT16 partition, if the card has one: files of DOS, Windows and Linux. Not FAT32 |

Use the CHANGE command before you take out the card.

Drive O can have directories: CD, MKDIR and RMDIR work with them, and DIR shows them. Write "/" in paths, as in "CD O:/LETTERS".

## Trying It

```
0C>DIR                   files, with sizes and free space
0C>DATE                  date and time from the board's clock
0C>SHOW DIR.COM          attributes of a file (G = global)
0C>TE HELLO.TXT          edit a text
0C>TYPE HELLO.TXT
0C>4:                    go to user area 4, the drivers
4C>DIR
```

The up arrow or CTRL-R brings back the last command, and the arrow keys edit it. CTRL-SHIFT-6 is the attention key: it stops a listing. After it, CTRL-C ends the program and CTRL-Q lets it continue. The commands of user 0 on the system disk work in every user area.

The _TurboDOS 1.4 User's Guide_ describes all commands. FORMAT and BOOT need a disk driver that can format disks and write boot tracks, which the Min-eZ drivers can't. MASTER, RECEIVE, SEND and the printing commands are of use only with a network or a printer.

## Rebuilding TurboDOS

Start TurboDOS from the SD card and go to user area 4:

```
0C>4:
4C>DO REMAKE             link TDLOAD.COM and TDSGL.SYS again
4C>DO INSTALL C          put them into user 0 of drive C
```

**REMAKE** runs only GEN. Use it after you change a .GEN or .PAR file. TDSGL.GEN lists the modules of the system, and TDSGL.PAR sets its parameters, such as the prompt (CLPCHR) or which driver serves which drive (DSKAST).

**REBUILD** makes everything from source: it assembles all modules of the operating system in user area 3 and all drivers in user area 4, and then runs REMAKE. Use it after you change a .MAC file. If you changed one driver only, "M80 =EZCON" and "DO REMAKE" are enough.

**INSTALL** keeps the old files as TDSGLOLD.SYS and TDLDOLD.COM. Give it the letter of the drive that you start from. If the new system does not start, press RESET and type in CP/M:

```
A>C:
C>TDLDOLD C:TDSGLOLD
```

INSTALL replaces the old copies each time, so install again only after the new system has started.

For example, to change the prompt from ">" to "}":

```
4C>TE TDSGL.PAR          change CLPCHR = 03E to CLPCHR = 07D
4C>DO REMAKE
4C>DO INSTALL C
```

Press RESET and start TurboDOS again.

Only DATE, DIR, MOUNT, CD, MKDIR, RMDIR and VER have source. DIR and MOUNT are written in C and come from a compiler on Linux, so BUILDOS does not make them. The other commands are the programs of the original release.

## The Editor TE

TE is a small full-screen editor for ANSI terminals with 24 lines of 80 characters. ESC opens its menu, where S saves, X leaves TE and H lists the keys. The arrow keys, Home, End, Page Up and Page Down work.

- If your Backspace key deletes the character on the right, use TEDEL instead of TE.
- TE takes texts of up to 1,500 lines of 79 characters. All .GEN, .PAR and .DO files fit, and most Min-eZ drivers. Many operating system sources have longer lines, and TE refuses to open them: edit those on your PC.
- TE changes each tab to one space, and says so when it opens the file: press ESC. GEN and M80 accept that, but the columns no longer line up.
- When it saves, TE keeps the old text as TE.BKP.

TE is by Miguel Garcia (FloppySoftware) and is free software under the GNU General Public License: see COPYING.TXT and TE.TXT in the folder EDITOR. TE.COM and TEDEL.COM are the author's version 1.73 with the settings in TE.CF and TEDEL.CF.

## Adding a Network

The folder NETWORK, user area 5, has the drivers that connect the Min-eZ to tdfsd, the TurboDOS file server for Linux, and two examples:

| System | Connection | Status |
|---|---|---|
| TDBPI | Second USB serial port, to tdfsd on a Raspberry Pi or another Linux computer | Tested on a Min-eZ |
| TDETH | Ethernet | Example only. It links, but it has never run: our board's Ethernet does not work |

After a REBUILD, "DO BUILDNET" in user area 5 makes both. Copy the system to user 0 and load it by its name:

```
4C>5:
5C>DO BUILDNET
5C>COPY TDBPI.SYS 0C: ;N
```

Then, in CP/M, "TDLOAD C:TDBPI".

TDBPI.PAR is set up for our own network, where the Min-eZ reaches the server 0101 through another one, 0102. For a single tdfsd with the usual node 0101, delete the FWDTBL line, change CKTAST to "(0129),CKTDRA", and change the line for H and I to "DSKAST+15 = 0FF,(0000),0FF,(0000)". For TDETH, set the addresses at the top of TDETH.PAR. EZCONTEL.MAC is a console driver for Telnet over Ethernet. No example uses it.

The _TDFSD File Server Guide_ describes the server.

## More Information

- Sources and newer versions: [github.com/TurboDOS/TurboDOS_Z80](https://github.com/TurboDOS/TurboDOS_Z80). The file Min-Ez/README.md there describes the drivers, the memory map and the serial flash driver EZDSKSF, which is not in the system.
- Manuals: [github.com/TurboDOS/TurboDOS86](https://github.com/TurboDOS/TurboDOS86/tree/main/docs/manuals). The _TurboDOS 1.4 Z80 Implementor's Guide_ explains .GEN and .PAR files and drivers.

TurboDOS is a registered trademark of Software 2000, Inc. CP/M is a trademark of Digital Research. M80 is Microsoft's MACRO-80.

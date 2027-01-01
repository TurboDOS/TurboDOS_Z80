# TurboDOS 1.45 for the AgonLight2

_Standalone Single-User System: Quick Start_

_First Edition, December 2026, by Lodden Services, LLC_

## Introduction

This package contains TurboDOS 1.45 for the Olimex AgonLight2 and the Agon Light, single-board computers with an eZ80F92 processor. It is a simple system for one user. It needs no network and no other computer, and it starts from MOS, the Agon's own system. Press RESET to go back to MOS.

The package has everything that the system is made of. You can look at the source of the operating system and the drivers on your PC, change it, and rebuild TurboDOS on the Agon itself.

The system was tested on an AgonLight2, and MOSXFER there with a system for two users. This package was built from the same sources, and it was tested in the Agon emulator, and its rebuilding also in a simulator, not yet on a board.

## Contents of the Package

Each folder in capital letters is also a user area on drive C.

| Folder | User | Contents |
|---|---|---|
| sdcard | | The folder tdos for the SD card |
| RUN | 0 | The system AGSGL.SYS, all TurboDOS commands, MOSXFER and the editor TE |
| OS | 3 | The source of every TurboDOS module, the package lists, the source of DATE, DIR, CD, MKDIR, RMDIR and VER, and the .REL files made from them |
| AGON | 4 | The Agon drivers, MOSXFER, and the .GEN and .PAR files of the system AGSGL and the loader AGLOAD |
| NETWORK | 5 | Network drivers and example systems. You don't need them for the single-user system |
| EDITOR | 6 | The source and the license of the editor TE |

The folder "tdos" has "tdos.bin", which starts TurboDOS from MOS, the loader "agload.com", the network test "enctest.bin", and "cpmc.dsk": this file is drive C, with all of the files above on it.

## Starting TurboDOS

1. Copy the folder "tdos" from "sdcard" to the top of the Agon's SD card. Other files on the card can stay.
2. Put the card into the Agon and switch it on.
3. At the MOS prompt, type:

```
cd /tdos
tdos
```

TurboDOS signs on and shows its prompt "0C>": user 0, drive C. It logs you on as a privileged user.

### Drives

| Drive | Disk |
|---|---|
| C | "cpmc.dsk" in the folder tdos |
| D to J | "cpmd.dsk" to "cpmj.dsk" in the same folder, if you have them |
| M | RAM disk, 304 KB. It is empty after each start |

The letters and the disk images are those of the CP/M 3 for the Agon, so its images can be used here as drives D to J. An image must have its full 8 MB.

## Trying It

```
0C>DIR                   files, with sizes and free space
0C>DATE                  date and time
0C>SHOW DIR.COM          attributes of a file (G = global)
0C>TE HELLO.TXT          edit a text
0C>TYPE HELLO.TXT
0C>4:                    go to user area 4, the drivers
4C>DIR
```

The up arrow or CTRL-R brings back the last command, and the arrow keys edit it. CTRL-SHIFT-6 is the attention key: it stops a listing. After it, CTRL-C ends the program and CTRL-Q lets it continue. The commands of user 0 on the system disk work in every user area.

The Agon's clock has no battery: set it with DATE, or in MOS before you start TurboDOS.

The _TurboDOS 1.4 User's Guide_ describes all commands. FORMAT and BOOT need a disk driver that can format disks and write boot tracks, which the Agon drivers can't. MASTER, RECEIVE, SEND and the printing commands are of use only with a network or a printer.

## Copying Files to and from the SD Card

MOSXFER copies files between the TurboDOS drives and the SD card itself, where MOS and your PC keep theirs. Put a file on the card with your PC, and then:

```
0C>MOSXFER
mos> cd /docs
mos> dir
mos> get "my letter.txt" c:letter.txt
mos> put c:*.bas /docs
mos> quit
```

HELP lists the commands. Type ASCII first if you copy text: it adjusts the ends of the lines and of the file. MOSXFER asks before it replaces a file, and it never writes over the files that hold your drives, such as "cpmc.dsk".

A single copy also fits on the command line, with MOS: in front of the name on the card:

```
0C>MOSXFER MOS:/docs/letter.txt M:
0C>MOSXFER C:*.BAS MOS:/docs
```

MOSXFER needs MOS 2.2 or later.

## Rebuilding TurboDOS

Go to user area 4:

```
0C>4:
4C>DO REMAKE             link AGLOAD.COM and AGSGL.SYS again
4C>DO INSTALL C          put AGSGL.SYS into user 0 of drive C
```

**REMAKE** runs only GEN, for the loader, MOSXFER.COM and the system. Use it after you change a .GEN or .PAR file. AGSGL.GEN lists the modules of the system, and AGSGL.PAR sets its parameters, such as the prompt (CLPCHR) or which driver serves which drive (DSKAST).

**REBUILD** makes everything from source: it assembles all modules of the operating system in user area 3 and all drivers in user area 4, and then runs REMAKE. Use it after you change a .MAC file. If you changed one driver only, "M80 =AGCON" and "DO REMAKE" are enough.

**INSTALL** keeps the old system as AGSGLOLD.SYS. If the new one does not start, press RESET and type in MOS:

```
cd /tdos
tdos c:agsglold
```

INSTALL replaces the old copy each time, so install again only after the new system has started.

For example, to change the prompt from ">" to "}":

```
4C>TE AGSGL.PAR          change CLPCHR = 03E to CLPCHR = 07D
4C>DO REMAKE
4C>DO INSTALL C
```

Press RESET and start TurboDOS again.

**Two files are outside drive C**: "agload.com" and "tdos.bin". You need new ones only if you change the loader or TDOS.ASM. For the loader, type "MOSXFER AGLOAD.COM MOS:/tdos/agload.com" in user area 4, and keep a copy of the old one on your PC. TDOS.ASM needs the assembler ez80asm: "ez80asm TDOS.ASM tdos.bin".

Only DATE, DIR, CD, MKDIR, RMDIR and VER have source. DIR is written in C and comes from a compiler on Linux, so BUILDOS does not make it. The other commands are the programs of the original release.

## The Editor TE

TE is a small full-screen editor for ANSI terminals with 24 lines of 80 characters. ESC opens its menu, where S saves, X leaves TE and H lists the keys. The arrow keys, Home, End, Page Up and Page Down work.

- On the Agon's own keyboard use TE. TEDEL is for terminals whose Backspace key deletes the character on the right.
- TE has been tried with this system only through the emulator's plain text console, not on the Agon's screen and keyboard.
- TE takes texts of up to 1,500 lines of 79 characters. All .GEN, .PAR and .DO files fit, and most Agon drivers. Many operating system sources have longer lines, and TE refuses to open them: edit those on your PC.
- TE changes each tab to one space, and says so when it opens the file: press ESC. GEN and M80 accept that, but the columns no longer line up.
- When it saves, TE keeps the old text as TE.BKP.

TE is by Miguel Garcia (FloppySoftware) and is free software under the GNU General Public License: see COPYING.TXT and TE.TXT in the folder EDITOR. TE.COM and TEDEL.COM are the author's version 1.73 with the settings in TE.CF and TEDEL.CF.

## Adding a Network

The folder NETWORK, user area 5, has the drivers that connect the Agon to tdfsd, the TurboDOS file server for Linux, and three examples:

| System | Connection | Status |
|---|---|---|
| AGNET | 3.3 V USB serial cable on the UEXT connector | Tested on an AgonLight2 |
| AGETH | Ethernet, with an Olimex MOD-ENC28J60 module on UEXT | Tested on an AgonLight2 |
| AGMUL | The same as AGETH, with two user sessions on Alt-F1 and Alt-F2 | Tested in the emulator only |

After a REBUILD, "DO BUILDNET" in user area 5 makes all three. Copy the system to user 0:

```
4C>5:
5C>DO BUILDNET
5C>COPY AGETH.SYS 0C: ;N
```

Then start it in MOS with "tdos c:ageth".

**Don't start AGNET while the Ethernet module is plugged in, and don't use a cable with 5 V signals.** Both can damage the hardware. Read "Network over the serial line" and "Network over Ethernet" in Agon/README.md (see below) before you connect anything: they have the pins and the settings.

AGNET.PAR is set up for our own network, where the Agon reaches the server 0101 through another one, 0102. For a single tdfsd with the usual node 0101, change CKTAST to "(0100),CKTDRA", delete the FWDTBL line, and give O and P drives of 0101.

The _TDFSD File Server Guide_ describes the server.

## More Information

- Sources and newer versions: [github.com/TurboDOS/TurboDOS_Z80](https://github.com/TurboDOS/TurboDOS_Z80). The file Agon/README.md there describes the drivers, the memory map and the connections.
- Manuals: [github.com/TurboDOS/TurboDOS86](https://github.com/TurboDOS/TurboDOS86/tree/main/docs/manuals). The _TurboDOS 1.4 Z80 Implementor's Guide_ explains .GEN and .PAR files and drivers.

TurboDOS is a registered trademark of Software 2000, Inc. CP/M is a trademark of Digital Research. M80 is Microsoft's MACRO-80.

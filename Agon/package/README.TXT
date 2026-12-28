TurboDOS 1.44 for the AgonLight2, standalone, single user
=========================================================

START
  Copy the folder sdcard/tdos to the SD card of the Agon, and type at the
  MOS prompt:

    cd /tdos
    tdos

  RESET goes back to MOS.

FILES ON THE SD CARD
  MOSXFER copies between the TurboDOS drives and the card, where MOS and
  your PC keep their files. Type MOSXFER, then HELP.

WHAT IS WHERE (folder of the zip file = user area on drive C)
  RUN      0   system, all commands, editor TE
  OS       3   source of TurboDOS
  AGON     4   drivers, .GEN and .PAR files, DO files
  NETWORK  5   network drivers and example systems, not needed here
  EDITOR   6   source and license of TE (GNU GPL)
  Drive C is the file sdcard/tdos/cpmc.dsk.

REBUILD, in TurboDOS
  4:
  DO REMAKE       link again, after a change to a .GEN or .PAR file
  DO REBUILD      assemble everything, then link
  DO INSTALL C    put the system into user 0 of drive C; the old one
                  stays as AGSGLOLD.SYS

AgonLight2-Quick-Start (PDF, Word or Markdown) has the details.
Sources: github.com/TurboDOS/TurboDOS_Z80

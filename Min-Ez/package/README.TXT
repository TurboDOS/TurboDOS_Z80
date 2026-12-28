TurboDOS 1.45 for the Min-eZ, standalone, single user
=====================================================

START
  Write turbodos-minez-sd.img to a microSD card. THIS ERASES THE CARD.
  Put it into the Min-eZ, press RESET, and type in CP/M:

    C:
    TDLOAD C:TDSGL

  RESET goes back to CP/M.

WHAT IS WHERE (folder of the zip file = user area on the card)
  RUN      0   loader, system, all commands, editor TE
  OS       3   source of TurboDOS
  MINEZ    4   drivers, .GEN and .PAR files, DO files
  NETWORK  5   network drivers and example systems, not needed here
  EDITOR   6   source and license of TE (GNU GPL)

REBUILD, in TurboDOS
  4:
  DO REMAKE       link again, after a change to a .GEN or .PAR file
  DO REBUILD      assemble everything, then link
  DO INSTALL C    put the result into user 0 of drive C; the old
                  system stays as TDSGLOLD.SYS, its loader as TDLDOLD.COM

Min-eZ-Quick-Start (PDF, Word or Markdown) has the details.
Sources: github.com/TurboDOS/TurboDOS_Z80

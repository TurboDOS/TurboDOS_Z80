# Test of FATMGR, Z80 against 8086

FATMGR exists twice: `FATMGR.MAC` here, and `pcsmp/FATMGR.A` in TurboDOS86. The
test runs the same file operations on both, in processor simulators on Linux, and
compares every result, FCB and record, and at the end the disks, byte for byte.

```sh
pip install unicorn z80          # and dosfstools, for fsck.fat and mkfs.fat
TURBODOS86=... TOOLS=... TOOLSZ80=... EMU=... TZ80=... tests/fat/build.sh DIR
python3 tests/fat/fatdiff.py DIR -s 1        # one seed, all disk layouts
python3 tests/fat/test_z80.py DIR
python3 tests/fat/test_long.py DIR
```

| File | Is |
|---|---|
| `build.sh` | assembles both versions with their stand-ins for the rest of TurboDOS (see its head for the variables) |
| `HARN.A`, `HARN.MAC` | the stand-ins: process descriptor, disk calls, clock |
| `machines.py` | the two simulated machines, with the same calls for the test |
| `fatdiff.py` | random operations on six disk layouts. A seventh, `max` (2 GB, takes much memory), only if it is named. The disks of even seeds are also checked with `fsck.fat`; odd seeds include calls and names that are wrong |
| `test_z80.py` | what only the Z80 version does: sessions, a change of disk, a drive that is not ready, bad sectors |
| `test_long.py` | files with long names of Windows, on both versions: DELETE, RENAME, moves and RMDIR must take the entries with the long name along |

A seed takes seconds. After a change to either version, run seeds 1 to 10, and
some with `-f 12`, which has more files open than the table has room for.

Known and the same in both: T-functions 46 and 47 set the length of a file without
freeing or adding clusters, which `fsck.fat` reports.

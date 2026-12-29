#!/bin/bash
# Build both FATMGRs with their test programs: ht86.cmd and htz80.com.
#
#   tests/fat/build.sh OUTDIR
#
# TURBODOS86  checkout of TurboDOS/TurboDOS86 (pcsmp/FATMGR.A)
# TOOLS       folder with TASM.CMD and TLINK.CMD
# TOOLSZ80    folder with M80.COM and GEN.COM
# EMU         the emu2 emulator (TurboDOS/emu2-cpm86-TurboDOS)
# TZ80        TZ80.CMD, the Z80 emulator of 8086 TurboDOS
set -eu
here=$(cd "$(dirname "$0")" && pwd)
[ $# = 1 ] || { sed -n '2,10p' "$0" >&2; exit 2; }
mkdir -p "$1"; out=$(cd "$1" && pwd)
TURBODOS86=${TURBODOS86:-$HOME/src/TurboDOS86}
TOOLS=${TOOLS:-$HOME/src/turbodos86}
TOOLSZ80=${TOOLSZ80:-$HOME/src/turbodos_z80}
EMU=${EMU:-$HOME/src/emu2-cpm86/emu2}
TZ80=${TZ80:-$HOME/src/turbodos86/TZ80.CMD}
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
cd "$work"
run() { EMU2_CPM_LIST=- timeout 100 script -qec "$EMU $*" /dev/null < /dev/null 2>&1 | tr -d '\r'; }
cp "$TOOLS"/{TASM,TLINK}.CMD "$TOOLSZ80"/{M80,GEN}.COM .
cp "$TZ80" TZ80.CMD
sed 's/\r*$/\r/' "$here/HARN.A" > HARN.A
sed 's/\r*$/\r/' "$TURBODOS86/pcsmp/FATMGR.A" > FATMGR.A
for m in HARN FATMGR; do
    run TASM.CMD $m.A > log
    grep -aq 'No errors' log || { cat log; echo "$m.A does not assemble"; exit 1; }
    mv "${m,,}.o" $m.O
done
printf 'HARN,FATMGR\r\n' > HT86.GEN
run TLINK.CMD HT86.CMD > log
[ -s ht86.cmd ] && ! grep -aqi undefined log || { cat log; exit 1; }
sed 's/\r*$/\r/' "$here/HARN.MAC" > HARN.MAC
for m in FATMGR COMSUB; do sed 's/\r*$/\r/' "$here/../../$m.MAC" > $m.MAC; done
for m in HARN FATMGR COMSUB; do
    run TZ80.CMD M80 "=$m" > log
    grep -aq '^No  Fatal error' log || { cat log; echo "$m.MAC does not assemble"; exit 1; }
    mv "${m,,}.rel" $m.REL
done
printf 'HARN\r\nFATMGR\r\nCOMSUB\r\n' > HTZ80.GEN
run TZ80.CMD GEN 'HTZ80.COM \;M\;X' > "$out/htz80.log"
[ -s htz80.com ] || { cat "$out/htz80.log"; exit 1; }
cp ht86.cmd htz80.com "$out/"

#!/bin/bash
# Build the commands in this directory with M80 and GEN.
#
#   cmds/build.sh OUTDIR
#
# TOOLSZ80  folder with M80.COM and GEN.COM
# EMU       the emu2 emulator (TurboDOS/emu2-cpm86-TurboDOS)
# TZ80      TZ80.CMD, the Z80 emulator of 8086 TurboDOS
set -eu
src=$(cd "$(dirname "$0")" && pwd)
TOOLSZ80=${TOOLSZ80:-$HOME/src/turbodos_z80}
EMU=${EMU:-$HOME/src/emu2-cpm86/emu2}
TZ80=${TZ80:-$HOME/src/turbodos86/TZ80.CMD}
[ $# = 1 ] || { sed -n '2,/^set/p' "$0" | sed '$d'; exit 2; }
mkdir -p "$1"
out=$(cd "$1" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
# M80 and GEN want CR LF line ends
for f in "$src"/*.MAC "$src"/*.GEN; do sed 's/\r*$/\r/' "$f" > "$(basename "$f")"; done
cp "$TOOLSZ80/M80.COM" "$TOOLSZ80/GEN.COM" .
cp "$TZ80" TZ80.CMD
run() { EMU2_CPM_LIST=- timeout 60 script -qec "$EMU TZ80.CMD $*" /dev/null < /dev/null 2>&1 | tr -d '\r'; }
for g in *.GEN; do
    n=${g%.GEN}
    run M80 "=$n/Z" > log
    grep -aq '^No  Fatal error' log || { cat log; echo "$n.MAC does not assemble"; exit 1; }
    run GEN "$n.COM" > log
    # emu2 creates files with lower-case names
    c=$(ls | grep -i "^$n\.com$") || { cat log; echo "$n.COM does not link"; exit 1; }
    cp "$c" "$out/$n.COM"
    echo "$out/$n.COM"
done

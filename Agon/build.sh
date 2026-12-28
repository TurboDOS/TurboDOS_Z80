#!/bin/bash
# Build TurboDOS for the AgonLight2.
#
#   Agon/build.sh DIST OUTDIR
#
# DIST      output of build/build-dist.sh (TurboDOS modules and packages)
# OUTDIR    gets tdos.bin, enctest.bin, agload.com, agsgl.sys, agnet.sys,
#           ageth.sys, agatt.sys, agmul.sys, agall.sys, agbig.sys, mosxfer.com, burn.com
#           and tstses.com (for the test) and the listings
# TOOLSZ80  folder with M80.COM and GEN.COM
# EMU       the emu2 emulator (TurboDOS/emu2-cpm86-TurboDOS)
# TZ80      TZ80.CMD, the Z80 emulator of 8086 TurboDOS
# EZ80ASM   the ez80asm assembler (AgonPlatform/agon-ez80asm)
#
# Exits with 1 if a module does not assemble or a system does not link.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
[ $# = 2 ] || { sed -n '2,13p' "$0" >&2; exit 2; }
dist=$(cd "$1" && pwd)
mkdir -p "$2"; out=$(cd "$2" && pwd)
EMU=${EMU:-$HOME/src/emu2-cpm86/emu2}
TZ80=${TZ80:-$HOME/src/turbodos86/TZ80.CMD}
TOOLSZ80=${TOOLSZ80:-$HOME/src/turbodos_z80}
EZ80ASM=${EZ80ASM:-ez80asm}
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
cp "$dist"/*.[Rr][Ee][Ll] "$TOOLSZ80/M80.COM" "$TOOLSZ80/GEN.COM" "$work/"
cp "$TZ80" "$work/TZ80.CMD"
cp "$here"/*.MAC "$here"/*.INC "$here"/*.GEN "$here"/*.PAR "$work/"
shared="EZBKMGR EZSES"      # these come from the Min-eZ
for m in $shared; do cp "$here/../Min-Ez/$m.MAC" "$work/"; done
cp "$here"/../Min-Ez/sim/TSTSES.* "$work/"      # for the test
cd "$work"
tz() { timeout 60 script -qec "$EMU TZ80.CMD $*" /dev/null < /dev/null 2>&1 | tr -d '\r'; }
for m in $(cd "$here"; ls *.MAC | sed 's/\.MAC$//') $shared TSTSES; do
    tz "M80 =$m" > "$out/$m.log"
    grep -aq '^No  Fatal error' "$out/$m.log" || { echo "$m: does not assemble"; cat "$out/$m.log"; exit 1; }
    [ ! -f "${m,,}.rel" ] || mv "${m,,}.rel" "$m.REL"
done
gen() {     # system, options
    local f=${1,,}
    rm -f "$f"
    tz "GEN $1 \\;M\\;X$2" > "$out/${f%.*}.log"
    [ -s "$f" ] || { echo "$1: does not link"; tail -20 "$out/${f%.*}.log"; exit 1; }
    cp "$f" "$out/"
}
gen AGSGL.SYS '\;KE000\;UF8D0'
gen AGNET.SYS '\;KE000\;UF8D0'
gen AGETH.SYS '\;KE000\;UF8D0'
# AGATT is AGETH with the remote console ATTACH: the console can be used from
# the network, without a password.
{ grep -v 'END OF GEN' AGETH.GEN; printf 'ATTACH\r\n'; } > AGATT.GEN
{ grep -v 'END OF PAR' AGETH.PAR; printf 'CONAST = 0,(ATTACH)\r\nATTYLD = 0FF\r\n'; } > AGATT.PAR
gen AGATT.SYS '\;KE000\;UF8D0'
# Two sessions: the common segment begins at E000h, so that programs, which end
# below it, don't use the common memory that both banks share.
gen AGMUL.SYS '\;KE000\;UE41B'
# AGALL is AGMUL with ATTACH on session 2. AGTSL gives the others their turn, so
# ATTYLD stays 0.
{ grep -v 'END OF GEN' AGMUL.GEN; printf 'ATTACH\r\n'; } > AGALL.GEN
{ grep -v 'END OF PAR' AGMUL.PAR; printf 'CONAST+3 = 1,(ATTACH)\r\n'; } > AGALL.PAR
gen AGALL.SYS '\;KE000\;UE41B'
# AGBIG has the bank manager of the Min-eZ's TDMUL: nothing is common to the
# banks, so no ;K and no ;U.
gen AGBIG.SYS ''
gen AGLOAD.COM ''
gen TSTSES.COM ''
gen MOSXFER.COM ''
for f in TDOS ENCTEST; do
    "$EZ80ASM" "$here/$f.ASM" "$out/${f,,}.bin" > "$out/${f,,}.log" || { cat "$out/${f,,}.log"; exit 1; }
done
"$EZ80ASM" "$here/test/BURN.ASM" "$out/burn.com" > "$out/burn.log" || { cat "$out/burn.log"; exit 1; }
ls -l "$out"/*.bin "$out"/*.com "$out"/*.sys

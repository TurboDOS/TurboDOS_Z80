#!/bin/bash
# Assemble the TurboDOS Z80 distribution from the sources: every module
# (.REL), the seven standard packages and the .PKG lists.
#
#   build/build-dist.sh OUTDIR
#
# OUTDIR can be used wherever the Z80 distribution is asked for: GEN and the
# drivers of TurboDOS/RomWBW find their packages and modules there. It needs
# no .REL file from 1986, only the tools:
#
# TOOLSZ80  folder with M80.COM and PACKAGE.COM
# EMU       the emu2 emulator (TurboDOS/emu2-cpm86-TurboDOS)
# TZ80      TZ80.CMD, the Z80 emulator of 8086 TurboDOS
#
# M80 and PACKAGE want CR LF line ends; the copies in OUTDIR get them.
set -eu
src=$(cd "$(dirname "$0")/.." && pwd)
TOOLSZ80=${TOOLSZ80:-$HOME/src/turbodos_z80}
export EMU=${EMU:-$HOME/src/emu2-cpm86/emu2}
TZ80=${TZ80:-$HOME/src/turbodos86/TZ80.CMD}
[ $# = 1 ] || { sed -n '2,/^set/p' "$0" | sed '$d'; exit 2; }
# VER takes the release from T-function 12, so it must be that of the sign-on line
signon=$(sed -n "s/.*'TurboDOS \([0-9]\)\.\([0-9][0-9]\), .*/0\1\2/p" "$src/LCLUSR.MAC")
number=$(sed -n 's/^\tLD\t(IX+50),\([0-9]*\)H.*/\1/p' "$src/NONFIL.MAC" | tail -1)$(
    sed -n 's/^\tLD\t(IX+49),\([0-9]*\)H.*release.*/\1/p' "$src/NONFIL.MAC")
[ -n "$signon" ] && [ "$signon" = "$number" ] ||
    { echo "LCLUSR.MAC says release '$signon', NONFIL.MAC '$number'" >&2; exit 1; }
mkdir -p "$1"
out=$(cd "$1" && pwd)
[ -z "$(ls -A "$out")" ] || { echo "$out is not empty" >&2; exit 2; }

for f in "$src"/*.MAC "$src"/pkg/*.PKG; do sed 's/\r*$/\r/' "$f" > "$out/$(basename "$f")"; done
cp "$TOOLSZ80/M80.COM" "$TOOLSZ80/PACKAGE.COM" "$out/"
cp "$TZ80" "$out/TZ80.CMD"
cd "$out"

run() { EMU2_CPM_LIST=- timeout 120 script -qec "$EMU TZ80.CMD $*" /dev/null < /dev/null 2>&1 | tr -d '\r'; }
# emu2 creates files with lower-case names
upper() { [ -f "$1.REL" ] || mv "$(echo "$1" | tr A-Z a-z).rel" "$1.REL"; }
asm() {
    run M80 "=$1/Z" > "$1.log"
    if ! grep -aq '^No  Fatal error' "$1.log" || grep -aqi 'no end statement' "$1.log"; then
        echo "$1.MAC does not assemble:"; grep -aiE 'error|statement|^[A-Z] ' "$1.log"
        return 1
    fi
    upper "$1" && rm "$1.MAC" "$1.log"
}
export -f run upper asm
modules=$(cd "$src" && ls *.MAC | sed 's/\.MAC$//')
packages=$(cd "$src/pkg" && ls *.PKG | sed 's/\.PKG$//')
printf '%s\n' $modules | xargs -P "$(nproc)" -I{} bash -c 'asm {}'

for p in $packages; do
    run PACKAGE "$p" > "$p.log"
    upper "$p" 2>/dev/null || { cat "$p.log"; exit 1; }
    # PACKAGE only warns when a module is missing
    want=$(sed 's/;.*//' "$src/pkg/$p.PKG" | tr ',' '\n' | grep -c .)
    got=$(python3 "$src/build/relcmp.py" list "$p.REL" | wc -l)
    [ "$want" = "$got" ] || { cat "$p.log"; echo "$p: $got of $want modules"; exit 1; }
    rm "$p.log"
done
echo "$(echo $modules | wc -w) modules and $(echo $packages | wc -w) packages in $out"

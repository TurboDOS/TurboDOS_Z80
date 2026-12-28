#!/bin/bash
# Assemble every module with M80 and compare it with the shipped 1.43 object.
#
#   build/verify.sh [OUTDIR]        (default: a temporary directory)
#
# Z80DIR  folder with M80.COM and the shipped .REL files
# EMU     the emu2 emulator (TurboDOS/emu2-cpm86-TurboDOS)
# TZ80    TZ80.CMD, the Z80 emulator of 8086 TurboDOS
#
# M80 wants CR LF line ends, so the sources are converted in the copy.
# Prints one line per module, and the differences of the modules that changed
# since 1.43 on purpose (build/changed-1.44.txt). Exits with 1 if a module fails
# or if another one differs.
set -eu
src=$(cd "$(dirname "$0")/.." && pwd)
Z80DIR=${Z80DIR:-$HOME/src/turbodos_z80}
export EMU=${EMU:-$HOME/src/emu2-cpm86/emu2}
TZ80=${TZ80:-$HOME/src/turbodos86/TZ80.CMD}
out=${1:-$(mktemp -d)}
mkdir -p "$out"
[ -z "$(ls -A "$out")" ] || { echo "$out is not empty" >&2; exit 2; }
for f in "$src"/*.MAC; do sed 's/\r*$/\r/' "$f" > "$out/$(basename "$f")"; done
cp "$Z80DIR/M80.COM" "$out/"
cp "$TZ80" "$out/TZ80.CMD"

asm() {
    EMU2_CPM_LIST=- timeout 60 script -qec "$EMU TZ80.CMD M80 =$1/Z" /dev/null \
        < /dev/null 2>&1 | tr -d '\r' > "$1.LOG"
    if ! grep -aq '^No  Fatal error' "$1.LOG" || grep -aqi 'no end statement' "$1.LOG"; then
        echo "$1: does not assemble"; grep -aiE 'error|statement|^[A-Z] ' "$1.LOG"; return 1
    fi
}
export -f asm
cd "$out"
rc=0
ls *.MAC | sed 's/\.MAC$//' | xargs -P "$(nproc)" -I{} bash -c 'asm {}' || rc=1
python3 "$src/build/relcmp.py" cmp "$out" "$Z80DIR"/*.REL || rc=1
echo "objects and logs: $out"
exit $rc

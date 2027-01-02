#!/bin/bash
# Build the commands in this directory: DIR and MOUNT from C with SDCC, the
# others with M80 and GEN.
#
#   cmds/build.sh OUTDIR
#   cmds/build.sh --c OUTDIR     only DIR and MOUNT
#
# SDCC      the compiler (default: sdcc), 4.2 or later: apt install sdcc. Without
#           it DIR.COM is the older one, DIR.MAC, and there is no MOUNT.COM
# TOOLSZ80  folder with M80.COM and GEN.COM
# EMU       the emu2 emulator (TurboDOS/emu2-cpm86-TurboDOS)
# TZ80      TZ80.CMD, the Z80 emulator of 8086 TurboDOS
set -eu
src=$(cd "$(dirname "$0")" && pwd)
TOOLSZ80=${TOOLSZ80:-$HOME/src/turbodos_z80}
EMU=${EMU:-$HOME/src/emu2-cpm86/emu2}
TZ80=${TZ80:-$HOME/src/turbodos86/TZ80.CMD}
SDCC=${SDCC:-sdcc}
only=
[ "${1:-}" != --c ] || { only=1; shift; }
[ $# = 1 ] || { sed -n '2,/^set/p' "$0" | sed '$d'; exit 2; }
mkdir -p "$1"
out=$(cd "$1" && pwd)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cd "$work"
skip=
if command -v "$SDCC" > /dev/null; then
    bin=$(dirname "$(command -v "$SDCC")")
    "$bin/sdasz80" -o crt.rel "$src/crt.s"
    for c in dir mount; do
        # 85: a parameter that is not used in C, but by the function in crt.s
        # --reserve-regs-iy: with IY, SDCC 4.5.0 makes wrong code (sizes in DIR)
        "$SDCC" -mz80 --reserve-regs-iy --std-sdcc11 --opt-code-size --max-allocs-per-node 50000 --disable-warning 85 --Werror \
            -I"$src" -c "$src/$c.c" -o $c.rel
        "$SDCC" -mz80 --no-std-crt0 --code-loc 0x100 --data-loc 0 crt.rel $c.rel -o $c.ihx
        python3 -I - $c.ihx "$out/${c^^}.COM" <<'PY'
import sys
image = bytearray()
for line in open(sys.argv[1]):
    d = bytes.fromhex(line[1:])
    at = int.from_bytes(d[1:3], 'big') - 0x100
    if d[3] == 0:
        image[len(image):] = bytes(max(0, at + d[0] - len(image)))
        image[at:at + d[0]] = d[4:-1]
open(sys.argv[2], 'wb').write(image)
PY
        echo "$out/${c^^}.COM"
    done
    skip=DIR
elif [ -n "$only" ]; then
    echo "no SDCC: apt install sdcc, or set SDCC" >&2
    exit 1
else
    echo "No SDCC: DIR.COM is the older one, without MOUNT.COM" >&2
fi
[ -z "$only" ] || exit 0
# M80 and GEN want CR LF line ends
for f in "$src"/*.MAC "$src"/*.GEN; do sed 's/\r*$/\r/' "$f" > "$(basename "$f")"; done
cp "$TOOLSZ80/M80.COM" "$TOOLSZ80/GEN.COM" .
cp "$TZ80" TZ80.CMD
run() { EMU2_CPM_LIST=- timeout 60 script -qec "$EMU TZ80.CMD $*" /dev/null < /dev/null 2>&1 | tr -d '\r'; }
for g in *.GEN; do
    n=${g%.GEN}
    [ "$n" != "$skip" ] || continue
    run M80 "=$n/Z" > log
    grep -aq '^No  Fatal error' log || { cat log; echo "$n.MAC does not assemble"; exit 1; }
    run GEN "$n.COM" > log
    # emu2 creates files with lower-case names
    c=$(ls | grep -i "^$n\.com$") || { cat log; echo "$n.COM does not link"; exit 1; }
    cp "$c" "$out/$n.COM"
    echo "$out/$n.COM"
done

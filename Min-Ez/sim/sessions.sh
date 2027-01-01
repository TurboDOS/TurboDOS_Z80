#!/bin/bash
# Build TDMUL, TDATT, TDSGL, TDBPI and TDLOAD, start them in the simulator of the whole board
# and test them (test_sessions.py).
#
#   Min-Ez/sim/sessions.sh DIST COMDIR [test]...
#
# DIST      output of build/build-dist.sh (TurboDOS modules and packages)
# COMDIR    folder with the TurboDOS commands: RUN of the package zip, with the commands of
#           cmds/build.sh of this version copied over it (the tests need VER, MOUNT and the new DIR)
# TOOLSZ80  folder with M80.COM and GEN.COM
# EMU       the emu2 emulator (TurboDOS/emu2-cpm86-TurboDOS)
# TZ80      TZ80.CMD, the Z80 emulator of 8086 TurboDOS
# TDFSD     checkout of TurboDOS/tdfsd, after make (without it: no network tests)
# OUT       folder for the systems (default: a temporary one)
#
# Needs Rust (cargo): board/ uses the eZ80 emulator of the crate ez80.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
[ $# -ge 2 ] || { sed -n '2,16p' "$0" >&2; exit 2; }
dist=$(cd "$1" && pwd); com=$(cd "$2" && pwd); shift 2
EMU=${EMU:-$HOME/src/emu2-cpm86/emu2}
TZ80=${TZ80:-$HOME/src/turbodos86/TZ80.CMD}
TOOLSZ80=${TOOLSZ80:-$HOME/src/turbodos_z80}
export CARGO_TARGET_DIR=${CARGO_TARGET_DIR:-${TMPDIR:-/tmp}/minez-board}
OUT=${OUT:-$(mktemp -d)}
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd)
work=$(mktemp -d); trap 'rm -rf "$work"' EXIT
cp "$dist"/*.[Rr][Ee][Ll] "$TOOLSZ80/M80.COM" "$TOOLSZ80/GEN.COM" "$work/"
cp "$TZ80" "$work/TZ80.CMD"
cp "$here"/../*.MAC "$here"/../*.INC "$here"/../*.GEN "$here"/../*.PAR "$here"/TST*.* "$work/"
cd "$work"
tz() { timeout 60 script -qec "$EMU TZ80.CMD $*" /dev/null < /dev/null 2>&1 | tr -d '\r'; }
for m in EZBKMGR EZBNK EZBNK2 EZSES EZTSL EZATT EZCONTBL EZNITSES EZNITATT EZNITNET EZNITSGL EZNITLDR EZRTC \
         EZCON EZCON2 EZCKTU1 EZMEMDSK EZDSKRAM EZDSKROM EZDSKSD TSTSES TSTDRV; do
    tz "M80 =$m" > "$OUT/$m.log"
    grep -aq '^No  Fatal error' "$OUT/$m.log" || { echo "$m: does not assemble"; cat "$OUT/$m.log"; exit 1; }
    [ ! -f "${m,,}.rel" ] || mv "${m,,}.rel" "$m.REL"
done
gen() {     # system, options
    tz "GEN $1 \\;M\\;X${2:-}" > "$OUT/$1.log"
    [ -s "${1,,}" ] || { echo "$1: does not link"; tail -20 "$OUT/$1.log"; exit 1; }
    cp "${1,,}" "$OUT/"
}
gen TDMUL.SYS
# TDLGN is TDMUL where nobody is logged on at the start, for the test of the drives of a session
cp TDMUL.GEN TDLGN.GEN; sed 's/^AUTUSR = 080/AUTUSR = 0FF/; s/^LDWARM = 0\b/LDWARM = 0FF/' TDMUL.PAR > TDLGN.PAR
gen TDLGN.SYS
gen TDATT.SYS
gen TDBPI.SYS '\;KE000\;UF8D0'
gen TDSGL.SYS '\;KE000\;UF8D0'
gen TDLOAD.COM
gen TSTSES.COM
gen TSTDRV.COM
cargo build --quiet --release --locked --manifest-path "$here/board/Cargo.toml"
cd "$here"
python3 test_sessions.py "$CARGO_TARGET_DIR/release/minez-board" "$OUT" "$com" "$@"
echo "systems: $OUT"

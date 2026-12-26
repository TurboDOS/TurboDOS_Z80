#!/bin/bash
# Assemble the Min-eZ disk and console drivers and the line editor FANLED, and
# test them in the simulator.
#
#   Min-Ez/sim/run.sh [OUTDIR]      (default: a temporary directory)
#
# TOOLSZ80  folder with M80.COM and L80.COM
# EMU       the emu2 emulator (TurboDOS/emu2-cpm86-TurboDOS)
# TZ80      TZ80.CMD, the Z80 emulator of 8086 TurboDOS
#
# GEN makes A, B, ... of the @ in the entry names and joins the ?INIT? segments
# of the modules; L80 does neither, so the copies here get their own names.
# Exits with 1 if a driver does not assemble or a test fails.
set -eu
here=$(cd "$(dirname "$0")" && pwd)
export EMU=${EMU:-$HOME/src/emu2-cpm86/emu2}
TZ80=${TZ80:-$HOME/src/turbodos86/TZ80.CMD}
TOOLSZ80=${TOOLSZ80:-$HOME/src/turbodos_z80}
out=${1:-$(mktemp -d)}
mkdir -p "$out"
[ -z "$(ls -A "$out")" ] || { echo "$out is not empty" >&2; exit 2; }
cp "$TOOLSZ80/M80.COM" "$TOOLSZ80/L80.COM" "$here"/../MINEZ.INC "$here"/*.py "$here"/*.MAC "$out/"
cp "$TZ80" "$out/TZ80.CMD"
driver() {   # module, letter, name of its init segment, sed commands
    sed -e "s/^\([A-Z]*\)@::/\1$2::/" -e "s#/?INIT?/#/$3/#" ${4:+-e "$4"} "$here/../$1.MAC" > "$out/$1.MAC"
}
driver EZMEMDSK '' IN1
driver EZDSKRAM A IN2
driver EZDSKROM B IN3
driver EZDSKSD C IN4
driver EZDSKSF D IN5 's/^POLL:/POLL::/'
driver EZCON A IN1 's/^\(CONISR\|RXHEAD\|RXTAIL\):/\1::/'
sed 's/\r*$/\r/' "$here/../../FANLED.MAC" > "$out/FANLED.MAC"
cd "$out"
tz() { timeout 60 script -qec "$EMU TZ80.CMD $*" /dev/null < /dev/null 2>&1 | tr -d '\r'; }
for m in HARNDSK EZMEMDSK EZDSKRAM EZDSKROM EZDSKSD EZDSKSF HARNCON EZCON HARNFAN FANLED; do
    tz "M80 =$m" > "$m.log"
    grep -aq '^No  Fatal error' "$m.log" || { echo "$m: does not assemble"; cat "$m.log"; exit 1; }
done
tz "L80 HARNDSK,/P:200,EZMEMDSK,EZDSKRAM,EZDSKROM,EZDSKSD,EZDSKSF,DISK/N/Y/E" > disk.log
tz "L80 HARNCON,/P:200,EZCON,CON/N/Y/E" > con.log
tz "L80 HARNFAN,/P:200,FANLED,FAN/N/Y/E" > fan.log
for f in disk con fan; do
    [ -s $f.com ] && ! grep -aqi undefined $f.log || { echo "$f does not link"; cat $f.log; exit 1; }
done
t() {
    local o
    if o=$(timeout 300 python3 "$@" 2>&1); then echo "$*: $(tail -1 <<< "$o")"
    else echo "$*: FAILED"; tail -8 <<< "$o"; return 1; fi
}
export -f t
rc=0
{
    for k in 1 2 4 5 8; do                      # RAM in 512 KB, flash chips
        for f in 0 1 2; do echo test_disks.py $k $f good; done
        echo test_disks.py $k 1 bad
        echo test_disks.py $k 1 none
    done
    echo test_disks.py 5 1 swap
    for s in 1 2; do echo test_flash.py $s; echo test_flash.py $s one; done
    echo test_sd.py 1; echo test_sd.py 2 sdsc; echo test_sd.py 3 v1 sdsc
    for s in 1 2 3; do echo test_console.py $s 8000; done
    for s in 1 2 3; do echo test_fanled.py $s 400; done
    echo test_fanled.py 4 200 nomem
} | xargs -P "$(nproc)" -L1 bash -c 't "$@"' t || rc=1
echo "files and logs: $out"
exit $rc

# TurboDOS 1.43 for Min-eZ V1.1M (eZ80F91)

Z80-mode TurboDOS 1.43 drivers, system generation files (`.GEN`), and parameter files (`.PAR`) for the **Min-eZ V1.1M** eZ80F91 AcclaimPlus! SBC (50 MHz).

## Hardware & Memory Map

- **CPU:** Zilog eZ80F91 @ 50 MHz running in Z80 mode (`MBASE = 20h` OS bank / `21h` TPA bank, `MADL = 1`)
- **External SRAM:** `20,0000h–3F,FFFFh` (2 MB zero-wait SRAM; bank `20h` holds OS, bank `21h` holds 56 KB User TPA in banked builds)
- **Internal GP SRAM:** `FF,E000h–FF,FFFFh` (8 KB common area `E000h–FFFFh` when `RAM_CTL = 80h`, `GPRM_EN = 1`, `ERAM_EN = 0`)
- **Parallel MRAM (`MDRIVE`):** `D0,0000h–EF,FFFFh` (2 MB non-volatile `CS2`, 2 wait states)
- **Console (`UART0`):** CP2105 Enhanced UART, 115,200 8N1 with hardware RTS/CTS
- **Network (`UART1`):** CP2105 Standard UART, 460,800 8N1 (`CKTBRG = 7`, 446,429 bps actual) bridged to Linux `tdfsd`
- **Clock:** Timer 1 at 60 Hz (`MADL = 1` IVT + `RETI.L`) and battery-backed RTC (BCD mode)

Internal flash (`00,0000h–00,7FFFh` containing `eZ_RESET` and embedded CP/M 2.2) is left untouched; TurboDOS is RAM-loaded from CP/M via a transient `TDLOAD.COM` stub.

### Board BIOS version

The BIOS places the external SRAM at cold boot, so the drivers must match it. They are set for `EXT_RAM# = 20h`, which the BIOS uses since its V0.4 beta (beta numbers count down) and in V1.0 and later, for example V1.4. The betas V0.9 to V0.5 use `04h`: for those, set `EXT_RAM` in `MINEZ.INC` and `EXTRAM` in `CKTEMAC.MAC` to `04H` and assemble again. The version is in the CP/M sign-on line. A system built for the wrong bank does not start.

## Files

| File | Description |
|---|---|
| `MINEZ.INC` | eZ80F91 I/O equates, `MDRIVE` geometry, mixed-mode Z80/ADL macros (`JP_LIL`, `JP_SIS`, `CALL_IL`, `IN0`, `OUT0`) |
| `CONEZ.MAC` | `UART0` console driver (`115200` 8N1, RTS/CTS, interrupt-driven input with a 256-byte buffer) |
| `RTCEZ.MAC` | `STMIX` (`MADL=1`) 512-byte-aligned IVT, 60 Hz Timer 1 ISR, and BCD RTC cold-start seeding (avoids UP0139 binary-mode errata) |
| `DSKMRM.MAC` | `MDRIVE` (`A:`) 2 MB parallel MRAM disk driver using ADL `LDIR.LIL` (CP/M 2.2-compatible 2 KB blocks) |
| `DSKAUX.MAC` | The other CP/M disks: RAM disk (`K:`), ROM disk (`L:`, read-only) and serial flash (`P:`, and `O:` with a second chip) |
| `DSKSD.MAC` | microSD card: the CP/M partition of the BIOS (`M:`) and RomWBW `hd1k` slices (`H:`, `I:`, `J:`, `N:`) |
| `NITMEZ.MAC` | Hardware init (`HDWNIT`) for `STDSINGL` (`USE_NET = 0`) |
| `NITNET.MAC` | Hardware init (`HDWNIT`) for non-banked `STDMASTR` (`CKTINA##` enabled) |
| `NITBNK.MAC` | Hardware init (`HDWNIT`) for banked `STDMASTR` (calls `BNKINA##` before `RTCNIT##`) |
| `BNKEZ.MAC` | eZ80F91 bank-select driver (`SELBNK` / `BNKINA`): switches `MBASE` (`20h`/`21h`) + `RAM_ADDR_U` in ADL mode with 8 KB GP SRAM common (`E000h–FFFFh`, `RAM_CTL = 80h`) |
| `CKTU1.MAC` | `UART1` circuit driver for `tdfsd` (460,800 bps default `CKTBRG = 7`, `RXSPIN = 35`; `BRG115 = 27` for 115,200) |
| `CKTEMAC.MAC` | eZ80F91 EMAC + `KSZ8081MNX` ARP/IPv4/UDP circuit driver (for boards with working Ethernet) |
| `CONTEL.MAC` | TCP/Telnet console driver for use with `CKTEMAC` |
| `MINEZSGL.GEN` / `.PAR` | Standalone `STDSINGL` + `MDRIVE` (`A:`) configuration |
| `MINEZNET.GEN` / `.PAR` | Non-banked `STDMASTR` + `MDRIVE` (`A:`) + `tdfsd` (`B:..E:` via `CKTU1`) configuration |
| `MINEZBNK.GEN` / `.PAR` | Banked `STDMASTR` + `BNKMGR` + `BNKREQ` (~56 KB User TPA in Bank 1) |

## Building

Assemble the drivers with `M80` and link with `GEN` (using the TurboDOS Z80 distribution `.REL` modules):

```text
M80 =NITNET
M80 =RTCEZ
M80 =CONEZ
M80 =DSKMRM
M80 =DSKAUX
M80 =DSKSD
M80 =CKTU1
GEN MINEZNET.SYS ;UF8D0
```

For standalone `STDSINGL` (`A:` MRAM only), assemble `NITMEZ` instead of `NITNET` and run `GEN MINEZSGL.SYS ;UF8D0`.

For the banked 56 KB TPA build (`MINEZBNK.SYS`), assemble `NITBNK` and `BNKEZ` as well, and link with `;KE000;UF8D0` (`BNKMGR` provides `LCLLOD`, so omit `FASLOD`, and use `BNKREQ` instead of `NETLOD`):

```text
M80 =NITBNK
M80 =RTCEZ
M80 =CONEZ
M80 =DSKMRM
M80 =DSKAUX
M80 =DSKSD
M80 =CKTU1
M80 =BNKEZ
GEN MINEZBNK.SYS ;KE000;UF8D0
```

> **Note (`RAM_CTL = 80h`):** `BNKEZ` sets `RAM_CTL = 80h` (`GPRM_EN` only, `ERAM_EN = 0`) when aligning `RAM_ADDR_U` with `MBASE`. Setting `ERAM_EN` (`40h`) would map the 8 KB EMAC SRAM over `C000h–DFFFh` in the active bank, hiding OS code/data.

## Booting from CP/M 2.2

CP/M 2.2 leaves the 8 KB internal GP SRAM mapped at `20,E000h–20,FFFFh`. Before copying the high image (`E000h–F8D0h`) into place, the loader stub must disable interrupts (`DI`) and remap GP SRAM to `FF,E000h–FF,FFFFh` (`RAM_ADDR_U = 0FFh`, `RAM_CTL = 40h`, `GPRM_EN = 0`) so `E000h–FFFFh` maps to external SRAM bank `20h` across `LDDR`, then jump to the TurboDOS entry point (`F8D0h` / `F8D1h`).

## The board's other CP/M disks

`DSKAUX` gives TurboDOS the disks that BIOS V1.4 offers under CP/M, with the same layout, so both systems use the same files:

| TurboDOS | CP/M | Disk |
| :--- | :--- | :--- |
| `K:` | `A:` | RAM disk, 1952 KB with one serial flash chip, 1944 KB with two. In the banked system it is 1888 KB, separate from CP/M's, and starts empty each time |
| `L:` | `B:` | ROM disk, 224 KB of the internal flash. Read-only: writing a file gives a disk error |
| `P:` | `P:` | Serial flash, first 8 MB |
| `O:` | `O:` | Serial flash, second 8 MB; only with two chips |

- The driver reads the ID of the serial flash chips at start. With two chips, each disk is spread over both. If only the first chip answers, `P:` is on that chip alone and `O:` is not ready. The BIOS does the same, and the two layouts differ, so a disk formatted with two chips must be formatted again to use it with one.
- A disk whose directory does not look like a CP/M directory is not ready. Format it with `@FMT` under CP/M, then start TurboDOS again.
- Serial flash writes collect in RAM and reach the chips about half a second after the last write. Wait a moment before pressing RESET.
- `K:` is found where BIOS V1.4 puts its RAM disk. For another BIOS version, set `RAMBAS` and `RAMBLK` in the `.PAR` file.

### microSD card

| TurboDOS | CP/M | Disk |
| :--- | :--- | :--- |
| `M:` | `C:` | 8 MB partition of type `52h`, the one that `@FMT` makes |
| `H:`, `I:`, `J:`, `N:` | - | Slices 0 to 3 (8 MB each) of a partition of type `2Eh`, the `hd1k` layout of RomWBW |

- Both partitions must be primary ones in the card's master boot record. Each system looks only for its own type, so one card can serve CP/M, TurboDOS and RomWBW, next to a FAT32 partition.
- Drive letters differ from CP/M's: `M:` is the card here and the MRAM in CP/M (`A:` in TurboDOS).
- A drive without a card, without its partition or with an empty or unknown directory area gives "Not ready". Run `CHANGE` before removing a card.
- The disk buffers must be at least 512 bytes, the sector size of the card (`BUFSIZ = 2` in the `.PAR` files).
- **Not tested on a real card yet**, only in a simulation of the SPI port with SDHC, SDSC and version 1 cards.

## Connecting to `tdfsd` over `UART1`

Run `tdfsd` listening on a TCP port (e.g. `listen = 127.0.0.1:7010`) and bridge `UART1` (`COM1` at `460800` 8N1) to that TCP socket. `MINEZNET.PAR` maps:

- `A:` (`00`) → local 2 MB `MDRIVE` MRAM
- `B:`–`E:` (`80`–`83`) → `tdfsd` drives `A:`–`D:` on node `0101h`

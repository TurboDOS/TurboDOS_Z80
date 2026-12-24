# TurboDOS 1.43 for Min-eZ V1.1M (eZ80F91)

Z80-mode TurboDOS 1.43 drivers, system generation files (`.GEN`), and parameter files (`.PAR`) for the **Min-eZ V1.1M** eZ80F91 AcclaimPlus! SBC (50 MHz).

## Hardware & Memory Map

- **CPU:** Zilog eZ80F91 @ 50 MHz running in Z80 mode (`MBASE = 04h`, `MADL = 1`)
- **External SRAM:** `04,0000h–23,FFFFh` (2 MB zero-wait SRAM; bank `04h` holds 64 KB Z80 RAM)
- **Internal GP SRAM:** `FF,E000h–FF,FFFFh` (8 KB common area)
- **Parallel MRAM (`MDRIVE`):** `D0,0000h–EF,FFFFh` (2 MB non-volatile `CS2`, 2 wait states)
- **Console (`UART0`):** CP2105 Enhanced UART, 115,200 8N1 with hardware RTS/CTS
- **Network (`UART1`):** CP2105 Standard UART, 460,800 8N1 (`CKTBRG = 7`, 446,429 bps actual) bridged to Linux `tdfsd`
- **Clock:** Timer 1 at 60 Hz (`MADL = 1` IVT + `RETI.L`) and battery-backed RTC (BCD mode)

Internal flash (`00,0000h–00,7FFFh` containing `eZ_RESET` and embedded CP/M 2.2) is left untouched; TurboDOS is RAM-loaded from CP/M via a transient `TDLOAD.COM` stub.

## Files

| File | Description |
|---|---|
| `MINEZ.INC` | eZ80F91 I/O equates, `MDRIVE` geometry, mixed-mode Z80/ADL macros (`JP_LIL`, `JP_SIS`, `CALL_IL`, `IN0`, `OUT0`) |
| `CONEZ.MAC` | Polled `UART0` console driver (`115200` 8N1, RTS/CTS, 1-byte look-ahead cache for `E=0`) |
| `RTCEZ.MAC` | `STMIX` (`MADL=1`) 512-byte-aligned IVT, 60 Hz Timer 1 ISR, and BCD RTC cold-start seeding (avoids UP0139 binary-mode errata) |
| `DSKMRM.MAC` | `MDRIVE` (`A:`) 2 MB parallel MRAM disk driver using ADL `LDIR.LIL` (CP/M 2.2-compatible 2 KB blocks) |
| `NITMEZ.MAC` | Hardware init (`HDWNIT`) for `STDSINGL` (`USE_NET = 0`) |
| `NITNET.MAC` | Hardware init (`HDWNIT`) for `STDMASTR` (`CKTINA##` enabled) |
| `CKTU1.MAC` | `UART1` circuit driver for `tdfsd` (460,800 bps default `CKTBRG = 7`, `RXSPIN = 35`; `BRG115 = 27` for 115,200) |
| `CKTEMAC.MAC` | eZ80F91 EMAC + `KSZ8081MNX` ARP/IPv4/UDP circuit driver (for boards with working Ethernet) |
| `CONTEL.MAC` | TCP/Telnet console driver for use with `CKTEMAC` |
| `MINEZSGL.GEN` / `.PAR` | Standalone `STDSINGL` + `MDRIVE` (`A:`) configuration |
| `MINEZNET.GEN` / `.PAR` | Networked `STDMASTR` + `MDRIVE` (`A:`) + `tdfsd` (`B:..E:` via `CKTU1`) configuration |

## Building

Assemble the drivers with `M80` and link with `GEN` (using the TurboDOS Z80 distribution `.REL` modules):

```text
M80 =NITNET
M80 =RTCEZ
M80 =CONEZ
M80 =DSKMRM
M80 =CKTU1
GEN MINEZNET.SYS ;UF8D0
```

For standalone `STDSINGL` (`A:` MRAM only), assemble `NITMEZ` instead of `NITNET` and run `GEN MINEZSGL.SYS ;UF8D0`.

## Booting from CP/M 2.2

CP/M 2.2 leaves the 8 KB internal GP SRAM mapped at `04,E000h–04,FFFFh`. Before copying the high image (`E000h–F8D0h`) into place, the loader stub must disable interrupts (`DI`) and remap GP SRAM to `FF,E000h–FF,FFFFh` (`RAM_ADDR_U = 0FFh`, `RAM_CTL = 40h`, `GPRM_EN = 0`) so `E000h–FFFFh` maps to external SRAM bank `04h` across `LDDR`, then jump to the TurboDOS entry point (`F8D0h` / `F8D1h`).

## Connecting to `tdfsd` over `UART1`

Run `tdfsd` listening on a TCP port (e.g. `listen = 127.0.0.1:7010`) and bridge `UART1` (`COM1` at `460800` 8N1) to that TCP socket. `MINEZNET.PAR` maps:

- `A:` (`00`) → local 2 MB `MDRIVE` MRAM
- `B:`–`E:` (`80`–`83`) → `tdfsd` drives `A:`–`D:` on node `0101h`

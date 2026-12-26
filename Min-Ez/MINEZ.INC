.XLIST
;==============================================================================
;  MINEZ.INC - Shared equates and eZ80 macros for Min-eZ (V1.xM) TurboDOS
;------------------------------------------------------------------------------
;  Target Hardware: Min-eZ V1.xM (eZ80F91 AcclaimPlus! @ 50 MHz)
;  Assembler:       Microsoft M80 (.Z80 mode)
;
;  Notes on Microsoft M80 compatibility:
;    1. M80 truncates all symbol/macro names to 6 characters! Every equate
;       and macro name here is unique within its first 6 characters; the full
;       eZ80F91.inc register name is preserved in the comment on each line.
;    2. M80 arithmetic is 16-bit. 24-bit ADL addresses are split into an
;       8-bit upper byte (*_U) and a 16-bit offset.
;    3. Line endings must remain CRLF for CP/M M80.COM.
;==============================================================================

;------------------------------------------------------------------------------
;  Boolean & Debug Defaults
;------------------------------------------------------------------------------
TRUE    EQU     -1
FALSE   EQU     0

; Set DEBUG = TRUE when debugging over ZDI (skips HALT in idle loops).
DEBUG   EQU     FALSE

;------------------------------------------------------------------------------
;  Min-eZ V1.xM 24-Bit ADL Memory Map
;------------------------------------------------------------------------------
;  00,0000 - 00,7FFF : WP-protected eZ_RESET + embedded CP/M 2.2 (32 KB)
;  00,8000 - 03,FFFF : Internal flash ROMdisk (224 KB)
;  20,0000 - 3F,FFFF : External zero-wait SRAM (512 KB: 20-27,FFFF; 2 MB: 20-3F,FFFF)
;  D0,0000 - EF,FFFF : Parallel MRAM "MDRIVE" on CS2 (512 KB: D0-D7; 2 MB: D0-EF)
;  FF,C000 - FF,DFFF : 8 KB internal EMAC SRAM
;  FF,E000 - FF,FFFF : 8 KB internal GP SRAM (Common E000h-FFFFh via RAM_ADDR_U)
;------------------------------------------------------------------------------
; Must equal EXT_RAM# of the board's BIOS, which places the SRAM at cold boot:
;   20H = BIOS from the V0.4 beta on, so all V1.x;  04H = betas V0.9 to V0.5
EXT_RAM EQU     20H             ; MBASE / upper byte of external SRAM (200000H)
;
; Hand-over from TDLOAD: EZNITLDR puts the values of CP/M's RAM disk (A:) here in
; bank 0, from the disk parameter block of the BIOS; RAMDPB in EZMEMDSK uses them.
CPMDPB  EQU     50H             ; "TD", BSH, DSM (2 bytes), DRM (2 bytes)
;
; Interrupt vector table: 512 bytes on a 512-byte boundary. It is not in bank 0
; but in RAM that only CP/M's BIOS uses, 210600H, which the 24-bit addresses of
; the vectors allow. 210000H holds the BIOS's restart marker (without it the BIOS
; clears all RAM at a reset), and the buffers of EZDSKSF start at 211000H.
IVTU    EQU     EXT_RAM+1
IVTPAG  EQU     06H
;
; Chip selects 0 and 1: the BIOS sets them to the external RAM chips it finds
CS0UBR  EQU     0A9H            ; upper bound (address bits 23-16)
CS0CTL  EQU     0AAH            ; bit 3 = enabled
CS1LBR  EQU     0ABH            ; lower bound
CS1UBR  EQU     0ACH
CS1CTL  EQU     0ADH
EXT_LO  EQU     0000H           ; Low 16 bits of external SRAM base

MRAM_U  EQU     0D0H            ; Upper byte of MRAM_BASE (0D00000H)
MRAM_B  EQU     0000H           ; Low 16 bits of MRAM_BASE (0D00000H)

EMAC_U  EQU     0FFH            ; Upper byte of EMAC_RAM (0FFC000H)
EMAC_R  EQU     0C000H          ; Low 16 bits of EMAC_RAM (0FFC000H)

GP_U    EQU     0FFH            ; Upper byte of GP_SRAM (0FFE000H)
GP_RAM  EQU     0E000H          ; Low 16 bits of GP_SRAM (0FFE000H)

CLK_KHZ EQU     50000           ; 50 MHz system clock (in kHz, fits 16-bit M80)

;------------------------------------------------------------------------------
;  eZ80F91 Internal I/O Register Equates (from eZ80F91.inc)
;  Access via IN0 / OUT0 (16-bit internal I/O space, A[15:8] = 00h).
;------------------------------------------------------------------------------

; Interrupt priority registers
INTP0   EQU     10H             ; INT_P0 - Interrupt priority byte 0
INTP1   EQU     11H             ; INT_P1 - Interrupt priority byte 1
INTP2   EQU     12H             ; INT_P2 - Interrupt priority byte 2
INTP3   EQU     13H             ; INT_P3 - Interrupt priority byte 3
INTP4   EQU     14H             ; INT_P4 - Interrupt priority byte 4
INTP5   EQU     15H             ; INT_P5 - Interrupt priority byte 5
INTP6   EQU     16H             ; INT_P6 - Interrupt priority byte 6

; Internal RAM & peripheral clock control
RAMCTL  EQU     0B4H            ; RAM_CTL    - Internal GP RAM control
RAMADU  EQU     0B5H            ; RAM_ADDR_U - Internal GP RAM upper address
CLKPD1  EQU     0DBH            ; CLK_PPD1   - Clock peripheral power-down 1
CLKPD2  EQU     0DCH            ; CLK_PPD2   - Clock peripheral power-down 2

;------------------------------------------------------------------------------
;  UART0 (0C0h - 0C7h) - Main Console (CP2105 USB-UART)
;------------------------------------------------------------------------------
U0RBR   EQU     0C0H            ; UART0_RBR   (R/O) Receive buffer
U0THR   EQU     0C0H            ; UART0_THR   (W/O) Transmit holding
U0BRGL  EQU     0C0H            ; UART0_BRG_L (R/W) Baud divisor low (DLAB=1)
U0IER   EQU     0C1H            ; UART0_IER   (R/W) Interrupt enable
U0BRGH  EQU     0C1H            ; UART0_BRG_H (R/W) Baud divisor high (DLAB=1)
U0IIR   EQU     0C2H            ; UART0_IIR   (R/O) Interrupt identification
U0FCTL  EQU     0C2H            ; UART0_FCTL  (W/O) FIFO control
U0LCTL  EQU     0C3H            ; UART0_LCTL  (R/W) Line control
U0MCTL  EQU     0C4H            ; UART0_MCTL  (R/W) Modem control
U0LSR   EQU     0C5H            ; UART0_LSR   (R/O) Line status
U0MSR   EQU     0C6H            ; UART0_MSR   (R/O) Modem status
U0SPR   EQU     0C7H            ; UART0_SPR   (R/W) Scratch pad

; UART0/1 bit masks & 50 MHz 115200 baud divisor
LSR_DR  EQU     01H             ; LSR Data Ready (bit 0)
LSR_ER  EQU     1EH             ; LSR Error bits (OE | PE | FE | BI)
LSR_TH  EQU     20H             ; LSR Transmitter Holding Reg Empty (bit 5)
LSR_TE  EQU     40H             ; LSR Transmitter Empty (bit 6)
MSR_CT  EQU     10H             ; MSR Clear To Send (bit 4)
LCTL_D  EQU     80H             ; LCTL DLAB=1 (divisor latch access)
LCTL_8  EQU     03H             ; LCTL 8N1 (8 data, 1 stop, no parity)
MCTL_D  EQU     01H             ; MCTL DTR active
MCTL_R  EQU     02H             ; MCTL RTS active
FCTL_E  EQU     07H             ; FCTL Enable FIFO + clear Rx/Tx FIFOs
BRG115  EQU     27              ; 50,000,000 / (16 * 115200) = 27.13 -> 27

;------------------------------------------------------------------------------
;  Timer 1 (65h - 6Eh) - 60 Hz System Tick
;------------------------------------------------------------------------------
T1CTL   EQU     65H             ; TMR1_CTL     - Timer 1 control
T1IER   EQU     66H             ; TMR1_IER     - Timer 1 interrupt enable
T1IIR   EQU     67H             ; TMR1_IIR     - Timer 1 interrupt ID (R to clr)
T1DRL   EQU     68H             ; TMR1_DR_L    - Timer 1 data low (R/O)
T1RRL   EQU     68H             ; TMR1_RR_L    - Timer 1 reload low (W/O)
T1DRH   EQU     69H             ; TMR1_DR_H    - Timer 1 data high (R/O)
T1RRH   EQU     69H             ; TMR1_RR_H    - Timer 1 reload high (W/O)
T1CAPC  EQU     6AH             ; TMR1_CAP_CTL - Timer 1 input capture control
T1CAPL  EQU     6BH             ; TMR1_CAPA_L  - Timer 1 capture A low
T1CAPH  EQU     6CH             ; TMR1_CAPA_H  - Timer 1 capture A high
T1CBPL  EQU     6DH             ; TMR1_CAPB_L  - Timer 1 capture B low
T1CBPH  EQU     6EH             ; TMR1_CAPB_H  - Timer 1 capture B high

T1VEC   EQU     58H             ; eZ80F91 IVT offset for Timer 1 (PS0192)
; TMR1_CTL bits: bit7=BRK_STOP, [6:5]=CLK_SEL, [4:3]=CLK_DIV, 2=CONT, 1=RLD, 0=EN
; 50 MHz / 16 (CLK_DIV=01 -> 08h) / 52083 = 60.0004 Hz
T1C_60  EQU     0FH             ; CLK_DIV=/16 (08h) | CONT (04h) | RLD (02h) | EN (01h)
T1R_LO  EQU     73H             ; Low byte of 52083 (0CB73H)
T1R_HI  EQU     0CBH            ; High byte of 52083 (0CB73H)

;------------------------------------------------------------------------------
;  Real-Time Clock (0E0h - 0EDh) - Battery-Backed BCD RTC
;  Note: ERTSEC avoids colliding with TurboDOS kernel symbol RTCSEC##.
;------------------------------------------------------------------------------
ERTSEC  EQU     0E0H            ; RTC_SEC   - Seconds (00-59 BCD)
ERTMIN  EQU     0E1H            ; RTC_MIN   - Minutes (00-59 BCD)
ERTHRS  EQU     0E2H            ; RTC_HRS   - Hours (00-23 BCD)
ERTDOW  EQU     0E3H            ; RTC_DOW   - Day of week (01-07)
ERTDOM  EQU     0E4H            ; RTC_DOM   - Day of month (01-31 BCD)
ERTMON  EQU     0E5H            ; RTC_MON   - Month (01-12 BCD)
ERTYR   EQU     0E6H            ; RTC_YR    - Year (00-99 BCD)
ERTCEN  EQU     0E7H            ; RTC_CEN   - Century (19-20 BCD)
ERTASC  EQU     0E8H            ; RTC_ASEC  - Alarm seconds
ERTAMN  EQU     0E9H            ; RTC_AMIN  - Alarm minutes
ERTAHR  EQU     0EAH            ; RTC_AHRS  - Alarm hours
ERTADW  EQU     0EBH            ; RTC_ADOW  - Alarm day of week
ERTACT  EQU     0ECH            ; RTC_ACTRL - Alarm control
ERTCTL  EQU     0EDH            ; RTC_CTRL  - RTC control

RTC_UL  EQU     01H             ; RTC_UNLOCK (bit 0)
RTC_IE  EQU     02H             ; INT_EN (bit 1)
RTC_BC  EQU     20H             ; BCD_EN (bit 5: keep 1, avoid errata UP0139)

;------------------------------------------------------------------------------
;  Ethernet MAC (20h - 59h) - On-Chip 10/100 EMAC
;------------------------------------------------------------------------------
EMTEST  EQU     20H             ; EMAC_TEST
EMCFG1  EQU     21H             ; EMAC_CFG1
EMCFG2  EQU     22H             ; EMAC_CFG2
EMCFG3  EQU     23H             ; EMAC_CFG3
EMCFG4  EQU     24H             ; EMAC_CFG4
EMSTA0  EQU     25H             ; EMAC_STAD_0
EMSTA1  EQU     26H             ; EMAC_STAD_1
EMSTA2  EQU     27H             ; EMAC_STAD_2
EMSTA3  EQU     28H             ; EMAC_STAD_3
EMSTA4  EQU     29H             ; EMAC_STAD_4
EMSTA5  EQU     2AH             ; EMAC_STAD_5
EMTPTL  EQU     2BH             ; EMAC_TPTV_L
EMTPTH  EQU     2CH             ; EMAC_TPTV_H
EMIPGT  EQU     2DH             ; EMAC_IPGT
EMIPG1  EQU     2EH             ; EMAC_IPGR1
EMIPG2  EQU     2FH             ; EMAC_IPGR2
EMMAXL  EQU     30H             ; EMAC_MAXF_L
EMMAXH  EQU     31H             ; EMAC_MAXF_H
EMAFR   EQU     32H             ; EMAC_AFR
EMHT0   EQU     33H             ; EMAC_HTBL0
EMHT1   EQU     34H             ; EMAC_HTBL1
EMHT2   EQU     35H             ; EMAC_HTBL2
EMHT3   EQU     36H             ; EMAC_HTBL3
EMHT4   EQU     37H             ; EMAC_HTBL4
EMHT5   EQU     38H             ; EMAC_HTBL5
EMHT6   EQU     39H             ; EMAC_HTBL6
EMHT7   EQU     3AH             ; EMAC_HTBL7
EMMIIM  EQU     3BH             ; EMAC_MIIMGT
EMCTLL  EQU     3CH             ; EMAC_CTLD_L
EMCTLH  EQU     3DH             ; EMAC_CTLD_H
EMRGAD  EQU     3EH             ; EMAC_RGAD
EMFIAD  EQU     3FH             ; EMAC_FIAD
EMPTMR  EQU     40H             ; EMAC_PTMR
EMRST   EQU     41H             ; EMAC_RST
EMTLBL  EQU     42H             ; EMAC_TLBP_L
EMTLBH  EQU     43H             ; EMAC_TLBP_H
EMBPL   EQU     44H             ; EMAC_BP_L
EMBPH   EQU     45H             ; EMAC_BP_H
EMBPU   EQU     46H             ; EMAC_BP_U
EMRHBL  EQU     47H             ; EMAC_RHBP_L
EMRHBH  EQU     48H             ; EMAC_RHBP_H
EMRRPL  EQU     49H             ; EMAC_RRP_L
EMRRPH  EQU     4AH             ; EMAC_RRP_H
EMBFSZ  EQU     4BH             ; EMAC_BUFSZ
EMIEN   EQU     4CH             ; EMAC_IEN
EMIST   EQU     4DH             ; EMAC_ISTAT
EMPRSL  EQU     4EH             ; EMAC_PRSD_L
EMPRSH  EQU     4FH             ; EMAC_PRSD_H
EMMIIS  EQU     50H             ; EMAC_MIISTAT
EMRWPL  EQU     51H             ; EMAC_RWP_L
EMRWPH  EQU     52H             ; EMAC_RWP_H
EMTRPL  EQU     53H             ; EMAC_TRP_L
EMTRPH  EQU     54H             ; EMAC_TRP_H
EMBLKL  EQU     55H             ; EMAC_BLKSLFT_L
EMBLKH  EQU     56H             ; EMAC_BLKSLFT_H
EMFDTL  EQU     57H             ; EMAC_FDATA_L
EMFDTH  EQU     58H             ; EMAC_FDATA_H
EMFFLG  EQU     59H             ; EMAC_FFLAGS

;------------------------------------------------------------------------------
;  TurboDOS Physical Disk Request (PDR) & DST Packet Offsets (from DREQUATE)
;------------------------------------------------------------------------------
PDRFCN  EQU     0               ; Operation code (0=rd,1=wr,2=DST,3=rdy,4=fmt)
PDRDRV  EQU     1               ; Physical drive unit (base 0)
PDRTRK  EQU     2               ; Track number (base 0, word)
PDRSEC  EQU     4               ; Sector number (base 0, word)
PDRSC   EQU     6               ; Sector count (word)
PDRTC   EQU     8               ; Byte transfer count (word)
PDRDMA  EQU     10              ; Z80 DMA buffer address (word)
PDRDST  EQU     12              ; Returned DST address (word)

BLKSIZ  EQU     14              ; DST copy: block size (3=1K..7=16K, +80/+40)
NMBLKS  EQU     15              ; DST copy: total allocation blocks (word)
NMBDIR  EQU     17              ; DST copy: directory blocks (byte)
SECSIZ  EQU     18              ; DST copy: sector size (0=128..7=16K)
SECTRK  EQU     19              ; DST copy: sectors per track (word)
TRKDSK  EQU     21              ; DST copy: tracks on disk (word)
RESTRK  EQU     23              ; DST copy: reserved tracks (word)

;------------------------------------------------------------------------------
;  M80-Compatible eZ80 Opcode Macros
;------------------------------------------------------------------------------

; IN0 reg, (port)  -- Read internal 8-bit I/O port (A[15:8]=00h) into reg
IN0     MACRO   REG,PORT
        DB      0EDH
IFIDN   <REG>,<A>
        DB      38H
ELSE
IFIDN   <REG>,<B>
        DB      00H
ELSE
IFIDN   <REG>,<C>
        DB      08H
ELSE
IFIDN   <REG>,<D>
        DB      10H
ELSE
IFIDN   <REG>,<E>
        DB      18H
ELSE
IFIDN   <REG>,<H>
        DB      20H
ELSE
IFIDN   <REG>,<L>
        DB      28H
ELSE
        .ERR    IN0 invalid register
ENDIF
ENDIF
ENDIF
ENDIF
ENDIF
ENDIF
ENDIF
        DB      PORT
        ENDM

; OUT0 (port), reg -- Write reg to internal 8-bit I/O port (A[15:8]=00h)
OUT0    MACRO   PORT,REG
        DB      0EDH
IFIDN   <REG>,<A>
        DB      39H
ELSE
IFIDN   <REG>,<B>
        DB      01H
ELSE
IFIDN   <REG>,<C>
        DB      09H
ELSE
IFIDN   <REG>,<D>
        DB      11H
ELSE
IFIDN   <REG>,<E>
        DB      19H
ELSE
IFIDN   <REG>,<H>
        DB      21H
ELSE
IFIDN   <REG>,<L>
        DB      29H
ELSE
        .ERR    OUT0 invalid register
ENDIF
ENDIF
ENDIF
ENDIF
ENDIF
ENDIF
ENDIF
        DB      PORT
        ENDM

; JP_LIL addr16, [addrU] -- Jump to 24-bit ADL target, entering ADL=1
JP_LIL  MACRO   ADDR16,ADDRU
        DB      5BH,0C3H
        DW      ADDR16
IFB     <ADDRU>
        DB      EXT_RAM
ELSE
        DB      ADDRU
ENDIF
        ENDM

; CALL_IL addr16, [addrU] -- Call 24-bit ADL target from Z80 mode (ADL=0->1)
; Emits .SIL prefix (52h): saves Z80 PC on SPS, pushes 02h mode byte on SPL.
CALL_IL MACRO   ADDR16,ADDRU
        DB      52H,0CDH
        DW      ADDR16
IFB     <ADDRU>
        DB      EXT_RAM
ELSE
        DB      ADDRU
ENDIF
        ENDM

; JP_SIS addr16 -- Jump to 16-bit Z80 target ({MBASE, addr16}), entering ADL=0
JP_SIS  MACRO   ADDR16
        DB      40H,0C3H
        DW      ADDR16
        ENDM

; RET_L -- Mixed-mode long return (pops SPL mode byte; restores ADL & PC)
RET_L   MACRO
        DB      5BH,0C9H
        ENDM

; RETI_L -- Mixed-mode interrupt return (pops SPL mode byte; restores ADL & PC)
RETI_L  MACRO
        DB      5BH,0EDH,04DH
        ENDM

; STMIX -- Set MADL=1 (mixed-memory interrupt/call mode)
STMIX   MACRO
        DB      0EDH,07DH
        ENDM

; RSMIX -- Reset MADL=0
RSMIX   MACRO
        DB      0EDH,07EH
        ENDM

; LD_MB_A -- Load MBASE from A (must execute in ADL=1!)
LD_MB_A MACRO
        DB      0EDH,06DH
        ENDM

; LD_A_MB -- Load A from MBASE (valid in ADL=0 or ADL=1)
LD_A_MB MACRO
        DB      0EDH,06EH
        ENDM

; LD_IHL -- Load 16-bit I register from HL (I[15:8]=H=addr[23:16], I[7:0]=L=addr[15:8])
LD_IHL  MACRO
        DB      0EDH,0C7H
        ENDM

; LD_HLI -- Read 16-bit I register into HL
LD_HLI  MACRO
        DB      0EDH,0D7H
        ENDM

; LDIR_L -- LDIR.LIL (block copy using 24-bit HL, DE, BC)
LDIR_L  MACRO
        DB      5BH,0EDH,0B0H
        ENDM

; LD24HL val16, [valU] -- 24-bit LD HL, imm24 (for use inside ADL=1 code)
LD24HL  MACRO   VAL16,VALU
        DB      21H
        DW      VAL16
IFB     <VALU>
        DB      00H
ELSE
        DB      VALU
ENDIF
        ENDM

; LD24BC val16, [valU] -- 24-bit LD BC, imm24 (for use inside ADL=1 code)
LD24BC  MACRO   VAL16,VALU
        DB      01H
        DW      VAL16
IFB     <VALU>
        DB      00H
ELSE
        DB      VALU
ENDIF
        ENDM

; LD24DE val16, [valU] -- 24-bit LD DE, imm24 (for use inside ADL=1 code)
LD24DE  MACRO   VAL16,VALU
        DB      11H
        DW      VAL16
IFB     <VALU>
        DB      00H
ELSE
        DB      VALU
ENDIF
        ENDM
;
; RAMTOP: A = address bits 23-16 of the last 64 KB of external RAM. It holds the
; program bank of a banked system. Uses L.
RAMTOP  MACRO
        LOCAL   RT1,RT2
        IN0     A,(CS0CTL)
        AND     8
        LD      A,EXT_RAM-1
        JR      Z,RT1
        IN0     A,(CS0UBR)
RT1:    LD      L,A
        IN0     A,(CS1CTL)      ; second chip, if it follows the first
        AND     8
        JR      Z,RT2
        IN0     A,(CS1LBR)
        DEC     A
        CP      L
        JR      NZ,RT2
        IN0     A,(CS1UBR)
        LD      L,A
RT2:    LD      A,L
        ENDM

.LIST

.XLIST
;==============================================================================
;  AGON.INC - equates and eZ80 macros for TurboDOS on the Agon Light / AgonLight2
;------------------------------------------------------------------------------
;  eZ80F92 at 18.432 MHz, 512 KB of RAM at 040000H-0BFFFFH, MOS in flash.
;  From MINEZ.INC (the Min-eZ), cut down to what the drivers here use.
;
;  Microsoft M80 keeps 6 characters of a name, does 16-bit arithmetic (24-bit
;  addresses are split into an upper byte and 16 bits) and needs CR LF.
;==============================================================================
;
;  Memory:
;  000000-01FFFF  flash with MOS
;  040000-04FFFF  TDOS.BIN, the starter; free later but for the hand-over block
;  050000-05FFFF  bank 0: TurboDOS
;  060000-06FFFF  bank 1: programs (56 KB)
;  070000-0BBFFF  RAM disk M:, the same place and size as in CP/M 3
;  0BC000-0BFFFF  data, heap and stack of MOS, which must stay alone
;  The 8 KB of RAM on the chip are common memory, E000H-FFFFH of either bank.
;
EXT_RAM EQU     05H             ; bank 0: MBASE / upper byte of its addresses
PRG_RAM EQU     06H             ; bank 1
RAMD_U  EQU     07H             ; RAM disk
;
;  Hand-over block in TDOS.BIN (TDOS.ASM must agree): 'TD', MOS's 1/120 s
;  counter at the reading (3 bytes), its address (3 bytes), clock packet (6)
HND_U   EQU     04H
HND_LO  EQU     0048H
HNDLEN  EQU     14
;
GP_U    EQU     0FFH            ; where the on-chip RAM is while it is filled
GP_RAM  EQU     0E000H
RAMCTL  EQU     0B4H            ; RAM_CTL
RAMADU  EQU     0B5H            ; RAM_ADDR_U
;
;  MOS functions (RST.LIL 08H, function in A)
M.OPEN  EQU     0AH             ; mos_fopen:  HL = name, C = mode; A = handle
M.CLOS  EQU     0BH             ; mos_fclose: C = handle, 0 = all
M.READ  EQU     1AH             ; mos_fread:  C, HL = address, DE = bytes
M.WRIT  EQU     1BH             ; mos_fwrite: the same
M.SEEK  EQU     1CH             ; mos_flseek: C, HL = offset, E = its top byte
M.VECT  EQU     14H             ; mos_setintvector: E = vector, HL = routine
;
;  Interrupt vectors of the eZ80F92
V.PRT1  EQU     0CH
V.PRT2  EQU     0EH
V.UAR0  EQU     18H
V.UAR1  EQU     1AH
;
;  UART bits
LSR_DR  EQU     01H             ; received character waiting
LSR_BD  EQU     1CH             ; parity, framing or break error in it
IER_RX  EQU     01H             ; interrupt on a received character
MCTL_R  EQU     02H             ; RTS on
;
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
;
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

; LD_MB_A -- Load MBASE from A (must execute in ADL=1!)
LD_MB_A MACRO
        DB      0EDH,06DH
        ENDM

; LD_A_MB -- Load A from MBASE (valid in ADL=0 or ADL=1)
LD_A_MB MACRO
        DB      0EDH,06EH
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

; RSTMOS -- call a MOS function from ADL mode
RSTMOS  MACRO
        DB      5BH,0CFH
        ENDM

; Loads and stores of bank 0 from ADL mode
LDA_M   MACRO   ADDR16          ; LD A,(addr)
        DB      3AH
        DW      ADDR16
        DB      EXT_RAM
        ENDM
STA_M   MACRO   ADDR16          ; LD (addr),A
        DB      32H
        DW      ADDR16
        DB      EXT_RAM
        ENDM
LHL_M   MACRO   ADDR16          ; LD HL,(addr), 24 bits
        DB      2AH
        DW      ADDR16
        DB      EXT_RAM
        ENDM
LDE_M   MACRO   ADDR16          ; LD DE,(addr), 24 bits
        DB      0EDH,5BH
        DW      ADDR16
        DB      EXT_RAM
        ENDM
SDE_M   MACRO   ADDR16          ; LD (addr),DE, 24 bits
        DB      0EDH,53H
        DW      ADDR16
        DB      EXT_RAM
        ENDM
.LIST

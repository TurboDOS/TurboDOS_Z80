; TDOS.ASM - start TurboDOS from MOS on the Agon Light / AgonLight2
;
; MOS command:   tdos [d:][name]
;
; Loads AGLOAD.COM, the standard TurboDOS loader (OSLOAD), from the current
; directory to 0100h of bank 0 (05,0000h), puts the VDP into its terminal mode
; and starts the loader in Z80 mode with the name in the default FCB, as CP/M
; would. The loader then loads name.SYS from a disk image. It is a program of
; its own because MOS cannot run a .COM file, and because the clock can only be
; read before the terminal mode.
;
; Assemble with ez80asm (https://github.com/AgonPlatform/agon-ez80asm):
;	ez80asm TDOS.ASM tdos.bin

BANK0:	.equ	$050000
LOADAT:	.equ	BANK0+$0100
FCB:	.equ	BANK0+$005C
TAIL:	.equ	BANK0+$0080

	.assume	adl=1
	.org	$040000
	jp	start
	.align	64
	.db	"MOS",0,1

	; Hand-over block for AGRTC.MAC; AGON.INC has its address and layout
	.org	$040048
hand:	.db	0,0			; "TD" when it is filled
hclk:	.dl	0			; MOS's 1/120 s counter at the reading
hcad:	.dl	0			; address of that counter
hpkt:	.db	0,0,0,0,0,0		; clock packet of the VDP

start:	push	ix
	push	iy
	push	hl			; arguments
	ld	hl,BANK0		; clear page 0
	ld	de,BANK0+1
	ld	bc,255
	ld	(hl),0
	ldir
	ld	hl,FCB+1
	ld	b,11
blank:	ld	(hl),' '
	inc	hl
	djnz	blank

	pop	hl
skip:	ld	a,(hl)
	inc	hl
	cp	' '
	jr	z,skip
	dec	hl
	cp	33
	jr	c,load			; nothing typed: the loader has a default
	ld	(TAIL),a		; there is a command tail (not 0)
	ld	a,(hl)			; d: ?
	inc	hl
	ld	c,(hl)
	dec	hl
	ld	b,a
	ld	a,c
	cp	':'
	jr	nz,name
	ld	a,b
	and	$1F			; A = 1
	ld	(FCB),a
	inc	hl
	inc	hl
name:	ld	de,FCB+1
	ld	b,8
nam1:	ld	a,(hl)
	cp	33
	jr	c,load
	cp	'.'
	jr	z,load			; the type is always .SYS
	call	upper
	ld	(de),a
	inc	de
	inc	hl
	djnz	nam1

load:	ld	hl,ldrnam
	ld	de,LOADAT
	ld	bc,$B000		; not more than this
	ld	a,$01			; mos_load
	rst.lil	$08
	or	a
	jr	z,loaded
	ld	hl,nofile
	ld	bc,nofend-nofile
	xor	a
	rst.lil	$18
	ld	hl,0			; no error for MOS to add
	pop	iy
	pop	ix
	ret

	; Read the clock. mos_unpackrtc needs MOS 2.3 or later (else no date)
loaded:	ld	hl,0
	ld	bc,1			; ask the VDP again, unpack nothing
	ld	a,$23			; mos_unpackrtc
	rst.lil	$08
	ld	a,$08			; mos_sysvars: IX
	rst.lil	$08
	ld	(hcad),ix		; the counter is the first of them
	ld	hl,(ix+0)
	ld	(hclk),hl
	lea	hl,ix+$1A		; sysvar_rtc
	ld	de,hpkt
	ld	bc,6
	ldir
	ld	hl,hand
	ld	(hl),'T'
	inc	hl
	ld	(hl),'D'

	; Terminal mode. The VDP sends XON when it is ready; until then the
	; UART is ours, so that MOS doesn't take that byte.
	ld	hl,term
	ld	bc,termend-term
	xor	a
	rst.lil	$18
	xor	a
	out0	($C1),a			; UART0_IER: no interrupts
	ld	a,3
	out0	($C2),a			; UART0_FCTL: empty the receive FIFO
wait:	in0	a,($C5)
	and	1
	jr	z,wait
	in0	a,($C0)
	cp	$11
	jr	nz,wait

	ld	hl,wrap
	ld	bc,wrapend-wrap
	xor	a
	rst.lil	$18

	di
	ld	a,BANK0>>16
	ld	mb,a
	ld.sis	sp,$BFFE
	jp.sis	$0100

upper:	cp	'a'
	ret	c
	cp	'z'+1
	ret	nc
	sub	32
	ret

ldrnam:	.db	"agload.com",0
nofile:	.db	"Can't load agload.com from this directory",13,10
nofend:
term:	.db	23,0,255		; VDU 23,0,255: terminal mode
termend:
	; A backspace in the first column goes to the end of the row above, for
	; command lines that are longer than a row (FANLED, INPLN).
wrap:	.db	27,"[?45h"
wrapend:

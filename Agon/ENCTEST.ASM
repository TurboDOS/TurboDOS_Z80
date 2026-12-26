; ENCTEST.ASM - check an Olimex MOD-ENC28J60 on the UEXT connector of the
; AgonLight2, and the way to tdfsd over it
;
; MOS command:   enctest
;
; Looks for the chip, tests its transmit buffer and its address registers, waits
; for the Ethernet link and says HELLO to tdfsd as AGETH does (AGCKTENC.MAC,
; tdfsd docs/link-protocol.md). It needs no TurboDOS files. It has the Ethernet
; address that AGETH.PAR sets, so tdfsd gives AGETH the same node later.
;
; Assemble with ez80asm (https://github.com/AgonPlatform/agon-ez80asm):
;	ez80asm ENCTEST.ASM enctest.bin

PC_DR:	.equ	$9E			; bit 2 = chip select
PC_DDR:	.equ	$9F
PC_AL1:	.equ	$A0
PC_AL2:	.equ	$A1
SPISR:	.equ	$BB
SPITSR:	.equ	$BC			; transmit; receive buffer on a read

; Registers: bits 0-4 address, 5-6 bank, 7 = MAC or MII register
ERDPT:	.equ	$00
EWRPT:	.equ	$02
ETXST:	.equ	$04
ETXND:	.equ	$06
ERXST:	.equ	$08
ERXND:	.equ	$0A
ERXRD:	.equ	$0C
ERXFCON:	.equ	$38
EPKTCNT:	.equ	$39
MICMD:	.equ	$D2
MIREG:	.equ	$D4
MIWR:	.equ	$D6
MIRD:	.equ	$D8
MISTAT:	.equ	$EA
EREVID:	.equ	$72
ESTAT:	.equ	$1D
ECON2:	.equ	$1E
ECON1:	.equ	$1F
; Commands, added to an address
WCR:	.equ	$40
BFS:	.equ	$80
BFC:	.equ	$A0

RXEND:	.equ	$19FF
TXBEG:	.equ	$1A00
TXSIZE:	.equ	$0600
SECOND:	.equ	120			; of MOS's counter
BUFLEN:	.equ	64

	.assume	adl=1
	.org	$040000
	jp	start
	.align	64
	.db	"MOS",0,1

start:	push	ix
	push	iy
	ld	hl,m_title
	call	print
	call	test
	ld	hl,0			; no error for MOS to add
	pop	iy
	pop	ix
	ret

test:	ld	a,$08			; mos_sysvars: IX = its counter
	rst.lil	$08
	ld	(clock),ix
	in0	a,(PC_AL1)		; PC0, PC1 inputs, PC2 output and high
	and	$F8
	out0	(PC_AL1),a
	in0	a,(PC_AL2)
	and	$F8
	out0	(PC_AL2),a
	call	csoff
	in0	a,(PC_DDR)
	and	$FB
	or	3
	out0	(PC_DDR),a
	call	csoff
	xor	a
	ld	(bank),a
	ld	c,BFC+ECON2		; out of power save, then reset
	ld	a,$20
	call	ecmd
	ld	b,4
	call	pause
	call	cson
	ld	a,$FF
	call	spi
	call	csoff
	ld	b,4
	call	pause

	; The chip
	ld	e,ESTAT
	call	rdreg
	ld	(estat),a
	ld	e,EREVID
	call	rdreg
	ld	(revid),a
	ld	a,(estat)
	and	$89			; bits 7 and 3 are 0, the clock runs
	dec	a
	jr	nz,nochip
	ld	a,(revid)
	dec	a
	cp	$0F
	jr	c,chip
nochip:	ld	hl,m_none
	call	print
	ld	a,(estat)
	call	hex
	ld	a,(revid)
	call	hex
	ld	hl,m_none2
	jp	print
chip:	ld	hl,m_chip
	call	print
	ld	a,(revid)
	call	hex
	call	newln

	; Its buffer: four patterns through the transmit part
	ld	hl,0
	ld	(errors),hl
	ld	hl,0
	ld	e,ERXST
	call	wr16
	ld	hl,RXEND
	ld	e,ERXND
	call	wr16
	ld	hl,RXEND
	ld	e,ERXRD
	call	wr16
	ld	a,4
round:	ld	(seed),a
	ld	hl,TXBEG
	ld	e,EWRPT
	call	wr16
	call	cson
	ld	a,$7A
	call	spi
	ld	hl,TXSIZE
fill:	call	pattrn
	call	spi
	dec	hl
	ld	a,h
	or	l
	jr	nz,fill
	call	csoff
	ld	hl,TXBEG
	ld	e,ERDPT
	call	wr16
	call	cson
	ld	a,$3A
	call	spi
	ld	hl,TXSIZE
comp:	call	pattrn
	ld	c,a
	call	spi
	cp	c
	jr	z,same
	push	hl
	ld	hl,(errors)
	inc	hl
	ld	(errors),hl
	pop	hl
same:	dec	hl
	ld	a,h
	or	l
	jr	nz,comp
	call	csoff
	ld	a,(seed)
	dec	a
	jr	nz,round
	ld	hl,m_buf
	call	result

	; Set it up as AGCKTENC does, but take broadcasts too
	ld	hl,0
	ld	(errors),hl
	ld	hl,TXBEG
	ld	e,ETXST
	call	wr16
	ld	d,$A1
	ld	e,ERXFCON
	call	wrreg
	ld	hl,mactab
	ld	b,14			; registers in MACTAB
mac:	ld	e,(hl)
	inc	hl
	ld	d,(hl)
	inc	hl
	push	hl
	push	bc
	call	wrmac
	pop	bc
	pop	hl
	djnz	mac
	ld	hl,m_regs
	call	result
	ld	d,$00			; PHCON1: half duplex
	ld	hl,0
	call	wrphy
	ld	d,$10			; PHCON2: no loopback
	ld	hl,$0100
	call	wrphy
	ld	d,$14			; PHLCON: LEDs link and traffic
	ld	hl,$3476
	call	wrphy
	ld	c,BFS+ECON1		; receiver on
	ld	a,$04
	call	ecmd

	; The link
	ld	hl,m_link
	call	print
	ld	hl,5*SECOND
	call	settim
link:	ld	d,$11			; PHSTAT2
	call	rdphy
	bit	2,h			; LSTAT
	jr	nz,linkup
	call	late
	jr	c,link
	ld	hl,m_down
	jp	print
linkup:	ld	hl,m_up
	call	print

	; tdfsd
	ld	hl,0
	ld	(others),hl
	ld	hl,(clock)		; boot id
	ld	hl,(hl)
	ld	(boot),hl
	ld	a,5
hello:	ld	(tries),a
	call	send
	ld	hl,SECOND
	call	settim
listen:	call	recv
	jr	z,found
	call	late
	jr	c,listen
	ld	a,(tries)
	dec	a
	jr	nz,hello
	ld	hl,m_quiet
	call	print
	jr	seen
found:	ld	hl,(frame+26)		; its first HELLO has no node for us yet
	ld	a,h
	or	l
	jr	nz,tell
	ld	a,(tries)
	dec	a
	jr	nz,listen
tell:	ld	hl,m_found
	call	print
	ld	hl,(frame+20)		; its node
	call	hex16
	ld	hl,m_at
	call	print
	ld	hl,frame+6
	ld	b,6
addr:	ld	a,(hl)
	push	hl
	push	bc
	call	hex
	pop	bc
	push	bc
	ld	a,b
	dec	a
	ld	a,':'
	call	nz,char
	pop	bc
	pop	hl
	inc	hl
	djnz	addr
	ld	a,(frame+14)		; with a node for us?
	cp	10
	jr	c,nonode
	ld	hl,m_node
	call	print
	ld	hl,(frame+26)
	call	hex16
nonode:	call	newln
seen:	ld	hl,(others)
	ld	a,h
	call	hex
	ld	a,l
	call	hex
	ld	hl,m_other
	jp	print

mactab:	.db	$C0,$01,$C2,$32,$C3,$40	; MACON1, 3, 4
	.db	$C4,$12,$C6,$12,$C7,$0C	; gaps
	.db	$CA,$EE,$CB,$05		; largest frame
	.db	$E4,$02,$E5,$00,$E2,$54,$E3,$44,$E0,$28,$E1,$60

; Send the HELLO
send:	ld	c,BFS+ECON1		; reset the transmitter
	ld	a,$80
	call	ecmd
	ld	c,BFC+ECON1
	ld	a,$88
	call	ecmd
	ld	hl,TXBEG
	ld	e,EWRPT
	call	wr16
	ld	hl,TXBEG+60
	ld	e,ETXND
	call	wr16
	call	cson
	ld	a,$7A
	call	spi
	xor	a			; control byte
	call	spi
	ld	hl,helof
	ld	b,60
snd:	ld	a,(hl)
	call	spi
	inc	hl
	djnz	snd
	call	csoff
	ld	c,BFS+ECON1
	ld	a,$08
	jp	ecmd

; Take a frame, if there is one. Z = the answer of tdfsd is in FRAME
recv:	ld	e,EPKTCNT
	call	rdreg
	or	a
	jr	nz,take
	dec	a
	ret
take:	ld	hl,(next)
	ld	e,ERDPT
	call	wr16
	call	cson
	ld	a,$3A
	call	spi
	ld	hl,rxhdr
	ld	b,6+BUFLEN
rcv:	call	spi
	ld	(hl),a
	inc	hl
	djnz	rcv
	call	csoff
	ld	hl,0
	ld	a,(rxhdr)
	ld	l,a
	ld	a,(rxhdr+1)
	ld	h,a
	ld	(next),hl
	ld	a,h			; give its place back; an odd address
	or	l
	jr	nz,rfree
	ld	hl,RXEND+1
rfree:	dec	hl
	ld	e,ERXRD
	call	wr16
	ld	c,BFS+ECON2
	ld	a,$40
	call	ecmd
	ld	hl,frame		; to us, 88B5, a HELLO?
	ld	de,ourmac
	ld	b,6
	call	cmpare
	jr	nz,other
	ld	hl,frame+12
	ld	de,helof+12
	ld	b,2
	call	cmpare
	jr	nz,other
	ld	a,(frame+16)
	cp	3
	ret	z
other:	ld	hl,(others)
	inc	hl
	ld	(others),hl
	or	1
	ret

cmpare:	ld	a,(de)
	cp	(hl)
	ret	nz
	inc	hl
	inc	de
	djnz	cmpare
	ret

; Time. SETTIM: HL ticks from now. LATE: carry until then
settim:	ld	de,(clock)
	push	hl
	ex	de,hl
	ld	de,(hl)
	pop	hl
	add	hl,de
	ld	(until),hl
	ret
late:	ld	hl,(clock)
	ld	hl,(hl)
	ld	de,(until)
	or	a
	sbc	hl,de
	ret	p			; the difference is small: its sign tells
	scf
	ret

; B times 2.5 ms or more
pause:	ld	hl,0
	ld	de,15000
	add	hl,de
	ld	de,1
pau:	or	a
	sbc	hl,de
	jr	nz,pau
	djnz	pause
	ret

; A = pattern of the round for byte HL. Keeps the rest
pattrn:	push	bc
	ld	a,(seed)
	rrca
	rrca
	add	a,l
	rlca
	xor	h
	ld	b,a
	ld	a,(seed)
	xor	b
	pop	bc
	ret

; Registers, as in AGCKTENC. WRMAC counts the ones that never read back
wrmac:	ld	b,8
wrm:	call	wrreg
	call	rdreg
	cp	d
	ret	z
	djnz	wrm
	ld	hl,(errors)
	inc	hl
	ld	(errors),hl
	ret
wrphy:	push	hl
	ld	e,MIREG
	call	wrmac
	pop	hl
	ld	e,MIWR
	call	wr16
phywt:	ld	b,0
	ld	e,MISTAT
phyw:	call	rdreg
	rra
	ret	nc
	djnz	phyw
	ret
; HL = PHY register D
rdphy:	ld	e,MIREG
	call	wrmac
	ld	d,1			; MIIRD
	ld	e,MICMD
	call	wrmac
	call	phywt
	ld	d,0
	ld	e,MICMD
	call	wrmac
	ld	e,MIRD
	call	rdreg
	push	af
	ld	e,MIRD+1
	call	rdreg
	ld	hl,0
	ld	h,a
	pop	af
	ld	l,a
	ret

ecmd:	push	af
	call	cson
	ld	a,c
	call	spi
	pop	af
	call	spi
	jr	csoff
rdreg:	call	selreg
	call	cson
	ld	a,c
	call	spi
	bit	7,e			; MAC or MII: a dummy byte first
	call	nz,spi
	call	spi
	push	af
	call	csoff
	pop	af
	ret
wr16:	ld	d,l
	push	hl
	call	wrreg
	pop	hl
	ld	d,h
	inc	e
wrreg:	call	selreg
	ld	a,c
	or	WCR
	ld	c,a
	ld	a,d
	jr	ecmd
selreg:	ld	a,e
	and	$1F
	ld	c,a
	cp	$1B
	ret	nc			; in every bank
	ld	a,e
	rlca
	rlca
	rlca
	and	3
	ld	hl,bank
	cp	(hl)
	ret	z
	ld	(hl),a
	push	bc
	push	af
	ld	c,BFC+ECON1
	ld	a,3
	call	ecmd
	pop	af
	ld	c,BFS+ECON1
	call	ecmd
	pop	bc
	ret
cson:	in0	a,(PC_DR)
	and	$FB
	jr	csout
csoff:	in0	a,(PC_DR)
	or	4
csout:	out0	(PC_DR),a
	ret
spi:	push	bc
	out0	(SPITSR),a
	ld	b,0
spiw:	in0	a,(SPISR)
	rla
	jr	c,spid
	djnz	spiw
spid:	in0	a,(SPITSR)
	pop	bc
	ret

; Text. RESULT: message HL, then OK or the number of errors
result:	call	print
	ld	hl,(errors)
	ld	a,h
	or	l
	jr	nz,bad
	ld	hl,m_ok
	jr	print
bad:	ld	a,h
	call	hex
	ld	a,l
	call	hex
	ld	hl,m_bad
print:	ld	bc,0
	xor	a
	rst.lil	$18
	ret
newln:	ld	hl,m_nl
	jr	print
hex16:	push	hl
	ld	a,h
	call	hex
	pop	hl
	ld	a,l
hex:	push	af
	rrca
	rrca
	rrca
	rrca
	call	digit
	pop	af
digit:	and	$0F
	add	a,$90
	daa
	adc	a,$40
	daa
char:	rst.lil	$10
	ret

m_title: .db	"Olimex MOD-ENC28J60 on UEXT, SPI at 3 MHz, chip select PC2"
m_nl:	.db	13,10,0
m_none:	.db	"Chip:     NOT FOUND, it answers ",0
m_none2: .db	"h. Is the module in UEXT, the right way round?",13,10,0
m_chip:	.db	"Chip:     ENC28J60, revision ",0
m_buf:	.db	"Buffer:   ",0
m_regs:	.db	"Address:  ",0
m_ok:	.db	"OK",13,10,0
m_bad:	.db	"h ERRORS",13,10,0
m_link:	.db	"Link:     ",0
m_up:	.db	"up",13,10,0
m_down:	.db	"DOWN. Is the network cable in, and the switch on?",13,10,0
m_quiet: .db	"tdfsd:    NO ANSWER. Is a tdfsd with 'ether = ' on this network?",13,10,0
m_found: .db	"tdfsd:    node ",0
m_at:	.db	" at ",0
m_node:	.db	", our node is ",0
m_other: .db	"h other frames seen",13,10,0

helof:	.db	$FF,$FF,$FF,$FF,$FF,$FF	; everybody
ourmac:	.db	$02,$00,$54,$44,$28,$60	; ETHMAC of AGETH.PAR; also in MACTAB
	.db	$88,$B5
	.dw	8			; payload length
	.db	3,0			; HELLO, please answer
	.db	3,2			; version 3, asks for a node
	.dw	$0100
boot:	.db	0,0,0,$A5
	.blkb	34,0

clock:	.dl	0			; where MOS counts
until:	.dl	0
errors:	.dl	0
others:	.dl	0
next:	.dl	0
bank:	.db	0
estat:	.db	0
revid:	.db	0
seed:	.db	0
tries:	.db	0
rxhdr:	.blkb	6,0
frame:	.blkb	BUFLEN,0

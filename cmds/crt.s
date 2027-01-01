; Start and system calls for C programs under TurboDOS (.COM), for SDCC 4.2 or later (sdasz80).
; SDCC passes the first two 16-bit arguments in HL and DE and returns a byte in A; IX belongs to it.
	.module	crt
	.globl	_main, _drv, _free, _blocks, _usr_dh, _days, _hour, _minute, s__DATA, l__DATA
	.area	_CODE
start:	ld	sp,(6)
	ld	hl,#s__DATA		; static data starts at zero
	ld	de,#s__DATA+1
	ld	bc,#l__DATA
	ld	(hl),#0
	ldir
	call	_main
	jp	0
_bdos::	ld	c,l			; u8 bdos(HL fn, DE arg): C-function
	push	ix
	call	5
	pop	ix
	ret
_usrfn:: ld	d,e			; u8 usrfn(HL fn, DE d): T-function 41 to the drive in drv
	ld	a,(_drv)
	ld	e,a
	or	a,#0x10
	ld	b,a
	ld	h,#0
	ld	c,#41
	push	ix
	call	0x50
	pop	ix
	ld	hl,#_usr_dh
	ld	(hl),d
	ret
_localfn:: ld	bc,#41			; u8 localfn(HL): T-function 41 of this machine, L and H as they are
	push	ix
	call	0x50
	pop	ix
	ret
_alloc:: ld	a,(_drv)		; u8 alloc(void): T-function 19 for drv
	ld	e,a
	ld	c,#19
	push	ix
	call	0x50
	pop	ix
	ld	(_free),de
	ld	(_blocks),hl
	ret
_clock:: ld	c,#10			; u8 clock(void): T-function 10
	push	ix
	call	0x50
	pop	ix
	ld	(_days),hl
	ld	hl,#_hour
	ld	(hl),d
	ld	hl,#_minute
	ld	(hl),e
	ret
_tick::	ld	de,#1			; void tick(void): T-function 2
	ld	c,#2
	push	ix
	call	0x50
	pop	ix
	ret
_ready:: ld	a,(_drv)		; u8 ready(void): T-function 21 for drv
	ld	e,a
	ld	d,#0xff
	ld	c,#21
	push	ix
	call	0x50
	pop	ix
	ld	a,l
	ret
_priv::	ld	c,#12			; u8 priv(void): T-function 12, privileged log-on
	push	ix
	call	0x50
	pop	ix
	ld	a,b
	ret
	.area	_HOME
	.area	_INITIALIZER
	.area	_GSINIT
	.area	_GSFINAL
	.area	_DATA
	.area	_INITIALIZED
	.area	_BSEG
	.area	_BSS
	.area	_HEAP
_heap::				; the free memory starts here

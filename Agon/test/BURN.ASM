; BURN.COM: calculates for some seconds without calling TurboDOS, and checks that
; nothing changes its registers, its stack or its memory meanwhile.
; Prints GOOD or BAD. For gate.py (ses).
	.ASSUME ADL=0
	ORG	100h

	ld	(oldsp),sp
	ld	de,0
	ld	(pass),de
main:	ld	bc,1234h	; the other register set
	ld	de,5678h
	ld	hl,9ABCh
	exx
	ld	hl,0C3D5h
	push	hl
	pop	af
	ex	af,af'
	ld	ix,1357h
	ld	iy,2468h
	ld	hl,0
	ld	de,0
	ld	bc,0
loop:	inc	hl		; 64 K times: hl = bc = de
	inc	de
	inc	bc
	ld	a,b
	or	c
	jr	nz,loop
	ld	a,h
	or	l
	or	d
	or	e
	jr	nz,bad
	ld	bc,1357h
	push	ix
	pop	hl
	sbc	hl,bc
	jr	nz,bad
	ld	bc,2468h
	push	iy
	pop	hl
	or	a
	sbc	hl,bc
	jr	nz,bad
	ex	af,af'
	push	af
	pop	hl
	ld	bc,0C3D5h
	or	a
	sbc	hl,bc
	jr	nz,bad
	exx
	push	hl
	push	de
	push	bc
	exx
	pop	hl
	ld	bc,1234h
	or	a
	sbc	hl,bc
	jr	nz,bad1
	pop	hl
	ld	bc,5678h
	or	a
	sbc	hl,bc
	jr	nz,bad1
	pop	hl
	ld	bc,9ABCh
	or	a
	sbc	hl,bc
	jr	nz,bad1
	ld	b,0		; SP reads a table, 256 times
stk:	ld	sp,table
	ld	hl,0
	ld	a,16
stk1:	pop	de
	add	hl,de
	dec	a
	jr	nz,stk1
	ld	de,2195h	; the sum
	or	a
	sbc	hl,de
	jr	nz,bad1
	djnz	stk
	ld	sp,(oldsp)
	ld	hl,(pass)
	inc	hl
	ld	(pass),hl
	ld	a,l
	cp	PASSES
	jp	nz,main
	ld	de,good
	jr	print
bad1:	ld	sp,(oldsp)
bad:	ld	de,wrong
print:	ld	c,9
	jp	5

PASSES:	equ	150
good:	db	"GOOD$"
wrong:	db	"BAD$"
table:	dw	1,2,3,4,5,6,7,8,1111h,1010h,20h,30h,0,0,0,0
oldsp:	dw	0
pass:	dw	0

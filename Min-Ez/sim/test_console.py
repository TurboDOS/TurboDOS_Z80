"""Console driver: random operations, with receive interrupts at random moments.
Usage: test_console.py SEED CALLS
Every character must come out once and in order, unless attention discards it."""
import sys
from ez80 import *
random.seed(int(sys.argv[1])); RUNS=int(sys.argv[2])
from collections import Counter
load('con'); T={sym[n]:n for n in('WAIT','SIGNAL','DELAY','LNKPOL','UNLINK','SETVEC')}
ISR,HD,TL=sym['CONISR'],sym['RXHEAD'],sym['RXTAIL']; ATN=0x1E
fifo=[]; q=[]; iff=0; ei=0; linked=0; popped=[]; rts=1; cts=1; thr=0; sent=[]; cnt=Counter(); rate=.01; ig=0; loaded=0
def inp(p):
    if p==0xC5: return (0x20 if not thr else 0)|((1|(fifo[0][1])) if fifo else 0)
    if p==0xC6: return 16 if cts else 0
    if p==0xC0: return fifo.pop(0)[0]
    raise Exception(hex(p))
def outp(p,v):
    global rts,thr
    if p==0xC4: rts=v>>1&1; assert v&1
    elif p==0xC0 and loaded: assert not thr and cts; sent.append(v); thr=random.randrange(1,60)
port.inp=inp; port.outp=outp
def regs(): return (dict(r),{k:v for k,v in S.u.items()},S.f,S.sp,S.pc)
def isr():
    global q
    cnt['isr']+=1; sv=regs(); S.adl=1; S.sp=0x20E000; S.pc=0x200000|ISR; new=list(fifo)
    while mem[S.pc]!=0xFB or mem[S.pc+1]!=0x5B: step()
    assert bytes(mem[S.pc:S.pc+4])==b'\xFB\x5B\xED\x4D' and S.sp==0x20E000 and not fifo
    assert {k:r[k] for k in r}==sv[0]
    S.adl=0; r.update(sv[0]); S.u.update(sv[1]); S.f,S.sp,S.pc=sv[2:]
    for c,e in new:
        if e: cnt['err']+=1; continue
        if c==ATN: cnt['flush']+=bool(q); cnt['atn']+=1; q=[]
        if len(q)<255: q.append(c)
        else: cnt['lost']+=1
    chk()
def chk():
    h,t=mem[0x200000+HD],mem[0x200000+TL]; b=[mem[0x200000+HD+2+(t+i)%256] for i in range((h-t)%256)]
    assert b==q,(b,q)
def arrive(n=1):
    for _ in range(n):
        if len(fifo)<16 and (rts or ig): fifo.append((ATN if random.random()<.02 else random.randrange(32,127),random.choice((4,8,16)) if random.random()<.02 else 0))
def run(a,poll=False):
    global iff,ei,linked,thr,q
    top=S.sp; push(0xFFFF); S.pc=a
    while S.pc!=0xFFFF:
        assert not S.adl
        if thr: thr-=1
        if random.random()<rate: arrive(random.randrange(1,5))
        if iff and not ei and fifo: isr()
        ei=0; o=mem[0x200000+S.pc]; n=T.get(S.pc)
        if o==0xF3: iff=0
        if o==0xFB: iff=1; ei=1
        if n:
            cnt[n]+=1; hl=rp('hl'); A=0x200000+hl; ret=pop()
            assert fn in(1,2,8,9) or n=='SETVEC','dispatch in E=%d'%fn
            assert iff or n=='SETVEC','interrupts off at '+n
            if n=='SIGNAL': mem[A]=mem[A]+1&255
            elif n=='WAIT':
                mem[A]=mem[A]-1&255
                while mem[A]&128:
                    S.adl=0
                    if random.random()<.5: arrive(random.randrange(1,6))
                    if fifo: isr()
                    assert linked; x=S.ix; run(linked+4,True); assert S.ix==x
            elif n=='LNKPOL': assert not linked; linked=rp('de')
            elif n=='UNLINK': assert linked==hl; linked=0
            elif n=='DELAY': assert hl==0; global cts; cts=random.random()<.8
            for k in 'abcdehl': r[k]=random.randrange(256)    # clobber
            S.pc=ret; continue
        t0=mem[0x200000+TL]; step()
        if mem[0x200000+TL]!=t0: assert not iff; popped.append(q.pop(0)); chk()
    assert S.sp==top
S.sp=0xF000; mem[0x200000+HD]=mem[0x200000+TL]=0; fn=1; iff=0
run(sym['CONINA']); assert mem[0x200000+HD]==mem[0x200000+TL]==0; loaded=1
for i in range(RUNS):
    if i%50==0: rate=random.choice((0,.002,.02,.2)); ig=random.random()<.1; ph=random.random()
    fn=random.choice((0,1,2,10)) if random.random()<ph else random.choice((0,2,10,8,9,3,7,255)); cts=random.random()<.9
    for k in r: r[k]=random.randrange(256)
    S.u.update(hl=0,de=0,bc=0); r['e']=fn; c=r['c']; S.ix=random.randrange(65536); x=S.ix; iff=1; sent.clear(); popped.clear(); q0=list(q); n0=cnt['isr']
    run(sym['CONDRA']); a=r['a']; assert S.ix==x and iff; cnt['E%d'%fn]+=1
    if fn==0 and cnt['isr']==n0: assert a==(255 if q else 0) and (not q or r['c']==q[0]) and q==q0
    if fn==1:
        assert popped==[a],(popped,a); assert len(q)>=64 or rts or cnt['isr']!=n0
    else: assert not popped
    assert sent=={2:[c],10:[c] if a else [],8:[13,10],9:[13,10]}.get(fn,[]),(fn,sent)
    if fn in(3,7,255): assert a==0
    if fn==1: assert not linked
    if not q: assert rts or q0==[] or cnt['isr']!=n0
    chk()
print('ok',dict(cnt))

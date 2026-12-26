"""microSD card: partitions, reads, writes, card changes.
Usage: test_sd.py SEED [sdsc] [v1]   (standard capacity; version 1 card)"""
import sys
from ez80 import *
from devices import *
random.seed(int(sys.argv[1])); P={0x9A:0x10,0x97:0xFF,0x9E:0x20}; delays=0
def inp(p):
    if p==0xBB: return 0x80
    if p==0xBC: return P['rx']
    if p==0xA2: return 0 if card.present else 0x40
    if p==0x96: return 0xFF                        # no serial flash
    return P.get(p,0)
def outp(p,v):
    global delays
    if p==1: delays+=1
    if p==0x9A and v&16 and not P[p]&16: card.desel()
    P[p]=v
    if p==0xBC:
        if card.wr is not None and card.out: P['rx']=card.out.pop(0)
        else: P['rx']=card.xfer(v,P[0x9A]&16,P.get(0xB8,0))
port.inp=inp; port.outp=outp
def pdr(fn,unit,trk=0,sec=0,n=0,dma=0x8000):       # one request, with its packet at 7000
    S.ix=0x7000; mem[0x207000:0x20700E]=bytes([fn,unit,trk&255,trk>>8,sec&255,sec>>8,n,0,0,0,dma&255,dma>>8,0,0]); return call(sym['DSKDRC'])
card=Card(hc='sdsc' not in sys.argv,v1='v1' in sys.argv)
def mk(c,sl=5,par=True,base=0x12345):
    m=bytearray(512); m[510:]=b'\x55\xAA'; pt=[(0x0C,2048,60000)]
    if par: pt.append((0x52,70001,0x4000))
    if sl: pt.append((0x2E,base,sl*0x4000+(300 if sl<8 else 0)))
    for i,(t,l,n) in enumerate(pt): m[0x1BE+16*i+4]=t; m[0x1C6+16*i:0x1CE+16*i]=l.to_bytes(4,'little')+n.to_bytes(4,'little')
    c.m[0]=bytes(m); e=b'\xE5'*512
    if par: c.m[70001]=e
    for i in range(sl): 
        if i!=1: c.m[base+i*0x4000+32]=e
mk(card)
load('disk'); call(0x100)
assert [pdr(3,u) for u in range(10)]==[255,255,0,255,255,255,0,0,0,0]
for u in (0,1): assert pdr(2,u); a=0x200000|mem[0x20700C]|mem[0x20700D]<<8; print(mem[a:a+11].hex())
B52=70001; B2E=0x12345; st={}
for it in range(300):
    u=random.choice((0,1,3,4,5)); t=random.choice((0,1,2,1023,random.randrange(1024))); s_=random.randrange(16); n=random.randrange(1,min(16-s_,8)+1)
    l=(B52 if u==0 else B2E+(u-1)*0x4000)+t*16+s_
    if random.random()<.5:
        d=bytes(random.randrange(256) for _ in range(512*n)); mem[0x208000:0x208000+len(d)]=d; assert pdr(1,u,t,s_,n)==0
        for i in range(n): st[l+i]=d[i*512:i*512+512]
    else:
        mem[0x208000:0x208000+4096]=bytes(4096); assert pdr(0,u,t,s_,n)==0
        for i in range(n): assert bytes(mem[0x208000+i*512:0x208200+i*512])==card.sec(l+i)
for l,d in st.items(): assert card.sec(l)==d
assert set(card.log)==set(st)
assert pdr(0,1,1024,0,1)==255 and pdr(0,1,0,16,1)==255
card.present=0; assert pdr(3,0)==0 and pdr(0,1,3,0,1)==255
old=card; card=Card(); mk(card,9,False); assert [pdr(3,u) for u in range(10)]==[0,255,0]+[255]*6+[0]
card=Card(); assert pdr(0,1,3,0,1)==255; assert pdr(3,1)==0; assert card.log==[]   # swapped unseen, no MBR
card=Card(); mk(card,2); print([pdr(3,u) for u in range(10)]); print('ok',delays)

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
# FAT partitions: units 10H to 13H
def fat(c,parts):
    m=bytearray(512); m[510:]=b'\x55\xAA'
    for i,(t,l,n,good) in enumerate(parts):
        m[0x1BE+16*i+4]=t; m[0x1C6+16*i:0x1CE+16*i]=l.to_bytes(4,'little')+n.to_bytes(4,'little')
        b=bytearray(random.randbytes(512)); b[11:13]=b'\0\2'; b[22:24]=b'\x20\0'; b[510:]=b'\x55\xAA'
        if good==1: b[510]=0
        if good==2: b[12]=4                            # 1024-byte sectors
        if good==3: b[22]=0                            # FAT32
        c.m[l]=b'\xE5'*512 if t==0x52 else bytes(b)
    c.m[0]=bytes(m)
F=[(6,0x1F3FF,4194000,0),(0x52,70001,0x4000,0),(0x0E,0x7FFF1,65,0),(1,2048,300,0)]
units=lambda: [pdr(3,u) for u in range(0x10,0x15)]
card=Card(); assert pdr(3,0)==0                        # swapped: the first access sets it up
fat(card,F); pdr(0,0); assert units()==[255,255,255,0,0]; assert [pdr(3,u) for u in range(10)]==[255]+[0]*9
assert pdr(2,0x10); a=0x200000|mem[0x20700C]|mem[0x20700D]<<8; print(mem[a:a+11].hex())
assert mem[a+4]==2 and mem[a+5]==0 and mem[a+6]==1     # 512 bytes, 256 sectors per track
st={0:card.sec(0)}
for it in range(300):
    u=random.randrange(3); t_,b,z,_=[F[0],F[2],F[3]][u]; x=random.choice((0,1,255,256,65530,65535,65536,z-1,random.randrange(z)))
    if x>=z: x=z-1
    n=random.randrange(1,min(z-x,256-(x&255),8)+1)
    if random.random()<.5:
        d=random.randbytes(512*n); mem[0x208000:0x208000+len(d)]=d; assert pdr(1,0x10+u,x>>8,x&255,n)==0
        for i in range(n): st[b+x+i]=d[i*512:i*512+512]
    else:
        mem[0x208000:0x208000+4096]=bytes(4096); assert pdr(0,0x10+u,x>>8,x&255,n)==0
        for i in range(n): assert bytes(mem[0x208000+i*512:0x208200+i*512])==card.sec(b+x+i)
for l,d in st.items(): assert card.sec(l)==d
assert set(card.log)<=set(st)
for u,z in ((0x10,4194000),(0x11,65),(0x12,300)):      # nothing past the end
    k=len(card.log); assert pdr(1,u,z>>8,z&255,1)==255 and pdr(1,u,(z>>8)+1,z&255,1)==255 and pdr(1,u,0xFFFF,255,1)==255 and len(card.log)==k
for good in (1,2,3):
    card.present=0; pdr(3,0); card=Card(); fat(card,[(4,63,5000,good),(6,9000,5000,0),(0x0C,20000,900,0),(0x0E,30000,900,0)]); pdr(0,0); assert units()==[0,255,255,0,0]
card.present=0; pdr(3,0); card=Card(); mk(card,2); print([pdr(3,u) for u in range(10)]); print('ok',delays)

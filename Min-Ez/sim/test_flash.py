"""Serial flash: random reads and writes with the delayed writing to the chips.
Usage: test_flash.py SEED [one]      (one = only the first chip answers)"""
import sys
from ez80 import *
from devices import *
random.seed(int(sys.argv[1]))
c0,c1=Chip(),Chip(); P={0x96:0,0x97:0xFF,0x9E:0x20,0x9F:0,0x9A:0x10,0xA2:0x40}; delays=0; last=15
def inp(p):                                    # port B: a chip on each half; no SD card
    if p==0x96:
        if P[0x97]==0: return P[0x96]
        lo=c0.out if c0.out is not None else 15; hi=c1.out if c1.out is not None else 15
        if c1.dead: hi=last
        if c0.dead and P[0x97]: return 0xFF
        return hi<<4|lo
    return P.get(p,0)
def outp(p,v):
    global delays,last
    old=P.get(p); P[p]=v
    if p==0x96: last=v>>4
    if p==1: delays+=1
    if p==0x9E:
        d=P[0x96]; o=P[0x97]==0
        for c,n in((c0,d&15),(c1,d>>4)):
            c.sel(v>>5&1)
            if v&~old&0x40: c.clk(n,o)
            if old&~v&0x40: c.fall()
port.inp=inp; port.outp=outp
UNITS={0:('A',0),1:('B',0),2:('D',0),3:('D',1),4:('A',1)}      # RAM disk, ROM disk, P:, O:, MRAM
def pdr(fn,unit,trk=0,sec=0,n=0,dma=0x8000):       # one request, with its packet at 7000
    d,u=UNITS[unit]; S.ix=0x7000; mem[0x207000:0x20700E]=bytes([fn,u,trk&255,trk>>8,sec&255,sec>>8,n,0,0,0,dma&255,dma>>8,0,0]); return call(sym['DSKDR'+d])
def setw(n,v): a=0x200000+sym[n]; mem[a]=v&255; mem[a+1]=v>>8
for i in range(0x8000,0x40000): mem[i]=random.randrange(256)
rom=bytes(mem[0x8000:0x40000])
for i in range(256): mem[(0x218000 if 'one' in sys.argv else 0x21A000)+i*32]=0xE5                     # CP/M's RAM disk directory
one='one' in sys.argv; c1.dead=one
def fm(c,a,b): c.m[a>>12]=bytearray(b*4096)
for a in range(0,0x6000 if one else 0x3000,4096):
    fm(c0,a,b'\xE5' if one else b'\x55')
    if one: fm(c1,a,b'\0')
    else: fm(c0,a,bytes([0x55])); fm(c1,a,bytes([0xEE])); fm(c0,a+0x400000,bytes([0x55])); fm(c1,a+0x400000,bytes([0xEE]))
P[0xA8]=0x20;P[0xA9]=0x3F;P[0xAA]=8; mem[0x200050:0x200057]=b'TD'+bytes([6,(243 if one else 242),0,255,0])
load('disk'); call(0x100); print('init steps',S.st)
rb=0x218000 if 'one' in sys.argv else 0x21A000
print('ready',[pdr(3,u) for u in range(5)])
for u in range(4):
    if pdr(2,u): a=0x200000|mem[0x20700C]|mem[0x20700D]<<8; print('DST',u,mem[a:a+11].hex())
def P_(rec): return rec//128,rec%128
def putm(b,a=0x8000): mem[0x200000+a:0x200000+a+len(b)]=b
def getm(n,a=0x8000): return bytes(mem[0x200000+a:0x200000+a+n])
# RAM + SF model
ram={}; sf={2:{}} if one else {2:{},3:{}}; hot={2:[0,1,2,500,1023],3:[0,3,511,1023]}
nblk=236 if one else 235
end=nblk*64; t,s_=P_(end); assert pdr(0,0,t,s_,1)==255; t,s_=P_(end-1); assert pdr(0,0,t,s_,1)==0
tick=100; steps=[]; nr=nw=0; ef=0
for it in range(250):
    u=random.choice((0,2,2,2 if one else 3)); wrt=random.random()<.5
    if u: b=random.choice(hot[u]) if random.random()<.85 else random.randrange(1024)
    else: b=random.randrange(nblk)
    s0=random.randrange(64); n=random.choice((1,8,16)); n=min(n,(nblk if u==0 else 1024)*64-b*64-s0); rec=b*64+s0; t,s_=P_(rec); d=ram if u==0 else sf[u]
    n=min(n,128-s_)
    if wrt:
        data=bytes(random.randrange(256) for _ in range(n*128))
        if random.random()<.2: data=b'\xff'*(n*128)
        putm(data); assert pdr(1,u,t,s_,n)==0; nw+=1
        for i in range(n): d[rec+i]=data[i*128:i*128+128]
    else:
        putm(b'\xAA'*(n*128)); assert pdr(0,u,t,s_,n)==0; nr+=1
        for i in range(n):
            e=d.get(rec+i)
            if e is not None: assert getm(128,0x8000+i*128)==e,(it,u,rec+i)
    steps.append(S.st); tick+=random.choice((1,5,40)); setw('TICCNT',tick&0xFFFF); d0=delays; call(sym['POLL']); assert delays==d0
for _ in range(6): tick+=40; setw('TICCNT',tick&0xFFFF); call(sym['POLL'])
def logical(a):
    if one: return c0.rd(a)
def logical2(a):                                                   # as the BIOS stores it
    x,y=c0.rd(a//2),c1.rd(a//2)
    return (y>>4<<4|x>>4) if a%2==0 else ((y&15)<<4|x&15)
for u in sf:
    for rec,e in sf[u].items():
        base=rec*128+(0x800000 if u==3 else 0)
        for i in range(0,128,7): assert (c0.rd(base+i) if one else logical2(base+i))==e[i],(u,rec,i)
for rec,e in ram.items(): assert bytes(mem[rb+rec*128:rb+rec*128+128])==e
assert one or c0.log==c1.log
print('ok reads',nr,'writes',nw,'erases',sum(x[0]=='E' for x in c0.log),'programs',sum(x[0]=='P' for x in c0.log),'max steps',max(steps),'delays',delays)

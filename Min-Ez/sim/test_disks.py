"""RAM disk, ROM disk, MRAM and a short test of the serial flash.
Usage: test_disks.py K F [good|bad|none|swap]
K = RAM in units of 512 KB, F = flash chips; what CP/M left behind: good = a file
that ends at the last usable block, bad = one block further (the disk must not be
ready), none = no parameters, swap = chip selects the other way round."""
import sys
from ez80 import *
from devices import *
k,f=int(sys.argv[1]),int(sys.argv[2]); what=(sys.argv+['good'])[3]; random.seed(k*10+f)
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


def cpm(k,nsf):                      # BIOS V1.4: (BSH,DSM,DRM,start,end) for k*512K RAM
    start=0x213A63+3*(0,4096,8192)[nsf]
    bsh,dsm,drm={1:(4,(512-64)//2-1,63),2:(5,(1024-64)//4-1,127),4:(6,(2048-64)//8-1,255),5:(6,(2560-64)//8-1,255),8:(6,(4096-64)//8-1,511)}[k]
    bls=128<<bsh; st=(start+bls-1)//bls*bls; n=0; hl=st
    while hl&0xFFFF or hl>>16!=0x21: hl-=bls if hl&0xFFFF else 0; n+=1
    dsm-=n; end=0x200000+k*0x80000
    assert st+(dsm+1)*bls==end,(k,nsf,hex(st),dsm,hex(end))
    return bsh,dsm,drm,st,end
for i in range(0x8000,0x40000): mem[i]=random.randrange(256)
bsh,dsm,drm,st,end=cpm(k,f); bls=128<<bsh
P[0xA8]=0x20; P[0xAA]=8
n0=1 if k<4 else 4
if k==5 and what=='swap': n0=1
P[0xA9]=0x20+n0*8-1; 
if k>n0: P[0xAB]=0x20+n0*8; P[0xAC]=0x20+k*8-1; P[0xAD]=8
for a in range(st,end): pass
for a in range(st,st+(drm+1)*32): mem[a]=0xE5
if what!='none': mem[0x200050:0x200057]=b'DT'[::-1]+bytes([bsh,dsm&255,dsm>>8,drm&255,drm>>8])
c1.dead=f<2; c0.dead=f<1
def fm(c,a,b): c.m[a>>12]=bytearray(b*4096)
for a in range(0,0x6000,4096):
    if f==1: fm(c0,a,b'\xE5')
    if f==2:
        for o in (0,0x400000): fm(c0,a+o,b'\x55'); fm(c1,a+o,b'\xEE')
top=dsm+1-65536//bls; w2=dsm>255
def ent(blocks):
    e=bytes([0])+b'FILE    COM'+bytes(4); pt=b''.join(bytes([b&255,b>>8]) if w2 else bytes([b]) for b in blocks); mem[st+64:st+96]=(e+pt).ljust(32,b'\0')
if what=='good': ent([5,top-1])
if what=='bad': ent([5,top])
mem[0x210000:0x210005]=b'\x3CeZ\xA5\x01'
before=bytes(mem[st:end])
load('disk'); call(0x100)
rdy=[pdr(3,u) for u in range(4)]
assert bytes(mem[0x210000:0x210005])==b'\x3CeZ\xA5\x01','marker'; assert bytes(mem[st:end])==before,'RAM disk changed at start'
want=[0 if what in('none','bad') else 255,255,255 if f and what!='none' else 0,255 if f==2 and what!='none' else 0]
assert rdy==want,(rdy,want)
if what in('none','bad'): print(k,f,what,'ok',rdy); sys.exit()
assert pdr(2,0); a=0x200000|mem[0x20700C]|mem[0x20700D]<<8; d=bytes(mem[a:a+11]); D=[d[0],d[1]|d[2]<<8,d[3],d[4],d[5]|d[6]<<8,d[7]|d[8]<<8,d[9]]
assert D==[0x80|bsh,top,(drm+1)*32//bls,0,128,-(-top*bls//16384),0],D
def put(b): mem[0x208000:0x208000+len(b)]=b
recs=top*bls//128; seen={}
for rec in [0,1,recs-8,recs-1]+[random.randrange(recs-8) for _ in range(60)]:
    n=min(random.choice((1,4,8)),128-rec%128,recs-rec); data=bytes(random.randrange(256) for _ in range(n*128)); put(data)
    assert pdr(1,0,rec//128,rec%128,n)==0
    assert bytes(mem[st+rec*128:st+(rec+n)*128])==data; put(bytes(n*128)); assert pdr(0,0,rec//128,rec%128,n)==0 and bytes(mem[0x208000:0x208000+n*128])==data
assert bytes(mem[end-65536:end])==before[-65536:],'program bank touched'
assert pdr(1,0,recs//128,recs%128,1)==255
if f:
    for u in ((2,3) if f==2 else (2,)):
        for i in range(3):
            t=random.randrange(6,512); data=bytes(random.randrange(256) for _ in range(1024)); put(data); assert pdr(1,u,t,8,8)==0; put(bytes(1024)); assert pdr(0,u,t,8,8)==0 and bytes(mem[0x208000:0x208400])==data
    ram=bytes(mem[st:st+4096]); assert bytes(mem[0x210000:0x210005])==b'\x3CeZ\xA5\x01'
rom=bytes(mem[0x8000:0x40000]); gm=lambda n:bytes(mem[0x208000:0x208000+n*128])
for rec in [0,15,16,1791]+[random.randrange(1784) for _ in range(40)]:
    n=min(random.choice((1,4,8)),128-rec%128,1792-rec); put(b'x'*1024); assert pdr(0,1,rec//128,rec%128,n)==0; assert gm(n)==rom[rec*128:(rec+n)*128] and gm(8)[n*128:]==b'x'*(1024-n*128)
for rec in (0,3,16,1791): assert pdr(1,1,rec//128,rec%128,1)==255
assert bytes(mem[0x8000:0x40000])==rom and pdr(0,1,14,0,1)==255 and pdr(4,1)==255 and pdr(4,0)==255
for i in range(0xD00000,0xF00000,4096): mem[i]=i>>12&255
lo=bytes(mem[0xCFF000:0xD00000]); hi=bytes(mem[0xF00000:0xF01000])
for rec in [0,16383,16376]+[random.randrange(16376) for _ in range(60)]:
    n=min(random.choice((1,4,8)),128-rec%128); data=bytes(random.randrange(256) for _ in range(n*128)); put(data); assert pdr(1,4,rec//128,rec%128,n)==0
    a=0xD00000+rec*128; assert bytes(mem[a:a+n*128])==data; put(bytes(1024)); assert pdr(0,4,rec//128,rec%128,n)==0 and gm(n)==data
whole=bytes(mem)
for u in (0,1,4):
    for t,s_,n in ((128 if u==4 else 255,0,1),(256,0,1),(255,127,1),(0,128,1),(0,127,2),(0,255,255),(0,0x100,1),(1,200,1)): assert pdr(1,u,t,s_,n)==255,(u,t,s_,n); assert pdr(0,u,t,s_,n)==255
    assert pdr(1,u,0,5,0)==(255 if u==1 else 0)
mem2=bytes(mem); d=[i for i in range(len(whole)) if whole[i]!=mem2[i] and not 0x200000<=i<0x210000] if whole[0x210000:]!=mem2[0x210000:] or whole[:0x200000]!=mem2[:0x200000] else []; assert not d,hex(d[0])
assert pdr(4,4,127)==0 and bytes(mem[0xEFC000:0xF00000])==b'\xE5'*16384 and mem[0xEFBFFF]!=0xE5 and bytes(mem[0xF00000:0xF01000])==hi and pdr(4,4,128)==255 and pdr(4,4,0)==0 and bytes(mem[0xCFF000:0xD00000])==lo and mem[0xD04000]!=0xE5
assert pdr(3,4)==255 and pdr(3,1)==255 and pdr(2,4)==255
print(k,f,what,'ok: ',D)

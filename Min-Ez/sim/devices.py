"""The serial flash chips (SST26VF064B, four-bit mode) and the SD card (SPI), as
the drivers see them at the port pins."""
class Chip:                                   # SST26VF064B in SQI mode, one nibble per clock
    def __init__(s): s.m={}; s.wel=0; s.busy=0; s.ce=1; s.out=None; s.log=[]; s.dead=False
    def rd(s,a): return s.m.get(a>>12,FF)[a&4095]
    def sel(s,ce):
        if s.ce and not ce: s.n=[]; s.out=None
        if not s.ce and ce: s.done()
        s.ce=ce
    def done(s):
        n=s.n; s.out=None
        if len(n)<2: return
        c=n[0]<<4|n[1]
        if s.busy and c!=5: raise Exception('command %02X while busy'%c)
        if c==6: assert len(n)==2; s.wel=1
        elif c in(0x20,2):
            assert s.wel,'no WREN'; s.wel=0; b=[n[i]<<4|n[i+1] for i in range(2,len(n)-1,2)]; assert len(n)%2==0
            a=b[0]<<16|b[1]<<8|b[2]
            if c==0x20: assert len(b)==3; s.m.pop(a>>12,None); s.log.append(('E',a)); s.busy=40
            else:
                assert len(b)==259 and a&255==0,(len(b),hex(a)); p=s.m.setdefault(a>>12,bytearray(FF)); s.log.append(('P',a)); s.busy=5
                for i,x in enumerate(b[3:]): p[(a&4095)+i]&=x
    def clk(s,nib,isout):                     # rising edge: latch input
        if s.ce: return
        k=len(s.n); c=(s.n[0]<<4|s.n[1]) if k>=2 else None
        lat={0x0B:14,5:4,0xAF:4}.get(c)
        if lat and k>=lat: s.n.append(0); return
        assert isout or (lat and k>=lat-6),('input needed',c,k); s.n.append(nib)
    def fall(s):                              # falling edge: chip shifts out
        if s.ce or len(s.n)<2: return
        c=s.n[0]<<4|s.n[1]; k=len(s.n)
        if c==0x0B and k>=14:
            i=k-14; a=(sum(x<<(20-4*j) for j,x in enumerate(s.n[2:8]))+i//2)&0x7FFFFF; b=s.rd(a)
        elif c==5 and k>=4: i=k-4; b=0x81 if s.busy else 0; s.busy=max(0,s.busy-(i%2))
        elif c==0xAF and k>=4: i=k-4; b=(0xBF,0x26,0x43)[(i//2)%3]
        else: return
        s.out=b>>4 if i%2==0 else b&15
FF=bytes([255])*4096
FF=bytes([255])*4096

class Card:
    def __init__(c,hc=True,v1=False): c.hc=hc;c.v1=v1;c.m={};c.out=[];c.cmd=[];c.st='pre';c.acmd=0;c.n41=0;c.wr=None;c.clk=0;c.busy=0;c.present=1;c.log=[]
    def sec(c,l): return bytes(c.m.get(l,b'\x99'*512))
    def desel(c): c.out=[];c.cmd=[]; c.wr=None
    def xfer(c,b,cs,brg):
        if cs: c.clk+=8; return 255
        if not c.present: return 255
        if c.st in('pre',) and c.clk<74: return 255
        if c.busy: c.busy-=1; return 0
        if c.wr is not None:
            if c.wr[1] is None:
                if b==0xFE: c.wr[1]=bytearray()
                return 255
            c.wr[1].append(b)
            if len(c.wr[1])==514: c.m[c.wr[0]]=bytes(c.wr[1][:512]); c.log.append(c.wr[0]); c.wr=None; c.out=[0xE5]; c.busy_next=1
            return 255
        if c.out:
            v=c.out.pop(0)
            if v==0xE5 and getattr(c,'busy_next',0): c.busy=20; c.busy_next=0
            return v
        if c.cmd or b&0xC0==0x40:
            c.cmd.append(b)
            if len(c.cmd)==6: q=c.cmd; c.cmd=[]; c.do(q[0]&63,int.from_bytes(bytes(q[1:5]),'big'),q[5],brg)
        return 255
    def do(c,n,a,crc,brg):
        idle=1 if c.st!='rdy' else 0; ac=c.acmd; c.acmd=0; R=lambda *x: c.out.extend([255,*x])
        if c.st!='rdy': assert brg>=63,'too fast'
        if n==0: assert crc==0x95; c.st='idle'; c.n41=0; return R(1)
        if c.st=='pre': return
        if n==8:
            if c.v1: return R(5)
            assert crc==0x87; return R(idle,0,0,a>>8&15,a&255)
        if n==55: c.acmd=1; return R(idle)
        if n==41 and ac:
            c.n41+=1
            if c.n41>5 and (not c.hc or a>>30&1): c.st='rdy'
            return R(0 if c.st=='rdy' else 1)
        if n==59: return R(idle)
        if n==58: return R(idle,0xC0 if c.hc else 0x80,0xFF,0x80,0)
        if n==16: assert a==512; return R(0)
        if n==13: return R(0,0)
        if c.st!='rdy': return R(5)
        l=a if c.hc else a//512; assert c.hc or a%512==0
        if n==17: return R(0,255,255,255,0xFE,*c.sec(l),1,2)
        if n==24: R(0); c.wr=[l,None]; c.wrw=1; return
        R(4)

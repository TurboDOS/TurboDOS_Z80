"""A small eZ80 simulator for the Min-eZ drivers: the instructions that they
use, in Z80 and ADL mode, and 16 MB of memory. Anything else stops the test.
No timing, and no interrupts of its own (test_console.py adds them).

Usage: load('name') reads name.com and name.sym, port.inp and port.outp are the
devices, call(address) runs a Z80-mode routine of bank 0 until it returns."""
import random, re, sys

mem=bytearray(1<<24)
sym={}
class port:                                    # replaced by the tests
    inp=staticmethod(lambda p: 0)
    outp=staticmethod(lambda p,v: None)
def load(name):
    com=open(name+'.com','rb').read(); mem[0x200100:0x200100+len(com)]=com
    sym.update((m[1],int(m[0],16)) for m in re.findall(r'([0-9A-F]{4})\s+([A-Z][A-Z0-9.@]*)',open(name+'.sym',errors='replace').read()))
r=dict(a=0,b=0,c=0,d=0,e=0,h=0,l=0); R='bcdehl*a'
class M: pass
S=M(); S.pc=0;S.sp=0;S.ix=0;S.adl=0;S.f=0; S.u=dict(hl=0,de=0,bc=0); S.st=0; MB=0x20
def ad(x,l=None): return (x&0xFFFFFF) if (S.adl if l is None else l) else MB<<16|x&0xFFFF
def rp(n): return r[n[0]]<<8|r[n[1]]|(S.u[n]<<16 if S.adl else 0)
def wp(n,v): r[n[0]]=v>>8&255; r[n[1]]=v&255; S.u[n]=v>>16&255 if S.adl else 0
def fe():
    v=mem[ad(S.pc)]; S.pc+=1; return v
def fw(): a=fe(); a|=fe()<<8; return a|(fe()<<16 if S.adl else 0)
def g(i): return mem[ad(rp('hl'))] if i==6 else r[R[i]]
def s(i,v):
    v&=255
    if i==6:
        a=ad(rp('hl')); assert a>=0x200000,hex(a); mem[a]=v
    else: r[R[i]]=v
C,Z,SG=1,2,4
def szc(v,c): S.f=(C if c else 0)|(Z if v&255==0 else 0)|(SG if v&128 else 0)
def push(v): S.sp-=2; mem[ad(S.sp)]=v&255; mem[ad(S.sp+1)]=v>>8&255
def pop(): v=mem[ad(S.sp)]|mem[ad(S.sp+1)]<<8; S.sp+=2; return v
def alu(o,v):
    a=r['a']; c=S.f&C
    if o==0 or o==1: t=a+v+(c if o==1 else 0); r['a']=t&255; szc(t,t>255)
    elif o in(2,3,7):
        t=a-v-(c if o==3 else 0); szc(t,t<0)
        if o!=7: r['a']=t&255
    else: r['a']=(a&v,a^v,a|v)[o-4]; szc(r['a'],0)
def cc(n): return [not S.f&Z,S.f&Z,not S.f&C,S.f&C,1,1,not S.f&SG,S.f&SG][n]
RP=('bc','de','hl')
def step():
    S.st+=1; o=fe()
    if o==0x5B:                                # .LIL
        o=fe()
        if o==0xC3: a=fe()|fe()<<8|fe()<<16; S.adl=1; S.pc=a; return
        assert (o,fe())==(0xED,0xB0); h,d,n=[S.u[x]<<16|r[x[0]]<<8|r[x[1]] for x in('hl','de','bc')]
        assert S.adl
        while 1:
            assert d>=0x200000,'write below RAM '+hex(d); mem[d]=mem[h]; h+=1;d+=1;n=(n-1)&0xFFFFFF
            if not n: break
        wp('hl',h);wp('de',d);wp('bc',0); return
    if o==0x40 and S.adl: assert fe()==0xC3; a=fe()|fe()<<8; S.adl=0; S.pc=a; return
    if 0x40<=o<0x80: assert o!=0x76,'HALT'; s(o>>3&7,g(o&7)); return
    if 0x80<=o<0xC0: alu(o>>3&7,g(o&7)); return
    x,y,z=o>>6,o>>3&7,o&7
    if x==0:
        if o==0: return
        if o==0x10:
            e=fe(); r['b']=r['b']-1&255
            if r['b']: S.pc+=(e^128)-128
            return
        if o==0x18 or z==0 and y>=4:
            e=fe()
            if o==0x18 or cc(y-4): S.pc+=(e^128)-128
            return
        if z==1:
            if y&1 and S.adl: wp('hl',rp('hl')+rp(RP[y>>1])&0xFFFFFF)
            elif y&1: t=(rp('hl')+(rp(RP[y>>1])))&0x1FFFF; S.f=S.f&~C|(t>>16); wp('hl',t&0xFFFF)
            else:
                v=fw()
                if y==6: S.sp=v
                else: wp(RP[y>>1],v)
            return
        if z==2:
            if o==0x0A: r['a']=mem[ad(rp('bc'))]; return
            if o==0x1A: r['a']=mem[ad(rp('de'))]; return
            if o==0x02: mem[ad(rp('bc'))]=r['a']; return
            if o==0x12: mem[ad(rp('de'))]=r['a']; return
            a=fw()
            if o==0x22: wr(a,rp('hl'))
            elif o==0x2A: wp('hl',rw(a))
            elif o==0x32: mem[ad(a)]=r['a']
            else: r['a']=mem[ad(a)]
            return
        if z==3: n=RP[y>>1]; wp(n,rp(n)+(-1 if y&1 else 1)); return
        if z in(4,5): v=g(y)+(1 if z==4 else -1); s(y,v); c=S.f&C; szc(v,c); return
        if z==6: s(y,fe()); return
        a=r['a'];c=S.f&C
        if y==0: r['a']=(a<<1|a>>7)&255; n=a>>7
        elif y==1: r['a']=a>>1|(a&1)<<7; n=a&1
        elif y==2: r['a']=(a<<1|c)&255; n=a>>7
        elif y==3: r['a']=a>>1|c<<7; n=a&1
        elif y==5: r['a']=a^255; return
        elif y==4:
            t=a+(6 if a&15>9 else 0); t+=0x60 if a>0x99 or c else 0; r['a']=t&255; szc(t,a>0x99 or c); return
        elif y==6: n=1
        else: raise Exception(hex(o))
        S.f=S.f&~C|n; return
    if z==0:
        if cc(y): S.pc=pop()
        return
    if o==0xC9: S.pc=pop(); return
    if o==0xEB: a,b=rp('hl'),rp('de'); wp('hl',b); wp('de',a); return
    if o==0xE9: S.pc=rp('hl'); return
    if z==1 and not y&1:
        v=pop()
        if y==6: r['a']=v>>8; S.f=v&255
        else: wp(RP[y>>1],v)
        return
    if z==5 and not y&1: push(r['a']<<8|S.f if y==6 else rp(RP[y>>1])); return
    if o==0xC3 or z==2:
        a=fw()
        if o==0xC3 or cc(y): S.pc=a
        return
    if o==0xCD or z==4:
        a=fw()
        if o==0xCD or cc(y): push(S.pc); S.pc=a
        return
    if z==6: alu(y,fe()); return
    if o in(0xF3,0xFB): return
    if o==0xD3: port.outp(fe(),r['a']); return
    if o==0xCB:
        q=fe(); y,z=q>>3&7,q&7; v=g(z); w=q>>6
        if w==1: S.f=S.f&C|(0 if v>>y&1 else Z); return
        if w==2: s(z,v&~(1<<y)); return
        if w==3: s(z,v|1<<y); return
        c=S.f&C
        if y==3: t=v>>1|c<<7; n=v&1
        elif y==2: t=(v<<1|c)&255; n=v>>7
        elif y==4: t=v<<1&255; n=v>>7
        elif y==7: t=v>>1; n=v&1
        else: raise Exception('CB%02X'%q)
        s(z,t); szc(t,n); return
    if o==0xED:
        q=fe(); y=q>>3&7
        if q==0x6E: r['a']=MB; return
        if q in(0x44,): v=-r['a']; r['a']=v&255; szc(v,v&255); return
        if q&0xC7==0: v=port.inp(fe()); s(y,v); szc(v,S.f&C); return
        if q&0xC7==1: port.outp(fe(),g(y)); return
        if q&0xCF==0x42: t=(rp('hl')&0xFFFF)-(rp(RP[y>>1])&0xFFFF)-(S.f&C); wp('hl',t&0xFFFF); S.f=(C if t<0 else 0)|(Z if not t&0xFFFF else 0); return
        if q&0xC7==0x43:
            a=fw()
            if y>>1==3:
                if y&1: S.sp=rw(a)
                else: wr(a,S.sp)
                return
            n=RP[y>>1]
            if y&1: wp(n,rw(a))
            else: wr(a,rp(n))
            return
        if q==0xB0:
            while 1:
                mem[ad(rp('de'))]=mem[ad(rp('hl'))]; wp('hl',rp('hl')+1); wp('de',rp('de')+1); wp('bc',(rp('bc')-1)&0xFFFF)
                if not rp('bc'): return
        if q&0xCF==0x4A: t=rp('hl')+rp(RP[y>>1])+(S.f&C); wp('hl',t&0xFFFF); S.f=(C if t>65535 else 0)|(Z if not t&0xFFFF else 0); return
        raise Exception('ED%02X'%q)
    if o==0xDD:
        q=fe(); d=(fe()^128)-128; a=ad(S.ix+d)
        if q&0xC7==0x46: s(q>>3&7,mem[a])
        elif q&0xF8==0x70: mem[a]=g(q&7)
        elif q&0xC7==0x86: alu(q>>3&7,mem[a])
        else: raise Exception('DD%02X'%q)
        return
    raise Exception('op %02X at %04X'%(o,S.pc-1))
def rw(a): a=ad(a); return mem[a]|mem[a+1]<<8|(mem[a+2]<<16 if S.adl else 0)
def wr(a,v):
    a=ad(a); mem[a]=v&255; mem[a+1]=v>>8&255
    if S.adl: mem[a+2]=v>>16&255
def call(a):
    S.sp=0xF000; push(0); S.pc=a; S.st=0
    while S.pc:
        step()
        if S.st>5000000: raise Exception('does not return, now at %04X'%S.pc)
    return r['a']
def B(n): return 0x200000+sym[n]
def setw(n,v): mem[B(n)]=v&255; mem[B(n)+1]=v>>8

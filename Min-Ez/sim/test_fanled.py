"""Line editor FANLED: random keys, compared with a model of the line and screen.
Usage: test_fanled.py SEED LINES [nomem]
nomem: ALLOC has no memory, so there is no ^R and ^Y."""
import sys
from ez80 import *
random.seed(int(sys.argv[1])); LINES=int(sys.argv[2]); NOMEM='nomem' in sys.argv
load('fan'); T={sym[n]:n for n in('ALLOC','CONIN','CONOUT','ECHO')}
CMD,PROG,POOL=0xC000,0xB000,0xD000                  # command line, buffer of a program, pool
keys=[]; screen={}; col=0; beeps=0; allocs=0; ended=0
def wide(c): return 1 if c>=32 else 2
def show(s): return ''.join(chr(c) if c>=32 else '^'+chr(c+64) for c in s)
class Model:
    def __init__(m,size,kill,last): m.s=[]; m.c=0; m.size=size; m.kill=kill; m.last=last; m.beep=0
    def ins(m,t):
        if len(m.s)+len(t)>m.size: m.beep+=1
        else: m.s[m.c:m.c]=t; m.c+=len(t)
    def cut(m,a,b):
        if a<b:
            if not NOMEM: m.kill=m.s[a:b]
            del m.s[a:b]; m.c=a
    def key(m,k):
        n=len(m.s)
        if k=='home': m.c=0
        elif k=='end': m.c=n
        elif k=='left': m.c=max(0,m.c-1)
        elif k=='right': m.c=min(n,m.c+1)
        elif k=='delb':
            if m.c: m.c-=1; del m.s[m.c]
        elif k=='delf': del m.s[m.c:m.c+1]
        elif k=='killf': m.cut(m.c,n)
        elif k=='killb': m.cut(0,m.c)
        elif k=='killa': m.cut(0,n)
        elif k=='yank':
            if m.kill: m.ins(m.kill)
        elif k=='recall':
            if not n and m.last: m.ins(m.last)
SEQ=dict(home=[b'\1',b'\x1b[H',b'\x1bOH',b'\x1b[1~'],end=[b'\5',b'\x1b[F',b'\x1bOF',b'\x1b[4~'],left=[b'\2',b'\x1b[D',b'\x1bOD'],
    right=[b'\6',b'\x1b[C',b'\x1bOC'],delb=[b'\b',b'\x7f'],delf=[b'\4',b'\x1b[3~'],killf=[b'\x0b'],killb=[b'\x18'],killa=[b'\x15'],
    yank=[b'\x19'],recall=[b'\x12',b'\x1b[A',b'\x1bOA'],none=[b'\x1b[B',b'\x1b[5~',b'\x1b[6~',b'\x1bOP',b'\x1b[2~'])
SPECIAL=set(b'\1\2\4\5\6\b\x0b\r\x11\x12\x15\x18\x19\x1b\x7f')
def run(buf):
    global col,beeps,allocs,ended
    wp('hl',buf); top=S.sp; push(0xFFFF); S.pc=sym['INPLN']; S.st=0
    while S.pc!=0xFFFF:
        n=T.get(S.pc)
        if n:
            ret=pop(); a,c,hl=r['a'],r['c'],rp('hl')
            for k in 'abcdehl': r[k]=random.randrange(256)      # clobber
            if n=='CONIN':
                if not keys: return False                       # the test looks at the line now
                r['a']=keys.pop(0)
            elif n=='CONOUT':
                if c==8: assert col>0; col-=1
                elif c==7: beeps+=1
                else: assert 32<=c<256; screen[col]=c; col+=1
            elif n=='ECHO': assert a==13; ended+=1
            else:
                assert hl==512; allocs+=1; r['a']=255 if NOMEM else 0; wp('hl',POOL)
            S.pc=ret; continue
        step()
        if S.st>9000000: raise Exception('does not return, now at %04X'%S.pc)
    assert S.sp==top; return True
kill,last=[],[]; done=0
def base(a): return 0x200000+a
for line in range(LINES):
    buf=random.choice((CMD,CMD,PROG)); size=157 if buf==CMD else random.choice((0,1,5,20,80,128,255))
    guard=bytes(random.randrange(256) for _ in range(300)); mem[base(buf):base(buf)+300]=guard; mem[base(buf)]=size
    other=PROG if buf==CMD else CMD; keep=bytes(mem[base(other):base(other)+300]); beyond=bytes(mem[base(POOL+512):base(POOL+600)])
    m=Model(size,kill,last); screen.clear(); col=beeps=ended=0; x=S.ix=random.randrange(65536)
    full=random.random()<.3; script=[]; keys.clear()
    for _ in range(random.choice((0,1,3,20,60,200 if full else 40))):
        p=random.random()
        if p<(.9 if full else .6): c=random.randrange(32,127); script.append(bytes([c])); m.ins([c])
        elif p<(.92 if full else .65):
            c=random.choice([k for k in range(1,32) if k not in SPECIAL]); script.append(bytes([c])); m.ins([c])
        elif p<(.93 if full else .7):
            c=random.choice([k for k in range(1,127) if k!=13]); script.append(bytes([17,c])); m.ins([c])
        elif p<(.935 if full else .72):                         # ESC in front of another key: itself
            c=random.choice(b'xyz '); script.append(bytes([27,c])); m.ins([27]); m.ins([c])
        else: k=random.choice(list(SEQ)); script.append(random.choice(SEQ[k])); m.key(k)
    keys.extend(b''.join(script)); keys.extend(random.choice((b'\r',b'\r',b'\r',b'\x11\r')))
    S.sp=0xF000
    # stop in front of Return to compare the screen and the cursor
    tail=[keys.pop()]; assert run(buf) is False
    n=mem[base(buf+1)]; assert n==0
    got=bytes(mem[base(buf+2):base(buf+2)+len(m.s)]); assert got==bytes(m.s),(script,got,bytes(m.s))
    want=show(m.s); assert ''.join(chr(screen.get(i,32)) for i in range(max(list(screen)+[0])+1)).rstrip(' ')==want.rstrip(' '),(script,want)
    assert col==len(show(m.s[:m.c])),(script,col); assert beeps==m.beep,(script,beeps,m.beep)
    # and again from the start, to the end of the line
    mem[base(buf):base(buf)+300]=guard; mem[base(buf)]=size
    if not NOMEM:
        mem[base(POOL)]=len(kill); mem[base(POOL+1):base(POOL+1)+len(kill)]=bytes(kill)
        mem[base(POOL+256)]=len(last); mem[base(POOL+257):base(POOL+257)+len(last)]=bytes(last)
    screen.clear(); col=0; ended=0; keys.clear(); keys.extend(b''.join(script)); keys.extend(tail); S.sp=0xF000; S.ix=x
    assert run(buf) is True; assert ended==1 and S.ix==x and not keys
    assert r['a']==len(m.s) and rp('hl')==buf+1 and mem[base(buf+1)]==len(m.s)
    assert bytes(mem[base(buf+2):base(buf+2)+len(m.s)])==bytes(m.s); assert col==len(show(m.s))
    assert bytes(mem[base(buf+2+size):base(buf)+300])==guard[2+size:],'wrote behind the buffer'
    assert bytes(mem[base(other):base(other)+300])==keep and bytes(mem[base(POOL+512):base(POOL+600)])==beyond
    kill=m.kill
    if buf==CMD and m.s and not NOMEM: last=list(m.s)
    if not NOMEM:
        assert bytes(mem[base(POOL+256):base(POOL+257)+len(last)])==bytes([len(last)]+last)
    done+=len(script)
assert NOMEM or allocs==1
print('ok',LINES,'lines',done,'keys')

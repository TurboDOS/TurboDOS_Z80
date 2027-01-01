/* sys.h for Z80 TurboDOS (.COM) with SDCC 4.2 or later: Z80, Z180, eZ80 in Z80 mode. The functions are in crt.s */
typedef unsigned char u8;
typedef unsigned u16;
typedef unsigned long u32;
typedef unsigned uptr;
#define REC ((u8 *)0x80)
u8 bdos(u16 fn, uptr arg);
u8 usrfn(u16 fn, u16 d);
u8 localfn(u16 bx);
u8 alloc(void);
u8 priv(void);
u8 ready(void);
u8 clock(void);
void tick(void);
extern u8 heap[];
#define HEAP heap
#define HEAPEND ((u8 *)(*(u16 *)6 - 384))               /* below the stack */
#include <string.h>

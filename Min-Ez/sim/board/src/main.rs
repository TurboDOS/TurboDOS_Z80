//! Min-eZ V1.1M simulator: enough of the board to run TDLOAD.COM and the system
//! that it loads. The eZ80 itself is the crate `ez80`; here are the memory map, the
//! interrupts of the eZ80F91, Timer 1, both UARTs, the clock (RTC) and the SD card.
//!
//!   minez-board --loader TDLOAD.COM --dpb BSH,DSM,DRM --port0 N --port1 N
//!               [--tail TEXT] [--ram K] [--sd IMAGE] [--load ADDR=FILE]...
//!
//! --ram    external RAM in units of 512 KB (4 = 2 MB)
//! --dpb    what the BIOS says of the RAM disk A:
//! --load   put a file in memory (RAM disk, MRAM, flash), address in hex
//! --strict 1  stop at the first wrong access, and show the last 200 jumps
//! --watch ADDR,LEN  show each write there
//! --portN  TCP port of UARTn. CTS is on while somebody is connected
//!
//! It starts where CP/M starts a command: TDLOAD.COM at 0100H of bank 20H, its
//! command tail at 005CH and 0080H, the on-chip RAM mapped at E000H, and a BIOS that
//! only has SELDSK. Commands on standard input:
//!
//!   save ADDR LEN FILE   write memory (hex) to a file
//!   poke ADDR HEX        write bytes to memory
//!   sd FILE              write the card to a file
//!   stat                 print what happened so far
//!   quit
//!
//! Time is counted in CPU cycles and runs as fast as the host allows. Not simulated:
//! wait states, electrical behaviour, the network, serial flash, and the BIOS.

use ez80::{Cpu, FastBus, Reg16, Reg8};
use std::collections::VecDeque;
use std::io::{BufRead, Read, Write};
use std::net::{TcpListener, TcpStream};
use std::sync::mpsc::{channel, Receiver, Sender};

const RAM: usize = 0x20_0000;
const T1VEC: u32 = 0x58;
const UVEC: [u32; 2] = [0x70, 0x74];

/// Serial port: 16 characters each way, at the speed of its divisor
struct Uart {
    rx: VecDeque<u8>,       // FIFO of the chip
    host: VecDeque<u8>,     // sent by the terminal, not arrived yet
    tx: VecDeque<u8>,
    reg: [u8; 8],
    brg: u16,
    overrun: bool,
    lost: u32,
    late: u8,               // characters the terminal still sends after RTS drops
    rx_at: u64,
    tx_at: u64,
    input: Receiver<Option<Vec<u8>>>,
    client: Receiver<TcpStream>,
    out: Option<TcpStream>,
}

impl Uart {
    fn new(port: u16) -> Uart {
        let listener = TcpListener::bind(("127.0.0.1", port)).expect("port in use");
        let (send_in, input) = channel::<Option<Vec<u8>>>();
        let (send_client, client) = channel();
        std::thread::spawn(move || {
            for s in listener.incoming().flatten() {
                let _ = s.set_nodelay(true);
                let mut from = s.try_clone().unwrap();
                if send_client.send(s).is_err() {
                    return;
                }
                let mut buf = [0; 4096];
                while let Ok(n) = from.read(&mut buf) {
                    if n == 0 || send_in.send(Some(buf[..n].to_vec())).is_err() {
                        break;
                    }
                }
                let _ = send_in.send(None);
            }
        });
        Uart {
            rx: VecDeque::new(), host: VecDeque::new(), tx: VecDeque::new(), reg: [0; 8], brg: 27,
            overrun: false, lost: 0, late: 0, rx_at: 0, tx_at: 0, input, client, out: None,
        }
    }

    fn cycles(&self) -> u64 {
        self.brg.max(1) as u64 * 160
    }

    /// Move characters that are due. Called often.
    fn run(&mut self, now: u64) {
        while let Ok(s) = self.client.try_recv() {
            self.out = Some(s);
        }
        while let Ok(m) = self.input.try_recv() {
            match m {
                Some(d) => self.host.extend(d),
                None => self.out = None,
            }
        }
        if now >= self.rx_at && !self.host.is_empty() {
            let rts = self.reg[4] & 2 != 0;
            if rts || self.late > 0 {
                self.late = if rts { 4 } else { self.late - 1 };
                let c = self.host.pop_front().unwrap();
                if self.rx.len() < 16 {
                    self.rx.push_back(c);
                } else {
                    self.overrun = true;
                    self.lost += 1;
                }
                self.rx_at = now + self.cycles();
            }
        }
        if now >= self.tx_at && !self.tx.is_empty() {
            let c = self.tx.pop_front().unwrap();
            if let Some(s) = &mut self.out {
                if s.write_all(&[c]).is_err() {
                    self.out = None;
                }
            }
            self.tx_at = now + self.cycles();
        }
    }

    fn irq(&self) -> bool {
        self.reg[1] & 1 != 0 && !self.rx.is_empty() || self.reg[1] & 2 != 0 && self.tx.is_empty()
    }

    fn read(&mut self, r: usize, now: u64) -> u8 {
        let dlab = self.reg[3] & 0x80 != 0;
        match r {
            0 if dlab => self.brg as u8,
            1 if dlab => (self.brg >> 8) as u8,
            0 => self.rx.pop_front().unwrap_or(0),
            2 => if self.irq() { 0x04 } else { 0x01 },
            5 => {
                let mut v = !self.rx.is_empty() as u8 | (self.overrun as u8) << 1;
                self.overrun = false;
                if self.tx.is_empty() {
                    v |= 0x20;
                    if now >= self.tx_at {
                        v |= 0x40;
                    }
                }
                v
            }
            6 => (self.out.is_some() as u8) << 4,
            _ => self.reg[r],
        }
    }

    fn write(&mut self, r: usize, v: u8, now: u64) {
        let dlab = self.reg[3] & 0x80 != 0;
        match r {
            0 if dlab => self.brg = self.brg & 0xFF00 | v as u16,
            1 if dlab => self.brg = self.brg & 0xFF | (v as u16) << 8,
            0 => {
                if self.tx.len() < 16 {
                    if self.tx.is_empty() && now >= self.tx_at {
                        self.tx_at = now;
                    }
                    self.tx.push_back(v);
                }
            }
            2 => {
                if v & 2 != 0 {
                    self.rx.clear();
                }
                if v & 4 != 0 {
                    self.tx.clear();
                }
            }
            _ => self.reg[r] = v,
        }
    }
}

/// SDHC card in SPI mode
struct Card {
    data: Vec<u8>,
    ready: bool,
    acmd: bool,
    tries: u8,
    cmd: Vec<u8>,
    out: VecDeque<u8>,
    write: Option<(usize, Option<Vec<u8>>)>,
    reads: u32,
    writes: u32,
}

impl Card {
    fn deselect(&mut self) {
        self.cmd.clear();
        self.out.clear();
        self.write = None;
    }

    fn transfer(&mut self, b: u8) -> u8 {
        if self.write.is_some() && self.out.is_empty() {
            let (at, buf) = self.write.as_mut().unwrap();
            match buf {
                None => if b == 0xFE { *buf = Some(vec![]) },
                Some(v) => {
                    v.push(b);
                    if v.len() == 514 {
                        let at = *at * 512;
                        if at + 512 <= self.data.len() {
                            self.data[at..at + 512].copy_from_slice(&v[..512]);
                        }
                        self.write = None;
                        self.writes += 1;
                        self.out.push_back(0xE5);
                        self.out.extend([0; 20]);       // busy
                    }
                }
            }
            return 0xFF;
        }
        if let Some(v) = self.out.pop_front() {
            return v;
        }
        if !self.cmd.is_empty() || b & 0xC0 == 0x40 {
            self.cmd.push(b);
            if self.cmd.len() == 6 {
                let c = std::mem::take(&mut self.cmd);
                self.command(c[0] & 63, u32::from_be_bytes([c[1], c[2], c[3], c[4]]));
            }
        }
        0xFF
    }

    fn command(&mut self, n: u8, arg: u32) {
        let idle = !self.ready as u8;
        let acmd = std::mem::take(&mut self.acmd);
        self.out.push_back(0xFF);
        match n {
            0 => { self.ready = false; self.tries = 0; self.out.push_back(1) }
            8 => self.out.extend([idle, 0, 0, 1, arg as u8]),
            55 => { self.acmd = true; self.out.push_back(idle) }
            41 if acmd => {
                self.tries += 1;
                self.ready = self.tries > 5;
                self.out.push_back(!self.ready as u8)
            }
            58 => self.out.extend([idle, 0xC0, 0xFF, 0x80, 0]),
            13 => self.out.extend([0, 0]),
            16 | 59 => self.out.push_back(idle),
            17 if self.ready => {
                let at = arg as usize * 512;
                self.reads += 1;
                self.out.extend([0, 0xFF, 0xFF, 0xFE]);
                if at + 512 <= self.data.len() {
                    self.out.extend(&self.data[at..at + 512]);
                } else {
                    self.out.extend([0; 512]);
                }
                self.out.extend([1, 2]);
            }
            24 if self.ready => { self.out.push_back(0); self.write = Some((arg as usize, None)) }
            _ => self.out.push_back(4 | idle),
        }
    }
}

struct Board {
    mem: Vec<u8>,           // 16 MB
    ram_end: usize,
    chip: Vec<u8>,          // on-chip RAM: 8 KB EMAC RAM, 8 KB general purpose RAM
    ctl: u8,                // RAM_CTL, RAM_ADDR_U
    upper: usize,
    io: [u8; 256],
    cycles: u64,
    uart: [Uart; 2],
    t1_at: u64,
    t1_flag: bool,
    ticks: u64,
    card: Option<Card>,
    spi: u8,
    bad_writes: u32,
    bad_ports: u32,
    pc: u32,
    watch: std::ops::Range<usize>,
}

impl Board {
    fn chip_at(&self, a: usize) -> Option<usize> {
        if a >> 16 != self.upper || a & 0xC000 != 0xC000 {
            return None;
        }
        let gp = a & 0x2000 != 0;
        (self.ctl & if gp { 0x80 } else { 0x40 } != 0).then_some(a & 0x3FFF)
    }
    fn t1_period(&self) -> u64 {
        let div = [4, 16, 64, 256][(self.io[0x65] >> 3 & 3) as usize];
        div * (self.io[0x68] as u64 | (self.io[0x69] as u64) << 8)
    }
}

impl FastBus for Board {
    fn read8(&mut self, addr: u32) -> u8 {
        let a = addr as usize & 0xFF_FFFF;
        match self.chip_at(a) {
            Some(i) => self.chip[i],
            None => self.mem[a],
        }
    }

    fn write8(&mut self, addr: u32, v: u8) {
        let a = addr as usize & 0xFF_FFFF;
        if self.watch.contains(&a) {
            eprintln!("{v:02X} to {a:06X} at PC {:06X}, tick {}", self.pc, self.ticks);
        }
        if let Some(i) = self.chip_at(a) {
            self.chip[i] = v;
        } else if (RAM..self.ram_end).contains(&a) || (0xD0_0000..0xF0_0000).contains(&a) {
            self.mem[a] = v;
        } else {
            self.bad_writes += 1;
            if self.bad_writes < 20 {
                eprintln!("write to {a:06X} at PC {:06X}", self.pc);
            }
        }
    }

    fn input8(&mut self, port: u16) -> u8 {
        if port > 255 {
            self.bad_ports += 1;
            if self.bad_ports < 20 {
                eprintln!("input from port {port:04X} at PC {:06X}", self.pc);
            }
            return 0xFF;
        }
        let now = self.cycles;
        match port {
            0x67 => std::mem::take(&mut self.t1_flag) as u8,
            0xC0..=0xC7 => self.uart[0].read(port as usize - 0xC0, now),
            0xD0..=0xD7 => self.uart[1].read(port as usize - 0xD0, now),
            0xBB => 0x80,
            0xBC => self.spi,
            0xA2 => if self.card.is_some() { 0 } else { 0x40 },
            0xB4 => self.ctl,
            0xB5 => self.upper as u8,
            0x96 => 0xFF,                               // no serial flash
            _ => self.io[port as usize],
        }
    }

    fn output8(&mut self, port: u16, v: u8) {
        if port > 255 {
            self.bad_ports += 1;
            if self.bad_ports < 20 {
                eprintln!("output to port {port:04X} at PC {:06X}", self.pc);
            }
            return;
        }
        let now = self.cycles;
        let old = std::mem::replace(&mut self.io[port as usize], v);
        match port {
            0x65 if v & 1 != 0 => self.t1_at = now + self.t1_period(),
            0xC0..=0xC7 => self.uart[0].write(port as usize - 0xC0, v, now),
            0xD0..=0xD7 => self.uart[1].write(port as usize - 0xD0, v, now),
            0xB4 => self.ctl = v,
            0xB5 => self.upper = v as usize,
            0x9A if v & 0x10 != 0 && old & 0x10 == 0 => if let Some(c) = &mut self.card { c.deselect() },
            0xBC => {
                let selected = self.io[0x9A] & 0x10 == 0;
                self.spi = match &mut self.card {
                    Some(c) if selected => c.transfer(v),
                    _ => 0xFF,
                }
            }
            _ => {}
        }
    }

    fn add_cycles(&mut self, _: u32) {}
}

/// Two bytes of code, for vector_base
struct Code([u8; 2]);
impl FastBus for Code {
    fn read8(&mut self, a: u32) -> u8 { self.0[a as usize & 1] }
    fn write8(&mut self, _: u32, _: u8) {}
    fn input8(&mut self, _: u16) -> u8 { 0 }
    fn output8(&mut self, _: u16, _: u8) {}
    fn add_cycles(&mut self, _: u32) {}
}

/// The 16-bit I register, which the crate keeps to itself: let LD HL,I read it
fn vector_base(cpu: &Cpu) -> u32 {
    let mut c = Cpu::new_ez80();
    c.load_state(&cpu.state);
    c.state.halted = false;
    c.state.set_pc(0);
    c.step_fast(&mut Code([0xED, 0xD7]));
    (c.state.reg.get16(Reg16::HL) as u32) << 8
}

/// Interrupt of the eZ80F91: 24-bit vectors, 4 bytes apart (PS0192, UM0077)
fn interrupt(cpu: &mut Cpu, bus: &mut Board, offset: u32) {
    let at = vector_base(cpu) + offset;
    let target = (0..3).fold(0, |v, i| v | (bus.read8(at + i) as u32) << (8 * i));
    let r = &mut cpu.state.reg;
    assert!(r.madl, "interrupt with MADL = 0 at {:06X}", bus.pc);
    let pc = r.pc;
    let frame = [(pc >> 16) as u8, (pc >> 8) as u8, pc as u8, if r.adl { 3 } else { 2 }];
    for v in &frame[if r.adl { 0 } else { 1 }..] {
        let sp = r.get24(Reg16::SP).wrapping_sub(1) & 0xFF_FFFF;
        r.set24(Reg16::SP, sp);
        bus.write8(sp, *v);
    }
    let r = &mut cpu.state.reg;
    (r.adl, r.iff1, r.iff2) = (true, false, false);
    cpu.state.halted = false;
    cpu.state.set_pc(target);
}

fn hex(s: &str) -> usize {
    usize::from_str_radix(s, 16).expect("hex number")
}

fn main() {
    let mut args = std::env::args().skip(1);
    let (mut loader, mut tail, mut ram, mut card, mut loads) = (None, String::new(), 4, None, vec![]);
    let (mut strict, mut watch) = (false, 0..0);
    let (mut dpb, mut ports) = ((0u8, 0u16, 0u16), [0u16; 2]);
    while let Some(a) = args.next() {
        let v = args.next().expect("value");
        match a.as_str() {
            "--loader" => loader = Some(v),
            "--tail" => tail = v,
            "--strict" => strict = v != "0",
            "--watch" => {
                let (at, len) = v.split_once(',').expect("ADDR,LEN");
                watch = hex(at)..hex(at) + hex(len);
            }
            "--ram" => ram = v.parse().unwrap(),
            "--sd" => card = Some(std::fs::read(v).expect("card image")),
            "--load" => loads.push(v),
            "--port0" => ports[0] = v.parse().unwrap(),
            "--port1" => ports[1] = v.parse().unwrap(),
            "--dpb" => {
                let n: Vec<u16> = v.split(',').map(|x| x.parse().unwrap()).collect();
                dpb = (n[0] as u8, n[1], n[2]);
            }
            _ => panic!("unknown option {a}"),
        }
    }
    let ram_end = RAM + ram * 0x8_0000;
    let mut b = Board {
        mem: vec![0xFF; 1 << 24], ram_end, chip: vec![0; 0x4000], ctl: 0x80, upper: 0x20, io: [0; 256], cycles: 0,
        uart: ports.map(Uart::new), t1_at: 0, t1_flag: false, ticks: 0, spi: 0xFF, bad_writes: 0, bad_ports: 0, pc: 0, watch,
        card: card.map(|data| Card {
            data, ready: false, acmd: false, tries: 0, cmd: vec![], out: VecDeque::new(), write: None, reads: 0, writes: 0,
        }),
    };
    // RAM comes up with anything in it
    let mut x = 0x2545_F491u32;
    for m in &mut b.mem[RAM..ram_end] {
        x ^= x << 13;
        x ^= x >> 17;
        x ^= x << 5;
        *m = x as u8;
    }
    for l in &loads {
        let (at, file) = l.split_once('=').expect("ADDR=FILE");
        let d = std::fs::read(file).expect(file);
        let at = hex(at);
        b.mem[at..at + d.len()].copy_from_slice(&d);
    }
    // As the BIOS leaves it: chip selects, pins, clock
    b.io[0xA8] = 0x20;
    b.io[0xA9] = if ram < 4 { 0x27 } else { 0x3F };
    b.io[0xAA] = 8;
    if ram != 1 && ram != 4 {
        b.io[0xAB] = b.io[0xA9] + 1;
        b.io[0xAC] = (0x20 + ram * 8 - 1) as u8;
        b.io[0xAD] = 8;
    }
    b.io[0x9A] = 0x10;
    b.io[0xE0..0xE8].copy_from_slice(&[0x56, 0x34, 0x12, 0x07, 0x27, 0x12, 0x26, 0x20]);
    b.io[0xED] = 0x20;
    // CP/M: jumps in the base page, and the BIOS at F200H with SELDSK
    let bank = RAM;
    let mut put = |a: usize, d: &[u8]| {
        for (i, v) in d.iter().enumerate() {
            b.write8((bank + a + i) as u32, *v);
        }
    };
    put(0, &[0xC3, 0x03, 0xF2, 0, 0, 0xC3, 0x06, 0xE4]);
    put(0xF21B, &[0xC3, 0x00, 0xF3]);
    put(0xF300, &[0x21, 0x10, 0xF3, 0xC9]);
    put(0xF310 + 10, &[0x30, 0xF3]);
    put(0xF330, &[0, 0x80, dpb.0, 0, 0, dpb.1 as u8, (dpb.1 >> 8) as u8, dpb.2 as u8, (dpb.2 >> 8) as u8]);
    let tail = tail.to_uppercase();
    let (drive, name) = match tail.split_once(':') {
        Some((d, n)) => (d.as_bytes()[0] - b'@', n),
        None => (0, tail.as_str()),
    };
    put(0x5C, &[drive]);
    put(0x5D, format!("{name:11}").as_bytes());
    put(0x68, &[0; 4]);
    put(0x80, &[tail.len() as u8]);
    put(0x81, tail.as_bytes());
    let com = std::fs::read(loader.expect("--loader")).expect("loader");
    put(0x100, &com);
    let mut cpu = Cpu::new_ez80();
    cpu.state.reg.mbase = 0x20;
    cpu.state.reg.set16(Reg16::SP, 0xE000);
    cpu.state.set_pc(0x20_0100);

    let (send, commands): (Sender<String>, _) = channel();
    std::thread::spawn(move || {
        for l in std::io::stdin().lock().lines().map_while(Result::ok) {
            if send.send(l).is_err() {
                return;
            }
        }
        let _ = send.send("quit".into());
    });

    let mut steps = 0u32;
    let mut jumps = VecDeque::new();
    loop {
        let pc = cpu.state.pc();
        if strict {
            if pc.wrapping_sub(b.pc) > 6 {
                jumps.push_back((b.pc, pc, cpu.state.reg.get16_mbase(Reg16::SP)));
                if jumps.len() > 200 {
                    jumps.pop_front();
                }
            }
            if b.bad_writes + b.bad_ports > 0 {
                for (from, to, sp) in &jumps {
                    eprintln!("{from:06X} -> {to:06X}  SP {sp:06X}");
                }
                std::process::exit(1);
            }
        }
        b.pc = pc;
        let was = cpu.state.reg.iff1;
        cpu.step_fast(&mut b);
        b.cycles = cpu.cycles();
        if cpu.state.halted && !cpu.state.reg.iff1 || cpu.state.illegal_instruction {
            eprintln!("stopped at {:06X}, A={:02X}", b.pc, cpu.state.reg.get8(Reg8::A));
            std::process::exit(1);
        }
        if cpu.state.halted {
            cpu.set_cycles(b.cycles + 4);
        }
        steps = steps.wrapping_add(1);
        if steps % 32 == 0 {
            let now = b.cycles;
            b.uart[0].run(now);
            b.uart[1].run(now);
            if b.io[0x65] & 1 != 0 && now >= b.t1_at {
                b.t1_flag = true;
                b.ticks += 1;
                b.t1_at += b.t1_period().max(1);
            }
        }
        if was && cpu.state.reg.iff1 {          // not right after EI
            if b.t1_flag && b.io[0x66] & 1 != 0 {
                interrupt(&mut cpu, &mut b, T1VEC);
            } else if let Some(u) = (0..2).find(|&u| b.uart[u].irq()) {
                interrupt(&mut cpu, &mut b, UVEC[u]);
            }
        }
        if steps % 65536 == 0 {
            while let Ok(l) = commands.try_recv() {
                let w: Vec<&str> = l.split_whitespace().collect();
                match w.as_slice() {
                    ["save", at, len, file] => std::fs::write(file, &b.mem[hex(at)..hex(at) + hex(len)]).unwrap(),
                    ["poke", at, d] => for i in 0..d.len() / 2 { b.mem[hex(at) + i] = hex(&d[2 * i..2 * i + 2]) as u8 },
                    ["sd", file] => std::fs::write(file, &b.card.as_ref().expect("no card").data).unwrap(),
                    ["stat"] => {
                        let c = b.card.as_ref().map_or((0, 0), |c| (c.reads, c.writes));
                        println!(
                            "cycles {} ticks {} pc {:06X} mbase {:02X} sps {:04X} spl {:06X} iff {} ramctl {:02X} sdread {} \
                             sdwrite {} lost0 {} lost1 {} badwrite {} badport {}",
                            b.cycles, b.ticks, cpu.state.pc(), cpu.state.reg.mbase, cpu.state.reg.get16(Reg16::SP),
                            cpu.state.reg.get24(Reg16::SP), cpu.state.reg.iff1, b.ctl, c.0, c.1, b.uart[0].lost,
                            b.uart[1].lost, b.bad_writes, b.bad_ports);
                    }
                    ["quit"] => return,
                    _ => println!("?"),
                }
                println!("ok");
                std::io::stdout().flush().unwrap();
            }
        }
    }
}

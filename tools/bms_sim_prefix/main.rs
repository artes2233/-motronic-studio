//! Exact Q28G native reset prefix with documented internal SIMCR/SYNCR.
//! The only additional mapped addresses are the two configuration registers.
//! Stop immediately upon the clock configuration write: the PCB oscillator,
//! reset straps and effective PLL state are unverified. No EWS or engine.
mod sim;
use mc683xx_cpu32::{flat::Machine,memory::Permissions,exception::VectorSet,Cycles,End,Limits};
use mc683xx_target::{Address,FunctionCode};
use std::{env,fs,rc::Rc,cell::RefCell};

fn main()->Result<(),Box<dyn std::error::Error>> {
    let p=env::args().nth(1).ok_or("provide exact Q28G candidate ROM")?;
    let rom=fs::read(p)?;
    assert_eq!(rom.len(),262144);
    let ssp=u32::from_be_bytes(rom[0..4].try_into()?);
    let pc=u32::from_be_bytes(rom[4..8].try_into()?);
    assert_eq!((ssp,pc),(0xff8fff,0x400));
    let mut machine=Machine::new(24)?;
    machine.map(Address(0),rom.len() as u32,&rom)?;
    machine.protect(Address(0),rom.len() as u32,Permissions::READ.union(Permissions::EXECUTE))?;
    let state=Rc::new(RefCell::new(sim::Sim::default()));
    for base in [0xfffa00,0x7ffa00] {
        machine.add_peripheral(Address(base)..=Address(base+5),Box::new(sim::Window(state.clone())))?;
    }
    machine.reset();
    assert_eq!(machine.cpu.registers.ssp,Address(ssp));
    assert_eq!(machine.cpu.registers.pc,Address(pc));
    machine.cpu.set_stop_on_fault(true);
    machine.cpu.set_stop_on_exception(VectorSet::ALL);
    println!("RESET candidate normal mode; PC={pc:08X} SSP={ssp:08X}; ROM R/X");
    let initial=machine.cpu.instructions();
    let mut clocks=0u64;
    let mut stop=false;
    for i in 0..8 {
        let before=machine.cpu.registers.pc;
        let mut limits=Limits::default();
        limits.instructions=Some(1);limits.steps=Some(1);limits.cycles=Some(Cycles::from_clocks(256));
        let run=machine.run_limited(limits);
        clocks+=run.cycles.clocks();
        let s=state.borrow();
        println!("STEP {} PC {:?} -> {:?}; clocks={} stop={} SIMCR={:04X} clock_request={:?}",
            i+1,before,machine.cpu.registers.pc,run.cycles.clocks(),run.end,s.simcr,s.clock_request);
        match run.end{
            End::Instructions|End::Steps=>{},
            _=>panic!("unexpected early boundary: {:?}",run.end),
        }
        if let Some(v)=s.clock_request {
            assert_eq!(s.simcr,0x4148);
            assert_eq!(v,0x7f00);
            assert!(s.mapping_written);
            stop=true;
            println!("STOP_BOARD_CLOCK_UNVERIFIED SYNCR request={v:04X}; no PLL status/effective frequency");
            break;
        }
    }
    assert!(stop,"expected clock configuration boundary not reached");
    let completed=machine.cpu.instructions()-initial;
    assert_eq!(completed,4);
    assert_eq!(machine.cpu.registers.pc,Address(0x416));
    let mut result=vec![0;rom.len()];
    machine.peek_bytes(Address(0),FunctionCode::SupervisorProgram,&mut result)?;
    assert_eq!(result,rom,"ROM remains unchanged");
    println!("RESULT completed_instructions={} clocks={} immutable_rom=true actual_clock=UNVERIFIED engine=NOT_RUN",completed,clocks);
    Ok(())
}

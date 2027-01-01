//! Bounded CPU32 cold-reset probe. No ECU board or transport, no fabricated
//! peripheral response. Map only the exact fingerprinted external ROM R/X;
//! stop at first unmapped/protected bus access or exception. A virgin reset
//! may leave unspecified registers with core defaults; this is not a boot
//! qualification for real MC68336 silicon or a running engine.
use mc683xx_cpu32::flat::Machine;
use mc683xx_cpu32::memory::Permissions;
use mc683xx_cpu32::exception::VectorSet;
use mc683xx_cpu32::{Cycles, End, Limits};
use mc683xx_target::{Address, FunctionCode};
use std::{env,fs};

fn main()->Result<(),Box<dyn std::error::Error>> {
    let p=env::args().nth(1).ok_or("provide qualified original ROM")?;
    let rom=fs::read(p)?;
    assert_eq!(rom.len(),262144);
    let ssp=u32::from_be_bytes(rom[0..4].try_into()?);
    let pc=u32::from_be_bytes(rom[4..8].try_into()?);
    assert_eq!(ssp,0x00ff8fff);
    assert_eq!(pc,0x400);
    let mut machine=Machine::new(24)?; // MC68336 external address range 16MiB
    machine.map(Address(0),rom.len() as u32,&rom)?;
    machine.protect(Address(0),rom.len() as u32,Permissions::READ.union(Permissions::EXECUTE))?;
    machine.reset();
    assert_eq!(machine.cpu.registers.ssp,Address(ssp));
    assert_eq!(machine.cpu.registers.pc,Address(pc));
    machine.cpu.set_stop_on_fault(true);
    machine.cpu.set_stop_on_exception(VectorSet::ALL);
    println!("RESET vector PC={pc:08X} SSP={ssp:08X}; ROM R/X only, no peripherals");
    let initial=machine.cpu.instructions();
    let mut clocks=0u64;
    let mut terminal=false;
    for i in 0..16{
        let before=machine.cpu.registers.pc;
        let mut limits=Limits::default();
        limits.instructions=Some(1);limits.steps=Some(1);limits.cycles=Some(Cycles::from_clocks(256));
        let run=machine.run_limited(limits);
        clocks+=run.cycles.clocks();
        println!("STEP {} PC {:?} -> {:?}; clocks={} stop={}",i+1,before,machine.cpu.registers.pc,run.cycles.clocks(),run.end);
        match run.end{
            End::Instructions|End::Steps=>{},
            End::Fault(f)=>{
                println!("STOP_UNMODELED {:?} {:?} address {:?}; no data supplied",f.kind,f.cause,f.address);
                terminal=true;break;
            },
            End::Exception{vector,pc}=>{
                println!("STOP_EXCEPTION {:?} at {:?}",vector,pc);
                terminal=true;break;
            },
            end=>{
                println!("STOP_BOUNDARY {:?}",end);
                terminal=true;break;
            },
        }
    }
    if !terminal{println!("STOP_LIMIT 16 steps");}
    let mut result=vec![0;rom.len()];
    machine.peek_bytes(Address(0),FunctionCode::SupervisorProgram,&mut result)?;
    assert_eq!(result,rom,"ROM must remain unchanged");
    println!("RESULT completed_instructions={} clocks={} initial_vectors_verified=true immutable_rom=true cold_reset_only=true",machine.cpu.instructions()-initial,clocks);
    Ok(())
}

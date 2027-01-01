//! MC68336 bounded SIM configuration-register model, not a complete SIM.
//! Motorola MC68336/376 UM (Rev. 15 Oct 2000), Appendix D.2.1/D.2.3.
//! Only supervisor data WORD cycles modeled. Other access forms stop.
//! Reset image assumes documented normal operating mode, not a measured PCB.
use std::{cell::RefCell, rc::Rc};
use mc683xx_cpu32::{BusError, peripheral::{BusCycle,MappedPeripheral}};
use mc683xx_target::{FunctionCode,Size};

const SIMCR_MASK:u16=0xe3cf; // EXOFF, FRZSW, FRZBM, SHEN, SUPV, MM, IARB
const MM:u16=0x0040;
const SYNCR_MASK:u16=0xff83; // W,X,Y,EDIV,STSIM,STEXT
const SLOCK:u16=0x0008;
pub const NORMAL_RESET:u16=0x00cf; // normal operating mode, MM=1, SUPV=1, IARB=15

#[derive(Debug)]
pub struct Sim {
    pub simcr:u16,
    pub mapping_written:bool,
    // Last requested configuration only. Does NOT assert PLL status, actual clock or timer timing.
    pub clock_request:Option<u16>,
}
impl Default for Sim {
    fn default()->Self{ Self{simcr:NORMAL_RESET,mapping_written:false,clock_request:None} }
}
impl Sim {
    pub fn base(&self)->u32{if self.simcr&MM!=0 {0xfffa00}else{0x7ffa00}}
    fn offset(&self,c:BusCycle)->Result<u32,BusError>{
        if c.function_code!=FunctionCode::SupervisorData||c.size!=Size::Word||c.stacking{return Err(BusError)}
        c.address.0.checked_sub(self.base()).ok_or(BusError)
    }
    fn read(&self,c:BusCycle)->Result<u32,BusError>{
        match self.offset(c)? {
            0=>Ok(self.simcr.into()),
            // SLOCK depends on board MODCLK/reference/PLL state, not known.
            _=>Err(BusError),
        }
    }
    fn write(&mut self,c:BusCycle,value:u32)->Result<(),BusError>{
        let v=u16::try_from(value).map_err(|_|BusError)?;
        match self.offset(c)? {
            0=>{
                // Conservative unsupported-mode policy: do not accept reserved settings.
                if v&!SIMCR_MASK!=0{return Err(BusError)}
                let mm=if self.mapping_written {self.simcr&MM}else{v&MM};
                self.simcr=(v&!MM)|mm;
                self.mapping_written=true;
                Ok(())
            }
            4=>{
                if v&!(SYNCR_MASK|SLOCK)!=0{return Err(BusError)}
                self.clock_request=Some(v&SYNCR_MASK);
                // CPU probe stops before next instruction. No lock or clock response fabricated.
                Ok(())
            }
            _=>Err(BusError),
        }
    }
}
pub struct Window(pub Rc<RefCell<Sim>>);
mc683xx_cpu32::unsavable!(Window,"bounded MC68336 SIM configuration");
impl MappedPeripheral for Window {
    fn read(&mut self,c:BusCycle)->Result<u32,BusError>{self.0.borrow().read(c)}
    fn write(&mut self,c:BusCycle,v:u32)->Result<(),BusError>{self.0.borrow_mut().write(c,v)}
}

#[cfg(test)]
mod tests {
    use super::*;
    use mc683xx_cpu32::cycles::Cycle;
    use mc683xx_target::Address;
    fn word(a:u32)->BusCycle {BusCycle::new(Address(a),Size::Word,FunctionCode::SupervisorData,Cycle::ZERO)}
    #[test]fn normal_reset() {
        let s=Sim::default();
        assert_eq!(s.read(word(0xfffa00)).unwrap(),0xcf);
        assert!(s.read(word(0x7ffa00)).is_err());
        assert!(s.read(word(0xfffa04)).is_err());
    }
    #[test]fn real_prefix_word_roundtrip() {
        let mut s=Sim::default();
        s.write(word(0xfffa00),0x4148).unwrap();
        assert_eq!(s.read(word(0xfffa00)).unwrap(),0x4148);
        assert!(s.mapping_written);
        s.write(word(0xfffa00),0x4108).unwrap(); // subsequent MM change ignored
        assert_eq!(s.simcr,0x4148);
    }
    #[test]fn remapping_once() {
        let mut s=Sim::default();
        s.write(word(0xfffa00),0x008f).unwrap();
        assert_eq!(s.base(),0x7ffa00);
        assert!(s.read(word(0xfffa00)).is_err());
        assert_eq!(s.read(word(0x7ffa00)).unwrap(),0x008f);
        s.write(word(0x7ffa00),0x00cf).unwrap();
        assert_eq!(s.base(),0x7ffa00);
        assert_eq!(s.simcr,0x008f);
    }
    #[test]fn refuses_unsupported_cycles_and_reserved_bits() {
        let mut s=Sim::default();
        assert!(s.write(word(0xfffa00),0x0800).is_err());
        assert!(!s.mapping_written);
        assert!(s.write(word(0xfffa02),0).is_err()); // test mode excluded
        assert!(s.write(word(0xfffa04),0x0010).is_err());
        assert_eq!(s.clock_request,None);
        let c=BusCycle::new(Address(0xfffa00),Size::Word,FunctionCode::UserData,Cycle::ZERO);
        assert!(s.read(c).is_err());
        assert!(s.write(c,0).is_err());
        let c=BusCycle::new(Address(0xfffa00),Size::Byte,FunctionCode::SupervisorData,Cycle::ZERO);
        assert!(s.read(c).is_err());
        assert!(s.write(c,0).is_err());
        assert!(s.write(word(0xfffa00).while_stacking(true),0).is_err());
        assert_eq!(s.simcr,NORMAL_RESET);
    }
    #[test]fn clock_request_is_not_lock() {
        let mut s=Sim::default();
        s.write(word(0xfffa04),0x7f00).unwrap();
        assert_eq!(s.clock_request,Some(0x7f00));
        assert!(s.read(word(0xfffa04)).is_err());
    }
}

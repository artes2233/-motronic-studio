// Decode only addresses observed before the first unavailable device read; no autoanalysis.
import ghidra.app.script.GhidraScript;
import ghidra.app.cmd.disassemble.DisassembleCommand;
import ghidra.program.model.address.*;
import ghidra.program.model.listing.*;
import java.nio.file.*;
public class Prefix8051 extends GhidraScript {
 public void run() throws Exception {
   AddressSpace sp=currentProgram.getAddressFactory().getDefaultAddressSpace();
   int completed=0,flow=0,indirect=0;
   for(String line:Files.readAllLines(Paths.get(getScriptArgs()[0]))) {
     String[] f=line.trim().split(" ");
     Address pc=sp.getAddress(Long.parseLong(f[0],16));
     if(!currentProgram.getMemory().contains(pc))throw new Exception("Address not loaded "+pc);
     Instruction i=getInstructionAt(pc);
     if(i==null){
       DisassembleCommand cmd=new DisassembleCommand(pc,new AddressSet(pc,pc.add(2)),false);
       if(!cmd.applyTo(currentProgram))throw new Exception("Disassembly failed "+pc);
       i=getInstructionAt(pc);
     }
     if(i==null)throw new Exception("No instruction "+pc);
     // Report only the reset, ordinary CPU initialization and ordinary MOVX boundary.
     // Do not traverse other ROM code or resolve the missing device response.
     println(pc+" "+i.getMnemonicString()+" len="+i.getLength()+
       (!f[1].equals("-")?" next="+f[1]+" cycles="+f[2]:" FIRST_UNAVAILABLE"));
     if(f[1].equals("-"))break;
     completed++;
     Address next=sp.getAddress(Long.parseLong(f[1],16));
     boolean match=next.equals(i.getFallThrough());
     for(Address target:i.getFlows())match|=next.equals(target);
     if(match)flow++;
     else if(i.getFlowType().isComputed()||i.getFlowType().isTerminal())indirect++;
     else throw new Exception("Control flow mismatch "+pc+" -> "+next);
   }
   if(completed!=76||flow+indirect!=completed)throw new Exception("Prefix incomplete");
   println("GHIDRA_PASS completed="+completed+" flow="+flow+" indirect_or_return="+indirect+" engine=NOT_RUN");
 }
}

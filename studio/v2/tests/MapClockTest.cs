using System;
using System.IO;
namespace MotronicNative {
internal static class MapClockTest {
 static void Main(){
  Data.Need(MapClock.NativeHz==12000000&&MapClock.NativeSlotTicks==480000,"native timebase");
  Data.Need(MapClock.UiHz==8000000&&MapClock.UiTick(480000)==320000&&MapClock.UiTick(732000016)==488000010,"UI timebase");
  for(int i=0;i<120;i++)Data.Need(MapClock.UiTick(i+2)>MapClock.UiTick(i),"ordering");
  string dir=Path.Combine(Path.GetTempPath(),"motronic-clock-"+Guid.NewGuid().ToString("N"));
  try {
   var tape=new VmFailureTape(MapClock.NativeHz);
   tape.Sent(0,"1 0 0 0 0 0 0 0");
   tape.Confirm(0,"S 0 0 480002 1 0 0 0 0 0 0 0 0 0 0");
   string path=tape.Save(dir,"test",new string[5],DateTime.UtcNow,"test","none",null);
   string body=File.ReadAllText(path);
   Data.Need(body.Contains("tick_hz=12000000")&&body.Contains("slot_nominal_ticks=480000")&&body.Contains("last_valid_S=S 0 0 480002"),"raw clock journal");
  } finally {if(Directory.Exists(dir))Directory.Delete(dir,true);}
  Console.WriteLine("PASS 12 MHz raw worker and journal, 8 MHz compatibility UI");
 }
}
}

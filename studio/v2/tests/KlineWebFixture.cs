using System;
using System.IO;
namespace MotronicNative {
// Browser fixture only. An accidental ECU connect cannot reach System.IO.Ports.
internal static class KlineWebFixture {
 public static void Main(string[] args) {
  var pack=Path.GetFullPath(args[0]);
  using(var host=new StudioHost(root=>new KlineConnection(pack,File.ReadAllBytes(Path.Combine(pack,"7951.bin")),
   (name,baud)=>{throw new InvalidOperationException("TEST_FORBIDS_PHYSICAL_SERIAL");}))) {
   host.Open();Console.WriteLine(host.Url);Console.Out.Flush();Console.ReadLine();
  }
 }
}
}

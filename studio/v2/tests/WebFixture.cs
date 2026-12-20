using System;
namespace MotronicNative {
 class Fixture {
  static void Main(){
   using(var host=new StudioHost()){
    host.Open(); Console.WriteLine(host.Url); Console.ReadLine();
   }
  }
 }
}

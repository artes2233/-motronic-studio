using System;
using System.Collections.Generic;
namespace MotronicNative {
 class Fixture {
  static void Main(string[] args){
   if(args.Length==1&&args[0]=="model"){
    var plant=new ApproxM50(new int[0]);plant.ResetStationary(82);
    var rows=new List<double[]>();int until=50;
    for(int i=0;i<400;i++){
     if(plant.Rpm>650)until=0;
     plant.Starter=i<until;
     plant.Set(i<100||i>=200?0:18,i>=300?28:20);
     plant.Load=i>=275?44:11;
     for(int j=0;j<4;j++)plant.Step(.01,null);
     rows.Add(new[]{plant.Rpm,plant.Ect,plant.MAFv,plant.TpsV,plant.Ubatt,plant.O2,plant.Afr,plant.Spark,plant.Injector,plant.Torque,plant.Iacv,plant.Dwell});
    }
    Console.WriteLine(Data.Json().Serialize(rows));return;
   }
   using(var host=new StudioHost()){
    host.Open(); Console.WriteLine(host.Url); Console.ReadLine();
   }
  }
 }
}

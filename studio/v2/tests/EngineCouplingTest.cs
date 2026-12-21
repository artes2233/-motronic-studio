using System;
using System.Globalization;
using System.Linq;

namespace MotronicNative {
internal static class EngineCouplingTest {
 static void Ok(bool check,string message){if(!check)throw new Exception(message);}
 static LogicalIoWindowReceipt J2(long slot,int raw,bool fuel=true,bool hso=true){
  long a=slot*480000,b=a+480000;
  var tokens=new long[]{slot,a,b,fuel?1:0,fuel?b-8:0,fuel?b-16:0,fuel?b-48:0,0,0,0,fuel?raw%256:0,fuel?raw/256:0,
    0,0,0,0,hso?1:0,hso?b-20:0,hso?1:0,0};
  return new LogicalIoWindowReceipt(("J2 "+String.Join(" ",tokens.Select(x=>x.ToString(CultureInfo.InvariantCulture)))).Split(' '));
 }
 static void Main(){
  const string id="abcdefghijklmnopqrstuvwxyz01abcd";
  var g=new EngineCoupling(id);
  Ok(g.Next("other",1,480000,J2(0,100),78,6).State=="NO_CONTIGUOUS_WINDOW","cross-run");
  Ok(g.Next(id,1,479999,J2(0,100),78,6).State=="NO_CONTIGUOUS_WINDOW","misaligned start");
  Ok(g.Next(id,2,960000,J2(0,100),78,6).State=="NO_CONTIGUOUS_WINDOW","skipped slot");
  var a=g.Next(id,1,480000,J2(0,100),78,6);
  Ok(a.State=="ACTIVE_HYPOTHESIS"&&a.Observed<480000&&a.Observed>0&&a.FromSlot==0,"activate adjacent");
  Ok(g.Next(id,1,480000,J2(0,250),78,6).State=="NO_CONTIGUOUS_WINDOW","no reuse after confirmation");
  var b=g.Next(id,2,960000,J2(1,120),78,6);
  var miss=g.Next(id,3,1440000,J2(2,0,false),78,6);
  Ok(miss.State=="FUEL_UNOBSERVED"&&!miss.FuelGs.HasValue&&!miss.Angle.HasValue,"gap does not fabricate cut or fallback");
  var spark=g.Next(id,4,1920000,J2(3,100,true,false),78,6);
  Ok(spark.State=="SPARK_HYPOTHESIS_UNAVAILABLE"&&spark.FuelGs.HasValue&&!spark.Angle.HasValue,"no spark inference without HSO");
  var recovery=g.Next(id,5,2400000,J2(4,100),98,6);
  Ok(recovery.State=="ACTIVE_HYPOTHESIS"&&recovery.Angle.Value!=a.Angle.Value,"qualified recovery with changed diagnostic code");
  var last=g.Next(id,6,2880000,J2(5,1000),78,6);
  Ok(last.State=="FUEL_RATIO_OUTSIDE_MODEL"&&!last.FuelGs.HasValue,"outside envelope");
  var x=EngineCoupling.Integrate(850,.01,6,a,0,0,16,3);
  var y=EngineCoupling.Integrate(850,.01,6,b,0,0,16,3);
  var z=EngineCoupling.Integrate(850,.01,6,spark,0,0,16,3);
  var u=EngineCoupling.Integrate(850,.01,6,miss,0,0,16,3);
  Ok(y.Rpm>x.Rpm&&y.Nm>x.Nm&&x.Nm>0&&z.Nm==0&&u.Nm==0,"causal fuel ratio and missing hypothesis");
  Ok(z.ChemicalJ>0&&z.CombustionJ==0&&u.ChemicalJ==0&&Math.Abs(y.ResidualJ)<1e-8,"conservation and distinct provenance");
  // Test the actual desktop plant/raw output functions, not a JS replacement.
  var p=new ApproxM50(Enumerable.Range(0,1024).Select(i=>i/8-40).ToArray());p.UncalibratedCoupling=true;p.IacHypothesis=1;
  p.Starter=true;p.CoupledActuation=a;p.Set(62,20);
  for(int i=0;i<32;i++)p.Step(.01,null);
  p.Starter=false;
  var pa=p.Fork();var pb=p.Fork();var no=p.Fork();
  pa.CoupledActuation=a;pb.CoupledActuation=b;no.CoupledActuation=miss;
  for(int i=0;i<4;i++){pa.Step(.01,null);pb.Step(.01,null);no.Step(.01,null);}
  Console.WriteLine("J2 fixture, no native guest: A={0:F4}, B={1:F4}, gap={2:F4}; next MAF ADC {3}/{4}/{5}",
    pa.Rpm,pb.Rpm,no.Rpm,pa.RawNow()[0],pb.RawNow()[0],no.RawNow()[0]);
  Ok(pb.Rpm>pa.Rpm&&pa.Rpm>no.Rpm&&no.Torque==0&&pb.RawNow().Length==6,"next inputs reflected in desktop plant");
  Ok(pb.RawNow()[0]>no.RawNow()[0],"different raw MAF for next virtual input");
 }
}
}

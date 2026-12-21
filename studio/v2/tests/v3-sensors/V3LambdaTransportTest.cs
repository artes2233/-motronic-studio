using System;
namespace MotronicNative {
internal static class V3LambdaTransportTest {
 static void Check(bool p,string m){if(!p)throw new Exception(m);}
 static void Close(double? x,double y,string label){Check(x.HasValue&&Math.Abs(x.Value-y)<1e-9,label);}
 static void Main(){
  var a=new V3LambdaTransport();
  var dt=.04;
  for(int k=1;k<=12;k++){
   var q=a.Step(k*dt,dt,.410257,410,1.278200);
   if(k<=11)Check(q.State==V3LambdaTransport.Status.WaitingForArrival&&!q.Volts.HasValue,"Startup leaked current lambda");
   else {Close(q.LastArrivedModelLambda,1.278200,"first gas must emerge after delay");Close(q.OriginTimeS,.04,"first origin");}
  }
  double voltsAtStep=0;
  for(int k=13;k<=27;k++){
   var q=a.Step(k*dt,dt,.560229,410,.568493);
   Close(q.LastArrivedModelLambda,1.278200,"held/older exhaust must not become current cylinder gas");
   Check(q.State==V3LambdaTransport.Status.ModelNarrowband&&q.Volts<.3,"lean exhaust cannot jump rich while prior gas is held");
   if(k==13){Close(q.OriginTimeS,.04,"hold the actual last arrival when nothing aged out");voltsAtStep=q.Volts.Value;}
  }
  var switched=a.Step(28*dt,dt,.560229,410,.568493);
  Close(switched.LastArrivedModelLambda,.568493,"rich pulse must eventually arrive");
  Close(switched.OriginTimeS,.52,"do not substitute a future sample");
  Check(switched.Volts>.5&&switched.Provenance=="V3_MODEL_NARROWBAND","delayed rich voltage must rise");
  var missing=a.Step(29*dt,dt,.56,410,null);
  Check(missing.State==V3LambdaTransport.Status.NoModelCombustion&&!missing.Volts.HasValue&&!missing.LastArrivedModelLambda.HasValue,"missing combustion must not fabricate measurement");
  Check(a.Step(30*dt,dt,.56,410,.94).State==V3LambdaTransport.Status.WaitingForArrival,"lost evidence populated transport");
  Check(a.Step(2.00,dt,.56,410,.94).State==V3LambdaTransport.Status.WaitingForArrival,"gap populated transport");
  var cold=new V3LambdaTransport();
  cold.Step(.04,dt,.05,20,.94);cold.Step(.08,dt,.05,20,.94);
  var c=cold.Step(.12,dt,.05,20,.94);
  Check(c.State==V3LambdaTransport.Status.ColdSensor&&!c.Volts.HasValue,"heater state must not become oxygen output");
  bool bad=false;try{cold.Step(.12,dt,.05,410,.94);}catch(ArgumentException){bad=true;}Check(bad,"nonmonotonic sample accepted");
  Console.WriteLine(FormattableString.Invariant($"PASS cold/unknown/clock; visible at step 0.52 s: {voltsAtStep:0.000000} V then at arrival 1.12 s: {switched.Volts:0.000000} V (virtual narrowband)"));
 }
}
}

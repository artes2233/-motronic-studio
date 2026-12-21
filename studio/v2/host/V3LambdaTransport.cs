using System;
using System.Collections.Generic;

namespace MotronicNative {
// Isolated virtual sensor hypothesis. Do not use this as measured lambda or a wideband input.
internal sealed class V3LambdaTransport {
 internal const string Source="V3_MODEL_NARROWBAND";
 internal enum Status { NoModelCombustion, WaitingForArrival, ColdSensor, ModelNarrowband }
 internal sealed class Report {
  internal readonly Status State;
  internal readonly double? Volts, LastArrivedModelLambda, OriginTimeS;
  internal string Provenance { get { return Source; } }
  internal Report(Status s,double? volts=null,double? lambda=null,double? at=null){
   State=s;Volts=volts;LastArrivedModelLambda=lambda;OriginTimeS=at;
  }
 }
 struct Sample {
  internal readonly double Time,Lambda;
  internal Sample(double t,double lambda){Time=t;Lambda=lambda;}
 }
 readonly Queue<Sample> transit=new Queue<Sample>();
 Sample? arrived;
 double previousTime=double.NaN;
 double filtered=.45;
 static bool Finite(double x){return !double.IsNaN(x)&&!double.IsInfinity(x);}
 static double Clamp(double x,double min,double max){return Math.Max(min,Math.Min(max,x));}
 internal static double DelayS(double mafGs){
  if(!Finite(mafGs)||mafGs<0)throw new ArgumentOutOfRangeException("mafGs");
  return Clamp(.045+1.8/Math.Max(1.5,mafGs+.5),.05,.90);
 }
 void ClearGas(){transit.Clear();arrived=null;filtered=.45;}
 // Construct once per model run. t is the end of this step, dt the interval since the preceding step.
 // Only pass a number when already qualified model combustion supplies the sample.
 // Null/stale combustion does not synthesize lean output. No electrical, native or hardware access.
 internal Report Step(double t,double dt,double delay,double sensorC,double? modelCylinderLambda){
  if(!Finite(t)||t<dt||!Finite(dt)||dt<.001||dt>.05||!Finite(delay)||delay<.05||delay>.90||!Finite(sensorC)||
   modelCylinderLambda.HasValue&&(!Finite(modelCylinderLambda.Value)||modelCylinderLambda.Value<=0))
   throw new ArgumentOutOfRangeException("virtual narrowband step");
  if(Finite(previousTime)){
   if(t<=previousTime)throw new ArgumentException("Model clock went backwards");
   if(Math.Abs(t-previousTime-dt)>1e-8)ClearGas();
  }
  previousTime=t;
  if(!modelCylinderLambda.HasValue){ClearGas();return new Report(Status.NoModelCombustion);}
  transit.Enqueue(new Sample(t,modelCylinderLambda.Value));
  while(transit.Count>0&&t-transit.Peek().Time+1e-10>=delay)arrived=transit.Dequeue();
  if(!arrived.HasValue)return new Report(Status.WaitingForArrival);
  var old=arrived.Value;double hot=Clamp((sensorC-150)/150,0,1);
  if(hot<=.01){filtered=.45;return new Report(Status.ColdSensor,null,old.Lambda,old.Time);}
  double x=Clamp((1-old.Lambda)*28,-20,20);
  double target=.45+hot*(.06+.84/(1+Math.Exp(-x))-.45);
  filtered+=(target-filtered)*Clamp(dt/.06,0,1);
  return new Report(Status.ModelNarrowband,filtered,old.Lambda,old.Time);
 }
}
}

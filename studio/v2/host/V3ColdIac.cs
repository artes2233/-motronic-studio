using System;
using System.Collections.Generic;
using System.Linq;

namespace MotronicNative {
 // Experimental relative command only: J1 HIGH fractions are not injector/valve-pin polarities or OEM airflow.
 // Does not own starter, torque, engine speed, calibration, temperature, or any native transport.
 internal sealed class V3ColdIac {
  internal const int ReferenceWindows=15; // 600 ms, about three times the existing 180 ms aperture lag
  internal const double ReferenceMaxSpread=.05, PercentPerDifference=85, ApertureLagS=.18;
  internal const string ActiveLabel="VM_LOGIC_COLD_EXPERIMENT";
  readonly string run;
  readonly int sign;
  readonly Queue<double> referenceSamples=new Queue<double>();
  long lastReceipt=-1;
  double? referenceDifference;
  double referenceAperture;
  internal struct Command {
   internal long SourceSlot;
   internal double High2,High3,ReferenceDifference,ReferenceAperture,Opening;
  }
  internal V3ColdIac(string runId,int polarity){
   Data.Need(!String.IsNullOrEmpty(runId)&&(polarity==1||polarity==-1),"Не задан знак модели холодного РХХ");
   run=runId;sign=polarity;
  }
  void ResetReference(){referenceSamples.Clear();referenceDifference=null;}
  internal Command? Next(string runId,long slot,long inputStart,IacWindowReceipt j,bool previousCombustion,bool starter,
   double rpm,double ect,int pedal,double aperture){
   if(!String.Equals(run,runId,StringComparison.Ordinal)||j==null||slot<1||j.Slot!=slot-1||
     j.Slot<=lastReceipt||j.End!=inputStart||j.Start<0||j.End<=j.Start||j.End-j.Start>MapClock.NativeSlotTicks+199){
    ResetReference();return null;
   }
   if(lastReceipt>=0&&j.Slot!=lastReceipt+1)ResetReference();
   lastReceipt=j.Slot;
   if(!previousCombustion||starter||!(rpm>350&&rpm<=6800)||!(ect>=-30&&ect<75)||pedal<0||pedal>=3||
      !(aperture>=0&&aperture<=100)){ResetReference();return null;}
   double span=j.End-j.Start,h2=j.Hso2.HighTicks/span,h3=j.Hso3.HighTicks/span,difference=h3-h2;
   if(!referenceDifference.HasValue){
    referenceSamples.Enqueue(difference);
    if(referenceSamples.Count>ReferenceWindows)referenceSamples.Dequeue();
    if(referenceSamples.Count<ReferenceWindows||referenceSamples.Max()-referenceSamples.Min()>ReferenceMaxSpread)return null;
    referenceDifference=referenceSamples.Average();referenceAperture=aperture;
   }
   var opening=Math.Min(100,Math.Max(0,referenceAperture+sign*PercentPerDifference*(difference-referenceDifference.Value)));
   return new Command{SourceSlot=j.Slot,High2=h2,High3=h3,ReferenceDifference=referenceDifference.Value,ReferenceAperture=referenceAperture,Opening=opening};
  }
 }
}

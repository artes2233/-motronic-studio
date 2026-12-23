namespace MotronicNative {
internal static class ModelThrottle {
 // Virtual sensor endpoints only. Closed 0.50 V is owner-reported;
 // 4.80 V (960 RAW10) gives headroom below the 7951 high fault rail.
 internal const double ClosedVolts=.50, FullVolts=4.80;
 internal static double Voltage(double pedalPercent){
  return ClosedVolts+(FullVolts-ClosedVolts)*(pedalPercent/100.0);
 }
}
}

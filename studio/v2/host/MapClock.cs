namespace MotronicNative {
internal static class MapClock {
 internal const int NativeHz=12000000, NativeSlotTicks=NativeHz/25, UiHz=8000000;
 // Map view keeps its original wire timebase. Validate and log raw worker ticks first.
 internal static long UiTick(long tick){return (tick/3)*2+(tick%3)*2/3;}
}
}

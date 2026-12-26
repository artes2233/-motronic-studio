using System;
using System.Collections.Generic;
using System.Globalization;
using System.Text.RegularExpressions;

namespace MotronicNative {
// The pinned Studio 2 map worker has no named DME31 request/reply channel by default.
// Neither S-frame model fields, generic RAM values, nor archives are named replies.
internal sealed class Dme31Boundary {
 public string status { get { return "UNAVAILABLE"; } }
 public string reason { get { return "BLOCKED_NATIVE_PROFILE"; } }
 public string kind { get { return "NONE"; } }
 public string run { get; private set; }
 public object[] samples { get { return Empty; } }
 static readonly object[] Empty=new object[0];

 internal Dme31Boundary(string runId) { run=runId; }
}

internal sealed class EngineDtcRecord12 {
 public int code { get; private set; }
 public string raw { get; private set; }

 internal EngineDtcRecord12(int codeValue, string rawFiveBytes) {
  code = codeValue;
  raw = rawFiveBytes;
 }
}

internal sealed class EngineDtcSnapshot12 {
 internal string Run;
 internal long Epoch;
 internal long Slot;
 internal long RequestTick;
 internal long ResponseTick;
 internal bool Complete;
 internal bool VerifiedEmpty;
 internal EngineDtcRecord12[] Records;
}

internal interface IEngineDtcProvider12 {
 EngineDtcSnapshot12 ReadCurrent(string runId, long slot, long nativeTick);
}

internal static class EngineDtcRegistry12 {
 static readonly object Gate = new object();
 static readonly Dictionary<string, IEngineDtcProvider12> Providers =
  new Dictionary<string, IEngineDtcProvider12>(StringComparer.Ordinal);
 static readonly Regex FiveByteHex =
  new Regex("^[0-9A-Fa-f]{2}( [0-9A-Fa-f]{2}){4}$", RegexOptions.Compiled);

 internal static void Attach(string runId, IEngineDtcProvider12 provider) {
  if (string.IsNullOrEmpty(runId) || provider == null) return;
  lock (Gate) {
   Providers[runId] = provider;
  }
 }

 internal static void Detach(string runId) {
  if (string.IsNullOrEmpty(runId)) return;
  lock (Gate) {
   Providers.Remove(runId);
  }
 }

 internal static object ResolveForFrame(string runId, long slot, long nativeTick, out long? diagnosticEpoch) {
  diagnosticEpoch = null;
  if (string.IsNullOrEmpty(runId)) return new Dme31Boundary(null);

  IEngineDtcProvider12 provider = null;
  lock (Gate) {
   Providers.TryGetValue(runId, out provider);
  }
  if (provider == null) return new Dme31Boundary(runId);

  EngineDtcSnapshot12 snap = provider.ReadCurrent(runId, slot, nativeTick);
  if (!IsValid(snap, runId, slot, nativeTick)) return new Dme31Boundary(runId);

  diagnosticEpoch = snap.Epoch;
  string dtcStatus = snap.VerifiedEmpty ? "VERIFIED_EMPTY" : "READ";
  object[] recs = snap.Records == null ? new object[0] : new object[snap.Records.Length];
  if (snap.Records != null) {
   for (int i = 0; i < snap.Records.Length; i++) {
    recs[i] = new { code = snap.Records[i].code, raw = snap.Records[i].raw };
   }
  }

  return new {
   schema = "studio-v2-engine-dtc/v1",
   kind = "DME31_VM",
   source = "B25_ENGINE_DME31",
   run = runId,
   status = "READY",
   epoch = snap.Epoch,
   sameEngineReadDtc = true,
   dtc = new {
    complete = true,
    run = runId,
    epoch = snap.Epoch,
    readId = runId + ":" + snap.Epoch.ToString(CultureInfo.InvariantCulture),
    slot = slot,
    clockHz = MapClock.NativeHz,
    requestTick = snap.RequestTick,
    responseTick = snap.ResponseTick,
    status = dtcStatus,
    records = recs
   }
  };
 }

 static bool IsValid(EngineDtcSnapshot12 s, string runId, long slot, long nativeTick) {
  if (s == null || !s.Complete || s.Run != runId || s.Epoch <= 0 || s.Slot != slot) return false;
  if (nativeTick < (slot + 1) * MapClock.NativeSlotTicks || nativeTick >= (slot + 1) * MapClock.NativeSlotTicks + 200)
   return false;
  if (s.RequestTick < 0 || s.ResponseTick <= s.RequestTick || s.ResponseTick > nativeTick) return false;
  if (nativeTick - s.ResponseTick >= MapClock.NativeSlotTicks) return false;

  int count = s.Records == null ? 0 : s.Records.Length;
  if (count > 24) return false;
  if (s.VerifiedEmpty) return count == 0;
  if (count == 0) return false;

  for (int i = 0; i < count; i++) {
   EngineDtcRecord12 r = s.Records[i];
   if (r == null || r.code <= 0 || r.code > 255 || r.raw == null || !FiveByteHex.IsMatch(r.raw))
    return false;
   int firstByte;
   if (!int.TryParse(r.raw.Substring(0, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture, out firstByte))
    return false;
   if (firstByte != r.code) return false;
  }
  return true;
 }
}
}

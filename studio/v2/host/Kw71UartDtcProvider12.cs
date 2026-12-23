using System;
using System.Collections.Generic;
using System.Globalization;

namespace MotronicNative {
// Read-only provider translating verified pure UART BMW KW71 (ISO 9141 / DS1)
// replies from the SAME running 7951/12 MHz owner process into EngineDtcSnapshot12.
// Guarantees:
//   - Zero direct ECU RAM reads, zero PC jumps, zero second ECU instance.
//   - Rejects unverified sessions (requires KW71_ID init=550081 + 0261200405 / 1267357951).
//   - Rejects incomplete/corrupt frames, non-monotonic ticks, or stale windows.
//   - Returns null on UNAVAILABLE/error so EngineDtcRegistry12 emits Dme31Boundary (UNAVAILABLE).
internal sealed class Kw71UartDtcProvider12 : IEngineDtcProvider12 {
 readonly object gate = new object();
 readonly string runId;
 long diagnosticEpoch;
 bool identifiedNormal;
 EngineDtcSnapshot12 latest;

 internal Kw71UartDtcProvider12(string activeRunId) {
  if (string.IsNullOrEmpty(activeRunId)) throw new ArgumentException("runId required");
  runId = activeRunId;
 }

 internal bool MarkIdentified(string kw71IdLine) {
  if (string.IsNullOrEmpty(kw71IdLine) || !kw71IdLine.StartsWith("KW71_ID ", StringComparison.Ordinal))
   return false;
  if (kw71IdLine.IndexOf("init=550081", StringComparison.OrdinalIgnoreCase) >= 0 &&
      kw71IdLine.IndexOf("id0=\"5040021620\"", StringComparison.Ordinal) >= 0 &&
      kw71IdLine.IndexOf("id1=\"1597537621\"", StringComparison.Ordinal) >= 0) {
   lock (gate) {
    identifiedNormal = true;
   }
   return true;
  }
  return false;
 }

 internal void Clear() {
  lock (gate) {
   latest = null;
  }
 }

 internal bool AcceptWorkerLine(string line, long slot) {
  lock (gate) {
   if (!identifiedNormal) {
    latest = null;
    return false;
   }
   EngineDtcSnapshot12 parsed = ParseWorkerLine(runId, diagnosticEpoch + 1, slot, line);
   if (parsed == null) {
    latest = null;
    return false;
   }
   diagnosticEpoch = parsed.Epoch;
   latest = parsed;
   return true;
  }
 }

 public EngineDtcSnapshot12 ReadCurrent(string requestedRunId, long slot, long nativeTick) {
  if (requestedRunId != runId) return null;
  lock (gate) {
   if (!identifiedNormal || latest == null) return null;
   if (latest.Slot != slot) return null;
   if (latest.ResponseTick > nativeTick || nativeTick - latest.ResponseTick >= MapClock.NativeSlotTicks)
    return null;
   return latest;
  }
 }

 internal static EngineDtcSnapshot12 ParseWorkerLine(string runId, long epoch, long slot, string line) {
  if (string.IsNullOrEmpty(line) || !line.StartsWith("KW71_FS ", StringComparison.Ordinal))
   return null;

  Dictionary<string, string> kv = new Dictionary<string, string>(StringComparer.Ordinal);
  string[] tokens = line.Trim().Split(new char[] { ' ' }, StringSplitOptions.RemoveEmptyEntries);
  for (int i = 1; i < tokens.Length; i++) {
   int eq = tokens[i].IndexOf('=');
   if (eq > 0 && eq < tokens[i].Length - 1)
    kv[tokens[i].Substring(0, eq)] = tokens[i].Substring(eq + 1);
  }

  string status;
  if (!kv.TryGetValue("status", out status) || status == "UNAVAILABLE")
   return null;

  long reqTick, repTick;
  if (!TryParseLong(kv, "t_req", out reqTick) ||
      !TryParseLong(kv, "t_rep", out repTick) ||
      reqTick < 0 || repTick <= reqTick)
   return null;

  string rawHex, payHex;
  byte[] raw = kv.TryGetValue("raw", out rawHex) ? ParseHex(rawHex) : new byte[0];
  byte[] payload = kv.TryGetValue("payload", out payHex) ? ParseHex(payHex) : new byte[0];

  // Strict KW71 0xFC frame check: [len, seq, 0xFC, ...payload, 0x03]
  if (raw.Length < 4 || raw[2] != 0xFC || raw[raw.Length - 1] != 0x03)
   return null;

  if (status == "VERIFIED_EMPTY") {
   return new EngineDtcSnapshot12 {
    Run = runId,
    Epoch = epoch,
    Slot = slot,
    RequestTick = reqTick,
    ResponseTick = repTick,
    Complete = true,
    VerifiedEmpty = true,
    Records = new EngineDtcRecord12[0]
   };
  }

  if (status != "READ" || payload.Length != 5 || payload[0] == 0x00)
   return null;

  string formatted = string.Format(
   CultureInfo.InvariantCulture,
   "{0:X2} {1:X2} {2:X2} {3:X2} {4:X2}",
   payload[0], payload[1], payload[2], payload[3], payload[4]);

  return new EngineDtcSnapshot12 {
   Run = runId,
   Epoch = epoch,
   Slot = slot,
   RequestTick = reqTick,
   ResponseTick = repTick,
   Complete = true,
   VerifiedEmpty = false,
   Records = new EngineDtcRecord12[] { new EngineDtcRecord12(payload[0], formatted) }
  };
 }

 static bool TryParseLong(Dictionary<string, string> kv, string key, out long value) {
  value = 0;
  string s;
  return kv.TryGetValue(key, out s) &&
         long.TryParse(s, NumberStyles.Integer, CultureInfo.InvariantCulture, out value);
 }

 static byte[] ParseHex(string hex) {
  if (string.IsNullOrEmpty(hex) || (hex.Length & 1) != 0) return new byte[0];
  byte[] bytes = new byte[hex.Length / 2];
  for (int i = 0; i < bytes.Length; i++) {
   byte b;
   if (!byte.TryParse(hex.Substring(i * 2, 2), NumberStyles.HexNumber, CultureInfo.InvariantCulture, out b))
    return new byte[0];
   bytes[i] = b;
  }
  return bytes;
 }
}
}

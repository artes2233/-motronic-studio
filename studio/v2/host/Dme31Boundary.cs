using System;

namespace MotronicNative {
// The pinned Studio 2 map worker has no named DME31 request/reply channel.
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
}

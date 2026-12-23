# Application-only named session acceptance probe

Run this pure .NET 8 test on a suitable .NET SDK (from `studio/wpf`):

    dotnet run -c Release --project ../tests/WpfQualifiedSessionProbe/WpfQualifiedSessionProbe.csproj

`QualifiedReadOnlySessionView` accepts only immutable named display observations already published by an injected, separately qualified provider for the supplied existing owner token. It has no default provider, discovery, source launch, acquisition, commands or adapter implementation. The interface is a precondition, not qualification evidence. The owner token is reference-based; a matching textual label does not establish same-session identity.

For a currently selected virtual presentation, a result can be displayed only if the owner/provenance, increasing sequence, chronological observation time and freshness all pass. A repeated identical current immutable object within its freshness interval is explicitly not a new result. Source unavailable, disable, stale/replayed/wrong-owner or origin, and close return no frame; no old model/fixture/archive values can be substituted. The accepted sequence and time boundary is not reset by temporary source absence.

The test uses neutral in-memory values and a fixture publication only to exercise acceptance branches. It never produces proof of actual engine/ECU measurements. It neither connects nor invokes a real source, device, virtual execution process or transport.

Current production WPF still has no independently qualified same-session provider exposed; the default VIRTUAL selection remains UNAVAILABLE. This probe checks only the application-level gate. The separate WpfNamedDiagnosticsViewProbe tests projection of accepted neutral numeric frames into the optional named-diagnostics card; the normal WPF constructor receives no qualified view. Neither probe establishes actual engine/ECU integration, provider registration, measurement acquisition, IDENT/DTC or visible Windows UI acceptance.

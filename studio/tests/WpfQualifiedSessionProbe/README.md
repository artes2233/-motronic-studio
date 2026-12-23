# Application-only named session acceptance probe

Run this pure .NET 8 test on a suitable .NET SDK (from `studio/wpf`):

    dotnet run -c Release --project ../tests/WpfQualifiedSessionProbe/WpfQualifiedSessionProbe.csproj

`QualifiedReadOnlySessionView` accepts only immutable named display observations already published by an injected, separately qualified provider for the supplied existing owner token. It has no default provider, discovery, source launch, acquisition, commands or adapter implementation. The interface is a precondition, not qualification evidence. The owner token is reference-based; a matching textual label does not establish same-session identity.

For a currently selected virtual presentation, a result can be displayed only if the owner/provenance, increasing sequence, chronological observation time and freshness all pass. A repeated identical current immutable object within its freshness interval is explicitly not a new result. Source unavailable, disable, stale/replayed/wrong-owner or origin, and close return no frame; no old model/fixture/archive values can be substituted. The accepted sequence and time boundary is not reset by temporary source absence.

The test uses neutral in-memory values and a fixture publication only to exercise acceptance branches. It never produces proof of actual engine/ECU measurements. It neither connects nor invokes a real source, device, virtual execution process or transport.

Current production WPF still has no qualified same-session provider exposed; the VIRTUAL source remains UNAVAILABLE. This patch adds an application-level contract and regression tests, not the missing virtual engine/ECU integration. No production source registration or view binding is altered. Native session evidence and Windows GUI acceptance remain separate requirements. The new pure probe should become a blocking CI test before release; no workflow is changed by this isolated patch.

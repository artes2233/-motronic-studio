# Qualified named diagnostics presentation

Run from studio/wpf:

```powershell
dotnet run -c Release --project ../tests/WpfNamedDiagnosticsViewProbe/WpfNamedDiagnosticsViewProbe.csproj
```

This neutral probe uses only immutable numeric observations already produced in application memory. It tests exact name and declared unit, partial/missing values, source selection, owner identity, freshness, unchanged result, invalid provenance, closing and clearing. It neither creates nor qualifies a real provider. It does not start a session, acquire data, operate a device, or test transport.

The WPF diagnostic card consumes only the existing, independently qualified, owner-bound application view if it was injected at construction. The normal StartupUri constructor receives none and displays UNAVAILABLE. No named number is treated as IDENT, DTC, an engine connection, or a live logger/engine frame. Actual native runtime and visible WPF acceptance remain separate.

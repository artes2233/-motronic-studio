# WPF local model collection lifecycle

Run from `studio/wpf`:

```powershell
dotnet run -c Release --project ../tests/WpfLocalAutoTuneScopeProbe/WpfLocalAutoTuneScopeProbe.csproj
```

The probe exercises only application state around already accepted neutral local samples. It checks collection identity, unavailable/invalid frames, source/reset invalidation, stopping, one-step local history/rollback and rejection of another run. It neither acquires measurements nor evaluates adjustment calculations, map outputs, devices, or an actual engine.

Native WPF window/dialog/OS input acceptance remains a separate test.

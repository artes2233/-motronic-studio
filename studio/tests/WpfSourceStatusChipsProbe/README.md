# WPF source status chips

Run from studio/wpf:

```powershell
dotnet run -c Release --project ../tests/WpfSourceStatusChipsProbe/WpfSourceStatusChipsProbe.csproj
```

Neutral checks cover selection without data, current local receipt, timeout, last paused frame, resume waiting for a new frame, and selected VIRTUAL versus independently accepted named numeric presentation. The local 1000 ms limit is a UI receipt-age policy, not a device cadence, source qualification, simulation-time constraint, or engine control. No device, provider, model acquisition, or visible WPF is run by this probe.

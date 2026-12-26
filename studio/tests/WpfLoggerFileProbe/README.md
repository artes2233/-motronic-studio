# Local MODEL logger file regression

Run from repository root on Windows or Linux with .NET 8 SDK:

```
dotnet run --project studio/tests/WpfLoggerFileProbe/WpfLoggerFileProbe.csproj
```

This program links production SessionLogger + LogIntervalStatistics with the neutral TelemetryFrame fixture. It uses generated MODEL/IMPORTED data and isolated temporary files only. No WPF application, ECU, physical connection or worker is started. It checks old-record preservation, exact A/B/CSV/MSL model-time roundtrip despite nonmonotonic observation time, malformed input rejection, and preservation of existing exports on validation failure.

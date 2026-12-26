# Local MODEL power presentation probe

Windows .NET 8: `dotnet run -c Release --project studio/tests/WpfModelPowerProbe/WpfModelPowerProbe.csproj`.

Only the existing pure presentation history and its separate native WPF read-only window are linked. The neutral samples verify units via P = M × angular speed, including signed negative resultant power, zero RPM and unavailable distinct from zero; fresh accepted same-run observations only; no duplicate/foreign/nonfinite input; start/stop/clear, bounded rolling/capture sizes, and clear on missing/pause/source/history reset. The unshown WPF window is actually measured; routed buttons exercise the actual local capture handlers and statuses. This does not launch the production app, model engine, native ECU or a vehicle, or prove displayed input/graphics performance in a full Windows run.

The main application reads only the same accepted local PLANT_ONLY frame and its owner's resultant net moment. This is not an engine brake-dyno result, a physical horsepower estimate, or measured power; no roller/gear simulation or forced-RPM controls are introduced.

# Native WPF MODEL controls smoke

From Windows PowerShell with .NET 8 SDK, in studio/wpf:

    dotnet run -c Release --project ../tests/WpfModelControlsSmoke/WpfModelControlsSmoke.csproj

This isolated runner compiles the production EngineWindow XAML and handlers, EngineTrendControl and logger interval controls/statistics, alongside a shape-checked neutral frame type. The fixture supports the base and the explicit model-time/snapshot extensions; unknown constructor parameters fail closed. The local SessionLogger helper is linked for the common time axis but no file operation is invoked. It directly instantiates those real WPF components and invokes their real routed button handlers and Slider.ValueChanged events. Its inputs and outgoing actions are deterministic in-memory fixtures. No production MainWindow, calibration loader, worker, external data source, serial/diagnostic or firmware assembly is linked or instantiated. The production frame declaration is compared as inert source text only.

Assertions cover native Loaded/ContentRendered, valid local MODEL frame presentation, callback routing, snapshot feedback suppression, unavailable-source guard and clear, fresh reopen, logger empty/populated controls, A-only statistics despite supplied B, invalid values, actual interval buttons, and clear. There is no OS-level input injection or physical starter/mouse-capture test. The test also does not claim to exercise the actual MainWindow owner, its launch path, its map editing handlers, or a full packaged application. Those remain separate acceptance cases.

A missing interactive WPF session is a test failure, not an automatic PASS. The workflow runs this and the independent isolated layout smoke before publishing the artifact. Current patch authoring environment was Linux without .NET SDK; native Windows runtime status is NOT_RUN.

### Explicit CI mode (noninteractive)

    dotnet run -c Release --project ../tests/WpfModelControlsSmoke/WpfModelControlsSmoke.csproj -- --layout-only

This mode constructs the same production controls and invokes their actual handlers with neutral fixtures on STA while measuring/arranging real WPF content, without showing a Window. Native rendering/ContentRendered and OS input are NOT_RUN. Default execution without a flag still strictly requires displayed-window readiness. A layout/handler exception fails both modes; this is not a fallback after a failed native run.

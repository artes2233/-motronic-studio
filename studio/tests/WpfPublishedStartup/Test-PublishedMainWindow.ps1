# Test ONLY on a disposable GitHub-hosted Windows runner. No operator input,
# external source, ECU, project file, firmware, worker or installer is used.
[CmdletBinding()]
param([Parameter(Mandatory)][string]$PublishDirectory)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
if ($env:GITHUB_ACTIONS -ne 'true' -or $env:RUNNER_ENVIRONMENT -ne 'github-hosted' -or $env:RUNNER_OS -ne 'Windows') {
    throw 'Refusing to open a window outside disposable GitHub-hosted Windows.'
}
$release=(Get-Item -LiteralPath $PublishDirectory).FullName
$manifest=Join-Path $release 'BUILD_INFO.txt'
$exe=Join-Path $release 'MotronicStudio.exe'
if (!(Test-Path -LiteralPath $exe -PathType Leaf) -or !(Test-Path -LiteralPath $manifest -PathType Leaf)) { throw 'Published payload missing.' }
$sha=(Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
if (@(Get-Content -LiteralPath $manifest | Where-Object { $_ -ceq "exe-sha256=$sha" }).Count -ne 1) { throw 'EXE does not match its release manifest.' }

function Test-CleanMainWindow {
    # No fallback to offscreen or a fixture when a real desktop is unavailable.
    if (![Environment]::UserInteractive -or [Diagnostics.Process]::GetCurrentProcess().SessionId -eq 0) {
        return 'NOT_RUN (runner has no interactive Windows desktop; process not started)'
    }
    $key=[Microsoft.Win32.Registry]::LocalMachine.OpenSubKey('HARDWARE\DEVICEMAP\SERIALCOMM')
    try {
        if ($null -ne $key -and $key.GetValueNames().Length -gt 0) {
            return 'NOT_RUN (runner has registered serial devices; process not started)'
        }
    } finally { if ($null -ne $key) { $key.Dispose() } }
    $prefs=Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'MotronicStudio'
    if (Test-Path -LiteralPath $prefs) { return 'NOT_RUN (existing application profile; process not started)' }
    $temp=[IO.Path]::GetFullPath((Get-Item -LiteralPath $env:RUNNER_TEMP).FullName)
    $root=Join-Path $temp ('motronic-startup-'+[guid]::NewGuid().ToString('N'))
    if (Test-Path -LiteralPath $root) { throw 'Smoke directory already exists.' }
    $workspace=(Get-Item -LiteralPath $env:GITHUB_WORKSPACE).FullName.TrimEnd('\')
    if ($root.StartsWith($workspace+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Must stage outside source checkout.' }
    Add-Type -AssemblyName UIAutomationClient
    Add-Type -AssemblyName UIAutomationTypes
    $app=$null
    try {
        # The two known loader roots are BaseDirectory minus five directories
        # and CurrentDirectory minus two. Both resolve below our empty tree.
        $dir=Join-Path $root 'a\b\c\d\e\f'
        [void][IO.Directory]::CreateDirectory($dir)
        $copy=Join-Path $dir 'MotronicStudio.exe'
        Copy-Item -LiteralPath $exe -Destination $copy
        if ((Get-FileHash -LiteralPath $copy -Algorithm SHA256).Hash.ToLowerInvariant() -cne $sha) { throw 'Copied EXE digest mismatch.' }
        foreach($relative in @('..\..\..\..\..','..\..')) {
            $candidate=[IO.Path]::GetFullPath((Join-Path $dir $relative))
            if (!$candidate.StartsWith($root+'\',[StringComparison]::OrdinalIgnoreCase)) { throw 'Candidate outside test directory.' }
            foreach($name in @('firmware','calibration')) {
                if (Test-Path -LiteralPath (Join-Path $candidate $name)) { throw 'Found unexpected firmware/calibration directory.' }
            }
        }
        $start=New-Object Diagnostics.ProcessStartInfo
        $start.FileName=$copy
        $start.WorkingDirectory=$dir
        $start.UseShellExecute=$false
        $start.EnvironmentVariables['DOTNET_BUNDLE_EXTRACT_BASE_DIR']=Join-Path $dir 'bundle'
        $app=[Diagnostics.Process]::Start($start)
        $timer=[Diagnostics.Stopwatch]::StartNew()
        $ready=$false
        $seen='no main window'
        while($timer.Elapsed.TotalSeconds -lt 40) {
            $app.Refresh()
            if($app.HasExited) { throw "Production process exited during startup: exit=$($app.ExitCode); $seen." }
            if($app.MainWindowHandle -ne [IntPtr]::Zero) {
                try {
                    $window=[System.Windows.Automation.AutomationElement]::FromHandle($app.MainWindowHandle)
                    $state=$window.Current
                    if($state.ProcessId -ne $app.Id) { throw 'Main window belongs to a different process.' }
                    $seen='main window found; waiting for actual controls and accepted local model frame'
                    if(!$state.IsOffscreen -and $state.BoundingRectangle.Width -gt 0 -and $state.BoundingRectangle.Height -gt 0 -and
                       $state.Name.StartsWith('Motronic Studio 2.0 (WPF)')) {
                        $names=@{}
                        foreach($id in @('BinStatusText','PlantStateText','SourceCombo','TabTuneBtn')) {
                            $condition=[System.Windows.Automation.PropertyCondition]::new([System.Windows.Automation.AutomationElement]::AutomationIdProperty,$id)
                            $view=$window.FindFirst([System.Windows.Automation.TreeScope]::Descendants,$condition)
                            if ($null -ne $view) { $names[$id]=[string]$view.Current.Name }
                        }
                        $seen='native main window; observed IDs: '+(($names.Keys | Sort-Object) -join ',')
                        if ($names.ContainsKey('SourceCombo') -and $names.ContainsKey('TabTuneBtn') -and
                            $names.ContainsKey('BinStatusText') -and $names['BinStatusText'].StartsWith('BIN/XDF ') -and
                            $names.ContainsKey('PlantStateText') -and $names['PlantStateText'].StartsWith('PLANT_ONLY ')) {
                            $ready=$true
                            break
                        }
                    }
                } catch [System.Windows.Automation.ElementNotAvailableException] { $seen='transient window recreation' }
            }
            Start-Sleep -Milliseconds 180
        }
        if(!$ready) { throw "No verified native startup in 40 seconds: $seen." }
        # Closing the window is the only dispatched window action; never click
        # buttons, select a source, send keys, or invoke transport.
        if(!$app.CloseMainWindow() -or !$app.WaitForExit(8000)) { throw 'Main window did not close normally.' }
        if($app.ExitCode -ne 0) { throw "Application exited with $($app.ExitCode)." }
        if(Test-Path -LiteralPath (Join-Path $prefs 'crash.log')) { throw 'A new crash log was created.' }
        return 'PASS (published EXE; visible production MainWindow; no BIN/XDF; PLANT_ONLY; normal close/exit 0)'
    } finally {
        if($null -ne $app) { try { if(!$app.HasExited) { $app.Kill(); [void]$app.WaitForExit(5000) } } finally { $app.Dispose() } }
        if(Test-Path -LiteralPath $root) { Remove-Item -LiteralPath $root -Recurse -Force }
    }
}
try { $status=Test-CleanMainWindow; Write-Host "Published production WPF: $status" }
catch { "Published production WPF: FAIL - $($_.Exception.Message)" | Out-File -FilePath $env:GITHUB_STEP_SUMMARY -Append -Encoding utf8; throw }
"Published production WPF: $status" | Out-File -FilePath $env:GITHUB_STEP_SUMMARY -Append -Encoding utf8
# Keep the packaging input to its existing two files. Do not clobber unrelated
# build or installer evidence. Write only after a verified success or explicit skip.
$lines=@(Get-Content -LiteralPath $manifest -Encoding utf8)
if (@($lines | Where-Object { $_ -like 'windows-runtime=*' }).Count -ne 1) { throw 'Invalid windows-runtime field.' }
$lines | ForEach-Object { if($_ -like 'windows-runtime=*') { "windows-runtime=$status" } else { $_ } } | Set-Content -LiteralPath $manifest -Encoding utf8

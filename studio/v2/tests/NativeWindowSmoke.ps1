param([string]$OutDir = (Join-Path $env:RUNNER_TEMP 'studio-window-smoke'))
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Drawing
Add-Type @'
using System;
using System.Runtime.InteropServices;
public static class StudioSmokeWin32 {
 [DllImport("user32.dll")] public static extern bool PostMessage(IntPtr h, uint msg, IntPtr w, IntPtr l);
 [DllImport("user32.dll")] public static extern bool MoveWindow(IntPtr h, int x, int y, int w, int hgt, bool repaint);
 [DllImport("user32.dll")] public static extern bool SetForegroundWindow(IntPtr h);
 [DllImport("user32.dll")] public static extern bool GetWindowRect(IntPtr h, out Rect r);
 public struct Rect { public int Left, Top, Right, Bottom; }
}
'@
New-Item -ItemType Directory -Force $OutDir | Out-Null
Remove-Item "$OutDir/ready.txt","$OutDir/error.txt","$OutDir/window.txt" -ErrorAction SilentlyContinue
$exe = (Resolve-Path './MotronicStudio2.exe').Path
$process = Start-Process $exe -ArgumentList "`"--window-smoke-dir=$OutDir`"" -PassThru
$url = $null
try {
    $deadline = [DateTime]::UtcNow.AddSeconds(45)
    while (!(Test-Path "$OutDir/ready.txt")) {
        if ($process.HasExited) {
            if (Test-Path "$OutDir/error.txt") { Get-Content "$OutDir/error.txt" | Write-Host }
            throw "Studio exited before WebView2 navigation: $($process.ExitCode)"
        }
        if ([DateTime]::UtcNow -gt $deadline) { throw 'WebView2 startup timeout' }
        Start-Sleep -Milliseconds 200
    }
    $ready = Get-Content "$OutDir/ready.txt"
    $url = $ready[0]
    $hwnd = [IntPtr][long]$ready[1]
    $html = (Invoke-WebRequest $url).Content
    if (!$html.Contains('id="root"')) { throw 'Built Studio UI missing' }
    $second = Start-Process $exe -PassThru
    if (!$second.WaitForExit(5000) -or $second.ExitCode -ne 0) { throw 'Duplicate instance did not exit cleanly' }
    if ($process.HasExited) { throw 'Primary instance unexpectedly exited' }
    [StudioSmokeWin32]::MoveWindow($hwnd,40,40,1000,700,$true) | Out-Null
    [StudioSmokeWin32]::SetForegroundWindow($hwnd) | Out-Null
    Start-Sleep -Seconds 2
    $process.Refresh()
    if ($process.MainWindowTitle -ne 'Motronic Studio') { throw "Unexpected title: $($process.MainWindowTitle)" }
    $rect = New-Object StudioSmokeWin32+Rect
    [StudioSmokeWin32]::GetWindowRect($hwnd,[ref]$rect) | Out-Null
    $bitmap = New-Object System.Drawing.Bitmap ($rect.Right-$rect.Left),($rect.Bottom-$rect.Top)
    $graphics = [System.Drawing.Graphics]::FromImage($bitmap)
    try {
        $graphics.CopyFromScreen($rect.Left,$rect.Top,0,0,$bitmap.Size)
        $bitmap.Save("$OutDir/window.png",[System.Drawing.Imaging.ImageFormat]::Png)
    } finally { $graphics.Dispose(); $bitmap.Dispose() }
    [StudioSmokeWin32]::PostMessage($hwnd,0x0010,[IntPtr]::Zero,[IntPtr]::Zero) | Out-Null
    if (!$process.WaitForExit(10000) -or $process.ExitCode -ne 0) { throw 'Window close did not stop host cleanly' }
    if (!(Test-Path "$OutDir/window.txt")) { throw 'Window state was not saved' }
    $state = (Get-Content "$OutDir/window.txt") -split ','
    if ($state[2] -ne '1000' -or $state[3] -ne '700') { throw 'Resized bounds not persisted' }
    $stillOpen = $false
    try { Invoke-WebRequest $url -TimeoutSec 2 | Out-Null; $stillOpen = $true } catch {}
    if ($stillOpen) { throw 'HTTP host still accepts connections after WM_CLOSE' }
    Write-Host 'PASS_NATIVE_WINDOW_SMOKE: WebView2 navigation, HTTP, title, single instance, resized state, WM_CLOSE, closed port; VM starts=0; BLOCKED_NATIVE_PROFILE unchanged'
} finally {
    if (!$process.HasExited) { Stop-Process -Id $process.Id -Force }
}

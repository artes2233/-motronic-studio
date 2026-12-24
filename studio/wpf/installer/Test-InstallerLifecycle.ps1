# Execute only on the disposable Windows image in motronic-wpf.yml. Never starts MotronicStudio.exe.
[CmdletBinding()]
param()
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

if ($env:GITHUB_ACTIONS -cne 'true' -or $env:RUNNER_OS -cne 'Windows' -or
    $env:MOTRONIC_RUNNER_ENVIRONMENT -cne 'github-hosted' -or $env:GITHUB_RUN_ID -notmatch '^\d+$' -or
    $env:GITHUB_SHA -cnotmatch '^[a-f0-9]{40}$') {
    throw 'This installation test is restricted to a disposable GitHub-hosted Windows runner.'
}
$publish = (Get-Item -LiteralPath (Join-Path $PSScriptRoot '..\publish')).FullName
$output = (Get-Item -LiteralPath (Join-Path $PSScriptRoot '..\installer-output')).FullName
$setup = Join-Path $output 'MotronicStudio-2.0-win-x64-setup.exe'
$build = @(Get-Content -LiteralPath (Join-Path $output 'INSTALLER_BUILD_INFO.txt'))
function Field([string]$key) {
    $prefix = $key + '='
    $lines = @($build | Where-Object { $_.StartsWith($prefix, [StringComparison]::Ordinal) })
    if ($lines.Count -ne 1) { throw "Expected exactly one $key in installer build manifest." }
    $lines[0].Substring($prefix.Length)
}
function Hash([string]$file) {
    (Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash.ToLowerInvariant()
}
if ((Field 'commit') -cne $env:GITHUB_SHA -or (Field 'ci-run') -cne $env:GITHUB_RUN_ID -or
    (Field 'installer') -cne [IO.Path]::GetFileName($setup) -or (Field 'installer-sha256') -cne (Hash $setup) -or
    (Field 'app-exe-sha256') -cne (Hash (Join-Path $publish 'MotronicStudio.exe'))) {
    throw 'Refusing setup: manifest does not match this run and its exact EXEs.'
}
$dir = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'Programs\MotronicStudioWpf'
$userData = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'MotronicStudio\Wpf'
$settings = Join-Path $userData 'workspace-layout-v1.xml'
$link = Join-Path ([Environment]::GetFolderPath('Programs')) 'Motronic Studio WPF.lnk'
$desktop = Join-Path ([Environment]::GetFolderPath('DesktopDirectory')) 'Motronic Studio WPF.lnk'
$reg = 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\MotronicStudio-Wpf-win-x64-per-user_is1'
foreach ($item in @($dir, $link, $desktop, $reg)) {
    if (Test-Path -LiteralPath $item) { throw "Refusing to touch a pre-existing installation: $item" }
}
if (-not (Test-Path -LiteralPath $settings)) {
    [IO.Directory]::CreateDirectory($userData) | Out-Null
    [IO.File]::WriteAllText($settings, '<workspace name="installer-preservation-probe" />')
}
$keep = Hash $settings
$exe = Join-Path $dir 'MotronicStudio.exe'
$manifest = Join-Path $dir 'BUILD_INFO.txt'
$uninstaller = Join-Path $dir 'unins000.exe'
function Run-SetupTool([string]$file, [string]$stage) {
    $log = Join-Path $env:RUNNER_TEMP "motronic-$stage-$env:GITHUB_RUN_ID.log"
    $p = Start-Process -FilePath $file -ArgumentList @('/VERYSILENT', '/SUPPRESSMSGBOXES', '/NORESTART', ('/LOG="{0}"' -f $log)) -Wait -PassThru
    if ($p.ExitCode -ne 0) {
        if (Test-Path -LiteralPath $log) { Get-Content -LiteralPath $log -Tail 30 | Write-Host }
        throw "$stage exited with code $($p.ExitCode)."
    }
}
foreach ($stage in @('install','reinstall')) {
    Run-SetupTool $setup $stage
    if ((Hash $exe) -cne (Field 'app-exe-sha256') -or (Hash $manifest) -cne (Hash (Join-Path $publish 'BUILD_INFO.txt'))) {
        throw "Installed EXE or BUILD_INFO differs from portable Release after $stage."
    }
    if ((Hash $settings) -cne $keep -or -not (Test-Path -LiteralPath $link -PathType Leaf) -or
        (Test-Path -LiteralPath $desktop) -or -not (Test-Path -LiteralPath $reg) -or
        -not (Test-Path -LiteralPath $uninstaller -PathType Leaf)) {
        throw "Incorrect per-user files, shortcuts, uninstall registration or settings after $stage."
    }
    $shortcut = (New-Object -ComObject WScript.Shell).CreateShortcut($link)
    if ([IO.Path]::GetFullPath($shortcut.TargetPath) -ine $exe) { throw "Unexpected Start menu target after $stage." }
    Write-Host "PASS: $stage, matching installed payload, default shortcuts and settings."
}
Run-SetupTool $uninstaller 'uninstall'
$end = [DateTime]::UtcNow.AddSeconds(20)
do {
    $left = @(@($exe,$manifest,$uninstaller,$link,$reg) | Where-Object { Test-Path -LiteralPath $_ })
    if ($left.Count -eq 0) { break }
    Start-Sleep -Milliseconds 250
} while ([DateTime]::UtcNow -lt $end)
if ($left.Count -ne 0 -or (Hash $settings) -cne $keep) { throw "Uninstall removed settings or left installation entries: $left" }
# No cleanup by deleting profile folders: the runner is ephemeral. PASS is written only after every check.
@(
    "commit=$env:GITHUB_SHA"
    "ci-run=$env:GITHUB_RUN_ID"
    "installer-sha256=$(Hash $setup)"
    'unattended-install-reinstall-uninstall=PASS'
    'installed-exe-and-manifest-match-portable=PASS'
    'start-menu-target-default-desktop-choice-settings-preserved=PASS'
    'interactive-install-standard-user-uac=NOT_RUN'
    'application-launch-by-installer-smoke=NOT_RUN'
    'virtual-ecu-physical-car=NOT_RUN'
) | Set-Content -LiteralPath (Join-Path $output 'INSTALLER_ACCEPTANCE.txt') -Encoding utf8
Write-Host 'PASS: unattended removal and settings preservation. No application, ECU or device was started.'

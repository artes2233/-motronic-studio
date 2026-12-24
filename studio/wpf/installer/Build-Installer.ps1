[CmdletBinding()]
param(
    [string]$PublishDirectory = (Join-Path $PSScriptRoot '..\publish'),
    [string]$OutputDirectory = (Join-Path $PSScriptRoot '..\installer-output'),
    [string]$ExpectedCommit = '',
    [string]$ExpectedRunId = '',
    [switch]$ValidateOnly,
    [switch]$SkipIfCompilerMissing
)
Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

function Get-ValidatedReleasePayload([string]$Directory) {
    $dir = Get-Item -LiteralPath $Directory
    if (-not $dir.PSIsContainer -or ($dir.Attributes -band [IO.FileAttributes]::ReparsePoint)) {
        throw 'Expected a real publish directory (not a junction or symlink).'
    }
    # Exact allowlist; in particular reject native sidecars, drivers and any bundled data.
    $entries = @(Get-ChildItem -LiteralPath $dir.FullName -Force)
    if ($entries.Count -ne 2 -or @($entries | Where-Object {
        $_.PSIsContainer -or ($_.Attributes -band [IO.FileAttributes]::ReparsePoint) -or
        $_.Name -cnotin @('MotronicStudio.exe', 'BUILD_INFO.txt')
    }).Count -ne 0) {
        throw 'Publish must contain exactly MotronicStudio.exe and BUILD_INFO.txt. Do not drop extra required DLLs: rebuild the self-contained single-file CI artifact.'
    }
    $exe = Get-Item -LiteralPath (Join-Path $dir.FullName 'MotronicStudio.exe')
    $manifest = Get-Item -LiteralPath (Join-Path $dir.FullName 'BUILD_INFO.txt')
    if ($exe.Length -le 0 -or $manifest.Length -le 0 -or $manifest.Length -gt 65536) {
        throw 'Invalid size for executable or build manifest.'
    }
    $fields = @{}
    foreach ($line in Get-Content -LiteralPath $manifest.FullName) {
        if ($line -cmatch '^(?<key>[a-z][a-z0-9-]*)=(?<value>.*)$') {
            $key = $Matches['key']
            if ($fields.ContainsKey($key)) { throw "Duplicate BUILD_INFO field: $key" }
            $fields[$key] = $Matches['value']
        }
    }
    foreach ($key in @('commit','run','framework','runtime','self-contained','exe','exe-bytes','exe-sha256','windows-build')) {
        if (-not $fields.ContainsKey($key)) { throw "Missing BUILD_INFO field: $key" }
    }
    if ($fields['commit'] -cnotmatch '^[0-9a-f]{40}$' -or $fields['run'] -notmatch '^[0-9]+$' -or
        $fields['framework'] -cne 'net8.0-windows' -or $fields['runtime'] -cne 'win-x64' -or
        $fields['self-contained'] -cne 'true' -or $fields['exe'] -cne 'MotronicStudio.exe' -or
        -not $fields['windows-build'].StartsWith('PASS (')) { throw 'Unexpected build identity in BUILD_INFO.' }
    if ($ExpectedCommit -and $fields['commit'] -cne $ExpectedCommit) { throw 'CI commit mismatch.' }
    if ($ExpectedRunId -and $fields['run'] -cne $ExpectedRunId) { throw 'CI run mismatch.' }
    $length = 0L
    if ($fields['exe-bytes'] -notmatch '^[0-9]+$' -or
        -not [long]::TryParse($fields['exe-bytes'], [ref]$length) -or $length -ne $exe.Length) {
        throw 'Executable length mismatch.'
    }
    $sha = (Get-FileHash -LiteralPath $exe.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    if ($fields['exe-sha256'] -cnotmatch '^[0-9a-f]{64}$' -or $fields['exe-sha256'] -cne $sha) {
        throw 'Executable SHA-256 mismatch.'
    }
    [pscustomobject]@{
        Directory = $dir.FullName
        Executable = $exe.FullName
        Manifest = $manifest.FullName
        ManifestHash = (Get-FileHash -LiteralPath $manifest.FullName -Algorithm SHA256).Hash
        Sha256 = $sha
        Commit = $fields['commit']
        Run = $fields['run']
    }
}

function Find-InnoCompiler {
    $found = Get-Command ISCC.exe -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($null -ne $found) { return $found.Source }
    foreach ($parent in @([Environment]::GetFolderPath('ProgramFilesX86'), [Environment]::GetFolderPath('ProgramFiles'))) {
        if ([string]::IsNullOrWhiteSpace($parent)) { continue }
        foreach ($version in @('6','7')) {
            $candidate = Join-Path $parent "Inno Setup $version\ISCC.exe"
            if (Test-Path -LiteralPath $candidate -PathType Leaf) { return $candidate }
        }
    }
    return $null
}

$release = Get-ValidatedReleasePayload $PublishDirectory
Write-Host "PASS: exact allowlist, input SHA-256, CI commit and run verified ($($release.Run), $($release.Commit))."
if ($ValidateOnly) { return }
$output = [IO.Path]::GetFullPath($OutputDirectory)
$source = $release.Directory.TrimEnd([IO.Path]::DirectorySeparatorChar, [IO.Path]::AltDirectorySeparatorChar)
if ($output.Equals($source, [StringComparison]::OrdinalIgnoreCase) -or
    $output.StartsWith($source + [IO.Path]::DirectorySeparatorChar, [StringComparison]::OrdinalIgnoreCase)) {
    throw 'Output directory must be separate from publish.'
}
if (Test-Path -LiteralPath $output) { throw 'Installer output directory already exists; use a fresh path.' }
$compiler = Find-InnoCompiler
if (-not $compiler) {
    if ($SkipIfCompilerMissing) { Write-Warning 'NOT_RUN: Inno Setup compiler absent; no installer created.'; return }
    throw 'ISCC.exe not found. Install Inno Setup 6.3+ manually from the official source or add its compiler to PATH.'
}
# ISCC from PATH may be a package-manager shim. Let the actual compiler enforce
# the version floor in MotronicStudio.iss and report its own engine version.
Write-Host "ISCC launcher: $compiler"
$stage = Join-Path ([IO.Path]::GetTempPath()) ('motronic-wpf-installer-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $stage | Out-Null
try {
    Copy-Item -LiteralPath $release.Executable -Destination (Join-Path $stage 'MotronicStudio.exe')
    Copy-Item -LiteralPath $release.Manifest -Destination (Join-Path $stage 'BUILD_INFO.txt')
    if ((Get-FileHash -LiteralPath (Join-Path $stage 'MotronicStudio.exe') -Algorithm SHA256).Hash.ToLowerInvariant() -cne $release.Sha256 -or
        (Get-FileHash -LiteralPath (Join-Path $stage 'BUILD_INFO.txt') -Algorithm SHA256).Hash -cne $release.ManifestHash) {
        throw 'Staged input changed during copy.'
    }
    $iss = Join-Path $stage 'MotronicStudio.iss'
    Copy-Item -LiteralPath (Join-Path $PSScriptRoot 'MotronicStudio.iss') -Destination $iss
    # Capture stdout (including the engine's version banner); stderr remains
    # visible. Check the native exit code before accepting any output.
    $compileLog = @(& $compiler $iss)
    $compileExit = $LASTEXITCODE
    $compileLog | ForEach-Object { Write-Host $_ }
    if ($compileExit -ne 0) { throw "ISCC compilation failed (exit $compileExit)." }
    $headers = @($compileLog | Select-String -Pattern '^\s*Compiler engine version:\s+(.+?)\s*$')
    if ($headers.Count -ne 1) { throw 'ISCC did not report one unambiguous compiler engine version.' }
    $engine = $headers[0].Matches[0].Groups[1].Value
    if ($engine -notmatch '\b\d+\.\d+\.\d+\b') { throw "Missing numeric compiler engine version in: $engine" }
    $built = Get-Item -LiteralPath (Join-Path $stage 'output\MotronicStudio-2.0-win-x64-setup.exe')
    if ($built.Length -le 0) { throw 'Empty installer output.' }
    New-Item -ItemType Directory -Path $output | Out-Null
    $destination = Join-Path $output $built.Name
    Copy-Item -LiteralPath $built.FullName -Destination $destination
    $hash = (Get-FileHash -LiteralPath $destination -Algorithm SHA256).Hash.ToLowerInvariant()
    @(
        'Motronic Studio 2.0 WPF installer'
        "commit=$($release.Commit)"
        "ci-run=$($release.Run)"
        "app-exe-sha256=$($release.Sha256)"
        "installer=$($built.Name)"
        "installer-sha256=$hash"
        "compiler=$engine"
        'compile=PASS'
        'scope=compiler-only (see separate INSTALLER_ACCEPTANCE.txt for CI unattended lifecycle)'
        'virtual-ecu=NOT_RUN'
    ) | Set-Content -LiteralPath (Join-Path $output 'INSTALLER_BUILD_INFO.txt') -Encoding utf8
    Write-Host "PASS: installer compilation and output hash. Runtime/install tests NOT_RUN. $destination"
}
finally {
    # Only this invocation's newly-created private GUID directory is removed.
    Remove-Item -LiteralPath $stage -Recurse -Force
}

$ErrorActionPreference = 'Stop'
foreach ($line in Get-Content (Join-Path $PSScriptRoot 'SHA256SUMS')) {
    $hash, $name = $line -split '\s+', 2
    $file = Join-Path $PSScriptRoot $name.Trim()
    if (!(Test-Path $file)) { throw "Missing vendored SDK file: $file" }
    $sha = [System.Security.Cryptography.SHA256]::Create()
    try { $actual = [BitConverter]::ToString($sha.ComputeHash([IO.File]::ReadAllBytes($file))).Replace('-', '') }
    finally { $sha.Dispose() }
    if ($actual -ne $hash) {
        throw "Vendored WebView2 SDK checksum mismatch: $file. Restore the pinned files; see vendor/WebView2/README.md."
    }
}
Write-Host 'PASS: vendored WebView2 SDK 1.0.2903.40 (no network restore)'

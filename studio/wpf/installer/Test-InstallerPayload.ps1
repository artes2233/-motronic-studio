Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

# Pure validation tests; the fake EXE is text and is never executed/compiled into an installer.
$root = Join-Path ([IO.Path]::GetTempPath()) ('motronic-wpf-payload-test-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $root | Out-Null
$builder = Join-Path $PSScriptRoot 'Build-Installer.ps1'
$exe = Join-Path $root 'MotronicStudio.exe'
$manifest = Join-Path $root 'BUILD_INFO.txt'
$commit = '0123456789abcdef0123456789abcdef01234567'
function Must-Reject([string]$reason, [scriptblock]$action) {
    $rejected = $false
    try { & $action } catch {
        if (-not $_.Exception.Message.Contains($reason)) { throw }
        $rejected = $true
    }
    if (-not $rejected) { throw "Expected rejection: $reason" }
    Write-Host "PASS rejection: $reason"
}
try {
    [IO.File]::WriteAllText($exe, 'neutral-only')
    $sha = (Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
    $lines = @("commit=$commit", 'run=42', 'framework=net8.0-windows', 'runtime=win-x64',
        'self-contained=true', 'exe=MotronicStudio.exe', "exe-bytes=$((Get-Item -LiteralPath $exe).Length)",
        "exe-sha256=$sha", 'windows-build=PASS (neutral fixture)')
    $lines | Set-Content -LiteralPath $manifest
    & $builder -PublishDirectory $root -ExpectedCommit $commit -ExpectedRunId 42 -ValidateOnly
    Must-Reject 'CI commit mismatch' { & $builder -PublishDirectory $root -ExpectedCommit ('a' * 40) -ValidateOnly }
    Must-Reject 'CI run mismatch' { & $builder -PublishDirectory $root -ExpectedRunId 43 -ValidateOnly }
    [IO.File]::WriteAllText($exe, 'neutral-else')
    Must-Reject 'SHA-256 mismatch' { & $builder -PublishDirectory $root -ValidateOnly }
    [IO.File]::WriteAllText($exe, 'neutral-only')
    Add-Content -LiteralPath $manifest -Value 'run=42'
    Must-Reject 'Duplicate BUILD_INFO field' { & $builder -PublishDirectory $root -ValidateOnly }
    $lines | Set-Content -LiteralPath $manifest
    New-Item -ItemType File -Path (Join-Path $root 'unrecognized.dll') | Out-Null
    Must-Reject 'Publish must contain exactly' { & $builder -PublishDirectory $root -ValidateOnly }
    Remove-Item -LiteralPath (Join-Path $root 'unrecognized.dll')
    Remove-Item -LiteralPath $manifest
    Must-Reject 'Publish must contain exactly' { & $builder -PublishDirectory $root -ValidateOnly }
    Write-Host 'PASS: seven packaging input checks; no installer or application executed.'
}
finally {
    Remove-Item -LiteralPath $root -Recurse -Force
}

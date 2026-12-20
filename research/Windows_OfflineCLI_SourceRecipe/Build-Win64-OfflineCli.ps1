[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$ShareLogZip,
    [Parameter(Mandatory=$true)][string]$NewBuildDirectory,
    [string]$Compiler='D:\deepseekHarness\_tools\mingw\bin\g++.exe',
    [switch]$Compile
)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
$ExpectedZip='662a2bf73b80e5afe821ee211a8d9b92fd03738a3056d0a48afb1ffda3e93b57'
$ExpectedGcc='9c2577eacb115c305d7a1a0b10aa0b16d0b7b697824e151d190c62b21dd2eb8c'
$ExpectedObjdump='31e0217183b137c154df9fb87e0a1e18c85cac3d61cc3ca71083ca70d965cc8c'
$Files=[ordered]@{
    'bench.cpp'='ce1baa70303b170fa63a200162f39e28c85d07a580e5c7323694c8ff1753e13b'
    'core58.inc'='9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963'
    'board.inc'='43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b'
}
function Confirm-Sha([string]$Path,[string]$Expected) {
    $actual=(Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash.ToLowerInvariant()
    if($actual -ne $Expected){throw "SHA-256 mismatch: $Path"}
    return $actual
}
function Get-PEMachine([string]$Path) {
    $f=[IO.File]::OpenRead($Path)
    try {
        $r=[IO.BinaryReader]::new($f)
        if($f.Length -lt 128 -or $r.ReadUInt16() -ne 0x5a4d){throw 'Output is not MZ'}
        $f.Position=0x3c
        $off=$r.ReadUInt32()
        if($off -lt 64 -or $off -gt ($f.Length-26)){throw 'Invalid PE offset'}
        $f.Position=$off
        if($r.ReadUInt32() -ne 0x4550){throw 'Output is not PE'}
        $machine=$r.ReadUInt16()
        $f.Position=$off+24
        if($r.ReadUInt16() -ne 0x20b){throw 'Output is not PE32+'}
        return $machine
    } finally {$f.Dispose()}
}
if([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT){throw 'Use this recipe only on Windows.'}
if(-not [Environment]::Is64BitOperatingSystem -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64'){
    throw 'Use AMD64 Windows / 64-bit PowerShell.'
}
$source=(Get-Item -LiteralPath $ShareLogZip).FullName
if((Get-Item -LiteralPath $source).Length -gt 1MB){throw 'Unexpected input archive size'}
$zipHash=Confirm-Sha $source $ExpectedZip
$out=[IO.Path]::GetFullPath($NewBuildDirectory)
if($out -notmatch '^[A-Za-z]:\[A-Za-z0-9_ .\-]+$' -or $out -eq [IO.Path]::GetPathRoot($out) -or (Test-Path -LiteralPath $out)){
    throw 'Use a new explicit local ASCII directory; the path must not exist.'
}
$par=[IO.Directory]::GetParent($out)
if(-not $par.Exists){throw 'Parent directory must already exist'}
while($null -ne $par){
    if($par.Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Reparse points are not allowed in the build path'}
    $par=$par.Parent
}
$gcc=$null;$objdump=$null
if($Compile){
    $tool=(Get-Item -LiteralPath $Compiler)
    if($tool.PSIsContainer -or ($tool.Attributes -band [IO.FileAttributes]::ReparsePoint)){throw 'Compiler must be the inspected regular PE file'}
    $gcc=$tool.FullName
    $objdump=Join-Path $tool.Directory.FullName 'objdump.exe'
    $null=Confirm-Sha $gcc $ExpectedGcc
    $null=Confirm-Sha $objdump $ExpectedObjdump
    if((Get-PEMachine $gcc) -ne 0x8664 -or (Get-PEMachine $objdump) -ne 0x8664){throw 'Expected AMD64 compiler and inspector'}
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
# Inspect and pin exact member byte buffers before creating anything.
$buffers=@{}
$stream=[IO.File]::OpenRead($source)
try {
    $sha=[Security.Cryptography.SHA256]::Create()
    try {$opened=([BitConverter]::ToString($sha.ComputeHash($stream))).Replace('-','').ToLowerInvariant()}
    finally {$sha.Dispose()}
    if($opened -ne $ExpectedZip){throw 'Opened archive SHA-256 mismatch'}
    $stream.Position=0
    $z=[IO.Compression.ZipArchive]::new($stream,[IO.Compression.ZipArchiveMode]::Read,$true)
    try {
        foreach($name in $Files.Keys){
            $members=@($z.Entries|Where-Object {$_.FullName -ceq $name})
            if($members.Count -ne 1 -or $members[0].Length -gt 256KB){throw "Invalid member: $name"}
            $input=$members[0].Open();$buffer=[IO.MemoryStream]::new()
            try {$input.CopyTo($buffer);$b=$buffer.ToArray()}
            finally {$input.Dispose();$buffer.Dispose()}
            $sha=[Security.Cryptography.SHA256]::Create()
            try {$observed=([BitConverter]::ToString($sha.ComputeHash($b))).Replace('-','').ToLowerInvariant()}
            finally {$sha.Dispose()}
            if($observed -ne $Files[$name]){throw "Pinned source mismatch: $name"}
            $buffers[$name]=$b
        }
    } finally {$z.Dispose()}
} finally {$stream.Dispose()}
[IO.Directory]::CreateDirectory($out)|Out-Null
foreach($name in $Files.Keys){
    $dst=[IO.File]::Open((Join-Path $out $name),[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
    try {$b=$buffers[$name];$dst.Write($b,0,$b.Length)}
    finally {$dst.Dispose()}
}
$report=[ordered]@{ status='verified_source_only';zip_sha256=$zipHash;members=$Files;exe_executed=$false }
if($Compile){
    $envNames=@('PATH','TEMP','TMP','GCC_EXEC_PREFIX','COMPILER_PATH','LIBRARY_PATH','CPATH','CPLUS_INCLUDE_PATH','C_INCLUDE_PATH','OBJC_INCLUDE_PATH','DEPENDENCIES_OUTPUT','SUNPRO_DEPENDENCIES','GCC_COMPARE_DEBUG','COLLECT_GCC_OPTIONS','RC')
    $saved=@{}
    foreach($n in $envNames){$saved[$n]=[Environment]::GetEnvironmentVariable($n,'Process');[Environment]::SetEnvironmentVariable($n,$null,'Process')}
    $env:PATH=(Split-Path -Parent $gcc)+';'+$env:SystemRoot+'\System32;'+$env:SystemRoot
    $tmp=Join-Path $out 'tmp'
    [IO.Directory]::CreateDirectory($tmp)|Out-Null
    $env:TEMP=$tmp;$env:TMP=$tmp
    Push-Location -LiteralPath $out
    try {
        $gccArgs=@('-O2','-fwrapv','-std=c++17','-static','-static-libgcc','-static-libstdc++','bench.cpp','-o','bench405.exe')
        & $gcc @gccArgs
        if($LASTEXITCODE -ne 0){throw "Compiler exited $LASTEXITCODE"}
        $exe=Join-Path $out 'bench405.exe'
        if((Get-PEMachine $exe) -ne 0x8664){throw 'Output is not a Windows x64 PE'}
        # Read headers only. Never execute bench405.exe.
        $pe=@(& $objdump -p $exe)
        if($LASTEXITCODE -ne 0){throw 'objdump failed'}
        $imports=@(foreach($line in $pe){if($line -match '^\s*DLL Name:\s*(\S+)\s*$'){$Matches[1].ToLowerInvariant()}})
        $imports=@($imports|Sort-Object -Unique)
        if($imports.Count -eq 0){throw 'No PE import table found'}
        foreach($dll in $imports){
            if($dll -notmatch '^(kernel32|kernelbase|msvcrt|ucrtbase|ntdll|advapi32)\.dll$|^api-ms-win-(crt|core)-[a-z0-9-]+\.dll$'){
                throw "Unreviewed direct PE dependency: $dll"
            }
        }
        $report['status']='compiled_not_executed'
        $report['machine']='AMD64 PE32+'
        $report['direct_pe_imports']=$imports
        $report['compiler_sha256']=$ExpectedGcc
        $report['objdump_sha256']=$ExpectedObjdump
        $report['flags']=$gccArgs
        $report['exe_sha256']=(Get-FileHash -LiteralPath $exe -Algorithm SHA256).Hash.ToLowerInvariant()
    } finally {
        Pop-Location
        foreach($n in $envNames){[Environment]::SetEnvironmentVariable($n,$saved[$n],'Process')}
    }
}
$path=Join-Path $out 'build_manifest.json'
$f=[IO.File]::Open($path,[IO.FileMode]::CreateNew,[IO.FileAccess]::Write,[IO.FileShare]::None)
try {$w=[IO.StreamWriter]::new($f,[Text.UTF8Encoding]::new($false));try{$w.WriteLine(($report|ConvertTo-Json -Depth 6))}finally{$w.Dispose()}}
finally {$f.Dispose()}
$report|ConvertTo-Json -Depth 6

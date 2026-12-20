[CmdletBinding()]
param(
 [Parameter(Mandatory=$true)][ValidatePattern('^[0-9a-fA-F]{64}$')][string]$AcceptedWorkerSha,
 [Parameter(Mandatory=$true)][string]$NewOutput
)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
if([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64'){throw '64-bit Windows PowerShell required'}
if($AcceptedWorkerSha -ieq '981dc7b024c29dd0687c5e3326e619bebe469e84809f115e34fd0b5285349161'){throw 'Unbounded worker is not permitted'}
function CheckDir([string]$dir){
 $d=[IO.DirectoryInfo]::new($dir)
 while($null -ne $d){if(!$d.Exists -or ($d.Attributes -band [IO.FileAttributes]::ReparsePoint)){throw 'Directory must exist and not be reparse point'};$d=$d.Parent}
}
$root=[IO.Path]::GetFullPath($PSScriptRoot)
CheckDir $root
$original=@((Join-Path $root 'bench_bounded.exe'),(Join-Path $HOME 'Downloads\M50B25_KAT_AT_0261200405_1427750_E34.bin'),(Join-Path $HOME 'Downloads\m31_405_internal_rom.bin'),(Join-Path $root 'validation_adc_scenario.csv'))
$expected=@($AcceptedWorkerSha,'57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822','5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8','df8212582a5979008d5b6d8ff0940a52f97adabdd11a8e430b6d44811db79531')
$out=[IO.Path]::GetFullPath($NewOutput)
if(([IO.Path]::GetDirectoryName($out) -cne $root) -or ([IO.Path]::GetFileName($out) -cnotmatch '^proof_[A-Za-z0-9_]{1,40}$') -or (Test-Path -LiteralPath $out)){throw 'Supply a new local direct child proof_NAME'}
$locks=@()
try {
 for($i=0;$i -lt 4;$i++){
   $p=$original[$i]; CheckDir ([IO.Path]::GetDirectoryName($p))
   $item=Get-Item -LiteralPath $p
   if($item.PSIsContainer -or ($item.Attributes -band [IO.FileAttributes]::ReparsePoint)){throw 'Unexpected input object'}
   $f=[IO.File]::Open($p,[IO.FileMode]::Open,[IO.FileAccess]::Read,[IO.FileShare]::Read)
   $locks+=,$f
   if($f.Length -gt 8MB){throw 'Input over size limit'}
   $h=[Security.Cryptography.SHA256]::Create()
   try{$digest=([BitConverter]::ToString($h.ComputeHash($f))).Replace('-','')}finally{$h.Dispose()}
   if($digest -ine $expected[$i]){throw "Pinned input mismatch: $p"}
 }
 Add-Type -Path (Join-Path $root 'job.cs') -ErrorAction Stop
 New-Item -ItemType Directory -Path $out -ErrorAction Stop|Out-Null
 CheckDir $out
 $status=[MotronicJob]::RunPinned($original[0],$original[1],$original[2],$original[3],$out)
 if($status -ne 0){throw "Worker exit $status; outputs are not evidence"}
 $trace=Join-Path $out 'trace.csv'
 if((Get-FileHash -LiteralPath $trace -Algorithm SHA256).Hash -ine '1036bca90a41bc4e17c2a006f87d7d9bfd051da8ad4d876490bac63a4e4b201a'){throw 'Trace differs from accepted evidence'}
 Get-Content -LiteralPath (Join-Path $out 'summary.txt')
}finally{foreach($f in $locks){$f.Dispose()}}

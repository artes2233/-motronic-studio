[CmdletBinding()]
param()
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
if([Environment]::OSVersion.Platform -ne [PlatformID]::Win32NT -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64'){throw 'AMD64 Windows PowerShell required'}
Add-Type -AssemblyName System.IO.Compression
Add-Type -AssemblyName System.IO.Compression.FileSystem
$root = Join-Path $HOME 'Motronic405_WinBuild'
$out = Join-Path $root 'Bounded_User'
$base = Join-Path $root 'Output_User'
$dl = Join-Path $HOME 'Downloads'
$gcc = 'D:\deepseekHarness\_tools\mingw\bin\g++.exe'
$obj = 'D:\deepseekHarness\_tools\mingw\bin\objdump.exe'
function CleanDir([string]$Path) {
 $d=[IO.DirectoryInfo]::new($Path)
 while($null -ne $d){if(!$d.Exists -or ($d.Attributes -band [IO.FileAttributes]::ReparsePoint)){throw "Unexpected directory: $Path"};$d=$d.Parent}
}
function ExactFile([string]$Path,[string]$SHA) {
 $it=Get-Item -LiteralPath $Path
 if($it.PSIsContainer -or ($it.Attributes -band [IO.FileAttributes]::ReparsePoint) -or (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash -ine $SHA){throw "Pinned file mismatch: $Path"}
}
function ExactZip([string]$Name,[string]$Hash) {
 $matches=@(Get-ChildItem -LiteralPath $dl -File | Where-Object { $_.Name -match ('^'+[regex]::Escape($Name)+'(?: \([0-9]+\))?\.zip$') } | Where-Object { (Get-FileHash -LiteralPath $_.FullName -Algorithm SHA256).Hash -ieq $Hash })
 if($matches.Count -lt 1){throw "Download missing or SHA mismatch: $Name.zip"}
 ExactFile $matches[0].FullName $Hash
 $matches[0].FullName
}
function Member([string]$Zip,[string]$N,[string]$Destination,[int]$Max) {
 $z=[IO.Compression.ZipFile]::OpenRead($Zip)
 try {
  $e=@($z.Entries|Where-Object FullName -ceq $N)
  if($e.Count -ne 1 -or $e[0].Length -gt $Max){throw "Invalid ZIP member: $N"}
  [IO.Compression.ZipFileExtensions]::ExtractToFile($e[0],$Destination,$false)
 } finally {$z.Dispose()}
}
CleanDir $root; CleanDir $base; CleanDir $dl
if(Test-Path -LiteralPath $out){throw "Build directory already exists: $out"}
$bounded=ExactZip 'Motronic_405_Bounded_Windows_Runner_Source' 'b13d7b0c2d484e7ce22c80e47d162d4e036be9ca277aa0310495158e4559344c'
$fixture=ExactZip 'Motronic_405_Windows_OfflineCLI_SourceRecipe' '50aeddb56f6e1dcfd6192e66614d9064344324ca96b7f09d31f2b429f609ebf5'
$inputs=[ordered]@{'bench.cpp'='ce1baa70303b170fa63a200162f39e28c85d07a580e5c7323694c8ff1753e13b';'core58.inc'='9b187a44bfdc9a9ef85ead280b9c55b713756470071bd056a277cbcff9e7c963';'board.inc'='43dccd6ef6a438e6463002542cb2c17f35a0d325111331a8c3b0534151f07a9b'}
foreach($n in $inputs.Keys){ExactFile (Join-Path $base $n) $inputs[$n]}
ExactFile $gcc '9c2577eacb115c305d7a1a0b10aa0b16d0b7b697824e151d190c62b21dd2eb8c'
ExactFile $obj '31e0217183b137c154df9fb87e0a1e18c85cac3d61cc3ca71083ca70d965cc8c'
$s=[IO.File]::ReadAllText((Join-Path $base 'bench.cpp'))
foreach($pair in @(
 @{a='static ofstream adc_out,write_out;'; b=('#include "bounded.inc"'+[char]10+'static bounded::File adc_out,write_out;')},
 @{a='ofstream trace('; b='bounded::File trace('},
 @{a='auto summary=ofstream(dir/"summary.txt");'; b='bounded::File summary(dir/"summary.txt");'},
 @{a='summary<<report.str();cout<<report.str();'; b=('summary<<report.str();'+[char]10+' for(auto* f:{&trace,&frames,&speed,&maps,&diag,&stats,&summary,&adc_out,&write_out})f->finish();'+[char]10+' cout<<report.str();')}
)){
 if(([regex]::Matches($s,[regex]::Escape($pair.a))).Count -ne 1){throw 'Unexpected source context'}
 $s=$s.Replace($pair.a,$pair.b)
}
if($s.Contains('ofstream') -or !$s.Contains('->finish()')){throw 'Patch mismatch'}
New-Item -Path $out -ItemType Directory -ErrorAction Stop | Out-Null
CleanDir $out
foreach($n in @('core58.inc','board.inc')){ $destination=Join-Path $out $n;[IO.File]::Copy((Join-Path $base $n),$destination,$false);ExactFile $destination $inputs[$n] }
foreach($n in @('bounded.inc','job.cs','Run-PinnedFixture.ps1')){ Member $bounded $n (Join-Path $out $n) 32768 }
Member $fixture 'validation_adc_scenario.csv' (Join-Path $out 'validation_adc_scenario.csv') 300000
ExactFile (Join-Path $out 'validation_adc_scenario.csv') 'df8212582a5979008d5b6d8ff0940a52f97adabdd11a8e430b6d44811db79531'
$f=[IO.File]::Open((Join-Path $out 'bench_bounded.cpp'),[IO.FileMode]::CreateNew)
try { $w=[IO.StreamWriter]::new($f,[Text.UTF8Encoding]::new($false)); try{$w.Write($s)}finally{$w.Dispose()} } finally {$f.Dispose()}
$tmp=Join-Path $out 'tmp'; New-Item -ItemType Directory -Path $tmp|Out-Null
$vars=@('PATH','TEMP','TMP','GCC_EXEC_PREFIX','COMPILER_PATH','LIBRARY_PATH','CPATH','CPLUS_INCLUDE_PATH','C_INCLUDE_PATH','OBJC_INCLUDE_PATH','DEPENDENCIES_OUTPUT','SUNPRO_DEPENDENCIES','GCC_COMPARE_DEBUG','COLLECT_GCC_OPTIONS','RC')
$saved=@{}
foreach($n in $vars){$saved[$n]=[Environment]::GetEnvironmentVariable($n,'Process');[Environment]::SetEnvironmentVariable($n,$null,'Process')}
Push-Location -LiteralPath $out
try {
 $env:PATH=(Split-Path -Parent $gcc)+';'+$env:SystemRoot+'\System32;'+$env:SystemRoot
 $env:TEMP=$tmp;$env:TMP=$tmp
 & $gcc '-O2' '-fwrapv' '-std=c++17' '-static' '-static-libgcc' '-static-libstdc++' 'bench_bounded.cpp' '-o' 'bench_bounded.exe'
 if($LASTEXITCODE -ne 0){throw "Compiler exit $LASTEXITCODE"}
 $pe=@(& $obj -p (Join-Path $out 'bench_bounded.exe'))
 if($LASTEXITCODE -ne 0 -or !($pe -match 'file format pei-x86-64')){throw 'Windows x64 PE inspection failed'}
 $imports=@(foreach($l in $pe){if($l -match '^\s*DLL Name:\s*(\S+)\s*$'){$Matches[1].ToLowerInvariant()}})
 if($imports.Count -eq 0 -or ($imports -notmatch '^(kernel32|kernelbase|msvcrt|ucrtbase|ntdll|advapi32)\.dll$|^api-ms-win-(crt|core)-[a-z0-9-]+\.dll$')){throw 'Unexpected PE import table'}
 Add-Type -Path (Join-Path $out 'job.cs') -OutputAssembly (Join-Path $out 'MotronicJob.dll') -ErrorAction Stop
 $m=[ordered]@{status='compiled_not_executed';worker_sha256=(Get-FileHash -LiteralPath (Join-Path $out 'bench_bounded.exe')).Hash;job_sha256=(Get-FileHash -LiteralPath (Join-Path $out 'MotronicJob.dll')).Hash;source_sha256=(Get-FileHash -LiteralPath (Join-Path $out 'bench_bounded.cpp')).Hash;direct_imports=$imports;worker_executed=$false;job_tested=$false}
 $report=$m|ConvertTo-Json -Depth 4
 $mf=[IO.File]::Open((Join-Path $out 'build_bounded_manifest.json'),[IO.FileMode]::CreateNew)
 try{ $w=[IO.StreamWriter]::new($mf,[Text.UTF8Encoding]::new($false));try{$w.WriteLine($report)}finally{$w.Dispose()} }finally{$mf.Dispose()}
 $report
}finally{
 Pop-Location
 foreach($n in $vars){[Environment]::SetEnvironmentVariable($n,$saved[$n],'Process')}
}

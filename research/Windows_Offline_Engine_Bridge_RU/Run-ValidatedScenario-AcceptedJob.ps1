# Requires PowerShell 7, already verified installed on this Windows computer.
[CmdletBinding()]
param([Parameter(Mandatory=$true)][string]$Config,[Parameter(Mandatory=$true)][ValidatePattern('^run_[A-Za-z0-9_]{1,40}$')][string]$Name,[switch]$PrepareOnly,[switch]$CheckOnly)
Set-StrictMode -Version Latest
$ErrorActionPreference='Stop'
if($PSVersionTable.PSVersion.Major -lt 7 -or !$IsWindows -or $env:PROCESSOR_ARCHITECTURE -ne 'AMD64'){throw 'Use PowerShell 7 x64 on Windows'}
$root=Join-Path $HOME 'Motronic405_WinBuild\Bounded_User'
$work=Join-Path $root $Name
$statusDir=Join-Path $work 'result'
$acceptedJob=Join-Path $root 'MotronicJob.dll'
$jobPin='b227e9836e6b5ccc05c93c5464a10c35330e256a6f10da226d6ba424d4e946db'
$profile=[ordered]@{runner='f389f1a2a4c87bbee839fc84082099c3186f85772ffa3d349e85f32f9a737e2d';rom='57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822';mask='5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8'}
function SafeDir([string]$p){$d=[IO.DirectoryInfo]::new($p);while($null -ne $d){if(!$d.Exists -or ($d.Attributes -band [IO.FileAttributes]::ReparsePoint)){throw "Bad directory: $p"};$d=$d.Parent}}
function LockRead([string]$p,[int]$max){
 $it=Get-Item -LiteralPath $p;SafeDir $it.DirectoryName
 if($it.PSIsContainer -or ($it.Attributes -band [IO.FileAttributes]::ReparsePoint)){throw "Bad input: $p"}
 $f=[IO.File]::Open($it.FullName,'Open','Read','Read')
 if($f.Length -gt $max){$f.Dispose();throw "Input too large: $p"};$f
}
function StreamSha($f){$f.Position=0;$sha=[Security.Cryptography.SHA256]::Create();try{[Convert]::ToHexString($sha.ComputeHash($f)).ToLowerInvariant()}finally{$sha.Dispose();$f.Position=0}}
function WriteNew([string]$p,[byte[]]$b){$f=[IO.File]::Open($p,'CreateNew','Write','None');try{$f.Write($b,0,$b.Length)}finally{$f.Dispose()}}
function StrictObject($x,[string[]]$names){
 if($x.ValueKind -ne 'Object'){throw 'Expected JSON object'}
 $m=[Collections.Generic.Dictionary[string,System.Text.Json.JsonElement]]::new([StringComparer]::Ordinal)
 foreach($k in $x.EnumerateObject()){
  if($names -cnotcontains $k.Name -or !$m.TryAdd($k.Name,$k.Value)){throw "Unexpected or duplicate JSON key: $($k.Name)"}
 }
 if($m.Count -ne $names.Count){throw 'Missing JSON key'}
 return ,$m
}
function StrictInt($x,[long]$lo,[long]$hi){
 [long]$v=0
 if($x.ValueKind -ne 'Number' -or $x.GetRawText() -cnotmatch '^-?(?:0|[1-9][0-9]*)$' -or !$x.TryGetInt64([ref]$v) -or $v -lt $lo -or $v -gt $hi){throw "Expected JSON integer $lo..$hi"}
 $v
}
$full=[IO.Path]::GetFullPath($Config)
$utf=[Text.UTF8Encoding]::new($false,$true)
$cv=LockRead $full 65536
try{$q=[IO.StreamReader]::new($cv,$utf,$false,4096,$true);try{$doc=[System.Text.Json.JsonDocument]::Parse($q.ReadToEnd())}finally{$q.Dispose()}}finally{$cv.Dispose()}
try{
 $c=StrictObject $doc.RootElement @('schema','rpm_nominal','adc_raw10','phase_enabled','duration_model_cycles','steps')
 if($c['schema'].ValueKind -ne 'String' -or $c['schema'].GetString() -cne 'motronic405-bench-v1'){throw 'Wrong schema'}
 $rpm=StrictInt $c['rpm_nominal'] 0 6500;if($rpm -and $rpm -lt 500){throw 'RPM must be zero or 500..6500'}
 $end=StrictInt $c['duration_model_cycles'] 2000000 80000000
 if($c['adc_raw10'].ValueKind -ne 'Array' -or $c['adc_raw10'].GetArrayLength() -ne 8){throw 'Eight ADC channels required'}
 $adc=@(foreach($a in $c['adc_raw10'].EnumerateArray()){StrictInt $a 0 1023})
 if($c['phase_enabled'].ValueKind -notin @('True','False')){throw 'Expected phase Boolean'}
 $phase=$c['phase_enabled'].GetBoolean()
 if($c['steps'].ValueKind -ne 'Array' -or $c['steps'].GetArrayLength() -gt 32){throw 'At most 32 ADC steps allowed'}
 $seen=[Collections.Generic.HashSet[string]]::new()
 $steps=@(foreach($x in $c['steps'].EnumerateArray()){
  $a=StrictObject $x @('cycle','adc_channel','raw10')
  $t=StrictInt $a['cycle'] 1 ($end-1);$k=StrictInt $a['adc_channel'] 0 7;$v=StrictInt $a['raw10'] 0 1023
  if(!$seen.Add("$t/${k}")){throw 'Repeated cycle/channel'}
  [ordered]@{cycle=$t;adc_channel=$k;raw10=$v}
 })
}finally{$doc.Dispose()}
$norm=[ordered]@{schema='motronic405-bench-v1';rpm_nominal=$rpm;adc_raw10=$adc;phase_enabled=$phase;duration_model_cycles=$end;steps=$steps}
# Chronological merge of bounded manual events and generated HSI/cam edges.
$events=[Collections.Generic.SortedDictionary[long,string]]::new()
function AddEvent([long]$t,[int]$priority,[string]$k,[int]$i,[int]$v){
 $key=$t*32+$priority+$i
 if($events.Count -ge 160000 -or $events.ContainsKey($key)){throw 'Event limit or collision'}
 $events.Add($key,('{0};{1};{2};{3}' -f $t,$k,$i,$v))
}
AddEvent 0 0 BOARD 0 32;AddEvent 0 1 P23 0 1
for($k=0;$k -lt 8;$k++){AddEvent 0 2 ADC $k $adc[$k]}
foreach($a in $steps){AddEvent $a.cycle 2 ADC $a.adc_channel $a.raw10}
if($rpm){
 function Tick([long]$k){120000+[long][Math]::Floor((8000000*$k+$rpm)/(2*$rpm))}
 for($g=0;(Tick (120*$g+1)) -lt $end;$g++){
  for($k=1;$k -le 116;$k++){$t=Tick (120*$g+$k);if($t -ge $end){break};AddEvent $t 12 HSI 1 ($k%2)}
  if($phase -and ($g%2)){$t=Tick (120*$g+3);if($t -lt $end){AddEvent $t 16 P23 0 0};if(($t+5000) -lt $end){AddEvent ($t+5000) 16 P23 0 1}}
 }
}
$tape=$utf.GetBytes(($events.Values -join "`n")+"`n")
if($tape.Length -gt 4MB){throw 'Tape size exceeds limit'}
$computedTapeSha=[Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($tape)).ToLowerInvariant()
if($CheckOnly){[ordered]@{scenario_sha256=$computedTapeSha;scenario_events=$events.Count;duration_model_cycles=$end}|ConvertTo-Json -Compress;return}
SafeDir $root
if(Test-Path -LiteralPath $work){throw 'Output already exists'}
New-Item -ItemType Directory -Path $work|Out-Null
SafeDir $work
$canon=Join-Path $work 'bench-v1.json';$tapePath=Join-Path $work 'scenario.csv'
WriteNew $canon $utf.GetBytes((ConvertTo-Json -InputObject $norm -Depth 8 -Compress)+"`n")
WriteNew $tapePath $tape
$locks=[Collections.Generic.List[IO.FileStream]]::new()
try{
 $tf=LockRead $tapePath 4MB;$locks.Add($tf);$tapeSha=StreamSha $tf
 if($tapeSha -cne $computedTapeSha){throw 'Staged tape changed'}
 $cf=LockRead $canon 64KB;$locks.Add($cf);$configSha=StreamSha $cf
 $prep=[ordered]@{schema='motronic405-win-prep/v1';config_sha256=$configSha;scenario_sha256=$tapeSha;scenario_events=$events.Count;duration_model_cycles=$end;inputs_sha256=$profile;renderer_sha256='79115fe2045997a4b84b51b675c076e816194e2e08bf215efd8cb2e776488af7'}
 WriteNew (Join-Path $work 'prep.json') $utf.GetBytes((ConvertTo-Json -InputObject $prep -Depth 6)+"`n")
 if($PrepareOnly){$prep|ConvertTo-Json -Depth 6;return}
 if($end -ne 36000000){throw 'Variable horizon is prepare-only until the distinct Job launcher passes Windows acceptance; set 36000000 for this runner'}
 $paths=@((Join-Path $root 'bench_bounded.exe'),(Join-Path $HOME 'Downloads\M50B25_KAT_AT_0261200405_1427750_E34.bin'),(Join-Path $HOME 'Downloads\m31_405_internal_rom.bin'))
 $i=0;foreach($k in $profile.Keys){$f=LockRead $paths[$i++] 8MB;$locks.Add($f);if((StreamSha $f) -cne $profile[$k]){throw "SHA mismatch: $k"}}
 $jd=LockRead $acceptedJob 64KB;$locks.Add($jd);$jobSha=StreamSha $jd
 if($jobSha -cne '14a60276b523b18c7c8edcbfb0e84dcbe9e0ee2abe2d2ba7ff038244f7612afb'){throw 'Unexpected accepted Job DLL'}
 [void][Reflection.Assembly]::LoadFrom($acceptedJob)
 New-Item -ItemType Directory -Path $statusDir|Out-Null;SafeDir $statusDir
 $exit=[MotronicJob]::RunPinned($paths[0],$paths[1],$paths[2],$tapePath,$statusDir)
 if($exit -ne 0){throw "Worker exit $exit; unsealed outputs are not evidence"}
 $ts=LockRead (Join-Path $statusDir 'trace.csv') 4MB;$locks.Add($ts)
 $ss=LockRead (Join-Path $statusDir 'summary.txt') 4096;$locks.Add($ss)
 $summarySha=StreamSha $ss
 $reader=[IO.StreamReader]::new($ss,$utf,$false,1024,$true);try{$summary=$reader.ReadToEnd().Trim()}finally{$reader.Dispose()}
 if($summary -cnotmatch '^status=complete steps=([0-9]+) model_cycles=([0-9]+) events=([0-9]+)/([0-9]+) .+ ROM_check=PASS .+ mask=stock_B25 offline_no_uart_client=1$' -or [long]$Matches[2] -lt $end -or [long]$Matches[3] -ne $events.Count -or [long]$Matches[4] -ne $events.Count){throw 'Incomplete or inconsistent result'}
 $receipt=[ordered]@{schema='motronic405-win-bounded-receipt/v1';exit_code=0;job_source_sha256=$jobPin;job_sha256=$jobSha;inputs_sha256=$profile;config_sha256=$configSha;scenario_sha256=$tapeSha;duration_model_cycles=$end;trace_sha256=(StreamSha $ts);summary_sha256=$summarySha}
 WriteNew (Join-Path $statusDir 'bounded_receipt.json') $utf.GetBytes((ConvertTo-Json -InputObject $receipt -Depth 6)+"`n")
 $summary;Write-Output $statusDir
}finally{foreach($f in $locks){$f.Dispose()}}

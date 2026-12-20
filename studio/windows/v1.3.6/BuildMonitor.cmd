@echo off
setlocal
cd /d "%~dp0"
g++ -std=c++17 -O2 -static -Wl,--no-insert-timestamp monitor\engine.cpp -o MotronicMapWorker.exe
if errorlevel 1 exit /b 1
powershell -NoProfile -Command "$h=(Get-FileHash -Algorithm SHA256 MotronicMapWorker.exe).Hash.ToLowerInvariant(); $p='src/MonitorPin.cs'; [IO.File]::WriteAllText($p,([IO.File]::ReadAllText($p) -replace 'BUILD_PIN|[0-9a-f]{64}', $h))"
exit /b %errorlevel%

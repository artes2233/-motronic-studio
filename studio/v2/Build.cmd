@echo off
setlocal
cd /d "%~dp0"
set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
set "OPT=/nologo /codepage:65001 /optimize+ /platform:x64 /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.Web.Extensions.dll"
if not exist firmware\7951 mkdir firmware\7951
copy /y ..\..\firmware\7951\zero_cal_manifest.json firmware\7951\zero_cal_manifest.json >nul
if errorlevel 1 exit /b 1
copy /y ..\..\firmware\7951\7951.bin firmware\7951\7951.bin >nul
if errorlevel 1 exit /b 1
set "ACTUATORS="
if "%MOTRONIC_ACTUATOR_RECEIPTS%"=="1" set "ACTUATORS=/define:MOTRONIC_ACTUATOR_RECEIPTS"
rem Fully vendored, pinned SDK: no network restore during build.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0vendor\WebView2\Verify.ps1"
if errorlevel 1 exit /b 1
copy /y vendor\WebView2\*.dll . >nul
if errorlevel 1 exit /b 1
set "OPT=%OPT% /reference:Microsoft.Web.WebView2.Core.dll /reference:Microsoft.Web.WebView2.WinForms.dll"
"%CSC%" %OPT% %ACTUATORS% /target:winexe /out:MotronicStudio2.exe host\*.cs
if errorlevel 1 exit /b 1
if "%~1"=="test" "%CSC%" %OPT% /define:SYNTHETIC /target:exe /out:Check.exe host\*.cs tests\BridgeTest.cs
exit /b %errorlevel%

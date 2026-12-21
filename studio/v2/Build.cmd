@echo off
setlocal
cd /d "%~dp0"
set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
set "OPT=/nologo /codepage:65001 /optimize+ /platform:x64 /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.Web.Extensions.dll"
set "ACTUATORS="
if "%MOTRONIC_ACTUATOR_RECEIPTS%"=="1" set "ACTUATORS=/define:MOTRONIC_ACTUATOR_RECEIPTS"
"%CSC%" %OPT% %ACTUATORS% /target:winexe /out:MotronicStudio2.exe host\*.cs
if errorlevel 1 exit /b 1
if "%~1"=="test" "%CSC%" %OPT% /define:SYNTHETIC /target:exe /out:Check.exe host\*.cs tests\BridgeTest.cs
exit /b %errorlevel%

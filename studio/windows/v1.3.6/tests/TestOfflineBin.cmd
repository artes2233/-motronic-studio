@echo off
setlocal
pushd "%~dp0.." || exit /b 1
set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" set "CSC=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
set "EXE=%TEMP%\Motronic_OfflineBinQa_%RANDOM%%RANDOM%.exe"
"%CSC%" /nologo /target:exe /main:MotronicNative.OfflineBinQa /codepage:65001 /platform:anycpu /out:"%EXE%" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.Web.Extensions.dll /resource:"ref\kb44-951.html",MotronicNative.Kb44Reference.html src\*.cs tests\OfflineBinQa.cs
if errorlevel 1 (
 popd
 exit /b 1
)
"%EXE%" "%~f1" "%~f2" %3
set "RC=%ERRORLEVEL%"
del "%EXE%"
popd
exit /b %RC%

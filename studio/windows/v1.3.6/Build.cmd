@echo off
setlocal
pushd "%~dp0" || exit /b 1
set "CSC=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319\csc.exe"
if not exist "%CSC%" set "CSC=%WINDIR%\Microsoft.NET\Framework\v4.0.30319\csc.exe"
if not exist "%CSC%" (
  echo .NET Framework compiler not found.
  popd
  exit /b 2
)
set "TARGET=MotronicStudio.exe"
if "%~1"=="test" set "TARGET=%TEMP%\MotronicStudio_WinForms_Verification.exe"
"%CSC%" /nologo /target:winexe /codepage:65001 /optimize+ /platform:x64 /out:"%TARGET%" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll /reference:System.Web.Extensions.dll /resource:"ref\kb44-951.html",MotronicNative.Kb44Reference.html src\*.cs
set "RC=%ERRORLEVEL%"
popd
exit /b %RC%
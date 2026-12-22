# WebView2 SDK — offline build

Studio v2 is a **Windows x64 / .NET Framework 4.6.2+** application.
`Build.cmd` verifies SHA-256 and copies these three DLLs next to
`MotronicStudio2.exe`. CI uses the same vendored files: **no NuGet client, restore,
network or cache is required to compile the host**. Distribute all three DLLs with
the EXE and the existing Studio assets. The Evergreen browser runtime is separate.

Source: official NuGet `Microsoft.Web.WebView2` **1.0.2903.40**:
https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.2903.40/microsoft.web.webview2.1.0.2903.40.nupkg

Package SHA-256:
`ef128016dd1e51c59178c827ed5b8aa3322c57afa8675d930f8109505542ad74`

Only these unmodified redistributable files are vendored:

| Package path | Here |
| --- | --- |
| `lib/net462/Microsoft.Web.WebView2.Core.dll` | same filename |
| `lib/net462/Microsoft.Web.WebView2.WinForms.dll` | same filename |
| `runtimes/win-x64/native/WebView2Loader.dll` | same filename |
| `LICENSE.txt`, `NOTICE.txt` | same filename |

`SHA256SUMS` records each file. To update, download the explicit version from the
official NuGet endpoint, verify the package, extract only the paths above, update
the manifest/version/package hash, review the licence and run Windows CI.
Do not replace binaries from a third-party download.

## Runtime and lifecycle

Install Microsoft Edge WebView2 Evergreen Runtime:
https://go.microsoft.com/fwlink/p/?LinkId=2124703

No runtime is downloaded or installed automatically. If absent (or initialization
fails), Studio shows that link and opens the unchanged loopback UI in the default
browser. Its native fallback window remains the lifetime owner: **closing it stops
the HTTP host and any virtual session**, not closing the browser tab.

Window bounds/maximized state are stored under
`%LOCALAPPDATA%\MotronicStudio\window.txt`; off-screen windows are brought back to
an available display. WebView2's user data lives beside it in `WebView2/`.
Neither belongs in Git. A named per-Windows-session mutex enforces one Studio
instance, and a second launch requests activation of the first window. This
does not change any HTTP route, origin/token check, or native-profile guard.

## Windows tests and screenshot

`cmd /c Build.cmd` compiles the shipping EXE. CI compiles/runs
`tests/NativeWindowTest.cs` (state restore, corrupt/off-screen state, mutex), and
`tests/NativeWindowSmoke.ps1` starts that exact EXE with the built Studio UI.
The smoke waits for a successful WebView2 navigation, checks the loopback HTTP
host, second-launch exit, saved bounds, WM_CLOSE shutdown and closed HTTP port.
It captures `window.png` from the Windows desktop; CI uploads it with the ready
marker and isolated smoke state. It does **not** start a VM or transport.

`--window-smoke-dir=<absolute-directory>` is an opt-in CI mode: isolated window
state, a ready marker (loopback URL + HWND, no API key), a 60-second exit watchdog,
and nonzero exit rather than a modal runtime error. Normal launches have neither
watchdog nor markers. The smoke requires an installed WebView2 runtime; compilation
does not. Missing-runtime fallback still needs an interactive Windows check on a
machine without the runtime.

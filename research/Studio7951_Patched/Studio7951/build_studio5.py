"""Build MotronicStudio5.exe standalone on Windows (.NET Framework 4.8)."""
import os
import subprocess
from pathlib import Path

D = Path(__file__).resolve().parent
os.chdir(D)
W = Path(os.environ["windir"]) / "Microsoft.NET" / "Framework64" / "v4.0.30319"

cmd = [
    str(W / "csc.exe"),
    "/nologo",
    "/codepage:65001",
    "/target:winexe",
    "/out:MotronicStudio5.exe",
    "/r:System.Web.Extensions.dll",
    "/r:System.Xaml.dll",
    *[f"/r:{W / 'WPF' / (x + '.dll')}" for x in ("PresentationFramework", "PresentationCore", "WindowsBase")],
    "Known.cs",
    "Studio.cs",
    "Logs.cs",
    "Parameters.cs",
    "Online951.cs",
]

print("Compiling MotronicStudio5.exe ...")
subprocess.run(cmd, check=True)
print("Running self-test ...")
subprocess.run([str(D / "MotronicStudio5.exe"), "--test"], check=True, timeout=45)
print((D / "test.txt").read_text(encoding="utf-8", errors="replace"))

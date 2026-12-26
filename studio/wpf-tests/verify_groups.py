#!/usr/bin/env python3
"""Exercise the actual portable group-index code, without opening the application or loading a catalog."""
import os, pathlib, shutil, subprocess, tempfile
here=pathlib.Path(__file__).resolve().parent; src=here.parent/'wpf'
with tempfile.TemporaryDirectory(prefix='WpfGroups-') as folder:
    d=pathlib.Path(folder)
    shutil.copyfile(src/'MapGroupIndex.cs',d/'MapGroupIndex.cs')
    shutil.copyfile(here/'CatalogProbe.cs.txt',d/'CatalogProbe.cs')
    (d/'GroupProbe.csproj').write_text('<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net11.0</TargetFramework><OutputType>Exe</OutputType><Nullable>enable</Nullable><NuGetAudit>false</NuGetAudit></PropertyGroup></Project>')
    (d/'NuGet.Config').write_text('<configuration><packageSources><clear/></packageSources></configuration>')
    env=dict(os.environ,DOTNET_NOLOGO='1',DOTNET_CLI_TELEMETRY_OPTOUT='1',DOTNET_SKIP_FIRST_TIME_EXPERIENCE='1',DOTNET_CLI_HOME=str(d))
    subprocess.run(['dotnet','run','--project','GroupProbe.csproj'],cwd=d,env=env,check=True)

# Curve-axis presentation probe

Run from the repository root:

    dotnet run -c Release --project studio/tests/WpfCurveAxisProbe/WpfCurveAxisProbe.csproj

A plain .NET 8 console probe using the exact production presentation class
and the existing synthetic fixture, including the difference display check.
No WPF runtime, hardware, connection profile, or external packages.

Exit code is nonzero if an assertion fails. Successful output ends with
`PASS 16 synthetic presentation checks`.

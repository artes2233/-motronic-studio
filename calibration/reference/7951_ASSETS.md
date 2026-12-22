# Reference files for stock Bosch 405 / 7951

This is an asset index, not a Studio distribution. Load reference data only in the appropriate diagnostic or offline inspection profile. Do not substitute the Ratio PRG for the stock 405 profile.

| File or resource | Where to obtain it | Identification |
|---|---|---|
| `7951_B25.bin` | [Existing repository firmware reference](https://github.com/artes2233/-motronic-studio/blob/dot/firmware-reference/firmware/stock/7951_B25.bin) | 32,768 bytes; SHA-256 `57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822` |
| `DME31.prg` | [DIOLUM source and ADS archive](https://diolum.fr/installer-inpa-ediabas-ads-kdcan) | Reference copy, DIOLUM 1.1, 118,169 bytes; SHA-256 `e92eeb2b994374e2b6621f5ae73211724488f38ccac21206eea9a2353e5ee47b` |
| `DME31_R.prg` | [DIOLUM source and ADS archive](https://diolum.fr/installer-inpa-ediabas-ads-kdcan) | Ratio reference copy, DIOLUM 1.1, 112,127 bytes; SHA-256 `08b6250ef200081d8f3d75f04516f09d4939d10e5610ab055b06d372f8ff386c` |
| `7951_B25_MAF_IDLE_INSPECT.xdf` | [Project inspection XDF](../xdf/7951_B25_MAF_IDLE_INSPECT.xdf) | New two-table definition for the pinned stock image: ADC0 transfer in internal RAW and idle-speed comparison at F7FC |
| `KB44-XDF-951.csv` | [Original reconciliation report](https://github.com/artes2233/-motronic-studio/blob/dot/kb44-windows-acceptance/docs/verification/KB44-XDF-951.csv) | Comparison of three outside definitions; **CSV**, not itself an XDF |

The original third-party PRGs are not mirrored here. An exact version may differ from an updated download; compare its SHA-256 before selecting a profile. The project XDF is not one of the three outside XDFs, is not a complete tuning catalog, and contains no firmware or write/checksum jobs. Its XML, dimensions, addresses, axes and display conversions were checked against this exact ROM; it was not opened in a native Windows/TunerPro session.

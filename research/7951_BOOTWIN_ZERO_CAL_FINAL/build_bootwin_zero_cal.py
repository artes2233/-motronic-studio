#!/usr/bin/env python3
"""Rebuild the published Zero Cal profile, offline, from the exact stock 7951.

Historical assembler stage is preserved in build_bootwin_zero_cal_legacy.py.
The missing DUAL_STOCK_DIAG stage is replaced by an explicitly target-derived
pinned byte delta; see firmware/7951/ZERO_CAL_PROFILE_RU.md.
"""
import runpy
from pathlib import Path

if __name__ == "__main__":
    runpy.run_path(str(Path(__file__).resolve().parents[2] /
                       "tools/zero_cal/profile.py"), run_name="__main__")

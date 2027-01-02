"""Emit the exact compiled catalog ID expectation from checked-in descriptors."""
import json
import pathlib
import sys

root = pathlib.Path(__file__).resolve().parents[1] / "data"
def read(name):
    return json.loads((root / name).read_text(encoding="utf-8"))

rows = sum((read(name) for name in (
    "blocks.json", "m17_277b_block.json", "m31_402_blocks.json",
    "m13_6c_profiles.json", "m1x_archive_profiles.json",
    "m11_6c_profiles.json", "ms41_0659_reference.json",
    "ms45_lg23_reference.json",
)), [])
source = read("catalog_union_ids.json")
named = [row["id"] for row in rows] + ["m17_277_7982", "ms43_430064_cal64", "m52_34_cal16", "m52_40_cal16"]
if len(named) != 104 or sorted(named) != source or len(set(source)) != 104:
    raise ValueError("Unexpected source catalog union")
derived = [f'{row["id"]}_{offset:04X}' for row in rows
           for offset, size in row.get("windows", [])]
if len(derived) != 21 or len(set(source + derived)) != 125:
    raise ValueError("Unexpected derived catalog windows")
json.dump(sorted(source + derived), sys.stdout)
sys.stdout.write("\n")

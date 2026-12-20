"""Reproduce the patched HTML and validate a browser-exported synthetic manifest."""
import argparse
import sys
from pathlib import Path

from build_fullonline_raw import INPUTS, build, need, sha, verified_archive, workspace_demo


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inputs", type=Path, required=True)
    p.add_argument("--browser-manifest", action="store_true", help="read exact synthetic manifest on stdin")
    p.add_argument("--rom", type=Path)
    p.add_argument("--html", type=Path)
    a = p.parse_args()
    paths = {k: a.inputs / n for k, (n, pin) in INPUTS.items()}
    if a.browser_manifest:
        with verified_archive(paths["raw"], INPUTS["raw"][1]) as z:
            demo = workspace_demo(z.read("synthetic_catalog.json"))
        manifest = sys.stdin.buffer.read()
        restored = demo.restore(manifest, token=demo.snapshot()["token"])
        need(restored["synthetic"] is True and restored["target"] == "host-only", "scope escape")
        changes = restored["changes"]
        need([(e["map_id"], e["index"], e["new_raw"]) for e in changes] ==
             [("demo_matrix", [1, 2], 255), ("demo_curve", [0], -300)], "unexpected witness batch")
        need(demo.manifest(token=restored["token"]) == manifest, "manifest not canonical")
        need(demo.rollback(token=restored["token"])["changes"] == [], "rollback differs")
        print("PASS actual JS export restored and rolled back via original Python Workspace v1", sha(manifest))
    else:
        if not (a.rom and a.html):
            p.error("--rom and --html required for reproducibility")
        rom_sha = sha(a.rom.read_bytes())
        output = build(paths, a.rom)
        need(a.html.read_bytes() == output, "rebuild byte mismatch")
        need(sha(a.rom.read_bytes()) == rom_sha, "ROM changed during validation")
        print("PASS repeated Python v1+catalogue build is byte-identical; original B25 unchanged", sha(output))


if __name__ == "__main__":
    main()

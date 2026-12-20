"""Runnable synthetic UI callback sequence. No firmware or hardware required."""

from pathlib import Path
import sys

from calibration_workspace import Workspace

ROM = bytes(range(32))
CATALOG = Path(__file__).with_name("synthetic_catalog.json").read_bytes()
CATALOG_PIN = "97f382a0bb3c604c459a0d96a597565db93eb4b03f1bfb8ce5d7da9dfdd19715"


def demo_workspace():
    return Workspace(ROM, CATALOG, trusted_catalog_sha256=CATALOG_PIN, allow_synthetic=True)


def main():
    workspace = demo_workspace()
    original = workspace.snapshot()
    edits = [
        {"map_id": "demo_curve", "index": [0], "raw": -300},
        {"map_id": "demo_matrix", "index": [1, 2], "raw": 255},
    ]
    preview = workspace.preview(edits, token=original["token"])
    staged = workspace.stage(edits, token=original["token"])
    if preview != staged["changes"]:
        raise RuntimeError("preview mismatch")
    manifest = workspace.manifest(token=staged["token"])
    clean = workspace.rollback(token=staged["token"])
    restored = workspace.restore(manifest, token=clean["token"])
    if clean["changes"] or restored["changes"] != preview:
        raise RuntimeError("rollback/restore mismatch")
    sys.stdout.buffer.write(manifest)


if __name__ == "__main__":
    main()

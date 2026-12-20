"""Cross-check a pinned B25 read-only catalogue. No ROM or CSV included."""

import argparse
import csv
import io
import json
from hashlib import sha256
from pathlib import Path

from calibration_workspace import CalibrationError, Workspace

CATALOG_PIN = "9c739bd9d749f22b8b0ca55bcb4f2828f86bcc4557fb9ad99ea7047afc7fbd4e"
GRID_PIN = "2efd74c316b0b79c73945a768ae0799a8e633dc6af927ab06714d7c5e77b1238"
BODY_PIN = "856f5b696702be208252d302891d5eb43ad54d609d421f6b45871dd6b556fe9f"


def open_b25(rom):
    """Entry for Full Online: caller supplies bytes, never a hardware handle."""
    catalog = Path(__file__).with_name("b25_readonly_example.json").read_bytes()
    w = Workspace(rom, catalog, trusted_catalog_sha256=CATALOG_PIN)
    view = w.snapshot()
    if not view["read_only"] or view["synthetic"]:
        raise CalibrationError("expected read-only B25")
    return w


def check(rom, grid):
    w = open_b25(rom)
    view = w.snapshot()
    if sha256(grid).hexdigest() != GRID_PIN:
        raise CalibrationError("unexpected v28 grid hash")
    m, = view["maps"]
    if (m["id"], m["shape"], m["width"], m["signed"]) != ("F20A", [6, 7], 1, False):
        raise CalibrationError("unexpected map descriptor")
    a, b = m["axes"]
    if (a["id"], b["id"]) != ("CD", "CB"):
        raise CalibrationError("unexpected axis order")
    body = bytes(w.read("F20A", [i, j]) for i in range(6) for j in range(7))
    if sha256(body).hexdigest() != BODY_PIN:
        raise CalibrationError("unexpected body hash")
    expected = {(r, c): w.read("F20A", [i, j])
                for i, r in enumerate(a["raw"]) for j, c in enumerate(b["raw"])}
    for row in csv.DictReader(io.StringIO(grid.decode("ascii"))):
        key = int(row["cd"]), int(row["cb"])
        if key in expected:
            raw = expected.pop(key)
            if int(row["vm_q8"]) != raw * 256 or int(row["ram4663"]) != raw:
                raise CalibrationError(f"node mismatch: {key}")
    if expected:
        raise CalibrationError("missing nodes in grid")
    edits = [{"map_id": "F20A", "index": [0, 0], "raw": body[0] ^ 1}]
    for operation in (w.preview, w.stage):
        try:
            operation(edits, token=view["token"])
        except CalibrationError as ex:
            if str(ex) != "read-only catalogue":
                raise
        else:
            raise CalibrationError("read-only guard failed")
    if w.snapshot() != view:
        raise CalibrationError("workspace changed")
    return {"map": m["id"], "matching_nodes": len(body), "shape": m["shape"],
            "axes": [a["id"], b["id"]], "base_sha256": view["base_sha256"],
            "catalog_sha256": view["catalog_sha256"], "grid_sha256": GRID_PIN,
            "body_sha256": BODY_PIN, "read_only": True, "synthetic": False,
            "preview_rejected": True, "stage_rejected": True, "changes": []}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("rom", type=Path, help="stock25/b25/7951.bin")
    parser.add_argument("grid", type=Path, help="docs_ledger/v28/b25.csv")
    args = parser.parse_args()
    print(json.dumps(check(args.rom.read_bytes(), args.grid.read_bytes()), sort_keys=True))

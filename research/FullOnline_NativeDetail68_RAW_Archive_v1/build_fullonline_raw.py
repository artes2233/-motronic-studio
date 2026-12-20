"""Rebuild the exact NativeDetail68 HTML with one offline panel, using pinned inputs."""
import argparse
import io
import json
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from calibration_workspace import CalibrationError, Workspace

ROOT = Path(__file__).resolve().parent
INPUTS = {
    "native": ("Motronic_P01_MVP03_NativeDetail68.zip",
               "4b4f3c58626e7f6cc85925cf8e1470a81598a26eb9d42d9a6a0a95477af1e11c"),
    "window": ("Motronic_MVP03_ADC03_UI_Window.zip",
               "0950755c9485cdab60e72840d753ff3d2ad6e198a665c73aa3b215d33d785a6d"),
    "raw": ("Motronic_405_RAW_Workspace_v1.zip",
            "e818058717ea75b27162db4ea3f68cc5a0f8a2e95a85651835df9bdc27d1f3df"),
    "structural": ("Motronic_405_RAW_Catalog_99_structural_v1.zip",
                   "f9e90b08a6b76292c59e69c9ed991b308cf408b717233bc851d960eeb5b21907"),
}
PINS = {
    "run_id": "MVP-ADC-ABA-observer01",
    "rom_sha256": "57302f5be00760fae50a1a4e033a19ba7206b0709201f44d5e21f086f4536822",
    "mask_sha256": "5923ed1baf97bf52dcd9b01f62e9414239412af846ad310ae63c539a473e61b8",
    "source_archive_sha256": "500f7b7acfc50fabc7f4dc3598d88916b7b283607549f53f3689fd10f55dff30",
    "observer_archive_sha256": "1720338d44a22ca6d3a4be1c97b276396f41001020621196c1f6e24d9a955470",
    "source_manifest_sha256": "73c4f04d0f695bbc847e55b26a0a04e7ac2f5ee4fb201502782d4d1fe016c36e",
    "gzip_sha256": "9bf079ed67556093ad3619f626bf32222f827ad964e576e3d360f5f64d579091",
    "jsonl_sha256": "27f1f5063f2ac5e9f93ea98c6bd1c46d208422ff46a7809a1403586272cb89af",
    "scenario_sha256": None, "time_basis": "MODEL_CYCLES",
}
WINDOWS = {
    "step_up": "9fb67ce7c86c42f899afb0f95ce4553a8a72c8b1af7528806df23df29b4a6ec9",
    "step_down": "7dc7b09cecb3eb2e3852bb230633758d4c159699a7571a651fdf3b556968d06e",
}
NATIVE_HTML = "dff4a445492ec1b4c25c3b011d71c49962fc1086d6bc11341d9e80ea3508279f"
STRUCTURAL = "15c46538f3a0f9ddac892ad341e17bf49ec5a4355d49c46788faaa8ea9e76e41"
B25_CATALOG = "9c739bd9d749f22b8b0ca55bcb4f2828f86bcc4557fb9ad99ea7047afc7fbd4e"
DEMO_CATALOG = "97f382a0bb3c604c459a0d96a597565db93eb4b03f1bfb8ce5d7da9dfdd19715"
CLEAR = "function clearAll(){archive=null;"
ACCEPT = "archive=a;$('nativeGo').disabled=false;"
EVENT = "document.dispatchEvent(new CustomEvent('m405-native-profile',{detail:%s}));"


def sha(b):
    return sha256(b).hexdigest()


def need(ok, msg):
    if not ok:
        raise ValueError(msg)


def replace_one(s, x, y):
    need(s.count(x) == 1, "patch anchor not unique: " + x[:120])
    return s.replace(x, y, 1)


def verified_archive(path, pin):
    data = path.read_bytes()
    need(sha(data) == pin, "ZIP SHA-256 mismatch: " + path.name)
    return ZipFile(io.BytesIO(data))


def read_b25(rom, catalog, workspace_catalog):
    need(len(rom) == 32768 and sha(rom) == PINS["rom_sha256"], "exact B25 ROM required")
    need(sha(catalog) == STRUCTURAL and sha(workspace_catalog) == B25_CATALOG,
         "catalogue SHA-256 mismatch")
    src = json.loads(catalog)
    need(src["schema"] == "motronic405.structural_catalog.v1" and src["editable"] is False
         and src["structural_only"] is True, "expected structural read-only catalogue")
    matches = [v for v in src["variants"].values() if v["rom_sha256"] == sha(rom)]
    need(len(matches) == 1, "no unique B25 profile")
    selected, = matches
    maps = selected["maps"]
    total = 0
    spans = []
    for n, m in enumerate(maps, 1):
        r, c = m["shape"]
        off = m["offset"]
        size = r * c
        body = rom[off:off + size]
        need(m["index"] == n and m["id"] == sha(rom) + ":" + str(n)
             and m["editable"] is False and m["label"] is None and m["unit"] is None
             and m["width"] == 1 and m["raw_type"] == "uint8" and m["layout"] == "row-major"
             and off >= 0 and c > 0 and r > 0 and len(body) == size
             and body == bytes(m["cells_raw"]) and sha(body) == m["body_sha256"],
             f"invalid structural map {n}")
        need(tuple(len(a["breakpoints_raw"]) for a in m["axes"]) in {(r,), (r, c)},
             f"invalid axes {n}")
        spans.append((off, off + size))
        total += size
    spans.sort()
    need(all(a[1] <= b[0] for a, b in zip(spans, spans[1:])), "overlapping data spans")
    need(len(maps) == 99 and total == 1565, "unexpected catalogue counts")

    w = Workspace(rom, workspace_catalog, trusted_catalog_sha256=B25_CATALOG)
    view = w.snapshot()
    m, = view["maps"]
    need(view["read_only"] is True and view["synthetic"] is False and m["id"] == "F20A",
         "expected verified read-only F20A")
    r, c = m["shape"]
    nodes = [w.read("F20A", [i, j]) for i in range(r) for j in range(c)]
    structural_map, = (x for x in maps if x["header_cpu"] == "F20A")
    need(m["shape"] == [6, 7] and (r, c) == tuple(structural_map["shape"])
         and m["offset"] == structural_map["offset"] and nodes == structural_map["cells_raw"]
         and [(a["id"], a["raw"]) for a in m["axes"]]
         == [(a["source_reg"], a["breakpoints_raw"]) for a in structural_map["axes"]],
         "F20A differs from structural catalogue")
    for operation in (w.preview, w.stage):
        try:
            operation([{"map_id": "F20A", "index": [0, 0], "raw": nodes[0] ^ 1}],
                      token=view["token"])
        except CalibrationError as ex:
            need(str(ex) == "read-only catalogue", "expected explicit read-only rejection")
        else:
            raise ValueError("F20A must be read-only")
    return {"rom_sha256": selected["rom_sha256"], "structural_only": True, "editable": False,
            "maps": maps, "structural_sha256": STRUCTURAL, "workspace_catalog_sha256": B25_CATALOG,
            "f20a": {"map": m, "cells_raw": nodes, "read_only": True, "synthetic": False}}


def workspace_demo(catalog):
    return Workspace(bytes(range(32)), catalog, trusted_catalog_sha256=DEMO_CATALOG,
                     allow_synthetic=True)


def build(paths, rom_path):
    with verified_archive(paths["native"], INPUTS["native"][1]) as a:
        raw = a.read("START_RU.html")
        need(sha(raw) == NATIVE_HTML, "wrong NativeDetail68 HTML")
        html = raw.decode()
        native_section = a.read("native_section.html").decode()
    with verified_archive(paths["raw"], INPUTS["raw"][1]) as a:
        need(a.read("calibration_workspace.py") == (ROOT / "calibration_workspace.py").read_bytes(),
             "host RAW workspace source differs from v1")
        workspace_catalog = a.read("b25_readonly_example.json")
        fixture = a.read("synthetic_catalog.json")
    with verified_archive(paths["structural"], INPUTS["structural"][1]) as a:
        need(a.read("b25_readonly_example.json") == workspace_catalog, "F20A catalogues differ")
        b25 = read_b25(rom_path.read_bytes(), a.read("catalog.json"), workspace_catalog)
    demo = workspace_demo(fixture).snapshot()
    del demo["token"]
    windows = []
    with verified_archive(paths["window"], INPUTS["window"][1]) as a:
        for key, pin in WINDOWS.items():
            raw = a.read(f"{key}_window.json")
            need(sha(raw) == pin, f"window pin mismatch: {key}")
            text = raw.decode()
            w = json.loads(text)
            need(w["schema"] == "motronic_studio_adc03_window.v1" and w["validated_events"] == 146739
                 and w["complete_source_verified"] is True and w["interpolation"] == "NONE"
                 and all(k in w["source"] and w["source"][k] == v for k, v in PINS.items()),
                 f"unexpected window identity: {key}")
            windows.append({"id": key, "sha256": pin, "json": text})

    # The event does not expose the archive object or change archive/seq behavior.
    html = replace_one(html, CLEAR, CLEAR + EVENT % "null")
    html = replace_one(html, ACCEPT, "archive=a;" + EVENT % "NativeDetail.P" + ACCEPT[len("archive=a;"):])
    section = (ROOT / "raw_section.html").read_text(encoding="utf-8")
    html = replace_one(html, native_section + "<script>", native_section + section + "<script>")
    payload = json.dumps({"b25": b25, "windows": windows, "demo": demo},
                         sort_keys=True, separators=(",", ":"), ensure_ascii=True)
    payload = payload.replace("<", "\\u003c").replace(">", "\\u003e").replace("&", "\\u0026")
    code = "\n".join((ROOT / f).read_text(encoding="utf-8") for f in ("raw_core.js", "raw_ui.js"))
    need("</script" not in code.lower(), "unexpected script terminator")
    extra = ('<script id="fullOnlineRawData" type="application/json">' + payload +
             '</script>\n<script>\n' + code + '\n</script>\n')
    return replace_one(html, "</html>", extra + "</html>").encode()


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--inputs", type=Path, required=True, help="folder with the exact four named ZIPs")
    p.add_argument("--rom", type=Path, required=True, help="original B25 ROM (read-only)")
    p.add_argument("--out", type=Path, required=True, help="new, non-existing HTML")
    opts = p.parse_args()
    paths = {k: opts.inputs / n for k, (n, s) in INPUTS.items()}
    data = build(paths, opts.rom)
    with opts.out.open("xb") as f:
        f.write(data)
    print(f"PASS 99 B25 structures, 1565 cells, 42 F20A cells, read-only guards, 2 pinned windows."
          f" HTML SHA-256 {sha(data)} ({len(data)} bytes)")


if __name__ == "__main__":
    main()

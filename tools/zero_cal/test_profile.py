import importlib.util
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

spec = importlib.util.spec_from_file_location("zero_cal_profile", Path(__file__).with_name("profile.py"))
profile = importlib.util.module_from_spec(spec)
spec.loader.exec_module(profile)


class ZeroCalProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.stock = profile.pinned_stock(profile.PACK / "7951.bin")
        cls.outputs = profile.reconstruct(cls.stock)
        cls.layout = profile.layout(cls.stock)

    def test_all_three_outputs_byte_identical(self):
        for name, output in self.outputs.items():
            with self.subTest(name=name):
                self.assertEqual(output, (profile.PACK / name).read_bytes())
                self.assertEqual(profile.sha(output), profile.pins()[name])

    def test_only_one_baud_byte_diff(self):
        a, b = self.outputs[profile.NAME + ".bin"], self.outputs[profile.NAME + "_2400.bin"]
        self.assertEqual([i for i, (x, y) in enumerate(zip(a, b)) if x != y], [0x69E0])
        self.assertEqual((a[0x69E0], b[0x69E0], a[0x69E2], b[0x69E2]), (12, 77, 177, 177))

    def test_cal_and_boot_scan_unchanged(self):
        for name in (profile.NAME + ".bin", profile.NAME + "_2400.bin"):
            self.assertEqual(self.outputs[name][0x6A00:0x799C], self.stock[0x6A00:0x799C])
            self.assertEqual(self.outputs[name][0x7DC6:0x7DD6], b"\xff" * 16)

    def test_banked_image_order(self):
        output = self.outputs["W27C512_STOCK_plus_BOOTWIN_ZERO_CAL_14400.bin"]
        self.assertEqual(output[:32768], self.stock)
        self.assertEqual(output[32768:], self.outputs[profile.NAME + ".bin"])

    def test_wrong_stock_fails_closed(self):
        for data in (self.stock[:-1], b"\0" * 32768):
            with self.assertRaisesRegex(ValueError, "WRONG_STOCK"):
                profile.reconstruct(data)

    def test_manifest_reproducible(self):
        self.assertEqual(profile.dump(self.layout),
                         (profile.PACK / "zero_cal_manifest.json").read_text())

    def test_maps_99_disjoint_bodies(self):
        maps = self.layout["maps"]
        self.assertEqual(len(maps), 99)
        self.assertEqual(sum(m["size_bytes"] for m in maps), 1565)
        addresses = set()
        for m in maps:
            self.assertEqual(m["access"], "ALLOWED_MAP_BODY")
            self.assertEqual(m["ram_address"], m["rom_cpu_address"] - 0x9A00)
            body = set(range(m["ram_address"], m["ram_address"] + m["size_bytes"]))
            self.assertFalse(addresses & body)
            addresses |= body
        self.assertEqual(max(addresses), 0x5ECD)

    def test_fields_are_separate_and_not_writable(self):
        self.assertEqual(len(self.layout["fields"]), 51)
        self.assertTrue(all(f["access"] == "READ_ONLY" for f in self.layout["fields"]))
        self.assertTrue(all(f["ram_address"] == f["rom_cpu_address"] - 0x9A00
                            for f in self.layout["fields"]))

    def test_cli_from_unrelated_working_directory(self):
        with tempfile.TemporaryDirectory() as temp:
            result = subprocess.run([sys.executable, "-B", str(profile.ROOT /
                "research/7951_BOOTWIN_ZERO_CAL_FINAL/build_bootwin_zero_cal.py"),
                "--out-dir", str(Path(temp) / "output")], cwd=temp, capture_output=True)
            self.assertEqual(result.returncode, 0, result.stderr.decode())
            self.assertEqual((Path(temp) / "output/zero_cal_manifest.json").read_text(),
                             profile.dump(self.layout))

    def test_rom_dispatch_and_policy_evidence(self):
        rom = self.outputs[profile.NAME + ".bin"]
        # CPU FAB6..FACD: W, C, B, R only; Q hook restored to original jump.
        self.assertEqual(rom[0x7AB6:0x7ACD].hex(),
                         "99571edf1299431edf0d99421edf0899521edf03e75b02")
        # CPU FBF3: CMPB #32 (B accepts 32, unlike conservative host max 16).
        self.assertEqual(rom[0x7BF3:0x7BF8].hex(), "992020d93b")
        # R branch clamps length then loads arbitrary lo/hi into reply address.
        self.assertEqual(rom[0x7BB3:0x7BE9].hex(),
            "b3010a481c98001cdfe199201cd103b1201cc70110481cb301084820"
            "b301094821c3010e4820b1011cc7010d481cc701044800e73f01")
        self.assertEqual(rom[0x7C67:0x7C6D].hex(), "89cd5e24d9c3")  # B end guard
        self.assertEqual(rom[0x7B98:0x7B9E].hex(), "89cd5e20d103")  # W guard
        for offset, expected in ((0x7C99, "990120"), (0x7CB5, "990220"),
                                 (0x7CCE, "990320"), (0x7CEB, "990420"),
                                 (0x7D09, "990520")):
            self.assertEqual(rom[offset:offset+3].hex(), expected)
        self.assertEqual(rom[0x7E3A:0x7E42].hex(), "b30114481c99021c")
        self.assertEqual(rom[0x7FD6:0x7FE0].hex(), "b30114481e99011edf03")

    def test_retired_client_cannot_open_port(self):
        client = profile.ROOT / "research/7951_BOOTWIN_Q_FINAL/m31_bootwin_q_client.py"
        result = subprocess.run([sys.executable, "-B", str(client), "--port", "FORBIDDEN", "exit"],
                                capture_output=True)
        self.assertEqual(result.returncode, 2)
        self.assertIn(b"RETIRED", result.stderr)

    def test_host_manifest_pin(self):
        cs = (profile.ROOT / "studio/v2/host/BootwinProtocol.cs").read_text()
        self.assertIn(profile.sha((profile.PACK / "zero_cal_manifest.json").read_bytes()), cs)


if __name__ == "__main__":
    unittest.main()

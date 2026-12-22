import importlib.util
import json
import re
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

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
        self.assertEqual(profile.dump(self.layout).encode(),
                         (profile.PACK / "zero_cal_manifest.json").read_bytes())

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
            self.assertEqual((Path(temp) / "output/zero_cal_manifest.json").read_bytes(),
                             profile.dump(self.layout).encode())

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

    def assert_host_manifest_pin(self, cs):
        # Tokenize the C# syntax used by the Framework host: strings/chars must
        # stay opaque, otherwise URLs become comments or quoted declarations
        # become code. This is not a general C# parser (e.g. raw strings).
        lexemes = re.findall(
            r'@"(?:""|[^"])*"|"(?:\\.|[^"\\])*"|'
            r"'(?:\\.|[^'\\])*'|//[^\n]*|/\*.*?\*/|"
            r'[A-Za-z_][A-Za-z_0-9]*|[^\s]', cs, flags=re.DOTALL)
        tokens = [t for t in lexemes if not t.startswith(("//", "/*"))]
        prefix = ["internal", "const", "string", "ManifestSha", "="]
        declared = []
        for i in range(len(tokens) - 6):
            if tokens[i:i+5] == prefix and tokens[i+6] == ";":
                value = re.fullmatch(r'"([0-9a-f]{64})"', tokens[i+5])
                declared.append(value.group(1) if value else None)
        self.assertEqual(declared, [
            profile.sha((profile.PACK / "zero_cal_manifest.json").read_bytes())])

    def test_host_manifest_pin(self):
        cs = (profile.ROOT / "studio/v2/host/BootwinProtocol.cs").read_text()
        self.assert_host_manifest_pin(cs)

    def test_host_pin_rejects_stale_constant_with_correct_hash_in_comment(self):
        cs = (profile.ROOT / "studio/v2/host/BootwinProtocol.cs").read_text()
        expected = profile.sha((profile.PACK / "zero_cal_manifest.json").read_bytes())
        stale = cs.replace(expected, "0" * 64) + "\n/* old correct SHA: " + expected + " */\n"
        with self.assertRaises(AssertionError):
            self.assert_host_manifest_pin(stale)

    def test_host_pin_accepts_comment_markers_in_strings(self):
        expected = profile.sha((profile.PACK / "zero_cal_manifest.json").read_bytes())
        declaration = 'internal const string ManifestSha = "' + expected + '";'
        prefixes = (
            'const string Url = "https://example.invalid"; ',
            'const string Marker = "/*"; ',
            r'const string Escaped = "\"//"; ',
            'const string Verbatim = @"a""///*"; ',
            r"const char Slash = '/'; ",
        )
        for prefix in prefixes:
            with self.subTest(prefix=prefix):
                self.assert_host_manifest_pin(prefix + declaration)

    def test_host_pin_rejects_declaration_inside_string(self):
        expected = profile.sha((profile.PACK / "zero_cal_manifest.json").read_bytes())
        decoy = 'internal const string ManifestSha = "' + expected + '";'
        for source in (json.dumps(decoy), '@"' + decoy.replace('"', '""') + '"'):
            with self.subTest(source=source), self.assertRaises(AssertionError):
                self.assert_host_manifest_pin("const string Decoy = " + source + ";")

    def test_manifest_reproducibility_rejects_crlf_bytes(self):
        rendered = profile.dump(self.layout).encode()
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp) / "zero_cal_manifest.json").write_bytes(
                rendered.replace(b"\n", b"\r\n"))
            with patch.object(profile, "PACK", Path(temp)):
                with self.assertRaises(AssertionError):
                    self.test_manifest_reproducible()

    def test_relocation_independent_rom_and_catalog_anchors(self):
        # Independent literal anchors: 6A00+8000 is EA00, NOT E200.
        # A change from -9A00 to -9200 must fail, not shift every expectation.
        rom = self.outputs[profile.NAME + ".bin"]
        self.assertEqual(rom[0x7DD6:0x7DDE], bytes.fromhex("5000 50fe 51fa 5ece"))
        self.assertEqual(rom[0x7C9E:0x7CA2], bytes.fromhex("a1 00 50 68"))
        field = next(f for f in self.layout["fields"] if f["rom_file_offset"] == 0x6A16)
        self.assertEqual((field["rom_cpu_address"], field["ram_address"]), (0xEA16, 0x5016))
        fuel = next(m for m in self.layout["maps"] if m["id"] == 27)
        self.assertEqual((fuel["rom_file_offset"], fuel["rom_cpu_address"],
                          fuel["ram_address"]), (0x711C, 0xF11C, 0x571C))


if __name__ == "__main__":
    unittest.main()

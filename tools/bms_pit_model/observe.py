"""Exact read-only archived BMS46 timer-register intent audit; never runs ROM."""
from dataclasses import asdict
from hashlib import sha256
from pathlib import Path
import argparse
import json

from pit import Clock, PICR, PITR, Pit

# Same four exact public research inputs as tools/bms_clock_evidence.
HASHES = {
    "Q28G": "d3c3abb5236240906a9d8851b31802e0751c233ebe0bba58d2c51f66e137679d",
    "P2AG": "2541f71429e235e4b66ec9908477aafa0ee19f4151eb7c0bdcb7bc759aca11f2",
    "P2FG": "4291baa72a5000e4f0aff12609f5ab97174554368b12ff4901608c236a4582d1",
    "O2AG": "5ea5aab612fd8ec0f622ef6e94d34dfd1a46647fe691df260aebf8ae40e3ef80",
}
# Two copies of MOVE.W #imm,(abs.L) followed by RTS. These are static
# signatures at archive offsets; no reachability/board mapping asserted.
SIGNATURES = {
    0x33EE: (0xFFFA22, 0x0340),
    0x152F0: (0xFFFA22, 0x0340),
    0x341E: (0xFFFA24, 0x0008),
    0x154D8: (0xFFFA24, 0x0008),
}


def inspect(blob, ident):
    if (ident not in HASHES or type(blob) is not bytes or len(blob) != 262144
            or sha256(blob).hexdigest() != HASHES[ident]):
        raise ValueError("unqualified BMS46 ROM")
    observed = []
    for off, (target, imm) in SIGNATURES.items():
        signature = bytes.fromhex("33fc") + imm.to_bytes(2, "big") + target.to_bytes(4, "big") + bytes.fromhex("4e75")
        if blob[off:off + len(signature)] != signature:
            raise ValueError("timer register signature mismatch")
        observed.append({"offset": hex(off), "register": hex(target), "literal": hex(imm)})
    # Conditional device scenarios from previous clock investigation.
    # They intentionally differ; neither is a board observation.
    scenarios = {}
    for name, clock in (
        ("PLL_4MHz_REFERENCE", Clock(True, 4_000_000)),
        ("DIRECT_16MHz_REFERENCE", Clock(False, 16_000_000)),
    ):
        pit = Pit(clock, 0xFFFA00)
        pit.write(pit.base + PICR, 0x0340)
        pit.write(pit.base + PITR, 0x0008)
        edges = clock.period_edges(pit.pitr)
        period = clock.period_seconds(pit.pitr)
        event = pit.advance(edges, cpu_mask=0)
        scenarios[name] = {
            "source": "EXPLICIT_CONDITIONAL_MANUAL_MODEL",
            "reference_hz": clock.reference_hz,
            "period_reference_edges": edges,
            "period_us": str(period * 1_000_000),
            "first_expiration": asdict(event),
        }
    return {
        "image": ident, "sha256": HASHES[ident], "static_literals": observed,
        "scenarios": scenarios, "board_clock_verified": False,
        "modclk": "UNKNOWN", "pll_lock": "UNKNOWN",
        "cpu": "NOT_RUN", "engine": "NOT_RUN",
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("root", type=Path, help="directory of four exact public inputs")
    args = ap.parse_args()
    for ident in HASHES:
        path = args.root / f"01119700F000{ident}.bin"
        data = path.read_bytes()
        result = inspect(data, ident)
        if path.read_bytes() != data:
            raise RuntimeError("input modified during observation")
        print(json.dumps(result, ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()

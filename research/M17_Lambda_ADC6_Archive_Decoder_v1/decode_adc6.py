"""Strict offline display decoder for the named DME31-normal ADC6 read. No transport."""
from dataclasses import dataclass
from project_sources import CASES, MASK_SHA, PRG_SHA, ROM_SHA

CHECKPOINT_SHA = "43b3c3e3ae93dfbde05b0ede872aa1466be9cc0d9bb6531b4cee53dcc3bad3b1"
PROFILE = "bosch_0261200405_7951_b25_dme31_normal"
FIELD = "lambda_selector6_diagnostic_display"
IDENT = bytes.fromhex("0d01f63530343030323136323003")
SCOPE = "ARCHIVED_STOCK_VM_ONLY"

class Reject(ValueError):
    """Fail-closed, machine-readable reason (str(exc))."""

def require(ok, reason):
    if not ok:
        raise Reject(reason)

@dataclass(frozen=True, slots=True)
class Origin:
    archive_sha256: str
    case: str
    epoch: int

@dataclass(frozen=True, slots=True)
class Profile:
    key: str
    rom_sha256: str
    mask_sha256: str
    prg_sha256: str
    ident_block: bytes
    source: Origin

def counts_to_display(raw10):
    """Exact authored V as fixed-point decimal text; not physical measurement."""
    require(type(raw10) is int and 0 <= raw10 <= 1023, "ADC10_RANGE")
    a, r = divmod(raw10, 800)
    return f"{a}.{r * 125:05d}"

def decode_pair(profile, request, reply, *, request_origin, reply_origin):
    """Pure frame-shape check; inputs must originate in a separately verified capture.
    Refuses unrelated FB replies even if LENGTH, SEQ and payload could be identical.
    Caller-supplied identity strings cannot prove native execution or live origin.
    """
    require(type(profile) is Profile and profile.key == PROFILE, "PROFILE")
    require(profile.rom_sha256 == ROM_SHA, "ROM_SHA")
    require(profile.mask_sha256 == MASK_SHA, "MASK_SHA")
    require(profile.prg_sha256 == PRG_SHA, "PRG_SHA")
    require(type(profile.ident_block) is bytes and profile.ident_block == IDENT, "IDENTIFICATION")
    origin = profile.source
    require(type(origin) is Origin and origin.archive_sha256 == CHECKPOINT_SHA and
            type(origin.case) is str and origin.case in CASES and
            type(origin.epoch) is int and origin.epoch == 1, "CAPTURE_SCOPE")
    for a in (request_origin, reply_origin):
        require(type(a) is Origin and type(a.epoch) is int and a == origin, "CROSS_OR_STALE_EPOCH")
    require(type(request) is bytes and len(request) == 5 and request[0] == 4 and
            request[-1] == 3, "REQUEST_SHAPE")
    require(request[2] == 8 and request[3] == 6, "NOT_NAMED_ADC6_READ")
    require(2 <= request[1] <= 254 and request[1] % 2 == 0, "REQUEST_SEQUENCE")
    require(type(reply) is bytes and len(reply) == 6 and reply[0] == 5 and
            reply[-1] == 3, "REPLY_SHAPE")
    require(reply[2] == 0xFB, "REPLY_KIND")
    require(reply[1] == request[1] + 1, "REPLY_SEQUENCE")
    raw10 = int.from_bytes(reply[3:5], "big")
    display = counts_to_display(raw10)
    quality = ["DIOLUM_DME31_DISPLAY_ONLY", "PHYSICAL_TRANSFER_UNVERIFIED"]
    if raw10 in (0, 1023):
        quality.append("ADC_RAIL_NO_PHYSICAL_VALIDITY")
    return {
        "field": FIELD, "quality": quality,
        "raw10": raw10, "payload_hex": reply[3:5].hex(),
        "display": {"decimal": display, "unit": "V", "convention": "DIOLUM_DME31_L_SONDE_V1_1",
                    "microvolts_display_only": raw10 * 1250},
        "source": {"scope": SCOPE, "capture_sha256": origin.archive_sha256,
                   "case": origin.case, "epoch": origin.epoch,
                   "request_hex": request.hex(), "reply_hex": reply.hex(),
                   "profile": PROFILE, "rom_sha256": ROM_SHA, "mask_sha256": MASK_SHA, "prg_sha256": PRG_SHA},
        "fresh": False, "physical": False, "physical_sensor_voltage": None,
        "lambda_ratio": None, "afr": None, "write_enabled": False,
    }

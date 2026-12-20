"""A read-only, local catalog import contract. No online, patch or editor API."""
from hashlib import sha256
import json
from pathlib import Path
from types import MappingProxyType

HERE = Path(__file__).resolve().parent
CATALOG_SHA256 = "15c46538f3a0f9ddac892ad341e17bf49ec5a4355d49c46788faaa8ea9e76e41"
EXAMPLE_SHA256 = "9c739bd9d749f22b8b0ca55bcb4f2828f86bcc4557fb9ad99ea7047afc7fbd4e"

def freeze(v):
    if isinstance(v, dict):
        return MappingProxyType({k:freeze(val) for k,val in v.items()})
    if isinstance(v, list):
        return tuple(map(freeze,v))
    return v

def select_bytes(data, active_rom_sha256):
    # Digest of active ROM must come from the native host, never from a UI textbox.
    if type(data) is not bytes or sha256(data).hexdigest() != CATALOG_SHA256:
        raise ValueError("Unrecognized catalog digest")
    content = json.loads(data)
    if content.get("editable") is not False or content.get("structural_only") is not True:
        raise ValueError("Catalog must be structural and read-only")
    matches = [v for v in content["variants"].values() if v["rom_sha256"] == active_rom_sha256]
    if len(matches) != 1 or any(m.get("editable") is not False for m in matches[0]["maps"]):
        raise ValueError("No single read-only profile matches this ROM")
    return freeze(matches[0])

def select(rom_bytes):
    """Return the exact immutable profile for this image, or raise ValueError."""
    if type(rom_bytes) is not bytes or len(rom_bytes) != 32768:
        raise ValueError("Expected exact 32 KiB ROM")
    return select_bytes((HERE/"catalog.json").read_bytes(),sha256(rom_bytes).hexdigest())


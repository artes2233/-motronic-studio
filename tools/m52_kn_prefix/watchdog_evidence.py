"""Static watchdog intent and model comparison. Not KN execution."""
from dataclasses import asdict
from hashlib import sha256

from watchdog import DocumentedPart, Watchdog
from source_identity import PROFILE_SHA

# This is only the documented 8 KiB KN internal address range, applied as
# nominal FILE offsets to inspect archive completeness. Mapping to actual
# physical storage is not inferred.
WINDOW = (0x2000, 0x4000)
PAIR_PREFIX = bytes.fromhex("B11E0AB1")
EXPECTED = {"m52_23": 45, "m52_34": 30, "m52_40": 30}


def _positions(data, pattern):
    out = []
    p = data.find(pattern)
    while p != -1:
        out.append(p)
        p = data.find(pattern, p + 1)
    return out


def observe(rom, profile):
    # Require exact source identity here as well as in the bounded caller;
    # direct invocation with synthetic matching byte patterns must not pass.
    if (type(rom) is not bytes or len(rom) != 131072 or profile not in PROFILE_SHA
            or sha256(rom).hexdigest() != PROFILE_SHA[profile]):
        raise ValueError("unqualified observation source identity")
    matches = {n: _positions(rom, PAIR_PREFIX + bytes((n, 0x0A)))
               for n in (0xE1, 0xA1, 0x61, 0x21)}
    if (len(matches[0xA1]) != EXPECTED[profile]
            or any(matches[n] for n in (0xE1, 0x61, 0x21))):
        raise ValueError("exact archived watchdog literal counts differ")
    nominal = rom[WINDOW[0]:WINDOW[1]]
    non_ff = sum(x != 255 for x in nominal)
    reset_pair = 0x2080 in matches[0xA1]
    if profile == "m52_23":
        if non_ff != 7896 or not reset_pair:
            raise ValueError("unexpected SW23 nominal reset evidence")
    elif non_ff or reset_pair:
        raise ValueError("unexpected EU nominal OTP window evidence")
    scenarios = {}
    for part in DocumentedPart:
        # The same static pair evaluated on two different documented ordinary
        # watchdog comparators. Explicit hypothetical active-reset state.
        # No call to candidate_prefix, no changes to its retired instructions.
        w = Watchdog(part, wde=False)
        w.write(0x0A, 0x1E)
        pair_result = w.write(0x0A, 0xA1)
        # Does not feed again. In each comparator a model expiry must occur.
        expiry = w.advance(w.remaining)
        scenarios[part.value] = {
            "source": "DOCUMENTED_OTHER_PART_COMPARISON_NOT_KN",
            "wde": False,
            "sequence": asdict(pair_result),
            "expiry": asdict(expiry),
        }
    return {
        "source": "EXACT_PINNED_ARCHIVE_STATIC_LITERAL_COUNTS",
        "nominal_file_window": list(WINDOW),
        "nominal_window_non_ff": non_ff,
        "nominal_window_sha256": sha256(nominal).hexdigest(),
        "internal_otp_verified": False,
        "adjacent_ldb_immediate_pairs": {f"{n:02X}": len(ats) for n, ats in matches.items()},
        "reset_candidate_pair_present": reset_pair,
        "kn_watchdog_semantics": "UNKNOWN",
        "conditional_comparators": scenarios,
        "native_cpu": "NOT_RUN", "engine": "NOT_RUN",
    }

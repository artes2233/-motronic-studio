#!/usr/bin/env python3
"""Compare an offline logical CKP/CMP archive against the existing shaft model.

No ECU, trace producer, timing correction, pin mapping, or transport is used.
Imported capture metadata is a caller declaration, not authenticated evidence.
"""
import argparse
import json
import math
import re
import sys
from pathlib import Path

FORMAT = "m43-logical-shaft-v1"
PROFILE = "M43_LOGICAL_60_2"
REFERENCE = "MODEL_INTERPOLATED"
CAPTURE = "OFFLINE_LOGICAL_CAPTURE_UNVERIFIED"
CHANNELS = ("CKP", "CMP")
IDENTITY = re.compile(r"[A-Za-z0-9][A-Za-z0-9._:-]{0,79}\Z")
MAX_CLOCK = 10**12
MAX_BYTES = 64 * 1024 * 1024
MAX_EDGES = 1_000_000
COMMON_KEYS = {"format", "profile", "source", "run", "clock",
               "from_us", "to_us", "channels", "edges"}


class TraceError(ValueError):
    pass


def real(x):
    return type(x) in (int, float) and -MAX_CLOCK <= x <= MAX_CLOCK and math.isfinite(x)


def fail(message):
    raise TraceError(message)


def load_trace(path):
    # Bounded read, and reject duplicate keys to avoid conflicting identities.
    def object_pairs(pairs):
        out = {}
        for k, v in pairs:
            if k in out:
                fail(f"duplicate JSON key {k}")
            out[k] = v
        return out
    with Path(path).open("rb") as f:
        raw = f.read(MAX_BYTES + 1)
    if len(raw) > MAX_BYTES:
        fail("trace file exceeds size limit")
    return json.loads(raw.decode("utf-8"), object_pairs_hook=object_pairs,
                      parse_constant=lambda value: fail(f"nonfinite JSON number {value}"))


def validate(doc, source):
    expected_keys = COMMON_KEYS | ({"logical_cam"} if source == REFERENCE else set())
    if (type(doc) is not dict or doc.keys() != expected_keys or doc["format"] != FORMAT
            or doc["profile"] != PROFILE or doc["source"] != source):
        fail(f"invalid trace format, profile or source ({source})")
    for name in ("run", "clock"):
        if type(doc[name]) is not str or IDENTITY.fullmatch(doc[name]) is None:
            fail(f"invalid {name} identifier")
    start, end = doc["from_us"], doc["to_us"]
    if type(start) is not int or type(end) is not int or not 0 <= start < end <= MAX_CLOCK:
        fail("invalid integer clock window")
    channels = doc["channels"]
    if (type(channels) is not list or any(type(c) is not str or c not in CHANNELS for c in channels)
            or len(channels) != len(set(channels))):
        fail("invalid declared channels")
    if source == REFERENCE:
        if set(channels) != set(CHANNELS):
            fail("reference must declare CKP and CMP")
        cam = doc["logical_cam"]
        if type(cam) is not dict or cam.keys() != {"rise_deg", "width_deg"}:
            fail("explicit logical cam parameters required")
        rise, width = cam["rise_deg"], cam["width_deg"]
        if not real(rise) or not real(width) or not 0 <= rise < 720 or not 0 < width < 720-rise:
            fail("invalid logical cam parameters")
    edges = doc["edges"]
    if type(edges) is not list or len(edges) > MAX_EDGES:
        fail("invalid or over-limit edges")
    result = {c: [] for c in channels}
    global_last = start
    for idx, row in enumerate(edges):
        if type(row) is not list or len(row) != 3:
            fail(f"invalid edge shape at {idx}")
        t, ch, level = row
        if (not real(t) or not start < t <= end or t < global_last
                or type(ch) is not str or ch not in result or type(level) is not bool):
            fail(f"invalid clock, channel or level at edge {idx}")
        lst = result[ch]
        if lst and (t <= lst[-1][0] or (source == REFERENCE and level == lst[-1][1])):
            fail(f"duplicate timestamp/nonalternating reference at edge {idx}")
        global_last = t
        lst.append((t, level))
    return result


def compare_channel(expected, observed, tolerance):
    """Only disjoint reference windows are compared; no phase/clock fitting.

    When multiple edges fall into one window, no best match is guessed.
    A polarity mismatch consumes both records as missing+unexpected.
    """
    if any(b[0] - a[0] <= 2*tolerance for a, b in zip(expected, expected[1:])):
        fail("overlapping reference tolerance windows; choose less tolerance")

    summary = {
        "expected": len(expected), "observed": None if observed is None else len(observed),
        "matched": None, "missing": None, "unexpected": None,
        "polarity_mismatch": None, "ambiguous_groups": None,
        "timing_max_abs_us": None, "timing_mean_abs_us": None, "timing_rms_us": None,
        "first_issue": None,
        "status": "NOT_CAPTURED",
    }
    if observed is None:
        return summary
    matched = missing = extra = polarity = ambiguous = 0
    max_abs = sum_abs = sum_sq = 0.0
    j = 0

    def issue(kind, t, detail):
        old = summary["first_issue"]
        if old is None or t < old["time_us"]:
            summary["first_issue"] = {"kind": kind, "time_us": t, **detail}

    for t, level in expected:
        while j < len(observed) and observed[j][0] < t - tolerance:
            ot, ol = observed[j]
            issue("UNEXPECTED", ot, {"observed_high": ol})
            extra += 1
            j += 1
        first = j
        while j < len(observed) and observed[j][0] <= t + tolerance:
            j += 1
        n = j-first
        if not n:
            missing += 1
            issue("MISSING", t, {"expected_high": level})
            continue
        if n != 1:
            missing += 1
            extra += n
            ambiguous += 1
            issue("AMBIGUOUS", min(t, observed[first][0]),
                  {"expected_us": t, "expected_high": level, "candidate_count": n})
            continue
        ot, ol = observed[first]
        if ol != level:
            missing += 1
            extra += 1
            polarity += 1
            issue("POLARITY_MISMATCH", min(t, ot), {"expected_us": t, "observed_us": ot,
                                                    "expected_high": level, "observed_high": ol})
            continue
        matched += 1
        dt = abs(ot-t)
        max_abs = max(max_abs, dt)
        sum_abs += dt
        sum_sq += dt*dt
    while j < len(observed):
        ot, ol = observed[j]
        issue("UNEXPECTED", ot, {"observed_high": ol})
        extra += 1
        j += 1
    summary.update(
        matched=matched, missing=missing, unexpected=extra,
        polarity_mismatch=polarity, ambiguous_groups=ambiguous,
        timing_max_abs_us=max_abs if matched else None,
        timing_mean_abs_us=sum_abs/matched if matched else None,
        timing_rms_us=math.sqrt(sum_sq/matched) if matched else None,
        status=("DIFFERENCES" if missing or extra else
                "MATCH_WITHIN_TOLERANCE" if matched else "NO_TRANSITIONS"),
    )
    return summary


def compare(reference, capture, tolerance):
    if not real(tolerance) or not 0 <= tolerance <= 1_000_000:
        fail("tolerance must be 0..1000000 microseconds")
    expected = validate(reference, REFERENCE)
    observed = validate(capture, CAPTURE)
    for key in ("run", "clock", "from_us", "to_us"):
        if reference[key] != capture[key]:
            fail(f"foreign or mismatched {key}; traces must share the exact window")
    rows = {c: compare_channel(expected[c], observed.get(c), tolerance) for c in CHANNELS}
    states = {r["status"] for r in rows.values()}
    status = ("DIFFERENCES" if "DIFFERENCES" in states else
              "MATCH_WITHIN_TOLERANCE" if states == {"MATCH_WITHIN_TOLERANCE"} else
              "INCOMPLETE_EVIDENCE")
    return {
        "analysis": "OFFLINE_LOGICAL_SHAFT_COMPARISON",
        "reference_source": REFERENCE, "capture_source": CAPTURE,
        "capture_identity": "DECLARED_NOT_AUTHENTICATED",
        "reference_identity": "DECLARED_NOT_AUTHENTICATED",
        "physical_signal": "UNVERIFIED", "native_ecu": "NOT_OBSERVED", "engine": "NOT_RUN",
        "run": reference["run"], "clock": reference["clock"],
        "profile": PROFILE, "from_us": reference["from_us"], "to_us": reference["to_us"],
        "logical_cam": reference["logical_cam"], "tolerance_us": tolerance,
        "status": status, "channels": rows,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("reference", help="model reference JSON")
    parser.add_argument("capture", help="explicit offline logical archive JSON")
    parser.add_argument("--tolerance-us", type=float, required=True,
                        help="edge timestamp tolerance on the shared clock, not automatic alignment")
    args = parser.parse_args(argv)
    try:
        result = compare(load_trace(args.reference), load_trace(args.capture), args.tolerance_us)
    except (TraceError, OSError, UnicodeError, ValueError, RecursionError) as exc:
        print(f"TRACE_ERROR: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, ensure_ascii=False, indent=2, allow_nan=False))
    return {"MATCH_WITHIN_TOLERANCE": 0, "DIFFERENCES": 1,
            "INCOMPLETE_EVIDENCE": 3}[result["status"]]


if __name__ == "__main__":
    sys.exit(main())

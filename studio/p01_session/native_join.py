"""Why the P01 native session cannot be opened on pinned main. No I/O or transport.

The optional row checker audits the *shape* of a finished R3 slot, never freshness.
It cannot create a session, authorize a worker, or turn a file into a sensor reading.
"""
PROFILE = 'B25_R3_WARM_FIXED_LOAD_TRANSIENT_ABA_15'
JOBS = {
    'RPM': ('STATUS_MOTORDREHZAHL', None, 'RAW8'),
    'IAT': ('STATUS_AN_LUFTTEMPERATUR', 'MUX0', 'RAW10'),
    'ECT': ('STATUS_MOTORTEMPERATUR', 'MUX1', 'RAW10'),
}
# Pinned R3 schedule in engine_dme31_bridge.py; not host time or a wall-clock TTL.
FIRST_REQUEST, PERIOD, LEAD = 20_000_000, 2_000_000, 320_000


def blocked_native():
    return {
        'run_id': None, 'source': None, 'profile': PROFILE, 'profile_confirmed': False,
        'reason': '0E1_FIXED_LOAD_0_AIR_20',  # existing public code
        'join': {
            'version': 1, 'status': 'NO_COMMON_NATIVE_SESSION',
            'controls': {'load_pct': {'native_p01_fixed': 0},
                         'air_c': {'native_p01_fixed': 20}},
            'required_channels': {k: {'job': v[0], 'mux': v[1], 'encoding': v[2]}
                                  for k, v in JOBS.items()},
            'missing': ['NATIVE_APPLICATION_RECEIPT_FOR_INTERACTIVE_LOAD_AND_AIR',
                        'R3_NAMED_REPLIES_BOUND_TO_SAME_P01_RUN_AND_REVISION'],
            'why': {
                'p01_model': 'HOST_PLANT_MODEL_ONLY',
                'r3_named': 'PRESET_SCENARIO_ROWS_CHECKED_BY_EXACT_JOIN_AFTER_RUN',
                'current_http_native': 'NO_NATIVE_INPUT_OR_NAMED_READER_ATTACHED',
            },
        },
    }


def inspect_finished_slot(channel, row):
    """Explain defects in an R3 record; even a structurally matching slot is not live.

    Cannot verify raw wire evidence or same-run control provenance from an isolated row.
    Exposes neither raw values nor a path to publish them. Does not use wall time.
    """
    issues = []
    if channel not in JOBS or not isinstance(row, dict):
        return ('UNRECOGNIZED_RECORD',)
    job, mux, enc = JOBS[channel]
    if row.get('job') != job or row.get('raw_encoding') != enc or (
            'applied_input_name' not in row or row['applied_input_name'] != mux):
        issues.append('NAMED_CHANNEL_MISMATCH')
    slot, applied, lower, upper = (row.get(k) for k in
        ('slot','input_apply_tick','request_tick','response_tick'))
    if not all(type(x) is int for x in (slot,applied,lower,upper)):
        issues.append('NO_ACTUAL_APPLICATION_OR_REQUEST_WINDOW')
    elif not (slot >= 0 and lower == FIRST_REQUEST + slot * PERIOD
              and lower - LEAD <= applied < lower < upper < lower + PERIOD - LEAD):
        issues.append('OUTSIDE_APPLIED_SLOT_WINDOW')
    payload = row.get('payload_hex')
    try:
        b = bytes.fromhex(payload) if isinstance(payload, str) and len(payload) == 4 else b''
    except ValueError:
        b = b''
    if len(b) != 2:
        issues.append('INCOMPLETE_PAYLOAD')
    else:
        n = b[0] if enc == 'RAW8' else int.from_bytes(b, 'big')
        if (type(row.get('raw')) is not int or row['raw'] != n
                or n >= (256 if enc == 'RAW8' else 1024)):
            issues.append('RAW_MISMATCH')
    return tuple(issues + ['FINISHED_ROW_NOT_LIVE'])

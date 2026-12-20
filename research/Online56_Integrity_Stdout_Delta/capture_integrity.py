"""Pin and snapshot the four capture files before replaying any events."""
from hashlib import sha256
from hmac import compare_digest
from types import MappingProxyType
import re

FILES=('client.csv','lifecycle.csv','snapshot_read.csv','wire.csv')
FORMAT='motronic-capture-manifest-v1'
MAX_FILE_BYTES=8*1024*1024
LOCKED=MappingProxyType({'9464998a3744ee9b600de7063555c2ca011c65e7e877c26bc6080dfceacaffd9': 'p05_cap127_b25_high', '4738b64966d7737d1a751909b29b347e607132ce168170e7d564d580a3e7aba9': 'p05_cap127_b25_low'})

def capture_manifest(path):
    """Capture only the byte strings verified here will be replayed."""
    data={}
    for name in FILES:
        with (path/name).open('rb') as f:raw=f.read(MAX_FILE_BYTES+1)
        if len(raw)>MAX_FILE_BYTES:raise ValueError('capture member too large: '+name)
        data[name]=raw
    members={name:sha256(data[name]).hexdigest() for name in FILES}
    locked_bytes=(FORMAT+'\n'+''.join(f'{name}\t{len(data[name])}\t{members[name]}\n' for name in FILES)).encode('ascii')
    return sha256(locked_bytes).hexdigest(),members,bytes(locked_bytes),MappingProxyType(data)

def verified_capture(path, expected=None):
    digest,_,_,data=capture_manifest(path)
    if expected is not None:
        if not isinstance(expected,str) or not re.fullmatch(r'[0-9a-fA-F]{64}',expected):
            raise ValueError('expected capture SHA-256 must be exactly 64 hex digits')
        if not compare_digest(digest,expected.lower()):
            raise ValueError('capture SHA-256 does not match caller pin')
    if digest not in LOCKED and expected is None:
        raise ValueError('capture SHA-256 is not a release pin; supply trusted --capture-sha256 for an external capture')
    return dict(capture_sha256=digest,capture_manifest_format=FORMAT,
                capture_pin_origin='bundled_release' if digest in LOCKED else 'caller_supplied',
                capture_id=LOCKED.get(digest)), data

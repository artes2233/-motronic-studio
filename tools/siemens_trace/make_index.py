"""Generate a compact digest allowlist for the Windows standalone tool."""
import csv
from pathlib import Path
import re
import sys

rows = []
with Path(__file__).with_name('inputs.csv').open(encoding='utf8') as source:
    for entry in csv.DictReader(source):
        sha, family, sw = (entry[k] for k in ('sha256', 'family', 'sw'))
        if not (re.fullmatch('[0-9a-f]{64}', sha) and re.fullmatch('MS4[123]', family)
                and re.fullmatch('[0-9A-F]{4,7}', sw)):
            raise ValueError('invalid manifest entry')
        rows.append(f'{{"{sha}",{family[2:]},L"{sw}"}},')
if len(rows) != 15:
    raise ValueError('incomplete manifest')
Path(sys.argv[1]).write_text('\n'.join(rows)+'\n', encoding='ascii')

"""Read KB44 summaries or verify a local full copy and inspect archived trace rows."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import sqlite3

if __package__:
    from .catalog import CALIBRATIONS, RAM, SQLITE_SHA256
else:
    from catalog import CALIBRATIONS, RAM, SQLITE_SHA256


def find_calibration(address):
    """Return entries with this exact CPU header or body address."""
    return [m for m in CALIBRATIONS if address in (m.header_cpu, m.body_cpu)]


def search_kb44(text):
    """Match names, addresses and archived evidence, preserving uncertainty fields."""
    term = text.strip().casefold()
    if not term:
        raise ValueError("empty search")
    for row in (*CALIBRATIONS, *RAM):
        data = row._asdict()
        for field in ("header_cpu", "body_cpu"):
            if field in data:
                data[field] = f"0x{data[field]:04X}"
        if any(term in str(v).casefold() for v in data.values()):
            yield {"table": type(row).__name__, **data}
    for table in ("evidence", "findings", "provenance", "traces", "sources"):
        with Path(__file__).with_name(table + ".csv").open(encoding="utf-8", newline="") as f:
            for data in csv.DictReader(f):
                if any(term in v.casefold() for v in data.values()):
                    yield {"table": table, **data}


def trace_at_pc(database, pc, limit=20):
    """Query only the pinned KB44 SQLite archive. PC is a CPU address."""
    path = Path(database).resolve(strict=True)
    digest = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024 * 1024), b""):
            digest.update(block)
    if digest.hexdigest() != SQLITE_SHA256:
        raise ValueError("Expected Motronic_405_KB44_Reconciled.sqlite (KB44)")
    db = sqlite3.connect(path.as_uri() + "?mode=ro&immutable=1", uri=True)
    try:
        db.row_factory = sqlite3.Row
        rows = db.execute("""
            SELECT f.artifact, f.member, f.scenario, f.rom, f.provenance,
                   r.row_ordinal, r.cycle, r.pc, r.executed_pc, r.kind, r.actual
            FROM kb33_trace_rows r JOIN kb33_trace_files f USING (trace_file_id)
            WHERE r.pc = ? OR r.executed_pc = ?
            ORDER BY r.trace_file_id, r.row_ordinal LIMIT ?
        """, (pc, pc, limit))
        return [dict(row) for row in rows]
    finally:
        db.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("query", help="text or hexadecimal address")
    parser.add_argument("--database", type=Path, help="full KB44 SQLite for PC trace lookup")
    parser.add_argument("--limit", type=int, default=20)
    args = parser.parse_args()
    if not 1 <= args.limit <= 1000:
        parser.error("limit must be 1..1000")
    try:
        rows = (trace_at_pc(args.database, int(args.query, 16), args.limit)
                if args.database else search_kb44(args.query))
        for i, row in enumerate(rows):
            if i >= args.limit:
                break
            print(json.dumps(row, ensure_ascii=False))
    except (OSError, ValueError, sqlite3.Error) as error:
        parser.error(str(error))


if __name__ == "__main__":
    main()

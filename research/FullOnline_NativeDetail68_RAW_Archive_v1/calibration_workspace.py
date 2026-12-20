"""Motronic Studio: host-only RAW staging. No file, network, ROM or ECU writes."""

import json
import re
from copy import deepcopy
from hashlib import sha256
from math import prod
from secrets import token_hex
from threading import RLock


class CalibrationError(ValueError):
    """Invalid catalogue, stale UI state, or rejected edit."""


def _need(ok, message):
    if not ok:
        raise CalibrationError(message)


def _decode(data):
    def unique(pairs):
        result = {}
        for key, value in pairs:
            _need(key not in result, "duplicate JSON key: " + key)
            result[key] = value
        return result

    _need(type(data) is bytes, "expected UTF-8 JSON bytes")
    try:
        return json.loads(data.decode("utf-8"), object_pairs_hook=unique)
    except (ValueError, RecursionError) as ex:
        raise CalibrationError(f"invalid JSON: {ex}") from ex


def _keys(obj, fields):
    _need(type(obj) is dict and set(obj) == set(fields.split()),
          "expected exactly: " + fields)


def _register(name, used):
    _need(type(name) is str and re.fullmatch(r"[A-Za-z0-9_][A-Za-z0-9_.:-]{0,95}", name),
          "invalid identifier")
    _need(name.lower() not in used, "ambiguous identifier: " + name)
    used.add(name.lower())


def _limits(m):
    half = 1 << (8 * m["width"] - 1)
    return (-half, half - 1) if m["signed"] else (0, 2 * half - 1)


def _validate_maps(entries, size, synthetic):
    _need(type(entries) is list and entries, "empty map list")
    names, spans = set(), []
    for m in entries:
        _keys(m, "id offset layout shape axes width endian signed evidence")
        _register(m["id"], names)
        evidence = m["evidence"]
        _keys(evidence, "level source")
        level = "synthetic" if synthetic else "verified"
        _need(evidence["level"] == level, "wrong or unknown evidence level")
        source = evidence["source"]
        _need(type(source) is str and source.strip() and source.isprintable(),
              "missing evidence source")

        shape, axes = m["shape"], m["axes"]
        offset, width = m["offset"], m["width"]
        _need(m["layout"] == "row-major", "unsupported layout")
        _need(type(width) is int and width in (1, 2, 4), "bad cell width")
        _need(m["endian"] in ("big", "little") and type(m["signed"]) is bool,
              "endian and signedness must be explicit")
        _need(type(shape) is list and len(shape) <= 2 and
              all(type(n) is int and 1 <= n <= size for n in shape), "bad shape")
        _need(type(offset) is int and 0 <= offset <= size - width * prod(shape),
              "map outside ROM")
        spans.append((offset, offset + width * prod(shape), m["id"]))
        _need(type(axes) is list and len(axes) == len(shape), "wrong axis count")
        axis_names = set()
        for axis, count in zip(axes, shape):
            _keys(axis, "id raw")
            _register(axis["id"], axis_names)
            raw = axis["raw"]
            _need(type(raw) is list and len(raw) == count and
                  all(type(x) is int and -(1 << 31) <= x < (1 << 32) for x in raw)
                  and len(set(raw)) == count, "invalid or ambiguous RAW axis")
    spans.sort()
    for left, right in zip(spans, spans[1:]):
        _need(left[1] <= right[0], f"overlap: {left[2]} / {right[2]}")
    return {m["id"]: m for m in entries}


class Workspace:
    """One immutable base + checked catalogue. Edits are sparse and reversible."""

    def __init__(self, rom, catalog_json, *, trusted_catalog_sha256, allow_synthetic=False):
        _need(type(rom) in (bytes, bytearray) and len(rom), "empty or invalid ROM")
        _need(type(catalog_json) is bytes, "expected catalogue bytes")
        self._base = bytes(rom)
        self._rom_hash = sha256(self._base).hexdigest()
        self._catalog_hash = sha256(catalog_json).hexdigest()
        _need(type(trusted_catalog_sha256) is str and
              self._catalog_hash == trusted_catalog_sha256, "untrusted catalogue hash")
        catalog = _decode(catalog_json)
        _need(type(catalog) is dict, "invalid catalogue")
        self._read_only = catalog.pop("read_only", True)
        _need(type(self._read_only) is bool, "read_only must be a boolean")
        _keys(catalog, "schema rom_sha256 synthetic maps")
        _need(catalog["schema"] == "motronic.catalog.v1", "wrong catalogue schema")
        _need(catalog["rom_sha256"] == self._rom_hash, "wrong base SHA-256")
        self._synthetic = catalog["synthetic"]
        _need(type(self._synthetic) is bool and
              (not self._synthetic or allow_synthetic is True), "synthetic data not enabled")
        self._maps = _validate_maps(catalog["maps"], len(self._base), self._synthetic)
        self._state = {}  # file offset -> (map_id, index tuple, new RAW)
        self._undo, self._redo = [], []
        self._session, self._revision = token_hex(16), 0
        self._lock = RLock()

    @property
    def _token(self):
        return f"{self._session}:{self._revision}"

    def _check(self, token):
        _need(type(token) is str and token == self._token, "stale workspace token")

    def _cell(self, map_id, index):
        _need(type(map_id) is str and map_id in self._maps, "unknown map")
        m = self._maps[map_id]
        _need(type(index) is list and len(index) == len(m["shape"]), "wrong index rank")
        linear = 0
        for x, n in zip(index, m["shape"]):
            _need(type(x) is int and 0 <= x < n, "index out of range")
            linear = linear * n + x
        return m, m["offset"] + linear * m["width"]

    def _original(self, m, pos):
        return int.from_bytes(self._base[pos:pos + m["width"]], m["endian"],
                              signed=m["signed"])

    def read(self, map_id, index, *, original=False):
        """Read a RAW integer. Index is [], [i], or [row, col]."""
        with self._lock:
            m, pos = self._cell(map_id, index)
            if not original and pos in self._state:
                return self._state[pos][2]
            return self._original(m, pos)

    def _candidate(self, edits):
        _need(not self._read_only, "read-only catalogue")
        _need(type(edits) is list and edits, "expected non-empty edit list")
        result, seen = self._state.copy(), set()
        for edit in edits:
            _keys(edit, "map_id index raw")
            index, raw = edit["index"], edit["raw"]
            m, pos = self._cell(edit["map_id"], index)
            _need(pos not in seen, "intersecting edits")
            seen.add(pos)
            lo, hi = _limits(m)
            _need(type(raw) is int and lo <= raw <= hi, f"RAW outside {lo}..{hi}")
            if raw == self._original(m, pos):
                result.pop(pos, None)
            else:
                result[pos] = m["id"], tuple(index), raw
        return result

    def _changes(self, state):
        result = []
        for pos in sorted(state):
            map_id, index, raw = state[pos]
            m = self._maps[map_id]
            width = m["width"]
            result.append({
                "map_id": map_id, "index": list(index), "offset": pos,
                "old_raw": self._original(m, pos), "new_raw": raw,
                "old_hex": self._base[pos:pos + width].hex(),
                "new_hex": raw.to_bytes(width, m["endian"], signed=m["signed"]).hex(),
            })
        return result

    def _report(self, state):
        return {
            "schema": "motronic.staged.v1", "target": "host-only",
            "synthetic": self._synthetic, "read_only": self._read_only,
            "base_sha256": self._rom_hash,
            "catalog_sha256": self._catalog_hash, "changes": self._changes(state),
        }

    def snapshot(self):
        """Return detached, JSON-safe metadata and current cumulative diff."""
        with self._lock:
            maps = [dict(deepcopy(m), raw_limits=list(_limits(m))) for m in self._maps.values()]
            return dict(self._report(self._state), token=self._token, maps=maps,
                        can_rollback=bool(self._undo), can_redo=bool(self._redo))

    def preview(self, edits, *, token):
        """Validate the whole batch without changing state. Diff is relative to ROM."""
        with self._lock:
            self._check(token)
            return self._changes(self._candidate(edits))

    def _push(self, state):
        if state != self._state:
            self._undo.append(self._state)
            self._state = state
            self._redo.clear()
            self._revision += 1

    def stage(self, edits, *, token):
        """Commit one validated batch to host memory; return the new UI snapshot."""
        with self._lock:
            self._check(token)
            self._push(self._candidate(edits))
            return self.snapshot()

    def _move(self, src, dst, token):
        with self._lock:
            self._check(token)
            _need(src, "no transaction in history")
            dst.append(self._state)
            self._state = src.pop()
            self._revision += 1
            return self.snapshot()

    def rollback(self, *, token):
        return self._move(self._undo, self._redo, token)

    def redo(self, *, token):
        return self._move(self._redo, self._undo, token)

    def _encode(self, state):
        data = json.dumps(self._report(state), sort_keys=True, separators=(",", ":"))
        return (data + "\n").encode("utf-8")

    def manifest(self, *, token):
        """Canonical UTF-8 JSON bytes. Never contains a modified ROM."""
        with self._lock:
            self._check(token)
            return self._encode(self._state)

    def restore(self, manifest, *, token):
        """Reconstruct a canonical manifest as one transaction on a clean base."""
        with self._lock:
            self._check(token)
            _need(not self._read_only, "read-only catalogue")
            _need(not self._state, "restore needs a clean workspace")
            data = _decode(manifest)
            _keys(data, "schema target synthetic read_only base_sha256 catalog_sha256 changes")
            _need(data["base_sha256"] == self._rom_hash, "stale base SHA-256")
            _need(data["catalog_sha256"] == self._catalog_hash, "stale catalogue SHA-256")
            _need(type(data["changes"]) is list, "invalid changes")
            edits = []
            for change in data["changes"]:
                _keys(change, "map_id index offset old_raw new_raw old_hex new_hex")
                edits.append({"map_id": change["map_id"], "index": change["index"],
                              "raw": change["new_raw"]})
            state = self._candidate(edits) if edits else {}
            _need(self._encode(state) == manifest, "inconsistent or non-canonical manifest")
            self._push(state)
            return self.snapshot()

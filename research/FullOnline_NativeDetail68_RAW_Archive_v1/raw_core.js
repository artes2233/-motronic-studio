'use strict';
// Host-only frontend of the accepted workspace. No device, runtime or network API.
const FullOnlineRaw = (() => {
  const need = (ok, msg) => { if (!ok) throw Error(msg); };
  const safe = Number.isSafeInteger;
  const own = (obj, key) => Object.hasOwn(obj, key);
  const hex = bytes => Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('');
  const equal = (a, b) => JSON.stringify(a) === JSON.stringify(b);
  const canon = x => x && typeof x === 'object'
    ? (Array.isArray(x) ? '[' + x.map(canon).join(',') + ']'
      : '{' + Object.keys(x).sort().map(k => JSON.stringify(k) + ':' + canon(x[k])).join(',') + '}')
    : JSON.stringify(x);

  function identity(p) {
    return {
      run_id: p.run, rom_sha256: p.rom, mask_sha256: p.mask,
      source_archive_sha256: p.source, observer_archive_sha256: p.observer,
      source_manifest_sha256: p.manifest, gzip_sha256: p.gzip, jsonl_sha256: p.journal,
      scenario_sha256: null, time_basis: 'MODEL_CYCLES'
    };
  }

  function sameProfile(source, pins) {
    return !!source && Object.entries(identity(pins)).every(([k, v]) => own(source, k) && source[k] === v);
  }

  async function bindRom(data, rom, run, pins, hash) {
    need(sameProfile(run, pins), 'Сначала выберите закреплённый архивный прогон');
    need(rom.length === 32768 && await hash(rom) === pins.rom &&
      data.rom_sha256 === pins.rom, 'Неверный SHA-256 B25 или размер ROM');
    const maps = data.maps;
    need(data.structural_only === true && data.editable === false && maps.length === 99,
      'Неверный каталог только для чтения');
    let count = 0;
    for (let i = 0; i < maps.length; i++) {
      const m = maps[i], [r, c] = m.shape;
      need(m.index === i + 1 && m.id === pins.rom + ':' + m.index && m.editable === false &&
        m.label === null && m.unit === null && m.raw_type === 'uint8' && m.layout === 'row-major' &&
        m.width === 1 && safe(m.offset) && m.offset >= 0 &&
        safe(r) && safe(c) && r > 0 && c > 0 && r * c === m.cells_raw.length &&
        m.offset + r * c <= rom.length && m.cells_raw.every((x, j) => x === rom[m.offset + j]),
        'RAW не совпадает со структурой #' + (i + 1));
      count += r * c;
    }
    const m = maps.find(x => x.header_cpu === 'F20A');
    const f = data.f20a;
    need(count === 1565 && f.read_only === true && !f.synthetic &&
      m && f.map.id === 'F20A' && f.map.offset === m.offset &&
      equal(f.map.shape, m.shape) && equal(f.cells_raw, m.cells_raw) &&
      equal(f.map.axes.map(x => [x.id, x.raw]), m.axes.map(x => [x.source_reg, x.breakpoints_raw])),
      'F20A не согласована с проверкой RAW Workspace');
    return maps;
  }

  // Only a generated, explicitly marked demo fixture reaches this API from the UI.
  function demo(data) {
    need(data.synthetic === true && data.target === 'host-only' && data.read_only === false &&
      data.base_sha256 === '630dcd2966c4336691125448bbb25b4ff412a49c732db2c8abc1b8581bd710dd' &&
      data.catalog_sha256 === '97f382a0bb3c604c459a0d96a597565db93eb4b03f1bfb8ce5d7da9dfdd19715',
      'Ожидается только синтетическая фикстура');
    const base = Uint8Array.from({length:32}, (_, i) => i);
    const maps = new Map(data.maps.map(m => [m.id, m]));
    const dv = new DataView(base.buffer);
    let state = new Map(), undo = [], redo = [], revision = 0;
    const session = Object.freeze({});
    const get = (view, m, pos) => view['get' + (m.signed ? 'Int' : 'Uint') + (8 * m.width)](pos, m.endian === 'little');
    const put = (view, m, pos, raw) => view['set' + (m.signed ? 'Int' : 'Uint') + (8 * m.width)](pos, raw, m.endian === 'little');
    function locate(id, idx) {
      need(maps.has(id), 'Неизвестная демо-таблица');
      const m = maps.get(id);
      need(Array.isArray(idx) && idx.length === m.shape.length, 'Неверное число индексов');
      let k = 0;
      idx.forEach((x, i) => {
        need(safe(x) && x >= 0 && x < m.shape[i], 'Индекс вне таблицы');
        k = k * m.shape[i] + x;
      });
      return [m, m.offset + k * m.width];
    }
    function expect(token) {
      need(token?.session === session && token.revision === revision, 'Черновик устарел');
    }
    function diff(values) {
      return Array.from(values.keys()).sort((a, b) => a - b).map(offset => {
        const [id, index, raw] = values.get(offset), m = maps.get(id);
        const buf = new Uint8Array(m.width);
        put(new DataView(buf.buffer), m, 0, raw);
        return {map_id:id, index:index.slice(), offset, new_raw:raw, new_hex:hex(buf),
          old_raw:get(dv, m, offset), old_hex:hex(base.slice(offset, offset + m.width))};
      });
    }
    function candidate(edits) {
      need(Array.isArray(edits) && edits.length, 'Нет изменений');
      const next = new Map(state), seen = new Set();
      for (const edit of edits) {
        need(edit && Object.keys(edit).sort().join(' ') === 'index map_id raw', 'Неверный пакет правок');
        const [m, k] = locate(edit.map_id, edit.index);
        need(!seen.has(k), 'Две правки одной ячейки в пакете');
        seen.add(k);
        need(safe(edit.raw) && edit.raw >= m.raw_limits[0] && edit.raw <= m.raw_limits[1],
          'RAW вне ' + m.raw_limits.join('…'));
        if (edit.raw === get(dv, m, k)) next.delete(k);
        else next.set(k, [m.id, edit.index.slice(), edit.raw]);
      }
      return next;
    }
    function snapshot() {
      return {token:Object.freeze({session, revision}), changes:diff(state),
        can_rollback:undo.length > 0, can_redo:redo.length > 0};
    }
    return Object.freeze({
      read(id, idx) {
        const [m, k] = locate(id, idx);
        return state.has(k) ? state.get(k)[2] : get(dv, m, k);
      },
      snapshot,
      preview(edits, token) { expect(token); return diff(candidate(edits)); },
      stage(edits, token) {
        expect(token);
        const next = candidate(edits);
        if (!equal(diff(next), diff(state))) { undo.push(state); redo = []; state = next; revision++; }
        return snapshot();
      },
      rollback(token) {
        expect(token); need(undo.length, 'Нет транзакций для отмены');
        redo.push(state); state = undo.pop(); revision++;
        return snapshot();
      },
      redo(token) {
        expect(token); need(redo.length, 'Нет транзакций для повтора');
        undo.push(state); state = redo.pop(); revision++;
        return snapshot();
      },
      manifest(token) {
        expect(token);
        return canon({schema:'motronic.staged.v1', target:'host-only', synthetic:true, read_only:false,
          base_sha256:data.base_sha256, catalog_sha256:data.catalog_sha256, changes:diff(state)}) + '\n';
      }
    });
  }

  return {identity, sameProfile, bindRom, demo};
})();
if (typeof module === 'object' && module.exports) module.exports = FullOnlineRaw;

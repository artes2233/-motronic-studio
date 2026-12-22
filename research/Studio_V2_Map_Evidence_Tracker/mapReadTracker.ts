/** UI-state reducer. Feed only the existing qualified native operand-read path.
 * Addresses are CPU byte addresses, ranges are catalog-owned and half open.
 * 'read' is not an interpolated cell estimate; only its witnessed byte is current.
 */
type Scope = Readonly<{ run: string; epoch: number }>;
export type MapBody = Readonly<{ map: number; start: number; end: number }>;
type Window = Readonly<Scope & { startTick: number; endTick: number }>;
export type NativeRead = Readonly<Scope & {
  source: 'NATIVE_STOCK_7951_OPERAND'; map: number; tick: number;
  address: number; pc: number; raw: number;
}>;
export type MapReadTracker = Readonly<{
  scope: Scope | null; selected: MapBody | null; phase: 'IDLE' | 'ACTIVE' | 'OFF';
  windowEnd: number; lastRead: number; current: NativeRead | null;
  history: readonly NativeRead[]; limit: number;
}>;
export type TrackerAction =
  | { type: 'open'; scope: Scope }
  | { type: 'select'; map: MapBody | null }
  | { type: 'frame'; window: Window; reads: readonly NativeRead[] }
  | { type: 'no-fresh'; scope: Scope }
  | { type: 'off'; scope: Scope };

const int = (x: number, max = Number.MAX_SAFE_INTEGER) =>
  Number.isSafeInteger(x) && x >= 0 && x <= max;
const same = (a: Scope | null, b: Scope) => a?.run === b.run && a.epoch === b.epoch;
const validScope = (s: Scope) => typeof s.run === 'string' && s.run.length > 0 && int(s.epoch);
const sameMap = (a: MapBody | null, b: MapBody | null) =>
  a === b || !!(a && b && a.map === b.map && a.start === b.start && a.end === b.end);

export function createMapReadTracker(limit = 128): MapReadTracker {
  if (!int(limit, 4096) || limit === 0) throw new RangeError('history limit');
  return { limit, scope: null, selected: null, phase: 'IDLE', windowEnd: -1, lastRead: -1,
    current: null, history: [] };
}

export function reduceMapReadTracker(s: MapReadTracker, a: TrackerAction): MapReadTracker {
  switch (a.type) {
    case 'open':
      if (!validScope(a.scope) || same(s.scope, a.scope)) return s;
      return { ...createMapReadTracker(s.limit), selected: s.selected, scope: { ...a.scope }, phase: 'ACTIVE' };
    case 'select': {
      const m = a.map;
      if (m && (!int(m.map, 99) || m.map < 1 || !int(m.start, 65535) ||
          !int(m.end, 65536) || m.start >= m.end)) return s;
      if (sameMap(s.selected, m)) return s;
      return { ...s, selected: m && { ...m }, current: null, history: [] };
    }
    case 'off':
      return s.phase === 'ACTIVE' && same(s.scope, a.scope) ? { ...s, phase: 'OFF', current: null } : s;
    case 'no-fresh':
      return s.phase === 'ACTIVE' && same(s.scope, a.scope) ? { ...s, current: null } : s;
    case 'frame': {
      const { startTick, endTick } = a.window;
      if (s.phase !== 'ACTIVE' || !same(s.scope, a.window) || !int(startTick) || !int(endTick) ||
          startTick >= endTick || startTick < s.windowEnd) return s;
      const history = [...s.history];
      let lastRead = s.lastRead, current: NativeRead | null = null;
      for (const read of a.reads) {
        const m = s.selected;
        if (!m || !same(s.scope, read) || read.source !== 'NATIVE_STOCK_7951_OPERAND' ||
            read.map !== m.map || !int(read.tick) || read.tick <= lastRead ||
            read.tick < startTick || read.tick >= endTick ||
            !int(read.address, 65535) || read.address < m.start || read.address >= m.end ||
            !int(read.raw, 255) || !int(read.pc, 65535)) continue;
        current = { ...read };
        lastRead = read.tick;
        history.push(current);
        if (history.length > s.limit) history.shift();
      }
      return { ...s, windowEnd: endTick, current, lastRead, history };
    }
  }
}

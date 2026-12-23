import crypto from 'node:crypto';
import type {
  AxisInfo,
  ChecksumInfo,
  DtcSlot,
  EcuInfo,
  MapCategory,
  MapDef,
  TrustLevel,
} from '../shared/types.js';
import {
  calcSum16,
  decodeAxis36A6,
  evalEq,
  readRawValue,
  writeRawValue,
} from '../shared/math.js';

const VIN_ALPHA = '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ-';

const HW_LIST = [
  '0261200405',
  '0261200403',
  '0261200402',
  '0261200400',
  '0261200413',
  '0261200404',
  '0261203484',
  '0261203506',
];

const AXES_META: Record<number, { varName: string; eq: string; unit: string }> = {
  0xcd: { varName: 'RPM', eq: 'X*40', unit: 'rpm' },
  0xd2: { varName: 'Load', eq: 'X/20', unit: 'ms' },
  0xd3: { varName: 'RawLoad', eq: 'X/20', unit: 'ms?' },
  0xd4: { varName: 'ECT', eq: 'X*0.75-48', unit: '°C' },
  0xd0: { varName: 'IAT', eq: 'X*0.75-48', unit: '°C' },
  0xd5: { varName: 'Volt', eq: 'X*0.068', unit: 'V' },
  0xcb: { varName: 'TPS', eq: 'X*0.5625', unit: '%' },
  0xc9: { varName: 'varC9', eq: 'X', unit: 'raw' },
  0xca: { varName: 'varCA', eq: 'X', unit: 'raw' },
  0xcf: { varName: 'varCF', eq: 'X', unit: 'raw' },
  0xd1: { varName: 'varD1', eq: 'X', unit: 'raw' },
  0xd6: { varName: 'PostStartCnt', eq: 'X', unit: 'cyc' },
  0x27: { varName: 'ECT_ADC', eq: 'X', unit: 'ADC' },
  0x1c: { varName: 'var1C', eq: 'X', unit: 'raw' },
};

const DTC_MEANINGS: Record<string, string> = {
  '1211': 'DME Control Unit (Internal / EPROM Checksum)',
  '1215': 'Air Mass Meter (MAF / LMM)',
  '1216': 'Throttle Position Sensor (TPS)',
  '1218': 'Output Stage / Injector Supply',
  '1221': 'Lambda (O2) Sensor #1',
  '1222': 'Lambda Control Limit Exceeded',
  '1223': 'Engine Coolant Temp Sensor (ECT)',
  '1224': 'Intake Air Temp Sensor (IAT)',
  '1231': 'Battery Voltage / DME Main Relay',
  '1234': 'Vehicle Speed Sensor (VSS)',
  '1236': 'A/C Compressor Cutoff Relay',
  '1237': 'A/C Compressor Relay',
  '1238': 'A/C Auxiliary Fan',
  '1241': 'Idle Air Control / MAF Fallback',
  '1242': 'A/C Evaporator / Compressor Signal',
  '1243': 'Crankshaft Position Sensor (CPS)',
  '1244': 'Camshaft Position Sensor (CAM)',
  '1245': 'EGS / Automatic Transmission Interface',
  '1247': 'Ignition Secondary / Coil Feedback',
  '1251': 'Fuel Injector #1 (or Bank 1)',
  '1252': 'Fuel Injector #2',
  '1253': 'Fuel Injector #3',
  '1254': 'Fuel Injector #4',
  '1255': 'Fuel Injector #5',
  '1256': 'Fuel Injector #6',
  '1261': 'Fuel Pump Relay',
  '1262': 'Idle Speed Control Valve (IAC)',
  '1263': 'Evaporative Purge Valve (EVAP)',
  '1264': 'O2 Sensor Heater Relay',
  '1265': 'Check Engine Lamp (CEL)',
  '1271': 'Ignition Coil #1 / Stage',
  '1281': 'DME Control Unit Memory Supply',
  '1282': 'Fault Code Memory / Checksum',
  '1283': 'Fuel Injector Final Stage',
  '1285': 'Knock / Secondary Input Stage',
};

interface KnownMeta {
  title: string;
  category: MapCategory;
  eq: string;
  unit: string;
  decimals: number;
  desc: string;
  trust?: TrustLevel;
  kb44Note?: string;
}

const KNOWN_6548: Record<number, KnownMeta> = {
  0: { title: 'Engine Temp Sensor (ECT) Transfer', category: 'MAF & TPS', eq: 'X*0.75-48', unit: '°C', decimals: 1, desc: 'NTC curve: raw ADC (0x27) → coolant temp' },
  2: { title: 'Idle RPM Threshold vs ECT (×40)', category: 'Idle & IAC', eq: 'X*40', unit: 'rpm', decimals: 0, desc: 'Coarse idle RPM table in 40 rpm steps' },
  4: { title: 'Lambda / Emissions ECT Curve #1', category: 'Lambda & EVAP', eq: 'X', unit: 'raw', decimals: 0, desc: 'Differs KAT vs NoKAT' },
  5: { title: 'Lambda / Emissions ECT Curve #2', category: 'Lambda & EVAP', eq: 'X', unit: 'raw', decimals: 0, desc: 'Differs KAT vs NoKAT' },
  6: { title: 'Trim Correction vs var 0xCA', category: 'Lambda & EVAP', eq: 'X-128', unit: 'corr', decimals: 0, desc: '128-centered trim vs 0xCA' },
  7: { title: 'Max Load Clamp vs RPM', category: 'MAF & TPS', eq: 'X/20', unit: 'ms', decimals: 2, desc: 'Maximum load limit vs RPM' },
  8: { title: 'Injector Dead Time vs Voltage', category: 'Fuel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Battery voltage comp (EF6A → Q8.8 high byte → 0x4649)' },
  9: { title: 'Accel Enrich Damper (RPM × RawLoad)', category: 'Accel & Decel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Damping factor vs RPM and raw load (0xD3)' },
  12: { title: 'Table D0 × D4 (EFB8)', category: 'Other (RAW)', eq: 'X', unit: 'raw', decimals: 0, desc: 'KB44 verified geometry & D4 read chain', trust: 'VERIFIED_GEOMETRY', kb44Note: '9677 → F8E8 → EFB8; D4 write 91AA → read 36A9 → R48' },
  13: { title: 'Injector Pulse Time Corr (0xC9 × D0)', category: 'Fuel', eq: 'X-128', unit: 'corr', decimals: 0, desc: '128-centered trim vs 0xC9 and IAT/D0' },
  14: { title: 'Warmup Fuel Enrichment (P/N or MT)', category: 'Fuel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Coolant temperature enrichment' },
  15: { title: 'Fuel Correction vs ECT (5×1)', category: 'Fuel', eq: 'X-128', unit: 'corr', decimals: 0, desc: '128-centered ECT correction' },
  16: { title: 'Warmup / Cold Load Enrichment (4×4)', category: 'Fuel', eq: 'X', unit: 'raw', decimals: 0, desc: 'RPM × Load cold/warmup fuel map' },
  17: { title: 'Accel / Transition Map (6×6)', category: 'Accel & Decel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Transition / accel vs RPM × 0xD3' },
  18: { title: 'Warmup Fuel Enrichment (A/T D/R)', category: 'Fuel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Coolant enrichment under load / Drive' },
  21: { title: 'Warmup Fuel Enrichment #3 (ECT)', category: 'Fuel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Coolant temp enrichment' },
  22: { title: 'Hot Start Enrichment vs IAT', category: 'Fuel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Hot start correction by IAT' },
  23: { title: 'Hot Start Enrichment vs var 0xD1', category: 'Fuel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Hot start correction' },
  24: { title: 'Idle Fuel Map', category: 'Fuel', eq: 'X-128', unit: 'corr', decimals: 0, desc: 'Base fuel map at idle (128 = λ 1.0)' },
  25: { title: 'WOT Fuel Map', category: 'Fuel', eq: 'X-128', unit: 'corr', decimals: 0, desc: 'Full-load fuel enrichment vs RPM (>128 richer)' },
  26: { title: 'Part Throttle Fuel Map (F0FC)', category: 'Fuel', eq: 'X-128', unit: 'corr', decimals: 0, desc: 'Main part-throttle fuel multiplier map (128 = λ 1.0)', trust: 'VERIFIED_NATIVE_ROLE', kb44Note: '8228 → F904 → F0FC; 9A52/363D → R48 (Q8.8) → 44D4. Axes: CD × D2.' },
  27: { title: 'Cold Start / Warmup Fuel vs ECT', category: 'Fuel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Warmup fuel multiplier vs ECT' },
  28: { title: 'Post-Start Enrichment vs Counter', category: 'Fuel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Post-start enrichment vs cycle counter 0xD6' },
  29: { title: 'Cranking Fuel', category: 'Fuel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Cranking pulsewidth factor vs RPM' },
  30: { title: 'Hot Start Correction vs IAT #2', category: 'Fuel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Hot start fuel correction' },
  31: { title: 'Hot Start Correction vs var 0xD1 #2', category: 'Fuel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Hot start fuel correction' },
  32: { title: 'RPM × TPS Load / Alpha-N (F20A)', category: 'MAF & TPS', eq: 'X', unit: 'raw', decimals: 0, desc: 'Calc load coefficient by RPM × TPS (also MAF fallback in DOT49)', trust: 'VERIFIED_NATIVE_ROLE', kb44Note: '823A → F910 → F20A; C316/363D reads CD/CB → 4663; DOT49 fallback → 44CC → R8C.' },
  33: { title: 'Accel Map (RPM × RawLoad 4×4)', category: 'Accel & Decel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Accel map vs RPM × 0xD3' },
  34: { title: 'Accel / Cold Correction vs ECT', category: 'Accel & Decel', eq: 'X', unit: 'raw', decimals: 0, desc: 'ECT accel correction' },
  35: { title: 'Accel Enrichment (RPM × Load 4×4)', category: 'Accel & Decel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Acceleration enrichment vs RPM × Load' },
  36: { title: 'Accel Enrichment ECT Correction', category: 'Accel & Decel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Accel enrichment multiplier vs ECT' },
  37: { title: 'Accel Enrich Fade-Out Rate', category: 'Accel & Decel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Decay rate of accel enrichment' },
  38: { title: 'Accel Enrich Delta Load Sensitivity', category: 'Accel & Decel', eq: 'X', unit: 'raw', decimals: 0, desc: 'Delta-load trigger threshold' },
  39: { title: 'Fuel Restore / Decel Cut Resume RPM', category: 'Accel & Decel', eq: 'X*40', unit: 'rpm', decimals: 0, desc: 'RPM at which fuel resumes after overrun cut-off' },
  42: { title: 'Overrun / KAT ECT Correction', category: 'Lambda & EVAP', eq: 'X', unit: 'raw', decimals: 0, desc: 'Differs KAT vs NoKAT' },
  45: { title: 'Ignition Trim vs RPM (4×1)', category: 'Ignition', eq: 'X*0.75-22.5', unit: '°', decimals: 2, desc: 'RPM ignition trim near cranking block (30 = 0°)' },
  46: { title: 'Cranking Ignition', category: 'Ignition', eq: 'X*0.75-22.5', unit: '° BTDC', decimals: 2, desc: 'Base cranking timing' },
  47: { title: 'Cranking Ignition Add (ECT)', category: 'Ignition', eq: 'X*0.75-22.5', unit: '°', decimals: 2, desc: 'Cranking timing offset vs ECT (30 = 0°)' },
  48: { title: 'Warmup Ignition Idle Add (ECT)', category: 'Ignition', eq: 'X*0.75-22.5', unit: '°', decimals: 2, desc: 'Idle timing offset vs ECT (30 = 0°)' },
  49: { title: 'Ignition Warmup Corr vs ECT #1', category: 'Ignition', eq: 'X', unit: 'raw', decimals: 0, desc: 'ECT ignition correction' },
  50: { title: 'Warmup Ignition Add PT & WOT (F337)', category: 'Ignition', eq: 'X*0.75-22.5', unit: '°', decimals: 2, desc: 'Additional ignition correction by D4 (30 = 0°)', trust: 'VERIFIED_NATIVE_ROLE', kb44Note: '825A → F934 → F337; combines with F425 into AD at A3E2/A3E6/A386.' },
  51: { title: 'Ignition Warmup Corr vs ECT #2', category: 'Ignition', eq: 'X', unit: 'raw', decimals: 0, desc: 'ECT ignition correction' },
  52: { title: 'Overheat Ignition Retard (ECT)', category: 'Ignition', eq: 'X*0.75-22.5', unit: '°', decimals: 2, desc: 'Timing retard on coolant overheat (30 = 0°)' },
  53: { title: 'Alpha-N / Limp Load Map (6×6)', category: 'MAF & TPS', eq: 'X', unit: 'raw', decimals: 0, desc: 'Limp-home / transition load map (differs KAT vs NoKAT)' },
  54: { title: 'Idle Ignition (BTDC)', category: 'Ignition', eq: 'X*0.75-22.5', unit: '° BTDC', decimals: 2, desc: 'Base ignition advance at idle' },
  55: { title: 'Idle Ignition 2 (BTDC)', category: 'Ignition', eq: 'X*0.75-22.5', unit: '° BTDC', decimals: 2, desc: 'Secondary idle ignition table (30 = 0°)' },
  56: { title: 'WOT Ignition (BTDC)', category: 'Ignition', eq: 'X*0.75-22.5', unit: '° BTDC', decimals: 2, desc: 'Full-throttle ignition advance map' },
  57: { title: 'Part Throttle Ignition (F425)', category: 'Ignition', eq: 'X*0.75-22.5', unit: '° BTDC', decimals: 2, desc: 'Main part-throttle ignition advance map', trust: 'VERIFIED_NATIVE_ROLE', kb44Note: '8254 → F942 → F425; A3DA/363D → R48 → +30 − R48_hi → AD. Axes: CD × D2.' },
  58: { title: 'Ignition Retard vs ECT × IAT (3×4)', category: 'Ignition', eq: 'X*0.75', unit: '° retard', decimals: 2, desc: 'Temp timing retard (M3.1 has no knock sensor)' },
  59: { title: 'Ignition / Load Corr Factor (12×5)', category: 'Ignition', eq: 'X', unit: 'raw', decimals: 0, desc: 'RPM × Load factor' },
  60: { title: 'Ignition / Load Limit vs RPM (16×1)', category: 'Ignition', eq: 'X', unit: 'raw', decimals: 0, desc: 'RPM-based factor' },
  61: { title: 'Ignition Dwell (RPM × Voltage)', category: 'Ignition', eq: 'X', unit: 'raw', decimals: 0, desc: 'Coil dwell time vs RPM and battery voltage' },
  63: { title: 'Accel / Transient Map #3 (RPM × D3)', category: 'Accel & Decel', eq: 'X', unit: 'raw', decimals: 0, desc: '6×6 transient map vs RPM × 0xD3' },
  67: { title: 'Closed Loop / Lambda Map (6×6)', category: 'Lambda & EVAP', eq: 'X', unit: 'raw', decimals: 0, desc: 'Closed-loop lambda control map' },
  68: { title: 'Closed Loop / Lambda Map #2 (4×6)', category: 'Lambda & EVAP', eq: 'X', unit: 'raw', decimals: 0, desc: 'Lambda controller 4×6 map (CD × D2)' },
  69: { title: 'Closed Loop / Lambda Map #3 (4×6)', category: 'Lambda & EVAP', eq: 'X', unit: 'raw', decimals: 0, desc: 'Lambda controller 4×6 map (CD × D2)' },
  70: { title: 'Closed Loop / Lambda Map #4 (4×6)', category: 'Lambda & EVAP', eq: 'X', unit: 'raw', decimals: 0, desc: 'Lambda controller 4×6 map (CD × D2)' },
  71: { title: 'Lambda 1 (6×1)', category: 'Lambda & EVAP', eq: 'X', unit: 'raw', decimals: 0, desc: 'Lambda controller curve 1' },
  72: { title: 'Lambda 2 (4×1)', category: 'Lambda & EVAP', eq: 'X', unit: 'raw', decimals: 0, desc: 'Lambda controller curve 2' },
  73: { title: 'Lambda 3 (4×1)', category: 'Lambda & EVAP', eq: 'X', unit: 'raw', decimals: 0, desc: 'Lambda controller curve 3' },
  74: { title: 'Lambda 4 (4×1)', category: 'Lambda & EVAP', eq: 'X', unit: 'raw', decimals: 0, desc: 'Lambda controller curve 4' },
  75: { title: 'Lambda 5 (4×1)', category: 'Lambda & EVAP', eq: 'X', unit: 'raw', decimals: 0, desc: 'Lambda controller curve 5' },
  76: { title: 'IAC Duty Cycle (Normal)', category: 'Idle & IAC', eq: 'X', unit: 'raw', decimals: 0, desc: 'Idle air control valve base duty cycle (RPM × ECT)' },
  77: { title: 'IAC Duty Cycle on Overrun', category: 'Idle & IAC', eq: 'X', unit: 'raw', decimals: 0, desc: 'IAC valve duty cycle on decel/overrun' },
  82: { title: 'Correction vs TPS (10×1)', category: 'MAF & TPS', eq: 'X', unit: 'raw', decimals: 0, desc: '1D curve indexed by TPS (0xCB)' },
  84: { title: 'Target Idle RPM (Base / Alt) (×10)', category: 'Idle & IAC', eq: 'X*10', unit: 'rpm', decimals: 0, desc: 'Target idle RPM in 10 rpm steps' },
  85: { title: 'Target Idle RPM (A/C On) (×10)', category: 'Idle & IAC', eq: 'X*10', unit: 'rpm', decimals: 0, desc: 'Target idle RPM with A/C on' },
  86: { title: 'Target Idle RPM (Drive / A/T) (×10)', category: 'Idle & IAC', eq: 'X*10', unit: 'rpm', decimals: 0, desc: 'Target idle RPM in gear' },
  88: { title: 'Target Idle RPM (Fast / Afterstart)', category: 'Idle & IAC', eq: 'X*10', unit: 'rpm', decimals: 0, desc: 'Elevated post-start target idle RPM' },
  90: { title: 'EVAP Purge Valve Duty Cycle (8×8)', category: 'Lambda & EVAP', eq: 'X', unit: 'raw', decimals: 0, desc: 'Canister purge valve duty cycle (F838 uses 829E → 46D0)' },
  91: { title: 'KAT / Overrun RPM Curve (6×1)', category: 'Lambda & EVAP', eq: 'X', unit: 'raw', decimals: 0, desc: '255 in KAT, 4 in NoKAT' },
};

function decodeVin(bytes: Uint8Array): string {
  let bits = '';
  for (const b of bytes) bits += b.toString(2).padStart(8, '0');
  bits = bits.slice(2);
  let out = '';
  for (let i = 0; i + 6 <= bits.length; i += 6) {
    const v = parseInt(bits.slice(i, i + 6), 2);
    out += v < 36 ? VIN_ALPHA[v] : '-';
  }
  return out;
}

function readU24BE(d: Uint8Array, addr: number): string {
  if (addr < 0 || addr + 3 > d.length) return '';
  const v = (d[addr] << 16) | (d[addr + 1] << 8) | d[addr + 2];
  return v >= 1_000_000 && v <= 1_999_999 ? String(v) : '';
}

function findHw(d: Uint8Array): { hw: string; pos: number } | null {
  for (const num of HW_LIST) {
    const fwd = Buffer.from(num, 'ascii');
    const rev = Buffer.from(num.split('').reverse().join(''), 'ascii');
    const i1 = Buffer.from(d).indexOf(fwd);
    if (i1 >= 0) return { hw: num, pos: i1 };
    const i2 = Buffer.from(d).indexOf(rev);
    if (i2 >= 0) return { hw: num, pos: i2 };
  }
  return null;
}

function makeSimpleAxis(count: number, unit = 'idx', eq = 'X', labels?: number[]): AxisInfo {
  const raw = labels ?? Array.from({ length: count }, (_, i) => i);
  const phys = raw.map((v) => Math.round(evalEq(eq, v) * 1000) / 1000);
  return { varId: null, varName: unit, count: raw.length, raw, phys, eq, unit };
}

function detectPtrTable(d: Uint8Array, sw: string): { ptrAddr: number | null; variant: EcuInfo['variant'] } {
  const tryPtrs = (start: number): number => {
    const ptrs: number[] = [];
    for (let off = start; off < 0x7a00; off += 2) {
      const w = d[off] | (d[off + 1] << 8);
      if (w < 0x8000 || w === 0xffff) break;
      const val = w - 0x8000;
      if (ptrs.length && val < ptrs[ptrs.length - 1]) break;
      ptrs.push(val);
    }
    return ptrs.length;
  };
  if (sw === '1267357951' || tryPtrs(0x78d0) >= 95) {
    // Check exact 7951 table @ 0x78D0
    const first = d[0x78d0] | (d[0x78d1] << 8);
    if (first === 0xeefc) return { ptrAddr: 0x78d0, variant: '7951' };
  }
  const f65 = d[0x78b8] | (d[0x78b9] << 8);
  if (f65 === 0xeefc) {
    return { ptrAddr: 0x78b8, variant: sw.endsWith('6547') || sw.endsWith('7950') ? '403' : '6548' };
  }
  // Auto-scan best table of pointers
  let best = { addr: -1, count: 0 };
  for (let start = 0x7600; start < 0x7c00; start += 2) {
    const c = tryPtrs(start);
    if (c > best.count) best = { addr: start, count: c };
  }
  if (best.count >= 40) {
    return { ptrAddr: best.addr, variant: best.addr > 0x7980 ? '402' : 'UNKNOWN' };
  }
  return { ptrAddr: null, variant: 'UNKNOWN' };
}

function decodePtrMaps(d: Uint8Array, ptrAddr: number, variant: EcuInfo['variant']): MapDef[] {
  const ptrs: { slot: number; hdr: number }[] = [];
  for (let off = ptrAddr; off < 0x7a20; off += 2) {
    const w = d[off] | (d[off + 1] << 8);
    if (w < 0x8000 || w >= 0xfe00) break;
    const hdr = w - 0x8000;
    if (ptrs.length && hdr < ptrs[ptrs.length - 1].hdr) break;
    ptrs.push({ slot: off + 0x8000, hdr });
  }
  const out: MapDef[] = [];
  const is7951 = variant === '7951';
  const fallbackSeq: Record<string, number> = {};

  // Parse maps between ptrs[i] and ptrs[i+1], PLUS handle last map (99th map F8C4 in 7951!)
  for (let i = 0; i < ptrs.length; i++) {
    const hdr = ptrs[i].hdr;
    const nxt = i + 1 < ptrs.length ? ptrs[i + 1].hdr : ptrAddr;
    if (hdr < 0x6000 || hdr + 3 >= d.length) continue;

    // Last self-terminating map (e.g. 7951 #99 @ 0x78C4, C9 x 4)
    if (i === ptrs.length - 1) {
      const v1 = d[hdr];
      const n1 = d[hdr + 1];
      if (n1 < 1 || n1 > 32 || hdr + 2 + n1 * 2 > nxt + 2) continue;
      const d1 = Array.from(d.subarray(hdr + 2, hdr + 2 + n1));
      const c1 = decodeAxis36A6(d1);
      const dataAddr = hdr + 2 + n1;
      const meta1 = AXES_META[v1] ?? { varName: `0x${v1.toString(16).toUpperCase()}`, eq: 'X', unit: 'raw' };
      const yAxis: AxisInfo = {
        varId: v1,
        varName: meta1.varName,
        count: n1,
        raw: c1,
        phys: c1.map((c) => Math.round(evalEq(meta1.eq, c) * 1000) / 1000),
        eq: meta1.eq,
        unit: meta1.unit,
        headerAddr: hdr,
        deltas: d1,
      };
      const isF8C4 = is7951 && hdr === 0x78c4;
      out.push({
        id: `ptr_${i}_${dataAddr.toString(16)}`,
        index: i,
        title: isF8C4 ? 'Curve vs 0xC9 (F8C4, #99)' : `Correction vs ${meta1.varName} (${n1}×1)`,
        category: 'Other (RAW)',
        description: isF8C4
          ? 'DOT54 verified 99th map: 0xC9 × 4, Q8.8 copied into R54'
          : `Last map from pointer table @ 0x${hdr.toString(16).toUpperCase()}`,
        source: 'ECU_PTR',
        trust: isF8C4 ? 'VERIFIED_GEOMETRY' : 'RAW_ONLY',
        kb44Note: isF8C4 ? '9357/82CA/F8C4: C9×4, 768 isolated + 1145 continuous VM runs' : undefined,
        headerAddr: hdr + 0x8000,
        ptrSlot: ptrs[i].slot,
        dataAddr,
        rows: n1,
        cols: 1,
        bits: 8,
        signed: false,
        lsbFirst: false,
        eq: 'X',
        unit: 'raw',
        decimals: 0,
        min: 0,
        max: 255,
        outputType: 'dec',
        xAxis: makeSimpleAxis(1, 'val', 'X', [0]),
        yAxis,
      });
      continue;
    }

    if (nxt > ptrAddr + 2) continue;
    const v1 = d[hdr];
    const n1 = d[hdr + 1];
    if (n1 < 1 || n1 > 64 || hdr + 2 + n1 >= nxt) continue;
    const d1 = Array.from(d.subarray(hdr + 2, hdr + 2 + n1));
    const c1 = decodeAxis36A6(d1);
    const rem = nxt - (hdr + 2 + n1);

    let v2: number | null = null;
    let n2 = 1;
    let d2: number[] | undefined;
    let c2: number[] | undefined;
    let dataAddr = hdr + 2 + n1;

    if (rem === n1) {
      // 1D map
    } else if (hdr + 4 + n1 < nxt) {
      v2 = d[hdr + 2 + n1];
      n2 = d[hdr + 3 + n1];
      if (hdr + 4 + n1 + n2 + n1 * n2 !== nxt) continue;
      d2 = Array.from(d.subarray(hdr + 4 + n1, hdr + 4 + n1 + n2));
      c2 = decodeAxis36A6(d2);
      dataAddr = hdr + 4 + n1 + n2;
    } else {
      continue;
    }

    const idx6548 = is7951 ? (i === 67 || i === 68 ? -1 : i >= 69 ? i - 2 : i) : i;
    const isF8B8 = is7951 && hdr === 0x78b8;
    let meta = KNOWN_6548[idx6548];
    if (isF8B8) {
      meta = {
        title: 'Curve vs D4 (F8B8, #98)',
        category: 'Other (RAW)',
        eq: 'X',
        unit: 'raw',
        decimals: 0,
        desc: 'DOT54 verified 98th map: D4 × 5, R49 high byte copied to 0x4622',
        trust: 'VERIFIED_GEOMETRY',
        kb44Note: 'A4C1/8268/F8B8: D4×5, 768 isolated + 1142 continuous VM runs',
      };
    }

    const m1 = AXES_META[v1] ?? { varName: `0x${v1.toString(16).toUpperCase()}`, eq: 'X', unit: 'raw' };
    const yAxis: AxisInfo = {
      varId: v1,
      varName: m1.varName,
      count: n1,
      raw: c1,
      phys: c1.map((c) => Math.round(evalEq(m1.eq, c) * 1000) / 1000),
      eq: m1.eq,
      unit: m1.unit,
      headerAddr: hdr,
      deltas: d1,
    };

    let xAxis: AxisInfo;
    if (v2 !== null && c2) {
      const m2 = AXES_META[v2] ?? { varName: `0x${v2.toString(16).toUpperCase()}`, eq: 'X', unit: 'raw' };
      xAxis = {
        varId: v2,
        varName: m2.varName,
        count: n2,
        raw: c2,
        phys: c2.map((c) => Math.round(evalEq(m2.eq, c) * 1000) / 1000),
        eq: m2.eq,
        unit: m2.unit,
        headerAddr: hdr + 2 + n1,
        deltas: d2,
      };
    } else {
      xAxis = makeSimpleAxis(1, 'val', 'X', [0]);
    }

    let title: string;
    let category: MapCategory;
    let eq = 'X';
    let unit = 'raw';
    let decimals = 0;
    let desc: string;
    let trust: TrustLevel = 'RAW_ONLY';
    let kb44Note: string | undefined;

    if (meta) {
      title = meta.title;
      category = meta.category;
      eq = meta.eq;
      unit = meta.unit;
      decimals = meta.decimals;
      desc = meta.desc;
      trust = meta.trust ?? 'XDF_CONVENTION';
      kb44Note = meta.kb44Note;
    } else {
      const base = v2 !== null ? `Map ${m1.varName} × ${xAxis.varName} (${n1}×${n2})` : `Curve vs ${m1.varName} (${n1}×1)`;
      const k = (fallbackSeq[base] ?? 0) + 1;
      fallbackSeq[base] = k;
      title = k === 1 ? base : `${base} #${k}`;
      category = 'Other (RAW)';
      desc = `ECU pointer #${i} · hdr CPU 0x${(hdr + 0x8000).toString(16).toUpperCase()} · data 0x${dataAddr.toString(16).toUpperCase()}`;
    }

    const bounds: Record<string, [number, number]> = {
      'X-128': [-128, 127],
      'X*0.75-22.5': [-22.5, 168.75],
      'X*0.75-48': [-48, 143.25],
      'X*0.75': [0, 191.25],
      'X*40': [0, 10200],
      'X*10': [0, 2550],
      'X/20': [0, 12.75],
    };
    const [min, max] = bounds[eq] ?? [0, 255];

    out.push({
      id: `ptr_${i}_${dataAddr.toString(16)}`,
      index: i,
      title,
      category,
      description: desc,
      source: 'ECU_PTR',
      trust,
      kb44Note,
      headerAddr: hdr + 0x8000,
      ptrSlot: ptrs[i].slot,
      dataAddr,
      rows: n1,
      cols: v2 !== null ? n2 : 1,
      bits: 8,
      signed: false,
      lsbFirst: false,
      eq,
      unit,
      decimals,
      min,
      max,
      outputType: 'dec',
      xAxis,
      yAxis,
    });
  }

  return out;
}

function buildStaticMaps(d: Uint8Array, variant: EcuInfo['variant'], calCsStore: number): MapDef[] {
  const out: MapDef[] = [];
  let idx = 1000;

  // RW6C MAF & curves (405/403)
  if (variant !== '402') {
    const mafVolts = Array.from({ length: 256 }, (_, i) => Math.round(((i * 5) / 255) * 1000) / 1000);
    out.push({
      id: 'rw6c_maf_256',
      index: idx++,
      title: 'MAF Sensor Transfer Table (256×1)',
      category: 'MAF & TPS',
      description: '256×16-bit LE airflow linearization (0x6BFC..0x6DFB). Scale for MAF/injector conversion.',
      source: 'RW6C',
      trust: 'XDF_CONVENTION',
      dataAddr: 0x6bfc,
      rows: 256,
      cols: 1,
      bits: 16,
      signed: false,
      lsbFirst: true,
      eq: 'X',
      unit: 'airflow',
      decimals: 0,
      min: 0,
      max: 65535,
      outputType: 'dec',
      xAxis: makeSimpleAxis(1, 'val', 'X', [0]),
      yAxis: makeSimpleAxis(256, 'V', 'X', mafVolts),
    });

    out.push({
      id: 'rw6c_interp_6dfc',
      index: idx++,
      title: 'RW6C 16-bit Linearization (0x6DFC)',
      category: 'Other (RAW)',
      description: '16×16-bit LE curve at 0x6DFC (interpolated by sub_55A9)',
      source: 'RW6C',
      trust: 'RAW_ONLY',
      dataAddr: 0x6dfc,
      rows: 16,
      cols: 1,
      bits: 16,
      signed: false,
      lsbFirst: true,
      eq: 'X',
      unit: 'raw',
      decimals: 0,
      min: 0,
      max: 65535,
      outputType: 'dec',
      xAxis: makeSimpleAxis(1, 'val', 'X', [0]),
      yAxis: makeSimpleAxis(16, 'idx'),
    });

    const iacCurves: [number, string][] = [
      [0x6e1c, 'IAC RPM Error Response #1 (Pos, RC4.5=0)'],
      [0x6e28, 'IAC RPM Error Response #2 (Neg, RC4.5=0)'],
      [0x6e34, 'IAC RPM Error Response #3 (Pos, RC4.5=1)'],
      [0x6e40, 'IAC RPM Error Response #4 (Neg, RC4.5=1)'],
    ];
    for (const [addr, title] of iacCurves) {
      out.push({
        id: `rw6c_${addr.toString(16)}`,
        index: idx++,
        title,
        category: 'Idle & IAC',
        description: `12-byte idle RPM-error response curve @ 0x${addr.toString(16).toUpperCase()}`,
        source: 'RW6C',
        trust: 'RAW_ONLY',
        dataAddr: addr,
        rows: 1,
        cols: 12,
        bits: 8,
        signed: false,
        lsbFirst: false,
        eq: 'X',
        unit: 'raw',
        decimals: 0,
        min: 0,
        max: 255,
        outputType: 'dec',
        xAxis: makeSimpleAxis(12, 'err', 'X', Array.from({ length: 12 }, (_, i) => i * 2)),
        yAxis: makeSimpleAxis(1, 'val'),
      });
    }

    out.push({
      id: 'rw6c_6e4c',
      index: idx++,
      title: 'Accel Enrichment vs Delta-Air (0x6E4C)',
      category: 'Accel & Decel',
      description: '32-byte delta-air accel curve at 0x6E4C (active cells 0..23)',
      source: 'RW6C',
      trust: 'XDF_CONVENTION',
      dataAddr: 0x6e4c,
      rows: 1,
      cols: 32,
      bits: 8,
      signed: false,
      lsbFirst: false,
      eq: 'X',
      unit: 'raw',
      decimals: 0,
      min: 0,
      max: 255,
      outputType: 'dec',
      xAxis: makeSimpleAxis(32, 'dAir'),
      yAxis: makeSimpleAxis(1, 'val'),
    });

    for (const [addr, title] of [
      [0x6e6c, 'Post-Start Fuel Multiplier #1 (0x6E6C)'],
      [0x6e7c, 'Post-Start Fuel Multiplier #2 (0x6E7C)'],
    ] as [number, string][]) {
      out.push({
        id: `rw6c_${addr.toString(16)}`,
        index: idx++,
        title,
        category: 'Fuel',
        description: `16-byte post-start multiplier vs 0xD6 (64 = 1.00×) @ 0x${addr.toString(16).toUpperCase()}`,
        source: 'RW6C',
        trust: 'XDF_CONVENTION',
        dataAddr: addr,
        rows: 1,
        cols: 16,
        bits: 8,
        signed: false,
        lsbFirst: false,
        eq: 'X/64',
        unit: '×',
        decimals: 3,
        min: 0,
        max: 4,
        outputType: 'dec',
        xAxis: makeSimpleAxis(16, 'cyc'),
        yAxis: makeSimpleAxis(1, 'val'),
      });
    }

    for (const [addr, title, desc] of [
      [0x6e8c, 'TPS Idle / Overrun Threshold (0x6E8C)', 'TPS idle threshold vs RPM [1600..2560]'],
      [0x6e90, 'TPS WOT Threshold (0x6E90)', 'TPS full-load threshold vs RPM (stock 72%)'],
    ] as [number, string, string][]) {
      out.push({
        id: `rw6c_${addr.toString(16)}`,
        index: idx++,
        title,
        category: 'MAF & TPS',
        description: desc,
        source: 'RW6C',
        trust: 'XDF_CONVENTION',
        dataAddr: addr,
        rows: 1,
        cols: 4,
        bits: 8,
        signed: false,
        lsbFirst: false,
        eq: 'X*0.5625',
        unit: '% TPS',
        decimals: 2,
        min: 0,
        max: 100,
        outputType: 'dec',
        xAxis: makeSimpleAxis(4, 'rpm', 'X', [1600, 1920, 2240, 2560]),
        yAxis: makeSimpleAxis(1, 'val'),
      });
    }

    out.push({
      id: 'rw6c_6e94',
      index: idx++,
      title: 'RW6C Table 0x6E94 (6×6)',
      category: 'Other (RAW)',
      description: '6×6 table indexed by RPM × Load when RB6.0=1',
      source: 'RW6C',
      trust: 'RAW_ONLY',
      dataAddr: 0x6e94,
      rows: 6,
      cols: 6,
      bits: 8,
      signed: false,
      lsbFirst: false,
      eq: 'X',
      unit: 'raw',
      decimals: 0,
      min: 0,
      max: 255,
      outputType: 'dec',
      xAxis: makeSimpleAxis(6, 'load_idx'),
      yAxis: makeSimpleAxis(6, 'rpm_idx'),
    });

    for (const [addr, title] of [
      [0x6ecc, 'IAC Step Curve #1 (0x6ECC)'],
      [0x6edc, 'IAC Step Curve #2 (0x6EDC)'],
      [0x6eec, 'IAC Step Curve #3 (0x6EEC)'],
    ] as [number, string][]) {
      out.push({
        id: `rw6c_${addr.toString(16)}`,
        index: idx++,
        title,
        category: 'Idle & IAC',
        description: `16-byte IAC step curve vs 0xCE @ 0x${addr.toString(16).toUpperCase()}`,
        source: 'RW6C',
        trust: 'RAW_ONLY',
        dataAddr: addr,
        rows: 1,
        cols: 16,
        bits: 8,
        signed: false,
        lsbFirst: false,
        eq: 'X',
        unit: 'raw',
        decimals: 0,
        min: 0,
        max: 255,
        outputType: 'dec',
        xAxis: makeSimpleAxis(16, 'idx'),
        yAxis: makeSimpleAxis(1, 'val'),
      });
    }

    // Key RW68 Scalars (verified in p405c.lst & KB44 Stock ROM Scalars)
    const scalars: Array<{
      addr: number;
      title: string;
      cat: MapCategory;
      bits: 8 | 16;
      signed?: boolean;
      lsb?: boolean;
      eq: string;
      unit: string;
      dp: number;
      min: number;
      max: number;
      hex?: boolean;
      desc: string;
      trust?: TrustLevel;
    }> = [
      { addr: 0x6a18, title: 'Rev Limiter (EA18)', cat: 'Scalars (RW68)', bits: 16, lsb: true, eq: 'X/4', unit: 'rpm', dp: 0, min: 0, max: 16000, desc: 'Stock 26000 = 6500 rpm (raw speed word threshold)', trust: 'VERIFIED_NATIVE_ROLE' },
      { addr: 0x6a16, title: 'Load/Injector Constant K_ti (EA16)', cat: 'Scalars (RW68)', bits: 16, lsb: true, eq: 'X', unit: 'const', dp: 0, min: 0, max: 65535, desc: 'divu @ 0x4293, mulu @ 0x618E (43478 B25, 46176 B20)', trust: 'VERIFIED_NATIVE_ROLE' },
      { addr: 0x6a1a, title: 'Min Injection Clamp (EA1A)', cat: 'Scalars (RW68)', bits: 16, lsb: true, eq: 'X', unit: 'raw', dp: 0, min: 0, max: 65535, desc: 'Lower RAW clamp before publishing 0x44D8 (stock 500)', trust: 'VERIFIED_NATIVE_ROLE' },
      { addr: 0x6a1c, title: 'Short-Term Trim Neutral (EA1C)', cat: 'Lambda & EVAP', bits: 16, lsb: true, eq: 'X', unit: 'raw', dp: 0, min: 0, max: 65535, desc: 'Neutral base 0x8000 (32768)', trust: 'VERIFIED_NATIVE_ROLE' },
      { addr: 0x6a1e, title: 'Scalar 0x6A1E (EA1E)', cat: 'Scalars (RW68)', bits: 16, lsb: true, eq: 'X', unit: 'raw', dp: 0, min: 0, max: 65535, desc: 'Stock 24000' },
      { addr: 0x6a22, title: 'Lambda CL Upper Limit (0x6A22)', cat: 'Lambda & EVAP', bits: 16, signed: true, lsb: true, eq: 'X', unit: 'signed', dp: 0, min: -32768, max: 32767, desc: 'Upper limit for 0x4114 (+8192)' },
      { addr: 0x6a24, title: 'Lambda CL Lower Limit (0x6A24)', cat: 'Lambda & EVAP', bits: 16, signed: true, lsb: true, eq: 'X', unit: 'signed', dp: 0, min: -32768, max: 32767, desc: 'Lower limit for 0x4114 (-11469)' },
      { addr: 0x6a26, title: 'Lambda Airflow Thresh #1 (0x6A26)', cat: 'Lambda & EVAP', bits: 16, lsb: true, eq: 'X', unit: 'raw', dp: 0, min: 0, max: 65535, desc: 'Stock 120 (B25) / 112 (B20)' },
      { addr: 0x6a28, title: 'Lambda Airflow Thresh #2 (0x6A28)', cat: 'Lambda & EVAP', bits: 16, lsb: true, eq: 'X', unit: 'raw', dp: 0, min: 0, max: 65535, desc: 'Stock 140 (B25) / 120 (B20)' },
      { addr: 0x6a2a, title: 'Lambda Airflow Thresh #3 (0x6A2A)', cat: 'Lambda & EVAP', bits: 16, lsb: true, eq: 'X', unit: 'raw', dp: 0, min: 0, max: 65535, desc: 'Stock 120 (B25) / 80 (B20)' },
      { addr: 0x6a2c, title: 'Lambda Adapt Thresh #1 (0x6A2C)', cat: 'Lambda & EVAP', bits: 16, lsb: true, eq: 'X', unit: 'raw', dp: 0, min: 0, max: 65535, desc: 'Differs KAT vs NoKAT' },
      { addr: 0x6a2e, title: 'Lambda Adapt Thresh #2 (0x6A2E)', cat: 'Lambda & EVAP', bits: 16, lsb: true, eq: 'X', unit: 'raw', dp: 0, min: 0, max: 65535, desc: 'Differs KAT vs NoKAT' },
      { addr: 0x6a30, title: 'Lambda Adapt Thresh #3 (0x6A30)', cat: 'Lambda & EVAP', bits: 16, lsb: true, eq: 'X', unit: 'raw', dp: 0, min: 0, max: 65535, desc: '2500/2000 KAT, 0 NoKAT' },
      { addr: 0x6ac1, title: 'STFT D4 Threshold (EAC1)', cat: 'Lambda & EVAP', bits: 8, eq: 'X', unit: 'raw', dp: 0, min: 0, max: 255, desc: 'KB44 stock scalar: 134', trust: 'VERIFIED_NATIVE_ROLE' },
      { addr: 0x6acd, title: 'Lambda CL Load Limit #1 (0x6ACD)', cat: 'Lambda & EVAP', bits: 8, eq: 'X/20', unit: 'ms', dp: 2, min: 0, max: 12.75, desc: 'Stock 32 = 1.60 ms' },
      { addr: 0x6ad0, title: 'Lambda CL Min RPM (0x6AD0)', cat: 'Lambda & EVAP', bits: 8, eq: 'X*40', unit: 'rpm', dp: 0, min: 0, max: 10200, desc: 'Stock 22 = 880 rpm' },
      { addr: 0x6ad1, title: 'Lambda CL Max RPM (0x6AD1)', cat: 'Lambda & EVAP', bits: 8, eq: 'X*40', unit: 'rpm', dp: 0, min: 0, max: 10200, desc: 'Stock 200 = 8000 rpm' },
      { addr: 0x6ad2, title: 'LTFT D4 Lower Gate (EAD2)', cat: 'Lambda & EVAP', bits: 8, eq: 'X*0.75-48', unit: '°C?', dp: 2, min: -48, max: 143.25, desc: 'KB44 stock scalar: RAW 168', trust: 'VERIFIED_NATIVE_ROLE' },
      { addr: 0x6ad8, title: 'Idle F838 Bypass Value (EAD8)', cat: 'Idle & IAC', bits: 8, eq: 'X', unit: 'raw', dp: 0, min: 0, max: 255, desc: 'KB44 verified: substituted into 46D0 when B6.1 bypass', trust: 'VERIFIED_NATIVE_ROLE' },
      { addr: 0x6bb4, title: 'MAF 457C Upper Thresh (EBB4)', cat: 'MAF & TPS', bits: 16, lsb: true, eq: 'X', unit: 'raw', dp: 0, min: 0, max: 65535, desc: 'KB44 stock scalar: 3000', trust: 'VERIFIED_NATIVE_ROLE' },
      { addr: 0x6bb6, title: 'MAF 457C Lower Thresh (EBB6)', cat: 'MAF & TPS', bits: 16, lsb: true, eq: 'X', unit: 'raw', dp: 0, min: 0, max: 65535, desc: 'KB44 stock scalar: 20', trust: 'VERIFIED_NATIVE_ROLE' },
      { addr: 0x6af8, title: 'Option Flags 1 (0x6AF8: KAT)', cat: 'Lambda & EVAP', bits: 8, eq: 'X', unit: 'hex', dp: 0, min: 0, max: 255, hex: true, desc: 'Bit 2 (0x04): 1=KAT/O2 CL (0x7C), 0=NoKAT (0x78)' },
      { addr: 0x6af9, title: 'Option Flags 2 (0x6AF9: NoKAT)', cat: 'Lambda & EVAP', bits: 8, eq: 'X', unit: 'hex', dp: 0, min: 0, max: 255, hex: true, desc: '0x02 KAT, 0x22 NoKAT' },
      { addr: 0x6afa, title: 'Option Flags 3 (0x6AFA: AT/MT)', cat: 'Scalars (RW68)', bits: 8, eq: 'X', unit: 'hex', dp: 0, min: 0, max: 255, hex: true, desc: 'Bit 4 (0x10): 0=Manual (0xA8), 1=Auto (0xB8)' },
      { addr: 0x6a02, title: 'Constant 0x6A02', cat: 'Scalars (RW68)', bits: 16, lsb: true, eq: 'X', unit: 'raw', dp: 0, min: 0, max: 65535, desc: 'Stock 180 (B25) / 160 (B20)' },
      { addr: 0x6a04, title: 'Constant 0x6A04', cat: 'Scalars (RW68)', bits: 16, lsb: true, eq: 'X', unit: 'raw', dp: 0, min: 0, max: 65535, desc: 'Stock 100' },
      { addr: 0x6a06, title: 'Constant 0x6A06', cat: 'Scalars (RW68)', bits: 16, lsb: true, eq: 'X', unit: 'raw', dp: 0, min: 0, max: 65535, desc: 'Stock 33' },
      { addr: 0x6a08, title: 'Constant 0x6A08', cat: 'Scalars (RW68)', bits: 16, lsb: true, eq: 'X', unit: 'raw', dp: 0, min: 0, max: 65535, desc: 'Stock 9340' },
      { addr: 0x7e88, title: 'CO Idle Trim Byte (0x7E88)', cat: 'Scalars (RW68)', bits: 8, eq: 'X-128', unit: 'CO', dp: 0, min: -128, max: 127, desc: '0x80 = 0 (neutral)' },
    ];

    for (const s of scalars) {
      out.push({
        id: `sc_${s.addr.toString(16)}`,
        index: idx++,
        title: s.title,
        category: s.cat,
        description: s.desc,
        source: 'RW68',
        trust: s.trust ?? 'XDF_CONVENTION',
        dataAddr: s.addr,
        rows: 1,
        cols: 1,
        bits: s.bits,
        signed: !!s.signed,
        lsbFirst: !!s.lsb,
        eq: s.eq,
        unit: s.unit,
        decimals: s.dp,
        min: s.min,
        max: s.max,
        outputType: s.hex ? 'hex' : 'dec',
        xAxis: makeSimpleAxis(1, 'val'),
        yAxis: makeSimpleAxis(1, 'val'),
      });
    }

    // DTC Tables
    out.push({
      id: 'dtc_cel_flags',
      index: idx++,
      title: 'CEL Enable / Fault Index (38×2)',
      category: 'DTC & CEL',
      description: '38 fault slots × 2 bytes @ 0x6B00',
      source: 'DTC',
      trust: 'XDF_CONVENTION',
      dataAddr: 0x6b00,
      rows: 38,
      cols: 2,
      bits: 8,
      signed: false,
      lsbFirst: false,
      eq: 'X',
      unit: 'hex',
      decimals: 0,
      min: 0,
      max: 255,
      outputType: 'hex',
      xAxis: makeSimpleAxis(2, 'byte'),
      yAxis: makeSimpleAxis(38, 'slot'),
    });
    out.push({
      id: 'dtc_blink_codes',
      index: idx++,
      title: 'DTC Blink Codes BCD (38×1)',
      category: 'DTC & CEL',
      description: '38 × 16-bit LE BMW blink codes @ 0x6B50',
      source: 'DTC',
      trust: 'XDF_CONVENTION',
      dataAddr: 0x6b50,
      rows: 38,
      cols: 1,
      bits: 16,
      signed: false,
      lsbFirst: true,
      eq: 'X',
      unit: 'BCD',
      decimals: 0,
      min: 0,
      max: 65535,
      outputType: 'hex',
      xAxis: makeSimpleAxis(1, 'val'),
      yAxis: makeSimpleAxis(38, 'slot'),
    });

    // ECU ID & Checksum
    out.push({
      id: 'id_cal_cs',
      index: idx++,
      title: 'Calibration Checksum (BE)',
      category: 'ECU ID & CS',
      description: `16-bit big-endian sum stored @ 0x${calCsStore.toString(16).toUpperCase()}`,
      source: 'ID',
      trust: 'VERIFIED_NATIVE_ROLE',
      dataAddr: calCsStore,
      rows: 1,
      cols: 1,
      bits: 16,
      signed: false,
      lsbFirst: false,
      eq: 'X',
      unit: 'hex',
      decimals: 0,
      min: 0,
      max: 65535,
      outputType: 'hex',
      xAxis: makeSimpleAxis(1, 'val'),
      yAxis: makeSimpleAxis(1, 'val'),
    });
    out.push({
      id: 'id_code_cs',
      index: idx++,
      title: 'Code EPROM Checksum (LE)',
      category: 'ECU ID & CS',
      description: '16-bit LE sum of 0x0000..0x69FF stored @ 0x7FFC',
      source: 'ID',
      trust: 'VERIFIED_NATIVE_ROLE',
      dataAddr: 0x7ffc,
      rows: 1,
      cols: 1,
      bits: 16,
      signed: false,
      lsbFirst: true,
      eq: 'X',
      unit: 'hex',
      decimals: 0,
      min: 0,
      max: 65535,
      outputType: 'hex',
      xAxis: makeSimpleAxis(1, 'val'),
      yAxis: makeSimpleAxis(1, 'val'),
    });
  }

  return out;
}

export function computeChecksums(d: Uint8Array, variant: EcuInfo['variant']): ChecksumInfo[] {
  const list: ChecksumInfo[] = [];
  if (d.length < 0x8000) return list;

  // 1. Mask ROM CS @ 0x7FFA (LE)
  const maskStored = readRawValue(d, 0x7ffa, 16, false, true);
  list.push({
    name: 'MASK',
    label: 'Mask ROM (0x2080..0x3FFF)',
    rangeStart: 0x2080,
    rangeEnd: 0x3fff,
    storeAddr: 0x7ffa,
    endian: 'LE',
    stored: maskStored,
    calculated: 0x5089,
    valid: maskStored === 0x5089,
    writable: false,
    note: 'External EPROM cannot compute 0x2080..0x3FFF; verified stock 405 value is 0x5089.',
  });

  // 2. Code EPROM CS @ 0x7FFC (LE)
  const codeStored = readRawValue(d, 0x7ffc, 16, false, true);
  const codeCalc = calcSum16(d, 0x0000, 0x69ff);
  list.push({
    name: 'CODE',
    label: 'EPROM Code (0x0000..0x69FF)',
    rangeStart: 0x0000,
    rangeEnd: 0x69ff,
    storeAddr: 0x7ffc,
    endian: 'LE',
    stored: codeStored,
    calculated: codeCalc,
    valid: codeStored === codeCalc,
    writable: true,
    note: 'Checked by B63E @ 0x35C1..0x366E (error #0080 if mismatch).',
  });

  // 3. Calibration CS from vector 0x7DD6 / 0x7DDE (BE)
  let calStart = 0x6a00;
  let calStore = variant === '7951' ? 0x799c : 0x7980;
  const vStart = (d[0x7dd6] << 8) | d[0x7dd7];
  const vEnd = (d[0x7dde] << 8) | d[0x7ddf];
  if (vStart >= 0x8000 && vEnd > vStart && vEnd - 0x8000 <= d.length - 1) {
    calStart = vStart - 0x8000;
    calStore = vEnd - 0x8000 - 2;
  }
  const calStored = readRawValue(d, calStore, 16, false, false);
  const calCalc = calcSum16(d, calStart, calStore - 1);
  list.push({
    name: 'CAL',
    label: `Calibration (0x${calStart.toString(16).toUpperCase()}..0x${(calStore - 1).toString(16).toUpperCase()})`,
    rangeStart: calStart,
    rangeEnd: calStore - 1,
    storeAddr: calStore,
    endian: 'BE',
    stored: calStored,
    calculated: calCalc,
    valid: calStored === calCalc,
    writable: true,
    note: 'Checked by B63E @ 0x35F5..0x3679 (error #EA00 if mismatch). Big-Endian.',
  });

  return list;
}

export function fixChecksums(d: Uint8Array, variant: EcuInfo['variant']): Uint8Array {
  const out = new Uint8Array(d);
  const css = computeChecksums(out, variant);
  for (const cs of css) {
    if (!cs.writable) continue;
    writeRawValue(out, cs.storeAddr, cs.calculated, 16, false, cs.endian === 'LE');
  }
  return out;
}

export function parseDtcSlots(d: Uint8Array): DtcSlot[] {
  const slots: DtcSlot[] = [];
  if (d.length < 0x6ba0) return slots;
  for (let i = 0; i < 38; i++) {
    const addrFlag = 0x6b00 + i * 2;
    const addrCode = 0x6b50 + i * 2;
    const b0 = d[addrFlag];
    const b1 = d[addrFlag + 1];
    const code = readRawValue(d, addrCode, 16, false, true);
    const codeHex = code.toString(16).toUpperCase().padStart(4, '0');
    slots.push({
      slot: i,
      addrFlag,
      addrCode,
      b0,
      b1,
      celEnabled: (b1 & 0x10) !== 0,
      codeHex,
      meaning: DTC_MEANINGS[codeHex] ?? 'Manufacturer fault slot',
    });
  }
  return slots;
}

export function parseBinary(
  fullBytes: Uint8Array,
  fileName: string,
  filePath?: string,
): { ecu: EcuInfo; maps: MapDef[]; dtc: DtcSlot[]; workBytes: Uint8Array; is64kMirrored: boolean } {
  let is64kMirrored = false;
  let workBytes = new Uint8Array(fullBytes);
  if(fullBytes.length!==32768 && fullBytes.length!==65536) throw Error('Размер образа');
  if (fullBytes.length === 65536) {
    if (!fullBytes.subarray(0,32768).every((b,i)=>b===fullBytes[i+32768])) throw Error('Разные банки 64 КБ');
    is64kMirrored = true;
    workBytes = new Uint8Array(fullBytes.subarray(0, 32768));
  }
  const sha256 = crypto.createHash('sha256').update(workBytes).digest('hex');
  const hwHit = findHw(workBytes);
  const hw = hwHit?.hw ?? 'UNKNOWN';
  let sw = '';
  let base = '';
  if (hwHit && hwHit.pos + 27 <= workBytes.length) {
    const swRaw = Buffer.from(workBytes.subarray(hwHit.pos + 10, hwHit.pos + 20)).toString('latin1').split('').reverse().join('');
    const baseRaw = Buffer.from(workBytes.subarray(hwHit.pos + 20, hwHit.pos + 27)).toString('latin1').split('').reverse().join('');
    if (/^1[27]\d{8}$/.test(swRaw)) sw = swRaw;
    if (/^\d{7}$/.test(baseRaw)) base = baseRaw;
  }

  const { ptrAddr, variant } = detectPtrTable(workBytes, sw);
  const checksums = computeChecksums(workBytes, variant);
  const calCs = checksums.find((c) => c.name === 'CAL')?.storeAddr ?? (variant === '7951' ? 0x799c : 0x7980);

  const ptrMaps = ptrAddr !== null ? decodePtrMaps(workBytes, ptrAddr, variant) : [];
  const staticMaps = buildStaticMaps(workBytes, variant, calCs);
  const maps = [...ptrMaps, ...staticMaps];
  const dtc = parseDtcSlots(workBytes);

  const vinRaw = workBytes.length >= 0x7ec7 ? decodeVin(workBytes.subarray(0x7eba, 0x7ec7)) : '';
  const vin = vinRaw.startsWith('W') && !vinRaw.includes('-') ? vinRaw : '';
  const coRaw = workBytes.length > 0x7e88 ? workBytes[0x7e88] : null;
  const optF8 = workBytes.length > 0x6af8 ? workBytes[0x6af8] : 0;
  const optFA = workBytes.length > 0x6afa ? workBytes[0x6afa] : 0;
  const revRaw = workBytes.length > 0x6a1a ? readRawValue(workBytes, 0x6a18, 16, false, true) : 0;
  const kTi = workBytes.length > 0x6a18 ? readRawValue(workBytes, 0x6a16, 16, false, true) : 0;

  const ecu: EcuInfo = {
    fileName,
    filePath,
    fileSize: fullBytes.length,
    is64kMirrored,
    sha256,
    hw,
    family: hw.startsWith('02612004') ? 'Bosch Motronic M3.1 (Intel 839XBH)' : 'Unknown',
    sw,
    base,
    zb: readU24BE(workBytes, 0x7ed5),
    typ: readU24BE(workBytes, 0x7ed1),
    vin,
    coRaw,
    coOffset: coRaw !== null ? coRaw - 0x80 : null,
    variant,
    ptrTableAddr: ptrAddr,
    mapCount: ptrMaps.length,
    katEnabled: (optF8 & 0x04) !== 0,
    isAutoTrans: (optFA & 0x10) !== 0,
    revLimiterRpm: Math.round(revRaw / 4),
    kTi,
    checksums,
  };

  return { ecu, maps, dtc, workBytes, is64kMirrored };
}

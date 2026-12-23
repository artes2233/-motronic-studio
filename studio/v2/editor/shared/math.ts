export function evalEq(eq: string, x: number): number {
  const e = (eq || 'X').trim();
  if (e === 'X' || e === 'x' || e === '') return x;
  if (e === 'X-128') return x - 128;
  if (e === 'X*0.75-22.5') return x * 0.75 - 22.5;
  if (e === 'X*0.75-48') return x * 0.75 - 48;
  if (e === 'X*0.75') return x * 0.75;
  if (e === 'X*40') return x * 40;
  if (e === 'X*10') return x * 10;
  if (e === 'X/20') return x / 20;
  if (e === 'X/4') return x / 4;
  if (e === 'X/64') return x / 64;
  if (e === 'X*0.068') return x * 0.068;
  if (e === 'X*0.5625') return x * 0.5625;
  if (e === 'X*5/255') return (x * 5) / 255;
  if (e === 'X*0.715') return x * 0.715;
  return x;
}

export function invertEq(eq: string, y: number): number {
  const e = (eq || 'X').trim();
  if (e === 'X' || e === 'x' || e === '') return y;
  if (e === 'X-128') return y + 128;
  if (e === 'X*0.75-22.5') return (y + 22.5) / 0.75;
  if (e === 'X*0.75-48') return (y + 48) / 0.75;
  if (e === 'X*0.75') return y / 0.75;
  if (e === 'X*40') return y / 40;
  if (e === 'X*10') return y / 10;
  if (e === 'X/20') return y * 20;
  if (e === 'X/4') return y * 4;
  if (e === 'X/64') return y * 64;
  if (e === 'X*0.068') return y / 0.068;
  if (e === 'X*0.5625') return y / 0.5625;
  if (e === 'X*0.715') return y / 0.715;
  // Linear numeric fallback: f(x) = a*x + b
  const f0 = evalEq(e, 0);
  const f1 = evalEq(e, 1);
  const slope = f1 - f0;
  if (Math.abs(slope) > 1e-9) return (y - f0) / slope;
  return y;
}

export function decodeBase64(b64: string): Uint8Array {
  const bin = atob(b64);
  const out = new Uint8Array(bin.length);
  for (let i = 0; i < bin.length; i++) out[i] = bin.charCodeAt(i);
  return out;
}

export function encodeBase64(bytes: Uint8Array): string {
  let s = '';
  const chunk = 0x8000;
  for (let i = 0; i < bytes.length; i += chunk) {
    s += String.fromCharCode(...bytes.subarray(i, i + chunk));
  }
  return btoa(s);
}

export function readRawValue(
  buf: Uint8Array,
  addr: number,
  bits: 8 | 16,
  signed: boolean,
  lsbFirst: boolean,
): number {
  if (bits === 8) {
    if (addr < 0 || addr >= buf.length) return 0;
    const v = buf[addr];
    return signed && v >= 0x80 ? v - 0x100 : v;
  }
  if (addr < 0 || addr + 1 >= buf.length) return 0;
  const v = lsbFirst
    ? buf[addr] | (buf[addr + 1] << 8)
    : (buf[addr] << 8) | buf[addr + 1];
  return signed && v >= 0x8000 ? v - 0x10000 : v;
}

export function writeRawValue(
  buf: Uint8Array,
  addr: number,
  val: number,
  bits: 8 | 16,
  signed: boolean,
  lsbFirst: boolean,
): void {
  if (bits === 8) {
    if (addr < 0 || addr >= buf.length) return;
    const r = Math.round(val);
    buf[addr] = signed
      ? Math.max(-128, Math.min(127, r)) & 0xff
      : Math.max(0, Math.min(255, r)) & 0xff;
    return;
  }
  if (addr < 0 || addr + 1 >= buf.length) return;
  const r = Math.round(val);
  const clamped = signed
    ? Math.max(-32768, Math.min(32767, r)) & 0xffff
    : Math.max(0, Math.min(65535, r)) & 0xffff;
  if (lsbFirst) {
    buf[addr] = clamped & 0xff;
    buf[addr + 1] = (clamped >> 8) & 0xff;
  } else {
    buf[addr] = (clamped >> 8) & 0xff;
    buf[addr + 1] = clamped & 0xff;
  }
}

export function calcSum16(buf: Uint8Array, start: number, endInclusive: number): number {
  let sum = 0;
  const hi = Math.min(buf.length - 1, endInclusive);
  for (let i = Math.max(0, start); i <= hi; i++) sum += buf[i];
  return sum & 0xffff;
}

export function crc16Ccitt(bytes: Uint8Array): number {
  let crc = 0xffff;
  for (let i = 0; i < bytes.length; i++) {
    crc ^= bytes[i] << 8;
    for (let b = 0; b < 8; b++) {
      crc = (crc & 0x8000 ? (crc << 1) ^ 0x1021 : crc << 1) & 0xffff;
    }
  }
  return crc;
}

export function fmtHex(v: number, width = 4): string {
  return '0x' + (v >>> 0).toString(16).toUpperCase().padStart(width, '0');
}

export function fmtVal(v: number, decimals = 1): string {
  if (!Number.isFinite(v)) return '—';
  return decimals === 0 ? Math.round(v).toString() : v.toFixed(decimals);
}

/** Exact Bosch Motronic 3.1 `36A6` mask ROM axis decoder: 256 - suffix_sum */
export function decodeAxis36A6(deltas: number[]): number[] {
  let acc = 0;
  const out: number[] = [];
  for (let i = deltas.length - 1; i >= 0; i--) {
    acc += deltas[i];
    out.push(Math.max(0, Math.min(255, 256 - acc)));
  }
  return out.reverse();
}

export function interp2D(
  xAxis: number[],
  yAxis: number[],
  grid: number[][],
  x: number,
  y: number,
): number {
  if (!grid.length || !grid[0]?.length) return 0;
  const findSpan = (axis: number[], v: number): [number, number, number] => {
    if (axis.length <= 1 || v <= axis[0]) return [0, 0, 0];
    const last = axis.length - 1;
    if (v >= axis[last]) return [last, last, 0];
    for (let i = 0; i < last; i++) {
      if (v >= axis[i] && v <= axis[i + 1]) {
        const span = axis[i + 1] - axis[i];
        return [i, i + 1, span === 0 ? 0 : (v - axis[i]) / span];
      }
    }
    return [0, 0, 0];
  };
  const [y0, y1, ty] = findSpan(yAxis, y);
  const [x0, x1, tx] = findSpan(xAxis, x);
  const q00 = grid[y0]?.[x0] ?? 0;
  const q01 = grid[y0]?.[x1] ?? q00;
  const q10 = grid[y1]?.[x0] ?? q00;
  const q11 = grid[y1]?.[x1] ?? q01;
  const top = q00 + (q01 - q00) * tx;
  const bot = q10 + (q11 - q10) * tx;
  return top + (bot - top) * ty;
}

export function heatColor(t: number, palette: 'turbo' | 'ocean' | 'heat' = 'turbo'): string {
  const c = Math.max(0, Math.min(1, Number.isFinite(t) ? t : 0));
  if (palette === 'ocean') {
    const r = Math.round(12 + c * 60);
    const g = Math.round(35 + c * 185);
    const b = Math.round(70 + c * 175);
    return `rgb(${r},${g},${b})`;
  }
  if (palette === 'heat') {
    const r = Math.round(35 + c * 220);
    const g = Math.round(25 + Math.sin(c * Math.PI) * 165);
    const b = Math.round(55 + (1 - c) * 130);
    return `rgb(${r},${g},${b})`;
  }
  // Smooth automotive motorsport turbo-like palette
  const r = Math.round(255 * Math.min(1, Math.max(0, 1.5 - Math.abs(4 * c - 3))));
  const g = Math.round(255 * Math.min(1, Math.max(0, 1.5 - Math.abs(4 * c - 2))));
  const b = Math.round(255 * Math.min(1, Math.max(0, 1.5 - Math.abs(4 * c - 1))));
  return `rgb(${Math.round(r * 0.85)},${Math.round(g * 0.85)},${Math.round(b * 0.85)})`;
}

// Light and dark ramps share hue stops so the 3D surface and table agree.
export type MapPalette='spectrum'|'blue'|'mono'
export function mapPaint(t:number,palette:MapPalette,light:boolean,surface=false){
 const stops=palette==='spectrum'?[[45,107,225],[32,186,228],[24,187,129],[245,196,42],[239,102,47],[206,44,61]]:
  palette==='blue'?[[117,184,242],[63,142,235],[0,60,180]]:[[233,239,244],[105,121,142]]
 const k=Math.max(0,Math.min(1,t))*(stops.length-1),a=Math.min(stops.length-2,Math.floor(k))
 const weight=surface?.91:light?.28+.26*t:.29+.13*t
 return 'rgb('+stops[a].map((v,i)=>Math.round((v+(stops[a+1][i]-v)*(k-a))*weight+(light?255:[11,19,31][i])*(1-weight))).join(',')+')'
}

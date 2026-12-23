export type TrustLevel =
  | 'VERIFIED_NATIVE_ROLE'
  | 'VERIFIED_GEOMETRY'
  | 'DIAG_SCALE'
  | 'XDF_CONVENTION'
  | 'RAW_ONLY';

export type TransportMode = 'SIMULATOR' | 'REPLAY' | 'KLINE_KW71_RO' | 'OSTRICH2' | 'RP2350';

export type DataSourceTag = 'SIMULATOR' | 'ARCHIVE_REPLAY' | 'REAL_ECU_RO' | 'EMULATOR_RW';

export type MapCategory =
  | 'Fuel'
  | 'Ignition'
  | 'Idle & IAC'
  | 'Accel & Decel'
  | 'MAF & TPS'
  | 'Lambda & EVAP'
  | 'Scalars (RW68)'
  | 'DTC & CEL'
  | 'ECU ID & CS'
  | 'Other (RAW)';

export interface AxisInfo {
  varId: number | null;
  varName: string;
  count: number;
  raw: number[];
  phys: number[];
  eq: string;
  unit: string;
  headerAddr?: number;
  deltas?: number[];
}

export interface MapDef {
  id: string;
  index: number;
  title: string;
  category: MapCategory;
  description: string;
  source: 'ECU_PTR' | 'RW6C' | 'RW68' | 'DTC' | 'ID' | 'XDF';
  trust: TrustLevel;
  kb44Note?: string;
  headerAddr?: number;
  ptrSlot?: number;
  dataAddr: number;
  rows: number;
  cols: number;
  bits: 8 | 16;
  signed: boolean;
  lsbFirst: boolean;
  eq: string;
  unit: string;
  decimals: number;
  min: number;
  max: number;
  outputType: 'dec' | 'hex';
  xAxis: AxisInfo;
  yAxis: AxisInfo;
}

export interface ChecksumInfo {
  name: 'MASK' | 'CODE' | 'CAL';
  label: string;
  rangeStart: number;
  rangeEnd: number;
  storeAddr: number;
  endian: 'LE' | 'BE';
  stored: number;
  calculated: number;
  valid: boolean;
  writable: boolean;
  note: string;
}

export interface EcuInfo {
  fileName: string;
  filePath?: string;
  fileSize: number;
  is64kMirrored: boolean;
  sha256: string;
  hw: string;
  family: string;
  sw: string;
  base: string;
  zb: string;
  typ: string;
  vin: string;
  coRaw: number | null;
  coOffset: number | null;
  variant: '6548' | '7951' | '403' | '402' | 'UNKNOWN';
  ptrTableAddr: number | null;
  mapCount: number;
  katEnabled: boolean;
  isAutoTrans: boolean;
  revLimiterRpm: number;
  kTi: number;
  checksums: ChecksumInfo[];
}

export interface DtcSlot {
  slot: number;
  addrFlag: number;
  addrCode: number;
  b0: number;
  b1: number;
  celEnabled: boolean;
  codeHex: string;
  meaning: string;
}

export interface SnapshotInfo {
  id: string;
  label: string;
  createdAt: string;
  changedBytes: number;
  sha256: string;
}

export interface TelemetryChannelValue {
  value: number | null;
  raw: number | null;
  unit: string;
  updatedAt: number;
  ageMs: number;
  stale: boolean;
  quality: 'LIVE' | 'ARCHIVE' | 'SIM' | 'STALE' | 'UNAVAILABLE';
}

export interface TelemetrySample {
  seq: number;
  ts: number; // ms since session start
  wallTs: number; // epoch ms
  runId: string;
  source: DataSourceTag;
  mode: TransportMode;
  rpm: number;
  loadMs: number;
  afr: number;
  lambda: number;
  targetLambda: number;
  ignDeg: number;
  tiMs: number;
  ectC: number;
  iatC: number;
  tpsPct: number;
  mafRaw: number;
  battV: number;
  speedKmh: number;
  flags: {
    wot: boolean;
    idle: boolean;
    dfco: boolean;
    warmup: boolean;
    closedLoop: boolean;
    revCut: boolean;
  };
  channels: Record<string, TelemetryChannelValue>;
}

export interface ProtocolLogEntry {
  id: number;
  ts: number;
  dir: 'TX' | 'RX' | 'SYS' | 'WARN';
  transport: TransportMode;
  hex: string;
  summary: string;
  crcOk?: boolean;
}

export interface SerialPortInfo {
  path: string;
  friendlyName: string;
}

export interface WorkspaceState {
  ecu: EcuInfo;
  maps: MapDef[];
  dtc: DtcSlot[];
  dataHex?: string;
  dataBase64: string;
  compareBase64: string | null;
  compareName: string | null;
  snapshots: SnapshotInfo[];
}

export interface AutoTuneLimits {
  minSamples: number;
  maxStepPct: number;
  maxTotalPct: number;
  minEctC: number;
  minLambda: number;
  maxLambda: number;
  excludeDfco: boolean;
  excludeWarmup: boolean;
}

export interface TargetLambdaPoint {
  loadMs: number;
  lambda: number;
}

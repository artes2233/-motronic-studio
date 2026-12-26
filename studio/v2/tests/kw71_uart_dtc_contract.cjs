// Verifies that the verified pure UART KW71 worker output format
// (worker_12mhz_kw71_uart, stock 7951.bin + mask.bin, 0 RAM reads, 0 PC jumps)
// maps cleanly into studio-v2-engine-dtc/v1 and passes engineFaultWindow.ts
// with all window, epoch, run, and negative checks intact.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const ts = require('../editor/node_modules/typescript')

const load = (name, deps = {}) => {
  const src = fs.readFileSync(path.join(__dirname, '../editor/src', name + '.ts'), 'utf8')
  const exports = {}
  new Function('exports', 'require', ts.transpileModule(src, {
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2022 }
  }).outputText)(exports, key => {
    if (!(key in deps)) throw Error(key)
    return deps[key]
  })
  return exports
}

const { engineFaultWindow: evalWindow } = load('engineFaultWindow', { './mapUnits': load('mapUnits') })

function parseKw71FsLine(runId, epoch, slot, line) {
  if (!line || !line.startsWith('KW71_FS ')) return null
  const kv = Object.create(null)
  for (const tok of line.trim().split(/\s+/).slice(1)) {
    const eq = tok.indexOf('=')
    if (eq > 0 && eq < tok.length - 1) kv[tok.slice(0, eq)] = tok.slice(eq + 1)
  }
  if (!kv.status || kv.status === 'UNAVAILABLE') return null
  const reqTick = Number(kv.t_req), repTick = Number(kv.t_rep)
  if (!Number.isSafeInteger(reqTick) || !Number.isSafeInteger(repTick) || reqTick < 0 || repTick <= reqTick) return null
  const rawHex = kv.raw || '', payHex = kv.payload || ''
  if (rawHex.length < 8 || rawHex.length % 2 !== 0) return null
  const rawBytes = Buffer.from(rawHex, 'hex')
  if (rawBytes[2] !== 0xFC || rawBytes[rawBytes.length - 1] !== 0x03) return null
  if (kv.status === 'VERIFIED_EMPTY') {
    return {
      schema: 'studio-v2-engine-dtc/v1', kind: 'DME31_VM', source: 'B25_ENGINE_DME31',
      run: runId, status: 'READY', epoch, sameEngineReadDtc: true,
      dtc: { complete: true, run: runId, epoch, readId: `${runId}:${epoch}`, slot, clockHz: 12000000,
             requestTick: reqTick, responseTick: repTick, status: 'VERIFIED_EMPTY', records: [] }
    }
  }
  if (kv.status !== 'READ' || payHex.length !== 10) return null
  const p = Buffer.from(payHex, 'hex')
  if (p[0] === 0) return null
  const formatted = [...p].map(b => b.toString(16).toUpperCase().padStart(2, '0')).join(' ')
  return {
    schema: 'studio-v2-engine-dtc/v1', kind: 'DME31_VM', source: 'B25_ENGINE_DME31',
    run: runId, status: 'READY', epoch, sameEngineReadDtc: true,
    dtc: { complete: true, run: runId, epoch, readId: `${runId}:${epoch}`, slot, clockHz: 12000000,
           requestTick: reqTick, responseTick: repTick, status: 'READ', records: [{ code: p[0], raw: formatted }] }
  }
}

const run = 'c'.repeat(32)
// Exact verified line from worker_12mhz_kw71_uart --selftest live run:
const liveLine = 'KW71_FS t_req=36836612 t_rep=38033956 seq=0x0d frame_len=9 raw=080dfc1a2400000103 payload=1a24000001 status=READ'
const slot = Math.floor(38033956 / 480000) // 79
const nativeTick = (slot + 1) * 480000      // 38400000

const diag = parseKw71FsLine(run, 1, slot, liveLine)
assert.ok(diag)
const view = {
  source: 'B25_VM', run, done: false,
  frame: { slot, nativeTick, ram: [41, 0, 0, 0, 0, 0, 0, 0], ect: 20, air: 20, diagnosticEpoch: 1 },
  diagnostics: diag
}
const res = evalWindow(view, true, false)
assert.equal(res.status, 'READ')
assert.equal(res.source, 'B25_ENGINE_DME31')
assert.deepEqual(res.records, ['1A 24 00 00 01'])

// Negative checks: UNAVAILABLE line, wrong frame cmd, stale slot, bad code=0
assert.equal(parseKw71FsLine(run, 1, slot, 'KW71_FS t_req=12000192 t_rep=12000192 status=UNAVAILABLE reason=NOT_IDENTIFIED'), null)
assert.equal(parseKw71FsLine(run, 1, slot, 'KW71_FS t_req=10 t_rep=20 seq=0x0d frame_len=9 raw=080d091a2400000103 payload=1a24000001 status=READ'), null)
assert.equal(parseKw71FsLine(run, 1, slot, 'KW71_FS t_req=10 t_rep=20 seq=0x0d frame_len=9 raw=080dfc002400000103 payload=0024000001 status=READ'), null)

const emptyDiag = parseKw71FsLine(run, 2, slot, 'KW71_FS t_req=38000000 t_rep=38033956 seq=0x0f frame_len=5 raw=040ffc0003 payload=00 status=VERIFIED_EMPTY')
assert.ok(emptyDiag)
const emptyRes = evalWindow({ ...view, frame: { ...view.frame, diagnosticEpoch: 2 }, diagnostics: emptyDiag }, true, false)
assert.equal(emptyRes.status, 'VERIFIED_EMPTY')
assert.deepEqual(emptyRes.records, [])

// Stale window (slot - 1) must become UNAVAILABLE
const staleRes = evalWindow({ ...view, frame: { ...view.frame, slot: slot + 1, nativeTick: (slot + 2) * 480000 } }, true, false)
assert.equal(staleRes.status, 'UNAVAILABLE')

console.log('PASS_KW71_UART_DTC_CONTRACT READ(1A 24 00 00 01) + VERIFIED_EMPTY + UNAVAILABLE/STALE/BAD_FRAME')

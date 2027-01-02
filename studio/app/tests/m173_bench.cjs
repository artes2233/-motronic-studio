'use strict'
// Contract and optional live streaming bench test for Motronic 1.7.3 (0 261 203 660 / 661, 64 KiB ROM).
// Usage:
//   node studio/app/tests/m173_bench.cjs
//   BENCH660=<path_to_64KB_rom.bin> node studio/app/tests/m173_bench.cjs <path_to_worker.bin>
const fs = require('node:fs'), assert = require('node:assert/strict'), cp = require('node:child_process')

const layout = require('../../../docs/blocks/maps_m17.json').layouts.find(x => x.id === 'm17_660')
assert(layout, 'm17_660 layout missing in docs/blocks/maps_m17.json')
assert.equal(layout.items.length, 218, 'expected 218 m17_660 calibration entries')
const minAddr = Math.min(...layout.items.map(i => i.at))
const maxEnd = Math.max(...layout.items.map(i => i.at + i.rows * i.cols))
assert(minAddr >= 0x42A0 && maxEnd <= 0x6560, `m17_660 range 0x${minAddr.toString(16)}..0x${maxEnd.toString(16)} outside 0x42A0..0x6560`)
const afm = layout.items.find(i => i.t === 'Air Flow Meter - Factors')
const dead = layout.items.find(i => i.t === 'Fuel - Injector Dead Time')
assert.equal(afm?.at, 0x4700, 'AFM factors address mismatch')
assert.equal(dead?.at, 0x4ABE, 'Injector dead time address mismatch')
console.log(`PASS m17_660 contract: 218 items, 0x${minAddr.toString(16)}..0x${maxEnd.toString(16)}, AFM 0x4700, Dead 0x4ABE`)

const worker = process.argv[2]
const files = (process.env.BENCH660 || process.env.M173_FILE || '').split(';').filter(Boolean)
if (!worker || !files.length) {
  console.log('SKIP live --m173-bench run (pass <worker.bin> and BENCH660=<64KB .bin>)')
  process.exit(0)
}

for (const file of files) {
  const rom = fs.readFileSync(file)
  assert.equal(rom.length, 65536, `${file}: expected 64 KiB ROM`)
  const script = [
    'SLOT 10',
    'READ_CAL 42a0 16',
    'READ_CAL 1000 4',
    'PEEK 3b 4',
    'ROM_READS',
    'BYE'
  ].join('\n') + '\n'
  const r = cp.spawnSync(worker, ['--m173-bench', file], { input: script, encoding: 'utf8', timeout: 15000 })
  assert.equal(r.status, 0, r.stderr)
  const lines = r.stdout.trim().split(/\r?\n/)
  const frame = lines.find(l => l.startsWith('FRAME '))
  assert(frame, 'missing FRAME output')
  assert(/pulses=\d+ sparks=\d+/.test(frame), 'missing pulses/sparks fields in FRAME: ' + frame)
  assert(lines.some(l => l.startsWith('CAL ') && l.length === 4 + 32), 'READ_CAL 42a0 16 failed')
  assert(lines.some(l => l === 'ERR read_range'), 'out-of-range READ_CAL guard failed')
  assert(lines.some(l => l.startsWith('RAM ')), 'PEEK failed')
  assert(lines.some(l => l.startsWith('ROM_READS')), 'ROM_READS failed')
  assert.equal(lines.at(-1), 'BYE', 'missing BYE terminator')
  console.log('PASS live --m173-bench:', file, frame.match(/idx=\S+|pulses=\S+|sparks=\S+|resets=\S+/g).join(' '))
}

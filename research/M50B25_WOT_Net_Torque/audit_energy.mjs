import assert from 'node:assert/strict';
import { registerHooks } from 'node:module';

// The checked-in plant uses an extensionless import for tsc/CommonJS.
// Resolve just that import without changing its source in this audit.
const hook = registerHooks({
  resolve(specifier, context, nextResolve) {
    return nextResolve(
      context.parentURL === new URL('./plant.ts', import.meta.url).href && specifier === './wot'
        ? './wot.ts' : specifier, context);
  },
});
const { warmPlant } = await import('./plant.ts');
const { resistanceNm } = await import('./wot.ts');
hook.deregister();

const LHV_KJ_PER_G = 43; // Reference input, not measured fuel composition.
const DISPLACEMENT_M3 = 0.002494;
function modelAirGs(volts) {
  // Invert the current plant's synthetic MAF response. Saturated values are not invertible.
  return Number.isFinite(volts) && volts > 1.90 && volts < 5.05
    ? ((volts - 1.90) / 0.215) ** (1 / 0.515) : null;
}

function audit(rpm, pedal) {
  const run = warmPlant(), frames = [];
  for (let i = 0; i < 1500; i++) {
    const f = run(pedal, 0, 20, false, {coolant: 82}, rpm);
    if (i >= 1450) frames.push(f);
  }
  if (frames.some(({model:m, rpm:actualRpm}) =>
    !m.running || m.fuelCut || Math.abs(actualRpm - rpm) > .5 ||
    modelAirGs(m.mafV) === null || !Number.isFinite(m.afr) || m.afr <= 0
  )) return null;

  let shaftKw = 0, brakeKw = 0, fuelGs = 0, airGs = 0;
  for (const {model:m, rpm:actualRpm} of frames) {
    const omega = actualRpm * Math.PI / 30, air = modelAirGs(m.mafV);
    airGs += air;
    fuelGs += air / m.afr;
    shaftKw += (m.torque - resistanceNm(actualRpm)) * omega / 1000;
    brakeKw += m.brakeNm * omega / 1000;
  }
  shaftKw /= frames.length; brakeKw /= frames.length;
  fuelGs /= frames.length; airGs /= frames.length;
  if (Math.abs(shaftKw - brakeKw) > .02 || shaftKw <= 0) return null;
  const nm = shaftKw * 1000 / (rpm * Math.PI / 30);
  return {
    rpm, pedal, air_g_s: airGs, inferred_fuel_g_s: fuelGs, shaft_kW: shaftKw,
    brake_kW: brakeKw, bmep_bar: 4 * Math.PI * nm / DISPLACEMENT_M3 / 1e5,
    implied_bte: shaftKw / (fuelGs * LHV_KJ_PER_G),
    implied_bsfc_g_kWh: 3600 * fuelGs / shaftKw,
  };
}

assert.equal(modelAirGs(1.90), null);
assert.equal(modelAirGs(5.05), null);
assert.equal(modelAirGs(NaN), null);
assert.equal(audit(5900, 0), null);
const conditions = [[2000,30],[3000,40],[3000,60],[4700,40],[5900,40],[4700,100],[5900,100]];
const rows = conditions.map(([rpm, pedal]) => audit(rpm, pedal));
assert(rows.every(Boolean));
assert(rows.every(row => row.implied_bte > 0 && row.implied_bte <= 1));
assert(Math.abs(rows[5].shaft_kW - 245 * 4700 * Math.PI / 30000) < .02);
assert(Math.abs(rows[6].shaft_kW - 141) < .02);
console.log(JSON.stringify({scope:'MODEL_ONLY', rows}, null, 2));

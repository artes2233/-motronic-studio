import { readFileSync } from 'node:fs';
import { assess } from './pinned-assess.mjs';
try {
  const input = JSON.parse(readFileSync(0, 'utf8'));
  // Front end opens each input once. Only the objects carrying the verified
  // intake identity are eligible in the upstream authenticate() callback.
  const accepted = new Set(input.acceptedRuns);
  const authorized = new WeakSet(input.runs.filter(r => accepted.has(r.run)));
  const result = assess(input.spec, input.runs, r => authorized.has(r));
  process.stdout.write(JSON.stringify({result}));
} catch (e) {
  process.stdout.write(JSON.stringify({error:e.message}));
  process.exitCode = 2;
}

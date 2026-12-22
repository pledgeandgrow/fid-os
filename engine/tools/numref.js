// engine/tools/numref.js — the reference for numdump.fd: what Node makes of
// each numeric literal of a file, a line a literal, read as source text
// (sloppy mode, as a script: 017 and 089 are allowed there).
//
//   node engine/tools/numref.js <literals.txt>
//
//   <the line's number> <the bits in hex> | bigint | ERR
'use strict';
import { readFileSync } from 'node:fs';

const lines = readFileSync(process.argv[2], 'utf8').split('\n');
const f64 = new Float64Array(1);
const u64 = new BigUint64Array(f64.buffer);
let n = 0;
const out = [];
for (const raw of lines) {
  const text = raw.trim();
  if (text === '') continue;
  n += 1;
  let v;
  try {
    v = new Function('return (' + text + ')')();
  } catch (e) {
    out.push(`${n} ERR ${e.constructor.name}`);
    continue;
  }
  if (typeof v === 'bigint') {
    out.push(`${n} bigint`);
  } else {
    f64[0] = v;
    out.push(`${n} ${u64[0].toString(16)}`);
  }
}
process.stdout.write(out.join('\n') + '\n');

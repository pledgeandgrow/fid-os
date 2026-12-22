// engine/tools/unidump.js — the reference for unidump.fd's two last figures
// (the case mapping), from Node's own Unicode data: what Python carries is
// the data the engine's tables were generated from, so it cannot be the
// judge of the data, only of the lookup.
//
//   node engine/tools/unidump.js > engine/build/unidump_node.txt
//
// By code points, not UTF-16 units: fromCharCode takes the low sixteen bits
// (the first version of this file made U+10000 a NUL, and every code point
// past U+FFFF "differed", December 17, 2026).
// The simple 1:1 mapping only: where Node maps a character to several (sharp
// s to SS) or to none, the code point itself stands.
'use strict';
const out = new Array(0x110000);
for (let cp = 0; cp < 0x110000; cp++) {
  const ch = String.fromCodePoint(cp);
  const up = [...ch.toUpperCase()];
  const lo = [...ch.toLowerCase()];
  const u = up.length === 1 ? up[0].codePointAt(0) : cp;
  const l = lo.length === 1 ? lo[0].codePointAt(0) : cp;
  out[cp] = `${cp} - - ${u} ${l}`;
}
process.stdout.write(out.join('\n') + '\n');

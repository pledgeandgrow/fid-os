// engine/tools/nodepos.js — does Node (V8) compile the file as it stands? Node is
// the authority where acorn and V8 differ (tools/lexdiff.py asks both).
//
//   node nodepos.js <file> [script|module] [<work file for the module copy>]
//
// One line: "ok", or "bad <byte offset> <message>". V8 gives no place in its
// message, so the file is given to `node --check`, whose picture of the fault
// (the line, a line of carets) is read back; the offset is a byte offset in
// the file, -1 when the picture gives none. A module is checked through a
// copy named .mjs (the work file), removed after.
// The place in the picture is in characters shown, not in the file's units:
// where wide characters or astral ones stand before the fault on its line,
// it is a little off. tools/lexdiff.py takes Node's verdict, not its place.
import { readFileSync, writeFileSync, unlinkSync } from 'node:fs';
import { spawnSync } from 'node:child_process';
import { dirname, join } from 'node:path';

const [file, mode = 'script', workIn = ''] = process.argv.slice(2);
if (!file) {
  console.error('usage: node nodepos.js <file> [script|module] [<work file>]');
  process.exit(2);
}
const buf = readFileSync(file);
const text = buf.toString('utf8');       // a BOM, if any, stays: V8 steps over it as whitespace
const u16ToByte = new Int32Array(text.length + 1);
let b = 0;
for (let i = 0; i < text.length; i++) {
  u16ToByte[i] = b;
  b += Buffer.byteLength(text[i], 'utf8');
}
u16ToByte[text.length] = b;

let target = file;
let work = '';
if (mode === 'module') {
  work = workIn || join(dirname(file), '.nodepos.tmp.mjs');
  writeFileSync(work, buf);
  target = work;
}
const r = spawnSync(process.execPath, ['--check', target], { encoding: 'utf8' });
if (work) {
  try { unlinkSync(work); } catch { /* already gone */ }
}

let pos = -1;
let message = '';
if (r.status !== 0) {
  const lines = r.stderr.split(/\r?\n/);
  const at = lines.findIndex((l) => l.startsWith('SyntaxError:'));
  message = at >= 0 ? lines[at].slice(13) : r.stderr.trim();
  const m = at >= 4 ? /:(\d+)$/.exec(lines[at - 4]) : null;
  if (m) {
    const wanted = +m[1];
    let li = 1;
    let ls = 0;                         // where the line begins, in UTF-16 units
    for (let i = 0; i < text.length && li < wanted; i++) {
      const c = text.charCodeAt(i);
      if (c === 13) {
        if (text.charCodeAt(i + 1) === 10) i++;
        li++;
        ls = i + 1;
      } else if (c === 10 || c === 0x2028 || c === 0x2029) {
        li++;
        ls = i + 1;
      }
    }
    const caret = lines[at - 2].indexOf('^');
    pos = u16ToByte[Math.min(text.length, ls + (caret < 0 ? 0 : caret))];
  }
}
console.log(r.status === 0 ? 'ok' : 'bad ' + pos + ' ' + message);

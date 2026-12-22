// acornshape.js — print acorn's tree of a source, as compact JSON (to learn
// the shape the reference gives a form before the parser makes its own).
//   node acornshape.js <acorn.mjs> <mode> <source>
import { pathToFileURL } from 'node:url';

const [acornPath, mode, src] = process.argv.slice(2);
const acorn = await import(pathToFileURL(acornPath).href);
const seen = new WeakSet();
const strip = (k, v) => {
  if (k === 'start' || k === 'end' || k === 'range' || k === 'loc' || k === 'regex' && typeof v !== 'object') return undefined;
  if (k === 'regex') return v.pattern + '/' + v.flags;
  if (v && typeof v === 'object') {
    if (seen.has(v)) return '[cycle]';
    seen.add(v);
  }
  return v;
};
try {
  const tree = acorn.parse(src, { ecmaVersion: 'latest', sourceType: mode, allowReturnOutsideFunction: true });
  for (const stmt of tree.body) console.log(JSON.stringify(stmt, strip, 1));
} catch (e) {
  console.log('acorn: ' + e.message);
}

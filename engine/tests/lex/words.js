// The words the lexer numbers, each as a plain token and as a property's
// name, where every word is a name (true; false; a.true; a.async; ...).
var t = true, f = false;
async: for (const async of [1]) { break async; }
async function af(a = async) { await a; return async; }
let obj = { true: 1, false: 2, async: 3, await: 4, yield: 5, let: 6, using: 7, static: 8, of: 9, as: 10, from: 11, get: get, set: set };
x = obj.true + obj.false + obj.async + obj.await + obj.yield + obj.let + obj.using + obj.static + obj.of + obj.as + obj.from;
y = t === true && f === false && obj.true;
new async(); new true(); new false();
using: while (0) break using;
let get = 1, set = 2, from = 3, of = 4, as = 5;

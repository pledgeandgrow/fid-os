// A sample of what only a module has (a module is strict: no octal escape, no HTML-like comment).
import def, { named as alias, "str" as s2 } from "./mod.js";
import * as ns1 from "./a.js";
import "side-effect.js";
import def2, * as ns2 from "./b.js";
import x, { y } from "./c.js";
import { "a" as b, c as d } from "./e.js";
export * as ns from "./other.js";
var aa, bb;
export { aa as a, bb as b };
export { x as "a string" } from "./c.js";
export * from "./d.js";
export { default as d } from "./e.js";
export default class extends Base { }
export const ec = 1, { ed } = o, [ef] = arr;
export let eg;
export var eh = 1, ei;
export function ef2(a = 1, ...rest) { return a; }
export async function ag() { await 1; }
export class EC { static s = 1; #p = 2; m() { return this.#p; } }
function nt() { return new.target; } import.meta;
await 1;
for await (const z of xs) {}
const v = import("./dyn.js"), w = import.meta.url, u = import("./dyn.js", { with: { type: "json" } });
label: for (const x of [1, 2, 3]) { if (x === 2) continue label; else break; }
let name = "double \" and \' single", other = 'it\'s', raw = "tab\tnl\nuni\u0041brace\u{1F600}hex\x41";
const tpl = `sum: ${1 + 1} and ${ `nested ${2}` } \n raw \u{41}`;
class Point { #x = 0; get x() { return this.#x; } set x(v) { this.#x = v; } static { this.count = 0; } }
export { Point as P };

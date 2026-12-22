// A sample with a little of everything the lexer meets in a script (a module's is m_smoke.js).
const answer = 42, pi = 3.14159, big = 0x1F_FF, oct = 0o17, bin = 0b1010, half = .5, five = 5., e = 1.5e-3;
let name = "double \" and \' single", other = 'it\'s', raw = "tab\tnl\nuni\u0041brace\u{1F600}hex\x41oct\101";
const re = /a[b-c]+\/(d|e)$/gim, div = answer / 7, plus = 1 + 2, q = a?.b ?? c, t = a ? .5 : 2;
const tpl = `sum: ${answer + 1} and ${ `nested ${pi}` } \n raw \u{41} ${{
  a: 1
}}`;
tag`\u{ and \8 stay`;
class Point { #x = 0; #y = 0; static count = 0; get x() { return this.#x; } set x(v) { this.#x = v; } }
async function* gen(a, b = 1, ...rest) { yield* rest; await null; }
label: for (const x of [1, 2, 3]) { if (x === 2) continue label; else break; }
try { throw new Error("x"); } catch ({ message }) { console?.log?.(message); } finally { debugger; }
var obj = { async *m() {}, get [Symbol.x]() { return 1; }, [computed]: value, method() { return super.x; } };
x = y --> 0 ? a ** b ** c : a << b >> c >>> d;
x = y = z += 1; x &= 2; x |= 4; x ^= 8; x *= 2; x /= 2; x %= 3; x **= 2; x <<= 1; x >>= 1; x >>>= 1; x &&= 1; x ||= 2; x ??= 3;
if (a <= b && c >= d || e != f && g !== h && i == j && k === l) { void 0; typeof a; delete obj.x; }
switch (x) { case 1: break; default: }
do { x--; } while (x > 0);
var \u0061 = 1, dollar$ = 2, _u_ = 3, \u{61}\u0062c = 4, é = 5, 日本 = 6;
function nt() { return new.target; }
/* block
   comment */ x /* inner */ = 1; // line comment
<!-- an HTML comment
let after = 1;
--> another at the start of a line
let last = 0;

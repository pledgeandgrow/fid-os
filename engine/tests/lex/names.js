// names and escapes: what a script takes (what Node refuses is in s_ and x_ files)
var let = 1, yield = 2, await = 3, async = 4, of = 5, get = 6, set = 7, static = 8, as = 9, from = 10, using = 11, target = 12, accessor = 13;
var implements = 1, interface = 2, package = 3, private = 4, protected = 5, public = 6;
var a = { if: 1, class: 2, function: 3, new: 4, var: 5, let: 6, yield: 7, true: 8, null: 9, default: 10, enum: 11, await: 12, static: 13 };
a.if; a.class; a["new"]; a.import; a.in; a.instanceof; a.typeof; a.void; a.delete; a.return; a.super; a.this; a.throw; a.try; a.catch; a.finally; a.debugger; a.for; a.do; a.while; a.switch; a.case; a.else; a.extends; a.export;
var \u0061 = 1, $\u005f = 2, _ = 3, $ = 4, __ = 5, a$b_c123 = 6, A1_b2 = 7, _1 = 8, n = 9, e = 10, ne = 11, en = 12;
var \u{61}\u{62} = 1, x\u200Cy = 3, x\u200Dy = 4, \u{10400} = 5, a\u{E0100} = 7;
var é = 1, É = 2, 日本語 = 3, Ω = 4, ℓ = 5, ⅷ = 6, 𝒳 = 7, ﬁ = 8, ǅ = 9, Ꭰ = 10, \u212E = 11, \u2118 = 12, \u1885 = 13, ﬀ = 14, µ = 15, ı = 16, ſ = 17, K = 18, Ⅷ = 19, 〆 = 20;
a.\u0069f; a["class"]; a.\u0076ar; a.\u0063onstructor; a.\u006eull; a.\u0074rue; a.\u0066alse; a.\u0069n; a.\u006ff; a.\u0061sync; a.\u0067et; a.\u0073et; a.\u0073tatic; a.\u0079ield; a.\u0061wait; a.\u006cet;
var \u0061sync = 1, \u0061wait = 2, \u006f = 3, \u0067et = 4, \u0073et = 5, \u0067rom = 6, \u0061s = 7, \u0074arget = 8, \u0075sing = 9;
var \u006cet = 10, \u0079ield = 11;
function f(\u0061, \u{62}) { return \u0061 + b; }
const { \u006b: k, [\u006c]: l } = o;
class C { \u006d() {} \u0067() {} [\u006b]() {} static [\u006c] = 1; #\u0070 = 1; #\u{71} = 2; \u0072ead(o) { return o.#\u0070 + o.#\u{71}; } }
x = new C().\u006d(); y = new C().\u0072ead(obj);
var chained = a?.b?.[\u0063]?.(\u0064);
var obj2 = { \u0069f: 1, cla\u0073s: 2, "\u0069f": 3, [\u0069fx]: 4, \u006eull: 5, \u0074rue: 6 };
x = { \u0061sync: 1, m\u0069xed: 2, \u006f: 3, \u0066rom: 4, \u0061s: 5, \u0073tatic: 6, \u0079ield: 7, \u0061wait: 8, \u0067et: 9, \u0073et: 10 };
function g({ \u0061: p = 1, [\u0062]: q = 2, ...r }) { return p + q + r.s; }
label: for (const \u0078 of []) { break label; }
try { throw 1; } catch (\u0045) { var \u0045rror = \u0045; }
x = function \u006eamed() { return \u006eamed; };
x = class \u004eamed { static = 1; };
exported: { x = 1; }

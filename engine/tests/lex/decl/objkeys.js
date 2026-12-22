// The keys of an object literal: a key again, an accessor beside a property,
// a getter twice, in sloppy code and in strict code (V8 reads all of them);
// __proto__ as a shorthand, a method or a computed key. (The one V8 refuses,
// __proto__ with a colon twice, is in the s_key_ file beside this one.)
var o1 = { a: 1, a: 2 };
var o2 = { get a() {}, a: 1 };
var o3 = { a: 1, get a() {} };
var o4 = { get a() {}, set a(v) {} };
var o5 = { get a() {}, get a() {} };
var o6 = { set a(v) {}, set a(v) {} };
var o7 = { a() {}, a: 1 };
var o8 = { get a() {}, a() {} };
var o9 = { 1: 1, 1: 2, 0x1: 3, 1.0: 4, 1e0: 5 };
var o10 = { get 1() {}, 1: 1 };
var o11 = { "a": 1, a: 2 };
var o12 = { __proto__: 1, __proto__() {} };
var o13 = { __proto__() {}, __proto__() {} };
var o14 = { __proto__, __proto__ };
var o15 = { __proto__: 1, get __proto__() {}, set __proto__(v) {} };
var o16 = { get __proto__() {}, get __proto__() {} };
var o17 = { async a() {}, a: 1 };
var o18 = { *a() {}, get a() {} };
var o19 = { get: 1, get: 2 };
var o20 = { get: 1, get get() {} };
var o21 = { set: 1, get set() {} };
var o22 = { get "if"() {}, if: 1 };
var o23 = { get a() {}, "\u0061": 1 };
var o24 = { true: 1, true: 2 };
var o25 = { null: 1, null: 2 };
var o26 = { "\u0069f": 1, cla\u0073s: 2, "\u0069f": 3, [\u0069fx]: 4, \u006eull: 5, \u0074rue: 6 };
function f1() {
  "use strict";
  var s1 = { a: 1, a: 2 };
  var s2 = { get a() {}, a: 1 };
  var s3 = { get a() {}, get a() {} };
  var s4 = { get 1() {}, 1: 1 };
  var s5 = { get "if"() {}, if: 1 };
  var s6 = { true: 1, true: 2 };
  var s7 = { m() {}, n() {}, async o() {}, *p() {} };
}
class C1 { m() {} get g() {} set s(v) {} async a() {} *gen() {} }
var o27 = { m() {}, get g() {}, set s(v) {}, async a() {}, *gen() {}, async *ag() {}, ...rest };

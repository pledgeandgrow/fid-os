// The same name declared more than once, as sloppy code allows it: a var
// again as a var; a var and a parameter; a var and a block's function in
// other blocks. (What V8 refuses is in the s_decl_ files beside this one.)
var a = 1; var a = 2;
var b = 1, b = 2;
function c() {}
var c;
var d;
function d() {}
function g(p) { var p; }
function h(p) { var p = 1; }
function i() { var j; var j; }
try { throw 1; } catch (k) { var k; }
try { } catch (l) { { var l; } }
try { } catch ({m}) { var n; }
label: { var o; }
for (var q = 0; q < 1; q++) { var q; }
for (var r in a) { var r; }
switch (a) { case 1: var s; case 2: var s; }
if (a) { function t() {} } else { function t() {} }
var u = 1; { let u = 2; } { const u = 3; } { var u; }
{ { function x() {} } var x; }
if (0) { function z() {} } var z;
switch (1) { case 1: function s1() {} } var s1;
function k(p) { function p() {} }
function k2(p) { { function p() {} } }
for (var i2 = 0; i2 < 1; i2++) { function i2() {} }
if (1) { function d2() {} } function d2() {}
var e2; if (1) { function e2() {} }
if (1) { function f2() {} } var f2;
function q1(p, q) { var p; var q; }
function q2({p}) { var p; }
function q3([p]) { var p; }
function q4(p = 1) { var p; }
function q5(...p) { var p; }
try { } catch (c5) { { let c5; } }
function q8() { var x; { function x() {} } }
var b1; for (let b1 of []);
function b2() { var b3; { let b3; } }
function b4() { var b5; { const b5 = 1; } }
function b6() { var b7; { class b7 {} } }
function b8(p) { { var p; } }
function b9(p) { { let p; } }
function c1(p) { function p() {} }
function c2(p) { { var p; } }
function c3() { var c4; try { } catch (c4) { } }
function c5() { try { } catch (c5b) { var c5b; } }
function c6() { try { } catch (c6b) { var c6b; } }
function c7() { try { } catch ([c7]) { } }
function c8() { try { } catch ({c8}) { } }
var d1; { function d1() {} }
function d3() { var d4; if (1) { function d4() {} } }
function d5() { if (1) { function d5() {} } var d5; }
function f({a}) { var a; }
function f([a]) { var a; }
function f(a = 1) { var a; }
function f(a) { { var a; } }
function f({a}) { { var a; } }
function f(a) { function a() {} }
function f({a}) { function a() {} }
function f(a) { { function a() {} } }
var z5; function z5() {}
{ var z9; { let z9; } }
for (var y1 of []) { let y1; }
for (var y3 = 0; y3 < 1; y3++) { let y3; }
for (var y5 of []) { function y5() {} }
function f(a) { { let a; } }
function f() { var arguments; }
function f() { let arguments; }
try { } catch (e) { { function e() {} } }
function f() { try { } catch (e) { var e; } var e; }
function f() { var x; { function x() {} } }
function f() { { function x() {} } x; }
function f() { { function x() {} } var x; }
function f() { if (1) { function x() {} } var x; }
function f() { if (1) function x() {} var x; }

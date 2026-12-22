// Annex B: a plain function declared as the one statement of an if, or under a
// label, in sloppy code. V8 has it as one statement nowhere else (the s_ files
// beside this one), and in strict code not at all (the m_s_ files).

if (x) function f() {}
if (x) ; else function g() {}
label: function h() {}
a: b: function i() {}
if (x) if (y) function j() {}
if (x) function k() {} else function l() {}
if (x) function m() { let y = 1; }
label: function n() { const y = 1; }

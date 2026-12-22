// using declarations (the explicit resource management of ECMAScript): `using`
// declares as a const does, a name at a time, each with an initializer; in the
// head of a for-of. `await using` where await is the language's word. (Until
// December 22, 2026 the lexer did not know the word: no using declaration had
// ever been read.)

using x0 = res();
using a = res(), b = res();
{ using x1 = res(); }
using x2 = 1;
using of = res();
using using = res();
using async = res();
for (using x9 of res()) ;
for (using x9 of res()) { x9; }
function f() { using x = res(); }
class C { m() { using x = res(); } static { using y = res(); } }
try {} catch (e) { using x = res(); }
await using x8 = res();
async function g() { await using y = res(), z = res(); }
async function h() { for (await using x of res()) ; }
for (await using x7 of res()) ;
async function i() { await using x = res()
using y = res(); }

// using declarations at the top level of a script, and `await using` there: Node
// reads them (it runs such a file) and acorn does not, so no tree of a
// reference's is held against this file. `await using` stands at the top level
// only, not inside a function of the script, and from it on `await` is no name
// anywhere in the script (the s_using files beside say what is refused).
// (The first line is for acorn: it reads that one token and no more.)

using;
using x = res();
using a = res(), b = res();
{ using x1 = res(); }
try {} catch (e) { using x2 = res(); }
using in x;
using instanceof x;
for (using;;) break;
await using y = res();
await using y1 = res(), y2 = res();
await using of = res();
{ await using y3 = res(); }
try { await using y4 = res(); } catch (e) {}
for (await using y5 of res()) ;
for (await using of1 of res()) ;

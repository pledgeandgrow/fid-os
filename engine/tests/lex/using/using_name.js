// `using` is a name: before `[` it is a member (so `using [a] = res()` is the
// assignment to `using[a]`, never a declaration with a pattern), after a line
// break it is a statement of its own, and so wherever an expression stands.

using = 1;
using;
using.x; using(); using?.x; using++;
let u1 = 1; using = 2;
x = using;
({ using: x } = y);
var { using: z } = y;
using: while (0) break using;
using
x4 = 1;
using
++x;
label: using = 1;
using [a] = res();
using [a];
using [a] = res(), b = res();
using [a, b] = res();
for (using [a] of res()) ;
for (using [a] of res()) { a; }
if (x) using [a] = res();
using
[a] = 1;

// The one statement of an if, a loop, a with or a label: a var may stand there
// (its name is the function's), and a block may hold a let (a list of
// statements again); `let` followed by `[` or by `=>` is a name in sloppy code.
// (Until December 22, 2026 a let, a const and a class were read there too.)

if (x) var y = 1;
if (x) ; else var y2 = 1;
while (0) var y3 = 1;
do var y4 = 1; while (0);
for (;;) var y5 = 1;
for (a in b) var y6 = 1;
label: var y7 = 1;
with (o) var y8 = 1;
if (x) { let y = 1; }
if (x) { const y = 1; }
if (x) { class C {} }
while (0) { let y = 1; }
label: { let y = 1; }
if (x) let => 1;
if (x) using;
if (x) (() => { let y = 1; });
switch (1) { case 1: let y = 1; break; default: const z = 2; }

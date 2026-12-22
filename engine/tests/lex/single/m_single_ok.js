// The one statement of an if or under a label, in a module: a var, a block with
// a let, a function's body with one (a list of statements again).

if (x) var y = 1;
label: var y2 = 1;
if (x) { let y = 1; }
if (x) (function () { let y = 1; });
if (x) () => { let y = 1; };
if (x) using;

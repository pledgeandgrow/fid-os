// A var declared inside a function expression, in the body of an arrow or in a
// class's static block is that function's own: the name is free outside it.
// (Until December 22, 2026 the name was taken for one of the block around it,
// and the const beside it was refused as a name declared twice.)

(function (o) { var desc = 1; }); const desc = 2;
(function () { var x1; }); let x2;
() => { var x3; }; let x4;
class A { static { var x5; } } let x6;

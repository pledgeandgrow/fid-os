// What Node reads of using and acorn does not (no tree of a reference's is
// held against this file): `await using;` and the like, where await is the
// operator and `using` a name; the word `using` written with an escape, which
// V8 reads as the declaration (and a `using` whose second binding is a
// pattern in brackets, `using x = res(), [b] = res();`, makes Node's own check
// crash: it is not here).

await using;
await using [x];
await using.x;
await using();
us\u0069ng x3 = res();
await us\u0069ng x4 = res();

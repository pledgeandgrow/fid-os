// The clause of import attributes, `with { key: "value" }`, after the name of a
// module: an import's, an export *'s, an export * as ns's, an export { ... }
// from's. A key is any word (a keyword too) or a string; a value is a string.
// A line break is free around the clause. (Until December 22, 2026 the clause
// was not read, and a file of npm that uses it was refused.)

import a1 from "m" with { type: "json" };
import a2, { b1 as c1 } from "m" with { type: "json", "x-y": "x", if: "q" };
import "m" with { type: "json" };
import * as ns1 from "m" with {};
import a3 from "m" with { type: "json", "a-b": "x", "\u0061": "y" };
import a4 from "m" with { type: "json", };
import "m" with { type: "json" }
import a5 from "n";
import a6 from "m"
with { type: "json" };
import a7 from "m" with
{ type: "json" };
import a8 from "m" with { null: "x", true: "y", class: "c", await: "w", let: "l", static: "s", as: "a", from: "f" };
import a9 from "m" with { "": "x" };
import b1 from "m" with /* a comment */ { type /* here */ : "json" };
export * from "m" with { type: "json" };
export * as ns2 from "m" with { type: "json" };
export * from "p" with {};
export { a1 as d1, a2 as "s-1" } from "m" with { k: "v" };
export { a3 as e1 };
export { a4 as "s 2" };

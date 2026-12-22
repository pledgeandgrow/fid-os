// await read as a name in a script that has an `await using` at its top level (the first statement is for acorn: it reads no using declaration at the top level of a script, and the lexer's tokens are held against acorn's)

using;
await using x = res(); var q = await;

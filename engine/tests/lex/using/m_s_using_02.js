// await using [x] = res(): a member access on `await using`, which is no left side of an assignment

async function f() { await using [x] = res(); }

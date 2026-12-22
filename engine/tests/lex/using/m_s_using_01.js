// await using in the head of a for-of, in a function that is not async

function f() { for (await using x of []); }

// templates: nested, raw, tagged, with everything inside the substitutions
var a = 1, b = 2, obj = { a: { b: { c: 1 } } }, arr = [1, [2, [3]]];
var t0 = ``;
var t1 = `plain`;
var t2 = `a ${a} b ${b} c`;
var t3 = `sum: ${a + b} and ${ `nested ${a} ${b}` } done`;
var t4 = `${a}${b}${a + b}`;
var t5 = `text with \n \t \\ \` \$ \u0041 \u{1F600} \x41 \0 \` and a real
new line and a tab	here`;
var t6 = `${ {a: 1, b: [1, 2, {c: `x${a}y`}]} }`;
var t7 = `${a /* a comment } with a brace */ + b}`;
var t8 = `${a // a line comment } and a brace
  + b}`;
var t9 = `${ `outer ${ `inner ${ `deepest ${a}` }` }` }`;
var t10 = `${arr[0]}${obj?.a?.b?.c}${a ? `yes ${a}` : `no ${b}`}`;
var t11 = `${(function () { return `fn ${a}`; })()}`;
var t12 = `${a === 1 ? `${`twice ${a}`}` : ``}`;
var t13 = `
${a}
${b}
`;
var t14 = `a${a}b${b}c${a}d${b}e`;
var t15 = `${a}${`${b}`}`;
var t16 = `$${a}x$y $$ $$$ {$} \${escaped} $ { }`;
var raw = String.raw`c:\dir\new\test ${a} \u0041 \n`;
tag`\u{ and \8 stay \1 \9 \x \u \u{110000} \00 \08 \c`;
tag`${a}\8${b}\x${a}`;
tag`a\8b${a}c\u{d`;
tag`\u${a}\u{${b}\x${a}\12${b}\0${a}\01${b}`;
tag`\``;
tag`${a}`;
tag``;
function tag(strings, ...values) { return strings.raw.join("|") + values.join(","); }
var cooked = [`\u0041`, `\u{41}`, `\x41`, `\0`, `\v`, `\\`];
var crlf = `line one
line two ${a}
line three`;
obj = { [`key ${a}`]: a, [`${b}`]: b };
class K { [`m${a}`]() {} static [`s${b}`] = 1; }
x = `a${a}b`.length; y = `x`.concat(`${y}`);

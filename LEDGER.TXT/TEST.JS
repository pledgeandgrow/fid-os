// A script of the shell's: the sys object
var a = sys.args;
console.log("args", a.length, a[0], a[1]);
var t = sys.time();
var s = 0;
var i = 1;
while (i <= 20000) { s = s + i; i = i + 1; }
console.log("sum", s, "in", sys.time() - t, "ms");
var r = sys.run("grant");
console.log("grant said", r.length, "bytes");
console.log(r);
var w = sys.write("/MADE.TXT", "made by a script");
console.log("write", w, "read", sys.read("/MADE.TXT"));
var f = fetch("http://10.0.2.2/");
console.log("fetch status", f.status, "ok", f.ok);
console.log("js from a script:");
sys.run("js 1");

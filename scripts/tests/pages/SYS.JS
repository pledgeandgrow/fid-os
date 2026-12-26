var r = sys.run("echo hello");
console.log("run:", r);
console.log("args:", sys.args.length, sys.args[0], sys.args[1]);
console.log("write:", sys.write("/tmp1", "kept by a script"));
console.log("read:", sys.read("/tmp1"));
console.log("none:", sys.read("/nothere"));
console.log("inner:", sys.run("js 1"));
console.log("browse:", sys.run("browse -l fides:home"));
var t = sys.time(); console.log("time:", t > 0);
var n=0; for (var i=0;i<20000;i=i+1) { n = n + i; }
n;

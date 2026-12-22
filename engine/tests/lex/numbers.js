// every numeric form a script takes (the ones it refuses are each in an x_ file)
var a = [0, 1, 7, 10, 00, 000, 0777, 089, 018, 090, 08.5, 08e2, 09.5e-1, 08.08, 0.5, .5, 5., 5.0, 5.e2, 5.0e2, 1e3, 1E3, 1e+3, 1e-3, 1e0, 0e0, 0e+00, 0E-0,
  0x0, 0x1f, 0X1F, 0xDEADBEEF, 0xabcdefABCDEF, 0o17, 0O17, 0o0, 0b1010, 0B11, 0b0,
  0n, 1n, 123n, 0xffn, 0xFFn, 0o7n, 0b1n, 0x0n, 123456789012345678901234567890n, 0xFFFFFFFFFFFFFFFFFFFFFFFFFFFFn,
  1_000, 1_000.000_1, 1_0e1_0, 0x1_2, 0b1_0, 0o1_2, 1_2_3.4_5_6e-7_8_9, 0xdead_beef, 0b1010_1010, 0o7_7];
(5).toString(); 5..toString(); 5 .toString(); 1..x; 0x1.toString(); 1e3.valueOf; .5.toFixed(2); 1n.toString(); 0xFFn.toString(16); x = 0xA.B; x = 0xA.b();
a = a[0] / 2 / 3; b = 0x10 / 0b10 / 0o10; c = 5. / .5; d = 5.e2 / 5; e = 0n; f = 1_0 / 1; g = 08 / 2; h = 0777 / 2;
i = 1/2; j = 3/4/5; k = x/=2; l = x = y / z; m = 0e0/1; n = 1E3/1; o = 5./.5; p = .5/5.; q = 5.0e2/1e2;
x = a ? .5 : .25; y = a ? .5e1 : 5.e1; z = a ? .5.toString() : 0; w = a ? .5e+1 : 0;
m = 5
/2
/3;
n = 5 / /re/.source.length;
o = 1
/2;
p = (1)
/2/g;
q = 1 /
2;
r = 0x10
/ 2;
s = a[0]
/ 2;

// The words reserved in strict code (a module is strict code) are names of
// properties everywhere: a property, a member, a class's member, the key of a
// pattern, a name given to an export. (Until December 22, 2026 `implements` and
// `public` were no words the lexer knew, and `var implements = 1` was read
// here: the s_ files of this directory say what is refused.)

var o = { implements: 1, public: 2, interface: 3, package: 4, private: 5, protected: 6, static: 7, let: 8, yield: 9 };
o.implements; o.public; o["implements"];
var { implements: a, public: b } = o;
var { implements: c = 1, ...rest } = o;
class C { implements() {} static public = 1; get interface() {} set package(v) {} static { var q = 1; } }
var C2 = class { private = 1; *protected() {} async *static() {} };
export { a as implements, b as "public" };
var p2 = { if: 1, class: 2, enum: 3 }; p2.enum; p2.if;

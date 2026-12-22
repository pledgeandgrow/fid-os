// strings and every escape a script takes (a string holds one kind of escape, so a fault is found by its place)
var s = ["", 'a', "abc", 'it\'s', "it's", "say \"hi\"", 'say "hi"', "\b\f\n\r\t\v\0", "\x41\x7f\xff", "\u0041\u00e9", "\u{41}\u{1F600}\u{10FFFF}\u{0}\u{0000041}",
  "\u{d800}\u{DFFF}", "\uD800\uDC00", "\uFFFD", "\z", "\-", "\.", "\'", "\"", "\\", "\`", "\$", "\a", "\c", "\d", "\e", "\g", "\h", "\i", "\j", "\k", "\l", "\m", "\o", "\p", "\q", "\s", "\w", "\y",
  "\A", "\B", "\C", "\D", "\E", "\F", "\G", "\H", "\I", "\J", "\K", "\L", "\M", "\N", "\O", "\P", "\Q", "\R", "\S", "\T", "\U", "\V", "\W", "\X", "\Y", "\Z",
  "\8", "\9", "\1", "\2", "\3", "\4", "\5", "\6", "\7", "\12", "\123", "\377", "\00", "\000", "\01", "\40", "\400", "\08", "\09", "\18", "\19", "\378", "\379", "\77", "\0x", "\0a", "\0\u0041",
  "a\
b", 'c\
d', "e\
\
f", "tab\there", "nl€日本語😀end", "\u2028\u2029",
  "quote ' and \" and \\ and / and < > = ` ${ } # @ : ; , . ( ) [ ] { } % & * + - ! ? ~ ^ |"];
s = s.join("") + 'mixed "double" and \'single\' \
continuing \
here';
'use strict'; "not a directive here: a script goes on reading \41";
x = "an escape at the end of a line\
";

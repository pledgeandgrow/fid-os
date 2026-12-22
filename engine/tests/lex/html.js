// HTML-like comments: a script reads them (a module does not: m_x_html_*.js)
<!-- the first line after a comment
let a = 1;
   --> after spaces at the start of a line
let b = 2;
/* a delimited comment */ --> after a comment of one line at the start of a line
let c = 3;
x = 1; <!-- after a statement on the same line
let d = a-->b;
let e = a-- > b;
let f = a <!-- b;
--> the last line

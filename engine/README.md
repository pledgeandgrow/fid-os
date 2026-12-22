# engine

The browser's JavaScript engine for today's web: written in Fid, with no
kernel import, built and tested as a native program of the host. This is
Phase 1 of the plan approved on December 17, 2026 (the plan is in
`.zcode/plans/`, which stays out of commits).

The old engine (`kernel/js.fd`) reads the source text again at every
statement, keeps 64-bit integers for numbers and has no exceptions, no
collector and no prototypes: nothing of it is kept.

## Where it stands (December 22, 2026)

- The lexer is proven on the host: on the corpus of `tests/lex/` (244 files)
  its tokens are acorn's to the end of every file, and it stops where V8
  stops (7,929 tokens held against acorn, 607,000+ on the files installed on
  the host, December 18). Its table of words is looked at by
  `tools/lexwords.py`.
- The parser was compiled for the first time on December 22, 2026 (its six
  parts were one file by then). On the corpus its tree is acorn's line for
  line on every file V8 reads (4,821 lines of tree), and what V8 refuses, it
  refuses (218 files). On the real files of npm installed on the host
  (`--host`, 1,031 files of `.js`, `.cjs` and `.mjs`) the same: none refused,
  668,075 lines of tree held against acorn's, 0 files that differ. The faults
  the comparison found that day are listed below.
- What comes next: the heap and the collector, values, objects, the compiler
  and the VM (the plan's steps 3 to 8).
- **The page's tree** (the first of the six steps of December 22, before the
  script engine): written and proven on the host the same day. The HTML
  reader (`htmltok.fd`, `htmltree.fd`, `htmlmodes.fd` over `dom.fd`) makes
  Chrome's tree on 650 pages, 132,903 lines, a line a node: 28 rule pages
  written by hand, 161 document types, 346 probe pages (each one question
  asked of Chrome), 17 synthetic pages (one of 2,100 elements, repeated in
  15 forms), and the 115 pages of HTML installed on the host by npm (58,893
  lines). `tools/pagesuite.py` runs the corpus in one command;
  `tests/htmltree_checks.fd` holds the reader to Chrome's lines kept in
  `tests/page_golden.fd` with no Chrome there. What the comparison found is
  listed below ("The page's tree").
- The cascade and the boxes are not written yet. Their reference is here:
  `tools/chromedom.py` has the Chrome installed on the host, headless,
  print a page's tree of nodes and, with `--boxes`, the place and size of
  every element's box with the computed styles that decide it, and of every
  line of text. Its first page (December 22, 2026, one written by hand):
  `div` at 8,8 210x96, `b` at 51.25,13 42.67x17, the lines of a `p` at 13,47
  and 13,65. The modules to come (the cascade, the boxes) are to write the
  same lines from their tree, and `tools/htmldiff.py` to compare them
  within a stated tolerance.

The comparison is a differential one and finds only what the corpus holds.
The corpus is small next to the web: real files installed on the host are
passed to it too (`--max=N` of a directory).

## Layout

| File | What it is |
|---|---|
| `mem.fd` | blocks from the platform, and the reads and writes of bytes, 16-, 32- and 64-bit words at an address (the hosted form; a Fides OS form is to have the same names) |
| `uni.fd` | which code points begin and continue an identifier; the case mapping where one character maps to one |
| `unicode.fd` | the tables, generated: do not edit (`tools/gen_unicode.py`, from the Unicode data Python carries: Unicode 16.0.0) |
| `number.fd` | the text of a numeric literal to the exact double, rounded once as ECMAScript asks (`tools/numtest.py` holds it against Node, bit for bit) |
| `lexbase.fd` | the lexer's kinds (`TK_*`, `KW_*`), a token (`Tok`: a kind, flags, its place in the source, four words of the kind's own) and the lexer's state |
| `lexlit.fd` | the literals: numbers, strings, templates, regular expressions and the escapes they share |
| `lex.fd` | the scanner: the next token; and `lex_rescan_regex`, `lex_rescan_template_tail`, by which the parser has a token read again as what the grammar wants there |
| `names.fd` | the table of names: every name a number, so two names are compared as two integers |
| `ast.fd` | the tree: a node is nine words in one arena, with ESTree's kinds |
| `parsebase.fd` | the parser's state: the grammar's parameters as bits of `ctx`, the scopes, labels and classes as stacks of records, the error codes (`PE_*`) |
| `parsescope.fd` | what a scope declares, and the rules on a name declared twice |
| `parse.fd` | the parser: statements, expressions, functions and classes, modules (one file: see the compiler's rules) |
| `tests/check.fd` | the checks of the tests: they say what they got when they fail |
| `tests/lang_checks.fd` | 23 checks of the language itself: doubles to the bit, `@wrapping`, structs, `Vec`, closures, enums, strings |
| `tests/uni_tests.fd` | a few named code points (the whole of Unicode is compared by `tools/unidump.fd`) |
| `tests/lex/` | the corpus. The name of a file is a claim, checked: `x_` a lexical error, `s_` what the parser refuses, `m_s_` the same in a module, `m_` a module, `z_` and `m_z_` what V8 reads and acorn does not; `decl/` the rules on names declared twice, `words/` the words reserved in strict code, `single/` what may stand as the one statement of an if, a loop, a with or a label, `using/` using declarations, `imports/` import attributes and the source phase (all asked of V8 on December 22, 2026) |
| `tools/runtests.py` | builds a test module natively and runs each `test_` function in a process of its own |
| `tools/buildtool.py` | builds a tool (a module under `tools/` whose `run` is its work) into `build/<name>.exe` |
| `tools/unidump.fd`, `tools/unidump.js`, `tools/unicode_diff.py` | what the engine says of every code point, what Node says, and the comparison |
| `tools/lexdump.fd`, `tools/lexref.js`, `tools/nodepos.js`, `tools/lexdiff.py` | the lexer's tokens, acorn's, V8's verdict, and the comparison |
| `tools/parsedump.fd`, `tools/astref.js`, `tools/nodepos.js`, `tools/astdiff.py` | the parser's tree, a line a node; acorn's in the same form; V8's verdict; the comparison |
| `tools/chromedom.py` | the page layer's reference: headless Chrome (installed on the host; nothing is downloaded) prints a page's tree of nodes and, with `--boxes`, every element's box and every line of text, a line a node |
| `tools/gen_lex_corpus.py` | writes the corpus files that each hold one error (so that every backslash is as meant) |
| `tools/lexwords.py` | the words the engine knows by name, looked at as text: every word given to a text comparison with its length, every word of the lexer's table under the number of its letters, every keyword of the language in it |
| `tools/cmp.py` | two outputs, line by line (`--skip WORD` where a line is not to be compared) |
| `dom.fd` | the document: a tree of nodes (twelve words in one arena), one store of UTF-16 text, a table of names |
| `htmlbase.fd` | the kinds of token and of insertion mode of the HTML reader, and the numbers of the words the tree builder knows by name |
| `htmltok.fd` | the tokenizer of HTML (WHATWG 13.2.5): text goes to the document's store, a token is a name and ranges of the store |
| `htmltree.fd` | the core of HTML's tree construction (13.2.6): the stack of open elements, the active formatting elements and the adoption agency, where a node goes, the scopes |
| `htmlmodes.fd` | the rules of each insertion mode, and `html_parse`, the reader's entry |
| `kwords.fd`, `entities.fd` | the tables, generated: do not edit (`tools/gen_kwords.py`, `tools/gen_entities.py`; `tools/kwords_check.py` looks that the words and their numbers agree with `htmlbase.fd`) |
| `pagedump.fd` | the tree as lines, a line a node, the form `tools/chromedom.py` writes of Chrome's tree |
| `tests/page/` | the page layer's rule pages, written by hand: one rule or one fault a page |
| `tests/page_golden.fd` | Chrome's lines of the corpus pages, generated by `tools/gen_golden.py`: do not edit |
| `tests/dom_checks.fd`, `tests/htmltok_checks.fd`, `tests/htmltree_checks.fd` | the document, the tokenizer, and the reader's tree against Chrome's lines |
| `tools/htmldump.fd`, `tools/htokdump.fd` | what the reader makes of a page (its tree, a line a node) and what the tokenizer makes of it (a token a line) |
| `tools/htmldiff.py` | the comparison with Chrome: both sides read one copy of the page (with a policy's meta and Chrome's probe in it) |
| `tools/gen_doctypes.py`, `tools/gen_pageprobes.py` | the corpus's document types and probe pages, written under `build/` |
| `tools/pagesuite.py` | the corpus against Chrome in one command (and the directories named to it) |
| `tools/gen_golden.py` | compares the corpus once more and keeps Chrome's lines as `tests/page_golden.fd` |

`build/` is left out of the repository.

## Build and test

From `engine/` (`FID` is the pinned compiler, `p-lang/release/fid.exe` of
November 30):

    python -I -B tools/runtests.py "$FID" . tests/lang_checks
    python -I -B tools/runtests.py "$FID" . tests/uni_tests
    python -I -B tools/buildtool.py "$FID" . unidump
    ./build/unidump.exe > build/unidump.txt
    node tools/unidump.js > build/unidump_node.txt
    python -I -B tools/unicode_diff.py build/unidump.txt build/unidump_node.txt

    python -I -B tools/buildtool.py "$FID" . lexdump parsedump
    python -I -B tools/gen_lex_corpus.py
    python -I -B -X utf8 tools/lexwords.py .
    python -I -B tools/lexdiff.py . "" tests/lex
    python -I -B -X utf8 tools/astdiff.py . "" tests/lex

    # the JavaScript other software installed on the host (nothing is downloaded):
    python -I -B -X utf8 tools/astdiff.py . "" <a directory> --max=250
    #   the mode of each file found by its name there (Node 22+ reads a module
    #   under any name): --host; `--max=N` before the directory
    python -I -B -X utf8 tools/astdiff.py . "" <a directory> --host --max=250

    # the page layer's reference: a page's tree, and with --boxes its boxes
    python -I -B -X utf8 tools/chromedom.py <page.html> <out lines> [--boxes] [--width=W --height=H]

    # the page layer: the reader's tree against Chrome's on the whole corpus
    python -I -B tools/buildtool.py "$FID" . htmldump htokdump
    python -I -B tools/runtests.py "$FID" . tests/dom_checks
    python -I -B tools/runtests.py "$FID" . tests/htmltok_checks
    python -I -B -X utf8 tools/gen_golden.py
    python -I -B tools/runtests.py "$FID" . tests/htmltree_checks
    python -I -B -X utf8 tools/pagesuite.py            # Chrome: about a quarter of an hour
    python -I -B -X utf8 tools/pagesuite.py <a directory of the host's pages>
    # one page, with the first lines where the two part:
    python -I -B -X utf8 tools/htmldiff.py <page.html> --show=12
    # a page that asks what becomes of a token met before the html element
    # is made (the probe at the end of the page):
    FIDES_PROBE=end python -I -B -X utf8 tools/htmldiff.py <page.html>
    build/htokdump.exe <page.html>                    # the tokenizer's tokens

A test passes when its process exits 0. `fid test` is not used: it compiles
through C (another backend), refuses a test marked `@unsafe` and compiles
the `@ignore` ones too (December 17, 2026).

`astdiff.py` reads each file three ways. Node (V8) says whether it is
JavaScript at all: what V8 refuses, the parser must refuse. Where V8 reads
it, acorn's tree is the reference's, and the parser's must be the same, line
for line: the kind, the place (byte offsets, as acorn gives them), and the
node's own words. So the places are held too, with acorn's conventions
(what ESTree leaves to the tool): a statement's end is its semicolon's, a
method's function begins at its parenthesis, a template's element is the
text between its signs, an import's namespace specifier begins at its star.

To look at one file:

    build/parsedump.exe tests/lex/smoke.js script
    node tools/astref.js "<acorn.mjs>" tests/lex/smoke.js script

## What the comparison found in the parser (December 22, 2026)

The parser had never been run against a reference before that day. Each of
these was read wrongly and is cured:

- A plain `async function f() {}` came out without `async`: the statement
  list cleared the bit of a directive (1) on every statement after the
  prologue, and `async` is the bit 1 of a function. And `x = async function
  () {}` was refused: the expression's reader called the plain function's.
- `var a = 1; var a = 2;` was refused as a name declared twice; so was
  `{ a: 1, a: 2 }` (ES2015 took that error away; only `__proto__` written
  with a colon twice is one). Both in every page there is.
- A var beside the plain parameter of a catch was refused in strict code and
  in a block inside the catch: V8 reads both.
- An exported name looked for the binding of the name it gives, not of the
  local one (`export { aa as a }`), and `export { default as d } from "m"`
  was refused.
- A regular expression after `do ; while (0)` without a semicolon, and after
  `new`, was misread (the second as the pattern `e`): the token was read
  again from the start of the lexer's last token, which a look ahead put
  back had moved.
- A tagged template with an escape that is not valid was refused (it is
  allowed; the cooked text of that part is nothing).
- `super.x` was refused in a method of an object literal and of a class.
- The places of many nodes: import and export declarations, `throw`,
  `debugger` and a template (to the semicolon; from backtick to backtick),
  the value of a method (from the parenthesis), an import's namespace
  specifier (from the star).

And then the real files (npm's, 1,031 of them) and the questions each fault
led to found these, all cured the same day:

- The lexer's table of keywords had three faults that no comparison of
  tokens can see (a name is a name): `using` stood under 6 letters with 6
  written and `implements` under 11 with 11, so neither was ever matched,
  and `public` was not in the table. So `var implements = 1` was read in
  strict code, and no `using x = ...` declaration had ever been parsed (its
  reader asks the lexer for the word). `tools/lexwords.py` looks at the
  table now.
- A declaration as the one statement of another was read: `if (x) let y =
  1;`, `while (0) const y = 1;`, `for (;;) class C {}`, `label: class C {}`,
  and a function under a loop or a with (Annex B has it, in sloppy code,
  under an if or a label only). No valid file holds such a line; only a
  question asked by hand finds it.
- A `var` of a function expression was taken for one of the block around it,
  and `(function () { var d; }); const d = 1;` was refused.
- `import a * as ns from "m"` and `import , { b } from "m"` were read; the
  clause of import attributes (`with { type: "json" }`) was not; `import
  source x from "m"` (which Node 24 reads) was not; `import defer * as ns`
  (which Node 24 refuses) was; and `import.source("m")` was refused, its
  word gone over twice.
- Patterns: a default and a rest in the parameters of an arrow and in the
  bindings of a declaration; a reserved word as the key of a pattern; a
  private accessor declared as a pair; `\0` in strict code; an arrow's body
  in parentheses; `await` and `yield` in a conditional's alternate; a
  property whose value is in parentheses.
- using declarations, read for the first time: `using [a] = res()` is the
  assignment to `using[a]`, never a declaration with a pattern; the word
  written with an escape is the keyword; `await using` stands at the top
  level of a script too; a for-in binds none.

## Where the parser does not do as Node 24.10 does

Node is the reference; in these two places it is taken to be wrong, and the
parser does as acorn does or as the language says:

- `switch (1) { case 1: using x = res(); }`: Node refuses it; acorn reads
  it. The statements under a case are a list, as a block's are.
- `await 1;` at the top level of a script: Node's check reads it (it wraps a
  script in a function, where await is allowed); the language has `await` a
  name there, and the parser refuses it as acorn does.

And three where V8 and acorn differ and the parser follows V8: `if (x)
using y = res();` and the like (acorn reads them, V8 refuses), `using
instanceof x;` and `await using;` (acorn refuses them, V8 reads them), and
the name after `import source` (V8 keeps `get`, `set`, `of`, `async` and
`using` to itself there, against the proposal's grammar, my reading).

The comparison of tokens found none of this on its own: a difference is
seen only where the corpus holds the form. So each rule asked of Node is a
file of the corpus the day it is asked.

## The page's tree (December 22, 2026)

The HTML reader is the first module of the page layer: from a page's bytes
(UTF-8) it builds the document tree Chrome builds without running a script.
The tokenizer is `htmltok.fd` (WHATWG 13.2.5), the tree construction
`htmltree.fd` and `htmlmodes.fd` (13.2.6), the document `dom.fd`. Scripting
is enabled, as in a browser (so `noscript` is raw text), but no script runs:
the tree is the one before any script's doing. Nothing of the core is used:
the three build in a bare image as they do on the host (built on the host
only so far).

**The comparison.** `tools/chromedom.py` has the Chrome installed on the
host (nothing is downloaded) print a page's tree, a line a node;
`tools/htmldump.fd` prints the reader's tree in the same form;
`tools/htmldiff.py` compares them line for line. Both read one copy of the
page, with two lines more in its head: a policy's meta that allows no
script, and Chrome's probe (the script that writes the tree), which that
policy lets through. So the probe is part of the tree both sides read.

Where the probe goes matters. In the head (the usual place), its meta makes
the html and head elements before what follows the document type; a page
that asks what becomes of a token met before they are made (a comment, an
end tag) is then asked wrong. For such a page the probe goes at the end
(`FIDES_PROBE=end`): a frameset or a template left open swallows a probe
placed there, so those pages keep it in the head.

On December 22, 2026, in the evening, every page compared is Chrome's, a
line for a line: 650 pages, 132,903 lines.

- 28 rule pages written by hand (`tests/page/`): comments in every form,
  entities, lists, tables, forms, framesets, templates, ruby, MathML, SVG,
  unclosed elements, text nodes.
- 161 document types (`tools/gen_doctypes.py`): the quirks mode of each,
  read from the `document` line.
- 346 probe pages (`tools/gen_pageprobes.py`): each one question asked of
  Chrome the day a difference showed one — a select in a table, raw text, a
  token met before the html element, the end of the file met in each mode,
  a camelCased name of SVG, a template in the head.
- 17 synthetic pages: 2,100 elements in 15 forms (they found the dump's
  fault, below) and 2,100 repetitions of five other forms.
- 115 pages of HTML installed on the host by npm (58,893 lines): the
  pages of npm's and lighthouse's documentation and tools.

`tools/pagesuite.py` runs the first three and the directories named to it.

**What the comparison found.** The reader was compared with Chrome for the
first time that day. Each of these is cured:

- The tokenizer: a comment's `<` and `<!` were lost in two of its states;
  in raw text a `<` before a letter was taken for an end tag; a script
  double-escaped (`<<script>` inside a script) lost characters; an
  attribute of a name the tag already had was dropped after MathML had
  renamed it (the first is kept, as in Chrome: dropped at once).
- The document's type: no document type was not quirks; the public
  identifiers of the first days were fifteen the standard names and Chrome
  does not know: the list is Chrome's now (42, measured).
- A text node is not made longer by what follows an element in the tree,
  but is by what follows tags that made no node between (as `</html>`):
  Chrome's rule, measured.
- Lists: `</dd>` after `<dt>` emptied the stack of open elements (the
  exception of the implied end tags was looked for by the wrong name).
- The active formatting elements: the adoption agency looked for an entry
  that was on the list but no more on the stack, and left it on the list.
- Ruby: the rule was a simplification; Chrome's generates the implied end
  tags (except `rtc` for `rp` and `rt`) and pops nothing.
- A template's end tag was missing in two modes.
- A select: the rules were the standard's old ones. Chrome processes in a
  select any tag but `select` and `input` by the rules of "in body" (an
  `option` or an `optgroup` end tag too); only `input` closes it; a
  `select` in a `select` closes it. In a table, a tag of the table's
  structure closes the select, a `table` only when the select stands
  directly in the table's own structure.
- Tables: the table scope stopped at a cell; `<tr>` cleared to the row and
  not to the table body; a `<table>` in a table did not close the open
  one; a closed cell did not set the mode back.
- Before the html element: a comment between the document type and the
  `<html>` tag was dropped (the page of esbuild's bundle analyzer); the
  end tags of every name but `head` made the html element where Chrome lets
  only `html`, `head`, `body` and `br` make it; the white space that leads
  a run of characters was kept (` \n x` gave body ` \n x`, Chrome `x`).
- Before the head: on `</head>` the builder's head pointer was given the
  *name* of the head and not the element, and a `<meta>` after `</html>`
  was appended "into" a word of the table of names: memory corruption, and
  the rest of the page lost.
- After the head: an end tag was ignored; `</html>` there lost the body and
  all that followed; `</br>` there lost the br. Chrome: `html`, `body` and
  `br` open the body and are handled again; any other end tag is ignored.
- After the body: a comment after `</html>` went under `html`; Chrome puts
  it in the document. After `</body>` it goes under `html` (the reader was
  right). After a frameset's `</html>`: the document, and a character
  after it is ignored.
- `</body>` was given to the rules 201 times (a guard stopped the loop);
  and `</html>` with a template open closed the template: Chrome ignores
  it, a template stopping the scope.
- The end of the file in the head, before the head or after it: the body
  is made, as in Chrome (a page that is one script in its head ends with
  an empty body).
- **A name compared with the text store.** `ht_name_ieq`, by which an end
  tag of foreign content finds its element, read the units of the two
  names from the store of text at the names' offsets in the table of
  names. It matched by what the page held there: most pages hold zeros at
  both (the names match), and the page of lighthouse's templates, with 693
  to 724 characters before its svg, did not: its `clipPath` stayed open.
- The dump itself died on a page of 2,100 elements: the compiler's run
  time reads past a short heap string (under "Rules of the compiler").

**Where the reader follows Chrome and not the standard's text.** Measured
on December 22, 2026, with the Chrome installed on the host:

- A construct `<?name …` is a processing-instruction node; the standard
  makes a comment of it. The reader makes a comment whose text begins with
  `?`; the dump prints Chrome's form.
- A second `<head>` start tag is ignored in the head and after it.
- A comment after `</html>` is a child of the document.
- The end of the file makes the html element, the head and the body that
  the document lacks (a frameset excepted).

**What is not held.** The comparison sees what the corpus holds: a form no
page of it has is not asked. Limited quirks shows in no tree (Chrome's
`compatMode` says `CSS1Compat` there as with no quirks): the document types
that make it are compared by their `document` line only. The bytes are read
as UTF-8; no other encoding is looked for. An XML document is not held.
The real pages are the 115 of HTML that npm installed on this host; the
rest of the web is not asked. Nothing of the cascade or of layout is
written: a page's style is not read yet.

## Rules of the compiler, learned the hard way

With the pinned `fid.exe` (0.8.9-unstable, November 30):

- A module is looked for from the directory of the ROOT main file, not of
  the file that names it (`use uni;` in `tests/x.fd` resolves `uni.fd` only
  when the root file is in `engine/`); the separator is `::` (`use tests::check;`).
- Modules that import one another in a ring see nothing of one another: the
  compiler says "cyclic import detected … skipping" and goes on, and every
  name of the ring is then undefined. No switch cures it. So the parser's
  six parts, which call one another as a recursive-descent parser's must,
  are one file (`parse.fd`), and what they all need (`parsebase`,
  `parsescope`, `ast`, `names`) imports none of them.
- An array literal of structs crashes at its first use; inside a struct
  literal it is taken for an i64. Use `Vec` with push, or raw memory.
- A `match` whose arms are named constants takes its first arm every time:
  literals, or an if-chain.
- `p_mem_read64` and the like compile on the host and die with "Illegal
  instruction": typed pointers (`*mut u8`, `*mut i64`) in an `unsafe` block.
- `p_malloc`, `p_free`, `p_f64_to_bits`, `p_f64_from_bits`, `p_float_to_str`,
  `p_str_to_float` are builtins; `float_to_str` never writes an exponent and
  is not always rounded right (the printing of doubles is the engine's own).
- A private function of a module whose name is a builtin's (`p_free`) hides
  the builtin for every module: private names of the module level are one
  namespace program-wide. Prefix them with the module's (`ps_`, `nm_`, …).
- No `>>>` (the lexer of Fid stops): `as u32`, then `>>`.
- `-9223372036854775808` as a literal overflows: `-9223372036854775807 - 1`.
- A function marked `@unsafe` is called inside `unsafe { }`, unless its
  caller is `@unsafe` too.
- Checked arithmetic on i64 panics on overflow: `@wrapping fn` where the
  bits are to wrap (a hash, 32-bit code).
- A block arm of a `match` gives void; `e is Some` parses, `e is V::Num` does not.
- A `val` cannot be assigned to again, not even in the branch of an `if`:
  `var` where a branch gives it its value.
- The fields of a struct are separated by commas, not semicolons.
- A function's parameter taken as `&mut p.ast` cannot be read in the same
  statement (`ps_foo(&mut p.ast, n_a(&p.ast, x))`): copy what is read into a
  local first.
- A bare image has no core: no `println`, no `str_len`. The tests and the
  tools print; the core modules do not.
- A tool reads a file with `read_file(path)` through `tools/toolio.fd`
  (`read_bytes`: the bytes in a block, `toolio_len()`: how many). With the
  compiler pinned in the morning of December 22, 2026 that read corrupted
  memory for a file with a character beyond ASCII, and the tools read
  `p_file_read_bytes(path)` instead, a `Vec<i64>`: with the compiler of
  02:33 the two read the same bytes on six files, three with such
  characters, and the Vec costs eight bytes a byte, grown by doubling (a
  page of 50 KB carved 1.58 MB of the heap, measured under gdb).
- A string with a character beyond ASCII is not printed by the tools: both
  sides write it as `\uXXXX` (`units_json`, `json_text`, `astref.js`'s `esc`).
- The run time of the host asks a string's length (`str_len`) by a read 16
  bytes past the string's pointer, a check for a small Vec. A counted heap
  string of at most six bytes has no sixteenth byte in its block: the read
  is past the block, harmless until the block is the last of a chunk of the
  heap, then "Invalid memory access". A digit's string from
  `StringBuilder::to_str()` made it on a page of 2,100 elements (December
  22, 2026, an afternoon). The tools write numbers digit by digit into
  their `Vec` (`pagedump.fd`'s `put_int`); a line's own string is never
  shorter than nine bytes.
- A `StringBuilder` is not given back: its 64-byte buffer and the string it
  makes stay in the heap when it goes out of scope (128 bytes a line in the
  first dump). Nothing in a loop makes one.
- `d_text_room(d, n)` of `dom.fd` makes room and says where; the caller adds
  `n` to `d.tn` itself, and reads `d.text` only after it (the store may
  have moved).
- A bare build has no optimizer, and the kernel's and a ring-3 program's
  arithmetic is exact to the bit as the host's is (the probes of Phase 0).

## Rules of the work

- Nothing is downloaded. Node, installed, is the reference for what
  JavaScript does; Chrome and Edge, installed, for how a page looks.
- Nothing is committed unless the user asks.
- Each module is proven on the host before the next is begun: its unit
  tests, and a differential test against Node where there is one to make.
- An expectation is asked of the reference, never remembered: twice on
  December 17, 2026 an expectation of Unicode written from memory was wrong,
  and on December 22 one of what V8 allows of names declared twice (a
  function declared in a block beside a var: V8 refuses it in sloppy code
  too). A rule of the language is written into the corpus the day it is
  asked, as a file the name of which states it.
- The comparison tool is not trusted either: on December 22, 2026 the first
  differences it showed were its own (a node it did not walk into, a place
  it counted in bytes for a file read in code points).
- A probe of a moment is not trusted either: on December 22, 2026 a probe
  asked Node of a script on its standard input, `node --check` says nothing
  of such a file, and a column of verdicts was "ok" by that. Node is asked
  of a file (a module of a `.mjs`, a script of a `.js`), as
  `tools/nodepos.js` does.
- What a valid file can never hold is not found by comparing files: a
  declaration where none may stand, a word written wrongly in a table. These
  are asked one by one of Node, of acorn and of the parser, and the rule
  that comes of it is a file of the corpus.
- The table of the lexer is text compared with a length written by hand:
  `tools/lexwords.py` at every change of it (three faults stood there from
  the day it was written).

# engine

> December 26, 2026: today's sites are shown by WebKit, run as a Linux program;
> `fidesweb.c` is our host for it (`viewtest.c` and `test.html` try it on a
> Linux), described in `docs/architecture.md`, section 10. What follows is about
> our own engine, which the browser does not use: secure mode has the small one
> of `services/pages/`.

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
- **The style: which rules an element meets** (the cascade's first three
  parts: the tokenizer, the selectors, the rules; December 22–23, 2026):
  written and proven on the host against Chrome 158. On every element of a
  page the engine says which of the page's style rules the element meets,
  and its list is Chrome's on the 115 pages of npm (23,893 elements), on 24
  pages of much style (17,909 elements) and on 26 of 27 pages where each one
  asks a question of Chrome (the 27th asks of a `pattern`, which needs
  regular expressions). What the comparison found is listed below ("The
  style").
- **The values: begun** (December 23, 2026). `cssprops.fd` is the table
  of properties measured from Chrome: 480 longhands with their initial
  values and what a value set on a parent makes in the child, 214
  shorthands with the longhands each sets. `tools/chromedom.py --styles`
  prints, on the line of every element, the computed values of the
  properties the text needs. Nothing is computed by the engine yet: no
  value is read, no rule wins.
- **Not written yet:** the values themselves (a declaration's value, what
  a property computes to on an element, what it inherits) and the boxes.
  Their reference is here: `tools/chromedom.py` has the Chrome installed on the
  host, headless, print a page's tree of nodes and, with `--boxes`, the
  place and size of every element's box with the computed styles that decide
  it, and of every line of text. Its first page (December 22, 2026, one
  written by hand): `div` at 8,8 210x96, `b` at 51.25,13 42.67x17, the lines
  of a `p` at 13,47 and 13,65. The modules to come (the values, the boxes)
  are to write the same lines from their tree, and `tools/htmldiff.py` to
  compare them within a stated tolerance.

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
| `tools/chromedom.py` | the page layer's reference: headless Chrome (installed on the host; nothing is downloaded) prints a page's tree of nodes, with `--rules` the style rules of the page and, on the line of every element, those it meets, and, with `--boxes`, every element's box and every line of text, a line a node. Chrome is told to resolve no name |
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
| `tools/htmldiff.py` | the comparison with Chrome: both sides read one copy of the page (with a policy's meta and Chrome's probe in it, and no address that could ask the network) |
| `tools/gen_doctypes.py`, `tools/gen_pageprobes.py` | the corpus's document types and probe pages, written under `build/` |
| `tools/pagesuite.py` | the corpus against Chrome in one command (and the directories named to it) |
| `tools/gen_golden.py` | compares the corpus once more and keeps Chrome's lines as `tests/page_golden.fd` |
| `csstok.fd` | the tokenizer of CSS (CSS Syntax 3): tokens in an arena of code units (`CT_*`), a number's flags (an integer, a sign written) |
| `csswords.fd` | the words of style the reader knows by name (the names of properties, of pseudo-classes and pseudo-elements, of at-rules, of types of an input), generated: do not edit (`tools/gen_csswords.py`) |
| `cssbase.fd` | the records of a sheet: the sheet, a rule (`RU_*`: its kind, its selectors, its declarations, its parent and its children), a selector and its weight (`SE_*`, `SS_*`), a declaration (`SD_*`), the pseudo-classes (`PC_*`) |
| `csssel.fd` | selectors: read (`sl_*`: a compound, a list, An+B, an attribute, a pseudo-class with its argument) and matched against an element (`sl_match`), with what the form asks (validity, the range, the step, the option chosen, `:default`) |
| `cssparse.fd` | the rules of a sheet (`sheet_rules`): style rules, the rules nested in them, groups (`@media`, `@supports`, `@layer`), the other at-rules, declarations; a list with one selector not valid is none |
| `tools/cssdump.fd` | what the reader makes of a sheet: its tokens, or its rules with their selectors and declarations |
| `tools/cssmatch.fd` | which rules of a page each element meets, numbered as Chrome numbers them: the page's sheets are its style elements, its links and what they import |
| `tools/cssdiff.py` | the comparison with Chrome (`chromedom.py --rules`): element by element, rule by rule |
| `tools/gen_cssprobes.py` | 27 pages, each one question asked of Chrome (written under `build/css-probe/`, with the sheets they link and import) |
| `tools/gen_cssgolden.py` | asks Chrome every selector of the probe lists, one page each, and keeps the answers as `tests/css_golden.fd` with the pages in `tests/css/` |
| `tests/css_checks.fd` | the tokenizer, An+B, the selectors Chrome keeps and drops, the weight of a selector, how the rules nest, and which elements meet which rules on three pages, with no Chrome there |
| `cssprops.fd` | the properties of style as Chrome knows them (480: their names, their initial values, whether a value set on a parent is the child's; 214 shorthands and the longhands each sets), generated: do not edit (`tools/gen_cssprops.py`, which asks Chrome in one page) |
| `tools/gen_cssprops.py` | the survey of the properties and the generator of `cssprops.fd` (the raw answers in `build/css-props.json`) |
| `tests/cssprops_checks.fd` | the table is whole (a name, a mark and an initial value for every property), and what was measured of a few is as Chrome said it |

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

    # the style: which rules an element meets, against Chrome's
    python -I -B -X utf8 tools/gen_csswords.py        # after a change of its lists
    python -I -B -X utf8 tools/gen_cssprobes.py       # the 27 pages under build/css-probe/
    python -I -B tools/buildtool.py "$FID" . cssmatch cssdump
    python -I -B -X utf8 tools/cssdiff.py build/css-probe          # 26 of 27 (pattern: not held)
    python -I -B -X utf8 tools/cssdiff.py <a directory of pages> --show=6
    build/cssdump.exe <sheet.css> rules               # the rules (tokens alone: no word)
    python -I -B -X utf8 tools/gen_cssgolden.py       # Chrome: every selector, one page each (about six minutes)
    python -I -B tools/runtests.py "$FID" . tests/css_checks

    # the values: the table of properties asked of Chrome (one page), and its test
    python -I -B -X utf8 tools/gen_cssprops.py
    python -I -B tools/runtests.py "$FID" . tests/cssprops_checks
    python -I -B -X utf8 tools/chromedom.py <page.html> <out lines> --styles   # computed values, as Chrome prints them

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
rest of the web is not asked. The style is the next section; layout is not
written.

## The style: which rules an element meets (December 22–23, 2026)

The first three parts of the cascade: the tokenizer of CSS (`csstok.fd`),
the selectors (`csssel.fd`) and the rules of a sheet (`cssparse.fd`). What
is compared is what a page's style comes to for an element before any value
is read: on every element, which of the page's style rules it meets.

**The comparison.** Both sides read the copy the tree's comparison reads
(`tools/htmldiff.py`), Chrome's probe in it told to collect the rules: the
style rules of the page's sheets in the order Chrome holds them (a sheet
where its `@import` stands, the rules nested in a style rule after it, the
rules of a group inside it), and on the line of every element the rules it
meets (`matches()`). `build/cssmatch.exe` says the same from the engine's
reading and numbers the rules as Chrome does; `tools/cssdiff.py` compares
the two lists of rules and then every element's. A selector with a
pseudo-element stands, on both sides, for the element it comes from. A
group's condition is not asked of: a rule within `@media print` is compared
as it is.

**The copy has no address that could ask the network.** Chrome is told to
resolve no name (`--host-resolver-rules=MAP * ~NOTFOUND`), and in the copy
`http://` and `https://` are `xxxx://` and `xxxxx://`, an address written
without its scheme (`="//host/x.css"`) loses its two slashes: the same
number of bytes, so that the engine's side makes the same change in place
(`tests/htmltree_checks.fd`). Without it a page read from a file waits for a
machine of that name and is dumped half parsed, at random: one page gave 69
elements three times and 1,081 once (December 23, 2026). The page's bytes
only: the probe's own text holds the addresses of the namespaces. A text
that held an address is compared dead on both sides.

**The sets.** 27 pages written to ask Chrome one question each
(`tools/gen_cssprobes.py`): the pseudo-elements and their arguments, the
pseudo-classes Chrome keeps and those it drops, An+B in every form written,
attributes and namespaces, a stage of forms (validity, the range, the step,
what is read-write, the option chosen, `:default`), sheets (a style element
of HTML and of SVG, links of every `rel` and `type`, `@import` in its forms
and from a file that imports another), and forms a page can never hold
(each one followed by a rule `div`, to tell a selector dropped from a block
left open). The 115 pages of HTML that npm installed on the host. And 24
real pages chosen for how much style they hold (the largest 3,640 elements;
kept outside the repository under neutral names, and their lines under
`build/` are removed after a run). For a question about one selector Chrome
is asked with that selector alone in a page, its rule followed by a rule
`div` (`tools/gen_cssgolden.py`): with more than one, a block left open by
one takes those after it with it.

**Result:** 26 of the 27 pages (the 27th asks of a `pattern`: below), the
115 pages (23,893 elements) and the 24 pages (17,909 elements): no element
meets another rule than in Chrome. `tests/css_checks.fd` holds the reader
to it with no Chrome there (7 tests): the tokenizer, An+B, 577 selectors
each asked of Chrome alone, the weight of a selector, how the rules nest,
and the elements of three pages against Chrome's lines
(`tests/css_golden.fd`). The tests found two faults the pages had not
reached: `n+-1` and its like were read as valid, and `:is()`, `:not()` and
`:has()` were weighed with a class more than Chrome weighs them.

**What the comparison found.** All measured on Chrome 158.0.8127.90:

- After the pseudo-element of a scroll bar (`::-webkit-scrollbar`,
  `-button`, `-thumb`, `-track`, `-track-piece`, `-corner`,
  `::-webkit-resizer`) and only after it, pseudo-classes may come
  (`hover`, `active`, `horizontal`, `vertical`, `enabled`, `disabled`,
  `window-inactive`, as many as written; `:is()` and `:where()` with nothing
  kept of what they hold); `:focus`, `:not()`, `:nth-child()`, a second
  pseudo-element or a type after it make the selector not valid.
- Chrome 158 drops `:target-within`, `:blank`, `:nth-col()`,
  `:nth-last-col()`, `:deferred`, `:invisible`, `:rendered`, `:bottom`,
  `:top`; it keeps `:current`, `:past`, `:future`, `:playing`, `:paused`,
  `:seeking`, `:buffering`, `:stalled`, `:muted`, `:volume-locked`,
  `:focus-within`, `:open`, `:user-valid`, `:autofill`.
- `::part()` takes one or more names; `::slotted()` exactly one compound
  selector; `::cue` alone or a list of names and `*`; `::highlight` and the
  `::view-transition-*` one name or `*`; `::selection`, `::placeholder`,
  `::backdrop`, `::file-selector-button`, `::marker` are written bare.
- `:has(::before)`, `:not(::before)` are not valid; `:is(::before)`,
  `:where(::before, p::after)` are `:is()`, `:where()`; `:is(div, > p)` is
  `:is(div)`.
- An+B: `+n`, `+N`, `+n-3`, `+n+1` are valid (a `+` before a name is a
  delimiter, not a signed dimension); every form in parentheses
  (`((2n+1))`, `(odd)`) is not; `+odd`, `+-n` are not. After a sign, in the
  word (`n-`) or alone (`n+`), the number is written without a sign of its
  own: `n+-1`, `n- -3`, `2n + +1` are not valid. In `of S` a list is
  allowed, a combinator is not, `&` is the rule's selector, a pseudo-element
  is allowed.
- **The weight of a selector** (asked of Chrome on December 23 with two
  rules and which one wins, one page each): `:is()`, `:not()`, `:has()` and
  `:-webkit-any()` weigh as the heaviest selector of their list and the
  pseudo-class itself is no class (`:is(#a)` is 1.0.0, `:is(:is(#a))` too);
  `:where()` weighs nothing; `:nth-child(An+B of S)` is a class and the
  list's weight (`p:nth-child(2 of #w > *)` is 1.1.1); `:nth-child(2n+1)`
  alone is a class. Which rule wins is seen by no comparison of rules that
  match: it is for the values to hold.
- `:dir()` takes any name (`:dir(er)` is valid and meets nothing); `:dir()`
  and `:lang()` allow white space within.
- In an attribute selector a flag is written once (`i I` is not valid), a
  comment may stand between the value and the flag; `[|lang]` and `[*|href]`
  are valid and `[|lang]` meets what `[lang]` meets.
- The form: `:valid` meets a `button` with no type or `type=submit` and an
  `input type=submit`; the other buttons meet neither valid nor invalid;
  `:default` meets the first button that sends, in each form, disabled or
  not, and an option only with `selected` written; `:checked` on an option
  is the option chosen (in a select of one, the first not disabled);
  `:in-range` and `:out-of-range` are for every field of number, range,
  date, time, month, week and datetime-local, a range being 0 to 100 by
  default; a value not on the step is neither in range nor out of range,
  and is valid; a number field whose value is not a
  number holds nothing; `:read-write` is for text, search, url, email,
  password, number and the dates, not color, not range; `:placeholder-shown`
  needs an empty value.
- Sheets: a `<style>` is a sheet when its type is absent or exactly
  `text/css` (any case), not `text/css; charset=utf-8`; a `<style>` in an
  SVG is a sheet of the document; a link is loaded when a word of its `rel`
  is `stylesheet` (any case) and its type's essence is `text/css` or empty;
  a link with a `disabled` attribute is not loaded (a `<style disabled>` is
  a sheet); an `@import` at the head of a sheet is followed (a string,
  `url("…")`, `url(x.css)`), an import after a rule is ignored,
  `@import supports(…) url(…)` is not loaded; what an imported file imports
  is found beside that file.
- **The run time's `str_len` killed the matcher at random** on one of the 24
  pages (under "Rules of the compiler").

**What is not held.** `pattern`: the pattern of a field is a regular
expression, which the engine does not have yet (4 elements of the page of
patterns meet `:invalid` in Chrome and not in the engine; the test says so
and does not count it). `@namespace` is not read. The styles in a template's
content are not sheets, as in Chrome. `:horizontal`, `:vertical` and
`:window-inactive` never meet (nothing of a scroll bar or of a window is
known yet). The min and max of a date are not compared (a date is treated as
empty for the range). `:has()` is matched again for every element that
asks for it (its answer is not kept from one to the next). No value is
read: nothing is computed, and whether a rule stands in a group whose
condition holds (`@media print`, `@supports`, a layer) is not asked — the
comparison is of the selectors only, as `matches()` asks of them.

**The table of properties** (`cssprops.fd`, December 23, 2026). Asked of
Chrome in one page (`tools/gen_cssprops.py`):

- 480 longhands: what `getComputedStyle` enumerates by index (its own
  keys are 1,230: the camelCase forms and the shorthands besides). The
  initial values are read of the element that has `all: initial` itself,
  not of its child (a div is `display: block` by Chrome's own sheet: the
  test caught that).
- Inheritance: a value of a list of candidates is set on a parent; the
  question is asked only when it changed the parent's computed value; the
  property is marked inherited when the child's value changed with it (101
  measured so, `color`, the fonts, the text, `cursor`, `direction`,
  `visibility`, the lists, the table's, the SVG's…), not inherited when it
  did not (290), and `?` when no value of the list changed the parent's
  (89: a border's width while its style is none, the animations, the
  transitions, `white-space-collapse`…: the list has no value for them).
- 214 shorthands (the names set in a style that are no longhand: the
  logical and the `-webkit-` ones among them) with the longhands that any
  value of the list changes, physical and logical both (`border` changes
  24, `font` 4: `font-family`, `font-size`, `font-style`, `font-weight`),
  and the value that changed the most. `all` is left out.
- `white-space` is not among the 480: Chrome 158 holds `white-space-collapse`
  and `text-wrap-mode` as the longhands (`white-space` is their shorthand).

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
  bytes past the string's pointer, a check for a small Vec; two strings
  compared with `==` are looked at the same way first. A counted heap string
  (one of `str_from_bytes`, of a joining, of `read_file`) of less than 16
  bytes has no sixteenth byte in its block: the read is past the block,
  harmless until the block is the last of a chunk of the heap, then
  "Invalid memory access" — at random, from one run to the next on the same
  file (December 22 on a page of 2,100 elements, a digit's string from
  `StringBuilder::to_str()`; December 23 on one of the 24 pages of style,
  six runs of six and then none: a `rel="icon"`, an imported sheet's name
  of 12 letters, a directory of 10). The tools write numbers digit by digit
  into their `Vec` (`pagedump.fd`'s `put_int`), ask the length of a string
  of the heap through `tools/toolio.fd`'s `slen` (the count kept in the
  string's header), and compare bytes, not strings, in a loop.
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
- A question asked of the reference is not trusted either: on December 23,
  2026 four of eleven questions on a selector's weight (two rules and which
  one wins) named an id or a class that no element had, and the answer
  "the second wins" said nothing. A question is written so that both its
  rules are known to match, and what each answer would mean is written
  before it is asked.
- What a valid file can never hold is not found by comparing files: a
  declaration where none may stand, a word written wrongly in a table. These
  are asked one by one of Node, of acorn and of the parser, and the rule
  that comes of it is a file of the corpus.
- The table of the lexer is text compared with a length written by hand:
  `tools/lexwords.py` at every change of it (three faults stood there from
  the day it was written).

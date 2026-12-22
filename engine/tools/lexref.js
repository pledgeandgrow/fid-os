// engine/tools/lexref.js — what the reference (acorn, installed on the host
// by other software; its path is given: nothing is downloaded or copied)
// makes of a source file. Two files are written: the tokens, a line a token,
// in the form engine/tools/lexdump.fd writes too; and the hints that say
// where acorn had the lexer read a pattern (r <offset>) or the tail of a
// template (t <offset>). The hints file begins with "ok", or with
// "bad <offset> <start of the token acorn was reading>" when acorn stopped
// at an error there, followed by "msg <its message>".
//
//   node engine/tools/lexref.js <acorn.mjs> <source.js> <tokens out> <hints out> [script|module] [parse|tokenizer]
//
// parse (the usual): acorn's PARSER reads the file, so the places where a
// pattern or a template tail begins are the grammar's own. tokenizer: the
// tokenizer alone reads it (tools/lexdiff.py asks it where a LEXICAL error
// is; the file need not be a program).
//
// The form of a line:
//   <start> <end> <kind> <flags> <value>
// start and end are byte offsets in the UTF-8 source; kind is a name (name,
// num, string, regexp, private, template, invalidTemplate, eof), a keyword,
// or a punctuator as it is written; flags: n (a line terminator comes
// before the token), e (an identifier that has a Unicode escape); value: an
// identifier's text with its escapes read, a number's text as written, a
// string's text in JSON, a pattern's pattern and flags in JSON, a
// template's cooked and raw text in JSON.
// (acorn's parser types a keyword that follows a dot as a name: a way of
// classifying, not a boundary; tools/lexdiff.py takes the two as one.)
import { pathToFileURL } from 'node:url';
import { readFileSync, writeFileSync } from 'node:fs';

const [acornPath, srcPath, outPath, hintsPath, mode = 'script', how = 'parse'] = process.argv.slice(2);
if (!acornPath || !srcPath || !outPath || !hintsPath) {
  console.error('usage: node lexref.js <acorn.mjs> <source.js> <tokens out> <hints out> [script|module] [parse|tokenizer]');
  process.exit(2);
}
const acorn = await import(pathToFileURL(acornPath).href);
const text = readFileSync(srcPath, 'utf8');
const tt = acorn.tokTypes;

// byte offsets from UTF-16 indexes. By code points: a character past the
// BMP is two indexes and four bytes (by indexes it was counted six: December
// 18, 2026, the end of `𝒳` and of a string holding an emoji were 2 too far)
const u16ToByte = new Int32Array(text.length + 1);
let b = 0;
for (let i = 0; i < text.length; ) {
  const cp = text.codePointAt(i);
  const width = cp > 0xFFFF ? 2 : 1;
  u16ToByte[i] = b;
  b += Buffer.byteLength(String.fromCodePoint(cp), 'utf8');
  // the index of the low surrogate is inside its character: where the character begins
  for (let k = 1; k < width; k++) u16ToByte[i + k] = u16ToByte[i];
  i += width;
}
u16ToByte[text.length] = b;
const byteOf = (i) => u16ToByte[Math.max(0, Math.min(i, text.length))];

// A character beyond ASCII as an escape (\uXXXX): engine/tools/lexdump.fd
// writes the same, as the native runtime of the host's compiler dies on
// some strings that hold such characters (December 22, 2026)
const esc = (s) => s.replace(/[\u0080-\uFFFF]/g, (c) => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));
const j = (s) => esc(JSON.stringify(s));

const LINE_BREAK = /[\n\r\u2028\u2029]/;
const out = [];
const hints = [];
let prevEnd = 0;
let lastBraceEnd = -2;        // the end (UTF-16 index) of the last token when it was a }

function onToken(tok) {
  const start = tok.start;
  const end = tok.end;
  const type = tok.type;
  const value = tok.value;
  const s = byteOf(start);
  const e = byteOf(end);
  const slice = text.slice(start, end);
  let kind;
  let v = '';
  if (type.keyword) {
    kind = type.keyword;
    v = value;
  } else if (type === tt.name) {
    kind = 'name';
    v = esc(value);
  } else if (type === tt.num) {
    kind = 'num';
    v = slice;
  } else if (type === tt.string) {
    kind = 'string';
    v = j(value);
  } else if (type === tt.regexp) {
    kind = 'regexp';
    v = j(value.pattern) + ' ' + j(value.flags);
    hints.push('r ' + s);
  } else if (type === tt.privateId) {
    kind = 'private';
    v = esc(value);
  } else if (type === tt.template) {
    kind = 'template';
    v = j(value) + ' ' + j(slice);
    if (lastBraceEnd === start) {
      hints.push('t ' + byteOf(start - 1));
    }
  } else if (type === tt.invalidTemplate) {
    kind = 'invalidTemplate';
    v = j(slice);
    if (lastBraceEnd === start) {
      hints.push('t ' + byteOf(start - 1));
    }
  } else if (type === tt.eof) {
    kind = 'eof';
  } else {
    kind = slice;
  }
  let flags = '';
  if (LINE_BREAK.test(text.slice(prevEnd, start))) flags += 'n';
  if ((type === tt.name || type.keyword) && slice.includes('\\')) flags += 'e';
  out.push(`${s} ${e} ${kind}${flags ? ' ' + flags : ''}${v ? ' ' + v : ''}`);
  prevEnd = end;
  lastBraceEnd = (slice === '}') ? end : -2;
}

let status = 'ok';
let message = '';
let errStart = -1;           // where the token acorn was reading begins (-1: not known)
try {
  if (how === 'tokenizer') {
    // acorn's tokenizer is moved by next() and read from its fields
    const tk = acorn.tokenizer(text, { ecmaVersion: 'latest' });
    for (;;) {
      try {
        tk.next();
      } catch (err) {
        status = 'bad ' + byteOf(typeof err.pos === 'number' ? err.pos : 0) + ' ' + byteOf(tk.start);
        message = err.message;
        errStart = byteOf(tk.start);
        break;
      }
      onToken({ start: tk.start, end: tk.end, type: tk.type, value: tk.value });
      if (tk.type === tt.eof) break;
    }
  } else {
    acorn.parse(text, { ecmaVersion: 'latest', sourceType: mode === 'module' ? 'module' : 'script', onToken });
  }
} catch (err) {
  status = 'bad ' + byteOf(typeof err.pos === 'number' ? err.pos : 0) + ' -1';
  message = err.message;
  // An escape not valid in the tail of an untagged template: acorn's parser
  // stops on the tail's token before it is given, so the hint of the tail is
  // still wanted (the lexer reads the tail the same way and flags it)
  if (/^Bad escape sequence in untagged template/.test(message) && typeof err.pos === 'number'
      && lastBraceEnd === err.pos) {
    hints.push('t ' + byteOf(err.pos - 1));
  }
}
if (errStart >= 0) {
  // the token acorn was reading when it stopped: for the lexer to read it the same way
  if (text[errStart] === '/') hints.push('r ' + errStart);
  if (/^Unterminated template/.test(message) && lastBraceEnd >= 0 && byteOf(lastBraceEnd) === errStart) {
    hints.push('t ' + (errStart - 1));
  }
}
if (process.env.LEXREF_DEBUG) console.error('acorn: ' + message);
writeFileSync(outPath, out.join('\n') + (out.length ? '\n' : ''), 'utf8');
writeFileSync(hintsPath, status + '\n' + (message ? 'msg ' + message + '\n' : '') + hints.join('\n') + (hints.length ? '\n' : ''), 'utf8');

// engine/tools/astref.js — what the reference (acorn, installed on the host
// by other software; its path is given: nothing is downloaded or copied)
// makes of a source file, as a tree: a line a node, in the form
// engine/tools/parsedump.fd writes, for tools/astdiff.py.
//
//   node engine/tools/astref.js <acorn.mjs> <source.js> [script|module]
//
// The form of a line:
//   <depth> <type> <start> <end> <what is the node's own: name=..., op=..., and its words>
// The children follow, each one deeper, in one order for a type (the order
// of tools/parsedump.fd). What ESTree writes as a wrapper has no line:
// a ChainExpression is its expression. An empty place of an array is a line
// "Hole" at its comma.
// When acorn cannot parse the file: one line, "error <place> <message>".
import { pathToFileURL } from 'node:url';
import { readFileSync } from 'node:fs';

const [acornPath, srcPath, mode = 'script'] = process.argv.slice(2);
if (!acornPath || !srcPath) {
  console.error('usage: node astref.js <acorn.mjs> <source.js> [script|module]');
  process.exit(2);
}
const acorn = await import(pathToFileURL(acornPath).href);
const text = readFileSync(srcPath).toString('utf8');
const tt = acorn.tokTypes;

// byte offsets from UTF-16 indexes (a character beyond the BMP is two
// indexes, both of where it begins: as tools/lexref.js has it)
const u16ToByte = new Int32Array(text.length + 1);
let b = 0;
for (let i = 0; i < text.length; ) {
  const cp = text.codePointAt(i);
  const width = cp > 0xFFFF ? 2 : 1;
  u16ToByte[i] = b;
  b += Buffer.byteLength(String.fromCodePoint(cp), 'utf8');
  for (let k = 1; k < width; k++) u16ToByte[i + k] = u16ToByte[i];
  i += width;
}
u16ToByte[text.length] = b;
const byteOf = (i) => u16ToByte[Math.max(0, Math.min(i, text.length))];

// every token of the file as the parser read it (for the commas of the empty places of arrays)
const tokens = [];
let ast;
try {
  ast = acorn.parse(text, {
    ecmaVersion: 'latest',
    sourceType: mode === 'module' ? 'module' : 'script',
    onToken(tok) { tokens.push({ start: tok.start, end: tok.end, type: tok.type }); },
  });
} catch (err) {
  const pos = typeof err.pos === 'number' ? err.pos : 0;
  console.log('error ' + byteOf(pos) + ' ' + String(err.message).replace(/\s+/g, ' '));
  process.exit(0);
}

const out = [];

// The first token that begins at or after a place
function tokenAt(pos) {
  let lo = 0;
  let hi = tokens.length;
  while (lo < hi) {
    const mid = (lo + hi) >> 1;
    if (tokens[mid].start < pos) lo = mid + 1;
    else hi = mid;
  }
  return lo;
}

// The comma that ends the element number `n` of an array: where it is, as an
// index of the text (line() makes the byte offset of it; until December 22,
// 2026 it was made here too, and in a file with a character of more than one
// byte the hole stood one place too far). The tokens between the array's
// brackets are counted with their nesting (a ${ of a template and its } are
// a pair too).
function holePos(node, n) {
  let depth = 0;
  let commas = 0;
  for (let i = tokenAt(node.start); i < tokens.length && tokens[i].start < node.end; i++) {
    const label = tokens[i].type.label;
    if (label === '[' || label === '(' || label === '{' || label === '${') {
      depth++;
    } else if (label === ']' || label === ')' || label === '}') {
      depth--;
    } else if (label === ',' && depth === 1) {
      if (commas === n) return tokens[i].start;
      commas++;
    }
  }
  return node.end - 1;
}

// Walk with the tokens: the children's tokens follow in order
function line(depth, type, start, end, fields) {
  out.push(`${depth} ${type} ${byteOf(start)} ${byteOf(end)}${fields ? ' ' + fields : ''}`);
}

// A character beyond ASCII as an escape (\uXXXX): the parser's tool writes
// the same, as the native runtime of the host's compiler dies on some
// strings that hold such characters (December 22, 2026)
const esc = (s) => s.replace(/[\u0080-\uFFFF]/g, (c) => '\\u' + c.charCodeAt(0).toString(16).padStart(4, '0'));
const j = (s) => esc(JSON.stringify(s));

function literalFields(node) {
  const v = node.value;
  if (typeof v === 'number' || typeof v === 'bigint') return 'raw=' + node.raw;
  if (typeof v === 'string') return 'value=' + j(v);
  if (v instanceof RegExp) {
    // the pattern and its flags as they are written (a RegExp says its
    // flags in its own order)
    const end = node.raw.lastIndexOf('/');
    return 'regex=' + j(node.raw.slice(1, end)) + ' ' + j(node.raw.slice(end + 1));
  }
  if (v === null) return 'value=null';
  return 'value=' + (v ? 'true' : 'false');
}

function walk(node, depth) {
  if (!node) return;
  if (node.type === 'ChainExpression') {
    walk(node.expression, depth);
    return;
  }
  if (node.type === 'ParenthesizedExpression') {
    walk(node.expression, depth);
    return;
  }
  const f = [];
  const w = (s) => f.push(s);
  const t = node.type;
  switch (t) {
    case 'Identifier':
      w('name=' + j(node.name));
      break;
    case 'PrivateIdentifier':
      w('private');
      w('name=' + j(node.name));
      break;
    case 'Literal':
      w(literalFields(node));
      break;
    case 'TemplateElement': {
      const v = node.value;
      w('cooked=' + (v.cooked == null ? 'null' : j(v.cooked)));
      w('raw=' + j(v.raw));
      break;
    }
    case 'ExpressionStatement':
      if (node.directive != null) w('directive=' + esc(node.directive));
      break;
    case 'UnaryExpression':
    case 'BinaryExpression':
    case 'LogicalExpression':
    case 'AssignmentExpression':
      w('op=' + node.operator);
      break;
    case 'UpdateExpression':
      w('op=' + node.operator);
      if (node.prefix) w('prefix');
      break;
    case 'FunctionExpression':
    case 'FunctionDeclaration':
    case 'ArrowFunctionExpression':
      if (node.async) w('async');
      if (node.generator) w('generator');
      if (node.expression) w('expression');
      break;
    case 'MemberExpression':
      if (node.optional) w('optional');
      if (node.computed) w('computed');
      break;
    case 'CallExpression':
      if (node.optional) w('optional');
      break;
    case 'YieldExpression':
      if (node.delegate) w('delegate');
      break;
    case 'Property':
      if (node.kind === 'get' || node.kind === 'set') w('kind=' + node.kind);
      if (node.computed) w('computed');
      if (node.shorthand) w('shorthand');
      break;
    case 'MethodDefinition':
      if (node.kind !== 'method') w('kind=' + node.kind);
      if (node.computed) w('computed');
      if (node.static) w('static');
      break;
    case 'PropertyDefinition':
      if (node.computed) w('computed');
      if (node.static) w('static');
      break;
    case 'VariableDeclaration':
      w('kind=' + (node.kind === 'await using' ? 'await-using' : node.kind));
      break;
    case 'ImportExpression':
      if (node.phase && node.phase !== 'evaluation') w('phase=' + node.phase);
      break;
    case 'ForOfStatement':
      if (node.await) w('await');
      break;
    case 'Program':
      if (mode === 'module') w('module');
      break;
    default:
      break;
  }
  line(depth, t, node.start, node.end, f.join(' '));
  const d = depth + 1;
  const list = (xs) => { for (const x of xs ?? []) walk(x, d); };
  // an array's empty places: a line at the comma that ends them
  const elements = (xs) => {
    xs.forEach((x, n) => {
      if (x === null) line(d, 'Hole', holePos(node, n), holePos(node, n), '');
      else walk(x, d);
    });
  };
  switch (t) {
    case 'ArrayExpression':
    case 'ArrayPattern':
      elements(node.elements);
      break;
    case 'ObjectExpression':
    case 'ObjectPattern':
      list(node.properties);
      break;
    case 'FunctionExpression':
    case 'FunctionDeclaration':
      walk(node.id, d);
      list(node.params);
      walk(node.body, d);
      break;
    case 'ArrowFunctionExpression':
      list(node.params);
      walk(node.body, d);
      break;
    case 'SequenceExpression':
    case 'BlockStatement':
    case 'StaticBlock':
    case 'Program':
      list(node.body ?? node.expressions);
      break;
    case 'VariableDeclaration':
      list(node.declarations);
      break;
    case 'ExpressionStatement':
      walk(node.expression, d);
      break;
    case 'UnaryExpression':
    case 'UpdateExpression':
    case 'YieldExpression':
    case 'AwaitExpression':
    case 'SpreadElement':
    case 'RestElement':
    case 'ReturnStatement':
    case 'ThrowStatement':
    case 'ExportDefaultDeclaration':
      walk(node.argument ?? node.declaration, d);
      break;
    case 'ImportDefaultSpecifier':
    case 'ImportNamespaceSpecifier':
      walk(node.local, d);
      break;
    case 'BreakStatement':
    case 'ContinueStatement':
      walk(node.label, d);
      break;
    case 'AssignmentPattern':
    case 'VariableDeclarator':
    case 'MemberExpression':
    case 'TaggedTemplateExpression':
    case 'ImportExpression':
    case 'ImportAttribute':
    case 'ImportSpecifier':
    case 'ExportSpecifier':
    case 'ExportAllDeclaration':
    case 'CatchClause':
    case 'LabeledStatement':
    case 'WithStatement':
      // the first, the second: in the order of the type
      if (t === 'ImportSpecifier' || t === 'ImportExpression' || t === 'TaggedTemplateExpression') {
        walk(node.imported ?? node.source ?? node.tag, d);
        walk(node.local ?? node.options ?? node.quasi, d);
      } else if (t === 'ExportSpecifier') {
        walk(node.local, d);
        walk(node.exported, d);
      } else if (t === 'ExportAllDeclaration') {
        walk(node.exported, d);
        walk(node.source, d);
        // the with { ... } clause (acorn writes an empty list where there is none)
        list(node.attributes ?? node.assertions);
      } else if (t === 'ImportAttribute') {
        walk(node.key, d);
        walk(node.value, d);
      } else if (t === 'AssignmentPattern' || t === 'VariableDeclarator') {
        walk(node.left ?? node.id, d);
        walk(node.right ?? node.init, d);
      } else if (t === 'MemberExpression') {
        walk(node.object, d);
        walk(node.property, d);
      } else if (t === 'CatchClause') {
        walk(node.param, d);
        walk(node.body, d);
      } else if (t === 'LabeledStatement') {
        walk(node.label, d);
        walk(node.body, d);
      } else if (t === 'WithStatement') {
        walk(node.object, d);
        walk(node.body, d);
      }
      break;
    case 'WhileStatement':
      walk(node.test, d);
      walk(node.body, d);
      break;
    case 'DoWhileStatement':
      walk(node.body, d);
      walk(node.test, d);
      break;
    case 'ForInStatement':
    case 'ForOfStatement':
      walk(node.left, d);
      walk(node.right, d);
      walk(node.body, d);
      break;
    case 'BinaryExpression':
    case 'LogicalExpression':
    case 'AssignmentExpression':
      walk(node.left, d);
      walk(node.right, d);
      break;
    case 'CallExpression':
    case 'NewExpression':
      walk(node.callee, d);
      list(node.arguments);
      break;
    case 'ImportDeclaration':
      list(node.specifiers);
      walk(node.source, d);
      list(node.attributes ?? node.assertions);
      break;
    case 'TemplateLiteral':
      list(node.quasis);
      list(node.expressions);
      break;
    case 'ConditionalExpression':
      walk(node.test, d);
      walk(node.consequent, d);
      walk(node.alternate, d);
      break;
    case 'IfStatement':
      walk(node.test, d);
      walk(node.consequent, d);
      walk(node.alternate, d);
      break;
    case 'TryStatement':
      walk(node.block, d);
      walk(node.handler, d);
      walk(node.finalizer, d);
      break;
    case 'ExportNamedDeclaration':
      walk(node.declaration, d);
      list(node.specifiers);
      walk(node.source, d);
      list(node.attributes ?? node.assertions);
      break;
    case 'ForStatement':
      walk(node.init, d);
      walk(node.test, d);
      walk(node.update, d);
      walk(node.body, d);
      break;
    case 'SwitchStatement':
      walk(node.discriminant, d);
      list(node.cases);
      break;
    case 'SwitchCase':
      walk(node.test, d);
      list(node.consequent);
      break;
    case 'ClassDeclaration':
    case 'ClassExpression':
      walk(node.id, d);
      walk(node.superClass, d);
      list(node.body.body);
      break;
    case 'MetaProperty':
    case 'Property':
    case 'PropertyDefinition':
    case 'MethodDefinition':
      walk(node.meta ?? node.key, d);
      walk(node.property ?? node.value, d);
      break;
    default:
      break;
  }
}
walk(ast, 0);
console.log(out.join('\n'));

// A recursive-descent parser for JavaScript regular-expression syntax.
//
// The browser's own RegExp engine is the source of truth for *matching*;
// this parser exists so the UI can *explain* a pattern. It produces an
// abstract syntax tree (AST) in which every node records the [start, end)
// slice of the source it came from, so explanations can point back at the
// exact characters they describe.
//
// Grammar (simplified from ECMAScript §22.2.1):
//
//   Pattern      ::= Alternation
//   Alternation  ::= Sequence ( "|" Sequence )*
//   Sequence     ::= Term*
//   Term         ::= Atom Quantifier?
//   Quantifier   ::= ( "*" | "+" | "?" | "{" n ( "," m? )? "}" ) "?"?
//   Atom         ::= "^" | "$" | "." | Group | Class | Escape | Char
//   Group        ::= "(" ( "?:" | "?=" | "?!" | "?<=" | "?<!" | "?<" name ">" )? Alternation ")"
//   Class        ::= "[" "^"? ClassItem* "]"
//   ClassItem    ::= ClassAtom ( "-" ClassAtom )?
//
// Errors are reported as RegexSyntaxError carrying the offending position.

export class RegexSyntaxError extends Error {
  constructor(message, position) {
    super(`${message} at position ${position}`);
    this.name = 'RegexSyntaxError';
    this.reason = message;
    this.position = position;
  }
}

const NAMED_ESCAPES = {
  n: { value: '\n', label: 'newline' },
  r: { value: '\r', label: 'carriage return' },
  t: { value: '\t', label: 'tab' },
  f: { value: '\f', label: 'form feed' },
  v: { value: '\v', label: 'vertical tab' },
};

const CHAR_TYPES = new Set(['d', 'D', 'w', 'W', 's', 'S']);
const GROUP_NAME = /^[A-Za-z_$][\w$]*$/;
const BRACE_QUANTIFIER = /^\{(\d+)(?:(,)(\d*))?\}/;

/**
 * Parse a regex source string.
 * @param {string} source  pattern text, without the surrounding slashes
 * @param {string} flags   flag letters; `u`/`v` enable strict Unicode mode
 * @returns {{ ast: object, groups: Array<{index:number,name:string|null,start:number,end:number}> }}
 */
export function parse(source, flags = '') {
  const unicode = flags.includes('u') || flags.includes('v');
  const groups = [];
  const backrefs = [];
  let pos = 0;

  const peek = (offset = 0) => source[pos + offset];
  const atEnd = () => pos >= source.length;
  const fail = (message, at = pos) => {
    throw new RegexSyntaxError(message, at);
  };

  function parseAlternation() {
    const start = pos;
    const alternatives = [parseSequence()];
    while (peek() === '|') {
      pos++;
      alternatives.push(parseSequence());
    }
    if (alternatives.length === 1) return alternatives[0];
    return { type: 'alternation', alternatives, start, end: pos };
  }

  function parseSequence() {
    const start = pos;
    const items = [];
    while (!atEnd() && peek() !== '|' && peek() !== ')') {
      items.push(parseQuantifier(parseAtom()));
    }
    return { type: 'sequence', items, start, end: pos };
  }

  function readBraceQuantifier() {
    const m = BRACE_QUANTIFIER.exec(source.slice(pos));
    if (!m) return null;
    const min = Number(m[1]);
    const max = m[2] ? (m[3] === '' ? Infinity : Number(m[3])) : min;
    return { min, max, length: m[0].length };
  }

  function parseQuantifier(atom) {
    let min;
    let max;
    const ch = peek();
    const quantStart = pos;
    if (ch === '*') [min, max] = [0, Infinity];
    else if (ch === '+') [min, max] = [1, Infinity];
    else if (ch === '?') [min, max] = [0, 1];
    else if (ch === '{') {
      const brace = readBraceQuantifier();
      if (!brace) {
        if (unicode) fail('Incomplete quantifier');
        return atom; // Annex B: a lone "{" is a literal; parseAtom will take it.
      }
      ({ min, max } = brace);
      if (min > max) fail('Numbers out of order in {} quantifier', quantStart);
      pos += brace.length - 1;
    } else {
      return atom;
    }
    pos++;

    // ^, $, \b and lookbehinds can never be repeated; lookaheads only in
    // legacy (non-Unicode) mode, per Annex B.
    const repeatable =
      atom.type !== 'assertion' &&
      !(atom.type === 'lookaround' && (atom.kind.endsWith('behind') || unicode));
    if (!repeatable) fail('Nothing to repeat', quantStart);

    let lazy = false;
    if (peek() === '?') {
      lazy = true;
      pos++;
    }
    if (peek() === '*' || peek() === '+' || peek() === '?' || (peek() === '{' && readBraceQuantifier())) {
      fail('Nothing to repeat');
    }
    return { type: 'quantifier', min, max, lazy, target: atom, start: atom.start, end: pos };
  }

  function parseAtom() {
    const start = pos;
    const ch = peek();
    switch (ch) {
      case '^':
        pos++;
        return { type: 'assertion', kind: 'start', start, end: pos };
      case '$':
        pos++;
        return { type: 'assertion', kind: 'end', start, end: pos };
      case '.':
        pos++;
        return { type: 'any', start, end: pos };
      case '(':
        return parseGroup();
      case '[':
        return parseClass();
      case '\\':
        return parseEscape(false);
      case '*':
      case '+':
      case '?':
        return fail('Nothing to repeat');
      case '{':
        if (readBraceQuantifier()) fail('Nothing to repeat');
        if (unicode) fail('Lone quantifier brackets');
        break;
      case '}':
      case ']':
        if (unicode) fail('Lone quantifier brackets');
        break;
      default:
        break;
    }
    return readLiteral(start);
  }

  function readLiteral(start) {
    // In Unicode mode an astral character (e.g. an emoji) is one atom.
    const cp = source.codePointAt(pos);
    const width = unicode && cp > 0xffff ? 2 : 1;
    const value = source.slice(pos, pos + width);
    pos += width;
    return { type: 'char', value, start, end: pos };
  }

  function parseGroup() {
    const start = pos;
    pos++; // "("
    let kind = 'capture';
    let name = null;
    if (peek() === '?') {
      const rest = source.slice(pos, pos + 3);
      if (rest.startsWith('?:')) [kind, pos] = ['nonCapture', pos + 2];
      else if (rest.startsWith('?=')) [kind, pos] = ['lookahead', pos + 2];
      else if (rest.startsWith('?!')) [kind, pos] = ['negativeLookahead', pos + 2];
      else if (rest === '?<=') [kind, pos] = ['lookbehind', pos + 3];
      else if (rest === '?<!') [kind, pos] = ['negativeLookbehind', pos + 3];
      else if (rest.startsWith('?<')) {
        const close = source.indexOf('>', pos + 2);
        name = close === -1 ? '' : source.slice(pos + 2, close);
        if (!GROUP_NAME.test(name)) fail('Invalid capture group name', pos);
        if (groups.some((g) => g.name === name)) fail(`Duplicate capture group name "${name}"`, pos);
        kind = 'named';
        pos = close + 1;
      } else {
        fail('Invalid group', pos);
      }
    }

    // Capture groups are numbered by the position of their opening paren,
    // so we register the group before parsing its body.
    let entry = null;
    if (kind === 'capture' || kind === 'named') {
      entry = { index: groups.length + 1, name, start, end: -1 };
      groups.push(entry);
    }

    const body = parseAlternation();
    if (peek() !== ')') fail('Unterminated group', start);
    pos++;
    if (entry) entry.end = pos;

    // Lookarounds are zero-width assertions with a body; they get their own
    // node type so the quantifier rules above can treat them specially.
    if (!entry && kind !== 'nonCapture') return { type: 'lookaround', kind, body, start, end: pos };
    return { type: 'group', kind, name, index: entry?.index ?? null, body, start, end: pos };
  }

  function parseClass() {
    const start = pos;
    pos++; // "["
    let negated = false;
    if (peek() === '^') {
      negated = true;
      pos++;
    }
    const items = [];
    while (peek() !== ']') {
      if (atEnd()) fail('Unterminated character class', start);
      const first = parseClassAtom();
      if (peek() === '-' && peek(1) !== ']' && peek(1) !== undefined) {
        const dashAt = pos;
        pos++;
        const second = parseClassAtom();
        if (first.type === 'char' && second.type === 'char') {
          if (first.value.codePointAt(0) > second.value.codePointAt(0)) {
            fail('Range out of order in character class', first.start);
          }
          items.push({ type: 'range', from: first, to: second, start: first.start, end: second.end });
        } else {
          if (unicode) fail('Invalid character class', first.start);
          // Annex B: [\d-z] is the three items \d, "-", z.
          items.push(first, { type: 'char', value: '-', start: dashAt, end: dashAt + 1 }, second);
        }
      } else {
        items.push(first);
      }
    }
    pos++; // "]"
    return { type: 'class', negated, items, start, end: pos };
  }

  function parseClassAtom() {
    if (peek() === '\\') return parseEscape(true);
    return readLiteral(pos);
  }

  function readHex(count) {
    const digits = source.slice(pos, pos + count);
    if (digits.length === count && /^[0-9a-fA-F]+$/.test(digits)) {
      pos += count;
      return parseInt(digits, 16);
    }
    return null;
  }

  function parseEscape(inClass) {
    const start = pos;
    pos++; // "\"
    if (atEnd()) fail('\\ at end of pattern', start);
    const c = peek();
    pos++;
    const node = (props) => ({ start, end: pos, ...props });

    if (CHAR_TYPES.has(c)) return node({ type: 'charType', kind: c });
    if (c === 'b' || c === 'B') {
      if (inClass && c === 'b') return node({ type: 'char', value: '\b', label: 'backspace' });
      if (!inClass) return node({ type: 'assertion', kind: c === 'b' ? 'wordBoundary' : 'notWordBoundary' });
    }
    if (NAMED_ESCAPES[c]) return node({ type: 'char', ...NAMED_ESCAPES[c] });
    if (c === '0' && !/[0-9]/.test(peek() ?? '')) return node({ type: 'char', value: '\0', label: 'NUL character' });

    if (/[1-9]/.test(c) && !inClass) {
      while (/[0-9]/.test(peek() ?? '')) pos++;
      const ref = node({ type: 'backreference', index: Number(source.slice(start + 1, pos)), name: null });
      backrefs.push(ref);
      return ref;
    }
    if (c === 'k' && peek() === '<' && !inClass) {
      const close = source.indexOf('>', pos);
      if (close !== -1) {
        const name = source.slice(pos + 1, close);
        pos = close + 1;
        const ref = node({ type: 'backreference', index: null, name });
        backrefs.push(ref);
        return ref;
      }
      if (unicode) fail('Invalid named reference', start);
    }
    if (c === 'x') {
      const code = readHex(2);
      if (code !== null) return node({ type: 'char', value: String.fromCharCode(code) });
      if (unicode) fail('Invalid escape', start);
    }
    if (c === 'u') {
      if (unicode && peek() === '{') {
        const close = source.indexOf('}', pos);
        const hex = close === -1 ? '' : source.slice(pos + 1, close);
        if (!/^[0-9a-fA-F]{1,6}$/.test(hex) || parseInt(hex, 16) > 0x10ffff) fail('Invalid Unicode escape', start);
        pos = close + 1;
        return node({ type: 'char', value: String.fromCodePoint(parseInt(hex, 16)) });
      }
      const code = readHex(4);
      if (code !== null) return node({ type: 'char', value: String.fromCharCode(code) });
      if (unicode) fail('Invalid Unicode escape', start);
    }
    if (c === 'c' && /[A-Za-z]/.test(peek() ?? '')) {
      const letter = peek();
      pos++;
      return node({ type: 'char', value: String.fromCharCode(letter.charCodeAt(0) % 32), label: `control-${letter.toUpperCase()}` });
    }
    if ((c === 'p' || c === 'P') && unicode) {
      const close = peek() === '{' ? source.indexOf('}', pos) : -1;
      if (close === -1) fail('Invalid property name', start);
      const property = source.slice(pos + 1, close);
      pos = close + 1;
      return node({ type: 'unicodeProperty', property, negated: c === 'P' });
    }
    if (unicode && /[A-Za-z0-9]/.test(c)) fail('Invalid escape', start);
    // Identity escape: "\." means a literal ".".
    return node({ type: 'char', value: c, escaped: true });
  }

  const ast = parseAlternation();
  if (!atEnd()) fail("Unmatched ')'");

  // Back-references may point forward, so they are resolved after the pass.
  for (const ref of backrefs) {
    if (ref.name !== null) {
      const target = groups.find((g) => g.name === ref.name);
      if (!target) fail(`Invalid named capture referenced "${ref.name}"`, ref.start);
      ref.index = target.index;
    } else if (ref.index > groups.length) {
      if (unicode) fail('Invalid escape', ref.start);
      ref.legacyOctal = true; // Annex B: treated as an octal escape by the engine.
    }
  }

  return { ast, groups };
}

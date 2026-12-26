// Turns a parsed regex AST into a tree of plain-English explanations.
//
// Each explanation node is { raw, text, children, groupIndex? } where `raw`
// is the slice of pattern source it describes. The tree mirrors the AST, with
// one readability tweak: runs of adjacent literal characters are merged into
// a single "the literal text ..." node.

import { parse } from './parser.js';

const CHAR_TYPE_TEXT = {
  d: 'a digit (0–9)',
  D: 'any character that is not a digit',
  w: 'a word character (letter, digit or underscore)',
  W: 'any character that is not a word character',
  s: 'a whitespace character (space, tab, line break…)',
  S: 'any character that is not whitespace',
};

/** Render a single character for display, naming the invisible ones. */
export function showChar(node) {
  if (node.label) return node.label;
  const v = node.value;
  if (v === ' ') return 'a space';
  const code = v.codePointAt(0);
  if (code < 0x20 || code === 0x7f) return `U+${code.toString(16).toUpperCase().padStart(4, '0')}`;
  return `"${v}"`;
}

/** Describe how many times a quantifier repeats, e.g. "between 2 and 5 times". */
export function describeQuantity(min, max) {
  if (min === 0 && max === Infinity) return 'zero or more times';
  if (min === 1 && max === Infinity) return 'one or more times';
  if (min === 0 && max === 1) return 'optionally (zero or one time)';
  if (min === max) return min === 1 ? 'exactly once' : `exactly ${min} times`;
  if (max === Infinity) return `${min} or more times`;
  return `between ${min} and ${max} times`;
}

/**
 * Explain a pattern.
 * @returns {{ ok: true, nodes: object[], groups: object[] } | { ok: false, error: string, position: number }}
 */
export function explain(source, flags = '') {
  let parsed;
  try {
    parsed = parse(source, flags);
  } catch (err) {
    if (err.name !== 'RegexSyntaxError') throw err;
    return { ok: false, error: err.reason, position: err.position };
  }
  const ctx = { source, flags, groups: parsed.groups };
  const root = parsed.ast;
  const nodes = root.type === 'sequence' ? explainSequence(root.items, ctx) : [explainNode(root, ctx)];
  return { ok: true, nodes, groups: parsed.groups };
}

function make(node, ctx, text, children = [], extra = {}) {
  return { raw: ctx.source.slice(node.start, node.end), text, children, ...extra };
}

/** Explain a list of sequence items, merging adjacent literal characters. */
function explainSequence(items, ctx) {
  if (items.length === 0) {
    return [{ raw: '', text: 'Matches the empty string (always succeeds)', children: [] }];
  }
  const out = [];
  let run = [];
  const flush = () => {
    if (run.length === 0) return;
    if (run.length === 1) out.push(explainNode(run[0], ctx));
    else {
      const literal = run.map((n) => n.value).join('');
      const raw = ctx.source.slice(run[0].start, run[run.length - 1].end);
      const printable = run.every((n) => !n.label && n.value.codePointAt(0) >= 0x20);
      const shown = printable ? `"${literal}"` : run.map(showChar).join(', ');
      out.push({ raw, text: `Matches the literal text ${shown}${caseNote(ctx)}`, children: [] });
    }
    run = [];
  };
  for (const item of items) {
    if (item.type === 'char') run.push(item);
    else {
      flush();
      out.push(explainNode(item, ctx));
    }
  }
  flush();
  return out;
}

const caseNote = (ctx) => (ctx.flags.includes('i') ? ' (case-insensitive)' : '');

/** A short noun phrase for simple atoms, or null if the atom needs children. */
function phrase(node, ctx) {
  switch (node.type) {
    case 'char':
      return `the character ${showChar(node)}`;
    case 'any':
      return ctx.flags.includes('s') ? 'any character' : 'any character except a line break';
    case 'charType':
      return CHAR_TYPE_TEXT[node.kind];
    case 'class':
      return describeClass(node);
    case 'unicodeProperty':
      return `a character ${node.negated ? 'without' : 'with'} the Unicode property ${node.property}`;
    case 'backreference':
      return describeBackref(node, ctx);
    default:
      return null;
  }
}

function describeClass(node) {
  if (node.items.length === 0) {
    return node.negated ? 'any character at all' : 'nothing (an empty class never matches)';
  }
  const parts = node.items.map((item) => {
    if (item.type === 'range') return `${showChar(item.from)}–${showChar(item.to)}`;
    if (item.type === 'char') return showChar(item);
    if (item.type === 'charType') return CHAR_TYPE_TEXT[item.kind];
    if (item.type === 'unicodeProperty') return `Unicode ${item.negated ? 'non-' : ''}${item.property}`;
    return '?';
  });
  return `one character ${node.negated ? 'NOT ' : ''}in the set: ${parts.join(', ')}`;
}

function describeBackref(node, ctx) {
  if (node.legacyOctal) return `the octal escape \\${node.index} (no group #${node.index} exists)`;
  const group = ctx.groups[node.index - 1];
  const label = group?.name ? `group "${group.name}" (#${node.index})` : `group #${node.index}`;
  return `the same text that ${label} captured`;
}

const ASSERTIONS = {
  start: (m) => (m ? 'Asserts the start of a line' : 'Asserts the start of the string'),
  end: (m) => (m ? 'Asserts the end of a line' : 'Asserts the end of the string'),
  wordBoundary: () => 'Asserts a word boundary (between \\w and \\W)',
  notWordBoundary: () => 'Asserts a position that is NOT a word boundary',
};

const LOOKAROUNDS = {
  lookahead: 'Positive lookahead: asserts that what follows matches',
  negativeLookahead: 'Negative lookahead: asserts that what follows does NOT match',
  lookbehind: 'Positive lookbehind: asserts that what precedes matches',
  negativeLookbehind: 'Negative lookbehind: asserts that what precedes does NOT match',
};

function bodyChildren(body, ctx) {
  return body.type === 'sequence' ? explainSequence(body.items, ctx) : [explainNode(body, ctx)];
}

function explainNode(node, ctx) {
  const simple = phrase(node, ctx);
  if (simple) {
    const note = node.type === 'char' || node.type === 'class' ? caseNote(ctx) : '';
    return make(node, ctx, `Matches ${simple}${note}`);
  }

  switch (node.type) {
    case 'assertion':
      return make(node, ctx, ASSERTIONS[node.kind](ctx.flags.includes('m')));

    case 'lookaround':
      return make(node, ctx, LOOKAROUNDS[node.kind], bodyChildren(node.body, ctx));

    case 'group': {
      const text =
        node.kind === 'nonCapture'
          ? 'Non-capturing group'
          : node.kind === 'named'
            ? `Named capturing group "${node.name}" (#${node.index})`
            : `Capturing group #${node.index}`;
      return make(node, ctx, text, bodyChildren(node.body, ctx), node.index ? { groupIndex: node.index } : {});
    }

    case 'alternation':
      return make(
        node,
        ctx,
        `Matches one of ${node.alternatives.length} alternatives (tried left to right)`,
        node.alternatives.map((alt, i) => {
          const children = explainSequence(alt.items, ctx);
          const raw = ctx.source.slice(alt.start, alt.end);
          // Collapse "Alternative 1" → its sole child when that's all it holds.
          if (children.length === 1) return { ...children[0], text: `Option ${i + 1}: ${children[0].text}` };
          return { raw, text: `Option ${i + 1}: all of the following in order`, children };
        }),
      );

    case 'quantifier': {
      const quantity = describeQuantity(node.min, node.max);
      const mode =
        node.min === node.max ? '' : node.lazy ? ', as few as possible (lazy)' : ', as many as possible (greedy)';
      const inner = phrase(node.target, ctx);
      if (inner) return make(node, ctx, `Matches ${inner}, ${quantity}${mode}`);
      return make(node, ctx, `Repeats the following ${quantity}${mode}`, [explainNode(node.target, ctx)]);
    }

    case 'sequence': {
      const children = explainSequence(node.items, ctx);
      return children.length === 1 ? children[0] : make(node, ctx, 'All of the following in order', children);
    }

    default:
      return make(node, ctx, `Unknown construct (${node.type})`);
  }
}

const FLAG_TEXT = {
  d: 'd — generate start/end indices for each capture',
  g: 'g — global: find every match, not just the first',
  i: 'i — ignore case',
  m: 'm — multiline: ^ and $ match at line breaks',
  s: 's — dotAll: "." also matches line breaks',
  u: 'u — Unicode: treat the pattern as code points, enable \\p{…}',
  v: 'v — Unicode sets: like u, plus set operations in classes',
  y: 'y — sticky: only match at lastIndex',
};

/** One line per flag, in canonical order. */
export function describeFlags(flags) {
  return [...'dgimsuvy'].filter((f) => flags.includes(f)).map((f) => FLAG_TEXT[f]);
}

import { describe, it, expect } from 'vitest';
import { parse, RegexSyntaxError } from '../src/lib/parser.js';

const ast = (src, flags) => parse(src, flags).ast;

describe('parse: structure', () => {
  it('parses a literal sequence with source positions', () => {
    const node = ast('ab');
    expect(node.type).toBe('sequence');
    expect(node.items.map((n) => [n.type, n.value, n.start, n.end])).toEqual([
      ['char', 'a', 0, 1],
      ['char', 'b', 1, 2],
    ]);
  });

  it('parses alternation at the top level and inside groups', () => {
    const node = ast('cat|dog|(a|b)');
    expect(node.type).toBe('alternation');
    expect(node.alternatives).toHaveLength(3);
    const group = node.alternatives[2].items[0];
    expect(group.type).toBe('group');
    expect(group.body.type).toBe('alternation');
  });

  it('parses every quantifier form with greedy/lazy', () => {
    const forms = { 'a*': [0, Infinity], 'a+': [1, Infinity], 'a?': [0, 1], 'a{3}': [3, 3], 'a{2,}': [2, Infinity], 'a{2,5}': [2, 5] };
    for (const [src, [min, max]] of Object.entries(forms)) {
      const q = ast(src).items[0];
      expect(q, src).toMatchObject({ type: 'quantifier', min, max, lazy: false });
      expect(ast(src + '?').items[0].lazy, src).toBe(true);
    }
  });

  it('numbers capture groups by opening paren, including nested and named', () => {
    const { groups } = parse('((a)(?<word>b))(?:c)');
    expect(groups.map((g) => [g.index, g.name])).toEqual([
      [1, null],
      [2, null],
      [3, 'word'],
    ]);
  });

  it('distinguishes lookarounds from groups', () => {
    const items = ast('(?=a)(?!b)(?<=c)(?<!d)').items;
    expect(items.map((n) => [n.type, n.kind])).toEqual([
      ['lookaround', 'lookahead'],
      ['lookaround', 'negativeLookahead'],
      ['lookaround', 'lookbehind'],
      ['lookaround', 'negativeLookbehind'],
    ]);
    expect(parse('(?=a)(?<=b)').groups).toHaveLength(0);
  });

  it('parses classes with ranges, negation and escapes', () => {
    const cls = ast('[^a-z\\d_]').items[0];
    expect(cls.negated).toBe(true);
    expect(cls.items.map((i) => i.type)).toEqual(['range', 'charType', 'char']);
    expect(cls.items[0].from.value).toBe('a');
    expect(cls.items[0].to.value).toBe('z');
  });

  it('treats a trailing or leading dash in a class as literal', () => {
    expect(ast('[a-]').items[0].items.map((i) => i.value)).toEqual(['a', '-']);
    expect(ast('[-a]').items[0].items.map((i) => i.value)).toEqual(['-', 'a']);
  });

  it('parses escapes: types, boundaries, control chars, hex and unicode', () => {
    const items = ast('\\d\\b\\n\\x41\\u0042\\cJ\\.').items;
    expect(items[0]).toMatchObject({ type: 'charType', kind: 'd' });
    expect(items[1]).toMatchObject({ type: 'assertion', kind: 'wordBoundary' });
    expect(items[2].value).toBe('\n');
    expect(items[3].value).toBe('A');
    expect(items[4].value).toBe('B');
    expect(items[5].value).toBe('\n');
    expect(items[6]).toMatchObject({ value: '.', escaped: true });
  });

  it('treats \\b inside a class as backspace', () => {
    expect(ast('[\\b]').items[0].items[0].value).toBe('\b');
  });

  it('parses \\u{…} and \\p{…} only in unicode mode', () => {
    expect(ast('\\u{1F600}', 'u').items[0].value).toBe('😀');
    expect(ast('\\p{L}', 'u').items[0]).toMatchObject({ type: 'unicodeProperty', property: 'L', negated: false });
    expect(ast('\\P{L}', 'v').items[0].negated).toBe(true);
    expect(ast('\\p{L}').items[0]).toMatchObject({ type: 'char', value: 'p' });
  });

  it('treats an astral character as one atom in unicode mode', () => {
    expect(ast('😀+', 'u').items[0].target.value).toBe('😀');
    expect(ast('😀+').items).toHaveLength(2); // legacy mode: two UTF-16 units
  });

  it('resolves numbered and named back-references, including forward refs', () => {
    const items = ast('(?<q>["\'])\\w+\\k<q>\\1').items;
    expect(items[2]).toMatchObject({ type: 'backreference', name: 'q', index: 1 });
    expect(items[3]).toMatchObject({ type: 'backreference', index: 1 });
    expect(ast('\\1(a)').items[0].index).toBe(1);
  });

  it('marks out-of-range back-references as legacy octal outside unicode mode', () => {
    expect(ast('\\2(a)').items[0].legacyOctal).toBe(true);
  });

  it('accepts a lone brace as a literal in legacy mode', () => {
    expect(ast('a{').items.map((n) => n.value)).toEqual(['a', '{']);
    expect(ast('x{1,a}').items).toHaveLength(6);
  });
});

describe('parse: errors', () => {
  const cases = [
    ['(abc', '', 'Unterminated group', 0],
    ['abc)', '', "Unmatched ')'", 3],
    ['*a', '', 'Nothing to repeat', 0],
    ['a**', '', 'Nothing to repeat', 2],
    ['^*', '', 'Nothing to repeat', 1],
    ['(?<=a)+', '', 'Nothing to repeat', 6],
    ['[abc', '', 'Unterminated character class', 0],
    ['[z-a]', '', 'Range out of order in character class', 1],
    ['a{5,2}', '', 'Numbers out of order in {} quantifier', 1],
    ['(?<1x>a)', '', 'Invalid capture group name', 1],
    ['(?<a>x)(?<a>y)', '', 'Duplicate capture group name "a"', 8],
    ['\\k<nope>(?<x>a)', '', 'Invalid named capture referenced "nope"', 0],
    ['(?x)', '', 'Invalid group', 1],
    ['abc\\', '', '\\ at end of pattern', 3],
    ['a{', 'u', 'Incomplete quantifier', 1],
    ['\\q', 'u', 'Invalid escape', 0],
    ['\\2(a)', 'u', 'Invalid escape', 0],
  ];

  for (const [src, flags, reason, position] of cases) {
    it(`/${src}/${flags} → ${reason}`, () => {
      let error;
      try {
        parse(src, flags);
      } catch (e) {
        error = e;
      }
      expect(error).toBeInstanceOf(RegexSyntaxError);
      expect(error.reason).toBe(reason);
      expect(error.position).toBe(position);
    });
  }

  it('agrees with the native engine on validity for a corpus of patterns', () => {
    const corpus = [
      ['a|b', ''], ['(a)\\1', ''], ['[\\w-]', ''], ['(?:x)*', ''], ['(?=a)*', ''], ['a{,3}', ''],
      ['\\cA', ''], ['[\\d-z]', ''], ['(?<n>a)\\k<n>', 'u'], ['\\p{Lu}+', 'u'], ['$^', 'm'],
      ['(', ''], ['[b-a]', ''], ['+', ''], ['a{3,1}', ''], ['(?<=x)*', ''], ['\\', ''],
      ['(?=a)*', 'u'], ['[\\d-z]', 'u'], ['\\k<z>', 'u'], ['}', 'u'],
    ];
    for (const [src, flags] of corpus) {
      let native = true;
      try { new RegExp(src, flags); } catch { native = false; }
      let ours = true;
      try { parse(src, flags); } catch { ours = false; }
      expect(ours, `/${src}/${flags}`).toBe(native);
    }
  });
});

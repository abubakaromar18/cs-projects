import { describe, it, expect } from 'vitest';
import { explain, describeQuantity, describeFlags } from '../src/lib/explain.js';

const texts = (src, flags) => explain(src, flags).nodes.map((n) => n.text);

describe('describeQuantity', () => {
  it('names the common quantifiers in English', () => {
    expect(describeQuantity(0, Infinity)).toBe('zero or more times');
    expect(describeQuantity(1, Infinity)).toBe('one or more times');
    expect(describeQuantity(0, 1)).toBe('optionally (zero or one time)');
    expect(describeQuantity(4, 4)).toBe('exactly 4 times');
    expect(describeQuantity(1, 1)).toBe('exactly once');
    expect(describeQuantity(2, Infinity)).toBe('2 or more times');
    expect(describeQuantity(2, 5)).toBe('between 2 and 5 times');
  });
});

describe('explain', () => {
  it('merges runs of literal characters', () => {
    const [node] = explain('cat').nodes;
    expect(node).toMatchObject({ raw: 'cat', text: 'Matches the literal text "cat"' });
  });

  it('notes case-insensitivity on literals', () => {
    expect(texts('cat', 'i')[0]).toContain('(case-insensitive)');
  });

  it('inlines simple quantified atoms and marks greedy vs lazy', () => {
    expect(texts('\\d+')[0]).toBe('Matches a digit (0–9), one or more times, as many as possible (greedy)');
    expect(texts('.*?')[0]).toBe('Matches any character except a line break, zero or more times, as few as possible (lazy)');
    expect(texts('.', 's')[0]).toBe('Matches any character');
    expect(texts('x{3}')[0]).toBe('Matches the character "x", exactly 3 times');
  });

  it('explains groups with numbering and nested children', () => {
    const [group] = explain('(?<year>\\d{4})').nodes;
    expect(group.text).toBe('Named capturing group "year" (#1)');
    expect(group.groupIndex).toBe(1);
    expect(group.children[0].text).toMatch(/digit.*exactly 4 times/);
  });

  it('nests quantified groups under a "Repeats" node', () => {
    const [node] = explain('(ab)+').nodes;
    expect(node.text).toBe('Repeats the following one or more times, as many as possible (greedy)');
    expect(node.children[0].text).toBe('Capturing group #1');
  });

  it('explains alternations as numbered options', () => {
    const [node] = explain('cat|dog|b\\w').nodes;
    expect(node.text).toBe('Matches one of 3 alternatives (tried left to right)');
    expect(node.children.map((c) => c.text)).toEqual([
      'Option 1: Matches the literal text "cat"',
      'Option 2: Matches the literal text "dog"',
      'Option 3: all of the following in order',
    ]);
  });

  it('describes classes, including negated ones and ranges', () => {
    expect(texts('[a-f0-9_]')[0]).toBe('Matches one character in the set: "a"–"f", "0"–"9", "_"');
    expect(texts('[^\\s]')[0]).toBe('Matches one character NOT in the set: a whitespace character (space, tab, line break…)');
  });

  it('describes anchors according to the multiline flag', () => {
    expect(texts('^$')).toEqual(['Asserts the start of the string', 'Asserts the end of the string']);
    expect(texts('^$', 'm')).toEqual(['Asserts the start of a line', 'Asserts the end of a line']);
  });

  it('describes lookarounds with their body', () => {
    const [node] = explain('(?<!\\$)\\b').nodes;
    expect(node.text).toMatch(/^Negative lookbehind/);
    expect(node.children[0].text).toBe('Matches the character "$"');
  });

  it('describes back-references by number and name', () => {
    const nodes = explain('(?<q>")\\k<q>\\1').nodes;
    expect(nodes[1].text).toBe('Matches the same text that group "q" (#1) captured');
    expect(nodes[2].text).toBe('Matches the same text that group "q" (#1) captured');
  });

  it('names invisible characters', () => {
    expect(texts('\\t')[0]).toBe('Matches the character tab');
    expect(texts('a b')[0]).toBe('Matches the literal text "a b"');
    expect(texts('\\r\\n')[0]).toBe('Matches the literal text carriage return, newline');
  });

  it('handles the empty pattern', () => {
    expect(texts('')[0]).toMatch(/empty string/);
  });

  it('returns a structured error for invalid patterns', () => {
    expect(explain('a(b')).toEqual({ ok: false, error: 'Unterminated group', position: 1 });
  });

  it('keeps raw source slices aligned with the pattern', () => {
    const src = '^(\\w+)@([a-z]+)\\.com$';
    const raws = explain(src).nodes.map((n) => n.raw);
    expect(raws.join('')).toBe(src);
  });
});

describe('describeFlags', () => {
  it('lists flags in canonical order', () => {
    const lines = describeFlags('mig');
    expect(lines.map((l) => l[0])).toEqual(['g', 'i', 'm']);
  });
});

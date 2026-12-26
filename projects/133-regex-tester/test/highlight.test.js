import { describe, it, expect } from 'vitest';
import { segment, groupSlot } from '../src/lib/highlight.js';
import { findMatches } from '../src/lib/matcher.js';

const seg = (pattern, flags, text) => segment(text, findMatches(pattern, flags, text).matches);
const compact = (segments) => segments.map((s) => [s.text, s.match, s.group]);

describe('segment', () => {
  it('returns one plain segment when nothing matches', () => {
    expect(compact(seg('z', 'g', 'abc'))).toEqual([['abc', null, null]]);
  });

  it('covers the whole text without gaps or overlaps', () => {
    const text = 'id=42; id=7; x';
    const s = seg('id=(\\d+)', 'g', text);
    expect(s.map((x) => x.text).join('')).toBe(text);
    for (let i = 1; i < s.length; i++) expect(s[i].start).toBe(s[i - 1].end);
  });

  it('splits a match by its capture groups', () => {
    expect(compact(seg('(\\w+)@(\\w+)', '', 'to ada@host!'))).toEqual([
      ['to ', null, null],
      ['ada', 0, 1],
      ['@', 0, null],
      ['host', 0, 2],
      ['!', null, null],
    ]);
  });

  it('colours each character by its innermost group', () => {
    expect(compact(seg('((a)b(c))', '', 'abc'))).toEqual([
      ['a', 0, 2],
      ['b', 0, 1],
      ['c', 0, 3],
    ]);
  });

  it('prefers the deeper group when two groups share a span', () => {
    expect(compact(seg('((x))', '', 'x'))).toEqual([['x', 0, 2]]);
  });

  it('emits markers for zero-length matches', () => {
    const s = seg('(?=b)', 'g', 'abab');
    expect(s.filter((x) => x.marker).map((x) => x.start)).toEqual([1, 3]);
    expect(s.map((x) => x.text).join('')).toBe('abab');
  });

  it('ignores non-participating groups', () => {
    expect(compact(seg('(a)|(b)', 'g', 'ab'))).toEqual([
      ['a', 0, 1],
      ['b', 1, 2],
    ]);
  });
});

describe('groupSlot', () => {
  it('cycles group numbers through six colour slots', () => {
    expect([1, 2, 6, 7, 13].map(groupSlot)).toEqual([0, 1, 5, 0, 0]);
  });
});

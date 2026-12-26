import { describe, it, expect } from 'vitest';
import { compile, findMatches, normaliseFlags, replacePreview } from '../src/lib/matcher.js';
import { parse } from '../src/lib/parser.js';

describe('compile', () => {
  it('normalises flags and always executes with d and g', () => {
    const c = compile('a', 'iig');
    expect(c.ok).toBe(true);
    expect(c.flags).toBe('gi');
    expect(c.regex.flags).toBe('dgi');
  });

  it('strips the engine boilerplate from error messages', () => {
    const c = compile('(', '');
    expect(c.ok).toBe(false);
    expect(c.error).toMatch(/Unterminated group/);
    expect(c.error).not.toMatch(/Invalid regular expression/);
  });

  it('drops unknown flag letters', () => {
    expect(normaliseFlags('zgxi')).toBe('gi');
  });
});

describe('findMatches', () => {
  it('returns only the first match without g', () => {
    const r = findMatches('\\d', '', 'a1b2');
    expect(r.matches.map((m) => m.text)).toEqual(['1']);
  });

  it('returns all matches with g, with offsets', () => {
    const r = findMatches('\\d+', 'g', 'a12b345');
    expect(r.matches.map((m) => [m.text, m.start, m.end])).toEqual([
      ['12', 1, 3],
      ['345', 4, 7],
    ]);
  });

  it('reports capture positions and names (from parser metadata)', () => {
    const src = '(?<user>\\w+)@(\\w+)';
    const { groups } = parse(src);
    const [m] = findMatches(src, '', 'hi ada@host', { groups }).matches;
    expect(m.captures).toEqual([
      { index: 1, name: 'user', text: 'ada', start: 3, end: 6 },
      { index: 2, name: null, text: 'host', start: 7, end: 11 },
    ]);
  });

  it('reports non-participating groups as null', () => {
    const [m] = findMatches('(a)|(b)', '', 'b').matches;
    expect(m.captures[0]).toMatchObject({ text: null, start: null });
    expect(m.captures[1]).toMatchObject({ text: 'b', start: 0, end: 1 });
  });

  it('terminates on zero-length matches and finds every position', () => {
    const r = findMatches('\\b', 'g', 'hi yo');
    expect(r.matches.map((m) => m.start)).toEqual([0, 2, 3, 5]);
  });

  it('steps over astral characters as one unit in unicode mode', () => {
    const r = findMatches('', 'gu', '😀a');
    expect(r.matches.map((m) => m.start)).toEqual([0, 2, 3]);
  });

  it('respects the sticky flag', () => {
    expect(findMatches('a', 'gy', 'aab').matches).toHaveLength(2);
    expect(findMatches('a', 'gy', 'baa').matches).toHaveLength(0);
  });

  it('caps the number of matches and flags truncation', () => {
    const r = findMatches('.', 'g', 'abcdef', { limit: 3 });
    expect(r.matches).toHaveLength(3);
    expect(r.truncated).toBe(true);
    expect(findMatches('.', 'g', 'abc', { limit: 3 }).truncated).toBe(false);
  });

  it('propagates compile errors', () => {
    expect(findMatches('[', 'g', 'x')).toMatchObject({ ok: false, matches: [] });
  });
});

describe('replacePreview', () => {
  it('supports numbered, named and whole-match substitutions', () => {
    expect(replacePreview('(\\w+) (\\w+)', '', 'hello world', '$2 $1').output).toBe('world hello');
    expect(replacePreview('(?<d>\\d)', 'g', 'a1b2', '<$<d>>').output).toBe('a<1>b<2>');
    expect(replacePreview('o', 'g', 'foo', '[$&]').output).toBe('f[o][o]');
  });

  it('replaces only the first match without g', () => {
    expect(replacePreview('o', '', 'foo', '0').output).toBe('f0o');
  });
});

describe('runJob', () => {
  it('bundles matches with the replace preview', async () => {
    const { runJob } = await import('../src/lib/matcher.js');
    const r = runJob({ pattern: '\\d', flags: 'g', text: 'a1b2', replacement: '#' });
    expect(r.matches).toHaveLength(2);
    expect(r.replaced).toEqual({ ok: true, output: 'a#b#' });
    expect(runJob({ pattern: 'x', flags: '', text: 'x' }).replaced).toBeUndefined();
  });
});

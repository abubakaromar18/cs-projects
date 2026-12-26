// Compiling patterns and collecting matches with capture-group positions.
//
// We always compile with the `d` (hasIndices) flag so every capture comes
// back with its exact [start, end) offsets, and with `g` so we can walk the
// input with lastIndex. Whether the *user* asked for `g` decides how many
// matches we report.

export const VALID_FLAGS = 'dgimsuvy';
export const DEFAULT_LIMIT = 1000;

/** Normalise a flag string: known letters only, no duplicates, canonical order. */
export function normaliseFlags(flags) {
  return [...VALID_FLAGS].filter((f) => flags.includes(f)).join('');
}

/**
 * Compile a pattern into the RegExp we actually execute.
 * @returns {{ ok: true, regex: RegExp } | { ok: false, error: string }}
 */
export function compile(pattern, flags = '') {
  const userFlags = normaliseFlags(flags);
  const execFlags = normaliseFlags(userFlags + 'dg');
  try {
    return { ok: true, regex: new RegExp(pattern, execFlags), flags: userFlags };
  } catch (err) {
    // Engine messages look like "Invalid regular expression: /(/: Unterminated group".
    const message = String(err.message).replace(/^Invalid regular expression: \/.*\/[a-z]*: /s, '');
    return { ok: false, error: message };
  }
}

/** Advance past an empty match, stepping a whole code point in Unicode mode. */
function nextIndex(text, index, unicode) {
  if (!unicode || index >= text.length) return index + 1;
  const cp = text.codePointAt(index);
  return index + (cp > 0xffff ? 2 : 1);
}

/**
 * Find matches of `pattern` in `text`.
 *
 * @param {object} opts
 * @param {Array<{index:number,name:string|null}>} [opts.groups] group metadata from the parser,
 *        used to attach names to numbered captures
 * @param {number} [opts.limit] maximum number of matches to collect
 * @returns {{ ok: boolean, error?: string, matches: object[], truncated: boolean }}
 */
export function findMatches(pattern, flags, text, { groups = [], limit = DEFAULT_LIMIT } = {}) {
  const compiled = compile(pattern, flags);
  if (!compiled.ok) return { ok: false, error: compiled.error, matches: [], truncated: false };

  const { regex } = compiled;
  const global = compiled.flags.includes('g');
  const sticky = compiled.flags.includes('y');
  const unicode = regex.unicode || regex.unicodeSets;
  const names = new Map(groups.map((g) => [g.index, g.name]));

  const matches = [];
  let truncated = false;
  regex.lastIndex = 0;

  for (;;) {
    const m = regex.exec(text);
    if (!m) break;
    if (matches.length >= limit) {
      truncated = true;
      break;
    }
    const start = m.index;
    const end = start + m[0].length;
    const captures = [];
    for (let i = 1; i < m.length; i++) {
      const span = m.indices[i];
      captures.push({
        index: i,
        name: names.get(i) ?? null,
        text: m[i] ?? null,
        start: span ? span[0] : null,
        end: span ? span[1] : null,
      });
    }
    matches.push({ index: matches.length, start, end, text: m[0], captures });

    if (!global) break;
    // A zero-length match would loop forever; step past it like String.matchAll does.
    if (m[0].length === 0) {
      regex.lastIndex = nextIndex(text, regex.lastIndex, unicode);
      if (sticky && regex.lastIndex > text.length) break;
    }
  }
  return { ok: true, matches, truncated };
}

/**
 * Preview String.prototype.replace with the user's flags.
 * Supports $1, $<name>, $&, $` and $' exactly as the engine does.
 */
export function replacePreview(pattern, flags, text, replacement) {
  try {
    return { ok: true, output: text.replace(new RegExp(pattern, normaliseFlags(flags)), replacement) };
  } catch (err) {
    return { ok: false, error: String(err.message) };
  }
}

/**
 * Everything that executes the user's regex, bundled so it can run in one
 * place (the worker): matches plus, when a replacement is given, its preview.
 */
export function runJob({ pattern, flags, text, groups, limit, replacement }) {
  const result = findMatches(pattern, flags, text, { groups, limit });
  if (result.ok && replacement !== undefined) {
    result.replaced = replacePreview(pattern, flags, text, replacement);
  }
  return result;
}

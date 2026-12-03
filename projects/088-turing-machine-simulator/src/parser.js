/**
 * Parser for a small, human-friendly Turing machine description language.
 *
 *   # comments start with '#'
 *   start: q0              # initial state (default: first state used)
 *   accept: done           # one or more halting states that accept
 *   reject: no             # one or more halting states that reject
 *   blank: _               # blank symbol (default "_")
 *
 *   q0 0 -> 0 R q0         # state read -> write move next
 *   q0 _ -> _ L carry
 *   q0 * -> * R q0         # '*' as read symbol matches anything;
 *                          # '*' as write symbol leaves the cell unchanged
 *
 * Moves are L (left), R (right) or S/N (stay). A machine also halts when
 * no rule matches the current (state, symbol) pair — that is treated as
 * an implicit reject unless the state is listed under accept.
 */

export const WILDCARD = '*';
const MOVES = { L: -1, R: 1, S: 0, N: 0 };

export class ParseError extends Error {
  constructor(message, line) {
    super(line ? `line ${line}: ${message}` : message);
    this.name = 'ParseError';
    this.line = line;
  }
}

/**
 * @typedef {{ write: string, move: -1|0|1, next: string, line: number }} Rule
 * @typedef {{
 *   start: string, accept: Set<string>, reject: Set<string>, blank: string,
 *   rules: Map<string, Map<string, Rule>>, states: Set<string>, alphabet: Set<string>
 * }} MachineSpec
 */

/** Parse source text into a MachineSpec. Throws ParseError on bad input. */
export function parseMachine(source) {
  /** @type {MachineSpec} */
  const spec = {
    start: null,
    accept: new Set(),
    reject: new Set(),
    blank: '_',
    rules: new Map(),
    states: new Set(),
    alphabet: new Set(),
  };

  const lines = source.split(/\r?\n/);
  lines.forEach((raw, idx) => {
    const lineNo = idx + 1;
    const text = raw.replace(/#.*/, '').trim();
    if (!text) return;

    // Directive lines: "key: value [value ...]"
    const directive = text.match(/^(start|accept|reject|blank)\s*:\s*(.*)$/i);
    if (directive) {
      const key = directive[1].toLowerCase();
      const values = directive[2].split(/[\s,]+/).filter(Boolean);
      if (values.length === 0) throw new ParseError(`'${key}' needs a value`, lineNo);
      if (key === 'start' || key === 'blank') {
        if (values.length !== 1) throw new ParseError(`'${key}' takes exactly one value`, lineNo);
        if (key === 'blank' && [...values[0]].length !== 1) {
          throw new ParseError('blank must be a single character', lineNo);
        }
        spec[key] = values[0];
      } else {
        values.forEach((v) => spec[key].add(v));
      }
      return;
    }

    // Rule lines: "state read -> write move next"
    const parts = text.split(/\s+/);
    const arrow = parts.indexOf('->');
    if (arrow !== 2 || parts.length !== 6) {
      throw new ParseError(`expected "state read -> write move next", got "${text}"`, lineNo);
    }
    const [state, read, , write, moveRaw, next] = parts;
    const move = MOVES[moveRaw.toUpperCase()];
    if (move === undefined) throw new ParseError(`unknown move '${moveRaw}' (use L, R or S)`, lineNo);
    for (const sym of [read, write]) {
      if ([...sym].length !== 1) throw new ParseError(`symbol '${sym}' must be one character`, lineNo);
    }

    if (!spec.rules.has(state)) spec.rules.set(state, new Map());
    const byState = spec.rules.get(state);
    if (byState.has(read)) {
      // A deterministic TM has at most one transition per (state, symbol).
      throw new ParseError(
        `duplicate rule for (${state}, ${read}); first defined on line ${byState.get(read).line}`,
        lineNo,
      );
    }
    byState.set(read, { write, move, next, line: lineNo });

    spec.states.add(state).add(next);
    if (read !== WILDCARD) spec.alphabet.add(read);
    if (write !== WILDCARD) spec.alphabet.add(write);
    if (spec.start === null) spec.start = state;
  });

  if (spec.start === null) throw new ParseError('machine has no rules and no start state');
  spec.states.add(spec.start);
  spec.accept.forEach((s) => spec.states.add(s));
  spec.reject.forEach((s) => spec.states.add(s));
  spec.alphabet.add(spec.blank);

  for (const s of spec.accept) {
    if (spec.reject.has(s)) throw new ParseError(`state '${s}' is both accept and reject`);
  }
  return spec;
}

/** Turn a spec back into canonical source text (useful for round-trips/export). */
export function formatMachine(spec) {
  const moveName = { [-1]: 'L', 0: 'S', 1: 'R' };
  const out = [`start: ${spec.start}`];
  if (spec.accept.size) out.push(`accept: ${[...spec.accept].join(' ')}`);
  if (spec.reject.size) out.push(`reject: ${[...spec.reject].join(' ')}`);
  if (spec.blank !== '_') out.push(`blank: ${spec.blank}`);
  out.push('');
  for (const [state, byRead] of spec.rules) {
    for (const [read, r] of byRead) {
      out.push(`${state} ${read} -> ${r.write} ${moveName[r.move]} ${r.next}`);
    }
  }
  return out.join('\n') + '\n';
}

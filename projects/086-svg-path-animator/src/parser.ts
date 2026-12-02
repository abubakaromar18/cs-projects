/**
 * Tokenizer and parser for the SVG path mini-language (the `d` attribute).
 *
 * Grammar summary (SVG 1.1 §8.3 / SVG 2 §9.3):
 *   path      := (command args*)*
 *   command   := one of M m L l H h V v C c S s Q q T t A a Z z
 *   args      := numbers, separated by whitespace and/or commas, where a
 *                sign or a second "." also starts a new number ("1-2.5.5" is
 *                1, -2.5, .5) and arc flags may be written without separators
 *                ("a1 1 0 01 5 5" has flags 0 and 1).
 *
 * A command letter may be followed by several argument groups; the letter is
 * then implicitly repeated. The one twist is moveto: extra pairs after M/m
 * are treated as L/l.
 */

export type CommandLetter =
  | "M" | "m" | "L" | "l" | "H" | "h" | "V" | "v"
  | "C" | "c" | "S" | "s" | "Q" | "q" | "T" | "t"
  | "A" | "a" | "Z" | "z";

/** One parsed command with its numeric arguments, exactly as written (still relative if lowercase). */
export interface PathCommand {
  type: CommandLetter;
  args: number[];
}

export class PathParseError extends Error {
  constructor(message: string, readonly index: number) {
    super(`${message} at index ${index}`);
    this.name = "PathParseError";
  }
}

/** Number of arguments each command consumes per repetition. */
export const ARITY: Record<string, number> = {
  M: 2, L: 2, H: 1, V: 1, C: 6, S: 4, Q: 4, T: 2, A: 7, Z: 0,
};

const COMMAND_RE = /[MmLlHhVvCcSsQqTtAaZz]/;
const NUMBER_RE = /^[+-]?(?:\d+\.?\d*|\.\d+)(?:[eE][+-]?\d+)?/;

/** Cursor-based scanner. Kept tiny on purpose: the language is regular apart from arc flags. */
class Scanner {
  pos = 0;
  constructor(readonly src: string) {}

  skipSeparators(): void {
    while (this.pos < this.src.length && /[\s,]/.test(this.src[this.pos]!)) this.pos++;
  }

  atEnd(): boolean {
    this.skipSeparators();
    return this.pos >= this.src.length;
  }

  peekIsCommand(): boolean {
    this.skipSeparators();
    return COMMAND_RE.test(this.src[this.pos] ?? "");
  }

  readCommand(): CommandLetter {
    this.skipSeparators();
    const ch = this.src[this.pos];
    if (ch === undefined || !COMMAND_RE.test(ch)) {
      throw new PathParseError(`Expected a command letter but found "${ch ?? "end of input"}"`, this.pos);
    }
    this.pos++;
    return ch as CommandLetter;
  }

  readNumber(): number {
    this.skipSeparators();
    const m = NUMBER_RE.exec(this.src.slice(this.pos));
    if (!m) {
      throw new PathParseError(`Expected a number but found "${this.src[this.pos] ?? "end of input"}"`, this.pos);
    }
    this.pos += m[0].length;
    return Number(m[0]);
  }

  /** Arc flags are a single "0" or "1" and need no separator after them. */
  readFlag(): number {
    this.skipSeparators();
    const ch = this.src[this.pos];
    if (ch !== "0" && ch !== "1") {
      throw new PathParseError(`Expected an arc flag (0 or 1) but found "${ch ?? "end of input"}"`, this.pos);
    }
    this.pos++;
    return ch === "1" ? 1 : 0;
  }
}

/** Parse a path string into a flat list of commands (one entry per argument group). */
export function parsePath(d: string): PathCommand[] {
  const s = new Scanner(d);
  const out: PathCommand[] = [];
  if (s.atEnd()) return out;

  let first = true;
  while (!s.atEnd()) {
    const letter = s.readCommand();
    if (first && letter !== "M" && letter !== "m") {
      throw new PathParseError("A path must start with a moveto (M or m)", s.pos - 1);
    }
    first = false;

    const upper = letter.toUpperCase();
    const arity = ARITY[upper]!;
    if (arity === 0) {
      out.push({ type: letter, args: [] });
      continue;
    }

    // Read one or more argument groups until the next command letter.
    let current: CommandLetter = letter;
    let groups = 0;
    do {
      const args: number[] = [];
      for (let i = 0; i < arity; i++) {
        // Arc args 3 and 4 (0-based) are the large-arc and sweep flags.
        args.push(upper === "A" && (i === 3 || i === 4) ? s.readFlag() : s.readNumber());
      }
      out.push({ type: current, args });
      groups++;
      // Implicit repetition of moveto becomes lineto.
      if (current === "M") current = "L";
      else if (current === "m") current = "l";
    } while (!s.atEnd() && !s.peekIsCommand());

    if (groups === 0) throw new PathParseError(`Command ${letter} has no arguments`, s.pos);
  }
  return out;
}

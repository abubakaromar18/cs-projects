/**
 * An infinite (in both directions) tape backed by a sparse Map.
 *
 * Only non-blank cells are stored, so a machine that wanders far away
 * from the input costs memory proportional to what it actually wrote,
 * not to how far the head travelled.
 */
export class Tape {
  /**
   * @param {string|string[]} input  initial contents, written from position 0
   * @param {string} blank           the blank symbol (default "_")
   */
  constructor(input = '', blank = '_') {
    this.blank = blank;
    /** @type {Map<number,string>} */
    this.cells = new Map();
    const symbols = typeof input === 'string' ? [...input] : input;
    symbols.forEach((s, i) => this.write(i, s));
  }

  read(pos) {
    return this.cells.get(pos) ?? this.blank;
  }

  write(pos, symbol) {
    // Writing a blank erases the cell so the Map stays sparse.
    if (symbol === this.blank) this.cells.delete(pos);
    else this.cells.set(pos, symbol);
  }

  /** Smallest and largest non-blank positions, or null for an empty tape. */
  bounds() {
    if (this.cells.size === 0) return null;
    let min = Infinity;
    let max = -Infinity;
    for (const k of this.cells.keys()) {
      if (k < min) min = k;
      if (k > max) max = k;
    }
    return { min, max };
  }

  /** Cells in [from, to] inclusive, blanks included. */
  slice(from, to) {
    const out = [];
    for (let i = from; i <= to; i++) out.push(this.read(i));
    return out;
  }

  /** The written portion of the tape as a string (blank-trimmed). */
  contents() {
    const b = this.bounds();
    return b ? this.slice(b.min, b.max).join('') : '';
  }

  /** Number of non-blank cells (e.g. the "score" of a busy beaver). */
  countNonBlank() {
    return this.cells.size;
  }

  clone() {
    const t = new Tape('', this.blank);
    t.cells = new Map(this.cells);
    return t;
  }
}

// Splits the test text into flat, non-overlapping segments for rendering.
//
// Matches never overlap each other, but capture groups nest inside a match
// (and may overlap each other only by nesting). We collect every boundary
// offset — match edges and capture edges — then sweep left to right. Each
// resulting segment knows which match covers it and which capture group is
// the *innermost* one there (the one with the smallest span), which is the
// colour the user should see.
//
// Zero-length matches (e.g. /\b/g or /(?=x)/g) have no text to colour, so
// they are emitted as empty "marker" segments the UI draws as a caret.

/**
 * @param {string} text
 * @param {Array<{index:number,start:number,end:number,captures:Array}>} matches
 * @returns {Array<{text:string,start:number,end:number,match:number|null,group:number|null,marker?:true}>}
 */
export function segment(text, matches) {
  const segments = [];
  let cursor = 0;

  const plain = (to) => {
    if (to > cursor) segments.push({ text: text.slice(cursor, to), start: cursor, end: to, match: null, group: null });
    cursor = Math.max(cursor, to);
  };

  for (const m of matches) {
    plain(m.start);
    if (m.start === m.end) {
      segments.push({ text: '', start: m.start, end: m.start, match: m.index, group: null, marker: true });
      continue;
    }

    const spans = m.captures.filter((c) => c.start !== null && c.end > c.start);
    const cuts = new Set([m.start, m.end]);
    for (const c of spans) {
      cuts.add(c.start);
      cuts.add(c.end);
    }
    const points = [...cuts].sort((a, b) => a - b);

    for (let i = 0; i < points.length - 1; i++) {
      const [from, to] = [points[i], points[i + 1]];
      // Innermost covering capture = smallest span; ties go to the later
      // (deeper-numbered) group, since nested groups open after their parent.
      let best = null;
      for (const c of spans) {
        if (c.start <= from && c.end >= to) {
          if (!best || c.end - c.start < best.end - best.start || c.end - c.start === best.end - best.start) best = c;
        }
      }
      segments.push({ text: text.slice(from, to), start: from, end: to, match: m.index, group: best ? best.index : null });
    }
    cursor = m.end;
  }
  plain(text.length);
  return segments;
}

/** A deterministic colour slot (0–5) for a group number, shared by all views. */
export const groupSlot = (groupIndex) => (groupIndex - 1) % 6;

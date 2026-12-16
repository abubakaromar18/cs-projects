/** Hit-testing arithmetic for drag and drop. No DOM access, so it is trivially testable. */

export interface Span {
  start: number;
  end: number;
}

/**
 * Slot into which an item centred at `position` should drop, given the other
 * items in order: the number of items whose midpoint it has passed.
 *
 * Because the preview shifts neighbours out of the way, an item that has just
 * been passed moves *further* from the dragged one. That built-in hysteresis
 * is what keeps the preview from flickering at a boundary.
 */
export function insertionIndex(items: readonly Span[], position: number): number {
  const index = items.findIndex(({ start, end }) => position < (start + end) / 2);
  return index === -1 ? items.length : index;
}

/** Index of the span containing `position`, or else the closest one; -1 if there are none. */
export function nearestSpan(spans: readonly Span[], position: number): number {
  let best = -1;
  let bestDistance = Number.POSITIVE_INFINITY;
  spans.forEach(({ start, end }, i) => {
    const distance = Math.max(start - position, position - end, 0);
    if (distance < bestDistance) {
      best = i;
      bestDistance = distance;
    }
  });
  return best;
}

/**
 * Auto-scroll speed in pixels per frame: zero in the middle of a container,
 * ramping up to `max` across a `zone`-wide strip at either edge.
 */
export function edgeScrollSpeed(position: number, { start, end }: Span, zone = 56, max = 14): number {
  const size = Math.min(zone, (end - start) / 2);
  if (size <= 0) return 0;
  const before = start + size - position;
  const after = position - (end - size);
  if (before > 0) return -max * Math.min(before / size, 1);
  if (after > 0) return max * Math.min(after / size, 1);
  return 0;
}

import type { Board, Column } from './types';

/**
 * Pure move operations. They are used twice: to render the live preview while
 * something is being dragged, and by the reducer to commit the drop. Sharing
 * them guarantees that what you see mid-drag is what you get.
 *
 * Every index means "position in the destination list *after* the moved item
 * has been taken out", which removes the usual off-by-one when an item moves
 * down within its own list.
 *
 * A move that changes nothing returns the same board reference.
 */

const clamp = (n: number, max: number) => Math.max(0, Math.min(n, max));

export const without = (ids: readonly string[], id: string): string[] => ids.filter((x) => x !== id);

export function insertAt(ids: readonly string[], index: number, id: string): string[] {
  const at = clamp(index, ids.length);
  return [...ids.slice(0, at), id, ...ids.slice(at)];
}

export function columnOfCard(board: Board, cardId: string): Column | undefined {
  return Object.values(board.columns).find((column) => column.cardIds.includes(cardId));
}

export function moveCard(board: Board, cardId: string, toColumnId: string, toIndex: number): Board {
  const from = columnOfCard(board, cardId);
  const to = board.columns[toColumnId];
  if (!from || !to) return board;

  const rest = without(to.cardIds, cardId);
  const at = clamp(toIndex, rest.length);
  if (from.id === to.id && from.cardIds.indexOf(cardId) === at) return board;

  const columns = { ...board.columns };
  if (from.id !== to.id) columns[from.id] = { ...from, cardIds: without(from.cardIds, cardId) };
  columns[to.id] = { ...to, cardIds: insertAt(rest, at, cardId) };
  return { ...board, columns };
}

export function moveColumn(board: Board, columnId: string, toIndex: number): Board {
  const current = board.columnOrder.indexOf(columnId);
  if (current === -1) return board;
  const rest = without(board.columnOrder, columnId);
  const at = clamp(toIndex, rest.length);
  if (current === at) return board;
  return { ...board, columnOrder: insertAt(rest, at, columnId) };
}

/**
 * Translate a slot among the *visible* cards of a filtered column into an
 * index in the full list. The card lands directly after its visible upper
 * neighbour, so hidden cards are never shuffled relative to each other.
 *
 * Neither list may contain the card being moved.
 */
export function toFullIndex(
  fullIds: readonly string[],
  visibleIds: readonly string[],
  visibleIndex: number,
): number {
  if (visibleIds.length === 0) return fullIds.length;
  if (visibleIndex <= 0) return fullIds.indexOf(visibleIds[0]!);
  const above = visibleIds[Math.min(visibleIndex, visibleIds.length) - 1]!;
  return fullIds.indexOf(above) + 1;
}

import { moveCard, moveColumn, toFullIndex, without } from '../model/moves';
import type { BoardAction } from '../model/boardReducer';
import type { Board } from '../model/types';

/** What is being dragged and where it would land if dropped now. */
export type Drag = { mode: 'pointer' | 'keyboard' } & (
  | { kind: 'card'; id: string; toColumnId: string; toIndex: number }
  | { kind: 'column'; id: string; toIndex: number }
);

export type Direction = 'up' | 'down' | 'left' | 'right';

/** The board as it would look after the drop; this is what gets rendered mid-drag. */
export function previewDrag(board: Board, drag: Drag | null): Board {
  if (!drag) return board;
  return drag.kind === 'card'
    ? moveCard(board, drag.id, drag.toColumnId, drag.toIndex)
    : moveColumn(board, drag.id, drag.toIndex);
}

export const dropAction = (drag: Drag): BoardAction =>
  drag.kind === 'card'
    ? { type: 'card/move', id: drag.id, toColumnId: drag.toColumnId, toIndex: drag.toIndex }
    : { type: 'column/move', id: drag.id, toIndex: drag.toIndex };

/**
 * One arrow-key step of a keyboard drag. Steps are counted in visible cards,
 * so a filtered board behaves the way it looks. Returns the same object when
 * the item is already at the edge.
 */
export function stepDrag(board: Board, drag: Drag, direction: Direction, isVisible: (cardId: string) => boolean): Drag {
  const delta = direction === 'up' || direction === 'left' ? -1 : 1;
  const horizontal = direction === 'left' || direction === 'right';

  if (drag.kind === 'column') {
    const toIndex = drag.toIndex + delta;
    const inRange = toIndex >= 0 && toIndex < board.columnOrder.length;
    return horizontal && inRange ? { ...drag, toIndex } : drag;
  }

  const listOf = (columnId: string) => {
    const full = without(board.columns[columnId]?.cardIds ?? [], drag.id);
    return { full, visible: full.filter(isVisible) };
  };
  const current = listOf(drag.toColumnId);
  // Visible cards above the drop position == the card's visible slot.
  const slot = current.full.slice(0, drag.toIndex).filter(isVisible).length;

  if (horizontal) {
    const toColumnId = board.columnOrder[board.columnOrder.indexOf(drag.toColumnId) + delta];
    if (toColumnId === undefined) return drag;
    const { full, visible } = listOf(toColumnId);
    return { ...drag, toColumnId, toIndex: toFullIndex(full, visible, slot) };
  }

  const next = slot + delta;
  if (next < 0 || next > current.visible.length) return drag;
  return { ...drag, toIndex: toFullIndex(current.full, current.visible, next) };
}

/** Screen-reader description of the current drop position. */
export function describePosition(board: Board, drag: Drag, isVisible: (cardId: string) => boolean): string {
  if (drag.kind === 'column') return `position ${drag.toIndex + 1} of ${board.columnOrder.length}`;
  const column = board.columns[drag.toColumnId];
  if (!column) return '';
  const full = without(column.cardIds, drag.id);
  const slot = full.slice(0, drag.toIndex).filter(isVisible).length;
  return `${column.title}, position ${slot + 1} of ${full.filter(isVisible).length + 1}`;
}

export function dragName(board: Board, drag: Drag): string {
  return (drag.kind === 'card' ? board.cards[drag.id] : board.columns[drag.id])?.title ?? '';
}

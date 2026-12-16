import { columnOfCard, moveCard, moveColumn, without } from './moves';
import type { Board, CardDraft } from './types';

/**
 * Ids and timestamps are created by the caller and passed in, which keeps the
 * reducer pure (React StrictMode deliberately runs reducers twice).
 */
export type BoardAction =
  | { type: 'card/add'; id: string; columnId: string; draft: CardDraft; createdAt: number }
  | { type: 'card/update'; id: string; draft: CardDraft; columnId?: string }
  | { type: 'card/remove'; id: string }
  | { type: 'card/move'; id: string; toColumnId: string; toIndex: number }
  | { type: 'column/add'; id: string; title: string }
  | { type: 'column/update'; id: string; title?: string; wipLimit?: number | null }
  | { type: 'column/remove'; id: string }
  | { type: 'column/move'; id: string; toIndex: number }
  | { type: 'board/replace'; board: Board };

/** Trim text and drop blank or repeated labels (case-insensitive). */
export function cleanDraft(draft: CardDraft): CardDraft {
  const labels = new Map<string, string>();
  for (const raw of draft.labels) {
    const label = raw.trim();
    const key = label.toLowerCase();
    if (label && !labels.has(key)) labels.set(key, label);
  }
  return {
    title: draft.title.trim(),
    description: draft.description.trim(),
    priority: draft.priority,
    labels: [...labels.values()],
  };
}

const sameDraft = (a: CardDraft, b: CardDraft) =>
  a.title === b.title &&
  a.description === b.description &&
  a.priority === b.priority &&
  a.labels.length === b.labels.length &&
  a.labels.every((label, i) => label === b.labels[i]);

/** Any action that is invalid or has no effect returns the same reference. */
export function boardReducer(board: Board, action: BoardAction): Board {
  switch (action.type) {
    case 'card/add': {
      const column = board.columns[action.columnId];
      const draft = cleanDraft(action.draft);
      if (!column || !draft.title || board.cards[action.id]) return board;
      return {
        ...board,
        cards: { ...board.cards, [action.id]: { ...draft, id: action.id, createdAt: action.createdAt } },
        columns: {
          ...board.columns,
          [column.id]: { ...column, cardIds: [...column.cardIds, action.id] },
        },
      };
    }

    case 'card/update': {
      const card = board.cards[action.id];
      const draft = cleanDraft(action.draft);
      if (!card || !draft.title) return board;
      const updated = sameDraft(card, draft)
        ? board
        : { ...board, cards: { ...board.cards, [card.id]: { ...card, ...draft } } };
      const target = action.columnId;
      if (target === undefined || columnOfCard(board, card.id)?.id === target) return updated;
      return moveCard(updated, card.id, target, Number.POSITIVE_INFINITY);
    }

    case 'card/remove': {
      const column = columnOfCard(board, action.id);
      if (!column) return board;
      const { [action.id]: _removed, ...cards } = board.cards;
      return {
        ...board,
        cards,
        columns: {
          ...board.columns,
          [column.id]: { ...column, cardIds: without(column.cardIds, action.id) },
        },
      };
    }

    case 'card/move':
      return moveCard(board, action.id, action.toColumnId, action.toIndex);

    case 'column/add': {
      const title = action.title.trim();
      if (!title || board.columns[action.id]) return board;
      return {
        ...board,
        columns: { ...board.columns, [action.id]: { id: action.id, title, wipLimit: null, cardIds: [] } },
        columnOrder: [...board.columnOrder, action.id],
      };
    }

    case 'column/update': {
      const column = board.columns[action.id];
      if (!column) return board;
      const title = action.title?.trim() || column.title;
      let { wipLimit } = column;
      if (action.wipLimit === null) wipLimit = null;
      else if (action.wipLimit !== undefined && Number.isInteger(action.wipLimit) && action.wipLimit > 0) {
        wipLimit = action.wipLimit;
      }
      if (title === column.title && wipLimit === column.wipLimit) return board;
      return { ...board, columns: { ...board.columns, [column.id]: { ...column, title, wipLimit } } };
    }

    case 'column/remove': {
      const { [action.id]: removed, ...columns } = board.columns;
      if (!removed) return board;
      const doomed = new Set(removed.cardIds);
      return {
        columns,
        columnOrder: without(board.columnOrder, removed.id),
        cards: Object.fromEntries(Object.entries(board.cards).filter(([id]) => !doomed.has(id))),
      };
    }

    case 'column/move':
      return moveColumn(board, action.id, action.toIndex);

    case 'board/replace':
      return action.board;
  }
}

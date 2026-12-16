import { boardReducer, type BoardAction } from './boardReducer';
import type { Board } from './types';

export const HISTORY_LIMIT = 100;

/**
 * Undo/redo as a zipper over board snapshots. Snapshots are cheap because
 * boards are immutable and share all unchanged structure.
 */
export interface History {
  past: Board[];
  present: Board;
  future: Board[];
}

export type HistoryAction =
  | BoardAction
  | { type: 'undo' }
  | { type: 'redo' }
  /** Adopt a board saved by another tab. Clears history: undoing across it would erase their work. */
  | { type: 'sync'; board: Board };

export const createHistory = (board: Board): History => ({ past: [], present: board, future: [] });

export function historyReducer(history: History, action: HistoryAction): History {
  const { past, present, future } = history;
  switch (action.type) {
    case 'undo': {
      const previous = past.at(-1);
      return previous ? { past: past.slice(0, -1), present: previous, future: [present, ...future] } : history;
    }
    case 'redo': {
      const [next, ...rest] = future;
      return next ? { past: [...past, present], present: next, future: rest } : history;
    }
    case 'sync':
      return createHistory(action.board);
    default: {
      const next = boardReducer(present, action);
      // No-ops must not create empty undo steps or destroy the redo stack.
      if (next === present) return history;
      return { past: [...past, present].slice(-HISTORY_LIMIT), present: next, future: [] };
    }
  }
}

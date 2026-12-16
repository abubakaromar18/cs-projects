import type { Board } from '../model/types';
import { BoardFormatError, parseBoard, serializeBoard } from './parseBoard';

export const STORAGE_KEY = 'kanban-board';
export const BACKUP_KEY = 'kanban-board.unreadable';

export interface LoadResult {
  /** `null` when nothing usable is stored. */
  board: Board | null;
  warning: string | null;
}

/**
 * Accessing `window.localStorage` can itself throw (blocked site data), and
 * writes can exceed the quota, so every call is guarded and reported.
 */
export function loadBoard(): LoadResult {
  let json: string | null;
  try {
    json = window.localStorage.getItem(STORAGE_KEY);
  } catch {
    return { board: null, warning: 'Browser storage is unavailable, so changes will be lost when you leave.' };
  }
  if (json === null) return { board: null, warning: null };

  try {
    return { board: parseBoard(json), warning: null };
  } catch (error) {
    if (!(error instanceof BoardFormatError)) throw error;
    // The next save overwrites the main key, so keep the unreadable original.
    let kept = true;
    try {
      window.localStorage.setItem(BACKUP_KEY, json);
    } catch {
      kept = false;
    }
    const fate = kept ? `The original was kept in localStorage as "${BACKUP_KEY}".` : 'It could not be backed up.';
    return { board: null, warning: `The saved board could not be read (${error.message}). ${fate}` };
  }
}

/** Returns a warning when the board could not be saved. */
export function saveBoard(board: Board): string | null {
  try {
    window.localStorage.setItem(STORAGE_KEY, serializeBoard(board));
    return null;
  } catch {
    return 'Your latest changes could not be saved in this browser. Export the board to keep them.';
  }
}

import { useEffect, useReducer, useRef, useState } from 'react';
import { createHistory, historyReducer } from '../model/history';
import { sampleBoard } from '../model/sampleBoard';
import { loadBoard, saveBoard, STORAGE_KEY } from '../storage/boardStorage';
import { parseBoard } from '../storage/parseBoard';

/** Board state with undo/redo, saved to localStorage and synchronised between tabs. */
export function useBoard() {
  const [loaded] = useState(loadBoard);
  const [history, dispatch] = useReducer(historyReducer, loaded.board, (board) =>
    createHistory(board ?? sampleBoard()),
  );
  const [warning, setWarning] = useState(loaded.warning);
  const { present: board } = history;

  // The board known to match localStorage. It stops a tab from echoing back a
  // board it has just received, which would make two tabs overwrite each other.
  const stored = useRef(loaded.board);

  useEffect(() => {
    if (board === stored.current) return;
    const problem = saveBoard(board);
    if (problem) setWarning(problem);
    else stored.current = board;
  }, [board]);

  useEffect(() => {
    // `storage` only fires in the *other* tabs of the same origin.
    const onStorage = (event: StorageEvent) => {
      if (event.key !== STORAGE_KEY || event.newValue === null) return;
      try {
        const incoming = parseBoard(event.newValue);
        stored.current = incoming;
        dispatch({ type: 'sync', board: incoming });
      } catch {
        // Written by an incompatible version of the app: keep our own state.
      }
    };
    window.addEventListener('storage', onStorage);
    return () => window.removeEventListener('storage', onStorage);
  }, []);

  return {
    board,
    dispatch,
    canUndo: history.past.length > 0,
    canRedo: history.future.length > 0,
    warning,
    dismissWarning: () => setWarning(null),
  };
}

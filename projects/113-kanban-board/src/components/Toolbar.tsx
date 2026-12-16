import { useRef, useState, type Dispatch } from 'react';
import type { HistoryAction } from '../model/history';
import type { Filter } from '../model/filter';
import { PRIORITIES, type Board } from '../model/types';
import { parseBoard, serializeBoard } from '../storage/parseBoard';

interface Props {
  board: Board;
  dispatch: Dispatch<HistoryAction>;
  filter: Filter;
  onFilter: (filter: Filter) => void;
  canUndo: boolean;
  canRedo: boolean;
}

function download(board: Board) {
  const url = URL.createObjectURL(new Blob([serializeBoard(board, 2)], { type: 'application/json' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = `kanban-${new Date().toISOString().slice(0, 10)}.json`;
  link.click();
  // Revoke later: some browsers start reading the blob after click() returns.
  setTimeout(() => URL.revokeObjectURL(url), 10_000);
}

export function Toolbar({ board, dispatch, filter, onFilter, canUndo, canRedo }: Props) {
  const fileRef = useRef<HTMLInputElement>(null);
  const [importError, setImportError] = useState<string | null>(null);

  async function importFile(file: File) {
    try {
      dispatch({ type: 'board/replace', board: parseBoard(await file.text()) });
      setImportError(null);
    } catch (error) {
      setImportError(`Import failed: ${error instanceof Error ? error.message : 'unreadable file'}`);
    }
  }

  return (
    <header className="toolbar">
      <h1>Kanban board</h1>
      <input
        type="search"
        aria-label="Search cards"
        placeholder="Search cards"
        value={filter.text}
        onChange={(event) => onFilter({ ...filter, text: event.target.value })}
      />
      <select
        aria-label="Filter by priority"
        value={filter.priority}
        onChange={(event) => onFilter({ ...filter, priority: event.target.value as Filter['priority'] })}
      >
        <option value="all">Any priority</option>
        {PRIORITIES.map((priority) => (
          <option key={priority}>{priority}</option>
        ))}
      </select>
      <span className="spacer" />
      <button type="button" disabled={!canUndo} title="Ctrl+Z" onClick={() => dispatch({ type: 'undo' })}>
        Undo
      </button>
      <button type="button" disabled={!canRedo} title="Ctrl+Shift+Z" onClick={() => dispatch({ type: 'redo' })}>
        Redo
      </button>
      <button type="button" onClick={() => download(board)}>
        Export
      </button>
      <button type="button" onClick={() => fileRef.current?.click()}>
        Import
      </button>
      <input
        ref={fileRef}
        type="file"
        accept="application/json,.json"
        hidden
        aria-label="Import board file"
        onChange={(event) => {
          const file = event.target.files?.[0];
          // Reset so that choosing the same file again still fires `change`.
          event.target.value = '';
          if (file) void importFile(file);
        }}
      />
      {importError && (
        <p className="import-error" role="alert">
          {importError}
        </p>
      )}
    </header>
  );
}

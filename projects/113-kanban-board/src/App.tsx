import { useCallback, useEffect, useMemo, useState } from 'react';
import { CardDialog, type DialogTarget } from './components/CardDialog';
import { CardFace } from './components/CardFace';
import { ColumnView } from './components/ColumnView';
import { InlineForm } from './components/InlineForm';
import { Toolbar } from './components/Toolbar';
import { dragName, previewDrag } from './dnd/drag';
import { useBoardDrag } from './dnd/useBoardDrag';
import { useBoard } from './hooks/useBoard';
import { isFiltering, matchesFilter, NO_FILTER } from './model/filter';
import { columnOfCard } from './model/moves';

const isTextField = (target: EventTarget | null) =>
  target instanceof HTMLElement && target.matches('input, textarea, select');

export function App() {
  const { board, dispatch, canUndo, canRedo, warning, dismissWarning } = useBoard();
  const [filter, setFilter] = useState(NO_FILTER);
  const [dialog, setDialog] = useState<DialogTarget | null>(null);

  const isVisible = useCallback(
    (cardId: string) => {
      const card = board.cards[cardId];
      return card !== undefined && matchesFilter(card, filter);
    },
    [board.cards, filter],
  );

  const { drag, announcement, overlayRef, overlaySize, rootProps } = useBoardDrag({ board, isVisible, dispatch });
  const preview = useMemo(() => previewDrag(board, drag), [board, drag]);

  const dragging = drag !== null;
  const dialogOpen = dialog !== null;
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (!(event.ctrlKey || event.metaKey) || event.altKey) return;
      // Text fields keep their native undo.
      if (dragging || dialogOpen || isTextField(event.target)) return;
      const key = event.key.toLowerCase();
      if (key === 'z') dispatch({ type: event.shiftKey ? 'redo' : 'undo' });
      else if (key === 'y') dispatch({ type: 'redo' });
      else return;
      event.preventDefault();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [dispatch, dragging, dialogOpen]);

  const editedCard = dialog?.mode === 'edit' ? board.cards[dialog.cardId] : undefined;
  const dialogColumnId =
    dialog?.mode === 'create' ? dialog.columnId : editedCard && columnOfCard(board, editedCard.id)?.id;

  const draggedCard = drag?.kind === 'card' ? board.cards[drag.id] : undefined;
  const draggedColumn = drag?.kind === 'column' ? board.columns[drag.id] : undefined;

  return (
    <div className={dragging && drag.mode === 'pointer' ? 'app is-dragging' : 'app'}>
      <Toolbar
        board={board}
        dispatch={dispatch}
        filter={filter}
        onFilter={setFilter}
        canUndo={canUndo}
        canRedo={canRedo}
      />

      {warning && (
        <div className="warning" role="alert">
          <span>{warning}</span>
          <button type="button" onClick={dismissWarning}>
            Dismiss
          </button>
        </div>
      )}

      <p id="drag-help" className="sr-only">
        Press Enter to open. Press Space to pick up, then use the arrow keys to move.
      </p>

      <main className="board" aria-label="Board" {...rootProps}>
        {preview.columnOrder.map((columnId) => {
          const column = preview.columns[columnId];
          if (!column) return null;
          return (
            <ColumnView
              key={columnId}
              column={column}
              // The dragged card stays visible even if the filter would hide it.
              cards={column.cardIds
                .filter((id) => isVisible(id) || (drag?.kind === 'card' && drag.id === id))
                .map((id) => preview.cards[id]!)}
              filtering={isFiltering(filter)}
              drag={drag}
              dispatch={dispatch}
              onOpenCard={(cardId) => setDialog({ mode: 'edit', cardId })}
              onAddCard={() => setDialog({ mode: 'create', columnId })}
            />
          );
        })}
        <div className="add-column">
          <InlineForm
            buttonLabel="+ Add column"
            inputLabel="New column title"
            onSubmit={(title) => dispatch({ type: 'column/add', id: crypto.randomUUID(), title })}
          />
        </div>
      </main>

      {drag?.mode === 'pointer' && (
        <div ref={overlayRef} className="overlay" style={overlaySize} aria-hidden="true">
          {draggedCard && (
            <div className="card">
              <CardFace card={draggedCard} />
            </div>
          )}
          {draggedColumn && <div className="column column-ghost">{dragName(board, drag)}</div>}
        </div>
      )}

      <div className="sr-only" role="status">
        {announcement}
      </div>

      {dialog && dialogColumnId !== undefined && (
        <CardDialog
          key={editedCard?.id ?? 'new'}
          board={board}
          card={editedCard}
          columnId={dialogColumnId}
          onSave={(draft, columnId) => {
            if (editedCard) dispatch({ type: 'card/update', id: editedCard.id, draft, columnId });
            else dispatch({ type: 'card/add', id: crypto.randomUUID(), columnId, draft, createdAt: Date.now() });
          }}
          onDelete={() => editedCard && dispatch({ type: 'card/remove', id: editedCard.id })}
          onClose={() => setDialog(null)}
        />
      )}
    </div>
  );
}

import { useEffect, useRef, useState } from 'react';
import { PRIORITIES, type Board, type Card, type CardDraft, type Priority } from '../model/types';

export type DialogTarget = { mode: 'create'; columnId: string } | { mode: 'edit'; cardId: string };

interface Props {
  board: Board;
  /** Undefined when creating. */
  card: Card | undefined;
  columnId: string;
  onSave: (draft: CardDraft, columnId: string) => void;
  onDelete: () => void;
  onClose: () => void;
}

/**
 * Uses the native <dialog>, which supplies the focus trap, Escape handling and
 * inert background. The column picker is also the way to move a card without
 * dragging at all.
 */
export function CardDialog({ board, card, columnId, onSave, onDelete, onClose }: Props) {
  const ref = useRef<HTMLDialogElement>(null);
  const [title, setTitle] = useState(card?.title ?? '');
  const [description, setDescription] = useState(card?.description ?? '');
  const [priority, setPriority] = useState<Priority>(card?.priority ?? 'medium');
  const [labels, setLabels] = useState(card?.labels.join(', ') ?? '');
  const [column, setColumn] = useState(columnId);

  useEffect(() => {
    const dialog = ref.current;
    if (dialog && !dialog.open) dialog.showModal();
  }, []);

  // Closing the element (rather than unmounting it) lets the browser return
  // focus to the card that opened it; `onClose` then unmounts.
  const close = () => ref.current?.close();

  return (
    <dialog ref={ref} className="card-dialog" aria-labelledby="dialog-title" onClose={onClose}>
      <form
        onSubmit={(event) => {
          event.preventDefault();
          if (!title.trim()) return;
          onSave({ title, description, priority, labels: labels.split(',') }, column);
          close();
        }}
      >
        <h2 id="dialog-title">{card ? 'Edit card' : 'New card'}</h2>
        <label>
          Title
          <input value={title} required maxLength={200} autoFocus onChange={(e) => setTitle(e.target.value)} />
        </label>
        <label>
          Description
          <textarea value={description} rows={4} onChange={(e) => setDescription(e.target.value)} />
        </label>
        <div className="row">
          <label>
            Priority
            <select value={priority} onChange={(e) => setPriority(e.target.value as Priority)}>
              {PRIORITIES.map((p) => (
                <option key={p}>{p}</option>
              ))}
            </select>
          </label>
          <label>
            Column
            <select value={column} onChange={(e) => setColumn(e.target.value)}>
              {board.columnOrder.map((id) => (
                <option key={id} value={id}>
                  {board.columns[id]?.title}
                </option>
              ))}
            </select>
          </label>
        </div>
        <label>
          Labels (comma separated)
          <input value={labels} onChange={(e) => setLabels(e.target.value)} />
        </label>
        <div className="row actions">
          {card && (
            <button
              type="button"
              className="danger"
              onClick={() => {
                onDelete();
                close();
              }}
            >
              Delete
            </button>
          )}
          <span className="spacer" />
          <button type="button" onClick={close}>
            Cancel
          </button>
          <button type="submit" className="primary">
            Save
          </button>
        </div>
      </form>
    </dialog>
  );
}

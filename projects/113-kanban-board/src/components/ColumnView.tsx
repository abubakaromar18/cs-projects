import type { Dispatch } from 'react';
import type { Drag } from '../dnd/drag';
import type { BoardAction } from '../model/boardReducer';
import type { Card, Column } from '../model/types';
import { CardFace } from './CardFace';
import { EditableText } from './EditableText';

interface Props {
  column: Column;
  /** The cards to show, after filtering. */
  cards: Card[];
  filtering: boolean;
  drag: Drag | null;
  dispatch: Dispatch<BoardAction>;
  onOpenCard: (cardId: string) => void;
  onAddCard: () => void;
}

const itemState = (drag: Drag | null, kind: Drag['kind'], id: string) =>
  drag?.kind === kind && drag.id === id ? (drag.mode === 'pointer' ? ' is-placeholder' : ' is-lifted') : '';

export function ColumnView({ column, cards, filtering, drag, dispatch, onOpenCard, onAddCard }: Props) {
  const total = column.cardIds.length;
  const overLimit = column.wipLimit !== null && total > column.wipLimit;

  return (
    <section
      className={`column${overLimit ? ' over-limit' : ''}${itemState(drag, 'column', column.id)}`}
      data-column-id={column.id}
      aria-label={column.title}
    >
      <header className="column-header" data-column-header>
        <span
          className="grip"
          data-grip
          data-drag-column={column.id}
          role="button"
          tabIndex={0}
          aria-label={`Move column ${column.title}`}
          aria-describedby="drag-help"
        >
          ⠿
        </span>
        <h2>
          <EditableText
            value={column.title}
            label="Column title"
            onChange={(title) => dispatch({ type: 'column/update', id: column.id, title })}
          />
        </h2>
        <span className="count" title={overLimit ? 'Over the work-in-progress limit' : undefined}>
          {filtering && `${cards.length} of `}
          {total}
          {overLimit && <span className="sr-only"> (over the limit)</span>}
        </span>
        <label className="limit">
          <span>Limit</span>
          <input
            type="number"
            min={1}
            placeholder="–"
            aria-label={`Card limit for ${column.title}`}
            value={column.wipLimit ?? ''}
            onChange={({ target }) =>
              dispatch({
                type: 'column/update',
                id: column.id,
                wipLimit: target.value === '' ? null : Number(target.value),
              })
            }
          />
        </label>
        <button
          type="button"
          className="icon"
          aria-label={`Delete column ${column.title}`}
          title="Delete column and its cards (can be undone)"
          onClick={() => dispatch({ type: 'column/remove', id: column.id })}
        >
          ×
        </button>
      </header>

      <ol className="card-list" data-card-list>
        {cards.map((card) => (
          <li key={card.id} data-card-id={card.id}>
            <div
              className={`card${itemState(drag, 'card', card.id)}`}
              data-drag-card={card.id}
              role="button"
              tabIndex={0}
              aria-label={`${card.title}, ${card.priority} priority`}
              aria-describedby="drag-help"
              onClick={() => onOpenCard(card.id)}
              onKeyDown={(event) => {
                if (event.key === 'Enter') {
                  event.preventDefault();
                  onOpenCard(card.id);
                }
              }}
            >
              <CardFace card={card} />
            </div>
          </li>
        ))}
        {cards.length === 0 && <li className="empty">{total > 0 ? 'No matching cards' : 'No cards yet'}</li>}
      </ol>

      <button type="button" className="add-card" aria-label={`Add card to ${column.title}`} onClick={onAddCard}>
        + Add card
      </button>
    </section>
  );
}

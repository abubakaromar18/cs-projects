import type { Card } from '../model/types';

/** The visual content of a card, shared by the board and the drag overlay. */
export function CardFace({ card }: { card: Card }) {
  return (
    <>
      <span className="grip" data-grip aria-hidden="true">
        ⠿
      </span>
      <span className="card-text">
        <span className="card-title">{card.title}</span>
        {card.description && <span className="card-description">{card.description}</span>}
        <span className="card-meta">
          <span className={`priority priority-${card.priority}`}>{card.priority}</span>
          {card.labels.map((label) => (
            <span key={label} className="label">
              {label}
            </span>
          ))}
        </span>
      </span>
    </>
  );
}

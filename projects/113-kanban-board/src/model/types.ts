export const PRIORITIES = ['low', 'medium', 'high'] as const;
export type Priority = (typeof PRIORITIES)[number];

/** The user-editable part of a card. */
export interface CardDraft {
  title: string;
  description: string;
  priority: Priority;
  labels: string[];
}

export interface Card extends CardDraft {
  id: string;
  /** Epoch milliseconds. */
  createdAt: number;
}

export interface Column {
  id: string;
  title: string;
  /** Soft work-in-progress limit; `null` means unlimited. */
  wipLimit: number | null;
  cardIds: string[];
}

/**
 * Normalised board: entities live in lookup tables and ordering lives in id
 * arrays, so a move edits one or two short arrays and never copies a card.
 *
 * Invariants (kept by the reducer, checked by `parseBoard`):
 *  - `columnOrder` is a permutation of the keys of `columns`
 *  - every card id appears in exactly one column, exactly once
 */
export interface Board {
  columns: Record<string, Column>;
  columnOrder: string[];
  cards: Record<string, Card>;
}

import type { Board, Card } from '../src/model/types';

/** `makeBoard({ a: ['1', '2'], b: [] })` builds a board with cards titled "Card 1", ... */
export function makeBoard(layout: Record<string, string[]>): Board {
  const board: Board = { columns: {}, columnOrder: Object.keys(layout), cards: {} };
  for (const [id, cardIds] of Object.entries(layout)) {
    board.columns[id] = { id, title: `Column ${id}`, wipLimit: null, cardIds };
    for (const cardId of cardIds) board.cards[cardId] = makeCard(cardId);
  }
  return board;
}

export const makeCard = (id: string, extra: Partial<Card> = {}): Card => ({
  id,
  title: `Card ${id}`,
  description: '',
  priority: 'medium',
  labels: [],
  createdAt: 0,
  ...extra,
});

export const layoutOf = (board: Board) =>
  Object.fromEntries(board.columnOrder.map((id) => [id, board.columns[id]!.cardIds]));

/** Small seeded PRNG (mulberry32), so randomised tests are reproducible. */
export function random(seed: number) {
  return (max: number) => {
    seed = (seed + 0x6d2b79f5) | 0;
    let t = Math.imul(seed ^ (seed >>> 15), 1 | seed);
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t;
    return ((t ^ (t >>> 14)) >>> 0) % max;
  };
}

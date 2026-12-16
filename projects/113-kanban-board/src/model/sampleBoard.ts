import type { Board, Card, Column, Priority } from './types';

/** The board shown on a first visit. */
export function sampleBoard(now = Date.now()): Board {
  const card = (id: string, title: string, priority: Priority, labels: string[], description = ''): Card => ({
    id,
    title,
    description,
    priority,
    labels,
    createdAt: now,
  });
  const cards = [
    card('welcome', 'Drag me to another column', 'high', ['start here'], 'Use a mouse, the grip on touch screens, or Space and the arrow keys.'),
    card('search', 'Find cards with the search box', 'low', ['tips']),
    card('export', 'Export the board as JSON', 'low', ['tips'], 'Exports can be imported again in any browser.'),
    card('limits', 'Set a WIP limit on a column', 'medium', ['tips'], 'Use the limit field in the column header. The column is flagged once it goes over.'),
    card('undo', 'Press Ctrl+Z to undo', 'medium', ['tips']),
    card('create', 'Create the board', 'medium', []),
  ];
  const columns: Column[] = [
    { id: 'todo', title: 'To do', wipLimit: null, cardIds: ['welcome', 'search', 'export'] },
    { id: 'doing', title: 'In progress', wipLimit: 3, cardIds: ['limits', 'undo'] },
    { id: 'done', title: 'Done', wipLimit: null, cardIds: ['create'] },
  ];
  return {
    cards: Object.fromEntries(cards.map((c) => [c.id, c])),
    columns: Object.fromEntries(columns.map((c) => [c.id, c])),
    columnOrder: columns.map((c) => c.id),
  };
}

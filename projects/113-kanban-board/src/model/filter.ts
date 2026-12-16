import type { Card, Priority } from './types';

export interface Filter {
  text: string;
  priority: Priority | 'all';
}

export const NO_FILTER: Filter = { text: '', priority: 'all' };

export const isFiltering = (filter: Filter) => filter.text.trim() !== '' || filter.priority !== 'all';

/** Every whitespace-separated term must occur somewhere in the card. */
export function matchesFilter(card: Card, filter: Filter): boolean {
  if (filter.priority !== 'all' && card.priority !== filter.priority) return false;
  const haystack = [card.title, card.description, ...card.labels].join('\n').toLowerCase();
  return filter.text
    .toLowerCase()
    .split(/\s+/)
    .every((term) => haystack.includes(term));
}

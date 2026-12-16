import { cleanDraft } from '../model/boardReducer';
import { PRIORITIES, type Board, type Card, type Column, type Priority } from '../model/types';

export const SCHEMA_VERSION = 1;

export class BoardFormatError extends Error {
  override name = 'BoardFormatError';
}

/** Starting with an alphanumeric rules out `__proto__` as a record key. */
const ID = /^[a-z0-9][\w-]{0,63}$/i;

type Json = Record<string, unknown>;

function check(condition: boolean, message: string): asserts condition {
  if (!condition) throw new BoardFormatError(message);
}

function object(value: unknown, what: string): Json {
  check(typeof value === 'object' && value !== null && !Array.isArray(value), `${what} must be an object`);
  return value as Json;
}

function text(value: unknown, what: string): string {
  check(typeof value === 'string', `${what} must be text`);
  return value;
}

function ids(value: unknown, what: string): string[] {
  check(Array.isArray(value), `${what} must be a list`);
  for (const id of value) check(typeof id === 'string' && ID.test(id), `${what} contains an invalid id`);
  return value as string[];
}

function parseCard(id: string, value: unknown): Card {
  const what = `Card "${id}"`;
  const raw = object(value, what);
  check(raw.id === id, `${what} has a mismatched id`);
  check(PRIORITIES.includes(raw.priority as Priority), `${what} has an unknown priority`);
  check(Array.isArray(raw.labels), `${what} labels must be a list`);
  check(typeof raw.createdAt === 'number' && Number.isFinite(raw.createdAt), `${what} has an invalid date`);
  const draft = cleanDraft({
    title: text(raw.title, `${what} title`),
    description: text(raw.description, `${what} description`),
    priority: raw.priority as Priority,
    labels: raw.labels.map((label) => text(label, `${what} label`)),
  });
  check(draft.title !== '', `${what} has no title`);
  return { id, ...draft, createdAt: raw.createdAt };
}

function parseColumn(id: string, value: unknown): Column {
  const what = `Column "${id}"`;
  const raw = object(value, what);
  check(raw.id === id, `${what} has a mismatched id`);
  const title = text(raw.title, `${what} title`).trim();
  check(title !== '', `${what} has no title`);
  const limit = raw.wipLimit;
  check(limit === null || (Number.isInteger(limit) && (limit as number) > 0), `${what} has an invalid limit`);
  return { id, title, wipLimit: limit as number | null, cardIds: ids(raw.cardIds, `${what} cards`) };
}

/**
 * Parse, don't validate: turn untrusted JSON (an imported file, or whatever is
 * in localStorage) into a `Board` whose invariants hold, or throw a
 * `BoardFormatError` with a readable reason. Unknown fields are dropped.
 */
export function parseBoard(json: string): Board {
  let data: unknown;
  try {
    data = JSON.parse(json);
  } catch {
    throw new BoardFormatError('Not valid JSON');
  }
  const file = object(data, 'File');
  check(file.version === SCHEMA_VERSION, `Unsupported board version: ${String(file.version)}`);
  const raw = object(file.board, 'Board');
  const rawColumns = object(raw.columns, 'Columns');
  const rawCards = object(raw.cards, 'Cards');

  const columnOrder = ids(raw.columnOrder, 'Column order');
  check(new Set(columnOrder).size === columnOrder.length, 'A column is listed twice');
  check(columnOrder.length === Object.keys(rawColumns).length, 'Column order does not match the columns');

  const columns: Board['columns'] = {};
  const cards: Board['cards'] = {};
  for (const columnId of columnOrder) {
    // hasOwn: ids such as "constructor" must not resolve through the prototype.
    check(Object.hasOwn(rawColumns, columnId), `Column "${columnId}" is missing`);
    const column = parseColumn(columnId, rawColumns[columnId]);
    columns[columnId] = column;
    for (const cardId of column.cardIds) {
      check(!Object.hasOwn(cards, cardId), `Card "${cardId}" is listed twice`);
      check(Object.hasOwn(rawCards, cardId), `Card "${cardId}" is missing`);
      cards[cardId] = parseCard(cardId, rawCards[cardId]);
    }
  }
  check(Object.keys(cards).length === Object.keys(rawCards).length, 'Some cards are not in any column');
  return { columns, columnOrder, cards };
}

export const serializeBoard = (board: Board, indent?: number): string =>
  JSON.stringify({ version: SCHEMA_VERSION, board }, null, indent);

import { describe, expect, it } from 'vitest';
import { boardReducer, cleanDraft } from '../src/model/boardReducer';
import { matchesFilter } from '../src/model/filter';
import { createHistory, HISTORY_LIMIT, historyReducer, type HistoryAction } from '../src/model/history';
import { moveCard, moveColumn, toFullIndex } from '../src/model/moves';
import { sampleBoard } from '../src/model/sampleBoard';
import type { CardDraft } from '../src/model/types';
import { parseBoard, serializeBoard } from '../src/storage/parseBoard';
import { layoutOf, makeBoard, makeCard, random } from './helpers';

const draft = (title: string): CardDraft => ({ title, description: '', priority: 'low', labels: [] });

describe('moveCard', () => {
  const board = makeBoard({ a: ['1', '2', '3'], b: ['4'], c: [] });

  it.each([
    ['down within a column', '1', 'a', 1, { a: ['2', '1', '3'], b: ['4'], c: [] }],
    ['to the end of its column', '1', 'a', 2, { a: ['2', '3', '1'], b: ['4'], c: [] }],
    ['up within a column', '3', 'a', 0, { a: ['3', '1', '2'], b: ['4'], c: [] }],
    ['into another column', '2', 'b', 0, { a: ['1', '3'], b: ['2', '4'], c: [] }],
    ['into an empty column', '4', 'c', 0, { a: ['1', '2', '3'], b: [], c: ['4'] }],
    ['past the end (clamped)', '2', 'b', 99, { a: ['1', '3'], b: ['4', '2'], c: [] }],
  ])('moves %s', (_, id, to, index, expected) => {
    expect(layoutOf(moveCard(board, id, to, index))).toEqual(expected);
  });

  it('returns the same reference when nothing changes', () => {
    expect(moveCard(board, '2', 'a', 1)).toBe(board);
    expect(moveCard(board, 'nope', 'a', 0)).toBe(board);
    expect(moveCard(board, '1', 'nope', 0)).toBe(board);
  });

  it('shares untouched columns and all cards', () => {
    const next = moveCard(board, '1', 'b', 0);
    expect(next.columns.c).toBe(board.columns.c);
    expect(next.cards).toBe(board.cards);
  });
});

describe('moveColumn', () => {
  const board = makeBoard({ a: [], b: [], c: [] });
  it('re-orders and detects no-ops', () => {
    expect(moveColumn(board, 'a', 2).columnOrder).toEqual(['b', 'c', 'a']);
    expect(moveColumn(board, 'c', 0).columnOrder).toEqual(['c', 'a', 'b']);
    expect(moveColumn(board, 'b', 1)).toBe(board);
  });
});

describe('toFullIndex', () => {
  const full = ['h1', 'v1', 'h2', 'v2', 'h3'];
  it.each([
    [0, 1], // directly before v1
    [1, 2], // directly after v1, before hidden h2
    [2, 4], // directly after v2
  ])('maps visible slot %i to index %i', (slot, index) => {
    expect(toFullIndex(full, ['v1', 'v2'], slot)).toBe(index);
  });
  it('appends when every card is hidden', () => {
    expect(toFullIndex(full, [], 0)).toBe(5);
  });
});

describe('boardReducer', () => {
  const board = makeBoard({ a: ['1', '2'], b: ['3'] });

  it('adds cleaned-up cards and rejects blank titles', () => {
    const add = (title: string) =>
      boardReducer(board, { type: 'card/add', id: 'n', columnId: 'b', draft: draft(title), createdAt: 5 });
    expect(add('  New  ').cards.n).toMatchObject({ title: 'New', createdAt: 5 });
    expect(layoutOf(add('New')).b).toEqual(['3', 'n']);
    expect(add('   ')).toBe(board);
  });

  it('removes blank and repeated labels', () => {
    expect(cleanDraft({ ...draft('x'), labels: [' ui ', 'UI', '', 'api'] }).labels).toEqual(['ui', 'api']);
  });

  it('edits and moves a card in one step', () => {
    const next = boardReducer(board, { type: 'card/update', id: '1', draft: draft('Renamed'), columnId: 'b' });
    expect(next.cards['1']!.title).toBe('Renamed');
    expect(layoutOf(next)).toEqual({ a: ['2'], b: ['3', '1'] });
  });

  it('keeps the position when an edit does not change the column', () => {
    const next = boardReducer(board, { type: 'card/update', id: '1', draft: draft('Renamed'), columnId: 'a' });
    expect(layoutOf(next).a).toEqual(['1', '2']);
  });

  it('deletes a column together with its cards', () => {
    const next = boardReducer(board, { type: 'column/remove', id: 'a' });
    expect(layoutOf(next)).toEqual({ b: ['3'] });
    expect(Object.keys(next.cards)).toEqual(['3']);
  });

  it('accepts only positive whole WIP limits', () => {
    const limit = (wipLimit: number | null) =>
      boardReducer(board, { type: 'column/update', id: 'a', wipLimit }).columns.a!.wipLimit;
    expect([limit(3), limit(0), limit(-1), limit(1.5), limit(Number.NaN), limit(null)]).toEqual([
      3, null, null, null, null, null,
    ]);
  });
});

describe('history', () => {
  const start = createHistory(makeBoard({ a: ['1', '2'], b: [] }));
  const move: HistoryAction = { type: 'card/move', id: '1', toColumnId: 'b', toIndex: 0 };

  it('undoes and redoes', () => {
    const moved = historyReducer(start, move);
    const undone = historyReducer(moved, { type: 'undo' });
    expect(undone.present).toBe(start.present);
    expect(historyReducer(undone, { type: 'redo' }).present).toBe(moved.present);
  });

  it('ignores no-ops, so they neither add steps nor clear redo', () => {
    const undone = historyReducer(historyReducer(start, move), { type: 'undo' });
    expect(historyReducer(undone, { type: 'card/move', id: '1', toColumnId: 'a', toIndex: 0 })).toBe(undone);
    expect(historyReducer(start, { type: 'undo' })).toBe(start);
    expect(historyReducer(start, { type: 'redo' })).toBe(start);
  });

  it('drops the redo branch after a new edit', () => {
    let state = historyReducer(historyReducer(start, move), { type: 'undo' });
    state = historyReducer(state, { type: 'card/remove', id: '2' });
    expect(state.future).toEqual([]);
  });

  it('is bounded', () => {
    let state = start;
    for (let i = 0; i < HISTORY_LIMIT + 20; i++) {
      state = historyReducer(state, { type: 'column/update', id: 'a', title: `T${i}` });
    }
    expect(state.past).toHaveLength(HISTORY_LIMIT);
  });
});

describe('matchesFilter', () => {
  const card = makeCard('1', { title: 'Fix login', description: 'OAuth redirect', labels: ['Auth'], priority: 'high' });
  it.each([
    ['', 'all', true],
    [' login  auth ', 'all', true],
    ['login billing', 'all', false],
    ['login', 'high', true],
    ['login', 'low', false],
  ] as const)('%j with priority %s → %s', (text, priority, expected) => {
    expect(matchesFilter(card, { text, priority })).toBe(expected);
  });
});

describe('random action sequences', () => {
  function* run(steps: number) {
    const rnd = random(113);
    let state = createHistory(sampleBoard(0));
    for (let i = 0; i < steps; i++) {
      const { columnOrder, cards } = state.present;
      const column = () => columnOrder[rnd(columnOrder.length || 1)] ?? 'none';
      const card = () => Object.keys(cards)[rnd(Object.keys(cards).length || 1)] ?? 'none';
      const options: HistoryAction[] = [
        { type: 'card/add', id: `c${i}`, columnId: column(), draft: draft(`Card ${i}`), createdAt: i },
        { type: 'card/move', id: card(), toColumnId: column(), toIndex: rnd(8) },
        { type: 'card/update', id: card(), draft: draft(`Edit ${i}`), columnId: column() },
        { type: 'column/move', id: column(), toIndex: rnd(6) },
        { type: 'card/remove', id: card() },
        rnd(3) ? { type: 'column/add', id: `k${i}`, title: `Col ${i}` } : { type: 'column/remove', id: column() },
        { type: 'undo' },
        { type: 'redo' },
      ];
      state = historyReducer(state, options[rnd(options.length)]!);
      yield state;
    }
  }

  it('never break the board invariants', () => {
    // parseBoard rejects any board whose invariants are broken.
    for (const { present } of run(3000)) expect(parseBoard(serializeBoard(present))).toEqual(present);
  });

  it('can be undone back to the start and redone to the end', () => {
    let state = [...run(HISTORY_LIMIT)].at(-1)!;
    const end = state.present;
    const steps = state.past.length;
    expect(steps).toBeGreaterThan(10);
    while (state.past.length > 0) state = historyReducer(state, { type: 'undo' });
    expect(state.present).toEqual(sampleBoard(0));
    for (let i = 0; i < steps; i++) state = historyReducer(state, { type: 'redo' });
    expect(state.present).toBe(end);
  });
});

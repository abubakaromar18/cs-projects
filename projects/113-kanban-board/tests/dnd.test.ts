import { describe, expect, it } from 'vitest';
import { describePosition, previewDrag, stepDrag, type Direction, type Drag } from '../src/dnd/drag';
import { edgeScrollSpeed, insertionIndex, nearestSpan } from '../src/dnd/geometry';
import { layoutOf, makeBoard } from './helpers';

describe('geometry', () => {
  const spans = [
    { start: 0, end: 100 },
    { start: 110, end: 210 },
  ];

  it('finds the insertion slot from midpoints', () => {
    expect([10, 49, 51, 159, 161].map((y) => insertionIndex(spans, y))).toEqual([0, 0, 1, 1, 2]);
    expect(insertionIndex([], 5)).toBe(0);
  });

  it('finds the containing or nearest span', () => {
    expect([-50, 50, 103, 108, 999].map((x) => nearestSpan(spans, x))).toEqual([0, 0, 0, 1, 1]);
    expect(nearestSpan([], 0)).toBe(-1);
  });

  it('scrolls only near the edges, faster towards them', () => {
    const box = { start: 0, end: 400 };
    expect(edgeScrollSpeed(200, box)).toBe(0);
    expect(edgeScrollSpeed(0, box)).toBe(-14);
    expect(edgeScrollSpeed(28, box)).toBe(-7);
    expect(edgeScrollSpeed(500, box)).toBe(14);
    expect(edgeScrollSpeed(0, { start: 0, end: 0 })).toBe(0);
  });
});

describe('stepDrag', () => {
  const board = makeBoard({ a: ['1', '2', '3'], b: ['4'], c: [] });
  const all = () => true;
  const run = (drag: Drag, steps: Direction[], visible: (id: string) => boolean = all) =>
    steps.reduce((d, step) => stepDrag(board, d, step, visible), drag);
  const card1: Drag = { mode: 'keyboard', kind: 'card', id: '1', toColumnId: 'a', toIndex: 0 };

  it('moves a card and stops at the edges', () => {
    expect(layoutOf(previewDrag(board, run(card1, ['down']))).a).toEqual(['2', '1', '3']);
    expect(layoutOf(previewDrag(board, run(card1, ['down', 'down', 'down']))).a).toEqual(['2', '3', '1']);
    expect(run(card1, ['up'])).toBe(card1);
    expect(run(card1, ['left'])).toBe(card1);
    expect(layoutOf(previewDrag(board, run(card1, ['right', 'right', 'right'])))).toEqual({
      a: ['2', '3'],
      b: ['4'],
      c: ['1'],
    });
  });

  it('steps over hidden cards', () => {
    const visible = (id: string) => id !== '2';
    expect(layoutOf(previewDrag(board, run(card1, ['down'], visible))).a).toEqual(['2', '3', '1']);
  });

  it('moves columns horizontally only', () => {
    const column: Drag = { mode: 'keyboard', kind: 'column', id: 'a', toIndex: 0 };
    expect(previewDrag(board, run(column, ['right'])).columnOrder).toEqual(['b', 'a', 'c']);
    expect(run(column, ['down'])).toBe(column);
  });

  it('describes the position', () => {
    expect(describePosition(board, run(card1, ['right']), all)).toBe('Column b, position 1 of 2');
  });
});

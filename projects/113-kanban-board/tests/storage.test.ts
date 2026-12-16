import { describe, expect, it, vi } from 'vitest';
import { BACKUP_KEY, loadBoard, saveBoard, STORAGE_KEY } from '../src/storage/boardStorage';
import { parseBoard, serializeBoard } from '../src/storage/parseBoard';
import { makeBoard } from './helpers';

const board = makeBoard({ a: ['1', '2'], b: [] });

/** Serialise the board after tampering with its JSON. */
const tampered = (change: (file: any) => void) => {
  const file = JSON.parse(serializeBoard(board));
  change(file);
  return JSON.stringify(file);
};

describe('parseBoard', () => {
  it('round-trips', () => {
    expect(parseBoard(serializeBoard(board))).toEqual(board);
  });

  it('drops unknown fields', () => {
    expect(parseBoard(tampered((f) => (f.board.cards['1'].extra = 1)))).toEqual(board);
  });

  it.each([
    ['invalid JSON', '{', /Not valid JSON/],
    ['a non-object', '[]', /File must be an object/],
    ['a newer version', tampered((f) => (f.version = 99)), /Unsupported board version: 99/],
    ['a card in two places', tampered((f) => f.board.columns.b.cardIds.push('1')), /listed twice/],
    ['a dangling card id', tampered((f) => f.board.columns.b.cardIds.push('9')), /"9" is missing/],
    ['an id found on Object.prototype', tampered((f) => f.board.columns.b.cardIds.push('constructor')), /is missing/],
    ['an orphaned card', tampered((f) => f.board.columns.a.cardIds.pop()), /not in any column/],
    ['an unlisted column', tampered((f) => f.board.columnOrder.pop()), /does not match/],
    ['a repeated column', tampered((f) => (f.board.columnOrder = ['a', 'a'])), /listed twice/],
    ['a bad priority', tampered((f) => (f.board.cards['1'].priority = 'urgent')), /unknown priority/],
    ['a bad limit', tampered((f) => (f.board.columns.a.wipLimit = -1)), /invalid limit/],
    ['an empty title', tampered((f) => (f.board.cards['1'].title = ' ')), /no title/],
    ['a __proto__ id', tampered((f) => f.board.columnOrder.push('__proto__')), /invalid id/],
  ])('rejects %s', (_, json, message) => {
    expect(() => parseBoard(json)).toThrow(message);
  });
});

describe('boardStorage', () => {
  it('saves and loads', () => {
    expect(loadBoard()).toEqual({ board: null, warning: null });
    expect(saveBoard(board)).toBeNull();
    expect(loadBoard()).toEqual({ board, warning: null });
  });

  it('backs up data it cannot read', () => {
    localStorage.setItem(STORAGE_KEY, 'garbage');
    const result = loadBoard();
    expect(result.board).toBeNull();
    expect(result.warning).toMatch(/could not be read/);
    expect(localStorage.getItem(BACKUP_KEY)).toBe('garbage');
  });

  it('reports a full or blocked store instead of throwing', () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new DOMException('full', 'QuotaExceededError');
    });
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new DOMException('blocked', 'SecurityError');
    });
    expect(saveBoard(board)).toMatch(/could not be saved/);
    expect(loadBoard().warning).toMatch(/unavailable/);
  });
});

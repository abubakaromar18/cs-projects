import { act, render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { App } from '../src/App';
import { STORAGE_KEY } from '../src/storage/boardStorage';
import { parseBoard, serializeBoard } from '../src/storage/parseBoard';
import { layoutOf, makeBoard } from './helpers';

const stored = () => parseBoard(localStorage.getItem(STORAGE_KEY)!);
const column = (id: string) => screen.getByRole('region', { name: `Column ${id}` });
const card = (id: string) => screen.getByRole('button', { name: new RegExp(`^Card ${id},`) });

/** Real pointer dragging needs layout, which jsdom lacks: see e2e/drag.test.cjs. */
describe('App', () => {
  beforeEach(() => {
    localStorage.setItem(STORAGE_KEY, serializeBoard(makeBoard({ a: ['1', '2'], b: ['3'] })));
  });

  it('shows and saves a sample board on the first visit', () => {
    localStorage.clear();
    render(<App />);
    expect(screen.getByRole('region', { name: 'To do' })).toBeInTheDocument();
    expect(stored().columnOrder).toHaveLength(3);
  });

  it('creates a card and restores it after a reload', async () => {
    const user = userEvent.setup();
    const { unmount } = render(<App />);
    await user.click(screen.getByRole('button', { name: 'Add card to Column b' }));
    await user.type(screen.getByLabelText('Title'), 'Write docs');
    await user.type(screen.getByLabelText(/Labels/), 'docs, docs, v1');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();

    unmount();
    render(<App />);
    expect(within(column('b')).getByText('Write docs')).toBeInTheDocument();
    expect(Object.values(stored().cards).find((c) => c.title === 'Write docs')?.labels).toEqual(['docs', 'v1']);
  });

  it('edits, moves and deletes a card from the dialog', async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.click(card('1'));
    await user.selectOptions(screen.getByLabelText('Column'), 'b');
    await user.click(screen.getByRole('button', { name: 'Save' }));
    expect(layoutOf(stored())).toEqual({ a: ['2'], b: ['3', '1'] });

    await user.click(card('1'));
    await user.click(screen.getByRole('button', { name: 'Delete' }));
    expect(layoutOf(stored())).toEqual({ a: ['2'], b: ['3'] });
  });

  it('drags a card with the keyboard, keeping focus, and commits one undo step', async () => {
    const user = userEvent.setup();
    render(<App />);
    act(() => card('1').focus());
    await user.keyboard(' ');
    expect(screen.getByRole('status')).toHaveTextContent('Picked up Card 1, Column a, position 1 of 2');
    await user.keyboard('{ArrowRight}{ArrowDown}');
    expect(within(column('b')).getByText('Card 1')).toBeInTheDocument();
    expect(card('1')).toHaveFocus();
    expect(layoutOf(stored()).a).toEqual(['1', '2']); // a preview only, nothing saved yet

    await user.keyboard('{Enter}');
    expect(screen.queryByRole('dialog')).not.toBeInTheDocument();
    expect(screen.getByRole('status')).toHaveTextContent('Dropped Card 1 in Column b, position 2 of 2');
    expect(layoutOf(stored())).toEqual({ a: ['2'], b: ['3', '1'] });

    await user.keyboard('{Control>}z{/Control}');
    expect(layoutOf(stored())).toEqual({ a: ['1', '2'], b: ['3'] });
    await user.keyboard('{Control>}{Shift>}z{/Shift}{/Control}');
    expect(layoutOf(stored())).toEqual({ a: ['2'], b: ['3', '1'] });
  });

  it('cancels a keyboard drag with Escape', async () => {
    const user = userEvent.setup();
    render(<App />);
    act(() => card('1').focus());
    await user.keyboard(' {ArrowRight}{Escape}');
    expect(within(column('a')).getByText('Card 1')).toBeInTheDocument();
    expect(screen.getByRole('button', { name: 'Undo' })).toBeDisabled();
  });

  it('re-orders columns with the keyboard', async () => {
    const user = userEvent.setup();
    render(<App />);
    act(() => screen.getByRole('button', { name: 'Move column Column a' }).focus());
    await user.keyboard(' {ArrowRight} ');
    expect(stored().columnOrder).toEqual(['b', 'a']);
  });

  it('adds, renames, limits and deletes columns', async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.click(screen.getByRole('button', { name: '+ Add column' }));
    await user.type(screen.getByLabelText('New column title'), 'Review{Enter}');
    await user.click(screen.getByRole('button', { name: 'Review' }));
    await user.keyboard('QA{Enter}');
    expect(screen.getByRole('region', { name: 'QA' })).toBeInTheDocument();

    await user.type(screen.getByLabelText('Card limit for Column a'), '1');
    expect(column('a')).toHaveTextContent('over the limit');

    await user.click(screen.getByRole('button', { name: 'Delete column Column a' }));
    expect(layoutOf(stored())).toMatchObject({ b: ['3'] });
    expect(stored().columns.a).toBeUndefined();
    await user.click(screen.getByRole('button', { name: 'Undo' }));
    expect(card('1')).toBeInTheDocument();
  });

  it('filters cards', async () => {
    const user = userEvent.setup();
    render(<App />);
    await user.type(screen.getByLabelText('Search cards'), 'card 2');
    expect(card('2')).toBeInTheDocument();
    expect(screen.queryByText('Card 1')).not.toBeInTheDocument();
    expect(column('a')).toHaveTextContent('1 of 2');
    expect(column('b')).toHaveTextContent('No matching cards');
  });

  it('imports a board, and rejects a broken file without changing anything', async () => {
    const user = userEvent.setup();
    render(<App />);
    const input = screen.getByLabelText('Import board file');
    const file = (content: string) => new File([content], 'board.json', { type: 'application/json' });

    await user.upload(input, file('{"version":1}'));
    expect(await screen.findByRole('alert')).toHaveTextContent('Import failed: Board must be an object');
    expect(card('1')).toBeInTheDocument();

    await user.upload(input, file(serializeBoard(makeBoard({ z: ['9'] }))));
    expect(await screen.findByText('Card 9')).toBeInTheDocument();
    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
  });

  it('adopts changes from another tab without writing them back', () => {
    render(<App />);
    const setItem = vi.spyOn(Storage.prototype, 'setItem');
    const newValue = serializeBoard(makeBoard({ a: ['7'] }));
    act(() => {
      window.dispatchEvent(new StorageEvent('storage', { key: STORAGE_KEY, newValue }));
    });
    expect(card('7')).toBeInTheDocument();
    expect(setItem).not.toHaveBeenCalled();
  });
});

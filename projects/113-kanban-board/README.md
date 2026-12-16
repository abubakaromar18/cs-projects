# Kanban Board

A React + TypeScript task board with drag-and-drop cards and columns, saved to `localStorage`.
The drag-and-drop is written from scratch on Pointer Events. React is the only runtime dependency.

![A card being dragged into the In progress column](docs/screenshot.png)

## Features

- **Drag cards and columns** with a mouse, pen, touch (using the `⠿` grip) or the keyboard. A live preview
  shows exactly where the item will land, and the board scrolls when you drag near an edge.
- **Cards** have a title, description, priority and labels. **Columns** can be added, renamed, re-ordered and
  deleted, and can have a soft work-in-progress limit that flags the column when it is exceeded.
- **Undo and redo** for every change, up to 100 steps.
- **Search and priority filter.** You can still drag while filtering, and hidden cards keep their places.
- **Saved automatically**, kept in sync between open tabs, with JSON export and import.
- **Accessible:** full keyboard operation, screen-reader announcements, and a column picker in the card dialog
  as an alternative to dragging. Light and dark themes follow the system setting.

| Key | Action |
| --- | --- |
| `Tab`, `Enter` | Focus a card, open it |
| `Space` | Pick up the focused card or column grip, and drop it |
| Arrow keys | Move the picked-up item |
| `Escape` | Cancel the drag |
| `Ctrl/Cmd+Z`, `Ctrl/Cmd+Shift+Z` or `Ctrl/Cmd+Y` | Undo, redo |

## Key CS concepts

| Concept | Where |
| --- | --- |
| **Normalised state:** entities in lookup tables, order in id arrays, so a move never copies a card | `model/types.ts` |
| **Pure reducer with structural sharing:** unchanged parts are reused, and "nothing changed" is a reference check | `model/boardReducer.ts` |
| **Undo/redo as a zipper** (past, present, future) over immutable snapshots | `model/history.ts` |
| **One function for preview and commit:** what you see mid-drag is what gets saved | `model/moves.ts`, `dnd/drag.ts` |
| **Finite state machine** for a drag: pressed → dragging → dropped or cancelled | `dnd/useBoardDrag.ts` |
| **Midpoint hit-testing with hysteresis,** so the preview never flickers at a boundary | `dnd/geometry.ts` |
| **Index mapping** between a filtered view and the full list | `model/moves.ts` (`toFullIndex`) |
| **Parse, don't validate:** untrusted JSON becomes a board whose invariants hold, or a readable error | `storage/parseBoard.ts` |
| **Property-style testing:** 3,000 random actions, checking the invariants after each | `tests/model.test.ts` |

### Design notes

- **Why not the HTML5 drag-and-drop API?** It does not work on most touch browsers, gives little control over the
  drag image, and has no keyboard support. Here both input styles update the same small `Drag` object.
- **Pointer capture goes on the board, not the card.** The preview re-creates the card's element when it changes
  column, and capture on a removed element would be lost.
- **Pointer moves do not re-render React.** The floating card is positioned directly, and state changes only when
  the drop position does.
- **Unreadable saved data is never discarded.** It is copied to the `kanban-board.unreadable` key and a warning is shown.

## Project layout

```
src/
  model/        board types, reducer, moves, history, filter (no React, no DOM)
  storage/      parsing, serialising, localStorage access
  dnd/          drag geometry, drag state, and the hook that connects them to events
  hooks/        useBoard: state + persistence + tab sync
  components/   column, card, dialog, toolbar
tests/          Vitest + Testing Library
e2e/            pointer and touch dragging in real Chromium
```

## Build, run, test

Requires Node.js 22.12 or newer.

```bash
npm install
npm run dev        # development server with hot reload
npm test           # unit and component tests
npm run build      # type-check and build into dist/
npm run preview    # serve the production build
```

The browser tests need Playwright, which is left out of the dependencies because it downloads a browser:

```bash
npm install --no-save playwright && npx playwright install chromium
npm run test:e2e
```

## Saved data

The board is one JSON document under the `localStorage` key `kanban-board`. Exports use the same format:

```json
{
  "version": 1,
  "board": {
    "columnOrder": ["todo"],
    "columns": { "todo": { "id": "todo", "title": "To do", "wipLimit": null, "cardIds": ["c1"] } },
    "cards": {
      "c1": { "id": "c1", "title": "Write docs", "description": "", "priority": "low", "labels": ["docs"], "createdAt": 1765800000000 }
    }
  }
}
```

## Limitations

- Data stays in one browser. Use export and import to move it.
- With two tabs open, the last change wins for the whole board, and receiving a change clears that tab's undo history.

## Possible extensions

- Several boards, or swimlanes within one.
- Due dates, checklists and card colours.
- Merging concurrent edits with a CRDT instead of last-write-wins.
- A backend with user accounts and live collaboration.
- List virtualisation for columns with thousands of cards.

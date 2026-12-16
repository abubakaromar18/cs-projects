import {
  useCallback,
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
  type KeyboardEvent as ReactKeyboardEvent,
  type MouseEvent as ReactMouseEvent,
  type PointerEvent as ReactPointerEvent,
} from 'react';
import type { BoardAction } from '../model/boardReducer';
import { columnOfCard, toFullIndex, without } from '../model/moves';
import type { Board } from '../model/types';
import { describePosition, dragName, dropAction, stepDrag, type Direction, type Drag } from './drag';
import { edgeScrollSpeed, insertionIndex, nearestSpan, type Span } from './geometry';

/** Pixels the pointer must travel before a press becomes a drag rather than a click. */
const DRAG_THRESHOLD = 5;

const ARROWS: Record<string, Direction> = {
  ArrowUp: 'up',
  ArrowDown: 'down',
  ArrowLeft: 'left',
  ArrowRight: 'right',
};

const INTERACTIVE = 'button, input, select, textarea, a';

/** A pointer press that is, or may become, a drag. Kept in a ref: it changes on every move. */
interface Press {
  pointerId: number;
  kind: Drag['kind'];
  id: string;
  startX: number;
  startY: number;
  x: number;
  y: number;
  /** Where inside the element it was grabbed, and the element's size. */
  grabX: number;
  grabY: number;
  width: number;
  height: number;
  active: boolean;
}

interface Options {
  board: Board;
  isVisible: (cardId: string) => boolean;
  dispatch: (action: BoardAction) => void;
}

const horizontalSpan = (el: Element): Span => {
  const { left, right } = el.getBoundingClientRect();
  return { start: left, end: right };
};
const verticalSpan = (el: Element): Span => {
  const { top, bottom } = el.getBoundingClientRect();
  return { start: top, end: bottom };
};

/**
 * Drag and drop for cards and columns with mouse, pen, touch and keyboard.
 *
 * Both input styles drive the same small `Drag` state, which the board renders
 * through `previewDrag`. Elements are found through data attributes, so the
 * view components know nothing about dragging:
 *   data-column-id / data-card-id       the draggable boxes
 *   data-card-list                      a column's scrolling list
 *   data-drag-card / data-drag-column   the focusable element that starts a drag
 *   data-grip                           the part that works for touch
 *   data-column-header                  mouse-draggable column area
 */
export function useBoardDrag(options: Options) {
  const rootRef = useRef<HTMLDivElement>(null);
  const overlayRef = useRef<HTMLDivElement>(null);
  const [drag, setDragState] = useState<Drag | null>(null);
  const [overlaySize, setOverlaySize] = useState({ width: 0, height: 0 });
  const [announcement, setAnnouncement] = useState('');

  // Event handlers outlive a render, so they read current values through refs.
  const latest = useRef(options);
  useLayoutEffect(() => {
    latest.current = options;
  });
  const dragRef = useRef<Drag | null>(null);
  const press = useRef<Press | null>(null);
  const frame = useRef(0);
  const swallowClick = useRef(false);

  const setDrag = useCallback((next: Drag | null) => {
    dragRef.current = next;
    setDragState(next);
  }, []);

  const finish = useCallback(
    (commit: boolean) => {
      const current = dragRef.current;
      const pointer = press.current;
      cancelAnimationFrame(frame.current);
      press.current = null;
      if (!current) return;
      if (pointer) {
        const root = rootRef.current;
        if (root?.hasPointerCapture(pointer.pointerId)) root.releasePointerCapture(pointer.pointerId);
      }
      const { board, isVisible, dispatch } = latest.current;
      const name = dragName(board, current);
      setDrag(null);
      if (commit) {
        dispatch(dropAction(current));
        setAnnouncement(`Dropped ${name} in ${describePosition(board, current, isVisible)}.`);
      } else {
        setAnnouncement(`Cancelled. ${name} was not moved.`);
      }
    },
    [setDrag],
  );

  /** Re-read the layout and work out where the dragged element would land. */
  const updateTarget = useCallback(() => {
    const root = rootRef.current;
    const p = press.current;
    const current = dragRef.current;
    if (!root || !p?.active || !current) return;

    const columnEls = [...root.querySelectorAll<HTMLElement>('[data-column-id]')];
    let next: Drag;
    if (current.kind === 'column') {
      const others = columnEls.filter((el) => el.dataset.columnId !== current.id);
      const centre = p.x - p.grabX + p.width / 2;
      next = { ...current, toIndex: insertionIndex(others.map(horizontalSpan), centre) };
    } else {
      const columnEl = columnEls[nearestSpan(columnEls.map(horizontalSpan), p.x)];
      const toColumnId = columnEl?.dataset.columnId;
      if (!columnEl || toColumnId === undefined) return;
      const cardEls = [...columnEl.querySelectorAll<HTMLElement>('[data-card-id]')].filter(
        (el) => el.dataset.cardId !== current.id,
      );
      const centre = p.y - p.grabY + p.height / 2;
      const full = without(latest.current.board.columns[toColumnId]?.cardIds ?? [], current.id);
      const visible = cardEls.map((el) => el.dataset.cardId!).filter((id) => full.includes(id));
      const slot = insertionIndex(cardEls.map(verticalSpan), centre);
      next = { ...current, toColumnId, toIndex: toFullIndex(full, visible, slot) };
    }
    const moved =
      next.toIndex !== current.toIndex ||
      (next.kind === 'card' && current.kind === 'card' && next.toColumnId !== current.toColumnId);
    if (moved) setDrag(next);
  }, [setDrag]);

  /** Moving the overlay directly avoids a React render per pointer event. */
  const positionOverlay = useCallback(() => {
    const p = press.current;
    if (p && overlayRef.current) {
      overlayRef.current.style.transform = `translate(${p.x - p.grabX}px, ${p.y - p.grabY}px)`;
    }
  }, []);

  // Place the overlay before its first paint.
  useLayoutEffect(positionOverlay, [positionOverlay, drag]);

  /** Scroll the board, or the list under the pointer, while the pointer is held near an edge. */
  const autoScroll = useCallback(() => {
    const root = rootRef.current;
    const p = press.current;
    if (!root || !p?.active) return;
    root.scrollLeft += edgeScrollSpeed(p.x, horizontalSpan(root));
    if (p.kind === 'card') {
      const lists = [...root.querySelectorAll<HTMLElement>('[data-card-list]')];
      const list = lists[nearestSpan(lists.map(horizontalSpan), p.x)];
      if (list) list.scrollTop += edgeScrollSpeed(p.y, verticalSpan(list));
    }
    updateTarget();
    frame.current = requestAnimationFrame(autoScroll);
  }, [updateTarget]);

  const initialDrag = useCallback((kind: Drag['kind'], id: string, mode: Drag['mode']): Drag | null => {
    const { board } = latest.current;
    if (kind === 'column') {
      const toIndex = board.columnOrder.indexOf(id);
      return toIndex === -1 ? null : { mode, kind, id, toIndex };
    }
    const column = columnOfCard(board, id);
    return column ? { mode, kind, id, toColumnId: column.id, toIndex: column.cardIds.indexOf(id) } : null;
  }, []);

  useEffect(() => {
    const onMove = (event: PointerEvent) => {
      const p = press.current;
      if (!p || event.pointerId !== p.pointerId) return;
      p.x = event.clientX;
      p.y = event.clientY;
      if (!p.active) {
        if (Math.hypot(p.x - p.startX, p.y - p.startY) < DRAG_THRESHOLD) return;
        const started = initialDrag(p.kind, p.id, 'pointer');
        if (!started) {
          press.current = null;
          return;
        }
        p.active = true;
        // The card's own element is re-created when the preview moves it to
        // another column, so capture on the board, which stays mounted.
        rootRef.current?.setPointerCapture(p.pointerId);
        setOverlaySize({ width: p.width, height: p.height });
        setDrag(started);
        frame.current = requestAnimationFrame(autoScroll);
      }
      positionOverlay();
      updateTarget();
    };
    const onUp = (event: PointerEvent) => {
      const p = press.current;
      if (!p || event.pointerId !== p.pointerId) return;
      if (p.active) {
        // Browsers may still fire a click after the drop; it must not open the card.
        swallowClick.current = true;
        setTimeout(() => (swallowClick.current = false), 0);
      }
      finish(p.active);
    };
    const onCancel = (event: PointerEvent) => {
      if (press.current?.pointerId === event.pointerId) finish(false);
    };
    const onKey = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && dragRef.current) {
        event.preventDefault();
        finish(false);
      }
    };
    const onBlur = () => finish(false);

    window.addEventListener('pointermove', onMove);
    window.addEventListener('pointerup', onUp);
    window.addEventListener('pointercancel', onCancel);
    window.addEventListener('keydown', onKey);
    window.addEventListener('blur', onBlur);
    return () => {
      cancelAnimationFrame(frame.current);
      window.removeEventListener('pointermove', onMove);
      window.removeEventListener('pointerup', onUp);
      window.removeEventListener('pointercancel', onCancel);
      window.removeEventListener('keydown', onKey);
      window.removeEventListener('blur', onBlur);
    };
  }, [autoScroll, finish, initialDrag, positionOverlay, setDrag, updateTarget]);

  // Re-ordering DOM nodes drops focus; give it back to the item being moved.
  useLayoutEffect(() => {
    if (drag?.mode !== 'keyboard') return;
    const el = rootRef.current?.querySelector<HTMLElement>(`[data-drag-${drag.kind}="${drag.id}"]`);
    if (el && document.activeElement !== el) el.focus({ preventScroll: true });
    el?.scrollIntoView?.({ block: 'nearest', inline: 'nearest' });
  }, [drag]);

  const onPointerDown = useCallback(
    (event: ReactPointerEvent) => {
      if (dragRef.current?.mode === 'keyboard') finish(false);
      if (press.current || !event.isPrimary || event.button !== 0) return;
      const target = event.target as HTMLElement;
      if (target.closest(INTERACTIVE)) return;
      // Touch drags start on the grip only (it sets `touch-action: none`), so
      // swiping anywhere else on a card still scrolls the list.
      if (event.pointerType === 'touch' && !target.closest('[data-grip]')) return;

      const cardEl = target.closest<HTMLElement>('[data-card-id]');
      const header = target.closest('[data-column-header]');
      const el = cardEl ?? header?.closest<HTMLElement>('[data-column-id]');
      const id = cardEl ? cardEl.dataset.cardId : el?.dataset.columnId;
      if (!el || id === undefined) return;

      const box = el.getBoundingClientRect();
      press.current = {
        pointerId: event.pointerId,
        kind: cardEl ? 'card' : 'column',
        id,
        startX: event.clientX,
        startY: event.clientY,
        x: event.clientX,
        y: event.clientY,
        grabX: event.clientX - box.left,
        grabY: event.clientY - box.top,
        width: box.width,
        height: box.height,
        active: false,
      };
    },
    [finish],
  );

  const onKeyDown = useCallback(
    (event: ReactKeyboardEvent) => {
      const { board, isVisible } = latest.current;
      const current = dragRef.current;

      if (current) {
        // While something is lifted, the keyboard belongs to the drag. Escape
        // is handled by the window listener, which also covers pointer drags.
        if (current.mode !== 'keyboard' || event.key === 'Escape') return;
        const direction = ARROWS[event.key];
        if (direction) {
          const next = stepDrag(board, current, direction, isVisible);
          if (next !== current) {
            setDrag(next);
            setAnnouncement(`${describePosition(board, next, isVisible)}.`);
          }
        } else if ((event.key === ' ' || event.key === 'Enter') && !event.repeat) {
          finish(true);
        }
        event.preventDefault();
        event.stopPropagation();
        return;
      }

      const el = event.target as HTMLElement;
      const kind = el.dataset.dragCard ? 'card' : el.dataset.dragColumn ? 'column' : null;
      if (!kind || event.key !== ' ' || event.repeat || press.current) return;
      const started = initialDrag(kind, (el.dataset.dragCard ?? el.dataset.dragColumn)!, 'keyboard');
      if (!started) return;
      event.preventDefault();
      setDrag(started);
      setAnnouncement(
        `Picked up ${dragName(board, started)}, ${describePosition(board, started, isVisible)}. ` +
          'Use the arrow keys to move, Space to drop, Escape to cancel.',
      );
    },
    [finish, initialDrag, setDrag],
  );

  const onClickCapture = useCallback((event: ReactMouseEvent) => {
    if (!swallowClick.current) return;
    swallowClick.current = false;
    event.preventDefault();
    event.stopPropagation();
  }, []);

  return {
    drag,
    announcement,
    overlayRef,
    overlaySize,
    // Capture phase, so a lifted card never also sees the key as "open me".
    rootProps: { ref: rootRef, onPointerDown, onKeyDownCapture: onKeyDown, onClickCapture },
  };
}

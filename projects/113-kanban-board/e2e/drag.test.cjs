// Pointer drag-and-drop in a real browser (jsdom has no layout engine).
// Playwright is intentionally not a dependency; see the README for how to add it.
const assert = require('node:assert/strict');
const path = require('node:path');
const { after, before, beforeEach, test } = require('node:test');
const { chromium } = require('playwright');

let server, browser, page, url;

const layout = () =>
  page.evaluate(() => {
    const { board } = JSON.parse(localStorage.getItem('kanban-board'));
    return board.columnOrder.map((id) => [id, ...board.columns[id].cardIds]);
  });
const centre = async (selector) => {
  const box = await page.locator(selector).boundingBox();
  return [box.x + box.width / 2, box.y + box.height / 2, box];
};
/** Press on `from`, move to a point in small steps, and leave the button down. */
const dragTo = async (from, x, y) => {
  const [fx, fy] = await centre(from);
  await page.mouse.move(fx, fy);
  await page.mouse.down();
  await page.mouse.move(x, y, { steps: 12 });
};
const START = [
  ['todo', 'welcome', 'search', 'export'],
  ['doing', 'limits', 'undo'],
  ['done', 'create'],
];

before(async () => {
  const { preview } = await import('vite');
  server = await preview({ root: path.join(__dirname, '..'), preview: { port: 0 }, logLevel: 'silent' });
  url = `http://localhost:${server.httpServer.address().port}`;
  browser = await chromium.launch();
});
after(async () => {
  await browser?.close();
  await server?.close();
});
beforeEach(async (t) => {
  const context = await browser.newContext({ viewport: { width: 1280, height: 720 } });
  page = await context.newPage();
  const errors = [];
  page.on('pageerror', (error) => errors.push(error));
  t.after(async () => {
    await context.close();
    assert.deepEqual(errors, []);
  });
  await page.goto(url);
  assert.deepEqual(await layout(), START);
});

test('drops a card between two cards of another column and survives a reload', async () => {
  const [x, y, box] = await centre('[data-card-id=undo]');
  await dragTo('[data-card-id=search]', x, y - box.height / 2);
  // The preview is on screen but nothing is saved until the drop.
  assert.equal(await page.locator('[data-column-id=doing] [data-card-id=search]').count(), 1);
  assert.deepEqual(await layout(), START);
  await page.mouse.up();

  const expected = [['todo', 'welcome', 'export'], ['doing', 'limits', 'search', 'undo'], ['done', 'create']];
  assert.deepEqual(await layout(), expected);
  assert.equal(await page.locator('dialog').count(), 0, 'a drop must not open the card');
  await page.reload();
  assert.deepEqual(await layout(), expected);
});

test('re-orders within a column in both directions', async () => {
  let [x, y] = await centre('[data-card-id=export]');
  await dragTo('[data-card-id=welcome]', x, y + 40);
  await page.mouse.up();
  assert.deepEqual((await layout())[0], ['todo', 'search', 'export', 'welcome']);
  [x, y] = await centre('[data-card-id=search]');
  await dragTo('[data-card-id=welcome]', x, y - 30);
  await page.mouse.up();
  assert.deepEqual((await layout())[0], ['todo', 'welcome', 'search', 'export']);
});

test('the preview does not flicker while the pointer rests on a boundary', async () => {
  const [x, y] = await centre('[data-card-id=search]');
  await dragTo('[data-card-id=welcome]', x, y);
  const seen = await page.evaluate(async () => {
    const orders = new Set();
    for (let i = 0; i < 30; i++) {
      await new Promise(requestAnimationFrame);
      orders.add([...document.querySelectorAll('[data-column-id=todo] [data-card-id]')].map((e) => e.dataset.cardId).join());
    }
    return orders.size;
  });
  assert.equal(seen, 1);
  await page.mouse.up();
});

test('re-orders columns by their header', async () => {
  const [x, y] = await centre('[data-column-id=done] [data-column-header]');
  await dragTo('[data-drag-column=todo]', x + 60, y);
  await page.mouse.up();
  assert.deepEqual((await layout()).map(([id]) => id), ['doing', 'done', 'todo']);
});

test('Escape cancels a drag', async () => {
  const [x, y] = await centre('[data-card-id=create]');
  await dragTo('[data-card-id=welcome]', x, y);
  await page.keyboard.press('Escape');
  await page.mouse.up();
  assert.deepEqual(await layout(), START);
  assert.equal(await page.locator('.overlay').count(), 0);
});

test('a plain click opens the card and focus returns to it on close', async () => {
  await page.click('[data-drag-card=search]');
  await page.locator('dialog[open]').waitFor();
  await page.keyboard.press('Escape');
  await page.locator('dialog').waitFor({ state: 'detached' });
  assert.equal(await page.evaluate(() => document.activeElement.dataset.dragCard), 'search');
});

test('dropping on a filtered column keeps hidden cards in place', async () => {
  await page.fill('input[type=search]', 'undo');
  const [x, y, box] = await centre('[data-card-id=undo]');
  await page.fill('input[type=search]', 'Ctrl+Z');
  assert.equal(await page.locator('[data-card-id]').count(), 1);
  await dragTo('[data-card-id=undo]', x + 314, y + box.height);
  await page.mouse.up();
  assert.deepEqual(await layout(), [START[0], ['doing', 'limits'], ['done', 'create', 'undo']]);
});

test('scrolls the board when dragging to its edge', async () => {
  await page.setViewportSize({ width: 700, height: 600 });
  await dragTo('[data-card-id=welcome]', 690, 300);
  await page.waitForFunction(() => {
    const board = document.querySelector('.board');
    return board.scrollLeft > 0 && board.scrollLeft + board.clientWidth >= board.scrollWidth - 1;
  });
  await page.mouse.up();
  assert.deepEqual((await layout())[2].includes('welcome'), true);
});

test('touch drags from the grip and works across columns', async () => {
  const context = await browser.newContext({ viewport: { width: 1000, height: 700 }, hasTouch: true });
  try {
    page = await context.newPage();
    await page.goto(url);
    const [x, y] = await centre('[data-card-id=welcome] [data-grip]');
    const [tx, ty] = await centre('[data-card-id=limits]');
    const cdp = await context.newCDPSession(page);
    const touch = (type, px, py) =>
      cdp.send('Input.dispatchTouchEvent', { type, touchPoints: type === 'touchEnd' ? [] : [{ x: px, y: py }] });
    await touch('touchStart', x, y);
    for (let i = 1; i <= 12; i++) await touch('touchMove', x + ((tx - x) * i) / 12, y + ((ty + 60 - y) * i) / 12);
    await touch('touchEnd');
    const result = await layout();
    assert.equal(result[0].includes('welcome'), false);
    assert.equal(result[1].includes('welcome'), true);
  } finally {
    await context.close();
  }
});

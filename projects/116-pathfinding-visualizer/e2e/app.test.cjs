// Drives the production build in real Chromium: npm run test:e2e
const { test, before, after, beforeEach, afterEach } = require('node:test');
const assert = require('node:assert/strict');
const { chromium } = require('playwright');

let server, browser, page, url, errors;

before(async () => {
  const { preview } = await import('vite');
  server = await preview({ root: `${__dirname}/..`, preview: { port: 0, host: '127.0.0.1' } });
  url = `http://127.0.0.1:${server.httpServer.address().port}/`;
  browser = await chromium.launch();
});
after(async () => {
  await browser?.close();
  await server?.close();
});
beforeEach(async () => {
  page = await browser.newPage({ viewport: { width: 1100, height: 1100 } });
  errors = [];
  page.on('pageerror', (error) => errors.push(error.message));
  page.on('console', (message) => message.type() === 'error' && errors.push(message.text()));
  await page.goto(url);
});
afterEach(async () => {
  await page.close();
  assert.deepEqual(errors, []);
});

const row = (name) => page.locator(`tr[data-algorithm="${name}"] td`).allTextContents();
const inspect = () => page.locator('#inspect').textContent();

/** Page coordinates of the middle of a cell on the default 41 x 21 map. */
async function middle(x, y) {
  const box = await page.locator('#grid').boundingBox();
  return [box.x + ((x + 0.5) * box.width) / 41, box.y + ((y + 0.5) * box.height) / 21];
}
async function drag(from, to) {
  await page.mouse.move(...(await middle(...from)));
  await page.mouse.down();
  await page.mouse.move(...(await middle(...to)));
  await page.mouse.up();
}

test('plays to the end and reports the result', async () => {
  await page.selectOption('#speed', '500');
  await page.click('#play');
  await page.waitForFunction(() => document.getElementById('play').textContent === 'Replay');
  const [cells, moves, cost] = await row('astar');
  assert.equal(
    await page.locator('#announce').textContent(),
    `A* found a path of ${moves} moves costing ${cost}, after expanding ${cells} cells.`,
  );
});

test('a fast stroke paints a wall without gaps, as one undo step', async () => {
  await page.click('[data-map="empty"]');
  assert.deepEqual(await row('dijkstra').then((cells) => cells.slice(1)), ['38', '38']);
  await drag([20, 0], [20, 20]);
  assert.equal((await row('bfs'))[1], 'no path');
  await page.keyboard.press('Control+z');
  assert.equal((await row('bfs'))[1], '38');
});

test('dragging the goal re-routes a finished search live', async () => {
  await page.click('[data-map="empty"]');
  await page.locator('#timeline').fill('39');
  await drag([39, 10], [11, 10]);
  assert.deepEqual(await row('astar'), ['11', '10', '10']);
  assert.equal(await page.locator('#play').textContent(), 'Replay');
});

test('works from the keyboard alone', async () => {
  await page.click('[data-map="empty"]');
  await page.focus('#grid');
  for (let i = 0; i < 5; i++) await page.keyboard.press('ArrowRight');
  await page.keyboard.press('g');
  assert.equal((await row('bfs'))[1], '5');
  await page.keyboard.press('ArrowLeft');
  await page.keyboard.press('Space');
  assert.equal((await row('bfs'))[1], '7');
  assert.match(await page.locator('#announce').textContent(), /^Column 6, row 11: wall/);
  await page.keyboard.press('.');
  assert.match(await page.locator('#progress').textContent(), /^1 \//);
});

test('a copied link restores the map and settings', async () => {
  await page.click('[data-map="maze"]');
  await page.check('#diagonal');
  await page.selectOption('#heuristic', 'octile');
  await page.check('input[value="bfs"]');
  const results = [await row('bfs'), await row('dijkstra'), await row('astar')];
  await page.click('#share');
  // The clipboard is asynchronous, and headless browsers may refuse it; either way the page says so.
  await page.waitForFunction(() => /link/i.test(document.getElementById('inspect').textContent));
  await page.reload();
  assert.deepEqual([await row('bfs'), await row('dijkstra'), await row('astar')], results);
  assert.ok(await page.isChecked('input[value="bfs"]'));
  assert.ok(await page.isChecked('#diagonal'));
});

test('a broken link falls back to the default map and says so', async () => {
  await page.goto('about:blank');
  await page.goto(`${url}#size=9x9&map=nonsense`);
  // Wait for the first resize callback, which redraws the page.
  await page.evaluate(() => new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done))));
  assert.match(await inspect(), /does not contain a valid map/);
});

test('fits a phone screen', async () => {
  const phone = await browser.newPage({ viewport: { width: 360, height: 740 } });
  await phone.goto(url);
  const overflow = await phone.evaluate(() => document.documentElement.scrollWidth - innerWidth);
  assert.equal(await phone.inputValue('#size'), '25x15');
  await phone.close();
  assert.equal(overflow, 0);
});

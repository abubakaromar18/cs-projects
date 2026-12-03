/**
 * Minimal static file server for the visual simulator. Browsers refuse to
 * load ES modules over file://, so we serve public/ and src/ over HTTP on
 * localhost only. No dependencies.
 */
import { createServer } from 'node:http';
import { readFile } from 'node:fs/promises';
import { extname, join, normalize, resolve, sep } from 'node:path';
import { fileURLToPath } from 'node:url';

const ROOT = resolve(fileURLToPath(new URL('..', import.meta.url)));
const PORT = Number(process.env.PORT) || 8088;
const TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
};

/** Map a URL path to a file under public/ or src/, refusing anything else. */
export function resolvePath(urlPath) {
  let p = decodeURIComponent(urlPath.split('?')[0]);
  if (p === '/') p = '/public/index.html';
  const full = normalize(join(ROOT, p));
  const allowed = [join(ROOT, 'public') + sep, join(ROOT, 'src') + sep];
  return allowed.some((dir) => full.startsWith(dir)) ? full : null;
}

const server = createServer(async (req, res) => {
  const file = resolvePath(req.url);
  if (!file) {
    res.writeHead(403).end('forbidden');
    return;
  }
  try {
    const body = await readFile(file);
    res.writeHead(200, { 'content-type': TYPES[extname(file)] ?? 'application/octet-stream' });
    res.end(body);
  } catch {
    res.writeHead(404).end('not found');
  }
});

if (process.argv[1] === fileURLToPath(import.meta.url)) {
  server.listen(PORT, '127.0.0.1', () => {
    console.log(`Turing machine simulator: http://localhost:${PORT}/`);
  });
}

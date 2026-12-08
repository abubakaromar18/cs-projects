#!/usr/bin/env node
/**
 * Minimal static file server for the web form, bound to localhost only.
 *
 * It serves `web/` at `/` and the compiled modules from `dist/` at `/dist/`,
 * so the browser runs exactly the same generator code as the CLI.
 */
import { createServer, type Server } from "node:http";
import { existsSync } from "node:fs";
import { readFile } from "node:fs/promises";
import { dirname, extname, join, normalize, sep } from "node:path";
import { fileURLToPath, pathToFileURL } from "node:url";

/** Walk up from this module (dist/ or build-test/src/) to the folder holding web/. */
function findProjectRoot(start: string): string {
  for (let dir = start; ; dir = dirname(dir)) {
    if (existsSync(join(dir, "web", "index.html"))) return dir;
    if (dirname(dir) === dir) return start;
  }
}

const PROJECT_ROOT = findProjectRoot(dirname(fileURLToPath(import.meta.url)));

const MIME: Record<string, string> = {
  ".html": "text/html; charset=utf-8",
  ".js": "text/javascript; charset=utf-8",
  ".css": "text/css; charset=utf-8",
  ".json": "application/json",
  ".svg": "image/svg+xml",
};

/**
 * Map a URL path to a file under one of the allowed roots, or null.
 * Normalising and then checking the prefix blocks `/../` path traversal.
 */
export function resolveRequestPath(urlPath: string, root = PROJECT_ROOT): string | null {
  let decoded: string;
  try {
    decoded = decodeURIComponent(urlPath.split("?")[0] ?? "/");
  } catch {
    return null;
  }
  const [base, rel] = decoded.startsWith("/dist/")
    ? [join(root, "dist"), decoded.slice("/dist/".length)]
    : [join(root, "web"), decoded === "/" ? "index.html" : decoded.slice(1)];
  const full = normalize(join(base, rel));
  return full === base || full.startsWith(base + sep) ? full : null;
}

export function createAppServer(root = PROJECT_ROOT): Server {
  return createServer(async (req, res) => {
    const file = resolveRequestPath(req.url ?? "/", root);
    if (!file || req.method !== "GET") {
      res.writeHead(file ? 405 : 403).end();
      return;
    }
    try {
      const body = await readFile(file);
      res.writeHead(200, {
        "Content-Type": MIME[extname(file)] ?? "application/octet-stream",
        "X-Content-Type-Options": "nosniff",
        "Cache-Control": "no-store",
      });
      res.end(body);
    } catch {
      res.writeHead(404, { "Content-Type": "text/plain" }).end("not found");
    }
  });
}

if (process.argv[1] && import.meta.url === pathToFileURL(process.argv[1]).href) {
  const port = Number(process.env.PORT ?? 8080);
  createAppServer().listen(port, "127.0.0.1", () => {
    console.log(`nginx config generator running at http://127.0.0.1:${port}/`);
  });
}

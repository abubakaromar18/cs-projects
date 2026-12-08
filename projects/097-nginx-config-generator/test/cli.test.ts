import { test, describe, after } from "node:test";
import assert from "node:assert/strict";
import type { AddressInfo } from "node:net";
import { join } from "node:path";
import { parseArgs, run, type CliIO } from "../src/cli.js";
import { createAppServer, resolveRequestPath } from "../src/serve.js";

/** In-memory filesystem for the CLI. */
function memIO(files: Record<string, string> = {}): CliIO & { files: Record<string, string> } {
  return {
    files,
    readFile(path) {
      const f = files[path];
      if (f === undefined) throw new Error("ENOENT");
      return f;
    },
    writeFile(path, data) {
      files[path] = data;
    },
  };
}

describe("cli", () => {
  test("--help and --list-presets", () => {
    assert.match(run(["--help"], memIO()).stdout, /Usage:/);
    const list = run(["--list-presets"], memIO());
    assert.equal(list.code, 0);
    assert.match(list.stdout, /^static\s+/m);
    assert.match(list.stdout, /^load-balancer\s+/m);
  });

  test("parseArgs maps kebab flags, repeats and negations", () => {
    const a = parseArgs([
      "--kind", "proxy", "--server-name", "a.com", "--server-name=b.com",
      "--upstream", "127.0.0.1:1 weight=2", "--upstream", "127.0.0.1:2",
      "--tls", "--no-gzip", "--client-max-body-size", "5m", "-o", "out.conf",
    ]);
    assert.deepEqual(a.errors, []);
    assert.deepEqual(a.fields.serverNames, ["a.com", "b.com"]);
    assert.deepEqual(a.fields.upstreams, ["127.0.0.1:1 weight=2", "127.0.0.1:2"]);
    assert.equal(a.fields.tls, true);
    assert.equal(a.fields.gzip, false);
    assert.equal(a.fields.clientMaxBodySize, "5m");
    assert.equal(a.out, "out.conf");
  });

  test("unknown options and missing values are usage errors (exit 2)", () => {
    assert.equal(run(["--frobnicate"], memIO()).code, 2);
    const r = run(["--root"], memIO());
    assert.equal(r.code, 2);
    assert.match(r.stderr, /--root needs a value/);
  });

  test("generates from flags", () => {
    const r = run(["--kind", "proxy", "--server-name", "app.local", "--upstream", "127.0.0.1:9000", "--websocket"], memIO());
    assert.equal(r.code, 0, r.stderr);
    assert.match(r.stdout, /upstream app_local_backend/);
    assert.match(r.stdout, /proxy_set_header\s+Upgrade/);
  });

  test("validation errors exit 1 and print nothing on stdout", () => {
    const r = run(["--kind", "proxy"], memIO());
    assert.equal(r.code, 1);
    assert.equal(r.stdout, "");
    assert.match(r.stderr, /error: upstreams: a proxy needs at least one upstream/);
  });

  test("warnings go to stderr without failing", () => {
    const r = run(["--hsts"], memIO());
    assert.equal(r.code, 0);
    assert.match(r.stderr, /warning: hsts/);
  });

  test("layers: preset < JSON file < flags", () => {
    const io = memIO({
      "site.json": JSON.stringify({ preset: "reverse-proxy", serverNames: ["json.example.com"], rateLimit: 3, listenPort: 8081 }),
    });
    const r = run(["--config", "site.json", "--listen-port", "8082", "--print-config"], io);
    assert.equal(r.code, 0, r.stderr);
    const config = JSON.parse(r.stdout);
    assert.equal(config.kind, "proxy"); // from preset
    assert.deepEqual(config.serverNames, ["json.example.com"]); // from file
    assert.equal(config.rateLimit, 3); // file beats preset (10)
    assert.equal(config.listenPort, 8082); // flag beats file
  });

  test("bad JSON file is reported", () => {
    assert.match(run(["--config", "missing.json"], memIO()).stderr, /cannot read missing\.json/);
    const r = run(["--config", "x.json"], memIO({ "x.json": '{"gzip":"perhaps"}' }));
    assert.equal(r.code, 1);
    assert.match(r.stderr, /x\.json: gzip/);
  });

  test("-o writes the file", () => {
    const io = memIO();
    const r = run(["--preset", "static", "-o", "site.conf"], io);
    assert.equal(r.stdout, "wrote site.conf\n");
    assert.match(io.files["site.conf"]!, /server_name\s+example\.com www\.example\.com;/);
  });
});

describe("web server", () => {
  const root = "/project";

  test("maps URLs into web/ and dist/ only", () => {
    assert.equal(resolveRequestPath("/", root), join(root, "web", "index.html"));
    assert.equal(resolveRequestPath("/style.css?v=1", root), join(root, "web", "style.css"));
    assert.equal(resolveRequestPath("/dist/web/app.js", root), join(root, "dist", "web", "app.js"));
  });

  test("blocks path traversal", () => {
    assert.equal(resolveRequestPath("/../package.json", root), null);
    assert.equal(resolveRequestPath("/%2e%2e/%2e%2e/etc/passwd", root), null);
    assert.equal(resolveRequestPath("/dist/../../secret", root), null);
    assert.equal(resolveRequestPath("/%E0%A4%A", root), null); // malformed escape
  });

  const server = createAppServer();
  after(() => server.close());

  test("serves the form page over HTTP", async () => {
    await new Promise<void>((resolve) => server.listen(0, "127.0.0.1", resolve));
    const { port } = server.address() as AddressInfo;
    const page = await fetch(`http://127.0.0.1:${port}/`);
    assert.equal(page.status, 200);
    assert.match(page.headers.get("content-type") ?? "", /text\/html/);
    assert.match(await page.text(), /id="site-form"/);
    assert.equal((await fetch(`http://127.0.0.1:${port}/nope.html`)).status, 404);
    assert.equal((await fetch(`http://127.0.0.1:${port}/`, { method: "POST" })).status, 405);
  });
});

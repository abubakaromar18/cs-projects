import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { buildAst, generate, generateFromFields, PRESETS, resolveConfig, type SiteConfig } from "../src/index.js";
import type { Node } from "../src/ast.js";

const gen = (c: Partial<SiteConfig>) => {
  const r = generate(resolveConfig(c));
  assert.ok(r.ok, JSON.stringify(r.errors));
  return r.text;
};

const proxy: Partial<SiteConfig> = {
  kind: "proxy",
  serverNames: ["api.test"],
  upstreams: [{ address: "127.0.0.1:3000", weight: 1, backup: false }],
};

/** Collect every node of a given block name, at any depth. */
function findBlocks(nodes: Node[], name: string): Extract<Node, { type: "block" }>[] {
  const found: Extract<Node, { type: "block" }>[] = [];
  for (const n of nodes) {
    if (n.type !== "block") continue;
    if (n.name === name) found.push(n);
    found.push(...findBlocks(n.children, name));
  }
  return found;
}

describe("generate", () => {
  test("every preset produces a valid, brace-balanced config", () => {
    for (const preset of PRESETS) {
      const r = generateFromFields({}, { preset: preset.name });
      assert.ok(r.ok, `${preset.name}: ${JSON.stringify(r.errors)}`);
      const opens = (r.text.match(/{/g) ?? []).length;
      const closes = (r.text.match(/}/g) ?? []).length;
      assert.equal(opens, closes, preset.name);
      assert.ok(r.text.endsWith("}\n"));
    }
  });

  test("invalid config yields no text", () => {
    const r = generate(resolveConfig({ serverNames: [] }));
    assert.equal(r.ok, false);
    assert.equal(r.text, "");
  });

  test("static site uses try_files with =404 and hides dotfiles", () => {
    const text = gen({ kind: "static", root: "/srv/site" });
    assert.match(text, /root\s+\/srv\/site;/);
    assert.match(text, /try_files \$uri \$uri\/ =404;/);
    assert.match(text, /location ~ \/\\\.\(\?!well-known\) \{\n\s+deny all;/);
    assert.doesNotMatch(text, /ssl_certificate/);
  });

  test("SPA falls back to the index file and never caches it", () => {
    const text = gen({ kind: "spa", index: "app.html" });
    assert.match(text, /try_files \$uri \$uri\/ \/app\.html;/);
    assert.match(text, /location = \/app\.html \{\n\s+expires -1;/);
  });

  test("static caching can be turned off", () => {
    assert.match(gen({ staticCaching: true }), /expires\s+30d;/);
    assert.doesNotMatch(gen({ staticCaching: false }), /expires\s+30d;/);
  });

  test("proxy builds a named upstream with balancing and keepalive", () => {
    const text = gen({
      ...proxy,
      lbMethod: "least_conn",
      upstreams: [
        { address: "10.0.0.1:80", weight: 3, backup: false },
        { address: "10.0.0.2:80", weight: 1, backup: true },
      ],
    });
    assert.match(text, /upstream api_test_backend \{\n\s+least_conn;/);
    assert.match(text, /server\s+10\.0\.0\.1:80 weight=3;/);
    assert.match(text, /server\s+10\.0\.0\.2:80 backup;/);
    assert.match(text, /keepalive\s+32;/);
    assert.match(text, /proxy_pass\s+http:\/\/api_test_backend;/);
    assert.match(text, /proxy_set_header\s+Connection "";/);
  });

  test("round robin emits no method directive; keepalive 0 is omitted", () => {
    const text = gen({ ...proxy, keepalive: 0 });
    assert.doesNotMatch(text, /round_robin|least_conn|ip_hash/);
    assert.doesNotMatch(text, /keepalive/);
  });

  test("websocket adds a per-site map and upgrade headers", () => {
    const text = gen({ ...proxy, websocket: true });
    assert.match(text, /map \$http_upgrade \$api_test_connection_upgrade \{/);
    assert.match(text, /''\s+close;/);
    assert.match(text, /proxy_set_header\s+Upgrade \$http_upgrade;/);
    assert.match(text, /proxy_set_header\s+Connection \$api_test_connection_upgrade;/);
  });

  test("TLS adds a redirect server and an HTTPS server", () => {
    const text = gen({ ...proxy, tls: true, hsts: true });
    assert.equal(findBlocks(buildAst(resolveConfig({ ...proxy, tls: true })), "server").length, 2);
    assert.match(text, /return 301 https:\/\/\$host\$request_uri;/);
    assert.match(text, /listen\s+443 ssl;/);
    assert.match(text, /Strict-Transport-Security "max-age=63072000; includeSubDomains" always;/);
    assert.match(text, /acme-challenge/);
  });

  test("non-standard HTTPS port is kept in the redirect target", () => {
    assert.match(gen({ ...proxy, tls: true, httpsPort: 8443 }), /https:\/\/\$host:8443\$request_uri/);
  });

  test("redirect server can be disabled", () => {
    const ast = buildAst(resolveConfig({ ...proxy, tls: true, redirectHttp: false }));
    assert.equal(findBlocks(ast, "server").length, 1);
  });

  test("HTTP/2 syntax follows the target nginx version", () => {
    const modern = gen({ ...proxy, tls: true, targetVersion: "1.25.1" });
    assert.match(modern, /http2\s+on;/);
    assert.doesNotMatch(modern, /ssl http2/);
    const legacy = gen({ ...proxy, tls: true, targetVersion: "1.24.0" });
    assert.match(legacy, /listen\s+443 ssl http2;/);
    assert.doesNotMatch(legacy, /http2\s+on;/);
    assert.doesNotMatch(gen({ ...proxy, tls: true, http2: false }), /http2/);
  });

  test("IPv6 listeners are optional", () => {
    assert.match(gen({ ipv6: true }), /listen\s+\[::\]:80;/);
    assert.doesNotMatch(gen({ ipv6: false }), /\[::\]/);
  });

  test("rate limiting declares a zone and applies it", () => {
    const text = gen({ ...proxy, rateLimit: 5, rateBurst: 7 });
    assert.match(text, /limit_req_zone \$binary_remote_addr zone=api_test_limit:10m rate=5r\/s;/);
    assert.match(text, /limit_req\s+zone=api_test_limit burst=7 nodelay;/);
    assert.doesNotMatch(gen(proxy), /limit_req/);
  });

  test("add_header only appears at server level (inheritance pitfall)", () => {
    for (const preset of PRESETS) {
      const ast = buildAst(resolveConfig(preset.values));
      for (const loc of findBlocks(ast, "location")) {
        assert.ok(!loc.children.some((c) => c.type === "directive" && c.name === "add_header"), preset.name);
      }
    }
  });

  test("optional directives appear only when set", () => {
    assert.match(gen({ clientMaxBodySize: "25m" }), /client_max_body_size 25m;/);
    assert.match(gen({ accessLog: "off" }), /access_log\s+off;/);
    assert.doesNotMatch(gen({ gzip: false }), /gzip/);
    assert.doesNotMatch(gen({ securityHeaders: false }), /X-Frame-Options/);
  });

  test("duplicate server names are emitted once", () => {
    assert.match(gen({ serverNames: ["a.com", "A.com", "b.com"] }), /server_name\s+a\.com b\.com;/);
  });

  test("generateFromFields reports parse, preset and validation errors together", () => {
    const r = generateFromFields({ listenPort: "abc", serverNames: "bad_name!" }, { preset: "nope" });
    assert.equal(r.ok, false);
    assert.deepEqual(r.errors.map((e) => e.field).sort(), ["listenPort", "preset", "serverNames"]);
  });
});

import { test, describe } from "node:test";
import assert from "node:assert/strict";
import { block, blank, comment, d, quoteArg, render } from "../src/ast.js";
import { compareVersions, DEFAULTS, resolveConfig, siteId } from "../src/config.js";
import { parseBoolean, parseFields, parseList, parseUpstreamLine, formatUpstreams } from "../src/fields.js";
import { checkUpstreamAddress, isSafePath, isValidServerName, validate } from "../src/validate.js";

describe("ast", () => {
  test("quoteArg leaves plain tokens and variables bare", () => {
    assert.equal(quoteArg("example.com"), "example.com");
    assert.equal(quoteArg("$host$request_uri"), "$host$request_uri");
    assert.equal(quoteArg("\\.(css|js)$"), "\\.(css|js)$");
  });

  test("quoteArg quotes and escapes syntax characters", () => {
    assert.equal(quoteArg(""), '""');
    assert.equal(quoteArg("max-age=1; includeSubDomains"), '"max-age=1; includeSubDomains"');
    assert.equal(quoteArg('a"b'), '"a\\"b"');
    assert.equal(quoteArg("a{b}"), '"a{b}"');
    assert.equal(quoteArg("''"), "''");
  });

  test("render nests blocks, aligns directive runs and drops falsy children", () => {
    const text = render([
      comment("top"),
      block("server", [], [d("listen", 80), d("server_name", "a.com"), false, null, blank(), block("location", ["/"], [d("return", 204)])]),
    ]);
    assert.equal(
      text,
      [
        "# top",
        "server {",
        "    listen      80;",
        "    server_name a.com;",
        "",
        "    location / {",
        "        return 204;",
        "    }",
        "}",
      ].join("\n"),
    );
  });

  test("directives without arguments are not padded", () => {
    assert.equal(render([block("upstream", ["u"], [d("least_conn"), d("server", "1.2.3.4:80")])]),
      "upstream u {\n    least_conn;\n    server     1.2.3.4:80;\n}");
  });
});

describe("config", () => {
  test("resolveConfig layers left to right and skips undefined", () => {
    const c = resolveConfig({ listenPort: 81, kind: "spa" }, { listenPort: 82, kind: undefined });
    assert.equal(c.listenPort, 82);
    assert.equal(c.kind, "spa");
    assert.equal(c.gzip, DEFAULTS.gzip);
  });

  test("resolveConfig never mutates DEFAULTS", () => {
    const c = resolveConfig({});
    c.serverNames.push("x.com");
    assert.deepEqual(DEFAULTS.serverNames, ["example.com"]);
  });

  test("TLS without paths falls back to Let's Encrypt locations", () => {
    const c = resolveConfig({ tls: true, serverNames: ["a.example.org"] });
    assert.equal(c.certificate, "/etc/letsencrypt/live/a.example.org/fullchain.pem");
    assert.equal(c.certificateKey, "/etc/letsencrypt/live/a.example.org/privkey.pem");
  });

  test("compareVersions is numeric, not lexical", () => {
    assert.equal(compareVersions("1.25.1", "1.25.1"), 0);
    assert.equal(compareVersions("1.9.0", "1.25.0"), -1);
    assert.equal(compareVersions("1.25", "1.24.9"), 1);
    assert.equal(compareVersions("1.25", "1.25.0"), 0);
  });

  test("siteId produces identifier-safe names", () => {
    assert.equal(siteId(resolveConfig({ serverNames: ["API.Example.com"] })), "api_example_com");
    assert.equal(siteId(resolveConfig({ serverNames: ["*.example.com"] })), "wildcard_example_com");
    assert.equal(siteId(resolveConfig({ serverNames: ["_"] })), "default");
  });
});

describe("fields", () => {
  test("parseBoolean understands checkbox values", () => {
    for (const v of [true, "on", "yes", "1", "TRUE"]) assert.equal(parseBoolean(v), true);
    for (const v of [false, "off", "no", "0"]) assert.equal(parseBoolean(v), false);
    assert.equal(parseBoolean("maybe"), undefined);
    assert.equal(parseBoolean(""), undefined);
  });

  test("parseList splits on spaces and commas", () => {
    assert.deepEqual(parseList(" a.com,b.com   c.com "), ["a.com", "b.com", "c.com"]);
    assert.deepEqual(parseList(["x", " ", "y"]), ["x", "y"]);
  });

  test("parseUpstreamLine reads nginx syntax", () => {
    assert.deepEqual(parseUpstreamLine("10.0.0.1:80 weight=3 backup"), { address: "10.0.0.1:80", weight: 3, backup: true });
    assert.match(String(parseUpstreamLine("10.0.0.1:80 max_fails=3")), /unknown upstream parameter/);
  });

  test("formatUpstreams round-trips", () => {
    const text = "10.0.0.1:80 weight=2\n10.0.0.2:80 backup";
    const parsed = parseFields({ upstreams: text });
    assert.equal(formatUpstreams(parsed.values.upstreams!), text);
  });

  test("parseFields converts types and reports bad input", () => {
    const { values, errors } = parseFields({
      kind: "proxy", listenPort: "8080", tls: "on", serverNames: "a.com b.com",
      rateLimit: "", upstreams: "127.0.0.1:3000\n\n127.0.0.1:3001",
    });
    assert.deepEqual(errors, []);
    assert.equal(values.listenPort, 8080);
    assert.equal(values.tls, true);
    assert.equal(values.rateLimit, undefined); // empty = default
    assert.equal(values.upstreams?.length, 2);

    const bad = parseFields({ kind: "ftp", listenPort: "80.5", gzip: "sometimes", bogus: 1 });
    assert.deepEqual(bad.errors.map((e) => e.field).sort(), ["bogus", "gzip", "kind", "listenPort"]);
  });

  test("parseFields accepts JSON upstream objects", () => {
    const { values } = parseFields({ upstreams: [{ address: "h:1", backup: true }] });
    assert.deepEqual(values.upstreams, [{ address: "h:1", weight: 1, backup: true }]);
  });
});

describe("validate", () => {
  test("server names", () => {
    for (const ok of ["example.com", "a-b.example.co.uk", "*.example.com", "localhost", "_", "10.0.0.1"]) {
      assert.ok(isValidServerName(ok), ok);
    }
    for (const bad of ["-bad.com", "a..b", "exa mple.com", "example.com;", "a.*.com", "x".repeat(64) + ".com"]) {
      assert.ok(!isValidServerName(bad), bad);
    }
  });

  test("paths reject traversal and config injection", () => {
    assert.ok(isSafePath("/var/www/site-1/public"));
    assert.ok(!isSafePath("relative/path"));
    assert.ok(!isSafePath("/var/www/../../etc"));
    assert.ok(!isSafePath("/var/www; include /etc/passwd"));
    assert.ok(!isSafePath("/var/www/{x}"));
  });

  test("upstream addresses", () => {
    assert.equal(checkUpstreamAddress("127.0.0.1:3000"), null);
    assert.equal(checkUpstreamAddress("backend.internal:8080"), null);
    assert.equal(checkUpstreamAddress("[::1]:8080"), null);
    assert.equal(checkUpstreamAddress("unix:/run/app.sock"), null);
    assert.ok(checkUpstreamAddress("127.0.0.1"));
    assert.ok(checkUpstreamAddress("127.0.0.1:99999"));
    assert.ok(checkUpstreamAddress("unix:relative.sock"));
  });

  test("an injection attempt in server_name is an error", () => {
    const { errors } = validate(resolveConfig({ serverNames: ["evil.com; include /etc/shadow"] }));
    assert.equal(errors[0]?.field, "serverNames");
  });

  test("proxy rules", () => {
    const field = (c: Parameters<typeof resolveConfig>[0]) => validate(resolveConfig(c)).errors.map((e) => e.field);
    assert.deepEqual(field({ kind: "proxy" }), ["upstreams"]);
    assert.deepEqual(field({ kind: "proxy", upstreams: [{ address: "a:1", weight: 1, backup: true }] }), ["upstreams"]);
    assert.deepEqual(
      field({ kind: "proxy", lbMethod: "ip_hash", upstreams: [{ address: "a:1", weight: 1, backup: false }, { address: "b:1", weight: 1, backup: true }] }),
      ["lbMethod"],
    );
    assert.deepEqual(field({ kind: "proxy", upstreams: [{ address: "a:1", weight: 0, backup: false }] }), ["upstreams"]);
  });

  test("TLS and misc rules", () => {
    const fields = (c: Parameters<typeof resolveConfig>[0]) => validate(resolveConfig(c)).errors.map((e) => e.field);
    assert.deepEqual(fields({ tls: true, httpsPort: 80 }), ["httpsPort"]);
    assert.deepEqual(fields({ clientMaxBodySize: "10 megabytes" }), ["clientMaxBodySize"]);
    assert.deepEqual(fields({ accessLog: "logs/a.log" }), ["accessLog"]);
    assert.deepEqual(fields({ accessLog: "off" }), []);
    assert.deepEqual(fields({ targetVersion: "latest" }), ["targetVersion"]);
    assert.deepEqual(fields({ listenPort: 0 }), ["listenPort"]);
  });

  test("ineffective settings are warnings, not errors", () => {
    const { errors, warnings } = validate(resolveConfig({ hsts: true, websocket: true }));
    assert.deepEqual(errors, []);
    assert.deepEqual(warnings.map((w) => w.field).sort(), ["hsts", "websocket"]);
  });
});

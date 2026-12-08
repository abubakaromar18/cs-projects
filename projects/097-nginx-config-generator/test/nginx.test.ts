/**
 * Integration test: feed every generated config to a real `nginx -t`.
 * Skipped automatically when nginx or openssl is not installed.
 */
import { test, describe, before, after } from "node:test";
import assert from "node:assert/strict";
import { execFileSync, spawnSync } from "node:child_process";
import { createServer } from "node:net";
import { mkdtempSync, rmSync, writeFileSync } from "node:fs";
import { tmpdir } from "node:os";
import { join } from "node:path";
import { generateFromFields, PRESETS } from "../src/index.js";

function findBinary(candidates: string[]): string | null {
  for (const bin of candidates) {
    if (spawnSync(bin, ["-v"], { stdio: "ignore" }).error === undefined) return bin;
  }
  return null;
}

const nginx = findBinary(["nginx", "/usr/sbin/nginx"]);
const openssl = findBinary(["openssl"]);
const skip = !nginx || !openssl ? "nginx and openssl are required for this test" : false;

describe("nginx -t accepts generated configs", { skip }, () => {
  let dir = "";
  let version = "1.25.1";
  // Some containers have no IPv6 stack; nginx -t then fails to open [::]:80.
  let ipv6 = true;

  before(async () => {
    ipv6 = await new Promise<boolean>((resolve) => {
      const probe = createServer();
      probe.once("error", () => resolve(false));
      probe.listen(0, "::1", () => probe.close(() => resolve(true)));
    });
    dir = mkdtempSync(join(tmpdir(), "nginx-gen-"));
    // `nginx -v` prints "nginx version: nginx/1.24.0 (Ubuntu)" on stderr.
    const v = spawnSync(nginx!, ["-v"], { encoding: "utf8" }).stderr;
    version = /nginx\/(\d+\.\d+\.\d+)/.exec(v)?.[1] ?? version;
    // Throwaway self-signed cert so nginx can load the TLS directives.
    execFileSync(openssl!, [
      "req", "-x509", "-newkey", "rsa:2048", "-nodes", "-days", "1", "-subj", "/CN=localhost",
      "-keyout", join(dir, "key.pem"), "-out", join(dir, "cert.pem"),
    ], { stdio: "ignore" });
  });

  after(() => rmSync(dir, { recursive: true, force: true }));

  /** Wrap site files in a minimal main config and run `nginx -t`. */
  function nginxTest(siteFiles: string[]): { ok: boolean; output: string } {
    const main = join(dir, "nginx.conf");
    writeFileSync(main, [
      `pid ${join(dir, "nginx.pid")};`,
      `error_log ${join(dir, "error.log")};`,
      "events {}",
      "http {",
      `    access_log ${join(dir, "access.log")};`,
      ...siteFiles.map((f) => `    include ${f};`),
      "}",
    ].join("\n"));
    const r = spawnSync(nginx!, ["-t", "-p", dir, "-c", main], { encoding: "utf8" });
    return { ok: r.status === 0, output: r.stderr };
  }

  function writeSite(name: string, extra: Record<string, string | boolean> = {}, preset?: string): string {
    const r = generateFromFields(
      { targetVersion: version, ipv6, certificate: join(dir, "cert.pem"), certificateKey: join(dir, "key.pem"), ...extra },
      { preset },
    );
    assert.ok(r.ok, JSON.stringify(r.errors));
    const file = join(dir, `${name}.conf`);
    writeFileSync(file, r.text);
    return file;
  }

  for (const preset of PRESETS) {
    test(`preset ${preset.name}`, () => {
      const result = nginxTest([writeSite(preset.name, {}, preset.name)]);
      assert.ok(result.ok, result.output);
    });
  }

  test("all presets together do not collide (unique upstream/zone/map names)", () => {
    const files = PRESETS.map((p) => writeSite(`all-${p.name}`, {}, p.name));
    const result = nginxTest(files);
    assert.ok(result.ok, result.output);
  });

  test("a hand-tuned config with every option", () => {
    const file = writeSite("full", {
      kind: "proxy", serverNames: "full.test", upstreams: "127.0.0.1:1 weight=5\n[::1]:2\nunix:/run/app.sock backup",
      lbMethod: "least_conn", websocket: true, tls: true, hsts: true, httpsPort: "8443", listenPort: "8080",
      clientMaxBodySize: "50m", rateLimit: "7", rateBurst: "3", accessLog: "off",
    });
    const result = nginxTest([file]);
    assert.ok(result.ok, result.output);
  });
});

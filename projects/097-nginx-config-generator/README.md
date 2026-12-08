# 097 · Nginx Config Generator

Fill in a form and get a production-style nginx server config. It handles static sites, single-page apps and reverse proxies / load balancers, with optional HTTPS, HTTP/2, WebSockets, gzip, security headers and rate limiting. The same TypeScript generator runs in the browser form and in a command-line tool, and every input is validated before any config is printed.

The test suite also runs each generated config through a real `nginx -t`, so the output is checked by nginx itself, not just compared against strings.

## Key CS concepts

- **AST + pretty-printer.** The generator never glues strings together. It builds a small syntax tree of `Directive`, `Block`, `Comment` and `BlankLine` nodes (`src/ast.ts`), and a recursive renderer prints it. That keeps braces balanced and indentation consistent, and values in each run of directives line up the way a hand-written config would.
- **Lexical escaping.** `quoteArg` knows which characters end an nginx token (`; { } # " '` and whitespace). It quotes and escapes only the arguments that need it, so `$host$request_uri` and regex locations stay bare while header values such as `max-age=63072000; includeSubDomains` get quoted.
- **Config injection defence.** User input ends up inside a config file that runs as root, so validation uses strict allow-lists (host-name grammar, safe absolute paths, `host:port` / `unix:` upstreams). `example.com; include /etc/shadow` is rejected outright, the config-file version of SQL injection. Quoting is a second layer on top of that.
- **Layered configuration.** Settings merge as `defaults ← preset ← JSON file ← CLI flags / form`. Every layer is a `Partial<SiteConfig>`, so a preset only lists what it changes.
- **Parse at the edge.** `src/fields.ts` is the only place where strings become typed values (numbers, booleans, upstream records). Form fields, CLI flags and JSON all go through that same parser.
- **Version-aware code generation.** nginx 1.25.1 replaced `listen 443 ssl http2` with `http2 on;`. The generator compares versions numerically (so `1.9` < `1.25`) and emits the right syntax for the version you target.
- **Namespacing.** Upstream names, rate-limit zones and WebSocket `map` variables are derived from the server name (`api_example_com_backend`), so several generated sites can be included into one `http {}` block without collisions. A test checks this with nginx.
- **nginx semantics worth knowing.** `add_header` is not inherited by a location that defines its own, so every header lives at server level and caching uses `expires`. `ip_hash` can't use `backup` servers, which validation catches. `proxy_set_header Connection ""` keeps upstream keep-alive working. A `map` sends `Connection: upgrade` only for real WebSocket handshakes.
- **Path-traversal-safe static server.** The local web server normalises each request path and checks that it stays inside `web/` or `dist/`, so `/%2e%2e/etc/passwd` is refused.

## Project layout

```
src/config.ts     SiteConfig model, defaults, layering, version compare, site ids
src/fields.ts     raw form/flag/JSON values → typed config (the parsing edge)
src/validate.ts   allow-list validation; errors vs. warnings
src/ast.ts        nginx syntax tree, quoting, pretty-printer
src/generate.ts   SiteConfig → AST (upstream, map, limit_req_zone, server blocks)
src/presets.ts    static, spa, reverse-proxy, load-balancer, websocket, local-dev
src/index.ts      public API: generateFromFields()
src/cli.ts        `nginx-gen` command; run() is pure for testing
src/serve.ts      localhost-only static server for the web form
src/web/app.ts    browser form logic (live preview, inline errors, copy/download)
web/              index.html + style.css
examples/         sample JSON site definition
test/             node:test suites (60 tests), including real `nginx -t` checks
```

## Build, run, test

Requires Node.js 18+. The integration tests also need `nginx` and `openssl` on the PATH (`sudo apt install nginx-core openssl`). Without them those tests are skipped and the rest still run.

```bash
npm install
npm test                 # compile with tsc, run node --test (60 tests)

npm start                # build + open the web form at http://127.0.0.1:8080/
PORT=3000 npm start      # pick another port

npm run build
node dist/cli.js --help
node dist/cli.js --preset reverse-proxy --server-name api.mysite.dev --upstream 127.0.0.1:8000
node dist/cli.js --config examples/node-app.json -o myapp.conf
npm link && nginx-gen --list-presets    # optional global command
```

Install a generated file the usual way:

```bash
sudo cp myapp.conf /etc/nginx/conf.d/
sudo nginx -t && sudo systemctl reload nginx
```

### CLI flags

Every form field is also a kebab-case flag: `--kind`, `--server-name` (repeatable), `--listen-port`, `--root`, `--index`, `--upstream` (repeatable, `"host:port weight=N backup"`), `--lb-method`, `--keepalive`, `--websocket`, `--tls`, `--certificate`, `--certificate-key`, `--https-port`, `--hsts`, `--client-max-body-size`, `--rate-limit`, `--rate-burst`, `--access-log`, `--target-version`. Boolean flags can be negated: `--no-gzip`, `--no-ipv6`, `--no-redirect-http`, `--no-http2`, `--no-security-headers`. `--print-config` prints the final merged settings as JSON.

Exit codes: `0` success, `1` validation errors, `2` usage errors. Warnings (for settings that have no effect, like HSTS without TLS) go to stderr and don't fail the run.

## Example

```console
$ nginx-gen --preset load-balancer --websocket
# shop.example.com — reverse proxy (HTTPS)
# Generated by nginx-config-generator for nginx >= 1.25.1. Test with: nginx -t

# Rate limit: 50 req/s per client IP (10 MB of state ≈ 160k IPs)
limit_req_zone $binary_remote_addr zone=shop_example_com_limit:10m rate=50r/s;

# 2 primary backend(s), least conn balancing
upstream shop_example_com_backend {
    least_conn;
    server     10.0.0.11:8080 weight=2;
    server     10.0.0.12:8080;
    server     10.0.0.13:8080 backup;
    keepalive  32;
}

# WebSocket: forward the upgrade handshake only when requested
map $http_upgrade $shop_example_com_connection_upgrade {
    default upgrade;
    ''      close;
}

server {
    listen        80;
    listen        [::]:80;
    server_name   shop.example.com;
    ...
    location / {
        return 301 https://$host$request_uri;
    }
}

server {
    listen      443 ssl;
    listen      [::]:443 ssl;
    http2       on;
    server_name shop.example.com;

    ssl_certificate           /etc/letsencrypt/live/shop.example.com/fullchain.pem;
    ...
    location / {
        limit_req             zone=shop_example_com_limit burst=100 nodelay;
        proxy_pass            http://shop_example_com_backend;
        proxy_set_header      Upgrade $http_upgrade;
        proxy_set_header      Connection $shop_example_com_connection_upgrade;
        ...
    }
}
```

Bad input is rejected with field-level messages:

```console
$ nginx-gen --kind proxy --server-name "evil.com;" --upstream 127.0.0.1
error: serverNames: "evil.com;" is not a valid host name
error: upstreams: server 1: "127.0.0.1" must look like host:port, [ipv6]:port or unix:/path
```

In the web form those errors also show up inline and highlight the field. Copy and Download stay disabled until the config is valid.

## Possible extensions

- Import: parse an existing nginx config back into the AST and the form (the AST already supports this direction).
- More site kinds: PHP-FPM (`fastcgi_pass`), gRPC proxying, TCP/UDP `stream {}` load balancing.
- Per-path locations, e.g. `/api` to a proxy and `/` to static files, in one server.
- Content-Security-Policy builder and a Mozilla-SSL-config "modern / intermediate" switch.
- A Docker-based test that starts nginx with the config and makes real HTTP requests against it.

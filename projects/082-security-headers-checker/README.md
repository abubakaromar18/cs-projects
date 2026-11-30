# 082 · Security Headers Checker

A dependency-free Go CLI that audits the HTTP **security response headers** of a
site and gives it a score out of 100 and a letter grade (A+ to F). Each finding
explains what's wrong and how to fix it. You can check a live URL or a saved
header dump (`curl -sI ... | secheaders -file -`), and the output comes as
coloured text or JSON. A `-fail-under` threshold lets you use it as a CI gate.

> **Scope:** this is a defensive tool. It sends one ordinary `GET` request, the
> same as a browser would. Only point it at your own sites, `localhost`, or
> systems you're authorised to assess.

```
$ secheaders -file testdata/weak.txt
Security headers for testdata/weak.txt
HTTP status: 200   TLS: true
------------------------------------------------------------------------
[FAIL] Content-Security-Policy (0/25)
       missing; no defence-in-depth against XSS and data injection
[FAIL] Strict-Transport-Security (0/20)
       missing; browsers may be downgraded to HTTP (add max-age=31536000; includeSubDomains)
[FAIL] X-Content-Type-Options (0/10)
       missing; browsers may MIME-sniff responses into executable types
[FAIL] X-Frame-Options (0/15)
       missing and no CSP frame-ancestors; page can be framed (clickjacking)
[WARN] Referrer-Policy (5/10)
       missing; browsers default to strict-origin-when-cross-origin, but set it explicitly
[WARN] Server (-5)
       reveals software version; helps attackers match known CVEs
       value: Apache/2.4.41 (Ubuntu)
[WARN] Set-Cookie: PHPSESSID (-3)
       missing Secure, HttpOnly, SameSite
[WARN] X-Powered-By (-5)
       discloses backend technology; remove this header
       value: PHP/7.4.3
[INFO] X-XSS-Protection
       legacy XSS auditor is removed from modern browsers ...
...
------------------------------------------------------------------------
Score: 0/100   Grade: F   (0 pass, 7 warn, 4 fail, 1 info)

$ secheaders -file testdata/strong.txt | tail -1
Score: 100/100   Grade: A+   (9 pass, 0 warn, 0 fail, 1 info)
```

## What gets checked

| Rule | Points | Pass when |
|------|-------:|-----------|
| `Strict-Transport-Security` | 20 | served over HTTPS with `max-age` ≥ 1 year (a shorter max-age earns half) |
| `Content-Security-Policy` | 25 | a script policy exists with no `'unsafe-inline'` (unless a nonce or hash is used), no `'unsafe-eval'`, no `*`/`https:`/`data:` script sources, `object-src 'none'` and `base-uri`. Each problem costs 5 points, with a floor of 5. A Report-Only policy alone earns 5. |
| Clickjacking | 15 | CSP `frame-ancestors` (not `*`), or `X-Frame-Options: DENY`/`SAMEORIGIN` |
| `X-Content-Type-Options` | 10 | `nosniff` |
| `Referrer-Policy` | 10 | effective token is `no-referrer`, `same-origin`, `strict-origin` or `strict-origin-when-cross-origin` |
| `Permissions-Policy` | 10 | present (the legacy `Feature-Policy` earns half) |
| `Cross-Origin-Opener-Policy` | 5 | `same-origin` / `same-origin-allow-popups` |
| `Cross-Origin-Resource-Policy` | 5 | `same-origin` / `same-site` (`cross-origin` is accepted as a deliberate choice) |

**Penalties** are capped at 15 in total:

- **−5** each for `Server` banners that include a version, and for `X-Powered-By` or `X-AspNet-Version`.
- **−3** per cookie that's missing `Secure` (on HTTPS), `HttpOnly` or `SameSite`.

A legacy `X-XSS-Protection: 1` header is noted for information only.

**Grades:** A+ ≥ 95 with no failed rule · A ≥ 85 · B ≥ 70 · C ≥ 55 · D ≥ 40 · F below 40.

## CS concepts demonstrated

- **Web security model.** The checks cover transport security (HSTS and downgrade attacks), XSS mitigation through CSP, clickjacking, MIME sniffing, referrer leakage, cross-origin isolation (COOP and CORP against Spectre-style attacks), and cookie hardening.
- **Protocol parsing.** HSTS directives follow RFC 6797 (case-insensitive, quoted values allowed). For CSP, the first duplicate directive wins and `default-src` is used as a fallback. For `Referrer-Policy`, the last recognised token wins. Raw header dumps are parsed with `net/textproto`, and when a dump holds several responses (`curl -IL`), the last one is used.
- **Rule-engine design.** Each rule is a small pure function `Input → []Finding`, registered in a table, so adding a rule touches nothing else. All network I/O sits in a separate package, which keeps the scoring logic deterministic and easy to test.
- **Weighted scoring** with a capped penalty term, and grade thresholds that need both a high score and no failed rules.
- **Testable CLI design.** `run(args, stdin, stdout, stderr) int` lets tests drive the whole program in-process. Network tests use `httptest` servers, including a TLS one, with no external traffic.

## Layout

```
cmd/secheaders/     CLI entry point (flags, exit codes, TTY detection)
internal/audit/     pure rule engine: checks.go (rules + parsers), audit.go (scoring)
internal/fetch/     live HTTP(S) fetch with redirect control, raw dump parser
internal/report/    text (optionally coloured) and JSON renderers
testdata/           sample weak and strong header dumps
```

## Build, run, test

Requires Go 1.22 or newer. It uses the standard library only.

```bash
make build                       # -> bin/secheaders
make test                        # go test ./...
make cover                       # coverage summary
make run-demo                    # audit the bundled sample dumps (offline)

./bin/secheaders http://localhost:8080
./bin/secheaders -follow https://my-own-site.example
./bin/secheaders -json -fail-under 85 https://staging.my-own-site.example   # CI gate
curl -sI https://my-own-site.example | ./bin/secheaders -file -
```

| Flag | Meaning |
|------|---------|
| `-file PATH` | audit a raw header dump (`-` = stdin) instead of fetching |
| `-https` | with `-file`: treat the dump as an HTTPS response (default `true`) |
| `-follow` | follow redirects and audit the final response. Without it, the redirect response itself is audited, since it should carry HSTS too. |
| `-timeout` | request timeout (default `10s`) |
| `-json` | machine-readable output |
| `-no-color` | disable ANSI colour (it's off automatically when output isn't a TTY) |
| `-fail-under N` | exit with status `2` when the score is below `N` |

Exit codes: `0` success, `1` usage or fetch error, `2` below the threshold.

## Possible extensions

- Check whether a domain is on the HSTS preload list, and its `preload` requirements.
- Run a deeper CSP analysis, for example flagging known JSONP and Angular bypass hosts in `script-src`, or detecting `strict-dynamic`.
- Audit several URLs concurrently from a file and print a summary table.
- Check `Cache-Control` on authenticated pages and CORS (`Access-Control-Allow-Origin: *` with credentials).
- Output a remediation snippet for nginx, Apache or Caddy config.

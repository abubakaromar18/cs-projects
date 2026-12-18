# HTTP Server From Scratch

`tinyhttpd` is a static-file HTTP/1.1 server written in C11 against plain
POSIX sockets. It has no dependencies beyond libc and pthreads. It serves files
from a document root with correct MIME types, keeps connections alive
(pipelining included), answers conditional GETs with `304 Not Modified`,
generates directory indexes, and refuses path-traversal, dotfile and
symlink-escape tricks.

```
$ ./tinyhttpd -r examples/site -p 8080
Serving /home/you/118-http-server-from-scratch/examples/site on http://127.0.0.1:8080/
127.0.0.1 - - [18/Dec/2026:08:48:21 -0600] "GET /css/style.css HTTP/1.1" 200 165
127.0.0.1 - - [18/Dec/2026:08:48:21 -0600] "GET / HTTP/1.1" 200 381
```

## Features

| Feature | Details |
|---|---|
| Methods | `GET`, `HEAD`. Any other method gets `405` with an `Allow` header |
| Persistent connections | HTTP/1.1 keeps the connection open by default, and HTTP/1.0 does so when the client sends `Connection: keep-alive`. Pipelined requests are handled. Idle connections time out (`-t`), and there is a cap on requests per connection (`-n`) |
| MIME types | About 30 extensions, matched case-insensitively. Text types get `charset=utf-8`. Anything else is `application/octet-stream` |
| Caching | `Last-Modified` header, plus `If-Modified-Since` → `304` |
| Directories | `/dir` → `301` to `/dir/` (query string kept). Serves `index.html` if present, otherwise a sorted, HTML-escaped listing |
| Safety | Strict parser, `..` traversal blocked (even percent-encoded), `%00` rejected, dotfiles (`.git`, `.env`) never served, symlinks pointing outside the root refused, size limits on the head, header count, target and body |
| Concurrency | One thread per connection, a concurrent-connection cap (`503` beyond it), graceful exit on SIGINT/SIGTERM |
| Logging | Common Log Format on stdout (`-q` turns it off) |

The server binds to `127.0.0.1` unless you tell it otherwise. It is meant for
learning and local development, not for exposure to the internet.

## Key CS concepts

- **Sockets API**: `socket → bind → listen → accept`, `SO_REUSEADDR`,
  `TCP_NODELAY` (avoids the Nagle/delayed-ACK stall when sending small
  responses on a kept-alive connection), and `SO_RCVTIMEO` as the idle timer.
- **Stream framing**: TCP delivers bytes, not messages. The connection loop
  buffers input, asks the parser whether a full request is there yet
  (`HTTP_PARSE_INCOMPLETE`), and uses the `consumed` count to `memmove` the
  remaining bytes forward. Pipelining comes for free from this design.
- **Writing a protocol parser**: a zero-allocation parser for the RFC 9112
  request line and headers. It is deliberately strict (CRLF only, no
  obsolete line folding, no space before the colon, at most one
  `Content-Length`, `Transfer-Encoding` refused), because lenient parsers
  are where request-smuggling bugs come from.
- **Security at a trust boundary**: URL decoding and path normalisation happen
  in one module (`path.c`) before anything touches the filesystem. A
  `realpath()` check then catches symlinks, which purely lexical checks can't
  see.
- **Concurrency**: detached POSIX threads, an atomic connection counter, a
  mutex around the shared log, and signal masking so SIGINT always interrupts
  the accepting thread's `accept()`.
- **Streaming I/O**: files are sent in 32 KiB chunks, so a large file never
  sits in memory all at once. `send_all` handles short writes.
- **Data structures**: a doubling growable buffer (`strbuf`, amortised O(1)
  appends) and `qsort` for directory listings.

## Layout

```
src/
  http.[ch]     request parser, keep-alive rules, dates, response heads (pure)
  path.[ch]     percent-decoding, normalisation, traversal checks (pure)
  mime.[ch]     extension → Content-Type table (pure)
  strbuf.[ch]   growable buffer with HTML / URL escaping (pure)
  listing.[ch]  directory index pages
  server.[ch]   sockets, threads, request dispatch, file streaming
  main.c        command-line options
tests/
  test_units.c        115 checks on the pure modules
  test_integration.py 24 end-to-end tests over real sockets
examples/site/  a tiny site for `make run`
```

## Build, run, test

You need a C11 compiler, make, and Python 3 for the integration tests. It
builds on Linux and macOS.

```sh
make                 # builds ./tinyhttpd
make run             # serves examples/site on http://127.0.0.1:8080/
make test            # unit tests + integration tests
make sanitize        # full suite under AddressSanitizer + UBSan
```

Options:

```
./tinyhttpd [-r root] [-p port] [-b addr] [-t timeout] [-n max-requests] [-c max-conns] [-q]
  -p 0  picks a free port and prints it (the integration tests use this)
```

Example session:

```sh
$ curl -i http://127.0.0.1:8080/css/style.css
HTTP/1.1 200 OK
Date: Fri, 18 Dec 2026 14:48:21 GMT
Server: tinyhttpd/1.0
Content-Type: text/css; charset=utf-8
Content-Length: 165
Connection: keep-alive
Last-Modified: Fri, 18 Dec 2026 14:47:49 GMT
Keep-Alive: timeout=5, max=100

$ curl -s -o /dev/null -w '%{http_code}\n' --path-as-is http://127.0.0.1:8080/../../etc/passwd
403
$ curl -sI http://127.0.0.1:8080/css | head -1     # redirect to the directory
HTTP/1.1 301 Moved Permanently
```

What the tests cover: parser edge cases (incomplete input, pipelining, bodies,
oversized and malformed input, smuggling-style headers), keep-alive semantics
for 1.0 and 1.1, date round-trips, MIME lookup, traversal attempts (plain,
encoded, `..%2f`), dotfiles, symlink escape, a 3 MiB binary transfer checked
byte for byte, HEAD, 304s, directory redirects and listings, idle timeout,
the per-connection request cap, and 20 concurrent keep-alive clients.

## Possible extensions

- `Range` requests (`206 Partial Content`) for resumable downloads and video seeking
- `sendfile(2)` zero-copy transfers on Linux
- An event loop (`epoll`/`kqueue`) with non-blocking sockets in place of thread-per-connection
- IPv6 and dual-stack listening
- `ETag` / `If-None-Match`, and gzip for precompressed `.gz` siblings
- TLS via OpenSSL or mbedTLS
- Chunked request bodies and a small CGI or reverse-proxy mode

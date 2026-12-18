#!/usr/bin/env python3
"""End-to-end tests: start tinyhttpd on 127.0.0.1 with a temporary document
root and talk to it over real TCP sockets.

Usage: python3 tests/test_integration.py ./tinyhttpd
"""
import email.utils
import http.client
import os
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest

BINARY = None


def recv_response(sock, data=b""):
    """Read exactly one HTTP response (head + Content-Length body) from sock.

    `data` is any already-received bytes; the bytes read past this response
    are returned last so the caller can parse the next pipelined response."""
    while b"\r\n\r\n" not in data:
        chunk = sock.recv(65536)
        if not chunk:
            break
        data += chunk
    head, _, rest = data.partition(b"\r\n\r\n")
    lines = head.decode("latin-1").split("\r\n")
    status = int(lines[0].split()[1])
    headers = {}
    for line in lines[1:]:
        k, _, v = line.partition(":")
        headers[k.strip().lower()] = v.strip()
    length = int(headers.get("content-length", "0"))
    while len(rest) < length:
        chunk = sock.recv(65536)
        if not chunk:
            break
        rest += chunk
    return status, headers, rest[:length], rest[length:]


class ServerTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.root = tempfile.mkdtemp(prefix="tinyhttpd-root-")
        cls.outside = tempfile.mkdtemp(prefix="tinyhttpd-outside-")
        cls.write("index.html", b"<h1>home</h1>")
        cls.write("style.css", b"body{}")
        cls.write("data.json", b'{"ok":true}')
        cls.write("docs/readme.txt", b"read me")
        cls.write("docs/with space.txt", b"spaced")
        cls.write(".env", b"SECRET=1")
        cls.big = os.urandom(3 * 1024 * 1024 + 17)
        cls.write("big.bin", cls.big)
        os.makedirs(os.path.join(cls.root, "empty"))
        with open(os.path.join(cls.outside, "secret.txt"), "w") as f:
            f.write("outside the root")
        os.symlink(os.path.join(cls.outside, "secret.txt"),
                   os.path.join(cls.root, "escape.txt"))

        cls.proc = subprocess.Popen(
            [BINARY, "-r", cls.root, "-p", "0", "-t", "1", "-n", "50", "-q"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        line = cls.proc.stdout.readline()
        if not line.startswith("Serving"):
            raise RuntimeError("server failed to start: " + line + cls.proc.stderr.read())
        cls.port = int(line.rsplit(":", 1)[1].strip("/\n"))

    @classmethod
    def tearDownClass(cls):
        cls.proc.terminate()
        cls.proc.wait(timeout=5)
        shutil.rmtree(cls.root)
        shutil.rmtree(cls.outside)

    @classmethod
    def write(cls, rel, data):
        path = os.path.join(cls.root, rel)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        with open(path, "wb") as f:
            f.write(data)

    def connect(self):
        s = socket.create_connection(("127.0.0.1", self.port), timeout=5)
        self.addCleanup(s.close)
        return s

    def raw(self, request):
        s = self.connect()
        s.sendall(request)
        return recv_response(s)

    def get(self, path, method="GET", headers=None):
        c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        self.addCleanup(c.close)
        c.request(method, path, headers=headers or {})
        r = c.getresponse()
        return r, r.read()

    # --- basic serving --------------------------------------------------

    def test_index(self):
        r, body = self.get("/")
        self.assertEqual(r.status, 200)
        self.assertEqual(body, b"<h1>home</h1>")
        self.assertEqual(r.getheader("Content-Type"), "text/html; charset=utf-8")
        self.assertEqual(r.getheader("Server"), "tinyhttpd/1.0")
        self.assertIsNotNone(email.utils.parsedate_to_datetime(r.getheader("Date")))

    def test_mime_types(self):
        for path, ctype in [("/style.css", "text/css; charset=utf-8"),
                            ("/data.json", "application/json"),
                            ("/docs/readme.txt", "text/plain; charset=utf-8"),
                            ("/big.bin", "application/octet-stream")]:
            r, _ = self.get(path)
            self.assertEqual(r.getheader("Content-Type"), ctype, path)

    def test_percent_encoded_and_query(self):
        r, body = self.get("/docs/with%20space.txt?v=3")
        self.assertEqual((r.status, body), (200, b"spaced"))

    def test_head(self):
        r, body = self.get("/style.css", method="HEAD")
        self.assertEqual(r.status, 200)
        self.assertEqual(r.getheader("Content-Length"), "6")
        self.assertEqual(body, b"")

    def test_large_file_integrity(self):
        r, body = self.get("/big.bin")
        self.assertEqual(r.status, 200)
        self.assertEqual(int(r.getheader("Content-Length")), len(self.big))
        self.assertEqual(body, self.big)

    # --- errors -----------------------------------------------------------

    def test_not_found(self):
        r, body = self.get("/nope.html")
        self.assertEqual(r.status, 404)
        self.assertIn(b"404 Not Found", body)

    def test_method_not_allowed(self):
        r, _ = self.get("/", method="DELETE")
        self.assertEqual(r.status, 405)
        self.assertEqual(r.getheader("Allow"), "GET, HEAD")

    def test_bad_requests(self):
        self.assertEqual(self.raw(b"GET / HTTP/1.1\r\n\r\n")[0], 400)        # no Host
        self.assertEqual(self.raw(b"garbage\r\n\r\n")[0], 400)
        self.assertEqual(self.raw(b"GET / HTTP/3.0\r\nHost: x\r\n\r\n")[0], 505)
        self.assertEqual(self.raw(b"GET /%zz HTTP/1.1\r\nHost: x\r\n\r\n")[0], 400)
        self.assertEqual(self.raw(b"POST / HTTP/1.1\r\nHost: x\r\n"
                                  b"Transfer-Encoding: chunked\r\n\r\n")[0], 501)

    def test_oversized_headers(self):
        s = self.connect()
        s.sendall(b"GET / HTTP/1.1\r\nHost: x\r\nX-Big: " + b"a" * 20000 + b"\r\n\r\n")
        self.assertEqual(recv_response(s)[0], 431)

    # --- security ---------------------------------------------------------

    def test_path_traversal(self):
        for target in [b"/../etc/passwd", b"/docs/../../etc/passwd",
                       b"/%2e%2e/%2e%2e/etc/passwd", b"/..%2f..%2fetc%2fpasswd"]:
            status = self.raw(b"GET " + target + b" HTTP/1.1\r\nHost: x\r\n\r\n")[0]
            self.assertEqual(status, 403, target)

    def test_dotfiles_hidden(self):
        self.assertEqual(self.raw(b"GET /.env HTTP/1.1\r\nHost: x\r\n\r\n")[0], 403)

    def test_symlink_escape(self):
        self.assertEqual(self.get("/escape.txt")[0].status, 403)

    # --- directories --------------------------------------------------------

    def test_directory_redirect(self):
        r, _ = self.get("/docs?x=1")
        self.assertEqual(r.status, 301)
        self.assertEqual(r.getheader("Location"), "/docs/?x=1")

    def test_directory_listing(self):
        r, body = self.get("/docs/")
        self.assertEqual(r.status, 200)
        self.assertIn(b"Index of /docs/", body)
        self.assertIn(b'href="with%20space.txt"', body)
        self.assertIn(b'href="../"', body)
        r, body = self.get("/empty/")
        self.assertEqual(r.status, 200)

    # --- caching ------------------------------------------------------------

    def test_conditional_get(self):
        r, _ = self.get("/style.css")
        lastmod = r.getheader("Last-Modified")
        self.assertIsNotNone(lastmod)
        r, body = self.get("/style.css", headers={"If-Modified-Since": lastmod})
        self.assertEqual((r.status, body), (304, b""))
        r, _ = self.get("/style.css",
                        headers={"If-Modified-Since": "Sat, 01 Jan 2000 00:00:00 GMT"})
        self.assertEqual(r.status, 200)

    # --- persistent connections -----------------------------------------

    def test_keep_alive_reuses_socket(self):
        s = self.connect()
        for path in [b"/style.css", b"/data.json", b"/nope", b"/docs/readme.txt"]:
            s.sendall(b"GET " + path + b" HTTP/1.1\r\nHost: x\r\n\r\n")
            status, headers, body, extra = recv_response(s)
            self.assertEqual(headers["connection"], "keep-alive")
            self.assertEqual(extra, b"")
        self.assertEqual(body, b"read me")

    def test_pipelining(self):
        s = self.connect()
        s.sendall(b"GET /style.css HTTP/1.1\r\nHost: x\r\n\r\n"
                  b"HEAD /data.json HTTP/1.1\r\nHost: x\r\n\r\n"
                  b"GET /docs/readme.txt HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
        data = b""
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            data += chunk
        self.assertEqual(data.count(b"HTTP/1.1 200 OK"), 3)
        self.assertTrue(data.startswith(b"HTTP/1.1 200 OK"))
        self.assertIn(b"body{}", data)
        self.assertTrue(data.endswith(b"read me"))
        self.assertNotIn(b'{"ok":true}', data)                  # HEAD has no body

    def test_connection_close(self):
        s = self.connect()
        s.sendall(b"GET /style.css HTTP/1.1\r\nHost: x\r\nConnection: close\r\n\r\n")
        _, headers, _, _ = recv_response(s)
        self.assertEqual(headers["connection"], "close")
        self.assertEqual(s.recv(1), b"")                         # server closed

    def test_http10_closes_by_default(self):
        s = self.connect()
        s.sendall(b"GET /style.css HTTP/1.0\r\n\r\n")
        _, headers, body, _ = recv_response(s)
        self.assertEqual((headers["connection"], body), ("close", b"body{}"))
        self.assertEqual(s.recv(1), b"")

    def test_http10_keep_alive(self):
        s = self.connect()
        for _ in range(2):
            s.sendall(b"GET /style.css HTTP/1.0\r\nConnection: keep-alive\r\n\r\n")
            self.assertEqual(recv_response(s)[1]["connection"], "keep-alive")

    def test_request_body_is_skipped(self):
        s = self.connect()
        s.sendall(b"POST /style.css HTTP/1.1\r\nHost: x\r\nContent-Length: 4\r\n\r\nGET "
                  b"GET /style.css HTTP/1.1\r\nHost: x\r\n\r\n")
        status, _, _, extra = recv_response(s)
        self.assertEqual(status, 405)
        self.assertEqual(recv_response(s, extra)[0], 200)

    def test_idle_timeout(self):
        s = self.connect()
        start = time.monotonic()
        self.assertEqual(s.recv(1), b"")                         # -t 1 closes us
        self.assertLess(time.monotonic() - start, 4)

    def test_max_requests_per_connection(self):
        s = self.connect()
        for i in range(50):
            s.sendall(b"GET /style.css HTTP/1.1\r\nHost: x\r\n\r\n")
            _, headers, _, _ = recv_response(s)
        self.assertEqual(headers["connection"], "close")         # 50th is the last

    def test_concurrent_clients(self):
        errors = []

        def worker():
            try:
                c = http.client.HTTPConnection("127.0.0.1", self.port, timeout=10)
                for _ in range(10):
                    c.request("GET", "/data.json")
                    r = c.getresponse()
                    if r.read() != b'{"ok":true}':
                        errors.append("bad body")
                c.close()
            except Exception as e:                               # noqa: BLE001
                errors.append(repr(e))

        threads = [threading.Thread(target=worker) for _ in range(20)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errors, [])


if __name__ == "__main__":
    if len(sys.argv) < 2:
        sys.exit("usage: test_integration.py PATH_TO_TINYHTTPD")
    BINARY = os.path.abspath(sys.argv.pop(1))
    unittest.main(verbosity=2)

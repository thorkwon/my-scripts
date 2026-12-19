import functools
import http.client
import http.server
import os
import tempfile
import threading
import unittest
from pathlib import Path

from preview_html import UTF8RequestHandler


class QuietHandler(UTF8RequestHandler):
    def log_message(self, *args):
        pass


class PreviewTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        handler = functools.partial(QuietHandler, directory=str(self.root))
        server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
        self.addCleanup(server.server_close)
        threading.Thread(target=server.serve_forever, args=(0.02,), daemon=True).start()
        self.addCleanup(server.shutdown)
        self.client = http.client.HTTPConnection(*server.server_address, timeout=5)
        self.addCleanup(self.client.close)

    def get(self, url, status=200, **headers):
        self.client.request("GET", url, headers=headers)
        response = self.client.getresponse()
        body = response.read()
        self.assertEqual(response.status, status, url)
        return response.headers, body

    def test_asset_queries(self):
        for filename in ("app.js", "style.css", "pic.png"):
            (self.root / filename).write_bytes(b"asset")
            url = "/" + filename
            original, _ = self.get(url)
            for query in ("view=1", "preview=1", "view=1&v=2"):
                headers, data = self.get(url + "?" + query)
                self.assertEqual(headers["Content-Type"], original["Content-Type"])
                self.assertEqual(data, b"asset")
            self.assertIn(b"?__preview_html=content", self.get(url + "?__preview_html=view")[1])

    @unittest.skipUnless(os.name == "posix", "POSIX byte paths")
    def test_byte_paths(self):
        folder = self.root / os.fsdecode(b"sub-\xff")
        folder.mkdir()
        self.assertIn(b"/sub-%FF/", self.get("/?listing=1")[1])
        for byte in (b"\xfe", b"\xff"):
            (folder / os.fsdecode(byte + b".txt")).write_bytes(byte.hex().encode())
        _, listing = self.get("/sub-%FF/?listing=1&current=%FE.txt")
        self.assertIn("�.txt", listing.decode())
        self.assertEqual(listing.count(b"aria-current=\"page\""), 1)
        for token in ("FE", "FF"):
            path = f"/sub-%FF/%{token}.txt"
            self.assertIn(path.encode(), listing)
            self.assertEqual(self.get(path + "?__preview_html=content")[1], token.lower().encode())

    def test_same_second_update(self):
        file = self.root / "file.txt"
        for query in ("", "?__preview_html=content"):
            url = "/file.txt" + query
            file.write_bytes(b"old")
            os.utime(file, (1700000000, 1700000000.1))
            headers, _ = self.get(url)
            self.assertEqual(headers["Cache-Control"], "no-cache")
            condition = {"If-None-Match": headers["ETag"]}
            self.get(url, 304, **condition)
            file.write_bytes(b"new")
            os.utime(file, (1700000000, 1700000000.9))
            date = {"If-Modified-Since": headers["Last-Modified"]}
            updated, data = self.get(url, **condition, **date)
            self.assertEqual(data, b"new")
            self.assertNotEqual(updated["ETag"], headers["ETag"])
            self.assertEqual(self.get(url, **date)[1], b"new")

    def test_preview_limits_and_hidden_paths(self):
        for name in ("a.txt", "a.md", "file"):
            path = self.root / name
            url = "/" + name
            preview = url if name == "a.md" else url + "?__preview_html=content"
            path.write_bytes(b"x" * 2**20)
            self.get(preview)
            path.write_bytes(b"x" * (2**20 + 1))
            self.get(preview, 413)
            self.assertEqual(len(self.get(url + "?raw=1")[1]), 2**20 + 1)
        (self.root / ".env").touch()
        self.get("/%2Eenv?__preview_html=content", 403)

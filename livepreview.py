"""Live preview for web pages.

Run (F5) on an HTML, CSS or JS file opens the page through this tiny web server instead of
as a plain file. The server adds a few lines of JavaScript to every HTML page it sends:
they ask PyEditor about once a second "has anything been saved?" and reload the page when
it has. So: change your CSS, press Ctrl+S, and the browser updates by itself.

Safety: the server only listens on this computer (127.0.0.1, not the network), serves only
the website's own folder, and stops when PyEditor closes.
"""
import http.server
import os
import threading
import urllib.parse

RELOAD_PATH = "/__pyeditor_reload"
RELOAD_SCRIPT = b"""
<script>/* added by PyEditor's live preview (not in your file) */
(function () {
  var seen = null;
  function check() {
    fetch("%s", {cache: "no-store"}).then(function (r) { return r.text(); }).then(function (v) {
      if (seen !== null && v !== seen) { location.reload(); return; }
      seen = v; setTimeout(check, 700);
    }).catch(function () { setTimeout(check, 2000); });
  }
  check();
})();
</script>
""" % RELOAD_PATH.encode()


class _Handler(http.server.SimpleHTTPRequestHandler):
    server_version = "PyEditorPreview"

    def log_message(self, *args):       # keep PyEditor's terminal quiet
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        super().end_headers()

    def do_GET(self):
        path = urllib.parse.urlparse(self.path).path
        if path == RELOAD_PATH:
            body = str(self.server.version).encode()
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        fs_path = self.translate_path(self.path)
        if os.path.isdir(fs_path):
            index = os.path.join(fs_path, "index.html")
            if os.path.isfile(index) and path.endswith("/"):
                fs_path = index
        if fs_path.lower().endswith((".html", ".htm")) and os.path.isfile(fs_path):
            try:
                with open(fs_path, "rb") as f:
                    data = f.read()
            except OSError:
                self.send_error(404)
                return
            low = data.lower()
            at = low.rfind(b"</body>")
            data = (data[:at] + RELOAD_SCRIPT + data[at:]) if at != -1 else data + RELOAD_SCRIPT
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        super().do_GET()


class LivePreview:
    def __init__(self):
        self.server = None
        self.root = None

    def url_for(self, page, root):
        """Start (or reuse) the server for `root` and return the address of `page`."""
        root = os.path.realpath(root)
        if self.server and self.root != root:
            self.stop()
        if not self.server:
            handler = lambda *a, **k: _Handler(*a, directory=root, **k)  # noqa: E731
            self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
            self.server.daemon_threads = True
            self.server.version = 0
            self.root = root
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
        rel = os.path.relpath(os.path.realpath(page), root)
        port = self.server.server_address[1]
        return f"http://127.0.0.1:{port}/" + urllib.parse.quote(rel.replace(os.sep, "/"))

    def file_saved(self, path):
        """Call after any save: pages showing files from the served folder reload."""
        if not (self.server and path):
            return False
        path = os.path.realpath(path)
        if path == self.root or path.startswith(self.root + os.sep):
            self.server.version += 1
            return True
        return False

    def stop(self):
        if self.server:
            self.server.shutdown()
            self.server.server_close()
            self.server = None
            self.root = None

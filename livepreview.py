"""Live preview for web pages.

Run (F5) on an HTML, CSS or JS file opens the page through this tiny web server instead of
as a plain file. A Markdown file asked for with "?preview" comes back as a formatted page
(see mdpreview.py). The server adds a few lines of JavaScript to every HTML page it sends:
they ask PyEditor about once a second "has anything been saved?" and reload the page when
it has. So: change your CSS, press Ctrl+S, and the browser updates by itself.

It also adds one line at the top of the page that sends the page's errors and console
messages (console.log, console.error ...) back to PyEditor, so they show in the Output
panel, and an error's line is marked in your file and shown in the DEBUGGER tab. That line
goes on the same line as <head>, so the line numbers of your page don't change.

Safety:
- it only listens on this computer (127.0.0.1, not the network), on a random port, and
  stops when PyEditor closes
- it only answers requests addressed to 127.0.0.1 or localhost, so a web page can't reach
  it by pointing its own name at your computer ("DNS rebinding")
- it serves only the website's own folder: never hidden files or folders (.git, .env,
  .ssh, ...), never files made for secrets (keys, credentials), never anything a link
  points to outside the folder, and it doesn't list folders
- it won't serve your whole home folder or the top of the disk
- error reports are only taken with a secret code made fresh each time PyEditor starts the
  server (other web sites can't send fake ones), are size-limited and rate-limited, and are
  shown as plain text
"""
import http.server
import json
import os
import re
import secrets
import threading
import time
import urllib.parse

import secretguard

RELOAD_PATH = "/__pyeditor_reload"
REPORT_PATH = "/__pyeditor_report"
MAX_REPORT = 16_000             # bytes in one report
MAX_REPORTS_PER_SECOND = 20

# One line (no new lines, so your page's line numbers stay the same). %(path)s and
# %(token)s are filled in by the server.
REPORT_SCRIPT = (
    '<script>/* added by PyEditor (not in your file): sends errors and console messages '
    'to PyEditor */(function(){var n=0,P="%(path)s",T="%(token)s";'
    'function send(d){if(++n>300)return;d.page=location.href;try{fetch(P,{method:"POST",'
    'headers:{"Content-Type":"application/json","X-PyEditor":T},body:JSON.stringify(d),'
    'keepalive:true}).catch(function(){})}catch(e){}}'
    'function text(a){return Array.prototype.map.call(a,function(x){try{return typeof x=='
    '"string"?x:x instanceof Error?String(x):JSON.stringify(x)}catch(e){return String(x)}})'
    '.join(" ")}'
    'window.addEventListener("error",function(e){var t=e.target;if(t&&t!==window&&(t.src||'
    't.href)){send({kind:"load",message:"Could not load "+(t.src||t.href),tag:t.tagName});'
    'return}var x=e.error;send({kind:"error",type:x&&x.name||"Error",message:e.message,'
    'url:e.filename,line:e.lineno,col:e.colno,stack:x&&x.stack?String(x.stack):""})},true);'
    'window.addEventListener("unhandledrejection",function(e){var r=e.reason;send({kind:'
    '"error",type:r&&r.name||"Promise rejected",message:r&&r.message?r.message:String(r),'
    'stack:r&&r.stack?String(r.stack):""})});'
    '["log","info","warn","error"].forEach(function(k){var f=console[k];console[k]='
    'function(){try{send({kind:"console",level:k,message:text(arguments),stack:k=="error"?'
    'String(new Error().stack):""})}catch(e){}return f.apply(console,arguments)}})})();'
    '</script>')
_HEAD = re.compile(rb"<head\b[^>]*>", re.IGNORECASE)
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
# the same script without its <script> tags, for Markdown pages (which carry a nonce)
RELOAD_JS = RELOAD_SCRIPT.decode().split(">", 1)[1].rsplit("</script>", 1)[0]


class _Handler(http.server.SimpleHTTPRequestHandler):
    server_version = "PyEditorPreview"

    def log_message(self, *args):       # keep PyEditor's terminal quiet
        pass

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        super().end_headers()

    def _host_ok(self):
        """Only requests addressed to this computer by its own name or address."""
        host = (self.headers.get("Host") or "").strip().lower()
        port = self.server.server_address[1]
        return host in (f"127.0.0.1:{port}", f"localhost:{port}")

    def _allowed(self, url_path, fs_path):
        """False for anything that isn't a plain, visible file of the website."""
        parts = [p for p in urllib.parse.unquote(url_path).split("/") if p]
        if any(p.startswith(".") for p in parts):          # .git, .env, .ssh, ...
            return False
        root = os.path.realpath(self.directory)
        real = os.path.realpath(fs_path)
        if real != root and not real.startswith(root + os.sep):   # a link out of the folder
            return False
        rel_parts = os.path.relpath(real, root).split(os.sep)
        if any(p.startswith(".") for p in rel_parts if p != "."):
            return False
        return not secretguard.is_secret_file(os.path.relpath(real, root))

    def send_head(self):
        # every file goes through the checks, including the ones the base class serves
        path = urllib.parse.urlparse(self.path).path
        if not self._allowed(path, self.translate_path(self.path)):
            self.send_error(404)
            return None
        return super().send_head()

    def list_directory(self, path):     # no folder listings
        self.send_error(404)
        return None

    def do_HEAD(self):
        if not self._host_ok():
            self.send_error(403)
            return
        super().do_HEAD()

    def do_GET(self):
        if not self._host_ok():
            self.send_error(403)
            return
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
        if not self._allowed(path, fs_path):
            self.send_error(404)
            return
        query = urllib.parse.urlparse(self.path).query
        if (fs_path.lower().endswith((".md", ".markdown")) and query == "preview"
                and os.path.isfile(fs_path)):
            self._send_markdown(fs_path)
            return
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
            report = (REPORT_SCRIPT % {"path": REPORT_PATH,
                                       "token": self.server.token}).encode()
            head = _HEAD.search(data[:20000])
            if head:                     # first thing in <head>, on the same line
                data = data[:head.end()] + report + data[head.end():]
            else:
                data = report + data
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        super().do_GET()


    def do_POST(self):
        """Error reports and console messages from the page (see REPORT_SCRIPT)."""
        if not self._host_ok() or urllib.parse.urlparse(self.path).path != REPORT_PATH:
            self.send_error(403)
            return
        port = self.server.server_address[1]
        origin = self.headers.get("Origin")
        if origin and origin not in (f"http://127.0.0.1:{port}", f"http://localhost:{port}"):
            self.send_error(403)
            return
        if not secrets.compare_digest(self.headers.get("X-PyEditor", ""), self.server.token):
            self.send_error(403)
            return
        try:
            size = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            size = -1
        if not 0 < size <= MAX_REPORT:
            self.send_error(413)
            return
        body = self.rfile.read(size)
        self.send_response(204)
        self.end_headers()
        now = time.monotonic()
        with self.server.report_lock:
            recent = [t for t in self.server.report_times if now - t < 1.0]
            if len(recent) >= MAX_REPORTS_PER_SECOND:
                self.server.report_times = recent
                return
            recent.append(now)
            self.server.report_times = recent
        try:
            msg = json.loads(body.decode("utf-8", "replace"))
        except ValueError:
            return
        if isinstance(msg, dict) and self.server.on_report:
            self.server.on_report(msg)

    def _send_markdown(self, fs_path):
        """A Markdown file as a formatted page. Raw HTML in it is shown as text, and the
        Content-Security-Policy lets only PyEditor's reload script run."""
        import mdpreview
        try:
            with open(fs_path, encoding="utf-8", errors="replace") as f:
                src = f.read()
        except OSError:
            self.send_error(404)
            return
        nonce = secrets.token_urlsafe(16)
        data = mdpreview.to_html_page(src, os.path.basename(fs_path), nonce,
                                      RELOAD_JS).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.send_header("Content-Security-Policy", mdpreview.csp_header(nonce))
        self.send_header("Content-Length", str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class LivePreview:
    def __init__(self, on_report=None):
        self.server = None
        self.root = None
        self.on_report = on_report      # called (on a server thread) with each report

    def url_for(self, page, root):
        """Start (or reuse) the server for `root` and return the address of `page`."""
        root = os.path.realpath(root)
        if root in (os.path.realpath(os.path.expanduser("~")), os.path.abspath(os.sep)):
            # never serve the whole home folder or disk: just the page's own folder
            root = os.path.dirname(os.path.realpath(page))
            if root in (os.path.realpath(os.path.expanduser("~")), os.path.abspath(os.sep)):
                raise PermissionError("For safety, the live preview won't serve your whole "
                                      "home folder. Put the page in its own folder.")
        if self.server and self.root != root:
            self.stop()
        if not self.server:
            handler = lambda *a, **k: _Handler(*a, directory=root, **k)  # noqa: E731
            self.server = http.server.ThreadingHTTPServer(("127.0.0.1", 0), handler)
            self.server.daemon_threads = True
            self.server.version = 0
            self.server.token = secrets.token_urlsafe(24)
            self.server.on_report = self.on_report
            self.server.report_times = []
            self.server.report_lock = threading.Lock()
            self.root = root
            threading.Thread(target=self.server.serve_forever, daemon=True).start()
        rel = os.path.relpath(os.path.realpath(page), root)
        port = self.server.server_address[1]
        return f"http://127.0.0.1:{port}/" + urllib.parse.quote(rel.replace(os.sep, "/"))

    def file_for(self, url):
        """The file in the served folder that a page address points to, or None."""
        if not (self.server and isinstance(url, str)) or len(url) > 2000:
            return None
        port = self.server.server_address[1]
        u = urllib.parse.urlparse(url)
        if u.scheme != "http" or u.hostname not in ("127.0.0.1", "localhost") or u.port != port:
            return None
        rel = urllib.parse.unquote(u.path).lstrip("/")
        if "\x00" in rel:
            return None
        path = os.path.realpath(os.path.join(self.root, rel))
        if path != self.root and not path.startswith(self.root + os.sep):
            return None
        if os.path.isdir(path):
            path = os.path.join(path, "index.html")
        return path if os.path.isfile(path) else None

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

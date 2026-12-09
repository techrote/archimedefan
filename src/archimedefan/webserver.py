"""Loopback-only research interface with bounded requests and computation."""
from __future__ import annotations
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files
import logging
import mimetypes
import threading
from urllib.parse import urlsplit
import webbrowser
from .io import dumps, loads

LOG = logging.getLogger(__name__)
MAX_BODY_BYTES = 2 * 1024 * 1024


class LaboratoryServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True

    def __init__(self, address, handler=None):
        super().__init__(address, handler or LaboratoryHandler)
        self.compute_lock = threading.Lock()


class LaboratoryHandler(BaseHTTPRequestHandler):
    server_version = "ArchimedefanLab/0.1"

    def log_message(self, format, *args):
        LOG.info("%s %s", self.address_string(), format % args)

    def _send(self, content, status=200, content_type="application/json; charset=utf-8", filename=None):
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(content)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self'; img-src 'self' data: blob:; connect-src 'self'; object-src 'none'; base-uri 'none'; frame-ancestors 'none'")
        if filename:
            self.send_header("Content-Disposition", 'attachment; filename="' + filename + '"')
        self.end_headers()
        try:
            self.wfile.write(content)
        except (BrokenPipeError, ConnectionResetError):
            pass

    def _json(self, value, status=200):
        self._send(dumps(value, indent=None).encode("utf-8"), status)

    def _local_request(self):
        allowed = {"127.0.0.1", "localhost", "::1"}
        try:
            if urlsplit("http://" + self.headers.get("Host", "")).hostname not in allowed:
                self._json({"error": "Local requests only"}, 403)
                return False
            origin = self.headers.get("Origin")
            if origin:
                parsed = urlsplit(origin)
                if (parsed.scheme != "http" or parsed.hostname not in allowed or
                        (parsed.port or 80) != self.server.server_port):
                    self._json({"error": "Cross-origin requests are not accepted"}, 403)
                    return False
        except ValueError:
            self._json({"error": "Invalid request origin"}, 400)
            return False
        return True

    def do_GET(self):
        if not self._local_request():
            return
        path = urlsplit(self.path).path
        if path == "/api/health":
            self._json({"service": "archimedefan", "status": "ready", "physical_qualification": False})
            return
        if path == "/api/bootstrap":
            try:
                from .laboratory import bootstrap
                self._json(bootstrap())
            except Exception:
                LOG.exception("Bootstrap failed")
                self._json({"error": "Could not load models; see the local server log"}, 500)
            return
        path = "/index.html" if path == "/" else path
        if path not in {"/index.html", "/style.css", "/app.js", "/viewer.js", "/plots.js"}:
            self._json({"error": "Not found"}, 404)
            return
        try:
            content = files("archimedefan").joinpath("web", path[1:]).read_bytes()
        except OSError:
            self._json({"error": "Missing web resource"}, 404)
            return
        mime = "text/javascript" if path.endswith(".js") else mimetypes.guess_type(path)[0] or "text/plain"
        self._send(content, content_type=mime + "; charset=utf-8")

    def do_POST(self):
        if not self._local_request():
            return
        if self.headers.get("Content-Type", "").split(";")[0].strip().lower() != "application/json":
            self._json({"error": "Use application/json"}, 415)
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
            if not 0 < length <= MAX_BODY_BYTES:
                raise ValueError("JSON request must be between 1 byte and 2 MiB")
            self.connection.settimeout(20)
            body = loads(self.rfile.read(length))
            if not isinstance(body, dict):
                raise ValueError("Request must be a JSON object")
        except (ValueError, OSError) as exc:
            self._json({"error": str(exc)}, 400)
            return
        path = urlsplit(self.path).path
        if path not in {"/api/geometry", "/api/aerodynamics", "/api/gap", "/api/structure", "/api/measurements", "/api/export", "/api/sensitivity", "/api/matched_power", "/api/planning", "/api/matched_duty", "/api/solver_evidence", "/api/tip_coupling"}:
            self._json({"error": "Not found"}, 404)
            return
        if not self.server.compute_lock.acquire(timeout=1):
            self._json({"error": "Another calculation is finishing; please try again"}, 429)
            return
        try:
            from .laboratory import dispatch, export_download
            if path == "/api/export":
                content, mime, filename = export_download(body)
                self._send(content, content_type=mime, filename=filename)
            else:
                self._json(dispatch(path.rsplit("/", 1)[1], body))
        except (ValueError, TypeError, KeyError, OverflowError) as exc:
            self._json({"error": str(exc)}, 400)
        except Exception:
            LOG.exception("Calculation failed: %s", path)
            self._json({"error": "Calculation failed; see the local server log"}, 500)
        finally:
            self.server.compute_lock.release()


def serve(host="127.0.0.1", port=8765, *, open_browser=False):
    if host not in ("127.0.0.1", "localhost"):
        raise ValueError("The research server binds to loopback only")
    server = LaboratoryServer((host, port))
    url = "http://127.0.0.1:" + str(server.server_port)
    print("Archimedefan research laboratory: " + url, flush=True)
    print("Ctrl+C stops the service. Numerical scenarios are not rotor qualification.", flush=True)
    if open_browser:
        timer = threading.Timer(0.4, lambda: webbrowser.open(url))
        timer.daemon = True
        timer.start()
    try:
        server.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

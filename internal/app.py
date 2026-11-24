from http.server import HTTPServer, BaseHTTPRequestHandler
import json

SECRET = "UNIALONE{ssrf_fl0tte_idor_c4e8}"


class Handler(BaseHTTPRequestHandler):
    def _json(self, code, payload):
        b = json.dumps(payload).encode()
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(b)))
        self.end_headers()
        self.wfile.write(b)

    def do_GET(self):
        if self.path == '/health':
            self._json(200, {
                "service": "fleet-metadata",
                "status": "ok",
                "secret": SECRET,
                "note": "endpoint interne - reseau flotte uniquement",
            })
        else:
            self._json(404, {"error": "not found"})

    def log_message(self, fmt, *args):
        pass


HTTPServer(('0.0.0.0', 5000), Handler).serve_forever()

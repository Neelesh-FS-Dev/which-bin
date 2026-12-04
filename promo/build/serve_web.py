#!/usr/bin/env python3
"""Serve the exported web build on 127.0.0.1 with SPA fallback (unknown paths return index.html). Local only."""
import http.server, os, sys
ROOT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else "web")
PORT = int(sys.argv[2]) if len(sys.argv) > 2 else 8081

class H(http.server.SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=ROOT, **k)
    def send_head(self):
        path = self.translate_path(self.path)
        if not os.path.exists(path):
            self.path = "/index.html"
        return super().send_head()
    def log_message(self, *a):
        pass

http.server.ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()

"""Development only: the interface at http://localhost:8768/?dev, on a COPY of the game's paks (--game DIR --home DIR, required).
POST /api/dev [path] sets what the next file window returns."""
import json
import os
import sys
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, 'core'))
sys.path.append(os.path.join(HERE, '..', 'chareditor', 'core'))
import api  # noqa: E402

GAME = sys.argv[sys.argv.index('--game') + 1]
assert not os.path.exists(os.path.join(GAME, 'Wartales.exe')), 'use a copy, not the game'
A = api.Api(GAME, sys.argv[sys.argv.index('--home') + 1])
NEXT = []
A._dialog = lambda *a, **k: NEXT.pop() if NEXT else None
A.show = lambda *a: {'ok': True}
api.game_running = lambda: False


class H(SimpleHTTPRequestHandler):
    def __init__(self, *a, **k):
        super().__init__(*a, directory=os.path.join(HERE, 'ui'), **k)

    def log_message(self, *a):
        pass

    def end_headers(self):
        self.send_header('Cache-Control', 'no-store')
        super().end_headers()

    def do_POST(self):
        name = self.path.split('/api/', 1)[1]
        args = json.loads(self.rfile.read(int(self.headers['Content-Length'])) or b'[]')
        r = NEXT.append(args[0]) or {'ok': True} if name == 'dev' else getattr(A, name)(*args)
        data = json.dumps(r).encode()
        self.send_response(200)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


if __name__ == '__main__':
    ThreadingHTTPServer(('127.0.0.1', 8768), H).serve_forever()

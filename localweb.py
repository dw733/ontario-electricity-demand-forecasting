"""Small local JSON/CSV server. Run on loopback for portfolio demonstrations."""
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import mimetypes
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit


class ApiError(Exception):
    def __init__(self, message, status=400):
        super().__init__(message)
        self.status = status


@dataclass
class Response:
    body: bytes
    mime: str = 'application/json; charset=utf-8'
    status: int = 200
    headers: dict = field(default_factory=dict)

    @classmethod
    def json(cls, value, status=200):
        return cls(json.dumps(value, allow_nan=False).encode(), status=status)


def run(application, static_dir, port):
    static_dir = Path(static_dir).resolve()

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            self.handle_request('GET')

        def do_POST(self):
            self.handle_request('POST')

        def handle_request(self, method):
            try:
                parsed = urlsplit(self.path)
                path = unquote(parsed.path)
                if not path.startswith('/api/'):
                    if method != 'GET':
                        raise ApiError('Method not allowed.', 405)
                    target = (static_dir / (path.lstrip('/') or 'index.html')).resolve()
                    if not target.is_relative_to(static_dir) or not target.is_file():
                        raise ApiError('File not found.', 404)
                    response = Response(target.read_bytes(), mimetypes.guess_type(target.name)[0] or 'application/octet-stream')
                else:
                    payload = None
                    if method == 'POST':
                        if self.headers.get_content_type() != 'application/json':
                            raise ApiError('Use Content-Type: application/json.', 415)
                        origin = self.headers.get('Origin')
                        if origin and origin != 'http://' + self.headers.get('Host', ''):
                            raise ApiError('Cross-origin writes are not accepted.', 403)
                        size = int(self.headers.get('Content-Length', '0'))
                        if size < 0 or size > 2_000_000:
                            raise ApiError('The request exceeds the 2 MB limit.', 413)
                        def invalid_constant(value):
                            raise ValueError('Non-finite JSON constants are not accepted.')
                        payload = json.loads(self.rfile.read(size).decode('utf-8'), parse_constant=invalid_constant)
                        if not isinstance(payload, dict):
                            raise ApiError('Expected a JSON object.')
                    response = application(method, path, parse_qs(parsed.query), payload)
                    if not isinstance(response, Response):
                        response = Response.json(response)
                self.send_response(response.status)
                self.send_header('Content-Type', response.mime)
                self.send_header('Content-Length', str(len(response.body)))
                self.send_header('Cache-Control', 'no-store')
                self.send_header('X-Content-Type-Options', 'nosniff')
                for name, value in response.headers.items():
                    self.send_header(name, value)
                self.end_headers()
                self.wfile.write(response.body)
            except (ApiError, ValueError, UnicodeError) as exc:
                response = Response.json({'error': str(exc)}, getattr(exc, 'status', 400))
                self.send_response(response.status)
                self.send_header('Content-Type', response.mime)
                self.send_header('Content-Length', str(len(response.body)))
                self.end_headers()
                self.wfile.write(response.body)
            except Exception:
                import traceback
                traceback.print_exc()
                response = Response.json({'error': 'The request failed. See the local server terminal.'}, 500)
                self.send_response(500)
                self.send_header('Content-Type', response.mime)
                self.send_header('Content-Length', str(len(response.body)))
                self.end_headers()
                self.wfile.write(response.body)

        def log_message(self, format, *args):
            pass

    server = ThreadingHTTPServer(('127.0.0.1', port), Handler)
    print(f'Open http://127.0.0.1:{port}', flush=True)
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()

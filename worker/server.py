"""Authenticated web service, processes one bounded job per actual scheduler call."""
import hmac
import json
import logging
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from .runner import process_one

LOCK = threading.Lock()
log = logging.getLogger('studio')


def run_job():
    try:
        process_one()
    except Exception as exc:
        log.error('Cloud tick failed (%s)',type(exc).__name__)
    finally:
        LOCK.release()


class Handler(BaseHTTPRequestHandler):
    server_version='Studio/3'
    def log_message(self, *_):
        pass  # Do not log URLs, headers or payloads.

    def reply(self,status,payload):
        data=json.dumps(payload).encode()
        self.send_response(status)
        self.send_header('Content-Type','application/json')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.end_headers()
        self.wfile.write(data)

    def do_GET(self):
        self.reply(200,{'status':'ok','version':'3.0.0'}) if self.path=='/healthz' else self.reply(404,{'error':'not_found'})

    def do_POST(self):
        secret=os.environ.get('WORKER_SECRET','')
        received=self.headers.get('Authorization','').encode()
        if len(secret)<32 or not hmac.compare_digest(received,f'Bearer {secret}'.encode()):
            return self.reply(401,{'error':'unauthorized'})
        if self.path!='/tick':
            return self.reply(404,{'error':'not_found'})
        try:
            length=int(self.headers.get('Content-Length','0'))
        except ValueError:
            return self.reply(400,{'error':'invalid_body'})
        if length<0 or length>4096:
            return self.reply(413,{'error':'body_too_large'})
        self.connection.settimeout(5)
        try:
            self.rfile.read(length)
        except (TimeoutError,OSError):
            return self.reply(408,{'error':'request_timeout'})
        if not LOCK.acquire(blocking=False):
            return self.reply(202,{'status':'busy'})
        threading.Thread(target=run_job,daemon=True).start()
        return self.reply(202,{'status':'accepted'})


def main():
    required=['SUPABASE_URL','SUPABASE_SERVICE_ROLE_KEY','GEMINI_API_KEY','WORKER_SECRET']
    if any(not os.environ.get(key) for key in required):
        raise SystemExit('Thiếu biến môi trường bắt buộc. Xem worker/.env.example.')
    if len(os.environ['WORKER_SECRET'])<32:
        raise SystemExit('WORKER_SECRET phải có ít nhất 32 ký tự.')
    if os.environ.get('FREE_TIER_CONFIRMED')!='true':
        raise SystemExit('Xác nhận Gemini Free và billing tắt trước khi khởi động worker.')
    logging.basicConfig(level=logging.INFO,format='%(asctime)s %(levelname)s %(message)s')
    server=ThreadingHTTPServer(('0.0.0.0',int(os.environ.get('PORT','10000'))),Handler)
    server.serve_forever()

if __name__=='__main__':
    main()

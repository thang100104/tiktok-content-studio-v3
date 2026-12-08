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
    server_version='Studio/4'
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
        if self.path=='/healthz':
            return self.reply(200,{'status':'ok','version':'4.0.0','mode':'preview' if os.environ.get('PREVIEW_ONLY')=='true' else 'queue'})
        if os.environ.get('PREVIEW_ONLY')=='true' and self.path in ('/preview/status','/preview/video'):
            if not self.authorized(): return self.reply(401,{'error':'unauthorized'})
            from . import preview
            if self.path=='/preview/status': return self.reply(200,preview.STATE.copy())
            path=preview.video_path()
            if path is None: return self.reply(409,{'error':'not_ready'})
            self.send_response(200);self.send_header('Content-Type','video/mp4')
            self.send_header('Content-Length',str(path.stat().st_size));self.send_header('Cache-Control','no-store');self.end_headers()
            with path.open('rb') as source:
                while chunk:=source.read(65536): self.wfile.write(chunk)
            return
        return self.reply(404,{'error':'not_found'})

    def authorized(self):
        secret=os.environ.get('WORKER_SECRET','')
        return len(secret)>=32 and hmac.compare_digest(self.headers.get('Authorization','').encode(),f'Bearer {secret}'.encode())

    def do_POST(self):
        if not self.authorized():
            return self.reply(401,{'error':'unauthorized'})
        if os.environ.get('PREVIEW_ONLY')=='true' and self.path=='/preview':
            from . import preview
            try:
                length=int(self.headers.get('Content-Length','0'))
                if length<0 or length>64000:return self.reply(413,{'error':'body_too_large'})
                self.connection.settimeout(5)
                payload=json.loads(self.rfile.read(length) or b'{}')
                if not isinstance(payload,dict) or set(payload)-{'script'}:
                    return self.reply(400,{'error':'invalid_preview_body'})
                accepted=preview.start(payload.get('script'))
            except (ValueError,TypeError,TimeoutError,OSError):
                return self.reply(400,{'error':'invalid_preview_body'})
            except preview.ServiceError:
                return self.reply(400,{'error':'invalid_checkpoint'})
            return self.reply(202 if accepted else 409,{'status':'accepted' if accepted else 'already_started'})
        if self.path!='/tick':
            return self.reply(404,{'error':'not_found'})
        if os.environ.get('PREVIEW_ONLY')=='true':
            return self.reply(409,{'error':'preview_does_not_claim_production_jobs'})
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

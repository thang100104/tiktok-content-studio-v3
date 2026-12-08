import json
from io import BytesIO
import os
from pathlib import Path
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from http.server import ThreadingHTTPServer
from unittest.mock import patch
from urllib.error import HTTPError

from worker.api import ServiceError, generate_script, validate_script, request
from worker.runner import process_one
from worker.server import Handler

SCRIPT={'title':'Một ngày sáng tạo','caption':'Bắt đầu từ một điều nhỏ. #songtichcuc', 'scenes':[
 {'headline':'Bắt đầu từ điều nhỏ','text':'Dành một chút thời gian cho điều bạn yêu thích.','narration':'Dành thời gian cho điều bạn yêu thích.'},
 {'headline':'Giữ một nhịp đều đặn','text':'Mỗi ngày một bước. Bạn đang tiến xa hơn.','narration':'Mỗi ngày một bước nhỏ.'},
 {'headline':'Lưu lại ý tưởng của bạn','text':'Viết xuống hôm nay. Bắt đầu vào ngày mai.','narration':'Hãy viết lại ý tưởng của bạn.'}
]}

class FakeDB:
    def __init__(self, complete=True, progress=True):
        self.complete=complete;self.progress=progress;self.calls=[];self.removed=[]
    def rpc(self,name,**payload):
        self.calls.append((name,payload))
        if name=='claim_job':
            return {'id':'job','workspace_id':'workspace','lease_token':'token','script':SCRIPT,'duration':15,'voice':False}
        if name=='worker_progress':return self.progress
        if name=='complete_job':return self.complete
        if name=='completion_receipt':return False
    def upload(self,path,data):self.calls.append(('upload',{'path':path,'bytes':len(data)}))
    def remove(self,path):self.removed.append(path)

class WorkerTests(unittest.TestCase):
    def test_upstream_diagnostics_identify_service_without_echoing_private_response(self):
        for message in ['User location is not supported. PRIVATE_TEST_SECRET',
                        'Private request content PRIVATE_TEST_SECRET']:
            body=json.dumps({'error':{'status':'INVALID_ARGUMENT','message':message}}).encode()
            failure=HTTPError('https://generativelanguage.googleapis.com/v1beta/models/test',400,'Bad request',{},BytesIO(body))
            with patch('worker.api.urlopen',side_effect=failure):
                with self.assertRaises(ServiceError) as result:
                    request(failure.url,key='PRIVATE_TEST_SECRET',payload={})
            self.assertIn('Gemini',str(result.exception))
            self.assertIn('INVALID_ARGUMENT',str(result.exception))
            self.assertNotIn('PRIVATE_TEST_SECRET',str(result.exception))
            self.assertNotIn('Private request content',str(result.exception))
            self.assertFalse(result.exception.retryable)

    def test_rejects_malformed_gemini_script(self):
        self.assertEqual(validate_script(SCRIPT),SCRIPT)
        for bad in [None,{},dict(SCRIPT,scenes=[]),dict(SCRIPT,title='x'*101)]:
            with self.assertRaises(ServiceError):validate_script(bad)

    def test_billing_guard_blocks_before_any_api_call(self):
        with patch.dict(os.environ,{'FREE_TIER_CONFIRMED':'false'}), patch('worker.api.request') as request:
            with self.assertRaises(ServiceError):generate_script({})
            request.assert_not_called()

    def test_new_supabase_secret_is_not_used_as_a_bearer_jwt(self):
        from unittest.mock import MagicMock
        response=MagicMock();response.__enter__.return_value.read.return_value=b'{}'
        with patch('worker.api.urlopen',return_value=response) as fetch:
            request('https://example.supabase.co/rest/v1/rpc/claim_job',key='sb_secret_TEST_ONLY',payload={})
            headers=dict(fetch.call_args.args[0].header_items())
            self.assertEqual(headers['Apikey'],'sb_secret_TEST_ONLY')
            self.assertNotIn('Authorization',headers)

    def test_lost_commit_response_keeps_the_committed_video(self):
        class LostResponseDB(FakeDB):
            def rpc(self,name,**payload):
                if name=='complete_job':raise ServiceError('Network timeout')
                if name=='completion_receipt':return True
                return super().rpc(name,**payload)
        db=LostResponseDB()
        with patch('worker.runner.legacy_render_video',side_effect=self.fake_render):process_one(db)
        self.assertEqual(db.removed,[])
        self.assertNotIn('fail_job',[n for n,_ in db.calls])

    def fake_render(self,*args):
        output=Path(args[3])/'video.mp4';output.write_bytes(b'encoded-test-fixture');return output

    def test_completed_job_uploads_and_commits_once(self):
        db=FakeDB()
        with patch('worker.runner.legacy_render_video',side_effect=self.fake_render):self.assertTrue(process_one(db))
        self.assertEqual([n for n,_ in db.calls].count('complete_job'),1)
        self.assertNotIn('fail_job',[n for n,_ in db.calls]);self.assertEqual(db.removed,[])

    def test_cancelled_upload_is_cleaned_and_not_completed(self):
        db=FakeDB(complete=False)
        with patch('worker.runner.legacy_render_video',side_effect=self.fake_render):process_one(db)
        self.assertEqual(db.removed,['workspace/job/token.mp4'])
        self.assertIn('fail_job',[n for n,_ in db.calls])

    def test_cancelled_lease_never_starts_ffmpeg(self):
        db=FakeDB(progress=False)
        with patch('worker.runner.legacy_render_video') as render:process_one(db);render.assert_not_called()

    def test_arbitrary_exception_never_leaks_secret(self):
        db=FakeDB()
        with patch('worker.runner.legacy_render_video',side_effect=ValueError('secret-key-do-not-leak')):process_one(db)
        self.assertNotIn('secret-key-do-not-leak',json.dumps(db.calls))

    def test_tick_requires_secret_and_public_health_has_no_credentials(self):
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with patch.dict(os.environ,{'WORKER_SECRET':'a'*32}):
                client=HTTPConnection('127.0.0.1',server.server_port)
                client.request('GET','/healthz');response=client.getresponse()
                self.assertEqual(response.status,200);self.assertNotIn('a'*32,response.read().decode())
                client.request('POST','/tick',body='{}');response=client.getresponse()
                self.assertEqual(response.status,401);response.read()
                with patch('worker.server.process_one') as process:
                    client.request('POST','/tick',body='{}',headers={'Authorization':'Bearer '+'a'*32})
                    response=client.getresponse();self.assertEqual(response.status,202);response.read()
                    # Thread must be allowed to finish before patch exits.
                    from worker.server import LOCK
                    self.assertTrue(LOCK.acquire(timeout=3));LOCK.release()
                    process.assert_called_once()
                client.close()
        finally:server.shutdown();server.server_close()

if __name__=='__main__':unittest.main()

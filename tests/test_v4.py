import json
import os
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch
from worker.api import ServiceError, generate_script, gemini_request
from worker.media import commons, Asset, MediaLibrary
from worker.network import check_url, Redirects
from worker.options import options, TEMPLATES
from worker.renderer import choose_size, probe_video, child_environment
from worker.runner import process_one
from worker.subtitles import documents, phrases
from tests.test_worker import SCRIPT, FakeDB


class ProTests(unittest.TestCase):
    def test_preview_checkpoint_requires_review_and_exact_curated_evidence(self):
        from worker.preview import validate_checkpoint
        from worker.research import SOLAR
        import copy
        value=copy.deepcopy(SCRIPT)
        for verification in (None,'not a review',{'method':'unverified'},{'method':'manual_evidence_check','human_review_required':False}):
            value.update(references=SOLAR,verification=verification)
            with self.assertRaises(ServiceError):validate_checkpoint(value)
        value['verification']={'method':'manual_evidence_check','human_review_required':True}
        self.assertIs(validate_checkpoint(value),value)
        value['references']=[]
        with self.assertRaises(ServiceError):validate_checkpoint(value)

    def test_short_narration_is_revised_once_before_evidence_audit(self):
        def script(count):
            return {'title':'Một thí nghiệm về Mặt Trời','caption':'Khoa học', 'scenes':[
                {'headline':'Cảnh','text':'Nội dung','narration':' '.join(['từ']*n),'source_ids':['S1']}
                for n in (4,count,count)]}
        responses=[script(5),script(25),{'supported':True}]
        with patch.dict(os.environ,{'FREE_TIER_CONFIRMED':'true','GEMINI_API_KEY':'test'}),patch('worker.api.gemini_request') as req:
            req.side_effect=[{'candidates':[{'content':{'parts':[{'text':json.dumps(s)}]}}]} for s in responses]
            result=generate_script({'topic':'Mặt Trời','style':'Khoa học','duration':15})
            self.assertEqual(sum(len(s['narration'].split()) for s in result['scenes']),54)
            self.assertEqual(req.call_count,3)
        valid=script(25);valid['scenes'][0]['narration']=' '.join(['từ']*9)
        with patch.dict(os.environ,{'FREE_TIER_CONFIRMED':'true','GEMINI_API_KEY':'test'}),patch('worker.api.gemini_request') as req:
            req.side_effect=[{'candidates':[{'content':{'parts':[{'text':json.dumps(s)}]}}]} for s in (valid,{'supported':True})]
            generate_script({'topic':'Mặt Trời','style':'Khoa học','duration':15})
            self.assertEqual(req.call_count,2)
        with patch.dict(os.environ,{'FREE_TIER_CONFIRMED':'true','GEMINI_API_KEY':'test'}),patch('worker.api.gemini_request',return_value={'candidates':[{'content':{'parts':[{'text':json.dumps(script(5))}]}}]}) as req:
            with self.assertRaises(ServiceError):generate_script({'topic':'Mặt Trời','style':'Khoa học','duration':15})
            self.assertEqual(req.call_count,2)

    def test_transient_gemini_failure_retries_but_quota_and_invalid_key_stop(self):
        with patch('worker.api.request',side_effect=[ServiceError('HTTP 503'),{'ok':True}]) as req,patch('worker.api.time.sleep') as sleep:
            self.assertEqual(gemini_request('https://generativelanguage.googleapis.com/test',key='test'),{'ok':True})
            self.assertEqual(req.call_count,2);sleep.assert_called_once_with(2)
        for failure in (ServiceError('quota',quota=True),ServiceError('invalid key',False)):
            with patch('worker.api.request',side_effect=failure) as req,patch('worker.api.time.sleep') as sleep:
                with self.assertRaises(ServiceError):gemini_request('https://generativelanguage.googleapis.com/test',key='test')
                self.assertEqual(req.call_count,1);sleep.assert_not_called()
        with patch('worker.api.request',side_effect=ServiceError('HTTP 503')) as req,patch('worker.api.time.sleep'):
            with self.assertRaises(ServiceError):gemini_request('https://generativelanguage.googleapis.com/test',key='test')
            self.assertEqual(req.call_count,3)

    def test_encoder_and_speech_children_do_not_inherit_service_keys(self):
        with patch.dict(os.environ,{'GEMINI_API_KEY':'PRIVATE','SUPABASE_SERVICE_ROLE_KEY':'PRIVATE','WORKER_SECRET':'PRIVATE','PIPER_MODEL':'/app/model.onnx'}):
            child=child_environment()
            self.assertNotIn('GEMINI_API_KEY',child);self.assertNotIn('WORKER_SECRET',child)
            self.assertEqual(child['PIPER_MODEL'],'/app/model.onnx')

    def test_options_reject_unknown_paid_provider_and_bad_types(self):
        self.assertEqual(len(TEMPLATES),10)
        self.assertEqual(options()['voice_id'],'female')
        for invalid in [{'speed':True},{'speed':1.5},{'music':'false'},{'voice_id':'azure'}, {'api_key':'secret'}, {'reference_urls':['x']*4}]:
            with self.assertRaises(ServiceError): options(invalid)

    def test_512mb_server_uses_720p_even_when_1080_requested(self):
        with patch('worker.renderer.memory_limit_mb',return_value=512):
            self.assertEqual(choose_size('1080')[0],(720,1280))
            self.assertIsNotNone(choose_size('auto')[1])
        with patch('worker.renderer.memory_limit_mb',return_value=1024):
            self.assertEqual(choose_size('auto'),((1080,1920),None))

    def test_source_urls_cannot_access_localhost_credentials_http_or_redirect_to_private_network(self):
        public=[(socket.AF_INET,socket.SOCK_STREAM,6,'',('1.1.1.1',443))]
        with patch('worker.network.socket.getaddrinfo',return_value=public):
            self.assertEqual(check_url('https://images-api.nasa.gov/search'),'https://images-api.nasa.gov/search')
            for url in ['http://images-api.nasa.gov/a','https://localhost/a','https://127.0.0.1/',
                        'https://images-api.nasa.gov:444/a','https://user:secret@images-api.nasa.gov/a','https://images-api.nasa.gov.evil.org/']:
                with self.assertRaises(ServiceError):check_url(url)
        private=[(socket.AF_INET,socket.SOCK_STREAM,6,'',('169.254.169.254',443))]
        with patch('worker.network.socket.getaddrinfo',return_value=private):
            with self.assertRaises(ServiceError):check_url('https://images-api.nasa.gov/')

    def test_commons_rejects_unclear_noncommercial_noderivative_and_sharealike_licenses(self):
        for license_name,allowed in [('Unknown',False),('CC BY-NC 4.0',False),('CC BY-ND 4.0',False),('CC BY-SA 4.0',False),('CC BY 4.0',True),('Public domain',True)]:
            data={'query':{'pages':{'1':{'title':'Earth','imageinfo':[{'mime':'image/jpeg','width':1200,'url':'https://upload.wikimedia.org/earth.jpg','descriptionurl':'https://commons.wikimedia.org/wiki/File:Earth',
                    'extmetadata':{'LicenseShortName':{'value':license_name},'Artist':{'value':'NASA'}}}]}}}}
            with patch('worker.media.get_json',return_value=data):self.assertEqual(bool(commons('Earth')),allowed)

    def test_credit_manifest_never_contains_download_url_key_or_temporary_path(self):
        a=Asset('Pixabay','video','https://cdn.pixabay.com/a?key=PRIVATE','https://pixabay.com/videos/a','Author','Pixabay Content License','https://pixabay.com/service/license-summary/','A',path='/tmp/test')
        self.assertNotIn('PRIVATE',json.dumps(a.credit()))
        self.assertNotIn('/tmp/test',json.dumps(a.credit()))
        self.assertIn('modifications',a.credit())

    def test_earth_search_rejects_offtopic_cosmology_diagrams(self):
        def page(title):return {'title':title,'imageinfo':[{'mime':'image/jpeg','width':1200,'url':'https://upload.wikimedia.org/test.jpg','extmetadata':{'LicenseShortName':{'value':'Public domain'},'Artist':{'value':'NASA'}}}]}
        data={'query':{'pages':{'1':page('File:CMB Timeline300 no WMAP.jpg'),'2':page('File:Blue Marble Earth.jpg'),'3':page('File:Solar Sun.jpg')}}}
        with patch('worker.media.get_json',return_value=data):
            result=commons('Earth planet space')
            self.assertEqual([a.title for a in result],['File:Blue Marble Earth.jpg'])

    def test_subtitle_timing_formats_keywords_and_ass_injection(self):
        cues=[{'start':.1,'end':2.25,'text':'Mặt Trời {\\pos(0,0)} thật kỳ diệu','keywords':['Mặt Trời']}]
        srt,ass=documents(cues)
        self.assertIn('00:00:00,100 --> 00:00:02,250',srt)
        self.assertIn('0:00:00.10,0:00:02.25',ass)
        self.assertNotIn('\\pos',ass)
        self.assertIn('DejaVu Sans',ass);self.assertIn('330',ass)
        self.assertTrue(all(len(p.split())<=10 for p in phrases(' '.join(['từ']*32))))

    def test_factual_script_without_evidence_stops_before_gemini(self):
        with patch.dict(os.environ,{'FREE_TIER_CONFIRMED':'true'}),patch('worker.api.request') as req:
            with self.assertRaises(ServiceError):generate_script({'topic':'Bí ẩn thuốc thần kỳ','style':'Khoa học','duration':30,'options':{'template':'science'}})
            req.assert_not_called()

    def test_v4_commits_metadata_and_never_uses_legacy_renderer(self):
        class DB(FakeDB):
            def rpc(self,name,**payload):
                if name=='claim_job':return {'id':'job','workspace_id':'workspace','lease_token':'token','script':SCRIPT,'duration':15,'voice':False,'pipeline_version':4}
                if name in ('worker_progress_v4','complete_job_v4'):
                    self.calls.append((name,payload));return True
                return super().rpc(name,**payload)
        def render(*args,**kwargs):
            path=Path(args[3]);(path/'render-report.json').write_text('{"fps":30,"duration":15}')
            output=path/'video.mp4';output.write_bytes(b'encoded fixture');return output
        db=DB()
        with patch('worker.runner.render_video',side_effect=render),patch('worker.runner.legacy_render_video') as legacy:
            process_one(db);legacy.assert_not_called()
        complete=[p for n,p in db.calls if n=='complete_job_v4'][0]
        self.assertEqual(complete['metadata']['fps'],30)

    def test_ffprobe_must_validate_before_storage(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'invalid.mp4';path.write_bytes(b'not a movie')
            with self.assertRaises(ServiceError):probe_video(path,30,(720,1280),'/does/not/exist')

    def test_preview_never_claims_production_queue(self):
        from http.server import ThreadingHTTPServer
        from http.client import HTTPConnection
        import threading
        from worker.server import Handler
        server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
        threading.Thread(target=server.serve_forever,daemon=True).start()
        try:
            with patch.dict(os.environ,{'WORKER_SECRET':'b'*32,'PREVIEW_ONLY':'true'}),patch('worker.server.process_one') as claim:
                client=HTTPConnection('127.0.0.1',server.server_port)
                client.request('POST','/tick',body='{}',headers={'Authorization':'Bearer '+'b'*32})
                response=client.getresponse();self.assertEqual(response.status,409);response.read();claim.assert_not_called()
                client.request('GET','/preview/status');response=client.getresponse();self.assertEqual(response.status,401);response.read()
                client.request('GET','/preview/video');response=client.getresponse();self.assertEqual(response.status,401);response.read()
                client.request('POST','/preview',body='{}',headers={'Authorization':'Bearer '+'b'*32,'Content-Length':'64001'})
                response=client.getresponse();self.assertEqual(response.status,413);response.read()
                client.request('POST','/preview',body=json.dumps({'script':SCRIPT}),headers={'Authorization':'Bearer '+'b'*32})
                response=client.getresponse();self.assertEqual(response.status,400);response.read()
                client.close()
        finally:server.shutdown();server.server_close()


if __name__=='__main__':unittest.main()

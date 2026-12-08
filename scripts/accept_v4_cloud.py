"""Opt-in fixed45s acceptance on an isolated PREVIEW_ONLY Render Free service.

V4_PREVIEW_URL and V4_PREVIEW_SECRET stay in environment/process memory.
No production migration or queue mutation. Downloads actual cloud MP4 and fully
decodes it locally; local machine never renders this acceptance video.
"""
import argparse
from array import array
import hashlib
import json
import math
import os
from pathlib import Path
import re
import subprocess
import sys
import time
from urllib.error import HTTPError,URLError
from urllib.request import Request,build_opener,HTTPRedirectHandler
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from worker.renderer import probe_video


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        return None  # Never forward the preview bearer secret to another URL.


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--run',action='store_true')
    parser.add_argument('--checkpoint',type=Path,help='Explicit reviewed Gemini checkpoint: tests cloud rendering only, not fresh cloud generation.')
    args=parser.parse_args()
    if not args.run:parser.print_help();return
    base=os.environ.get('V4_PREVIEW_URL','').rstrip('/')
    secret=os.environ.get('V4_PREVIEW_SECRET','')
    if not re.fullmatch(r'https://tiktok-studio-v4-preview[a-z0-9-]*\.onrender\.com',base) or len(secret)<32:
        raise SystemExit('Missing isolated preview URL/secret; never point this test at production.')
    output=Path('artifacts');output.mkdir(exist_ok=True)
    def call(route,method='GET',binary=False,payload=None):
        try:
            with build_opener(NoRedirect()).open(Request(base+route,method=method,data=json.dumps(payload or {}).encode() if method=='POST' else None,
                                 headers={'Authorization':'Bearer '+secret,'Content-Type':'application/json'}),timeout=90) as r:
                if not r.url.startswith(base+'/'):raise SystemExit('Unexpected redirect; stopped.')
                data=r.read(20_000_001)
                if len(data)>20_000_000:raise SystemExit('Preview artifact exceeds20MB.')
                return data if binary else json.loads(data)
        except HTTPError as e:raise SystemExit('Preview HTTP '+str(e.code)+'; no body/headers logged.') from None
        except (URLError,TimeoutError,OSError):raise SystemExit('Preview network unavailable; safe to resume status polling.') from None
    health=call('/healthz')
    if health.get('mode')!='preview' or health.get('version')!='4.0.0':raise SystemExit('Not an isolated V4 preview.')
    status=call('/preview/status')
    if status['status']=='idle':
        checkpoint=None
        if args.checkpoint:
            if args.checkpoint.stat().st_size>60000:raise SystemExit('Checkpoint too large.')
            checkpoint=json.loads(args.checkpoint.read_text())
        call('/preview','POST',payload={'script':checkpoint} if checkpoint is not None else {})
    deadline=time.monotonic()+1500
    while time.monotonic()<deadline:
        status=call('/preview/status');print(json.dumps({k:status.get(k) for k in ['status','percent','detail']},ensure_ascii=False),flush=True)
        if status['status'] in ('completed','failed'):break
        time.sleep(12)
    if status['status']!='completed':
        if status.get('stream_diagnostic'):
            (output/'v4-cloud-rejected.mp4').write_bytes(call('/preview/video',binary=True))
        (output/'v4-cloud-failure.json').write_text(json.dumps(status,ensure_ascii=False,indent=2));raise SystemExit('Cloud acceptance did not complete; see sanitized report.')
    data=call('/preview/video',binary=True)
    video=output/'v4-cloud-video.mp4';video.write_bytes(data)
    report=status['report']
    status.update(passed=False,sha256=hashlib.sha256(data).hexdigest())
    (output/'v4-cloud-report.json').write_text(json.dumps(status,ensure_ascii=False,indent=2))
    streams=probe_video(video,45,(report['width'],report['height']))
    binary=os.environ.get('FFMPEG_BIN','ffmpeg')
    decoded=subprocess.run([binary,'-v','error','-i',str(video),'-f','null','-'],capture_output=True,timeout=180)
    if decoded.returncode or decoded.stderr:raise SystemExit('Cloud MP4 full decode failed.')
    pcm=subprocess.run([binary,'-v','error','-i',str(video),'-vn','-f','f32le','-ac','1','-ar','16000','-'],capture_output=True,check=True,timeout=90).stdout
    audio=array('f');audio.frombytes(pcm)
    peak=max(abs(x) for x in audio);rms=math.sqrt(sum(x*x for x in audio)/len(audio))
    if peak<.01 or rms<.002:raise SystemExit('Cloud audio is silent or too quiet.')
    if any(s['voice_engine']!='piper' for s in report['scenes']):raise SystemExit('Neural voice acceptance used a basic fallback.')
    real=sum(s['media']['provider']!='Studio original illustration' for s in report['scenes'])
    if real<3:raise SystemExit('Insufficient real licensed media for acceptance.')
    if not status.get('cleanup_complete') or not status['checks'].get('private_storage_upload'):raise SystemExit('Storage verification/cleanup incomplete.')
    end_to_end=status.get('script_origin')=='cloud_gemini'
    status.update(passed=end_to_end,render_acceptance_passed=True,end_to_end=end_to_end,
                  checks={**status['checks'],'full_decode':True,'neural_voice':True,'audio_peak':round(peak,5),'audio_rms':round(rms,5),'real_media_scenes':real},
                  sha256=hashlib.sha256(data).hexdigest(),streams=streams)
    (output/'v4-cloud-report.json').write_text(json.dumps(status,ensure_ascii=False,indent=2))
    for kind in ['srt','ass']:(output/f'v4-cloud-subtitles.{kind}').write_text(report['subtitles'][kind])
    print('Cloud end-to-end acceptance passed:' if end_to_end else 'Cloud rendering passed from operator checkpoint; fresh generation remains unverified:',video,len(data),'bytes',flush=True)


if __name__=='__main__':main()

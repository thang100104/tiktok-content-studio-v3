"""Actual encoder smoke test, no credentials, no cloud API calls."""
import os
import json
from array import array
from pathlib import Path
import sys
import tempfile
import subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from worker.renderer import render_video
from tests.test_worker import SCRIPT

def main():
    voice='--voice' in sys.argv
    six='--six-scenes' in sys.argv
    script=json.loads(Path('tests/fixtures/solar.json').read_text()) if six else SCRIPT
    duration=45 if six else 15
    stem='smoke-six' if six else 'smoke'
    output_dir=Path('artifacts');output_dir.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        video=render_video(script,duration,voice,directory,size=(360,640),allow_network=False)
        destination=output_dir/(stem+('-voice' if voice else '')+'.mp4')
        destination.write_bytes(video.read_bytes())
        for name in ('render-report.json','subtitles.srt','subtitles.ass'):
            (output_dir/(stem+'-'+name)).write_bytes((Path(directory)/name).read_bytes())
        report=json.loads((Path(directory)/'render-report.json').read_text())
        if voice and os.environ.get('PIPER_MODEL') and any(s['voice_engine']!='piper' for s in report['scenes']):
            raise SystemExit('Expected the installed neural voice; fallback is not a passing neural smoke test')
        # Decode the whole file, not just check its existence.
        result=subprocess.run([os.environ.get('FFMPEG_BIN','ffmpeg'),'-v','error','-i',str(destination),'-f','null','-'],capture_output=True,timeout=60)
        if result.returncode or result.stderr:
            raise SystemExit('Encoded MP4 failed full decode verification')
        pcm=subprocess.run([os.environ.get('FFMPEG_BIN','ffmpeg'),'-v','error','-i',str(destination),'-vn','-f','f32le','-ac','1','-ar','16000','-'],capture_output=True,check=True,timeout=60).stdout
        samples=array('f');samples.frombytes(pcm)
        if voice and (not samples or max(abs(x) for x in samples)<.01):
            raise SystemExit('Decoded voice track is silent')
        print(f'Real MP4 rendered and fully decoded: {destination} ({destination.stat().st_size} bytes)')
if __name__=='__main__':main()

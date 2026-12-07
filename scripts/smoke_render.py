"""Actual encoder smoke test, no credentials, no cloud API calls."""
import os
from pathlib import Path
import sys
import tempfile
import subprocess
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from worker.renderer import render_video
from tests.test_worker import SCRIPT

def main():
    voice='--voice' in sys.argv
    output_dir=Path('artifacts');output_dir.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory() as directory:
        video=render_video(SCRIPT,15,voice,directory,size=(360,640),allow_network=False)
        destination=output_dir/('smoke-voice.mp4' if voice else 'smoke.mp4')
        destination.write_bytes(video.read_bytes())
        for name in ('render-report.json','subtitles.srt','subtitles.ass'):
            (output_dir/('smoke-'+name)).write_bytes((Path(directory)/name).read_bytes())
        # Decode the whole file, not just check its existence.
        result=subprocess.run([os.environ.get('FFMPEG_BIN','ffmpeg'),'-v','error','-i',str(destination),'-f','null','-'],capture_output=True,timeout=60)
        if result.returncode or result.stderr:
            raise SystemExit('Encoded MP4 failed full decode verification')
        print(f'Real MP4 rendered and fully decoded: {destination} ({destination.stat().st_size} bytes)')
if __name__=='__main__':main()

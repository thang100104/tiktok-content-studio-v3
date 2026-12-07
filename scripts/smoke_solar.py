"""Opt-in REAL media/voice encoder QA; manually reviewed fixture, no Gemini call.

This local fixture is NOT evidence of cloud/Gemini success. Use the isolated
cloud acceptance endpoint to verify those separately.
"""
import argparse
import json
from pathlib import Path
import shutil
import sys
import tempfile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from worker.renderer import render_video


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run',action='store_true')
    parser.add_argument('--size',choices=['720','1080','360'],default='720')
    args=parser.parse_args()
    if not args.run:parser.print_help();return
    script=json.loads(Path('tests/fixtures/solar.json').read_text())
    size={'720':(720,1280),'1080':(1080,1920),'360':(360,640)}[args.size]
    output=Path('artifacts/v4-solar-local');output.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='solar-qa-') as directory:
        render_video(script,45,True,directory,lambda s,d:print(d,flush=True),size=size,settings={'template':'cosmos','media_source':'auto'})
        for name in ('video.mp4','render-report.json','subtitles.srt','subtitles.ass'):
            shutil.copy2(Path(directory)/name,output/name)
    print('Local encoder QA saved:',output)


if __name__=='__main__':main()

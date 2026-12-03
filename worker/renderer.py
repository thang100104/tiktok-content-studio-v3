"""Offline Vietnamese slides + voice, encoded as real H.264/AAC video."""
import math
import os
from pathlib import Path
import shutil
import subprocess
import time
import wave

from PIL import Image, ImageDraw, ImageFont
from .api import ServiceError, validate_script


def font_path():
    for candidate in [os.environ.get('FONT_PATH', ''), '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                      '/System/Library/Fonts/Supplemental/Arial.ttf']:
        if candidate and Path(candidate).is_file():
            return candidate
    raise ServiceError('Không tìm thấy font hỗ trợ tiếng Việt.', False)


def wrap(draw, text, font, width):
    lines = []
    current = ''
    for word in text.replace('\n', ' ').split():
        test = f'{current} {word}'.strip()
        if draw.textlength(test, font=font) > width and current:
            lines.append(current)
            current = word
        else:
            current = test
    if current:
        lines.append(current)
    return lines


def make_slide(scene, index, count, destination, size=(720, 1280)):
    width, height = size
    ratio = width / 720
    image = Image.new('RGB', size)
    draw = ImageDraw.Draw(image)
    for y in range(height):
        p = y / height
        draw.line([(0, y), (width, y)], fill=(int(16 + 16*p), int(19 + 5*p), int(40 + 20*p)))
    accent = [(160, 132, 255), (82, 226, 205), (255, 183, 105)][index % 3]
    draw.ellipse((width*.35, -height*.12, width*1.4, height*.45), outline=accent, width=max(1,int(2*ratio)))
    draw.ellipse((width*.55, -height*.01, width*1.2, height*.35), outline=accent, width=max(1,int(2*ratio)))
    margin = int(62*ratio)
    small = ImageFont.truetype(font_path(), int(24*ratio))
    heading = ImageFont.truetype(font_path(), int(55*ratio))
    body = ImageFont.truetype(font_path(), int(34*ratio))
    draw.text((margin, height*.17), f'GÓC NHÌN MỚI  /  {index+1:02}', font=small, fill=accent)
    y = height*.33
    for line in wrap(draw, scene['headline'], heading, width-2*margin):
        draw.text((margin,y), line, font=heading, fill='#ffffff')
        y += 72*ratio
    y += 42*ratio
    draw.rounded_rectangle((margin,y,margin+72*ratio,y+5*ratio), radius=2, fill=accent)
    y += 42*ratio
    for line in wrap(draw, scene['text'], body, width-2*margin):
        draw.text((margin,y), line, font=body, fill='#cdd1e6')
        y += 49*ratio
    if y > height*.87:
        raise ServiceError('Nội dung quá dài để hiển thị an toàn trên video.')
    draw.text((margin,height*.92),'CHẠM ĐỂ LƯU LẠI', font=small, fill=accent)
    for i in range(count):
        x = margin + i*(width-2*margin)/count
        draw.rounded_rectangle((x,height*.97,x+(width-2*margin)/count-8*ratio,height*.974),radius=2,fill=accent if i<=index else '#424457')
    image.save(destination)


def render_video(script, duration, voice, directory, progress=lambda *_: None, size=(720,1280)):
    validate_script(script)
    if duration not in (15,30,45,60):
        raise ServiceError('Thời lượng không hợp lệ.', False)
    binary = os.environ.get('FFMPEG_BIN', 'ffmpeg')
    if not shutil.which(binary):
        raise ServiceError('Chưa cài FFmpeg.', False)
    speaker = shutil.which('espeak-ng')
    if voice and not speaker:
        raise ServiceError('Chưa cài espeak-ng cho giọng Việt offline.', False)
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    count = len(script['scenes'])
    seconds = duration/count
    deadline = time.monotonic()+540

    def run(command):
        remaining = deadline-time.monotonic()
        if remaining<=0:
            raise ServiceError('Dựng video vượt thời gian cho phép.')
        try:
            subprocess.run(command, check=True, stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, timeout=min(remaining,240))
        except subprocess.TimeoutExpired:
            raise ServiceError('FFmpeg quá thời gian; tác vụ sẽ được thử lại.') from None
        except subprocess.CalledProcessError:
            raise ServiceError('Không dựng được video. Kiểm tra FFmpeg/font/giọng đọc trên worker.') from None

    for index, scene in enumerate(script['scenes']):
        progress('rendering', f'Đang dựng cảnh {index+1}/{count}')
        frame = directory / f'scene-{index}.png'
        make_slide(scene,index,count,frame,size)
        inputs = ['-loop','1','-framerate','24','-i',str(frame)]
        audio_filter = f'apad,atrim=duration={seconds},asetpts=PTS-STARTPTS'
        if voice:
            audio = directory / f'speech-{index}.wav'
            # Text goes through stdin, so it cannot become executable arguments.
            textfile = directory / f'speech-{index}.txt'
            textfile.write_text(scene['narration'],encoding='utf-8')
            run([speaker,'-v','vi','-s','185','-f',str(textfile),'-w',str(audio)])
            with wave.open(str(audio)) as wav:
                spoken_seconds=wav.getnframes()/wav.getframerate()
            speed = max(1,spoken_seconds/seconds)
            if speed>2:
                raise ServiceError('Lời đọc quá dài; cần kịch bản ngắn hơn.')
            audio_filter=f'atempo={speed:.5f},'+audio_filter
            inputs += ['-i',str(audio)]
        else:
            inputs += ['-f','lavfi','-i','anullsrc=r=44100:cl=mono']
        frames=math.ceil(seconds*24)
        zoom=f"zoompan=z='min(zoom+0.00015,1.04)':x='iw/2-iw/zoom/2':y='ih/2-ih/zoom/2':d=1:s={size[0]}x{size[1]}:fps=24"
        run([binary,'-hide_banner','-loglevel','error','-y','-threads','1',*inputs,
             '-vf',zoom,'-af',audio_filter,'-t',str(seconds),'-frames:v',str(frames),
             '-c:v','libx264','-preset','ultrafast','-crf','25','-pix_fmt','yuv420p','-threads','1',
             '-c:a','aac','-b:a','96k','-ar','44100','-ac','1',str(directory/f'part-{index}.mp4')])
    playlist=directory/'concat.txt'
    playlist.write_text(''.join(f"file 'part-{i}.mp4'\n" for i in range(count)))
    result=directory/'video.mp4'
    run([binary,'-hide_banner','-loglevel','error','-y','-f','concat','-safe','1','-i',str(playlist),
         '-c','copy','-movflags','+faststart','-t',str(duration),str(result)])
    if not 0<result.stat().st_size<=20_000_000:
        raise ServiceError('Video vượt giới hạn 20 MB hoặc bị rỗng.', False)
    return result

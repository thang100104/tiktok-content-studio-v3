"""Scene-at-a-time stock film + neural voice + measured captions, bounded CPU/RAM."""
import json
import math
import os
from pathlib import Path
import random
import shutil
import subprocess
import sys
import time
from PIL import Image, ImageDraw, ImageFont
from .api import ServiceError, validate_script
from .media import MediaLibrary
from .music import compose
from .options import options, TEMPLATES
from .subtitles import documents, phrases


def child_environment():
    prefixes=('SUPABASE_','GEMINI_','WORKER_SECRET','PEXELS_','PIXABAY_','V4_PREVIEW_SECRET')
    return {k:v for k,v in os.environ.items() if not k.startswith(prefixes)}


def font_path():
    for path in [os.environ.get('FONT_PATH', ''), '/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf',
                 '/System/Library/Fonts/Supplemental/Arial.ttf']:
        if path and Path(path).is_file():
            return path
    raise ServiceError('Chưa cài font tiếng Việt.', False)


def memory_limit_mb():
    for path in ('/sys/fs/cgroup/memory.max', '/sys/fs/cgroup/memory/memory.limit_in_bytes'):
        try:
            value = Path(path).read_text().strip()
            if value != 'max':
                return int(value) / 1024**2
        except (OSError, ValueError):
            continue
    return 1024


def choose_size(resolution):
    if resolution != '720' and memory_limit_mb() >= 768:
        return (1080, 1920), None
    reason = 'Máy chủ có dưới 768 MB RAM; tự giảm về 720p để tránh hết bộ nhớ.' if resolution != '720' else None
    return (720, 1280), reason


def illustration(scene, destination, size, template, index):
    """Clearly labelled original illustration fallback, never a text slide."""
    w, h = size
    rng = random.Random(index + 314)
    image = Image.new('RGB', size, '#050b16')
    draw = ImageDraw.Draw(image)
    for _ in range(300):
        x, y = rng.randrange(w), rng.randrange(h)
        light = rng.randrange(65, 210)
        draw.ellipse((x, y, x + 1, y + 1), fill=(light, light, min(255, light + 20)))
    query = scene.get('visual_query', scene['headline']).lower()
    if template['id'] in ('cosmos', 'science'):
        cx, cy, radius = w * .5, h * .43, w * .42
        sun = any(s in query for s in ('sun', 'solar', 'mặt trời'))
        for y in range(round(cy-radius), round(cy+radius)):
            for x in range(max(0, round(cx-radius)), min(w, round(cx+radius))):
                dx, dy = (x-cx)/radius, (y-cy)/radius
                rr = dx*dx+dy*dy
                if rr >= 1:
                    continue
                z = math.sqrt(1-rr)
                shade = max(.08, .35 + .65*(dx*.4+z*.8))
                noise = rng.random()
                if sun:
                    colour = (int(245*shade), int((105+50*noise)*shade), int(25*shade))
                else:
                    land = math.sin(dx*13+dy*7) + math.cos(dy*18-dx*6) > .65
                    base = (44, 123, 99) if land else (20, 83, 170)
                    if math.sin(dx*22+dy*17) > .94:
                        base = (190, 214, 223)
                    colour = tuple(int(v*shade) for v in base)
                draw.point((x, y), fill=colour)
        draw.ellipse((cx-radius-2, cy-radius-2, cx+radius+2, cy+radius+2), outline=template['accent'], width=2)
    else:
        for layer in range(5):
            y = h * (.4 + layer*.105)
            points = [(0, h)] + [(x, y + rng.randrange(-h//12, h//12)) for x in range(0, w+40, 40)] + [(w, h)]
            draw.polygon(points, fill=(12+layer*5, 32+layer*8, 43+layer*10))
        for _ in range(15):
            x = rng.randrange(w)
            y = rng.randrange(round(h*.4), round(h*.75))
            draw.line((x, y, x, y+h*.1), fill=template['accent'], width=2)
    font = ImageFont.truetype(font_path(), max(12, w//40))
    draw.text((w*.07, h*.16), 'MINH HỌA • KHÔNG PHẢI ẢNH QUAN SÁT', font=font, fill='#aab9cb')
    image.save(destination)


def probe_video(path, expected_duration, size, ffprobe=None):
    binary = ffprobe or os.environ.get('FFPROBE_BIN', 'ffprobe')
    try:
        check = subprocess.run([binary, '-v', 'error', '-show_streams', '-show_format', '-of', 'json', str(path)],
                               check=True, capture_output=True, timeout=30,env=child_environment())
        data = json.loads(check.stdout)
        video = next(s for s in data['streams'] if s['codec_type'] == 'video')
        audio = next(s for s in data['streams'] if s['codec_type'] == 'audio')
        num, den = (int(n) for n in video['avg_frame_rate'].split('/'))
        diagnostic = {'width': int(video['width']), 'height': int(video['height']),
                      'fps': round(num/den,6), 'duration': float(data['format']['duration']),
                      'h264': video['codec_name']=='h264', 'aac': audio['codec_name']=='aac'}
        Path(path).with_name('ffprobe-diagnostic.json').write_text(json.dumps(diagnostic))
        if (video['codec_name'] != 'h264' or audio['codec_name'] != 'aac' or
            (video['width'], video['height']) != tuple(size) or abs(num/den-30) > .01 or
            abs(float(data['format']['duration'])-expected_duration) > .25):
            raise ValueError('Unexpected stream properties')
        return {'width': size[0], 'height': size[1], 'fps': 30, 'video_codec': 'h264', 'audio_codec': 'aac',
                'duration': float(data['format']['duration']), 'bytes': Path(path).stat().st_size}
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, StopIteration, ZeroDivisionError):
        raise ServiceError('FFprobe chưa xác nhận được MP4 H.264/AAC, 9:16, 30 FPS. Không tải file lỗi lên kho.', False) from None


def render_video(script, duration, voice, directory, progress=lambda *_: None, size=None, settings=None, allow_network=True):
    validate_script(script)
    if duration not in (15, 30, 45, 60, 90):
        raise ServiceError('Thời lượng không hợp lệ.', False)
    settings = options(settings)
    template = TEMPLATES[settings['template']]
    selected_size, fallback_reason = choose_size(settings['resolution'])
    size = size or selected_size
    directory = Path(directory)
    directory.mkdir(parents=True, exist_ok=True)
    binary = os.environ.get('FFMPEG_BIN', 'ffmpeg')
    if not shutil.which(binary):
        raise ServiceError('Chưa cài FFmpeg.', False)
    if not shutil.which(os.environ.get('FFPROBE_BIN', 'ffprobe')):
        raise ServiceError('Chưa cài FFprobe.', False)
    deadline = time.monotonic() + 630
    started = time.monotonic()

    def run(command, input_data=None, timeout=180):
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise ServiceError('Dựng video vượt thời gian cho phép.')
        try:
            return subprocess.run(command, input=input_data, check=True, stdout=subprocess.DEVNULL,
                                  stderr=subprocess.PIPE, timeout=min(remaining, timeout),env=child_environment())
        except subprocess.TimeoutExpired:
            raise ServiceError('Dựng video quá thời gian; thử lại sau.') from None
        except (subprocess.CalledProcessError, OSError):
            raise ServiceError('Không dựng được cảnh/giọng đọc. Kiểm tra FFmpeg, font và model offline.') from None

    scenes = script['scenes']
    speeches, warnings = [], []
    for i, scene in enumerate(scenes):
        progress('rendering', f'Tổng hợp giọng đọc cảnh {i+1}/{len(scenes)}')
        audio, timing = directory/f'speech-{i}.wav', directory/f'timing-{i}.json'
        if voice:
            payload = {'text': scene['narration'], 'path': str(audio), 'timings_path': str(timing), 'settings': settings}
            run([sys.executable, '-m', 'worker.speech'], json.dumps(payload).encode())
            speeches.append(json.loads(timing.read_text()))
        else:
            speeches.append({'seconds': len(scene['narration'].split())/2.6, 'cues': [], 'engine': 'none', 'credit': ''})
    total_speech = sum(s['seconds'] for s in speeches)
    # A restrained stretch avoids long silent holds without making speech drag.
    speed = max(.85, total_speech/(duration-.15*len(scenes)))
    if speed > 1.25:
        raise ServiceError('Lời đọc quá dài để giữ giọng tự nhiên. Rút gọn kịch bản hoặc tăng thời lượng.', False)
    if voice and any(s['engine'] == 'espeak' for s in speeches):
        warnings.append('Đã dùng eSpeak dự phòng; giọng đọc cơ bản, cần nghe lại trước khi duyệt.')
    frame_counts = [round(s['seconds']/total_speech*duration*30) for s in speeches]
    frame_counts[-1] += duration*30 - sum(frame_counts)
    durations = [f/30 for f in frame_counts]
    library = MediaLibrary(directory, settings['media_source'])
    all_cues, credits, scene_report, offset = [], [], [], 0.0
    target_bitrate = min(1700, int((18_000_000*8/duration-96000)/1000))
    for i, (scene, speech, seconds) in enumerate(zip(scenes, speeches, durations)):
        progress('rendering', f'Tìm hình ảnh và dựng cảnh {i+1}/{len(scenes)}')
        asset = library.select(scene, i) if allow_network else None
        frame = directory/f'illustration-{i}.png'
        kind = asset.kind if asset else 'image'
        if asset:
            source, credit = asset.path, asset.credit()
        else:
            illustration(scene, frame, size, template, i)
            source = str(frame)
            credit = {'provider': 'Studio original illustration', 'license': 'CC0',
                      'license_url': 'https://creativecommons.org/publicdomain/zero/1.0/',
                      'source_url': '', 'author': 'TikTok Content Studio', 'title': 'Minh họa tự dựng'}
            warnings.append(f'Cảnh {i+1}: thiếu media đủ quyền; đã dùng minh họa tự dựng có nhãn.')
        credits.append(credit)
        inputs = ['-stream_loop', '-1', '-ss', str(asset.start_seconds), '-i', source] if kind == 'video' else ['-loop', '1', '-framerate', '30', '-i', source]
        if voice:
            inputs += ['-i', str(directory/f'speech-{i}.wav')]
            cues = [{**c, 'start': min(seconds, c['start']/speed), 'end': min(seconds, c['end']/speed),
                     'keywords': scene.get('keywords', [])} for c in speech['cues']]
        else:
            inputs += ['-f', 'lavfi', '-i', 'anullsrc=r=44100:cl=mono']
            chunks = phrases(scene['narration'])
            cues = [{'text': text, 'start': n*seconds/len(chunks), 'end': (n+1)*seconds/len(chunks),
                     'keywords': scene.get('keywords', [])} for n, text in enumerate(chunks)]
        cues = [c for c in cues if c['end']-c['start'] > .03]
        all_cues.extend({**c, 'start': c['start']+offset, 'end': c['end']+offset} for c in cues)
        _, local_ass = documents(cues, template['accent'])
        ass_path = directory/f'captions-{i}.ass'
        ass_path.write_text(local_ass, encoding='utf-8')
        w, h = size
        source_crop = f'crop=iw:trunc(ih*{asset.trim_top_fraction}/2)*2:0:0,' if asset and asset.trim_top_fraction<1 else ''
        crop = source_crop+f'scale={w}:{h}:force_original_aspect_ratio=increase,crop={w}:{h},setsar=1'
        if kind == 'image':
            direction = template['motion']
            zoom = "min(zoom+0.00022,1.08)" if direction != 'zoom_out' else "if(eq(on,0),1.08,max(1,zoom-0.00022))"
            xpos = '(iw-iw/zoom)*on/' + str(max(1, frame_counts[i])) if direction == 'pan' else 'iw/2-iw/zoom/2'
            crop += f",zoompan=z='{zoom}':x='{xpos}':y='ih/2-ih/zoom/2':d=1:s={w}x{h}:fps=30"
        else:
            crop += ',fps=30,setpts=PTS-STARTPTS'
        crop += f',eq=contrast=1.04:saturation=1.07,fade=t=in:st=0:d=0.14,fade=t=out:st={max(0,seconds-.14):.5f}:d=0.14'
        if settings['subtitles']:
            escaped = str(ass_path.resolve()).replace('\\', '/').replace(':', '\\:').replace("'", "\\'")
            crop += f",ass=filename='{escaped}'"
        run([binary, '-hide_banner', '-loglevel', 'error', '-y', '-threads', '1', '-filter_threads', '1', *inputs,
             '-map', '0:v:0', '-map', '1:a:0', '-vf', crop,
             '-af', f'atempo={speed:.6f},apad,atrim=duration={seconds:.6f},asetpts=PTS-STARTPTS,loudnorm=I=-16:TP=-1.5:LRA=9',
             '-t', str(seconds), '-frames:v', str(frame_counts[i]), '-c:v', 'libx264', '-preset', 'ultrafast',
             '-crf', '25', '-maxrate', f'{target_bitrate}k', '-bufsize', f'{target_bitrate*2}k',
             '-pix_fmt', 'yuv420p', '-threads', '1', '-c:a', 'aac', '-b:a', '96k', '-ar', '44100', '-ac', '1',
             str(directory/f'part-{i}.mp4')])
        scene_report.append({'index': i, 'start': offset, 'duration': seconds, 'media': credit, 'voice_engine': speech['engine']})
        offset += seconds
    progress('rendering', 'Ghép phim, phối nhạc và chuẩn hóa âm lượng')
    playlist = directory/'concat.txt'
    # AAC encoder padding must not move the next scene's video timestamps.
    playlist.write_text(''.join(f"file 'part-{i}.mp4'\nduration {seconds:.9f}\n" for i,seconds in enumerate(durations)))
    joined, result = directory/'joined.mp4', directory/'video.mp4'
    run([binary, '-v', 'error', '-y', '-f', 'concat', '-safe', '1', '-i', str(playlist), '-c', 'copy', '-t', str(duration), str(joined)])
    # Each part already contains its exact CFR frame count and has no B-frames.
    # Reset copied packet timestamps: AAC priming otherwise shifts the first
    # video packet and makes avg_frame_rate drift on some FFmpeg versions.
    video_timestamps = ['-bsf:v', 'setts=pts=N/(30*TB):dts=N/(30*TB):duration=1/(30*TB)']
    if settings['music']:
        music = directory/'music.wav'
        compose(music, duration, template['music'], [s['start'] for s in scene_report[1:]])
        mix = ('[0:a]asplit=2[voice][side];[1:a]volume=0.18[bed];'
               '[bed][side]sidechaincompress=threshold=0.025:ratio=6:attack=15:release=250[duck];'
               '[voice][duck]amix=inputs=2:duration=first:normalize=0,loudnorm=I=-16:TP=-1.5:LRA=9[out]')
        run([binary, '-v', 'error', '-y', '-filter_complex_threads', '1', '-i', str(joined), '-i', str(music),
             '-filter_complex', mix, '-map', '0:v', '-map', '[out]', '-c:v', 'copy', '-c:a', 'aac', '-b:a', '96k',
             *video_timestamps, '-t', str(duration), '-movflags', '+faststart', str(result)])
    else:
        run([binary, '-v', 'error', '-y', '-i', str(joined), '-c', 'copy', *video_timestamps,
             '-t', str(duration), '-movflags', '+faststart', str(result)])
    if result.stat().st_size > 20_000_000:
        compressed = directory/'compressed.mp4'
        run([binary, '-v', 'error', '-y', '-threads', '1', '-i', str(result), '-c:v', 'libx264', '-preset', 'ultrafast',
             '-b:v', f'{int(target_bitrate*.8)}k', '-maxrate', f'{target_bitrate}k', '-bufsize', f'{target_bitrate*2}k',
             '-threads', '1', '-c:a', 'copy', '-movflags', '+faststart', str(compressed)])
        compressed.replace(result)
    if not 1000 < result.stat().st_size <= 20_000_000:
        raise ServiceError('Video vượt giới hạn kho 20 MB; không tải lên.', False)
    progress('rendering', 'FFprobe kiểm tra MP4 trước khi tải lên')
    info = probe_video(result, duration, size)
    srt, ass = documents(all_cues, template['accent'])
    (directory/'subtitles.srt').write_text(srt, encoding='utf-8')
    (directory/'subtitles.ass').write_text(ass, encoding='utf-8')
    report = {**info, 'version': 4, 'render_seconds': round(time.monotonic()-started,2),
              'memory_limit_mb': memory_limit_mb(), 'template': settings['template'], 'resolution_fallback': fallback_reason,
              'scenes': scene_report, 'credits': credits, 'warnings': warnings, 'subtitles': {'srt': srt, 'ass': ass},
              'voice_credits': sorted({s['credit'] for s in speeches if s['credit']}),
              'music_credit': 'Original procedural Studio score, CC0; no third-party recording.' if settings['music'] else None}
    (directory/'render-report.json').write_text(json.dumps(report, ensure_ascii=False), encoding='utf-8')
    return result

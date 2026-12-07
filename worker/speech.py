"""Subprocess entry point. Free model memory BEFORE starting FFmpeg."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import wave
from .subtitles import phrases


def synthesize(text, target, settings):
    model = Path(os.environ.get('PIPER_MODEL', '/app/voices/vi_VN-vais1000-medium.onnx'))
    engine = 'piper' if settings['voice_id'] == 'female' and model.is_file() else 'espeak'
    chunks, timings, offset = [], [], 0.0
    rate = 22050
    voice = None
    if engine == 'piper':
        from piper_tts import PiperVoice, SynthesisConfig
        from piper_tts.config import PiperConfig
        # Avoid ONNX creating CPU threads for every available host core.
        import onnxruntime as ort
        session_options = ort.SessionOptions()
        session_options.intra_op_num_threads = 1
        session_options.inter_op_num_threads = 1
        session_options.enable_cpu_mem_arena = False
        session_options.enable_mem_pattern = False
        voice = PiperVoice(config=PiperConfig.from_dict(json.loads(Path(str(model)+'.json').read_text())),
                           session=ort.InferenceSession(str(model),sess_options=session_options,providers=['CPUExecutionProvider']))
        length = {'mystery': 1.08, 'story': 1.03, 'knowledge': .98, 'documentary': 1.0}[settings['narrative']] / settings['speed']
        config = SynthesisConfig(length_scale=length, noise_scale=.5, noise_w_scale=.333, volume=.85)
    elif not shutil.which('espeak-ng'):
        raise RuntimeError('No offline voice installed')
    for index, phrase in enumerate(phrases(text)):
        if voice:
            data = b''.join(c.audio_int16_bytes for c in voice.synthesize(phrase, syn_config=config))
            rate = voice.config.sample_rate
        else:
            part = Path(target).with_name(f'phrase-{index}.wav')
            variant = 'vi+m3' if settings['voice_id'] == 'male' else 'vi+f3'
            subprocess.run(['espeak-ng', '-v', variant, '-s', str(round(165 * settings['speed'])),
                            '--stdin', '-w', str(part)], input=phrase.encode(), check=True,
                           stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=30)
            with wave.open(str(part)) as audio:
                rate = audio.getframerate()
                data = audio.readframes(audio.getnframes())
            part.unlink()
        seconds = len(data) / (rate * 2)
        if seconds <= .01:
            raise RuntimeError('Empty speech')
        timings.append({'start': offset, 'end': offset + seconds, 'text': phrase})
        chunks.append(data)
        gap = b'\0' * (round(rate * .055) * 2)
        chunks.append(gap)
        offset += seconds + .055
    with wave.open(str(target), 'wb') as output:
        output.setnchannels(1)
        output.setsampwidth(2)
        output.setframerate(rate)
        for data in chunks:
            output.writeframes(data)
    return {'engine': engine, 'cues': timings, 'seconds': offset,
            'credit': 'Piper VAIS-1000 dataset authors / rhasspy-piper, CC BY 4.0; synthesized and edited. https://huggingface.co/rhasspy/piper-voices/blob/main/vi/vi_VN/vais1000/medium/MODEL_CARD' if voice else 'espeak-ng offline (basic voice)'}


def main():
    data = json.load(sys.stdin)
    try:
        result = synthesize(data['text'], data['path'], data['settings'])
        Path(data['timings_path']).write_text(json.dumps(result, ensure_ascii=False))
    except Exception:
        if data['settings']['voice_id']=='female' and shutil.which('espeak-ng'):
            try:
                result=synthesize(data['text'],data['path'],data['settings'] | {'voice_id':'espeak'})
                Path(data['timings_path']).write_text(json.dumps(result,ensure_ascii=False))
                return
            except Exception:
                pass
        # No input text, paths, keys, or arbitrary dependency messages in logs.
        raise SystemExit('Offline speech synthesis failed.') from None


if __name__ == '__main__':
    main()
